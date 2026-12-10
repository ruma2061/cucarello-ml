CREATE TEMP TABLE links AS
SELECT source, source_id, CAST(game_id AS INTEGER) AS game_id
FROM ref.overlap WHERE status='matched';
CREATE UNIQUE INDEX unique_source_match ON links(source, game_id);

CREATE TABLE matches AS
SELECT m.*, u.source_id AS understat_fixture_id, o.source_id AS openfootball_fixture_id,
       CASE WHEN bad.id IS NULL THEN f.home_xg END AS home_xg,
       CASE WHEN bad.id IS NULL THEN f.away_xg END AS away_xg,
       w.daily_mean_c, w.daily_precipitation_mm
FROM tm.matches m
LEFT JOIN links u ON u.game_id=m.game_id AND u.source='understat'
LEFT JOIN links o ON o.game_id=m.game_id AND o.source='openfootball'
LEFT JOIN ref.fixtures f ON f.source='understat' AND f.source_id=u.source_id
LEFT JOIN unreliable bad ON bad.id=u.source_id
LEFT JOIN ref.weather w ON w.game_id=CAST(m.game_id AS TEXT);
CREATE UNIQUE INDEX match_id ON matches(game_id);

CREATE TEMP TABLE team_form AS
WITH sides AS (
    SELECT game_id, competition_id, season, date, home_club_id AS club_id,
           home_xg AS xg_for, away_xg AS xg_against FROM matches
    UNION ALL
    SELECT game_id, competition_id, season, date, away_club_id, away_xg, home_xg FROM matches
)
SELECT game_id, club_id, count(xg_for) OVER earlier AS prior_team_xg_matches,
       avg(xg_for) OVER earlier AS prior_team_xg_for,
       avg(xg_against) OVER earlier AS prior_team_xg_against
FROM sides
WINDOW earlier AS (PARTITION BY competition_id, season, club_id ORDER BY date
                   GROUPS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING);
CREATE UNIQUE INDEX team_game ON team_form(game_id, club_id);

CREATE TABLE player_match AS
SELECT p.*, t.prior_team_xg_matches, t.prior_team_xg_for, t.prior_team_xg_against
FROM tm.player_match p
LEFT JOIN team_form t ON t.game_id=p.game_id AND t.club_id=p.club_id;
CREATE UNIQUE INDEX player_game ON player_match(player_id,game_id);
CREATE INDEX appearance_game ON player_match(game_id);

CREATE VIEW scoring_examples AS
SELECT game_id, player_id, date, season, league, coalesce(position,'Unknown') AS position,
       age, height_cm, is_home, market_value_before_match_eur,
       prior_appearances, prior_goals, prior_assists, prior_minutes_played,
       prior_goals_per90, prior_assists_per90, prior_team_xg_matches,
       prior_team_xg_for, prior_team_xg_against, target_scored
FROM player_match WHERE target_scored IS NOT NULL;

CREATE TABLE player_season AS
WITH context AS (
    SELECT p.player_id, p.competition_id, p.season, count(m.home_xg) AS xg_covered_appearances,
           avg(CASE p.is_home WHEN 1 THEN m.home_xg WHEN 0 THEN m.away_xg END) AS mean_team_xg_in_appearances,
           count(m.daily_mean_c) AS weather_covered_appearances,
           avg(m.daily_mean_c) AS mean_covered_match_day_c
    FROM player_match p JOIN matches m USING(game_id)
    GROUP BY p.player_id,p.competition_id,p.season
)
SELECT s.*, c.xg_covered_appearances, c.mean_team_xg_in_appearances,
       c.weather_covered_appearances, c.mean_covered_match_day_c
FROM tm.player_season s LEFT JOIN context c USING(player_id,competition_id,season);
CREATE UNIQUE INDEX player_league_season ON player_season(player_id,competition_id,season);
