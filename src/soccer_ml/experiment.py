"""Evaluate a labeled dataset or compare economic features on a prepared season CSV."""
import argparse
import json
from pathlib import Path

import pandas as pd

from soccer_ml.comparison import compare_seasons, split_score
from soccer_ml.data import filter_players, load_dataset
from soccer_ml.features import CATEGORICAL_FEATURES, NUMERIC_FEATURES
from soccer_ml.season_tasks import TASKS


def run_experiment(frame, target, test_season, held_out_league=None, labels=None, models=None):
    """Legacy one-split runner. Never inspect future outcomes to define classes."""
    seasons = frame["season"].astype(str)
    train = frame.loc[(seasons < str(test_season)) & frame[target].notna()]
    test = frame.loc[(seasons == str(test_season)) & frame[target].notna()]
    if held_out_league:
        train = train.loc[train["league"] != held_out_league]
        test = test.loc[test["league"] == held_out_league]
    # Custom tasks should declare classes; when omitted only training labels are used.
    if target == "target_scored" and labels is not None and list(labels) != [0, 1]:
        raise ValueError("target_scored uses class order [0, 1].")
    if labels is None:
        labels = [0, 1] if target == "target_scored" else sorted(train[target].dropna().unique().tolist())
    features = [c for c in NUMERIC_FEATURES + CATEGORICAL_FEATURES
                if c in train and c != target and train[c].notna().any()]
    results = split_score(train, test, target, features, labels, models, by_group=True)
    return {"target": target, "test_season": test_season, "class_order": labels,
            "held_out_league": held_out_league, "features": features,
            "training_rows": len(train), "test_rows": len(test), "models": results}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--task", choices=TASKS, help="Build outcomes from the prepared player_season.csv")
    choice.add_argument("--target", help="Existing target in a labeled CSV or scoring_examples view")
    parser.add_argument("--test-season", required=True, help="Predictor year for --task; season label for --target")
    parser.add_argument("--validation-years", nargs="+", type=int, help="For --task, defaults to the previous three")
    parser.add_argument("--min-minutes", type=int, default=450, help="Minimum predictor minutes for --task")
    parser.add_argument("--classes", type=json.loads, help='Custom --target class order as JSON, e.g. "[0,1]"')
    parser.add_argument("--models", nargs="+", help="Optional named subset of the registry")
    parser.add_argument("--position")
    parser.add_argument("--league")
    parser.add_argument("--held-out-league")
    parser.add_argument("--output", type=Path, default=Path("reports/metrics.json"))
    args = parser.parse_args(argv)
    if args.task:
        if args.classes is not None:
            parser.error("Class order is already defined by the season task.")
        if args.data.suffix.lower() != ".csv":
            parser.error("--task takes the generated player_season.csv.")
        if not args.test_season.isdigit() or len(args.test_season) != 4:
            parser.error("--task takes a four-digit predictor year, such as --test-season 2024.")
        results = compare_seasons(pd.read_csv(args.data), args.task, int(args.test_season),
                                  args.validation_years, args.min_minutes, args.position,
                                  args.league, args.held_out_league, args.models)
    else:
        if args.validation_years is not None or args.min_minutes != 450:
            parser.error("--validation-years and --min-minutes are season-task options.")
        if args.classes is not None and (not isinstance(args.classes, list) or
                len(args.classes) < 2 or len(set(args.classes)) != len(args.classes)):
            parser.error("--classes must be a JSON array containing at least two distinct labels.")
        if args.target == "target_scored" and args.classes not in (None, [0, 1]):
            parser.error("target_scored uses class order [0, 1].")
        frame = filter_players(load_dataset(args.data, args.target), args.position, args.league)
        results = run_experiment(frame, args.target, args.test_season, args.held_out_league,
                                 args.classes, args.models)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Saved comparison: {args.output}")


if __name__ == "__main__":
    main()
