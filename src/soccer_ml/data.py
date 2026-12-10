"""Load prepared player-season tables and filter comparison groups."""

import sqlite3
from pathlib import Path

import pandas as pd


def load_dataset(path, target):
    """Load a labeled CSV or the working database's scoring examples."""
    if Path(path).suffix.lower() == ".sqlite":
        if target != "target_scored":
            raise ValueError("The SQLite scoring_examples view supports target_scored.")
        connection = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
        try:
            frame = pd.read_sql_query("SELECT * FROM scoring_examples", connection)
        finally:
            connection.close()
    else:
        frame = pd.read_csv(path)
    required = {"player_id", "season", "league", "position", target}
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"Missing columns: {sorted(missing)}")
    frame = frame.dropna(subset=[target]).copy()
    if frame.empty or frame[list(required - {target})].isna().any().any():
        raise ValueError("Dataset must contain rows and complete identifiers/outcome labels.")
    return frame


def filter_players(frame, position=None, league=None):
    """Optionally restrict an experiment to a position and/or league."""
    if position is not None:
        frame = frame.loc[frame["position"] == position]
    if league is not None:
        frame = frame.loc[frame["league"] == league]
    if frame.empty:
        raise ValueError("No rows match the selected filters.")
    return frame.copy()
