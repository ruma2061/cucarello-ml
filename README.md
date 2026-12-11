# Soccer machine learning

This project uses player and match records from the Premier League, Bundesliga, La Liga, Serie A, and Ligue 1 to predict playing time and scoring. The local working database covers 2012–13 through 2025–26. The executed notebooks contain the plots, tuning results, and interpretation.

## Open the completed work

| Question | Notebook | Held-out result |
| --- | --- | --- |
| Which returning players will play at least 900 minutes in the same league next season? | [Season playing time](notebooks/season_models.ipynb) | On 1,629 player-league rows, the tuned decision tree reached 0.669 macro F1. Repeating the previous season’s playing-time status also reached 0.669 after rounding. |
| Given that a player appears, will they score? | [Match scoring](notebooks/match_scoring_network.ipynb) | On 54,302 appearances, the PyTorch network achieved 0.213 average precision, logistic regression 0.207, and the scoring rate was 0.079. |
| Will a returning attacker score five league goals next season? | [Transfermarkt starter](notebooks/transfermarkt_modeling.ipynb) | A smaller worked example of filtering a cohort, fitting classifiers, and reading a confusion matrix. |
| Does a model trained on four of the top-5 leagues predict attackers in the fifth? | [League generalization](notebooks/league_generalization.ipynb) | Logistic regression reached 0.657 mean macro F1 on leagues it never saw, against 0.656 when the league was included in training. The majority baseline scored 0.353. |
| Will a regular goalkeeper's clean-sheet rate next season be above his league's median? | [Goalkeeper clean sheets](notebooks/goalkeeper_clean_sheets.ipynb) | On 211 goalkeeper seasons, logistic regression with clean-sheet features reached 0.619 macro F1. Repeating this season's status reached 0.596. |
| Does a top-5 model work in nine less competitive European leagues? | [Minor leagues](notebooks/minor_leagues.ipynb) | Logistic regression reached 0.627 mean macro F1 on the unseen leagues (0.665 on the top 5). Market value relative to the league raised it to 0.642 and the share of 5+ scorers found from 36% to 46%. Requires `prepare_transfermarkt.py --competitions GB1 ES1 IT1 L1 FR1 NL1 PO1 BE1 TR1 SC1 GR1 DK1 RU1 UKR1 --output-dir data/processed/transfermarkt_all`. |

To read the results, open a notebook in a viewer that renders Jupyter output. To rerun it locally, open PowerShell **in the repository root**. On a fresh checkout, create the environment with `py -3 -m venv .venv` using Python 3.10 or later. The completed runs used Python 3.13.

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[notebooks]"
.\.venv\Scripts\python.exe -m jupyterlab notebooks
```

Select a notebook and choose **Run → Run All Cells** with the project’s Python kernel. The tuned notebooks read `data/processed/working.sqlite`. The Transfermarkt starter reads the generated `data/processed/transfermarkt/player_season.csv`. Raw data, generated databases, and fitted model files are local artifacts excluded from Git. For a fresh checkout, prepare the inputs before executing notebook cells. [Data setup and rebuild](data/README.md) · [Notebook guide](notebooks/README.md)

## Use the project

- **Query the data.** The working database contains 25,241 matches, 726,823 player appearances, and 37,419 player-league-seasons. Use the table guide to select the right unit of observation and load it in pandas. [Data guide](data/README.md)
- **Update source data.** Prepare the local Transfermarkt exports, refresh external fixtures and covered weather, then rebuild the reference and working databases. FBref has a separate collector. [Transfermarkt tables](docs/transfermarkt_tables.md) · [External providers and matching](docs/external_data.md) · [FBref collection](docs/fbref_download.md)
- **Reuse a fitted model.** The season notebook writes a fitted scikit-learn pipeline. The match notebook writes the fitted preprocessor, logistic model, thresholds, and PyTorch checkpoint. [Model loading guide](models/README.md)
- **Inspect or reproduce metrics.** The tuned evaluations and graphs are embedded in the notebooks. The command-line runner also supports labeled CSVs and the scoring view and can write a separate baseline report. [Reports guide](reports/README.md)

## Run the next-season comparison

From the repository root, use the file that Transfermarkt preparation actually writes:

```powershell
.\.venv\Scripts\python.exe scripts/run_experiment.py data/processed/transfermarkt/player_season.csv --task attacker_goals --test-season 2024 --output reports/attacker_goals_comparison.json
.\.venv\Scripts\python.exe scripts/run_experiment.py data/processed/transfermarkt/player_season.csv --task playing_time --test-season 2024 --output reports/playing_time_comparison.json
```

Both commands compare performance-only, pre-season market-value-only and combined features on identical player rows. They validate on three earlier seasons, then evaluate the locked choices on 2024 predictors and report 2025–26 outcomes. See the [task definitions, coverage and measured results](docs/season_comparison.md). The separate [2017–18 Premier League Wyscout pilot](docs/wyscout_pilot.md) joins clubs, fixtures and players and distinguishes missing event coverage from zero events.
