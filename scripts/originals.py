"""Original saved-variables files, kept as they arrived.

Other addons' files (AllTheThings.lua, ...) arrive through the inbox and are kept in the repository
at data/captures/<environment>/<addon>/<time UTC>.lua, never edited (decided 30 October 2026).

Auctionator's are not kept on main (decided 16 December 2026, replacing the 30 October and
15 December rules for it): each is about 13 MB, they grow, and nothing reads them, since the
extracts in data/market/ hold every price and daily figure. A few are kept on the `originals`
branch, rebuilt as one commit and force-pushed each time, like the `logs` branch:

- anchor days are every Tuesday and Friday (UTC days, as scan days are);
- for each anchor day D, the last original whose scan time is on or before the end of D is kept.
  It may be from an earlier day when D had no scan, and one file can serve two anchor days;
- a day's file is settled only once a scan from after D arrives;
- files are kept for the anchor days within the last 30 days, counting back from the newest scan;
  if that leaves fewer than 5 files, the last 5 anchor files are kept instead.

The Mac keeps the branch's clone and the newest original (which a later scan may settle as the
next anchor day's) outside the repository and iCloud, in ~/Library/Application Support/Tazdingo/
(originals-branch/ and originals-pending/), both created on first use. The website never serves a
.lua (build.py refuses one).

    python3 scripts/originals.py FILE...     put these Auctionator originals through the rule and
                                             publish the originals branch (--no-push: the clone only)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORIGINALS = Path("data/captures")
BRANCH = "originals"                      # the only branch this module force-pushes
ANCHOR_WEEKDAYS = (1, 4)                  # Tuesday and Friday (date.weekday(): Monday is 0)
WINDOW = timedelta(days=30)               # anchor days within this of the newest scan are kept
MINIMUM = 5                               # ...or the last 5 anchor files, if the window holds fewer
SUPPORT = Path.home() / "Library/Application Support/Tazdingo"
CLONE = SUPPORT / "originals-branch"      # a clone of only the originals branch, outside iCloud
PENDING = SUPPORT / "originals-pending"   # the newest original, kept between imports
ENVIRONMENT = "forever"                  # the originals branch holds Forever's Auctionator files
NAME = re.compile(r"(\d{4}-\d{2}-\d{2}T\d{4}Z)(?:-v(\d+))?\.lua")


def addon_slug(name: str) -> str:
    """'AllTheThings.lua' or 'AllTheThings' → 'allthethings'."""
    stem = name[:-4] if name.lower().endswith(".lua") else name
    slug = re.sub(r"[^a-z0-9]+", "-", stem.lower()).strip("-")
    if not slug:
        raise ValueError(f"{name!r} isn't an addon's file name")
    return slug


def moment(timestamp: int) -> str:
    return datetime.fromtimestamp(timestamp, timezone.utc).strftime("%Y-%m-%dT%H%MZ")


def original_path(root: Path, environment: str, addon: str, timestamp: int) -> Path:
    return root / ORIGINALS / environment / addon_slug(addon) / f"{moment(timestamp)}.lua"


def keep(root: Path, source: Path, environment: str, addon: str, timestamp: int) -> Path:
    """Copy `source` into the repository; a second, different file for the same minute gets a
    numbered name, and the same file twice is kept once."""
    target = original_path(root, environment, addon, timestamp)
    body = source.read_bytes()
    n = 1
    while target.exists():
        if target.read_bytes() == body:
            return target
        n += 1
        target = target.with_name(f"{target.stem.split('-v')[0]}-v{n}.lua")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    return target


# --- Which Auctionator originals are kept --------------------------------------------------------

def order(name: str) -> tuple[datetime, int]:
    """A kept file's scan time (to the minute) and version: '2026-12-11T1528Z-v2.lua' came after
    '2026-12-11T1528Z.lua', the same scan saved again."""
    match = NAME.fullmatch(name)
    if not match:
        raise ValueError(f"{name!r} isn't named by its scan time (YYYY-MM-DDTHHMMZ.lua)")
    return datetime.strptime(match[1], "%Y-%m-%dT%H%MZ").replace(tzinfo=timezone.utc), int(match[2] or 1)


def anchor_files(names) -> dict[date, str]:
    """Every anchor day from the first file's day to the newest file's day, with the file that
    serves it: the last one scanned on or before the end of that day."""
    files = sorted(set(names), key=order)
    if not files:
        return {}
    served, i = {}, -1
    day, last = order(files[0])[0].date(), order(files[-1])[0].date()
    while day <= last:
        while i + 1 < len(files) and order(files[i + 1])[0].date() <= day:
            i += 1
        if day.weekday() in ANCHOR_WEEKDAYS and i >= 0:
            served[day] = files[i]
        day += timedelta(days=1)
    return served


def select(names) -> dict[str, list[date]]:
    """The files the rule keeps, oldest first, each with the anchor days it serves."""
    files = sorted(set(names), key=order)
    if not files:
        return {}
    served = anchor_files(files)
    start = (order(files[-1])[0] - WINDOW).date()
    in_window = {day: name for day, name in served.items() if day >= start}
    if len(set(in_window.values())) < MINIMUM:
        last = sorted(set(served.values()), key=order)[-MINIMUM:]
        in_window = {day: name for day, name in served.items() if name in last}
    kept: dict[str, list[date]] = {}
    for day, name in sorted(in_window.items()):
        kept.setdefault(name, []).append(day)
    return dict(sorted(kept.items(), key=lambda item: order(item[0])))


# --- The originals branch (the logs branch's pattern: scripts/combat_logs.py) ---------------------

def git(folder: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True)
    if check and result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result


def checkout(out: Path, repo: Path = ROOT, branch: str = BRANCH) -> None:
    """A clone of only the originals branch at out (outside iCloud), created on first use."""
    guard(branch)
    if (out / ".git").is_dir():
        git(out, "fetch", "-q", "origin", branch, check=False)
        return
    url = git(repo, "remote", "get-url", "origin").stdout.strip()
    out.parent.mkdir(parents=True, exist_ok=True)
    if git(repo, "ls-remote", "--exit-code", "--heads", "origin", branch, check=False).returncode == 0:
        subprocess.run(["git", "clone", "-q", "--single-branch", "--branch", branch, url, str(out)], check=True, capture_output=True)
    else:
        out.mkdir(parents=True, exist_ok=True)
        git(out, "init", "-q")
        git(out, "remote", "add", "origin", url)
        git(out, "checkout", "-q", "--orphan", branch)
    for key in ("user.name", "user.email"):   # commit as the main repository does (its private address)
        value = git(repo, "config", key, check=False).stdout.strip()
        if value:
            git(out, "config", key, value)


def publish(out: Path, branch: str = BRANCH, push: bool = True) -> str:
    """Replace the branch with one commit of what's in out and force-push it: no history is kept.
    Returns "unchanged" or the new commit. A commit whose push failed is pushed next time."""
    guard(branch)
    head = git(out, "rev-parse", "--verify", "-q", "HEAD", check=False).stdout.strip()
    pushed = git(out, "rev-parse", "--verify", "-q", f"refs/remotes/origin/{branch}", check=False).stdout.strip()
    if not git(out, "status", "--porcelain").stdout.strip() and head and (head == pushed or not push):
        return "unchanged"
    if git(out, "status", "--porcelain").stdout.strip() or not head:
        git(out, "checkout", "-q", "--orphan", f"{branch}-new")
        git(out, "add", "-A")
        git(out, "commit", "-q", "-m", "Auctionator originals for Tuesdays and Fridays (no history kept: see README.md)")
        git(out, "branch", "-D", branch, check=False)
        git(out, "branch", "-m", branch)
    if push:
        git(out, "push", "-q", "--force", "origin", f"{branch}:{branch}")
        git(out, "update-ref", f"refs/remotes/origin/{branch}", "HEAD")
    git(out, "reflog", "expire", "--expire=now", "--all", check=False)
    git(out, "gc", "-q", "--prune=now", check=False)
    return git(out, "rev-parse", "--short", "HEAD").stdout.strip()


def guard(branch: str) -> None:
    if branch != BRANCH:
        raise ValueError(f"the originals are force-pushed to the {BRANCH} branch only, never {branch!r}")


README = """# Auctionator originals

Auctionator's saved-variables files (Auctionator.lua), exactly as the game wrote them, for
Tuesdays and Fridays. This branch is rebuilt as one commit and force-pushed each time: it keeps no
history. The prices and daily figures in these files are also in `main`'s `data/market/`.

- Anchor days are every Tuesday and Friday (UTC days).
- For each anchor day, the last file whose scan time is on or before the end of that day is kept.
  It may be from an earlier day when that day had no scan, and one file can serve two days.
- The newest anchor day's file is settled once a scan from after that day arrives.
- Anchor days within the last 30 days of the newest scan are kept; if that leaves fewer than 5
  files, the last 5 anchor files are kept instead.

Files are named by their newest scan time (UTC); `-v2` is the same scan saved again later.

| File | Serves |
|---|---|
"""


def write_readme(out: Path, kept: dict[str, list[date]]) -> None:
    rows = [f"| `{name}` | {', '.join(f'{d:%a %d %b %Y}' for d in days)} |" for name, days in reversed(kept.items())]
    (out / "README.md").write_text(README + "\n".join(rows) + "\n", encoding="utf-8")


def copy_whole(source: Path, target: Path) -> None:
    partial = target.with_name(target.name + ".partial")
    shutil.copyfile(source, partial)
    os.replace(partial, target)


def arrange(sources: dict[str, Path], out: Path, pending: Path) -> dict:
    """Lay out the branch's clone and the pending folder from every candidate file (name → where it
    is now): the clone gets the files the rule keeps, the pending folder only the newest. Every copy
    is made before anything is removed."""
    kept = select(sources)
    newest = max(sources, key=order)
    out.mkdir(parents=True, exist_ok=True)
    pending.mkdir(parents=True, exist_ok=True)
    for name, target in [(name, out / name) for name in kept] + [(newest, pending / newest)]:
        if sources[name].resolve() != target.resolve():
            copy_whole(sources[name], target)
    for path in out.glob("*.lua"):
        if path.name not in kept:
            path.unlink()
    for path in pending.iterdir():
        if path.name != newest:
            path.unlink()
    write_readme(out, kept)
    return {"kept": list(kept), "pending": newest}


def keep_originals(files: dict[str, Path], out: Path = CLONE, pending: Path = PENDING, repo: Path = ROOT,
                   push: bool = True) -> dict:
    """Put new Auctionator originals (name by scan time → file) through the rule, with the files
    already on the branch and the one pending, then publish the branch (one commit, force-pushed).
    A new file with the name of one already kept is the same scan saved again, and replaces it."""
    for name in files:
        order(name)   # refuses a file not named by its scan time
    checkout(out, repo)
    sources = {p.name: p for p in out.glob("*.lua") if NAME.fullmatch(p.name)}
    sources.update({p.name: p for p in pending.glob("*.lua") if NAME.fullmatch(p.name)} if pending.is_dir() else {})
    sources.update(files)
    report = arrange(sources, out, pending)
    report["published"] = publish(out, push=push)
    return report


def keep_scan(source: Path, timestamp: int, out: Path = CLONE, pending: Path = PENDING, repo: Path = ROOT,
              push: bool = True) -> dict:
    """Keep a newly imported Auctionator.lua (scripts/ingest.py), named by its newest scan time."""
    return keep_originals({f"{moment(timestamp)}.lua": source}, out, pending, repo, push)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Keep Auctionator originals on the originals branch (Tuesdays and Fridays).")
    parser.add_argument("files", type=Path, nargs="+", help="originals named by scan time, e.g. 2026-12-15T2023Z.lua")
    parser.add_argument("--out", type=Path, default=CLONE, help="the originals branch's clone (outside iCloud)")
    parser.add_argument("--pending", type=Path, default=PENDING, help="where the newest original waits for the next scan")
    parser.add_argument("--no-push", action="store_true", help="arrange and commit the clone, but don't push")
    args = parser.parse_args()
    print(json.dumps(keep_originals({p.name: p for p in args.files}, args.out, args.pending, push=not args.no_push), indent=2))
