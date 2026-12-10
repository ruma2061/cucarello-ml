# Next-season forecasts and the value of market data

**Question.** At the end of a league season, does a historical market valuation improve a forecast beyond the player's observed performances? The row is a player in a league in a predictor season. A player can recur in later seasons; this is not an unseen-player evaluation. A player in multiple leagues can contribute a separate row in each.

## Task definitions and coverage

- **Attackers:** five or more goals in the following season in the same league is a positive goal outcome. An observed returner with four is negative; no observable goal total is unknown.
- **Midfielders:** 900 or more next-season minutes is a positive sustained-playing-time outcome. This measures selection across different midfield roles, not passing or chance creation.
- **Defenders:** the same 900 minutes measures regular defensive-squad involvement, not prevention of chances or goals. A zero-goal defender can still succeed.
- **Goalkeepers:** the same 900 minutes measures sustained use (the time equivalent of ten full matches), not save quality. It deliberately does not treat a reserve keeper as a poor shot stopper. Attackers can also enter this common playing-time task.

These are predeclared binary tasks (class order 0, 1). The all-position model is pooled; its subgroup scores are **not** comparisons of how talented different positions are. No rankings for passing, defending or shot-stopping skill are justified by these labels. For both reports the eligibility threshold is at least 450 predictor-season minutes, configurable with `--min-minutes`. Positions come from snapshot profiles, not historical role changes.

| 2024–25 predictor position | Eligible | Observable in 2025–26 | Unobserved |
| --- | ---: | ---: | ---: |
| Attack | 510 | 344 | 166 |
| Midfield | 573 | 409 | 164 |
| Defender | 731 | 512 | 219 |
| Goalkeeper | 154 | 96 | 58 |

Of **490** eligible attackers in the 2023 predictor season, **348** have an observable goal total the next season; **142** are unknown, not negatives. Coverage is conditional on this source: transfers to other leagues, departures and missing records cannot be distinguished. An observed season total is the total recorded by the source, not a guarantee every fixture was captured. The preparation coverage table, for example, lists 305 Ligue 1 matches with appearances for 2025.

## Reproduce from this checkout

With the project Python dependencies installed, run these commands in the repository root. If `data/processed/transfermarkt/player_season.csv` is absent, first follow the [Transfermarkt preparation instructions](transfermarkt_tables.md) and run `python scripts/prepare_transfermarkt.py`. The CSV already has next-season totals; no hand-built target or renamed CSV is needed.

```powershell
.\.venv\Scripts\python.exe scripts/run_experiment.py data/processed/transfermarkt/player_season.csv --task attacker_goals --test-season 2024 --output reports/attacker_goals_comparison.json
.\.venv\Scripts\python.exe scripts/run_experiment.py data/processed/transfermarkt/player_season.csv --task playing_time --test-season 2024 --output reports/playing_time_comparison.json
```

Both commands default to expanding validation in **2021, 2022 and 2023** and reserve 2024 predictors (2025–26 outcomes) for the final assessment. A forecast is made at predictor season end, so training on predictor year Y−1, whose label measures season Y, is permitted when forecasting from the end of Y. No later predictor rows enter model fitting or class selection. Set `--validation-years 2021 2022 2023` to specify folds explicitly, `--position Goalkeeper` on the playing-time task for a position-specific fit, or `--held-out-league Bundesliga` to reserve that league from training **and model selection** and evaluate transfer at the final assessment. The published tables below use all five leagues. Previously run notebooks examined these historical seasons; the test is held out **within this protocol**, not a newly collected blind sample.

**What is fixed:** nine strictly predictor-season performance totals/rates versus the single `market_value_before_first_match_eur` versus their union. The valuation is strictly before the first appearance and can be older than the performance statistics. There are no current/future valuations, IDs or next-season information in the feature lists. No rows are dropped due to missing valuations: preprocessing fits the median and scale on the training fold. A missing valuation column or entirely missing training feature is a hard error. Fold row counts and SHA-256 hashes of the train/test player-league-season keys are saved once for all feature sets. The results include per-class counts, confusion matrices, macro F1, and separate league and position metrics.

Select a classifier **within each feature set** using mean validation macro F1 across all three folds, with alphabetical tie-breaking. All six registry classifiers plus the majority baseline compete. The final season is scored only for the locked winner and the same prespecified comparison models (majority and logistic regression). These shared models isolate the feature change from a model change. Macro F1 averages both declared classes even if one is absent in a subgroup.

## What the saved comparison shows

| Task and feature set | Validation-selected model | Selected model: final macro F1 | Same-model comparison: logistic final macro F1 |
| --- | --- | ---: | ---: |
| Five goals: performance | Logistic regression | 0.646 | 0.646 |
| Five goals: market value | SVM | 0.574 | 0.583 |
| Five goals: combined | Random forest | 0.586 | 0.646 |
| Playing time: performance | Random forest | 0.557 | 0.527 |
| Playing time: market value | KNN | 0.451 | 0.427 |
| Playing time: combined | Random forest | 0.566 | 0.519 |

For the five-goal task, there were 4,230 training rows and 344 final-test rows (200 negatives, 144 positives). Adding valuation to logistic regression changed macro F1 from **0.6456 to 0.6462**. Valuation alone was weaker; this test supplies no convincing evidence that it improves that forecast. For playing time, there were 17,046 training rows and 1,361 final-test rows (345 negatives, 1,016 positives). The random forest gained about 0.008 macro F1 with valuation, while logistic regression declined by about 0.007. That is not evidence of a consistent improvement or a causal effect of market price. The final majority baselines were 0.368 and 0.427, respectively.

Inspect `validation`, `mean_validation_f1_macro`, `selected_by_feature_set`, `final`, and `coverage` in the two local JSON reports under `reports/`. The [attacker notebook](../notebooks/transfermarkt_modeling.ipynb) executes the same cohort and comparison code. The other two notebooks address different questions with their own protocols; their scores should not be compared as if they used these cohorts. The [2017–18 Wyscout pilot](wyscout_pilot.md) is a separate coverage-checked join, not a feature silently imputed across other leagues or seasons.
