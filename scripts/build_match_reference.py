"""Build a match-source crosswalk and optional match-day weather in SQLite."""

import argparse
import csv
import json
import re
import sqlite3
import unicodedata
from datetime import date
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/external"
PROCESSED = ROOT / "data/processed"
LEAGUES = {
    "epl": ("GB1", "en.1"), "bundesliga": ("L1", "de.1"),
    "serie-a": ("IT1", "it.1"), "la-liga": ("ES1", "es.1"),
    "ligue-1": ("FR1", "fr.1"),
}


def team(name):
    text = unicodedata.normalize("NFKD", name.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(t for t in re.findall(r"\w+", text) if t not in {"fc", "afc"})


def add(db, source, key, league, year, day, home, away, score, stadium, xg, path):
    date.fromisoformat(day)
    db.execute("INSERT INTO fixtures VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               (source, str(key), league, year, day, home, away, team(home), team(away),
                *score, stadium, *xg, str(path.relative_to(ROOT))))


def csv_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


def import_fixtures(db, years):
    path = PROCESSED / "transfermarkt/matches.csv"
    for r in csv_rows(path):
        year = int(r["season_start_year"])
        if year in years and r["competition_id"] in {v[0] for v in LEAGUES.values()}:
            add(db, "transfermarkt", r["game_id"], r["competition_id"], year, r["date"],
                r["home_club_name"], r["away_club_name"],
                (r["home_club_goals"], r["away_club_goals"]), r["stadium"], (None,None), path)
    for slug, (league, code) in LEAGUES.items():
        for year in years:
            path = RAW / "understat" / slug / str(year) / "fixtures.csv"
            if path.exists():
                for r in csv_rows(path):
                    score = re.fullmatch(r"(\d+)\s*-\s*(\d+)", r["score"])
                    add(db, "understat", r["fixture_id"], league, year, r["date"],
                        r["home"], r["away"], score.groups() if score else (None,None),
                        None, (r["home_xg"] or None, r["away_xg"] or None), path)
            path = RAW / "openfootball" / f"{year}-{(year+1)%100:02}" / f"{code}.json"
            if path.exists():
                for r in json.loads(path.read_text(encoding="utf-8-sig"))["matches"]:
                    key = json.dumps([league, year, r["date"], r["team1"], r["team2"]])
                    score = r.get("score") or [None, None]
                    if isinstance(score, dict):
                        score = score.get("ft", [None, None])
                    add(db, "openfootball", key, league, year, r["date"], r["team1"],
                        r["team2"], score, None, (None,None), path)


def import_weather(db, download):
    # City of Dortmund's open stadium register, exact venue from the match record.
    stadium = "SIGNAL IDUNA PARK"
    for year, first, last in db.execute("""
        SELECT season, min(day), max(day) FROM fixtures WHERE stadium=? COLLATE NOCASE
        GROUP BY season ORDER BY season
    """, (stadium,)):
        path = RAW / "open_meteo" / f"dortmund-era5-{first}-{last}.json"
        params = dict(latitude=51.492598, longitude=7.451798, models="era5",
                      timezone="Europe/Berlin", start_date=first, end_date=last,
                      daily="temperature_2m_mean,precipitation_sum")
        url = "https://archive-api.open-meteo.com/v1/archive?" + urlencode(params)
        if path.exists():
            payload = path.read_bytes()
        elif download:
            with urlopen(url, timeout=60) as response:
                payload = response.read()
        else:
            continue
        daily = json.loads(payload)["daily"]
        values = list(zip(daily["time"], daily["temperature_2m_mean"],
                          daily["precipitation_sum"], strict=True))
        if not values or values[0][0] != first or values[-1][0] != last:
            raise ValueError(f"Incomplete weather response for {year}")
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            temp = path.with_suffix(".tmp")
            temp.write_bytes(payload)
            temp.replace(path)
        days = dict((day, (temp, rain)) for day, temp, rain in values)
        for key, day in db.execute("SELECT source_id,day FROM fixtures WHERE stadium=? COLLATE NOCASE AND season=?", (stadium, year)):
            db.execute("INSERT INTO weather VALUES (?,?,?,?)", (key, *days[day], url))


def main():
    today = date.today()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-year", type=int, default=2012)
    parser.add_argument("--end-year", type=int, default=today.year - (1 if today.month >= 7 else 2))
    parser.add_argument("--weather", action="store_true", help="download missing venue-season weather")
    args = parser.parse_args()
    if args.start_year > args.end_year:
        parser.error("end year must be at least start year")
    with sqlite3.connect(PROCESSED / "match_reference.sqlite") as db:
        db.executescript("""
            BEGIN IMMEDIATE;
            DROP VIEW IF EXISTS overlap;
            DROP TABLE IF EXISTS fixtures;
            DROP TABLE IF EXISTS weather;
            CREATE TABLE fixtures(source, source_id TEXT, league, season INTEGER, day,
                home, away, home_key, away_key, home_goals INTEGER, away_goals INTEGER,
                stadium, home_xg REAL, away_xg REAL, source_file, PRIMARY KEY(source,source_id));
            CREATE INDEX fixture_lookup ON fixtures(league,season,day,home_key,away_key);
            CREATE TABLE weather(game_id TEXT PRIMARY KEY, daily_mean_c REAL, daily_precipitation_mm REAL, source_url);
            CREATE VIEW overlap AS
            SELECT e.source,e.source_id,e.league,e.season,e.day,
                CASE WHEN count(t.source_id)=1 THEN min(t.source_id) END AS game_id,
                CASE WHEN count(t.source_id)=0 THEN 'unmatched'
                     WHEN count(t.source_id)>1 THEN 'ambiguous'
                     WHEN e.home_goals != t.home_goals OR e.away_goals != t.away_goals THEN 'score conflict'
                     ELSE 'matched' END AS status
            FROM fixtures e LEFT JOIN fixtures t ON t.source='transfermarkt'
                AND (e.league,e.season,e.day,e.home_key,e.away_key)
                  = (t.league,t.season,t.day,t.home_key,t.away_key)
                AND e.home_key!='' AND e.away_key!=''
            WHERE e.source!='transfermarkt' GROUP BY e.source,e.source_id;
        """)
        import_fixtures(db, range(args.start_year, args.end_year+1))
        import_weather(db, args.weather)
        for row in db.execute("SELECT source,status,count(*) FROM overlap GROUP BY source,status"):
            print(*row)
        print("Match-day weather rows:", db.execute("SELECT count(*) FROM weather").fetchone()[0])


if __name__ == "__main__":
    main()
