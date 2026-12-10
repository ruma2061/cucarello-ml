# Experiment results

The completed notebook runs store their metrics and matplotlib figures in the notebooks. Open the saved outputs to inspect them without refitting.

- [Season playing time](../notebooks/season_models.ipynb) shows the best configuration per classifier, validation scores, the 2025–26 outcome comparison, position and league slices, a held-out Bundesliga test, and permutation importance.
- [Match scoring](../notebooks/match_scoring_network.ipynb) shows network learning curves, calibration thresholds, test metrics, a precision–recall plot, and position and league slices.
- [Transfermarkt starter](../notebooks/transfermarkt_modeling.ipynb) shows outcome coverage, accuracy, macro F1, and confusion matrices for the attacker feature comparison.

Macro F1 gives the two classes equal weight. For the rarer scoring outcome, compare average precision with the fraction of appearances that scored. Confusion matrices use actual labels as rows and predicted labels as columns. Each notebook ends with an interpretation of its own cohort and test period.

## Generate a separate baseline report

From the project root, use the standard runner for an additional comparison. This example selects Premier League attackers and saves the metrics to a named JSON file.

```powershell
.\.venv\Scripts\python.exe scripts/run_experiment.py data/processed/working.sqlite --target target_scored --position Attack --league "Premier League" --test-season 2025-2026 --output reports/premier_league_attack.json
```

The runner uses the classifier registry in `src/soccer_ml/models.py` and trains on earlier seasons. The Transfermarkt starter shares cohort and comparison code with the season CLI; the season-playing-time and match-scoring notebooks retain their separate tuning protocols. Use `--held-out-league Bundesliga` with a multi-league input to evaluate transfer to that league. For a custom labeled CSV, include `player_id`, `season` (such as `2024-2025`), `league`, `position`, and the chosen target. The feature lists are in `src/soccer_ml/features.py`. Use a distinct `--output` path for each report you want to keep.

## Generated season comparisons

The [season comparison guide](../docs/season_comparison.md) has the verified commands, outcome definitions, coverage and a short interpretation. Local reports `attacker_goals_comparison.json` and `playing_time_comparison.json` contain all three chronological validation folds, the reserved final comparison, league/position slices, and class counts. The JSON reports are local generated files and intentionally ignored by Git.
