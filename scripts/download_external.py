"""Download and validate external soccer datasets without changing existing tables."""

import argparse
import csv
import io
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import sleep
from http.client import IncompleteRead
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen
from zipfile import BadZipFile, ZipFile


ROOT = Path(__file__).resolve().parents[1] / "data" / "raw" / "external"
PROVIDERS = ("wyscout", "statsbomb", "openfootball", "skillcorner", "understat", "clubelo", "capology")
LEAGUES = (
    ("en.1", "epl", "uk/premier-league", "Premier League"),
    ("de.1", "bundesliga", "de/1-bundesliga", "1. Bundesliga"),
    ("es.1", "la-liga", "es/la-liga", "La Liga"),
    ("it.1", "serie-a", "it/serie-a", "Serie A"),
    ("fr.1", "ligue-1", "fr/ligue-1", "Ligue 1"),
)
GITHUB = "https://raw.githubusercontent.com"
STATSBOMB = f"{GITHUB}/hudl/open-data/master"
SKILLCORNER = f"{GITHUB}/SkillCorner/opendata/master"
FIGSHARE = "https://api.figshare.com/v2"
UNDERSTAT_ARCHIVE = "https://www.xgtables.io/history/"
DATA_TYPES = {".json", ".jsonl", ".csv", ".zip"}


def json_rows(value):
    if isinstance(value, list):
        if not all(isinstance(row, dict) for row in value):
            raise ValueError("expected JSON object records")
        return len(value)
    if isinstance(value, dict) and value and not value.get("error"):
        for key in ("matches", "seasons", "data", "results", "players", "salaries", "response"):
            if isinstance(value.get(key), list):
                return json_rows(value[key])
        if all(key.isdecimal() for key in value):
            return json_rows(list(value.values()))
        return 1
    raise ValueError("expected a JSON object or an array of records")


def table_rows(stream, suffix, required_columns=()):
    if suffix == ".json":
        return json_rows(json.load(stream))
    if suffix == ".jsonl":
        count = 0
        for line in stream:
            if line.strip():
                if not isinstance(json.loads(line), dict):
                    raise ValueError("expected a JSON object on each line")
                count += 1
        return count
    reader = csv.reader(stream, strict=True)
    header = next(reader, [])
    if len(header) < 2 or not set(required_columns).issubset(header):
        raise ValueError("CSV header did not match the expected columns")
    count = 0
    for row in reader:
        if row:
            if len(row) != len(header):
                raise ValueError(f"CSV column count mismatch near line {reader.line_num}")
            count += 1
    return count


def inspect_file(path, suffix, required_columns=()):
    if suffix == ".zip":
        with ZipFile(path) as archive:
            members = {}
            for member in archive.infolist():
                path_in_zip = Path(member.filename)
                if "__MACOSX" in path_in_zip.parts or path_in_zip.name.startswith("._"):
                    continue
                extension = path_in_zip.suffix.lower()
                if extension in {".json", ".jsonl", ".csv"} and not member.is_dir():
                    with archive.open(member) as source, io.TextIOWrapper(source, encoding="utf-8-sig", newline="") as data:
                        members[member.filename] = table_rows(data, extension)
        rows = sum(members.values())
        result = {"rows": rows, "members": members}
    else:
        with path.open(encoding="utf-8-sig", newline="") as data:
            rows = table_rows(data, suffix, required_columns)
        result = {"rows": rows}
    if rows == 0:
        raise ValueError("no data records")
    return {"bytes": path.stat().st_size, **result}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # urllib can replay custom authorization headers on redirects.
        return None


def fetch(url, target, refresh=False, headers=None, required_columns=()):
    suffix = target.suffix.lower()
    if target.is_file() and not refresh:
        try:
            return inspect_file(target, suffix, required_columns)
        except (ValueError, BadZipFile, csv.Error):
            pass

    target.parent.mkdir(parents=True, exist_ok=True)
    open_url = build_opener(NoRedirect()).open if headers else urlopen
    request = Request(url, headers={"User-Agent": "soccerML-data/1.0", **(headers or {})})
    temporary = None
    try:
        with open_url(request, timeout=45) as response, NamedTemporaryFile(dir=target.parent, delete=False) as output:
            temporary = Path(output.name)
            while chunk := response.read(1024 * 1024):
                output.write(chunk)
        result = inspect_file(temporary, suffix, required_columns)
        temporary.replace(target)
        return result
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def read_json(path):
    with path.open(encoding="utf-8-sig") as source:
        return json.load(source)


def collect(provider, args, report):
    root = args.output_dir / provider

    def save(url, name, *, optional=False, headers=None, required_columns=()):
        target = root / name
        if not target.resolve().is_relative_to(root.resolve()):
            raise ValueError(f"file path outside provider directory: {name}")
        for attempt in range(3):
            try:
                details = fetch(url, target, args.refresh, headers, required_columns)
                break
            except HTTPError as error:
                if error.code == 404 and optional:
                    report["unavailable"].append(name)
                    return None
                if attempt == 2 or error.code not in (500, 502, 503, 504):
                    raise
            except (URLError, TimeoutError, IncompleteRead, ConnectionError):
                if attempt == 2:
                    raise
            sleep(2 ** attempt)
        report["files"][name] = {"url": url, **details}
        if len(report["files"]) % 50 == 0:
            print(f"{provider}: {len(report['files'])} files validated", flush=True)
        return target

    def save_file(url, name, **kwargs):
        # A bad payload should not stop independent files from the same source.
        try:
            return save(url, name, **kwargs)
        except (OSError, IncompleteRead, ValueError, BadZipFile, csv.Error) as error:
            message = f"{name}: {error}"
            report["errors"].append(message)
            print(f"{provider}: {message}", flush=True)
            return None

    years = range(args.start_year, args.end_year + 1)
    if provider == "wyscout":
        articles_url = f"{FIGSHARE}/collections/4415000/articles?page_size=100"
        articles = read_json(save(articles_url, "collection.json"))
        for article in articles:
            article_id = article["id"]
            files_url = f"{FIGSHARE}/articles/{article_id}/files"
            listing = save_file(files_url, f"articles/{article_id}.json")
            if listing is None:
                continue
            files = read_json(listing)
            for file in files:
                filename = Path(file["name"]).name
                if Path(filename).suffix.lower() in DATA_TYPES:
                    save_file(file["download_url"], f"files/{article_id}/{filename}")
        if not any(name.startswith("files/") for name in report["files"]):
            raise ValueError("Figshare collection did not expose any supported data files")

    elif provider == "statsbomb":
        index = read_json(save(f"{STATSBOMB}/data/competitions.json", "data/competitions.json"))
        leagues = {league[3] for league in LEAGUES}
        seasons_found = 0
        for row in index:
            start = row["season_name"].split("/")[0]
            if row["competition_name"] not in leagues or row["competition_gender"] != "male" or not start.isdigit() or int(start) not in years:
                continue
            seasons_found += 1
            name = f"data/matches/{row['competition_id']}/{row['season_id']}.json"
            listing = save_file(f"{STATSBOMB}/{name}", name)
            if listing is None:
                continue
            matches = read_json(listing)
            for match in matches[:args.max_matches_per_season]:
                match_id = match["match_id"]
                for category in ("events", "lineups", "three-sixty"):
                    if category == "three-sixty" and not row.get("match_available_360"):
                        continue
                    name = f"data/{category}/{match_id}.json"
                    save_file(f"{STATSBOMB}/{name}", name, optional=category == "three-sixty")
        if not seasons_found:
            raise ValueError("StatsBomb has no listed Big Five seasons in the requested years")

    elif provider == "openfootball":
        base = f"{GITHUB}/openfootball/football.json/master"
        for year in years:
            season = f"{year}-{(year + 1) % 100:02d}"
            for league, *_ in LEAGUES:
                name = f"{season}/{league}.json"
                save_file(f"{base}/{name}", name, optional=True)

    elif provider == "skillcorner":
        tree_url = "https://api.github.com/repos/SkillCorner/opendata/git/trees/master?recursive=1"
        tree = read_json(save(tree_url, "tree.json"))
        if tree.get("truncated"):
            raise ValueError("SkillCorner file index was truncated")
        for entry in tree["tree"]:
            name = entry["path"]
            if entry["type"] != "blob" or not name.startswith("data/") or Path(name).suffix not in DATA_TYPES:
                continue
            # Tracking and body-pose JSONL files are Git LFS objects.
            base = "https://media.githubusercontent.com/media/SkillCorner/opendata/master" if name.endswith(".jsonl") else SKILLCORNER
            save_file(f"{base}/{quote(name)}", name)

    elif provider == "understat":
        index = read_json(save(urljoin(UNDERSTAT_ARCHIVE, "index.json"), "index.json"))
        leagues = {league[1] for league in LEAGUES}
        for entry in index["seasons"]:
            if entry["season"] not in years or entry["league"] not in leagues:
                continue
            for filename, name in entry["downloads"].items():
                if filename.endswith(".csv"):
                    save_file(urljoin(UNDERSTAT_ARCHIVE, name), name)
        if len(report["files"]) == 1:
            raise ValueError("Understat archive has no listed Big Five seasons in the requested years")

    elif provider == "clubelo":
        token = os.environ.get("CLUBELO_TOKEN") if args.clubelo_base_url else None
        base = args.clubelo_base_url or "http://api.clubelo.com"
        if args.clubelo_base_url and urlsplit(base).scheme != "https":
            raise ValueError("a custom ClubElo endpoint must use HTTPS")
        headers = {"Authorization": f"Bearer {token}"} if token else None
        for resource in args.elo_resource or ["Liverpool", "Bayern", "Barcelona", "Inter", "PSG"]:
            if not resource.replace("-", "").isalnum():
                raise ValueError("ClubElo resources must be team slugs or YYYY-MM-DD dates")
            save_file(f"{base.rstrip('/')}/{quote(resource)}", f"{resource}.csv", headers=headers, required_columns=("Club", "Elo", "From", "To"))

    elif provider == "capology":
        key = os.environ.get("CAPOLOGY_API_KEY")
        if not key:
            raise ValueError("CAPOLOGY_API_KEY is missing")
        for year in years:
            for _, _, league, _ in LEAGUES:
                season = f"{year}-{year + 1}"
                url = f"https://www.capology.com/api/v2/salaries/{league}/{season}/"
                save_file(url, f"{league}/{season}.json", optional=True, headers={"x-api-key": key})


def check_local(root, report):
    for target in sorted(root.rglob("*")):
        suffix = target.suffix.lower()
        if not target.is_file() or suffix not in DATA_TYPES:
            continue
        name = target.relative_to(root).as_posix()
        try:
            report["files"][name] = inspect_file(target, suffix)
        except (OSError, ValueError, BadZipFile, csv.Error) as error:
            report["errors"].append(f"{name}: {error}")


def main():
    today = datetime.now(timezone.utc).date()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("providers", nargs="*", metavar="PROVIDER", help=", ".join(PROVIDERS))
    parser.add_argument("--output-dir", type=Path, default=ROOT)
    parser.add_argument("--start-year", type=int, default=2012)
    parser.add_argument("--end-year", type=int, default=today.year - (1 if today.month >= 7 else 2))
    parser.add_argument("--max-matches-per-season", type=int, help="limit StatsBomb match payloads per season")
    parser.add_argument("--elo-resource", action="append", help="ClubElo team slug or ISO date, repeatable")
    parser.add_argument("--clubelo-base-url", help="provider-issued HTTPS endpoint for a CSV-compatible API")
    parser.add_argument("--refresh", action="store_true", help="replace files after re-downloading and validating")
    parser.add_argument("--verify-only", action="store_true", help="parse local files without downloading")
    args = parser.parse_args()
    providers = list(dict.fromkeys(args.providers or PROVIDERS))
    if set(providers).difference(PROVIDERS):
        parser.error(f"choose providers from {', '.join(PROVIDERS)}")
    if args.start_year > args.end_year or (args.max_matches_per_season is not None and args.max_matches_per_season < 1):
        parser.error("provide an increasing year range and a positive match limit")

    audit = {"mode": "verify" if args.verify_only else "download", "providers": {}}
    for provider in providers:
        report = {"files": {}, "unavailable": [], "errors": []}
        audit["providers"][provider] = report
        try:
            if args.verify_only:
                check_local(args.output_dir / provider, report)
            else:
                collect(provider, args, report)
        except Exception as error:
            report["errors"].append(str(error))
        if not report["files"] and not report["errors"]:
            report["errors"].append("no readable files found")
        print(f"{provider}: {len(report['files'])} readable files, {len(report['unavailable'])} unavailable", flush=True)
        for error in report["errors"]:
            print(f"  {error}", flush=True)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    name = "verification.json" if args.verify_only else "download_manifest.json"
    destination = args.output_dir / name
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=args.output_dir, delete=False) as output:
        json.dump(audit, output, indent=2)
        output.write("\n")
    Path(output.name).replace(destination)
    print(f"Report: {destination}")
    return int(any(report["errors"] for report in audit["providers"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
