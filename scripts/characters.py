"""Refresh data/characters.json: the account's own characters' progression, from ForeverDB.lua.

ForeverDB's addon saves a snapshot of each of the account's characters whenever one logs out
or reloads (`ForeverDB_DB.armory`): level, gear, talents, professions, skills, reputations,
stats, PvP. This keeps only those snapshots, and only what is listed below, under a label
("Orc Warlock") instead of the character's name.

Everything else in the file stays on the player's computer and is never copied: character
names and player IDs, other players (guild members, inspected players, ForeverDB's suspected-bot
list), and ForeverDB's upload queue. The original file is not committed either, for the same
reason (an exception to committing addon files unchanged; docs/DECISIONS.md).

With --allthethings, each character also gets AllTheThings' completion and collection lists
(scripts/allthethings.py), matched by player ID to the same labels. If that file can't be read, the
ForeverDB snapshots are still written, without it, and a warning is printed.

Run on the player's Mac (the 8-hourly watcher runs it); never during the build. Usage:
    python3 scripts/characters.py <path to ForeverDB.lua> [--allthethings <path to AllTheThings.lua>]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import allthethings
from auctionator import InvalidCapture, LuaData

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/characters.json"
LIMIT = 50_000_000  # ForeverDB.lua is a few MB; refuse anything absurd

SLOTS = {1: "Head", 2: "Neck", 3: "Shoulder", 4: "Shirt", 5: "Chest", 6: "Waist", 7: "Legs", 8: "Feet",
         9: "Wrist", 10: "Hands", 11: "Finger", 12: "Finger", 13: "Trinket", 14: "Trinket", 15: "Back",
         16: "Main hand", 17: "Off hand", 18: "Ranged", 19: "Tabard"}
STANDINGS = {1: "Hated", 2: "Hostile", 3: "Unfriendly", 4: "Neutral", 5: "Friendly", 6: "Honored",
             7: "Revered", 8: "Exalted"}
GUILD_FACTION = 1168  # the client's guild reputation, which is named after the guild: never copied
STATS = (("health", "Health"), ("power", "Mana or energy"), ("str", "Strength"), ("agi", "Agility"),
         ("sta", "Stamina"), ("int", "Intellect"), ("spi", "Spirit"), ("armor", "Armour"))


def text(value) -> str:
    return value.decode("utf-8") if isinstance(value, bytes) else str(value)


def rows(table) -> list:
    """A Lua array (a dict keyed 1, 2, 3...) as a list in order, skipping empty entries."""
    if not isinstance(table, dict):
        return []
    return [table[k] for k in sorted(k for k in table if isinstance(k, int)) if isinstance(table[k], dict)]


def number(value) -> int | float | None:
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def load(raw: bytes) -> dict:
    match = re.search(rb"^ForeverDB_DB\s*=\s*", raw, re.M)
    if not match:
        raise InvalidCapture("This isn't ForeverDB.lua: it has no ForeverDB_DB")
    db = LuaData(raw[match.end():]).value()
    if not isinstance(db, dict) or not isinstance(db.get(b"armory"), dict):
        raise InvalidCapture("ForeverDB.lua has no character snapshots (ForeverDB_DB.armory)")
    return db


def own_ids(db: dict) -> set:
    """The account's own characters: ForeverDB's levelling coach and pace tables hold only those."""
    ids = set()
    for table in (b"coachRecaps", b"levelWinPace"):
        if isinstance(db.get(table), dict):
            ids.update(k for k in db[table] if isinstance(k, bytes) and k.startswith(b"Player-"))
    return ids


def gear(record: dict) -> list[dict]:
    worn = record.get(b"gear") if isinstance(record.get(b"gear"), dict) else {}
    out = []
    for slot in sorted(k for k in worn if isinstance(k, int)):
        entry = worn[slot]
        link = entry.get(b"link", b"") if isinstance(entry, dict) else b""
        item, name = re.search(rb"\|Hitem:(\d+)", link), re.search(rb"\|h\[(.*?)\]\|h", link)
        if item and name:
            out.append({"slot": SLOTS.get(slot, f"Slot {slot}"), "item": int(item.group(1)),
                        "name": name.group(1).decode("utf-8"), "item_level": number(entry.get(b"ilvl"))})
    return out


def talents(record: dict) -> dict:
    tal = record.get(b"talents") if isinstance(record.get(b"talents"), dict) else {}
    trees = {}
    for tree in (tal.get(b"trees") or {}).values():
        for group in rows((tree or {}).get(b"groups")):
            trees[text(group.get(b"name"))] = number(group.get(b"spent")) or 0
    loadout = tal.get(b"import")
    return {"points": trees, **({"loadout": text(loadout)} if isinstance(loadout, bytes) else {})}


def character(record: dict, collections: dict) -> dict:
    when = number(record.get(b"time"))
    reps = []
    for r in rows(record.get(b"reps")):
        if number(r.get(b"id")) in (None, GUILD_FACTION):  # no faction ID, or the guild's own reputation
            continue
        lo, hi, now = number(r.get(b"lo")), number(r.get(b"hi")), number(r.get(b"standing"))
        reps.append({"name": text(r.get(b"name")), "standing": STANDINGS.get(number(r.get(b"reaction")), "Unknown"),
                     **({"progress": now - lo, "needed": hi - lo} if None not in (lo, hi, now) else {})})
    stats = record.get(b"stats") if isinstance(record.get(b"stats"), dict) else {}
    pvp = record.get(b"pvp") if isinstance(record.get(b"pvp"), dict) else {}
    owned = {k: len(collections.get(k.encode()) or {}) for k in ("mounts", "pets", "titles")}
    return {
        "class": text(record.get(b"class")), "race": text(record.get(b"race")), "faction": text(record.get(b"faction")),
        "level": number(record.get(b"level")), "item_level": number(record.get(b"ilvl")),
        "recorded_at": datetime.fromtimestamp(when, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if when else None,
        "recorded_on": text(record.get(b"reason")) if record.get(b"reason") else None,
        "build": text(record.get(b"build")) if record.get(b"build") else None,
        "gear": gear(record), "talents": talents(record),
        "professions": [{"name": text(p.get(b"name")), "skill": number(p.get(b"rank")), "max": number(p.get(b"max"))}
                        for p in rows(record.get(b"professions"))],
        "skills": [{"name": text(s.get(b"name")), "category": text(s.get(b"cat")), "skill": number(s.get(b"rank")),
                    "max": number(s.get(b"max"))} for s in rows(record.get(b"skills"))],
        "reputations": reps,
        "stats": {label: number(stats.get(key.encode())) for key, label in STATS if number(stats.get(key.encode())) is not None},
        "pvp": {label: number(pvp.get(key.encode())) for key, label in (("hk", "Honourable kills"), ("dk", "Dishonourable kills"),
                                                                        ("honorPoints", "Honour points"), ("renown", "Renown"))
                if number(pvp.get(key.encode())) is not None},
        "collected": {"mounts": owned["mounts"] or number(record.get(b"mounts")) or 0,
                      "pets": owned["pets"] or number(record.get(b"pets")) or 0, "titles": owned["titles"]},
    }


def own_records(db: dict) -> list[tuple[bytes, dict]]:
    """The account's own characters' snapshots, oldest character first (player IDs grow with creation)."""
    own = own_ids(db)
    return sorted((k, v) for k, v in db[b"armory"].items() if k in own and isinstance(v, dict))


def labels(db: dict) -> dict[str, str]:
    """{player ID: label}: "Orc Warlock", or "Orc Warlock 2" for a second one. Also used by scripts/combat_logs.py."""
    seen: dict[str, int] = {}
    out = {}
    for key, record in own_records(db):
        base = f"{text(record.get(b'race'))} {text(record.get(b'class'))}"
        seen[base] = seen.get(base, 0) + 1
        out[text(key)] = base if seen[base] == 1 else f"{base} {seen[base]}"
    return out


def levels(db: dict) -> dict[str, int]:
    """{player ID: level} for the account's own characters, as last saved. Used by scripts/combat_logs.py."""
    return {text(key): int(number(record.get(b"level")) or 0) for key, record in own_records(db)}


def extract(raw: bytes, att_raw: bytes | None = None) -> dict:
    """The record written to data/characters.json: own characters only, labelled, no names or IDs."""
    db = load(raw)
    picked = own_records(db)
    if not picked:
        raise InvalidCapture("ForeverDB.lua has no snapshots of the account's own characters")
    collections = db.get(b"collections") if isinstance(db.get(b"collections"), dict) else {}
    named = labels(db)
    chars = [{"label": named[text(key)], **character(record, collections.get(key) or {})} for key, record in picked]
    record = {"source": {"addon": "ForeverDB", "table": "ForeverDB_DB.armory",
                         "note": "Each character's snapshot from when it last logged out or reloaded. Labels, not names."},
              "characters": sorted(chars, key=lambda c: (-(c["level"] or 0), c["label"]))}
    if att_raw is not None:
        att = allthethings.extract(att_raw, named)
        for c in record["characters"]:
            if c["label"] in att["characters"]:
                c["allthethings"] = att["characters"][c["label"]]
        record["account"] = {"allthethings": att["account"]}
        record["source"]["allthethings"] = ("AllTheThings.lua (ATTCharacterData, ATTAccountWideData): IDs of quests completed, "
                                            "flight paths, areas explored, achievements and spells per character; mounts, pets, "
                                            "toys, titles and appearances for the account. The game's own IDs.")
    return record


def refresh(path: Path, root: Path = ROOT, att_path: Path | None = None) -> dict:
    if path.stat().st_size > LIMIT:
        raise InvalidCapture(f"{path.name} is larger than expected")
    raw = path.read_bytes()
    record = None
    if att_path is not None:
        try:
            record = extract(raw, att_path.read_bytes())
        except (InvalidCapture, OSError) as error:  # ForeverDB's snapshots still go through
            print(f"AllTheThings not read ({error}); characters written without it", file=sys.stderr)
    if record is None:
        record = extract(raw)
    (root / "data/characters.json").write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n")
    return {c["label"]: f"level {c['level']}, recorded {c['recorded_at']}" for c in record["characters"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("file", type=Path, help="ForeverDB.lua from the account's SavedVariables folder")
    parser.add_argument("--allthethings", type=Path, help="AllTheThings.lua from the same folder")
    args = parser.parse_args()
    print(json.dumps(refresh(args.file, att_path=args.allthethings), indent=2))
