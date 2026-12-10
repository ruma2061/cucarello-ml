"""Regression tests for season cohorts, leakage and the command-line comparison."""
import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from soccer_ml.comparison import compare_seasons
from soccer_ml.data import load_dataset
from soccer_ml.experiment import main, run_experiment
from soccer_ml.season_tasks import FEATURE_SETS, PERFORMANCE, VALUE, coverage, prepare_cohort


def season_fixture():
    rows = []
    for year in range(2017, 2023):
        for i in range(10):
            row = dict(player_id=i, league="A" if i < 5 else "B",
                       position="Defender" if i == 9 else "Attack",
                       season=str(year), season_start_year=year,
                       target_next_season_goals_per_season=None if i == 0 else i,
                       target_next_season_minutes_played=None if i == 0 else 300*i)
            row.update({c: i for c in PERFORMANCE})
            row["minutes_played"] = 449 if i == 1 else 500
            row[VALUE] = None if i == 2 else float(i)
            rows.append(row)
    return pd.DataFrame(rows)


class TestComparison(unittest.TestCase):
    def test_future_class_leaves_earlier_scores_identical(self):
        rows = pd.DataFrame(dict(player_id=[1,2,3,4], season=["2018","2018","2019","2019"],
                                 position=["Attack"] * 4, league=["A"] * 4,
                                 goals_per_season=[0,10,0,10], target=[0,1,0,1]))
        new = rows.iloc[[0]].assign(player_id=55, season="2020", target=2)
        for labels in ([0, 1], None):
            def score(data):
                return run_experiment(data, "target", "2019", labels=labels, models=["decision_tree"])
            before = score(rows)
            self.assertEqual(before["models"]["decision_tree"]["f1_macro"], 1.0)
            self.assertEqual(score(pd.concat([rows, new])), before)
        with self.assertRaisesRegex(ValueError, "outside declared"):
            run_experiment(pd.concat([rows, new.assign(season="2019")]), "target", "2019",
                           labels=[0,1], models=["baseline"])

    def test_missing_outcome_is_unknown_and_threshold_is_inclusive(self):
        frame = season_fixture().query("season_start_year == 2019")
        co = prepare_cohort(frame, "attacker_goals")
        self.assertNotIn(1, co.player_id.tolist())  # only 449 minutes
        self.assertNotIn(9, co.player_id.tolist())  # not an attacker
        self.assertEqual(int(co.set_index("player_id").loc[5, "outcome"]), 1)
        self.assertTrue(pd.isna(co.set_index("player_id").loc[0, "outcome"]))
        totals = coverage(co)[["eligible", "observed", "unobserved"]].sum().tolist()
        self.assertEqual(totals, [8, 7, 1])
        keeper = frame.iloc[[5]].assign(position="Goalkeeper", target_next_season_minutes_played=900)
        self.assertEqual(int(prepare_cohort(keeper, "playing_time").outcome.iloc[0]), 1)
        with self.assertRaisesRegex(ValueError, "not 'Goalkeeper'"):
            prepare_cohort(keeper, "attacker_goals", position="Goalkeeper")
        with self.assertRaisesRegex(ValueError, "unique"):
            prepare_cohort(pd.concat([frame, frame]), "attacker_goals")

    def test_real_entrypoint_keeps_identical_cohort_and_selects_before_test(self):
        frame = season_fixture()
        with tempfile.TemporaryDirectory() as td:
            data, out = Path(td)/"player_season.csv", Path(td)/"metrics.json"
            frame.to_csv(data, index=False)
            main([str(data), "--task", "attacker_goals", "--test-season", "2021", "--validation-years",
                  "2019", "2020", "--models", "baseline", "decision_tree", "--output", str(out)])
            res = json.loads(out.read_text())
        self.assertEqual(len(res["validation"]), 2)
        self.assertEqual(res["final"]["test_rows"], 7)
        self.assertEqual(res["final"]["test_market_value_observed"], 6)
        self.assertEqual(set(res["final"]["feature_sets"]), set(FEATURE_SETS))
        for fold in [*res["validation"], res["final"]]:
            for group in fold["feature_sets"].values():
                for metrics in group.values():
                    self.assertEqual(sum(map(sum, metrics["confusion_matrix"])), fold["test_rows"])
                    self.assertEqual(sum(x["rows"] for x in metrics["by_league"].values()),
                                     fold["test_rows"])
        changed = frame.copy()
        changed.loc[changed.season_start_year.ge(2021), "target_next_season_goals_per_season"] = 0
        rerun = compare_seasons(changed, "attacker_goals", 2021, [2019,2020],
                                models=["baseline","decision_tree"])
        self.assertEqual(res["validation"], rerun["validation"])
        self.assertEqual(res["selected_by_feature_set"], rerun["selected_by_feature_set"])

    def test_requires_actual_valuation_and_disjoint_final_season(self):
        frame = season_fixture()
        with self.assertRaisesRegex(ValueError, VALUE):
            compare_seasons(frame.rename(columns={VALUE:"market_value_eur"}), "attacker_goals", 2021)
        with self.assertRaisesRegex(ValueError, "before the final"):
            compare_seasons(frame, "attacker_goals", 2021, [2019, 2021])
        with self.assertRaisesRegex(ValueError, "No observed training values"):
            compare_seasons(frame.assign(**{VALUE: None}), "attacker_goals", 2021, [2019],
                            models=["baseline"])

    def test_held_out_league_is_never_used_to_select(self):
        res = compare_seasons(season_fixture(), "playing_time", 2021, [2019], held_out_league="B",
                              models=["baseline"], min_minutes=0)
        validation = res["validation"][0]["feature_sets"]["performance"]["baseline"]
        final = res["final"]["feature_sets"]["performance"]["baseline"]
        self.assertEqual(set(validation["by_league"]), {"A"})
        self.assertEqual(set(final["by_league"]), {"B"})

    def test_labeled_loader_drops_only_unobserved_rows(self):
        sample = season_fixture().iloc[:5]
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)/"data.csv"
            sample.to_csv(path, index=False)
            observed = load_dataset(path, "target_next_season_goals_per_season")
        self.assertEqual(set(observed.player_id), {1,2,3,4})


if __name__ == "__main__":
    unittest.main()
