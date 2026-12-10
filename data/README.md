# Using the soccer data

Open `data/processed/working.sqlite` to query the combined data used by the [modeling notebooks](../notebooks/README.md). The published notebook results used five leagues across 2012–13 through 2025–26. Counts below describe that local build.

| Table or view | Row and key | When to use it |
| --- | --- | --- |
| `matches` | 25,241 fixtures. Key: `game_id`. | Match outcomes and retrospective context. There are 14,812 OpenFootball fixture links, 2,677 fixtures with Understat expected goals (xG), and 238 with Dortmund match-day weather. |
| `player_match` | 726,823 appearances. Key: `player_id, game_id`. | Join to `matches` on `game_id` for retrospective analysis. A match is repeated across its appearances, so compute match-level totals from `matches`. |
| `scoring_examples` | One labeled appearance. Same key as `player_match`. | Predict `target_scored`, conditional on playing. Includes earlier appearances and team xG history. This view omits final scores, current minutes, and full-day weather. |
| `player_season` | 37,419 player-league-seasons. Key: `player_id, competition_id, season`. | Use season-end totals to predict an exact-next-season outcome. The playing-time notebook has 21,461 rows with observed next-season minutes in the same league. A missing future outcome stays null. |

### Read a subset in pandas

Run this cell in the repository root or its notebook folder. It opens the database read-only and returns one row per league in the scoring holdout.

```python
from contextlib import closing
from pathlib import Path
import sqlite3
import pandas as pd

root = next(p for p in (Path.cwd(), *Path.cwd().parents) if (p / "pyproject.toml").is_file())
uri = (root / "data/processed/working.sqlite").as_uri() + "?mode=ro"
with closing(sqlite3.connect(uri, uri=True)) as db:
    by_league = pd.read_sql_query("""
        SELECT league, COUNT(*) AS appearances, SUM(target_scored) AS scoring_appearances
        FROM scoring_examples WHERE season = ?
        GROUP BY league ORDER BY league
    """, db, params=("2025-2026",))
print(by_league)
```

### Rebuild after inputs change

Run these commands in PowerShell from the repository root with the [project environment](../README.md) installed. If the working database is already present, you can open it directly.

1. **Prepare the base tables.** Place the Transfermarkt CSV exports under `data/raw/transfermarkt-datasets/`. The builder reads local exports. It accepts flat files or nested export folders and needs games, appearances, players, player valuations, game lineups, club games, clubs, and competitions. [Source filenames and table definitions](../docs/transfermarkt_tables.md)

   ```powershell
   .\.venv\Scripts\python.exe scripts/prepare_transfermarkt.py
   ```

2. **Collect fixture inputs.** These are the external soccer providers used by the current database. The broader event and tracking collections can be downloaded independently. [Provider coverage and verification](../docs/external_data.md)

   ```powershell
   .\.venv\Scripts\python.exe scripts/download_external.py openfootball understat --start-year 2012 --end-year 2025
   .\.venv\Scripts\python.exe scripts/download_external.py --verify-only openfootball understat
   ```

3. **Match fixtures and build the database.** The first command refreshes `match_reference.sqlite` and downloads missing weather for the covered venue and seasons. Omit `--weather` to use the local weather cache. The second uses the reference, prepared Transfermarkt database, and local Understat fixture CSVs to rebuild `working.sqlite`. Close open connections before replacing a database on Windows.

   ```powershell
   .\.venv\Scripts\python.exe scripts/build_match_reference.py --start-year 2012 --end-year 2025 --weather
   .\.venv\Scripts\python.exe scripts/build_working_dataset.py
   ```

The working builder checks source row counts and unique keys. A newly downloaded event or player file needs an explicit mapping and aggregation at the intended row level before it can contribute a feature. Use the reference database’s `overlap` view to review unmatched fixture names and score conflicts.

### Choosing features

For a pre-match prediction, select prior observations and use a later season for evaluation. Same-game xG and daily weather describe the completed fixture. Position and height are player-profile snapshots. Missing xG and weather stay null. Use coverage counts when interpreting averages. For season-end forecasts, use observed next-season labels and state how transfers and exits affect the cohort. More detailed descriptions of valuations, prior statistics, and target timing are in the [Transfermarkt table guide](../docs/transfermarkt_tables.md).
