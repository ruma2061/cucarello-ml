# Run the modeling notebooks

Open an executed notebook to read its tables, figures, and final interpretation. To refit, start JupyterLab from the project root and select **Run → Run All Cells**. On first setup, install the notebook dependencies in the virtual environment as shown in the [project README](../README.md).

```powershell
.\.venv\Scripts\python.exe -m jupyterlab notebooks
```

| Notebook | Data and prediction time | How to read the experiment |
| --- | --- | --- |
| [Season playing time](season_models.ipynb) | `working.sqlite → player_season`. Use season-end features for players with observed next-season minutes in the same league. | Three expanding validation folds compare 25 configurations including the majority baseline. Feature season 2024–25 predicts 2025–26 outcomes. Compare the selected tree with the previous-minutes rule. Inspect subgroup scores, the transfer test, and permutation importance. |
| [Match scoring network](match_scoring_network.ipynb) | `working.sqlite → scoring_examples`. Predict scoring given a recorded appearance. | Training ends in 2022–23, validation selects network settings in 2023–24, and refitting includes that validation season. Thresholds come from 2024–25. The precision–recall curve and confusion matrix describe 2025–26. |
| [Transfermarkt starter](transfermarkt_modeling.ipynb) | `transfermarkt/player_season.csv`. At least 450 predictor-season minutes. Report unobserved next-season goal totals separately; do not label them zero. | Predict five next-season goals in the same league. Validate on 2021–23 predictor years; compare performance, market value and both on 2024 predictors. The [season CLI](../docs/season_comparison.md) uses exactly the same code. |

The input paths are relative to `data/processed/`. If an input is missing, follow the [data build instructions](../data/README.md). The two tuned notebooks contain their own configurations; the Transfermarkt starter calls the shared season runner. The two tuned notebooks save fitted artifacts to `models/`. After rerunning, save the notebook to retain the new outputs. [Saved model usage](../models/README.md) · [Matplotlib and metric helpers](../src/soccer_ml/notebook_tools.py)
