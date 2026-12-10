"""Build the local modeling database from the prepared soccer data."""

import csv
import sqlite3
from pathlib import Path
from tempfile import NamedTemporaryFile


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/processed"


def main():
    destination = DATA / "working.sqlite"
    with NamedTemporaryFile(dir=DATA, delete=False) as output:
        temp = Path(output.name)
    try:
        db = sqlite3.connect(temp.as_uri(), uri=True)
        try:
            for schema, path in [("tm", DATA / "transfermarkt/transfermarkt.sqlite"),
                                 ("ref", DATA / "match_reference.sqlite")]:
                db.execute(f"ATTACH DATABASE ? AS {schema}", (path.resolve(strict=True).as_uri() + "?mode=ro",))
            db.execute("CREATE TEMP TABLE unreliable(id TEXT PRIMARY KEY)")
            for (filename,) in db.execute("SELECT DISTINCT source_file FROM ref.fixtures WHERE source='understat'"):
                with (ROOT / filename).open(encoding="utf-8-sig", newline="") as stream:
                    db.executemany("INSERT INTO unreliable VALUES (?)",
                                   ((r["fixture_id"],) for r in csv.DictReader(stream)
                                    if r["totals_unreliable"].lower() != "false"))
            db.executescript(Path(__file__).with_name("working_dataset.sql").read_text())
            for table in ["matches", "player_match", "player_season"]:
                count = db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                expected = db.execute(f"SELECT count(*) FROM tm.{table}").fetchone()[0]
                if not count or count != expected:
                    raise ValueError(f"{table}: expected {expected} rows, found {count}")
                print(f"{table}: {count:,}")
            if db.execute("SELECT 1 FROM player_match p LEFT JOIN matches m USING(game_id) WHERE m.game_id IS NULL LIMIT 1").fetchone():
                raise ValueError("Appearance has no corresponding fixture")
        finally:
            db.close()
        temp.replace(destination)
        print(destination)
    finally:
        temp.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
