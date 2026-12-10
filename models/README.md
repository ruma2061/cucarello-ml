# Reuse the fitted models

Run either tuned notebook from its first cell to regenerate its local files in `models/`. Rerunning replaces the corresponding files. Install the project notebook dependencies before loading the artifacts. [Notebook instructions](../notebooks/README.md)

| File | Contents and use |
| --- | --- |
| `season_playing_time.joblib` | Validation-selected decision tree inside a fitted preprocessing pipeline, ordered feature list, target description, and last training feature season. Predicts reaching 900 next-season league minutes among observed same-league returners. |
| `match_scoring.joblib` | Fitted match preprocessor, ordered features, logistic regression, and calibrated thresholds for logistic and neural scoring. |
| `match_scoring.pt` | Neural network weights, input size, hidden width, dropout, and scoring threshold. Use with the match preprocessor from the same run. |

### Score a batch of recorded appearances

Run from the repository root in the project environment. This example reads ten appearances from the held-out season. For new observations, supply the same feature columns and compute prior features using only earlier fixtures.

```python
from contextlib import closing
from pathlib import Path
import sqlite3
import joblib
import pandas as pd

bundle = joblib.load("models/match_scoring.joblib")
uri = Path("data/processed/working.sqlite").resolve().as_uri() + "?mode=ro"
with closing(sqlite3.connect(uri, uri=True)) as db:
    rows = pd.read_sql_query("""
        SELECT * FROM scoring_examples WHERE season = ?
        ORDER BY date, game_id, player_id LIMIT 10
    """, db, params=("2025-2026",))
x = bundle["preprocessor"].transform(rows[bundle["features"]]).astype("float32")
probability = bundle["logistic"].predict_proba(x)[:, 1]
print(rows[["game_id", "player_id"]].assign(
    probability=probability, predicted=probability >= bundle["thresholds"]["logistic"]))
```

To score the same batch with PyTorch, run the following immediately after that cell. The network returns logits. Apply sigmoid and use the threshold learned on the calibration season.

```python
import torch
from torch import nn

ckpt = torch.load("models/match_scoring.pt", map_location="cpu", weights_only=True)
width = ckpt["width"]
net = nn.Sequential(nn.Linear(ckpt["input_size"], width), nn.ReLU(), nn.Dropout(ckpt["dropout"]),
                    nn.Linear(width, width // 2), nn.ReLU(), nn.Linear(width // 2, 1))
net.load_state_dict(ckpt["state_dict"])
net.eval()
with torch.no_grad():
    probability = net(torch.from_numpy(x)).flatten().sigmoid().numpy()
print(probability >= ckpt["threshold"])
```

For season inference, load `season_playing_time.joblib` with joblib and select rows from `player_season`. Given the loaded dictionary `season_model` and a DataFrame `rows`, use `season_model["pipeline"].predict(rows[season_model["features"]])`. The pipeline handles imputation and encoding. Class 1 denotes reaching 900 minutes in the next season.
