# External soccer data

From the project directory, use Python 3.10 or later. The downloader uses the
standard library. It stores original files by provider under `data/raw/external/`.

```powershell
python scripts/download_external.py wyscout statsbomb openfootball skillcorner understat
python scripts/download_external.py --verify-only wyscout statsbomb openfootball skillcorner understat
```

By default, season-based sources use start years from 2012 through the latest
completed European season. Use `--start-year` and `--end-year` for a smaller
range. StatsBomb supports `--max-matches-per-season` for a smaller test run.
Wyscout and SkillCorner use the coverage of their public releases.

| Provider | Contents and access |
| --- | --- |
| [Wyscout / Figshare](https://doi.org/10.6084/m9.figshare.c.4415000.v2) | Public event data and reference tables for the five domestic leagues in 2017–18, plus Euro 2016 and the 2018 World Cup. CC BY 4.0. ZIP members are readable directly with Python's `zipfile`. |
| [Hudl StatsBomb](https://github.com/hudl/open-data) | Published men's Big Five competition seasons, matches, events, lineups, and available 360 files. Match counts vary by season. Credit StatsBomb and follow its publication terms. |
| [OpenFootball](https://github.com/openfootball/football.json) | Public-domain fixture and result JSON files in the five leagues. The manifest lists any absent league-season files. |
| [SkillCorner](https://github.com/SkillCorner/opendata) | Public Australian A-League metadata, aggregates, event tables, phases of play, tracking and body-pose samples. Tracking is stored via Git LFS, and the downloader requests the actual large objects. Credit SkillCorner when using the data. |
| [Understat archive on xGTables](https://www.xgtables.io/understat-data/) | Historical Big Five CSVs for 2017–18 through 2025–26, including fixtures, standings, players, shots and appearances. The archive is published separately from Understat. Credit Understat as the data source. |
| [ClubElo](https://soccerdata.readthedocs.io/en/latest/datasources/ClubElo.html) | Team-history or date-snapshot CSVs. The legacy endpoint has a documented availability issue. Use `--elo-resource` with a club slug or a date. Repeat for additional resources. |
| [Capology](https://capology.com/documentation/api/v2/salaries) | Historical salary estimates. Set `CAPOLOGY_API_KEY` in the local environment using a key with access to the requested leagues and seasons. |

```powershell
python scripts/download_external.py clubelo --elo-resource Liverpool --elo-resource 2024-12-01
python scripts/download_external.py capology --start-year 2017 --end-year 2017
python scripts/download_external.py --verify-only statsbomb openfootball skillcorner understat
```

If ClubElo supplies an authorized HTTPS endpoint with a compatible CSV format,
set `--clubelo-base-url` to that endpoint. For an endpoint that accepts bearer
authentication, set `CLUBELO_TOKEN` locally. The legacy endpoint receives no token.
Football-Data.co.uk odds are outside the downloader because the provider's posted
conditions restrict automated and AI training uses.

The initial local Wyscout files under `wyscout/mirror/` come from a
[third-party project](https://github.com/sinanharms/DFGSProjekt/tree/master/wyscoutdata).
They include reference tables and examples of transformed actions derived from
the [Pappalardo et al. Wyscout dataset](https://doi.org/10.6084/m9.figshare.c.4415000.v2).
The official Figshare download writes its files to `wyscout/files/`.

`download_manifest.json` records URLs, bytes, record counts, and fetch errors for
the current run. `verification.json` records the result of parsing local files.
Verification checks readability and file contents. Compare match or season counts
against provider coverage to establish completeness. Downloads reuse validated
local files by default. `--refresh` replaces them only after successful download
and validation. Raw files and reports in this directory are ignored by Git.

## Match reference and historical weather

Run `python scripts/build_match_reference.py` after refreshing the source files.
It rebuilds `data/processed/match_reference.sqlite` in one transaction from
Transfermarkt matches, OpenFootball results and Understat fixtures. Each
`fixtures` row retains its provider, source identifier and source path.
The `overlap` view compares each external fixture to Transfermarkt using league,
season, date and both normalized team names. Unmatched rows require review.
Join only rows with status `matched` to the prepared Transfermarkt tables on
`game_id`. Select one provider per feature to avoid duplicating appearances.

Add `--weather` to fetch missing ERA5 daily mean temperature and total
precipitation from [Open-Meteo](https://open-meteo.com/en/docs/historical-weather-api).
The initial venue is Signal Iduna Park using the
[City of Dortmund stadium register](https://open-data.dortmund.de/explore/dataset/fussballstadion/table/).
Requests span the first through last recorded home venue date in each selected
season. The weather table retains only match dates and joins by Transfermarkt
game ID. Daily observations include weather after kickoff and suit retrospective
analysis. Both modes accept inclusive season start years via `--start-year`
and `--end-year`. A narrower run replaces the reference with that selection.

## Coverage in the completed build

Of 24,202 OpenFootball fixtures, 14,812 matched Transfermarkt. Of 16,111
Understat fixtures, 2,677 matched. The remaining 9,390 and 13,434 respectively
require identity review before they can be counted as additional games.
The weather table covered 238 match dates at Signal Iduna Park.

To audit a later refresh, open `data/processed/match_reference.sqlite` and run:

```sql
SELECT source, status, COUNT(*) AS fixtures
FROM overlap
GROUP BY source, status
ORDER BY source, status;
```

The broader local download also recorded 3,976 readable StatsBomb files,
86 SkillCorner files and 22 official Wyscout files including metadata.
Figshare's referees JSON failed parsing. The Wyscout matches and event archives
were readable. These three collections are available for separate analysis.
The working models use Transfermarkt as their base, with matched fixture data
and cached weather in the combined database. Rebuild the working database
after changing its inputs. [Build and query instructions](../data/README.md)
