"""Crosswalk the published 2017/18 English Wyscout events to Transfermarkt appearances."""
import argparse
import csv
import hashlib
import io
import json
import re
import sqlite3
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
FILTER = "competition_id='GB1' AND season_start_year=2017"
ARTICLES = {"matches.zip": "7770422", "events.zip": "7770599",
            "teams.json": "7765310", "players.json": "7765196"}


def inputs(raw):
    """Check local publisher manifests so a truncated download/sample cannot masquerade as full data."""
    paths, inventory = {}, {}
    for name, article in ARTICLES.items():
        p = raw / "files" / article / name
        metadata = json.loads((raw / "articles" / (article + ".json")).read_bytes())
        record, = [r for r in metadata if r["name"] == name]
        digest = hashlib.md5(usedforsecurity=False)
        with p.open("rb") as src:
            for chunk in iter(lambda: src.read(1 << 20), b""):
                digest.update(chunk)
        if p.stat().st_size != record["size"] or digest.hexdigest() != record["computed_md5"]:
            raise ValueError(f"{name}: publisher size/checksum mismatch")
        paths[name] = p
        inventory[name] = {"figshare_file_id": record["id"], "bytes": record["size"],
                           "publisher_md5": digest.hexdigest()}
    return paths, inventory


def stream_events(path):
    """Incrementally decode the large top-level JSON array without loading every event in RAM."""
    with ZipFile(path) as z, z.open("events_England.json") as binary, io.TextIOWrapper(binary, encoding="utf8") as f:
        chunk = 1 << 18
        buf = f.read(chunk).lstrip()
        if not buf.startswith("["):
            raise ValueError("Expected JSON array")
        buf = buf[1:]
        decoder = json.JSONDecoder()
        first = True
        while True:
            buf = buf.lstrip()
            while not buf:
                buf = f.read(chunk).lstrip()
                if not buf:
                    raise ValueError("Unterminated events array")
            if buf.startswith("]"):
                if (buf[1:] + f.read()).strip():
                    raise ValueError("Trailing content after events")
                return
            if not first:
                if not buf.startswith(","):
                    raise ValueError("Expected event separator")
                buf = buf[1:].lstrip()
            while True:
                try:
                    row, end = decoder.raw_decode(buf)
                    break
                except json.JSONDecodeError:
                    extra = f.read(chunk)
                    if not extra:
                        raise
                    buf = (buf + extra).lstrip()
            yield row
            buf = buf[end:]
            first = False


def unique(rows, key, kind):
    out = {}
    for row in rows:
        k = key(row)
        if k in out:
            raise ValueError(f"Duplicate {kind}: {k!r}")
        out[k] = row
    return out


def unescape(s):
    # Wyscout JSON strings can retain literal backslash-u escapes after JSON decoding.
    return re.sub(r"\\u([0-9A-Fa-f]{4})", lambda m: chr(int(m[1], 16)), s or "")


def norm(s):
    s = unicodedata.normalize("NFKD", unescape(s)).casefold()
    s = s.translate(str.maketrans({"ø":"o", "ł":"l", "ð":"d", "þ":"th"}))
    return " ".join(re.findall(r"[^\W_]+", "".join(x for x in s if not unicodedata.combining(x))))


def club_key(s):
    return " ".join(x for x in norm(s).split() if x not in {"fc", "afc"})


def name_match(wy, tm):
    """After exact birth date and fixture/team participation, require name evidence too."""
    surnames = set(norm(wy["lastName"]).split()) - {"de", "da", "di", "dos", "del", "van", "von", "i"}
    tmnames = set(norm(tm["player_name"]).split())
    first = wy.get("firstName") or ""
    labels = {norm(wy["shortName"]), norm(first), norm(first + " " + wy["lastName"])}
    return bool(surnames & tmnames or norm(tm["player_name"]) in labels - {""})


def write_csv(dst, name, rows, columns):
    with (dst / name).open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, columns)
        writer.writeheader()
        writer.writerows(rows)


def coverage_status(fixture_covered, identified, participated):
    if not fixture_covered:
        return "fixture_uncovered"
    if not identified:
        return "player_unmapped"
    if not participated:
        return "participation_unconfirmed"
    return "observed"


def run(database, raw, out):
    paths, provenance = inputs(raw)
    with ZipFile(paths["matches.zip"]) as z:
        wy_matches = unique(json.load(z.open("matches_England.json")), lambda r: r["wyId"], "Wyscout match")
    wy_teams = unique(json.loads(paths["teams.json"].read_bytes()), lambda r: r["wyId"], "team")
    wy_players = unique(json.loads(paths["players.json"].read_bytes()), lambda r: r["wyId"], "player")
    with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        fixtures = list(db.execute(f"SELECT * FROM matches WHERE {FILTER}"))
        apps = list(db.execute(f"SELECT game_id,club_id,player_id,player_name,date_of_birth FROM player_match WHERE {FILTER}"))
        seasons = [dict(row) for row in db.execute(f"SELECT * FROM player_season WHERE {FILTER} ORDER BY player_id")]
    unique(fixtures, lambda r: r["game_id"], "Transfermarkt game")
    unique(apps, lambda r: (r["game_id"], r["player_id"]), "Transfermarkt appearance")
    unique(seasons, lambda r: r["player_id"], "Transfermarkt league-season")
    if not (fixtures and apps and seasons):
        raise ValueError("Missing prepared 2017/18 English tables")
    club_names = {(row[side+"_club_id"], row[side+"_club_name"]) for row in fixtures for side in ("home","away")}
    tm_by_name = unique(sorted(club_names), lambda r: club_key(r[1]), "Transfermarkt club name")
    tid = {t["teamId"] for m in wy_matches.values() for t in m["teamsData"].values()}
    clubs = {w: tm_by_name[club_key(wy_teams[w]["name"])][0] for w in tid if club_key(wy_teams[w]["name"]) in tm_by_name}
    unique(clubs.items(), lambda x: x[1], "matched club")
    tm_games = unique(fixtures, lambda r: (r["date"],r["home_club_id"],r["away_club_id"]), "TM fixture key")
    fixture_map, fixture_rows, participants, sides = {}, [], defaultdict(set), {}
    seen_source_keys = set()
    for wid, m in wy_matches.items():
        home, away = sorted(m["teamsData"].values(), key=lambda t: {"home":0, "away":1}[t["side"]])
        if [home["side"],away["side"]] != ["home","away"] or m["competitionId"] != 364 or m["seasonId"] != 181150:
            raise ValueError(f"Unexpected fixture sides/competition/season: {wid}")
        day = m["dateutc"][:10]
        key = (day,home["teamId"],away["teamId"])
        if key in seen_source_keys:
            raise ValueError(f"Duplicate Wyscout fixture key: {key}")
        seen_source_keys.add(key)
        sides[wid] = set(key[1:])
        base = tm_games.get((day,clubs.get(key[1]),clubs.get(key[2])))
        status = "unmatched" if base is None else "matched"
        if base is not None:
            if (base["home_club_goals"], base["away_club_goals"]) != (home["score"],away["score"]):
                status = "score_conflict"
            else:
                fixture_map[wid] = base["game_id"]
        fixture_rows.append(dict(wy_match_id=wid, game_id=fixture_map.get(wid), date=day, status=status))
        for team in (home,away):
            f = team["formation"]
            on_field = {r["playerId"] for r in f.get("lineup", [])}
            subs = f.get("substitutions")
            if isinstance(subs, list):
                on_field |= {r["playerIn"] for r in subs}
            for player in on_field - {0}:
                participants[player].add((wid,team["teamId"]))
    unique(fixture_map.items(), lambda x: x[1], "matched fixture")

    seen_ids, event_sides, periods = set(), defaultdict(set), defaultdict(set)
    event_rows = Counter()
    anonymous = 0
    for e in stream_events(paths["events.zip"]):
        eid, wid, team, player = (e[k] for k in ("id","matchId","teamId","playerId"))
        if eid in seen_ids:
            raise ValueError(f"Duplicate event ID {eid}")
        seen_ids.add(eid)
        if team not in sides.get(wid, set()) or (player and player not in wy_players):
            raise ValueError(f"Unrecognized fixture/team/player on event {eid}")
        event_rows[wid] += 1
        event_sides[wid].add(team)
        periods[wid].add(e["matchPeriod"])
        if player:
            participants[player].add((wid,team))
        else:
            anonymous += 1
    covered = {w for w in fixture_map if event_sides[w] == sides[w] and {"1H","2H"} <= periods[w]}

    for row in fixture_rows:
        wid = row["wy_match_id"]
        row["source_events"] = event_rows[wid]
        row["fixture_covered"] = int(wid in covered)

    # All candidates played in at least one of the same crosswalked fixtures for the same club.
    candidates = defaultdict(list)
    for a in apps:
        candidates[(a["game_id"],a["club_id"])].append(a)
    possible, reverse = {}, defaultdict(set)
    for w, played in participants.items():
        wp = wy_players[w]
        target = {a["player_id"] for game,team in played for a in candidates.get((fixture_map.get(game),clubs.get(team)), [])
                  if wp["birthDate"] and wp["birthDate"] == a["date_of_birth"] and name_match(wp,a)}
        possible[w] = target
        for player in target:
            reverse[player].add(w)
    players = {w: next(iter(ids)) for w,ids in possible.items()
               if len(ids) == 1 and len(reverse[next(iter(ids))]) == 1}
    inv_game = {v:k for k,v in fixture_map.items()}
    inv_team = {v:k for k,v in clubs.items()}
    inv_player = {v:k for k,v in players.items()}
    hashes = {"sources": provenance, "tm_clubs":len(club_names), "wy_clubs":len(tid), "matched_clubs":len(clubs),
              "tm_fixtures":len(fixtures), "wy_fixtures":len(wy_matches), "matched_fixtures":len(fixture_map),
              "covered_fixtures":len(covered), "raw_events":len(seen_ids), "anonymous_events":anonymous,
              "wy_participating_players":len(participants),"tm_appearing_players":len({r['player_id'] for r in apps}),
              "matched_players":len(players), "duplicate_event_ids":0,"duplicate_appearance_keys":0,
              "tm_appearances":len(apps)}
    del seen_ids
    staged = []
    for r in apps:
        g, p, t = r["game_id"], r["player_id"], r["club_id"]
        w, wp, wt = inv_game.get(g), inv_player.get(p), inv_team.get(t)
        status = coverage_status(w in covered, wp is not None, (w,wt) in participants.get(wp,set()))
        staged.append((g,p,t,w,wp,wt,status))
    hashes["appearance_status"] = dict(Counter(r[-1] for r in staged))
    hashes["ambiguous_wy_players"] = sum(bool(ids) and w not in players for w,ids in possible.items())
    hashes["no_candidate_wy_players"] = sum(not ids for ids in possible.values())
    out.mkdir(exist_ok=True, parents=True)
    (out/"coverage.json").write_text(json.dumps(hashes, indent=2)+"\n", encoding="utf8")
    write_csv(out,"clubs.csv", (dict(wy_team_id=w,name=wy_teams[w]["name"],club_id=clubs.get(w)) for w in sorted(tid)),
              ["wy_team_id","name","club_id"])
    write_csv(out,"fixtures.csv", sorted(fixture_rows, key=lambda r:r["date"]), ["wy_match_id","game_id","date","status","source_events","fixture_covered"])
    write_csv(out,"players.csv", (dict(wy_player_id=w, name=unescape(wy_players[w]["shortName"]), player_id=players.get(w),
                                       status="matched" if w in players else "ambiguous" if possible[w] else "unmatched",
                                       candidate_ids=";".join(map(str,sorted(possible[w])))) for w in sorted(possible)),
              ["wy_player_id","name","player_id","status","candidate_ids"])

    # Crosswalk and coverage have been checked and written before any player features are computed.
    fields = ["wy_events","wy_passes","wy_shots"]
    counts = defaultdict(Counter)
    for e in stream_events(paths["events.zip"]):
        if e["playerId"] and e["matchId"] in covered:
            c = counts[(e["matchId"],e["playerId"],e["teamId"])]
            c["wy_events"] += 1
            c["wy_passes"] += int(e["eventName"] == "Pass")
            c["wy_shots"] += int(e["eventName"] == "Shot")
    rows, total, observed, sums = [], Counter(), Counter(), defaultdict(Counter)
    for g,p,t,w,wp,wt,status in staged:
        row = dict(game_id=g,player_id=p,club_id=t,wy_match_id=w,wy_player_id=wp,status=status)
        total[p] += 1
        if status == "observed":
            observed[p] += 1
            c = counts.get((w,wp,wt), Counter())
            for field in fields:
                row[field] = c[field]
                sums[p][field] += c[field]
        rows.append(row)
    write_csv(out,"player_match.csv",sorted(rows,key=lambda r:(r["game_id"],r["player_id"])),
              ["game_id","player_id","club_id","wy_match_id","wy_player_id","status",*fields])
    for row in seasons:
        p = row["player_id"]
        if row["appearances"] != total[p]:
            raise ValueError(f"Prepared season and appearance counts disagree: {p}")
        row["wy_covered_appearances"] = observed[p]
        for field in fields:
            row[field+"_covered_sum"] = sums[p][field] if observed[p] else None
            row[field+"_season_total"] = sums[p][field] if total[p] and total[p] == observed[p] else None
    write_csv(out,"player_season.csv",seasons,list(seasons[0]))
    return hashes


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--database",type=Path,default=ROOT/"data/processed/transfermarkt/transfermarkt.sqlite")
    cli.add_argument("--raw",type=Path,default=ROOT/"data/raw/external/wyscout")
    cli.add_argument("--out",type=Path,default=ROOT/"data/processed/wyscout_epl_2017")
    args = cli.parse_args()
    print(json.dumps(run(args.database,args.raw,args.out),indent=2))


if __name__ == "__main__":
    main()
