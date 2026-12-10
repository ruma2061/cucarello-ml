# Premier League external-event pilot: 2017/18

From the repository root, with the project installed in its environment and the Transfermarkt preparation and Wyscout download complete:

~~~powershell
.\.venv\Scripts\python.exe -m soccer_ml.wyscout_pilot
.\.venv\Scripts\python.exe -m pytest -q tests/test_wyscout_pilot.py
~~~

The command reads the prepared Transfermarkt SQLite database **read-only** and writes a separate pilot to `data/processed/wyscout_epl_2017/`. It neither modifies the base tables nor replaces their five-league player-season CSV. Options: `--database`, `--raw` (Wyscout root), `--out`. The raw inputs are the [public Wyscout collection](https://doi.org/10.6084/m9.figshare.c.4415000.v2), not the transformed sample. It checks the four local files against byte counts and MD5 digests from their Figshare article manifests and reads only the English match/event ZIP members. IDs and checksums are in the generated `coverage.json`. The transformed mirror only has actions for two English fixtures.

## Linkage, coverage and outputs

1. `clubs.csv`: normalize club names (case, accents, punctuation, FC/AFC); match unique names only among the teams that actually played in this competition/season.
2. `fixtures.csv`: link the ordered home and away club IDs and UTC calendar date. Both final scores must agree. Duplicate source or target keys fail; score conflicts/unmatched fixtures are not used. Report source event count and coverage for every source fixture. A covered fixture has a valid match link, events for both clubs, and both regulation halves represented. This is a coverage check, not proof every real-life action was recorded.
3. `players.csv`: consider source starters, substitutes who entered, and people identified on event records. A candidate must appear in the target data for the same linked fixture and club, match exact birth date, and share normalized name evidence. Decode escaped Unicode before comparing. Accept only unambiguous one-to-one links, retain candidate IDs for audit, and never use current club or guessed aliases to force a match.
4. `coverage.json`: details both providers' denominators, missing/ambiguous links, anonymous events and appearance status. Duplicate event IDs, duplicate player-game keys, and references to absent source fixtures/teams/players stop the build. Coverage is written **before** the feature pass.
5. `player_match.csv`: left join against Transfermarkt appearances on linked game, player and club. Event, pass and shot counts are filled only for a linked, covered fixture with confirmed source participation. A covered participant with no attributed actions has **0**; an unmatched participant or missing fixture coverage has a **blank** and a reason in `status`. Player ID 0 is anonymous and never assigned to a person. Pass and shot here mean exact source `eventName` categories, not reconstructed SPADL actions, all set pieces, or goals.
6. `player_season.csv`: the prepared **GB1/2017** rows plus `wy_covered_appearances` and event/pass/shot totals. `*_covered_sum` is the sum over covered appearances, null if none are covered. `*_season_total` is null unless *every* Transfermarkt appearance for that player was covered. A partial season is not a complete zero. These same-season features describe a completed predictor season; do not use them to predict the same match. One pilot season alone cannot establish out-of-season predictive uplift.

### Verified local run

| Check | Result |
|---|---:|
| Matched clubs | 20 / 20 |
| Matched and event-covered fixtures | 380 / 380 |
| Raw events / anonymous events | 643,150 / 48,031 |
| Unique mapped players | 498 of 514 Transfermarkt players; 498 of 515 Wyscout participants |
| Observed Transfermarkt appearances | 10,105 / 10,447 (96.7%) |
| Unmapped appearances (missing counts) | 342 |
| Covered appearances with **zero** attributed events | 31 |
| Events attributed to joined appearances | 576,458 |
| Complete joined player-seasons | 498 / 514 |

The 515 Wyscout denominator uses lineups and substitutions as well as event actors; it is not the count of distinct nonzero IDs in the events alone. There were no ambiguous player candidates after the conservative filters and no duplicate event IDs or appearance keys. Full fixture matching does **not** imply full player coverage: 17 source participants had no accepted candidate and 16 Transfermarkt players had no accepted match. These are linkage limitations, not evidence that those players recorded zero actions.
