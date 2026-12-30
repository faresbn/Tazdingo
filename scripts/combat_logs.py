"""File the game's combat logs on the repository's logs branch: instance runs in full but compact, open world as summaries of our own characters.

WoW writes one WoWCombatLog-<date>_<time>.txt per logging session in _forever_/Logs. For each one
that has stopped changing:

- **Instance runs** (dungeons, raids, battlegrounds: any zone whose instance ID isn't a continent)
  are cut out from the line entering the instance to the line leaving it, behind the log's
  COMBAT_LOG_VERSION header, and written by combat_fights.py as a folder: a report, every event of
  every pull and boss fight for every player in short form, and the exact original compressed, which
  uploads to Warcraft Logs once unzipped. A short trip out and back (a corpse run) stays in the run.
- **Open world** is summarised for our own characters and their pets only: every fight, damage
  done and taken by ability, healing, resources, casts, failed casts, kills and deaths. Other
  players appear only as "another player"; nothing else about them is kept.

They live on the `logs` branch, not main (decided 11 November): a clone of only that branch, outside
iCloud, is filled and then pushed as a single commit with --force, so GitHub keeps no history of old
logs. <character>/<date>/ holds a day's runs and an index.md (each run's encounters and their files);
README.md tells a reader how to use the branch and lists everything on it; sources.json records which
game logs were filed. Per character it keeps the last 14 days or the last 10 logs, whichever is more,
level 60 included (since 23 December). Game logs are deleted from the game's folder after a week,
only once the pushed branch has everything they wrote. Characters are named by the same labels as
data/characters.json (scripts/characters.py), read from ForeverDB.lua.

With --characters it also writes characters.md on the branch: each character's status (level, gear, talents,
professions, reputations) as scripts/characters.py reads it, so it's published minutes after the game saves,
without waiting for the website's checks.

Run on the player's Mac (the watcher runs it). Usage:
    python3 scripts/combat_logs.py <_forever_/Logs folder> <ForeverDB.lua> --out <logs branch clone>
        [--characters [--oneforall <OneForAll.lua>]] [--no-push]
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import subprocess
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

from characters import labels as character_labels, load as load_foreverdb
from combat_fights import FORMAT, write_run

ROOT = Path(__file__).resolve().parents[1]
CONTINENTS = {0, 1}           # Eastern Kingdoms and Kalimdor: open world. Every other instance ID is an instance.
SETTLED = 30 * 60             # a game log changed in the last 30 minutes may still be written to
KEEP_DAYS = 7                 # filed game logs older than this are deleted from the game's folder
MIN_LINES = 100               # a shorter "run" is a login or logout inside an instance, with no fighting
MERGE_GAP = timedelta(minutes=10)   # a trip out of an instance shorter than this stays in the run
FIGHT_GAP = timedelta(seconds=6)    # no damage to or from us for this long ends an open-world fight
BRANCH = "logs"               # the branch the logs live on, rebuilt as one commit each time
RETAIN_DAYS, RETAIN_COUNT = 14, 10   # per character: the last 14 days or the last 10 logs, whichever keeps more
MINE = 0x1                    # unit flag: ours (the logging character, its pet and guardians)
GROUP = 0x7                   # mine, party or raid
PLAYER = 0x400

DAMAGE = {"SPELL_DAMAGE", "SPELL_PERIODIC_DAMAGE", "RANGE_DAMAGE", "DAMAGE_SHIELD", "SPELL_BUILDING_DAMAGE"}
MISSED = {"SPELL_MISSED", "SPELL_PERIODIC_MISSED", "RANGE_MISSED", "DAMAGE_SHIELD_MISSED", "SWING_MISSED"}
HEALS = {"SPELL_HEAL", "SPELL_PERIODIC_HEAL"}
ENERGIZE = {"SPELL_ENERGIZE", "SPELL_PERIODIC_ENERGIZE"}
POWER = {0: "mana", 1: "rage", 2: "focus", 3: "energy", 6: "runic power"}


# --- Reading lines -------------------------------------------------------------------------------

def stamp(line: bytes) -> datetime | None:
    head = line.split(b"  ", 1)[0].decode("ascii", "replace")
    try:
        return datetime.strptime(head, "%m/%d/%Y %H:%M:%S.%f")
    except ValueError:
        return None


def fields(line: bytes) -> list[str]:
    body = line.split(b"  ", 1)
    if len(body) < 2:
        return []
    return next(csv.reader([body[1].decode("utf-8", "replace").rstrip("\r\n")]), [])


def number(value: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def flags(value: str) -> int:
    try:
        return int(value, 16)
    except (TypeError, ValueError):
        return 0


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "unknown"


# --- Splitting a game log into instance runs and open world --------------------------------------

def zones(lines: list[bytes]) -> list[tuple[int, int, str, int]]:
    """Every ZONE_CHANGE: (line index, instance ID, zone name, difficulty)."""
    out = []
    for i, line in enumerate(lines):
        if b"  ZONE_CHANGE," in line:
            f = fields(line)
            if len(f) >= 4:
                out.append((i, int(number(f[1])), f[2], int(number(f[-1]))))
    return out


def runs(lines: list[bytes]) -> list[dict]:
    """Instance runs as line ranges [start, end), merged across a short trip out. A zone is an instance when its
    instance ID isn't a continent, the game gives it a difficulty, or a boss fight starts in it: Forever logs some
    dungeons (Razorfen Kraul, 11 November) with the continent's ID and no difficulty."""
    marks = zones(lines)
    spans = []
    for n, (i, instance, name, difficulty) in enumerate(marks):
        end = marks[n + 1][0] if n + 1 < len(marks) else len(lines)
        boss = any(b"  ENCOUNTER_START," in lines[j] for j in range(i, end))
        if instance in CONTINENTS and not difficulty and not boss:
            continue
        key = instance if instance not in CONTINENTS else name
        if spans and spans[-1]["instance"] == key and spans[-1]["end"] == i:
            spans[-1]["end"] = end
        else:
            spans.append({"instance": key, "start": i, "end": end, "names": []})
        spans[-1]["names"].append((difficulty, name))
    merged: list[dict] = []
    for span in spans:
        if merged and merged[-1]["instance"] == span["instance"]:
            left, back = stamp(lines[merged[-1]["end"] - 1]), stamp(lines[span["start"]])
            if left and back and back - left <= MERGE_GAP:
                merged[-1]["end"] = span["end"]
                merged[-1]["names"] += span["names"]
                continue
        merged.append(span)
    merged = [s for s in merged if s["end"] - s["start"] >= MIN_LINES]
    for span in merged:   # the instance's own name: the zone line with the highest difficulty, the last if tied
        span["name"] = max(enumerate(span["names"]), key=lambda x: (x[1][0], x[0]))[1][1]
    return merged


def header_before(lines: list[bytes], index: int) -> bytes | None:
    for i in range(index, -1, -1):
        if b"  COMBAT_LOG_VERSION," in lines[i]:
            return lines[i]
    return None


PLAYER_UNIT = re.compile(rb'(Player-\d+-[0-9A-F]+),"([^"]*)",(0x[0-9a-fA-F]+)')


def players(lines: list[bytes]) -> tuple[set[str], dict[str, str]]:
    """(our own player IDs, {player ID: name} for everyone in our group) seen in these lines."""
    own, group = set(), {}
    for line in lines:
        for guid, name, flag in PLAYER_UNIT.findall(line):
            value = int(flag, 16)
            if value & PLAYER and value & GROUP:
                group[guid.decode()] = name.decode("utf-8", "replace")
                if value & MINE:
                    own.add(guid.decode())
    return own, group


# --- Open-world summary ---------------------------------------------------------------------------

class Ledger:
    """One character's open-world activity in one game log."""

    def __init__(self, label: str):
        self.label = label
        self.fights: list[dict] = []
        self.fight: dict | None = None
        self.done = defaultdict(lambda: {"hits": 0, "crits": 0, "total": 0.0, "max": 0.0, "misses": Counter()})
        self.taken = defaultdict(lambda: {"hits": 0, "total": 0.0, "max": 0.0})
        self.avoided = Counter()
        self.healed = defaultdict(lambda: {"casts": 0, "total": 0.0, "over": 0.0})
        self.healed_by_others = Counter()
        self.buffs_from_others = Counter()
        self.gained = Counter()
        self.casts = Counter()
        self.failed = Counter()
        self.interrupts = Counter()
        self.dispels = Counter()
        self.kills = Counter()
        self.deaths: list[dict] = []
        self.recent_hits: list[str] = []
        self.zones = Counter()
        self.first = self.last = None
        self.zone = ""

    # a fight: our damage done or taken with no gap over FIGHT_GAP
    def touch(self, when: datetime):
        if self.fight is None or when - self.fight["end"] > FIGHT_GAP:
            self.fight = {"start": when, "end": when, "zone": self.zone, "done": 0.0,
                          "taken": 0.0, "healed": 0.0, "kills": Counter(), "died": False, "targets": set(), "foes": {}}
            self.fights.append(self.fight)
        self.fight["end"] = when

    def summary(self) -> str:
        fought = sum(max((f["end"] - f["start"]).total_seconds(), 1) for f in self.fights)
        done = sum(v["total"] for v in self.done.values())
        taken = sum(v["total"] for v in self.taken.values())
        heal = sum(v["total"] for v in self.healed.values())
        span = f"{self.first:%H:%M}–{self.last:%H:%M}" if self.first else ""
        out = [f"# {self.label}: open world, {self.first:%-d %B %Y} {span}", "",
               "Our character and pet only, from the game's combat log (game clock). Other players appear only as "
               "\"another player\". Damage is what landed, overkill excluded.", "",
               "## Totals", "",
               f"- Time in combat: {fought / 60:.1f} minutes over {len(self.fights)} fights; "
               f"zones: {', '.join(f'{z} ({n})' for z, n in self.zones.most_common())}.",
               f"- Damage done: {done:,.0f} ({done / fought if fought else 0:.1f} per second in combat). "
               f"Damage taken: {taken:,.0f}. Healing done: {heal:,.0f}.",
               f"- Kills: {sum(self.kills.values())} ({', '.join(f'{n} {k}' for k, n in self.kills.most_common(12))})."
               if self.kills else "- Kills: none.",
               f"- Deaths: {len(self.deaths)}."]
        if self.gained:
            out.append("- Resources gained: " + ", ".join(f"{s} {n:,.0f}" for s, n in self.gained.most_common()) + ".")
        out += ["", "## Damage done", "", "| Ability | Hits | Crit % | Total | Share | Biggest | Misses |", "|---|---|---|---|---|---|---|"]
        for name, v in sorted(self.done.items(), key=lambda kv: -kv[1]["total"]):
            out.append(f"| {name} | {v['hits']} | {100 * v['crits'] / v['hits'] if v['hits'] else 0:.0f} | {v['total']:,.0f} | "
                       f"{100 * v['total'] / done if done else 0:.0f}% | {v['max']:,.0f} | "
                       f"{', '.join(f'{k.lower()} {n}' for k, n in v['misses'].most_common()) or '–'} |")
        out += ["", "## Damage taken", "", "| From | Hits | Total | Biggest |", "|---|---|---|---|"]
        for name, v in sorted(self.taken.items(), key=lambda kv: -kv[1]["total"])[:25]:
            out.append(f"| {name} | {v['hits']} | {v['total']:,.0f} | {v['max']:,.0f} |")
        if self.avoided:
            out += ["", "Avoided: " + ", ".join(f"{k.lower()} {n}" for k, n in self.avoided.most_common()) + "."]
        if self.healed or self.healed_by_others:
            out += ["", "## Healing", "", "| Spell | Casts or ticks | Healed | Overhealed |", "|---|---|---|---|"]
            out += [f"| {s} | {v['casts']} | {v['total']:,.0f} | {v['over']:,.0f} |" for s, v in
                    sorted(self.healed.items(), key=lambda kv: -kv[1]["total"])]
            if self.healed_by_others:
                out += ["", "From another player: " + ", ".join(f"{s} {n:,.0f}" for s, n in self.healed_by_others.most_common()) + "."]
        out += ["", "## Casts", "", ", ".join(f"{s} {n}" for s, n in self.casts.most_common()) or "None."]
        if self.failed:
            out += ["", "Failed casts: " + "; ".join(f"{s}: {n}" for s, n in self.failed.most_common(15)) + "."]
        if self.interrupts or self.dispels:
            out += ["", "Interrupted: " + (", ".join(f"{s} {n}" for s, n in self.interrupts.most_common()) or "none")
                    + ". Dispelled: " + (", ".join(f"{s} {n}" for s, n in self.dispels.most_common()) or "none") + "."]
        if self.buffs_from_others:
            out += ["", "Buffs from another player: " + ", ".join(f"{s} {n}" for s, n in self.buffs_from_others.most_common()) + "."]
        if self.deaths:
            out += ["", "## Deaths", ""]
            for d in self.deaths:
                out.append(f"- {d['time']} in {d['zone']}: last hits taken, oldest first: {'; '.join(d['hits']) or 'none recorded'}.")
        out += ["", "## Fights", "", "| # | Start | Zone | Enemies | Seconds | Damage done | Per second | Taken | Healed | Kills |",
                "|---|---|---|---|---|---|---|---|---|---|"]
        for n, f in enumerate(self.fights, 1):
            secs = max((f["end"] - f["start"]).total_seconds(), 1)
            enemies = ", ".join(f"{k} ×{v}" if v > 1 else k for k, v in Counter(f["foes"].values()).most_common(4))
            out.append(f"| {n} | {f['start']:%H:%M:%S} | {f['zone']} | {enemies} | {secs:.0f} | {f['done']:,.0f} | "
                       f"{f['done'] / secs:.1f} | {f['taken']:,.0f} | {f['healed']:,.0f} | "
                       f"{sum(f['kills'].values())}{' (died)' if f['died'] else ''} |")
        return "\n".join(out) + "\n"


def open_world(lines: list[bytes], skip: list[tuple[int, int]], names: dict[str, str]) -> dict[str, Ledger]:
    """{own player ID: Ledger} for the lines outside instance runs."""
    inside = bytearray(len(lines))
    for start, end in skip:
        inside[start:end] = b"\x01" * (end - start)
    ledgers: dict[str, Ledger] = {}
    owner_of: dict[str, str] = {}   # our pets and guardians → their owner (our player ID)
    current_player = None
    zone = ""

    def ours(guid: str, flag: int) -> str | None:
        if guid in ledgers or (guid.startswith("Player-") and flag & MINE and flag & PLAYER):
            return guid
        if flag & MINE:
            return owner_of.get(guid) or current_player
        return None

    for i, line in enumerate(lines):
        if inside[i]:
            continue
        if b"  ZONE_CHANGE," in line:
            zone = fields(line)[2] if len(fields(line)) > 2 else zone
            continue
        if b"0x" not in line:
            continue
        f = fields(line)
        if len(f) < 9:
            continue
        event, src, src_name, src_flags, dst, dst_name, dst_flags = f[0], f[1], f[2], flags(f[3]), f[5], f[6], flags(f[7])
        src_own, dst_own = ours(src, src_flags), ours(dst, dst_flags)
        if event == "UNIT_DIED" and not dst_own:
            when = stamp(line)
            for book in ledgers.values():
                if book.fight and dst in book.fight["targets"] and when and when - book.fight["end"] <= FIGHT_GAP * 2:
                    book.kills[dst_name] += 1
                    book.fight["kills"][dst_name] += 1
            continue
        if not (src_own or dst_own):
            continue
        for guid, flag in ((src, src_flags), (dst, dst_flags)):
            if guid.startswith("Player-") and flag & MINE and flag & PLAYER and guid not in ledgers:
                ledgers[guid] = Ledger(names.get(guid, guid))
        if src.startswith("Player-") and src_flags & MINE:
            current_player = src
        player = src_own if src_own else dst_own
        if player not in ledgers:
            continue
        book = ledgers[player]
        when = stamp(line)
        if when is None:
            continue
        book.zone = zone
        book.first = book.first or when
        book.last = when
        if event == "SPELL_SUMMON" and src_own:
            owner_of[dst] = player
            continue
        if event == "SWING_DAMAGE_LANDED":
            continue   # the same hit as SWING_DAMAGE, seen from the target
        other = ("another player" if (dst if src_own else src).startswith("Player-") else (dst_name if src_own else src_name))
        actor = "" if src == player else f" (pet {src_name})"   # a pet's or guardian's own line

        if event in DAMAGE or event == "SWING_DAMAGE" or event == "ENVIRONMENTAL_DAMAGE":
            if event == "SWING_DAMAGE":
                spell, amount, overkill, crit = "Melee", number(f[28]), number(f[30]), f[35] == "1"
            elif event == "ENVIRONMENTAL_DAMAGE":
                spell, amount, overkill, crit = f[28].title(), number(f[29]), number(f[31]), False
            else:
                spell, amount, overkill, crit = f[10], number(f[31]), number(f[33]), f[38] == "1"
            landed = amount - max(overkill, 0)
            book.touch(when)
            if src_own and not dst_own:
                v = book.done[spell + actor]
                v["hits"] += 1; v["crits"] += crit; v["total"] += landed; v["max"] = max(v["max"], landed)
                book.fight["done"] += landed
                book.fight["targets"].add(dst)
                book.fight["foes"][dst] = other
            elif dst_own and not src_own:
                source = "the environment" if event == "ENVIRONMENTAL_DAMAGE" else other
                v = book.taken[f"{source}: {spell}"]
                v["hits"] += 1; v["total"] += landed; v["max"] = max(v["max"], landed)
                book.fight["taken"] += landed
                if event != "ENVIRONMENTAL_DAMAGE":
                    book.fight["foes"][src] = other
                if dst == player:
                    book.recent_hits = (book.recent_hits + [f"{source} {spell} {landed:,.0f}{' (crit)' if crit else ''}"])[-5:]
        elif event in MISSED:
            kind = f[9] if event == "SWING_MISSED" else (f[12] if len(f) > 12 else "MISS")
            spell = "Melee" if event == "SWING_MISSED" else f[10]
            book.touch(when)
            if src_own and not dst_own:
                book.done[spell + actor]["misses"][kind] += 1
            elif dst_own and not src_own:
                book.avoided[kind] += 1
        elif event in HEALS:
            amount, over = number(f[31]), number(f[33])
            if src_own:
                v = book.healed[f[10] + actor]
                v["casts"] += 1; v["total"] += amount - over; v["over"] += over
                if book.fight and when - book.fight["end"] <= FIGHT_GAP:
                    book.fight["healed"] += amount - over
            elif dst_own:
                book.healed_by_others[f[10]] += amount - over
        elif event in ENERGIZE and dst_own:
            book.gained[f"{POWER.get(int(number(f[33])), 'power')} from {f[10]}"] += number(f[31])
        elif event == "SPELL_CAST_SUCCESS" and src_own:
            book.casts[f[10] + actor] += 1
        elif event == "SPELL_CAST_FAILED" and src_own:
            book.failed[f"{f[10]} ({f[12]})" if len(f) > 12 else f[10]] += 1
        elif event == "SPELL_INTERRUPT" and src_own and len(f) > 13:
            book.interrupts[f[13]] += 1
        elif event == "SPELL_DISPEL" and src_own and len(f) > 13:
            book.dispels[f[13]] += 1
        elif event == "SPELL_AURA_APPLIED" and dst_own and not src_own and src.startswith("Player-") and len(f) > 12 and f[12] == "BUFF":
            book.buffs_from_others[f[10]] += 1
        elif event == "UNIT_DIED" and dst == player:
            book.deaths.append({"time": f"{when:%H:%M:%S}", "zone": zone, "hits": book.recent_hits})
            book.recent_hits = []
            if book.fight:
                book.fight["died"] = True
    for book in ledgers.values():
        for fight in book.fights:
            book.zones[fight["zone"]] += 1
        book.zones = Counter({z: n for z, n in book.zones.items() if n and z})
    return {k: v for k, v in ledgers.items() if v.fights}



# --- Filing ---------------------------------------------------------------------------------------

def paths(entry: dict) -> list[str]:
    """Every file an entry wrote (an instance run has several)."""
    return entry.get("files") or [entry["file"]]


def remove(entry: dict, out: Path) -> None:
    for name in paths(entry):
        (out / name).unlink(missing_ok=True)
    folder = (out / entry["file"]).parent
    if entry.get("files") and folder.is_dir() and not any(folder.iterdir()):
        folder.rmdir()


def write_instance(text: list[bytes], folder: Path, out: Path, character: str, place: str, own: set[str],
                   group: dict[str, str], source: str) -> dict:
    """One instance run as a folder of files, and its entry for sources.json. text starts with the log's header."""
    first, last = next(filter(None, map(stamp, text[1:])), None) or stamp(text[0]), stamp(text[-1])
    run = write_run(text, folder, place, own)
    base = folder.parent.relative_to(out)
    return {"kind": "instance", "character": character, "date": f"{first:%Y-%m-%d}", "place": place,
            "start": f"{first:%H:%M}", "end": f"{last or first:%H:%M}", "bytes": sum(map(len, text)), "lines": len(text),
            "stored": run["stored"], "encounters": run["encounters"], "pulls": run["pulls"],
            **({} if run["checked"] else {"unchecked": True}),
            "players": sorted(n for g, n in group.items() if g not in own), "source": source,
            "file": (base / folder.name / "report.md").as_posix(), "files": [(base / f).as_posix() for f in run["files"]]}


def file_log(path: Path, out: Path, label_of: dict[str, str]) -> list[dict]:
    """File one game log into out (the logs branch's folder). Returns what was written."""
    lines = path.read_bytes().splitlines(keepends=True)
    written = []
    taken: set[Path] = set()

    def place(folder: Path, name: str, ext: str = "") -> Path:
        target = folder / f"{name}{ext}"
        n = 2
        while target in taken or target.exists():
            target = folder / f"{name}-{n}{ext}"
            n += 1
        taken.add(target)
        return target

    def who(own: set[str], group: dict[str, str]) -> str:
        guid = sorted(own)[0] if own else None
        return label_of.get(guid) or (group.get(guid, "").split("-")[0] if guid else "") or "Unknown character"

    spans = runs(lines)
    for span in spans:
        body = lines[span["start"]:span["end"]]
        own, group = players(body)
        character = who(own, group)
        first = stamp(body[0]) or stamp(lines[0])
        header = header_before(lines, span["start"])
        text = ([header] if header and not body[0].count(b"  COMBAT_LOG_VERSION,") else []) + body
        folder = place(out / slug(character) / f"{first:%Y-%m-%d}", f"{first:%H%M}-{slug(span['name'])}")
        written.append(write_instance(text, folder, out, character, span["name"], own, group, path.name))
    names = players(lines)[1]
    for guid, book in open_world(lines, [(s["start"], s["end"]) for s in spans], names).items():
        book.label = label_of.get(guid) or names.get(guid, "").split("-")[0] or "Unknown character"
        target = place(out / slug(book.label) / f"{book.first:%Y-%m-%d}", f"{book.first:%H%M}-open-world", ".md")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(book.summary(), encoding="utf-8")
        written.append({"kind": "open world", "character": book.label, "date": f"{book.first:%Y-%m-%d}",
                        "place": ", ".join(book.zones) or "open world", "start": f"{book.first:%H:%M}", "end": f"{book.last:%H:%M}",
                        "fights": len(book.fights), "deaths": len(book.deaths), "file": target.relative_to(out).as_posix(),
                        "source": path.name})
    return written


def convert(record: dict, out: Path) -> list[str]:
    """Rewrite runs filed before 23 December (one .txt, exactly as the game wrote it) in the compact form."""
    converted = []
    for source in record["sources"].values():
        for n, entry in enumerate(source.get("written", [])):
            old = out / entry["file"]
            if entry["kind"] != "instance" or entry.get("files") or entry.get("expired") or entry.get("local_only") or not old.is_file():
                continue
            text = old.read_bytes().splitlines(keepends=True)
            own, group = players(text)
            new = write_instance(text, old.with_suffix(""), out, entry["character"], entry["place"], own, group, entry["source"])
            source["written"][n] = {**new, **{k: entry[k] for k in ("date", "start", "end")}}
            old.unlink()
            converted.append(entry["file"])
    return converted


def retain(record: dict, out: Path, today: datetime) -> list[str]:
    """Per character, keep the last RETAIN_DAYS days or the last RETAIN_COUNT logs, whichever keeps more; remove the
    rest from the branch (marked "expired" in sources.json)."""
    by_character = defaultdict(list)
    for source in record["sources"].values():
        for e in source.get("written", []):
            if not e.get("expired") and not e.get("local_only"):
                by_character[e["character"]].append(e)
    cutoff = (today - timedelta(days=RETAIN_DAYS)).strftime("%Y-%m-%d")
    removed = []
    for items in by_character.values():
        items.sort(key=lambda e: (e["date"], e["start"], e["file"]), reverse=True)
        for e in items[RETAIN_COUNT:]:
            if e["date"] < cutoff:
                remove(e, out)
                e["expired"] = today.strftime("%Y-%m-%d")
                removed.append(e["file"])
    return removed


# --- Indexes and the guide ------------------------------------------------------------------------

GUIDE = """# Combat logs: start here

What's here, for reading and discussing performance. Everything is from the game's own combat log (advanced logging),
filed automatically from the player's own computer. Times are the game's clock (the player's local time). Characters
are named by labels (race and class, never names), as in `characters.md` on this branch.

This is the repository's `{branch}` branch. Every path below is relative to it:
https://raw.githubusercontent.com/faresbn/Tazdingo/{branch}/<path> (browse: https://github.com/faresbn/Tazdingo/tree/{branch}).
{characters}

**What's kept:** for each character, the last 14 days or the last 10 logs, whichever is more; older ones are removed,
and the branch keeps no history.

## Two kinds of record

- **Instance runs** (a folder, `<time>-<instance>/`): one dungeon, raid or battleground visit, every player included.
  - `report.md`: damage, healing and tanking for everyone with boss and trash apart, every boss fight and trash pull with
    its DPS, each player's abilities and debuff uptime, healing spells, and deaths. **Start here.**
  - `players.md`: each player's stats, item level, talents, gear and buffs at the boss fights.
  - `01-trash.txt`, `02-boss-<name>-<kill or wipe>.txt`, ...: every event in order. Long ones are in parts of about 100 KB.
  - `original.txt.gz`: the log exactly as the game wrote it. Unzipped, it uploads to Warcraft Logs.
- **Open world** (`<time>-open-world.md`): a summary of one logging session outside instances, for our own character
  and pet only: totals, damage done and taken by ability, healing, resources, casts and failed casts, kills, deaths
  with the hits that caused them, and every fight. Other players appear only as "another player".

## How to use this folder efficiently

1. Find the day below and open its `index.md`: it lists each run with its bosses and links to its report.
2. Open the run's `report.md`. It answers most questions: who did what, on bosses or on trash, and where each fight is.
3. For why something happened (a rotation, a death, a tank's cooldowns, a healer's mana), open the one fight file the
   report names. If it's in parts, open them in order; each can be read alone.
4. To count or time something across many fights, ask the player to attach the files so they can be analysed with code.
   Never estimate numbers you haven't read.

**Comparing players:** per-second figures use only the fights a player was in. Compare within one kind of fight (boss with
boss, trash with trash), and look at item level (`players.md`) first. The game doesn't record anyone's class: tell it from
their abilities.

**Comparing with players elsewhere** (Warcraft Logs and similar): match the boss, difficulty, fight length and item level,
and say where the other figures come from and when. Our damage excludes overkill and what shields absorbed, so small
differences between sites are normal. Trash isn't comparable between groups.

## Reading a fight file

{format}"""


def write_indexes(out: Path, record: dict, branch: str = BRANCH) -> None:
    """README.md (the guide and the full list) and each day's index.md, for what's on the branch now."""
    for old in out.glob("*/*/index.md"):
        old.unlink()
    entries = [e for s in record["sources"].values() for e in s.get("written", []) if not e.get("expired")]
    days = defaultdict(list)
    for e in entries:
        days[(e["character"], e["date"])].append(e)
    for (character, date), items in days.items():
        folder = out / slug(character) / date
        if not folder.is_dir():
            continue
        lines = [f"# {character}: {date}", "", "Back to [the guide and the full list](../../README.md).", ""]
        for e in sorted(items, key=lambda e: e["start"]):
            name = Path(e["file"]).name
            if e.get("local_only"):   # before 23 December, a run too big for GitHub stayed on the player's computer
                lines += [f"## {e['start']}–{e['end']} {e['place']}", "", "Kept on the player's computer only.", ""]
            elif e["kind"] == "instance":
                folder_name = Path(e["file"]).parent.name
                lines += [f"## {e['start']}–{e['end']} {e['place']}", "",
                          f"**[Report]({folder_name}/report.md)**, [players]({folder_name}/players.md). {e['pulls']} trash pulls; "
                          f"{len(paths(e))} files, {e['stored'] / 1e6:.1f} MB (from {e['bytes'] / 1e6:.1f} MB)."
                          + (" The fight files don't add up to the log: trust original.txt.gz." if e.get("unchecked") else ""), ""]
                if e["encounters"]:
                    lines += ["| Encounter | Time | Result | Seconds | File |", "|---|---|---|---|---|"]
                    lines += [f"| {x['name']} | {x['time']} | {x['result']} | {x['seconds']} | `{folder_name}/{x['file']}` |"
                              for x in e["encounters"]]
                    lines.append("")
                if e["players"]:
                    lines += [f"With: {', '.join(e['players'])}.", ""]
            else:
                lines += [f"## {e['start']}–{e['end']} open world", "",
                          f"[{name}]({name}): {e['place']}; {e['fights']} fights, {e['deaths']} deaths.", ""]
        (folder / "index.md").write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    for folder in sorted(out.glob("*/*"), reverse=True):   # days and characters left empty by retention
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
    for folder in out.glob("*"):
        if folder.is_dir() and folder.name != ".git" and not any(folder.iterdir()):
            folder.rmdir()
    catalog = ["", "## What's here", "", "Newest first. Each day's `index.md` has the details.", "",
               "| Date | Character | What | Size | Day |", "|---|---|---|---|---|"]
    for e in sorted(entries, key=lambda e: (e["date"], e["start"]), reverse=True):
        what = (f"{e['place']} ({len(e['encounters'])} encounters)" if e["kind"] == "instance"
                else f"open world: {e['place']} ({e['fights']} fights)")
        size = f"{e.get('stored', e['bytes']) / 1e6:.1f} MB" if e["kind"] == "instance" else "summary"
        catalog.append(f"| {e['date']} {e['start']} | {e['character']} | {what} | {size} | `{slug(e['character'])}/{e['date']}/index.md` |")
    note = ("\n**`characters.md`** has this player's characters (level, gear, talents, professions, reputations), as the game "
            "last saved them, updated within minutes of a save: read it first for questions about a character."
            + (" Quests, flight paths and collections, updated three times a day, are in main: "
               "https://raw.githubusercontent.com/faresbn/Tazdingo/main/feed/characters.md" if branch == BRANCH else "") + "\n" if (out / "characters.md").is_file() else "")
    (out / "README.md").write_text(GUIDE.replace("{format}", FORMAT).replace("{branch}", branch).replace("{characters}", note) + "\n".join(catalog) + "\n",
                                   encoding="utf-8")


# --- The logs branch ------------------------------------------------------------------------------

def git(folder: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True)
    if check and result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result


def checkout(out: Path, repo: Path, branch: str = BRANCH) -> None:
    """A clone of only the logs branch at out (outside iCloud), created on first use; the branch starts empty."""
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


def publish(out: Path, branch: str = BRANCH) -> str:
    """Replace the logs branch with one commit of what's in out and force-push it: no history is kept.
    Returns "unchanged" or the new commit."""
    head = git(out, "rev-parse", "--verify", "-q", "HEAD", check=False).stdout.strip()
    pushed = git(out, "rev-parse", "--verify", "-q", f"refs/remotes/origin/{branch}", check=False).stdout.strip()
    clean = not git(out, "status", "--porcelain").stdout.strip()
    if clean and head and head == pushed:
        return "unchanged"
    if not clean or not head:   # a clean tree ahead of GitHub is a commit whose push failed: push it again
        git(out, "checkout", "-q", "--orphan", "logs-new")
        git(out, "add", "-A")
        git(out, "commit", "-q", "-m", f"Combat logs as of {datetime.now():%Y-%m-%d %H:%M} (no history kept: see README.md)")
        git(out, "branch", "-D", branch, check=False)
        git(out, "branch", "-m", branch)
    git(out, "push", "-q", "--force", "origin", f"{branch}:{branch}")
    git(out, "update-ref", f"refs/remotes/origin/{branch}", "HEAD")
    git(out, "reflog", "expire", "--expire=now", "--all", check=False)
    # The bitmap lets the next push see that GitHub already has the files: the new commit has no parent to tell it so,
    # and without one every push sent the whole branch again (72 MB for a 10 KB page, 29 December).
    git(out, "-c", "repack.writeBitmaps=true", "gc", "-q", "--prune=now", check=False)
    return git(out, "rev-parse", "--short", "HEAD").stdout.strip()


# --- The run --------------------------------------------------------------------------------------

def foreverdb_labels(foreverdb: Path | None) -> dict[str, str]:
    return character_labels(load_foreverdb(foreverdb.read_bytes())) if foreverdb and foreverdb.is_file() else {}


def refresh(game_logs: Path, foreverdb: Path | None, out: Path, now: float | None = None, settled: int = SETTLED,
            branch: str = BRANCH, with_characters: bool = False, oneforall: Path | None = None) -> dict:
    """File every settled game log into out, apply retention and rewrite the indexes (no git). settled=0 files a log
    still being written too; when it grows, the next run files it again and replaces what it wrote."""
    now = now or time.time()
    out.mkdir(parents=True, exist_ok=True)
    state_path = out / "sources.json"
    record = json.loads(state_path.read_text()) if state_path.is_file() else {"sources": {}}
    label_of = foreverdb_labels(foreverdb)
    report = {"filed": [], "unchanged": 0, "waiting": [], "converted": convert(record, out), "unchecked": [],
              "removed by retention": []}
    for path in sorted(game_logs.glob("WoWCombatLog-*.txt")):
        info = path.stat()
        seen = record["sources"].get(path.name)
        if seen and seen.get("skipped"):   # skipped at level 60, before 23 December: file it now
            seen = {"bytes": -1, "modified": 0, "written": seen.get("written", [])}
        if seen and seen["bytes"] == info.st_size and seen["modified"] == int(info.st_mtime):
            report["unchanged"] += 1
        elif now - info.st_mtime < settled:
            report["waiting"].append(path.name)
        else:
            for old in (seen or {}).get("written", []):   # a log that grew: replace what it wrote before
                if not old.get("expired"):
                    remove(old, out)
            written = file_log(path, out, label_of)
            record["sources"][path.name] = {"bytes": info.st_size, "modified": int(info.st_mtime), "written": written}
            report["filed"].append(path.name)
    report["removed by retention"] = retain(record, out, datetime.fromtimestamp(now))
    report["unchecked"] = [e["file"] for s in record["sources"].values() for e in s.get("written", [])
                           if e.get("unchecked") and not e.get("expired")]
    state_path.write_text(json.dumps(record, indent=1, ensure_ascii=False, sort_keys=True) + "\n")
    if with_characters and foreverdb and foreverdb.is_file():
        import characters
        import feed
        try:
            page = feed.characters(characters.read(foreverdb, None, oneforall if oneforall and oneforall.is_file() else None))
            (out / "characters.md").write_text(page, encoding="utf-8")
            report["characters"] = "written"
        except ValueError as error:   # the logs still go through, with the last page that could be written
            report["characters"] = f"not read: {error}"
    write_indexes(out, record, branch)
    return report


def prune(game_logs: Path, out: Path, now: float | None = None, branch: str = BRANCH) -> list[str]:
    """Delete game logs older than a week from the game's folder, only when they're safely on GitHub: the pushed logs
    branch (origin/logs is HEAD) records the log at its current size and time, and has every file it wrote, the
    compressed original included (or retention already removed it)."""
    now = now or time.time()
    head = git(out, "rev-parse", "-q", "--verify", "HEAD", check=False).stdout.strip()
    pushed = git(out, "rev-parse", "-q", "--verify", f"refs/remotes/origin/{branch}", check=False).stdout.strip()
    if not head or head != pushed:
        return []
    sources = json.loads(git(out, "show", "HEAD:sources.json").stdout)["sources"]
    tracked = set(git(out, "ls-files").stdout.split())
    deleted = []
    for path in sorted(game_logs.glob("WoWCombatLog-*.txt")):
        info, seen = path.stat(), sources.get(path.name)
        if not (seen and now - info.st_mtime > KEEP_DAYS * 86400 and seen["bytes"] == info.st_size
                and seen["modified"] == int(info.st_mtime)):
            continue
        if seen.get("skipped"):   # an old record of a log that was never filed
            continue
        if all(w.get("expired") or w.get("local_only") or tracked.issuperset(paths(w)) for w in seen.get("written", [])):
            path.unlink()
            deleted.append(path.name)
    return deleted


def run(game_logs: Path, foreverdb: Path | None, out: Path, repo: Path = ROOT, settled: int = SETTLED,
        branch: str = BRANCH, with_characters: bool = False, oneforall: Path | None = None) -> dict:
    """The watcher's job: update the logs branch's clone, file, publish (force-push), then prune the game's folder."""
    checkout(out, repo, branch)
    report = refresh(game_logs, foreverdb, out, settled=settled, branch=branch, with_characters=with_characters,
                     oneforall=oneforall)
    report["published"] = publish(out, branch)
    report["deleted from the game folder"] = prune(game_logs, out, branch=branch)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("logs", type=Path, help="the game's _forever_/Logs folder")
    parser.add_argument("foreverdb", type=Path, nargs="?", help="ForeverDB.lua, for character labels and levels")
    parser.add_argument("--out", type=Path, required=True, help="the logs branch's clone (outside iCloud)")
    parser.add_argument("--no-push", action="store_true", help="file and index only: no git, nothing deleted")
    parser.add_argument("--now", action="store_true", help="also file a log the game is still writing (it's refiled as it grows)")
    parser.add_argument("--branch", default=BRANCH, help="the player's branch: logs (the owner), logs-<GitHub username> for a co-player")
    parser.add_argument("--characters", action="store_true",
                        help="also write characters.md on the branch: each character's level, gear, talents and professions")
    parser.add_argument("--oneforall", type=Path, help="OneForAll.lua, for --characters: used where it's newer than ForeverDB.lua")
    args = parser.parse_args()
    if not re.fullmatch(r"logs(-[a-z0-9-]+)?", args.branch) or args.branch in ("main",):
        raise SystemExit("--branch must be logs or logs-<github username>: this script force-pushes it")
    settled = 0 if args.now else SETTLED
    options = {"settled": settled, "branch": args.branch, "with_characters": args.characters, "oneforall": args.oneforall}
    if args.no_push:
        print(json.dumps(refresh(args.logs, args.foreverdb, args.out, **options), indent=2))
    else:
        print(json.dumps(run(args.logs, args.foreverdb, args.out, **options), indent=2))
