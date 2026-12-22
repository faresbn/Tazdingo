"""Fetch ForeverDB API data into a local cache, then write the slim data/foreverdb-api.json.

    python3 scripts/foreverdb_api.py fetch     download what the site uses (resumable; a few minutes)
    python3 scripts/foreverdb_api.py fetch --full   everything again, item details included (about two hours)
    python3 scripts/foreverdb_api.py slim      write data/foreverdb-api.json from the cache

The API needs a key: set FOREVERDB_API_KEY. The key is sent only to foreverdb.net and
is never written anywhere. Raw answers are cached in tmp/foreverdb-api/ (not committed),
so a rerun only fetches what's missing. ForeverDB asks for a visible link to
https://foreverdb.net wherever its data is shown, at most 60 requests a minute and
10,000 a day; this script stays near one request a second. Run on demand, never during
the build, so publishing never depends on ForeverDB being reachable. When ForeverDB's build
changes, the old cache is moved aside to tmp/foreverdb-api-<old build>/ and the lists (professions,
trainers, classes, gathering, disenchanting) are fetched again, about 50 requests. Each item's details (vendor
prices, categories), one request per item, are copied from the previous build's cache when it has
them and only fetched for new items (decided 11 November: a minor build barely changes them, and
fetching all of them took two hours). An item ForeverDB knew nothing about is asked for again once
item_names.py (no key) has a name for it. The full item list isn't fetched: it's 243 requests and
each item's details already carry its category (22 December). `--full` fetches everything again,
for a big patch. Every run ends with the requests it made and the allowance ForeverDB says is left.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = "https://foreverdb.net/api/v1"
CACHE = ROOT / "tmp/foreverdb-api"
OUT = ROOT / "data/foreverdb-api.json"
AGENT = "Tazdingo data refresh (private fan project; https://faresbn.github.io/Tazdingo/)"
CREDIT = "Data from ForeverDB.net (https://foreverdb.net)"
PAUSE = 1.05
PROFESSIONS = ["alchemy", "blacksmithing", "cooking", "enchanting", "engineering", "first-aid", "fishing",
               "herbalism", "leatherworking", "mining", "skinning", "tailoring"]
GATHERING = ["herbalism", "mining", "skinning", "fishing"]
CLASSES = ["Warrior", "Paladin", "Hunter", "Rogue", "Priest", "Shaman", "Mage", "Warlock", "Druid"]
ITEM_DETAIL = re.compile(r"/items/\d+")
REUSE: Path | None = None   # the previous build's cache, for item details (set by fetch)


class Usage:
    """What this run asked of ForeverDB, and the limits its newest answer stated."""

    def __init__(self) -> None:
        self.requests = self.limited = 0
        self.allowance: dict[str, str] = {}

    def note(self, headers) -> None:
        self.requests += 1
        self.allowance.update({k.lower(): v for k, v in (headers or {}).items()
                               if k.lower().startswith(("x-daily-", "x-ratelimit-"))})

    def report(self) -> None:
        turned_away = f", {self.limited} of them turned away by a limit" if self.limited else ""
        left = "; ".join(f"{k} {v}" for k, v in sorted(self.allowance.items())) or "none stated"
        print(f"ForeverDB API: {self.requests} requests{turned_away}. Allowance: {left}.", flush=True)


USAGE = Usage()


def error_message(error: urllib.error.HTTPError) -> str:
    """ForeverDB's own reason for a refusal, if it gave one."""
    try:
        return json.loads(error.read()).get("error", {}).get("message", "")
    except (ValueError, AttributeError, OSError):
        return ""


def previous_cache(build: str) -> Path | None:
    """The cache of the newest build before this one (tmp/foreverdb-api-<build>/), if any."""
    def version(folder: Path) -> tuple[int, ...]:
        return tuple(int(n) for n in re.findall(r"\d+", folder.name.removeprefix("foreverdb-api-")))
    older = [f for f in CACHE.parent.glob("foreverdb-api-*") if f.is_dir() and version(f) < version(Path(f"foreverdb-api-{build}"))]
    return max(older, key=version, default=None)


def get(path: str, key: str, fresh: bool = False) -> dict:
    """One API answer, from the cache when we already have it (unless `fresh`)."""
    name = path.strip("/").replace("/", "_").replace("?", "_").replace("&", "_").replace("=", "-") + ".json"
    cached = CACHE / name
    if cached.exists() and not fresh:
        return json.loads(cached.read_text())
    if not fresh and REUSE and ITEM_DETAIL.fullmatch(path) and (REUSE / name).is_file():
        CACHE.mkdir(parents=True, exist_ok=True)
        cached.write_text((REUSE / name).read_text())   # the previous build's answer: item details barely change
        return json.loads(cached.read_text())
    for attempt in range(5):
        request = urllib.request.Request(API + path, headers={"User-Agent": AGENT, "X-API-Key": key,
                                                              "Accept": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                USAGE.note(response.headers)
                body = json.loads(response.read())
            break
        except urllib.error.HTTPError as error:
            USAGE.note(error.headers)
            if error.code == 429:
                USAGE.limited += 1
                wait = int(error.headers.get("Retry-After") or 60) + 1
                print(f"ForeverDB API limit reached (HTTP 429) on {path}: {error_message(error) or error.reason} Waiting {wait} s.", flush=True)
                time.sleep(wait)
                continue
            if error.code == 404:
                body = {"data": None, "error": 404}
                break
            if error.code in (401, 403):  # the key itself was refused: retrying won't help, a person must act
                print(f"ForeverDB API refused the key (HTTP {error.code}): {error_message(error) or error.reason}", file=sys.stderr)
                raise SystemExit(3)
            if error.code in (500, 502, 503, 504):  # a busy server (launch day): wait and try again
                time.sleep(15 * (attempt + 1))
                continue
            raise
        except urllib.error.URLError:
            time.sleep(10 * (attempt + 1))
    else:
        raise SystemExit(f"Gave up on {path} after repeated failures")
    CACHE.mkdir(parents=True, exist_ok=True)
    cached.write_text(json.dumps(body))
    time.sleep(PAUSE)
    return body


def pages(path: str, key: str) -> list:
    """Every record of a paged list (100 a page)."""
    records, offset = [], 0
    while True:
        sep = "&" if "?" in path else "?"
        answer = get(f"{path}{sep}limit=100&offset={offset}", key)
        data = answer.get("data")
        rows = data if isinstance(data, list) else (data or {}).get("recipes", [])
        records += rows
        total = (answer.get("meta") or {}).get("total") or 0
        offset += 100
        if not rows or offset >= total:
            return records


def market_items() -> set[int]:
    """Item IDs in our captures, scan records, recipes, crates and notes: the ones whose vendor price we need."""
    sys.path.insert(0, str(ROOT / "scripts"))
    from item_names import wanted_ids
    return wanted_ids(ROOT)


def fetch(key: str, full: bool = False) -> None:
    global REUSE
    old = (CACHE / "meta.json").read_text() if (CACHE / "meta.json").exists() else None
    old_build = (json.loads(old).get("data") or {}).get("build") if old else None
    meta = get("/meta", key, fresh=True)
    if old_build and old_build != meta["data"]["build"]:
        aside = CACHE.with_name(f"foreverdb-api-{old_build}")
        CACHE.rename(aside)
        (aside / "meta.json").write_text(old)  # the folder keeps the answers of the build it's named for
        print(f"ForeverDB's build changed from {old_build}; the old answers are in {aside.relative_to(ROOT)}.")
        meta = get("/meta", key, fresh=True)
    REUSE = None if full else previous_cache(meta["data"]["build"])
    print(f"ForeverDB build {meta['data']['build']}, level cap {meta['data']['levelCap']}"
          + (f"; item details reused from {REUSE.name} where it has them" if REUSE else ""))
    for slug in PROFESSIONS:
        pages(f"/professions/{slug}", key)
    for slug in GATHERING:
        get(f"/gathering/{slug}", key)
    for name in CLASSES:
        get(f"/classes/{name}", key)
    get("/disenchant", key)
    wanted = sorted(market_items())
    names = json.loads((ROOT / "data/items.json").read_text())["names"]
    print(f"Item details for {len(wanted)} items (vendor prices)…")
    for n, item in enumerate(wanted, 1):
        detail = get(f"/items/{item}", key).get("data") or {}
        if not detail.get("class") and str(item) in names:   # blank when saved, but known in the game since
            get(f"/items/{item}", key, fresh=True)
        if n % 100 == 0:
            print(f"  {n}/{len(wanted)}")
    print("Done.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("step", choices=("fetch", "slim"))
    parser.add_argument("--full", action="store_true", help="fetch: every item's details again too (a big patch)")
    args = parser.parse_args()
    if args.step == "fetch":
        key = os.environ.get("FOREVERDB_API_KEY")
        if not key:
            raise SystemExit("Set FOREVERDB_API_KEY first.")
        try:
            fetch(key, full=args.full)
        finally:
            USAGE.report()   # after a failure too: a limit is the likeliest cause
    else:
        from foreverdb_slim import slim  # written once the cached answers' shapes are known
        slim(CACHE, OUT, CREDIT, date.today().isoformat())


if __name__ == "__main__":
    main()
