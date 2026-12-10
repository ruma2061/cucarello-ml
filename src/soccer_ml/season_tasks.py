"""Season-end prediction tasks. Missing next-season totals are unobserved, not zero."""
from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class Task:
    source: str
    threshold: int
    positions: tuple
    classes: tuple = (0, 1)


TASKS = {
    "attacker_goals": Task("target_next_season_goals_per_season", 5, ("Attack",)),
    # A measure of opportunity/selection, NOT an estimate of defensive or keeper skill.
    "playing_time": Task("target_next_season_minutes_played", 900,
                         ("Attack", "Midfield", "Defender", "Goalkeeper")),
}
KEY = ["player_id", "league", "season_start_year"]
VALUE = "market_value_before_first_match_eur"
PERFORMANCE = ["appearances", "minutes_played", "goals_per_season", "assists_per_season",
               "goals_per90", "assists_per90", "matches_won", "yellow_cards", "red_cards"]
FEATURE_SETS = {"performance": PERFORMANCE, "market_value": [VALUE],
                "combined": [*PERFORMANCE, VALUE]}


def prepare_cohort(frame, task_name, min_minutes=450, position=None, league=None):
    """Return eligible rows, including unobserved outcomes for the coverage denominator."""
    task = TASKS[task_name]
    if position and position not in task.positions:
        raise ValueError(f"{task_name} is defined for {task.positions}, not {position!r}.")
    if min_minutes < 0:
        raise ValueError("min_minutes must be nonnegative.")
    required = {*KEY, "position", "minutes_played", task.source}
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"Missing cohort columns: {sorted(missing)}")
    group = frame.loc[frame.position.isin(task.positions) &
                      frame.minutes_played.ge(min_minutes)].copy()
    if position:
        group = group.loc[group.position.eq(position)]
    if league:
        group = group.loc[group.league.eq(league)]
    if group.empty:
        raise ValueError("No eligible rows for the selected task and filters.")
    if group[KEY].isna().any().any() or group.duplicated(KEY).any():
        raise ValueError(f"Expected unique, complete player/league/season keys: {KEY}")
    group["season_start_year"] = pd.to_numeric(group.season_start_year, errors="raise").astype(int)
    totals = pd.to_numeric(group[task.source], errors="raise")
    group["outcome"] = totals.ge(task.threshold).where(totals.notna()).astype("Int64")
    return group


def coverage(cohort):
    """Counts are player-league-seasons; a transfer's cause cannot be inferred here."""
    counts = (cohort.groupby(["season_start_year", "position", "league"], sort=True)["outcome"]
              .agg(eligible="size", observed="count").reset_index())
    counts["unobserved"] = counts.eligible - counts.observed
    counts["observed_fraction"] = counts.observed / counts.eligible
    return counts


def check_features(train, columns):
    missing = set(columns) - set(train.columns)
    if missing:
        raise ValueError(f"Missing requested model features: {sorted(missing)}")
    empty = [name for name in columns if train[name].notna().sum() == 0]
    if empty:
        raise ValueError(f"No observed training values for requested features: {empty}")
