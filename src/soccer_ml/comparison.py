"""Comparable season-end forecasts with expanding chronological validation."""
import hashlib
from statistics import mean

import pandas as pd
from threadpoolctl import threadpool_limits

from soccer_ml.evaluation import evaluate
from soccer_ml.features import build_preprocessor
from soccer_ml.models import get_models
from soccer_ml.season_tasks import FEATURE_SETS, KEY, TASKS, check_features, coverage, prepare_cohort


def class_counts(values, labels):
    return {str(label): int(values.eq(label).sum()) for label in labels}


def split_score(train, test, target, columns, labels, model_names=None, by_group=False):
    if train.empty or test.empty:
        raise ValueError("Need observed outcomes in both the training and assessment periods.")
    if train[target].nunique() < 2:
        raise ValueError("Training data must contain at least two outcome classes.")
    unexpected = set(train[target]).union(test[target]).difference(labels)
    if unexpected:
        raise ValueError(f"Outcome outside declared task classes {labels}: {unexpected}")
    check_features(train, columns)
    transformer = build_preprocessor(columns)
    xtrain = transformer.fit_transform(train[columns])
    xtest = transformer.transform(test[columns])
    estimators = get_models(training_rows=len(train))
    requested = list(estimators if model_names is None else model_names)
    if not requested or not set(requested).issubset(estimators):
        raise ValueError(f"Select models from {list(estimators)}")
    results = {}
    # Avoid nested OpenMP/BLAS pools for these small dense feature matrices.
    with threadpool_limits(limits=1):
        for name in requested:
            model = estimators[name].fit(xtrain, train[target].to_numpy())
            pred = model.predict(xtest)
            result = evaluate(test[target], pred, labels)
            if by_group:
                for key in ("league", "position"):
                    result[f"by_{key}"] = {}
                    for group, idx in test.groupby(key, sort=True).indices.items():
                        truth = test[target].iloc[idx]
                        result[f"by_{key}"][str(group)] = {
                            "rows": len(idx), "class_counts": class_counts(truth, labels),
                            **evaluate(truth, pred[idx], labels)}
            results[name] = result
    return results


def _cohort_id(part):
    keys = part[KEY].sort_values(KEY).to_csv(index=False, lineterminator="\n")
    return hashlib.sha256(keys.encode()).hexdigest()


def _fold(cohort, year, held_out_league, validation=False):
    available = cohort.loc[cohort.outcome.notna()].copy()
    available["outcome"] = available.outcome.astype(int)
    # At the end of predictor season Y, outcomes from predictors through Y-1 are known.
    train = available.loc[available.season_start_year < year]
    test = available.loc[available.season_start_year == year]
    if held_out_league:
        train = train.loc[train.league.ne(held_out_league)]
        test = test.loc[test.league.ne(held_out_league) if validation else test.league.eq(held_out_league)]
    return train, test


def _fold_info(year, train, test, labels):
    return {"predictor_year": year, "outcome_year": year + 1, "training_rows": len(train),
            "test_rows": len(test), "train_keys_sha256": _cohort_id(train),
            "test_keys_sha256": _cohort_id(test), "training_classes": class_counts(train.outcome, labels),
            "test_classes": class_counts(test.outcome, labels),
            "training_market_value_observed": int(train.market_value_before_first_match_eur.notna().sum()),
            "test_market_value_observed": int(test.market_value_before_first_match_eur.notna().sum())}


def compare_seasons(frame, task_name, final_year, validation_years=None, min_minutes=450,
                    position=None, league=None, held_out_league=None, models=None):
    final_year = int(final_year)
    years = list(range(final_year - 3, final_year) if validation_years is None else validation_years)
    if not years or years != sorted(set(years)) or any(y >= final_year for y in years):
        raise ValueError("Validation years must be unique, strictly increasing and before the final year.")
    if league and held_out_league:
        raise ValueError("Do not filter the input to a league while holding out a league.")
    task = TASKS[task_name]
    labels = list(task.classes)
    cohort = prepare_cohort(frame, task_name, min_minutes, position, league)
    # Neither future labels nor future rows participate in split construction or selection.
    cohort = cohort.loc[cohort.season_start_year.le(final_year)]
    missing = set(FEATURE_SETS["combined"]) - set(cohort.columns)
    if missing:
        raise ValueError(f"Missing requested model features: {sorted(missing)}")
    report = {"task": task_name, "label_source": task.source, "positive_at_least": task.threshold,
              "class_order": labels, "min_predictor_minutes": min_minutes,
              "position": position, "league": league, "held_out_league": held_out_league,
              "feature_sets": FEATURE_SETS, "coverage": coverage(cohort).to_dict("records"),
              "selection": "highest unweighted mean validation macro F1, alphabetical tie-break",
              "validation": []}
    history = {name: {} for name in FEATURE_SETS}
    for year in years:
        train, test = _fold(cohort, year, held_out_league, validation=True)
        fold = _fold_info(year, train, test, labels)
        fold["feature_sets"] = {}
        for group, columns in FEATURE_SETS.items():
            scores = split_score(train, test, "outcome", columns, labels, models, by_group=True)
            fold["feature_sets"][group] = scores
            for model, metric in scores.items():
                history[group].setdefault(model, []).append(metric["f1_macro"])
        report["validation"].append(fold)
    means = {g: {m: mean(values) for m, values in d.items()} for g, d in history.items()}
    winners = {g: min(d, key=lambda m: (-d[m], m)) for g, d in means.items()}
    report["mean_validation_f1_macro"] = means
    report["selected_by_feature_set"] = winners
    train, test = _fold(cohort, final_year, held_out_league)
    final = _fold_info(final_year, train, test, labels)
    final["feature_sets"] = {}
    for group, columns in FEATURE_SETS.items():
        # Evaluate locked winners, plus common comparators for a fair feature ablation.
        compare = list(dict.fromkeys([winners[group], *[n for n in ("baseline", "logistic_regression")
                                                        if n in means[group]]]))
        final["feature_sets"][group] = split_score(train, test, "outcome", columns, labels,
                                                   compare, by_group=True)
    report["final"] = final
    return report
