import hashlib
import json
import sqlite3
import zipfile

import pandas as pd
import pytest

from soccer_ml.wyscout_pilot import ARTICLES, name_match, run, unique


def fixture(i, day):
    def side(t, role, roster):
        return {"teamId":t, "side":role, "score":0, "formation":{
            "lineup":[{"playerId":p} for p in roster], "substitutions":[]}}
    return {"wyId":i, "dateutc":day+" 14:00:00","competitionId":364,"seasonId":181150,
            "teamsData":{"1":side(1,"home",[10,11]), "2":side(2,"away",[20])}}


def event(i, team, player, half, kind):
    return {"id":i,"teamId":team,"playerId":player,"matchPeriod":half,"matchId":1,"eventName":kind}


def tiny_data(tmp, duplicate=False, ambiguous=False):
    raw = tmp/"wyscout"
    tm = tmp/"tm.sqlite"
    events = [event(100,1,10,"1H","Pass"),event(101,2,20,"2H","Shot")]
    if duplicate:
        events.append(events[0])
    teams = [{"wyId":1, "name":"West"}, {"wyId":2, "name":"East"}]
    players = [{"wyId":p, "shortName":n, "lastName":n, "birthDate":d}
               for p,n,d in [(10,"One","1990-01-02"),(11,"Two","1990-02-03"),(20,"Three","1991-02-04")]]
    for name,data in [("matches.zip",[fixture(1,"2017-08-15"),fixture(2,"2017-08-30")]),
                      ("events.zip",events),("teams.json",teams),("players.json",players)]:
        a = ARTICLES[name]
        p = raw/"files"/a/name
        p.parent.mkdir(parents=True)
        if name.endswith(".zip"):
            with zipfile.ZipFile(p,"w") as z:
                z.writestr(name.split(".")[0]+"_England.json",json.dumps(data))
        else:
            p.write_text(json.dumps(data),encoding="utf8")
        meta = raw/"articles"/(a+".json")
        meta.parent.mkdir(exist_ok=True)
        meta.write_text(json.dumps([{"name":name, "size":p.stat().st_size, "id":a,
                                    "computed_md5":hashlib.md5(p.read_bytes(),usedforsecurity=False).hexdigest()}]),encoding="utf8")
    with sqlite3.connect(tm) as db:
        db.executescript("""
        CREATE TABLE matches(competition_id, season_start_year, game_id, date, home_club_id,
        home_club_name, away_club_id, away_club_name, home_club_goals, away_club_goals);
        CREATE TABLE player_match(competition_id, season_start_year, game_id, club_id,
        player_id, player_name, date_of_birth);
        CREATE TABLE player_season(competition_id, season_start_year, player_id, appearances);
        """)
        for game,day in [(91,"2017-08-15"),(92,"2017-08-30")]:
            db.execute("INSERT INTO matches VALUES ('GB1',2017,?,?,8,'West FC',9,'East FC',0,0)",(game,day))
            for p,club,name,dob in [(1,8,"One","1990-01-02"),(2,8,"Two","1990-02-03"),(3,9,"Three","1991-02-04")]:
                db.execute("INSERT INTO player_match VALUES ('GB1',2017,?,?,?,?,?)", (game,club,p,name,dob))
            if ambiguous:
                db.execute("INSERT INTO player_match VALUES ('GB1',2017,?,8,4,'One','1990-01-02')",(game,))
        db.execute("INSERT INTO player_season SELECT competition_id,season_start_year,player_id,count(*) FROM player_match GROUP BY player_id")
    return tm,raw,tmp/"out"


def test_missing_coverage_is_not_zero(tmp_path):
    tm,raw,out = tiny_data(tmp_path)
    report = run(tm,raw,out)
    assert (report["matched_fixtures"],report["covered_fixtures"],report["matched_players"]) == (2,1,3)
    df = pd.read_csv(out/"player_match.csv").set_index(["game_id","player_id"])
    assert df.loc[(91,1),"wy_passes"] == 1
    assert df.loc[(91,2),"wy_events"] == 0  # confirmed participant, no raw events
    assert pd.isna(df.loc[(92,2),"wy_events"])  # no events for fixture
    s = pd.read_csv(out/"player_season.csv").set_index("player_id")
    assert s.loc[1,"wy_events_covered_sum"] == 1 and pd.isna(s.loc[1,"wy_events_season_total"])


def test_ambiguous_identity_is_never_assigned(tmp_path):
    tm,raw,out = tiny_data(tmp_path,ambiguous=True)
    report = run(tm,raw,out)
    assert report["matched_players"] == 2
    crosswalk = pd.read_csv(out/"players.csv").set_index("wy_player_id")
    assert crosswalk.loc[10,"status"] == "ambiguous"
    assert pd.isna(crosswalk.loc[10,"player_id"])


def test_duplicate_event_stops_before_writing_features(tmp_path):
    tm,raw,out = tiny_data(tmp_path,duplicate=True)
    with pytest.raises(ValueError,match="Duplicate event"):
        run(tm,raw,out)
    assert not (out/"player_match.csv").exists()


def test_double_escaped_unicode_in_publisher_names():
    player = {"firstName":"Du\\u0161an","lastName":"Tadi\\u0107","shortName":"D. Tadi\\u0107"}
    assert name_match(player, {"player_name":"Dušan Tadić"})


def test_duplicate_crosswalk_key_rejected():
    with pytest.raises(ValueError,match="Duplicate fixture"):
        unique([("x",1),("x",2)],lambda x:x[0],"fixture")
