"""Reusable feature selection and training-only preprocessing."""

from soccer_ml.season_tasks import PERFORMANCE, VALUE

from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

NUMERIC_FEATURES = [
    "age", "height_cm", "weight_kg", "market_value_eur", "goals_per_match",
    "goals_per_season", "assists_per_match", "minutes_played", "matches_won",
    "annual_wage_eur",
    "is_home", "market_value_before_match_eur", "prior_appearances",
    "prior_goals", "prior_assists", "prior_minutes_played", "prior_goals_per90",
    "prior_assists_per90", "prior_team_xg_matches", "prior_team_xg_for",
    "prior_team_xg_against",
]
NUMERIC_FEATURES = list(dict.fromkeys([*NUMERIC_FEATURES, *PERFORMANCE, VALUE]))
CATEGORICAL_FEATURES = ["position", "league"]


def build_preprocessor(columns):
    """Impute and scale numbers; encode categories, including unseen leagues."""
    numeric = [name for name in NUMERIC_FEATURES if name in columns]
    categorical = [name for name in CATEGORICAL_FEATURES if name in columns]
    if not numeric and not categorical:
        raise ValueError("No supported feature columns were provided.")
    return ColumnTransformer([
        ("numeric", Pipeline([
            ("impute", SimpleImputer(strategy="median", keep_empty_features=True)),
            ("scale", StandardScaler()),
        ]), numeric),
        ("categorical", Pipeline([
            ("impute", SimpleImputer(strategy="most_frequent")),
            ("encode", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ]), categorical),
    ])
