"""Refresh data/characters.json: the account's own characters' progression, from ForeverDB.lua.

ForeverDB's addon saves a snapshot of each of the account's characters whenever one logs out
or reloads (`ForeverDB_DB.armory`): level, gear, talents, professions, skills, reputations,
stats, PvP. This keeps only those snapshots, and only what is listed below, under a label
("Orc Warlock") instead of the character's name.

Everything else in the file stays on the player's computer and is never copied: character
names and player IDs, other players (guild members, inspected players, ForeverDB's suspected-bot
list), and ForeverDB's upload queue. The original file is not committed either, for the same
reason (an exception to committing addon files unchanged; docs/DECISIONS.md).

With --oneforall, a character's level, gear with enchants, talent points, professions and reputations come
from OneForAll.lua when that addon saved the character last (it saves on every /reload and logout; ForeverDB's
addon stopped recording one character on 23 December). What only ForeverDB has (stats, skills, PvP, collections)
keeps its own date, `snapshot_at`. The same labels and the same rule: nothing else in the file is copied, not even
a whole gear link, which can hold the crafter's player ID. scripts/combat_logs.py publishes the same record on the
logs branch, minutes after the game saves.

With --allthethings, each character also gets AllTheThings' completion and collection lists
(scripts/allthethings.py), matched by player ID to the same labels. If either extra file can't be read, the
rest is still written, without it, and a warning is printed.

Run on the player's Mac (the watcher runs it); never during the build. Usage:
    python3 scripts/characters.py <ForeverDB.lua> [--oneforall <OneForAll.lua>] [--allthethings <AllTheThings.lua>]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from functools import lru_cache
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


@lru_cache(maxsize=1)   # several MB, about 20 seconds to parse, and read more than once a run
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


def utc(when) -> str | None:
    return datetime.fromtimestamp(when, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if when else None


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
        "recorded_at": utc(when), "recorded_by": "ForeverDB",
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


def load_oneforall(raw: bytes) -> dict:
    """OneForAll's characters, {player ID: its record}. Only the account's own characters are in that table."""
    match = re.search(rb"^OneForAllDB\s*=\s*", raw, re.M)
    db = LuaData(raw[match.end():]).value() if match else None
    if not isinstance(db, dict) or not isinstance(db.get(b"chars"), dict):
        raise InvalidCapture("OneForAll.lua has no characters (OneForAllDB.chars)")
    return db[b"chars"]


def item_names(raw: bytes, wanted: set[int]) -> dict[str, str]:
    """Names of these items from any item link in the file: the game's own item names, nothing about who holds them."""
    links = re.findall(rb"\|Hitem:(\d+)[^|]*\|h\[([^\]|]+)\]\|h", raw)
    return {item.decode(): name.decode("utf-8") for item, name in links if int(item) in wanted}


def worn(record: dict) -> list[tuple[int, int, int]]:
    """(slot, item, enchant or 0) from OneForAll's gear links. Only those two numbers: the rest of a link can hold
    the player ID of whoever crafted the item."""
    table = record.get(b"gear") if isinstance(record.get(b"gear"), dict) else {}
    out = []
    for slot in sorted(k for k in table if isinstance(k, int)):
        link = re.match(rb"item:(\d+):(\d*)", table[slot]) if isinstance(table[slot], bytes) else None
        if link:
            out.append((slot, int(link.group(1)), int(link.group(2) or 0)))
    return out


def status(char: dict, record: dict, names: dict[str, str]) -> dict:
    """char (ForeverDB's snapshot) brought up to date from OneForAll's record of the same character, if that's as
    recent. A part OneForAll doesn't have yet stays as it was; a value that no longer fits the new parts is dropped."""
    seen = number(record.get(b"seen"))
    if not seen or (utc(seen) or "") < (char["recorded_at"] or ""):
        return char
    new = {**char, "recorded_at": utc(seen), "recorded_by": "OneForAll", "recorded_on": None, "build": None,
           "snapshot_at": char["recorded_at"], "level": number(record.get(b"lv")) or char["level"]}
    if worn(record):
        known = {g["item"]: g for g in char["gear"]}
        new["gear"] = [{"slot": SLOTS.get(slot, f"Slot {slot}"), "item": item,
                        "name": known[item]["name"] if item in known else names.get(str(item), f"Item {item}"),
                        "item_level": known[item]["item_level"] if item in known else None,
                        **({"enchant": enchant} if enchant else {})} for slot, item, enchant in worn(record)]
        if sorted(g["item"] for g in new["gear"]) != sorted(g["item"] for g in char["gear"]):
            new["item_level"] = None   # the average was for the old gear
    spent, trees = record.get(b"pts"), list(char["talents"]["points"])
    if isinstance(spent, dict) and trees:   # points per tree, in the talent window's order, as ForeverDB lists them
        points = {tree: number(spent.get(n)) or 0 for n, tree in enumerate(trees, 1)}
        if points != char["talents"]["points"]:
            new["talents"] = {"points": points}   # the loadout code was for the old talents
    professions = [{"name": text(p[1]), "skill": number(p.get(2)), "max": number(p.get(3))}
                   for p in rows(record.get(b"profs")) if isinstance(p.get(1), bytes)]
    reputations = [{"name": text(r[b"n"]), "standing": STANDINGS.get(number(r.get(b"st")), "Unknown"),
                    "progress": number(r.get(b"v")), "needed": number(r.get(b"m"))}
                   for r in rows(record.get(b"rep"))
                   if isinstance(r.get(b"n"), bytes) and number(r.get(b"id")) not in (None, GUILD_FACTION)]
    return {**new, **({"professions": professions} if professions else {}), **({"reputations": reputations} if reputations else {})}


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


def extract(raw: bytes, att_raw: bytes | None = None, ofa_raw: bytes | None = None, names: dict[str, str] | None = None) -> dict:
    """The record written to data/characters.json: own characters only, labelled, no names or IDs.
    names: item names we already hold ({"7048": "Shadow Circlet"}), for gear only OneForAll has seen."""
    db = load(raw)
    picked = own_records(db)
    if not picked:
        raise InvalidCapture("ForeverDB.lua has no snapshots of the account's own characters")
    collections = db.get(b"collections") if isinstance(db.get(b"collections"), dict) else {}
    named = labels(db)
    chars = [{"label": named[text(key)], **character(record, collections.get(key) or {})} for key, record in picked]
    record = {"source": {"addon": "ForeverDB", "table": "ForeverDB_DB.armory",
                         "note": "Each character's snapshot from when it last logged out or reloaded. Labels, not names."},
              "characters": chars}
    if ofa_raw is not None:
        saved = {named[text(k)]: v for k, v in load_oneforall(ofa_raw).items()
                 if isinstance(k, bytes) and text(k) in named and isinstance(v, dict)}
        known = {**item_names(raw, {item for v in saved.values() for _, item, _ in worn(v)}), **(names or {})}
        record["characters"] = chars = [status(c, saved[c["label"]], known) if c["label"] in saved else c for c in chars]
        record["source"]["oneforall"] = ("OneForAll.lua (OneForAllDB.chars): level, gear, talent points, professions and "
                                         "reputations of each character it saved last (recorded_by).")
    chars.sort(key=lambda c: (-(c["level"] or 0), c["label"]))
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


def read(path: Path, att_path: Path | None = None, ofa_path: Path | None = None, root: Path = ROOT) -> dict:
    """extract() from the files. An AllTheThings or OneForAll file that can't be read is left out, with a warning."""
    if path.stat().st_size > LIMIT:
        raise InvalidCapture(f"{path.name} is larger than expected")
    raw, extras = path.read_bytes(), {}
    try:
        extras["names"] = json.loads((root / "data/items.json").read_text())["names"]
    except (OSError, ValueError, KeyError):
        pass   # only names for items the game files don't name
    record = extract(raw)
    for addon, key, extra in (("OneForAll", "ofa_raw", ofa_path), ("AllTheThings", "att_raw", att_path)):
        if extra is None:
            continue
        try:
            more = {**extras, key: extra.read_bytes()}
            record = extract(raw, **more)
            extras = more
        except (ValueError, OSError) as error:   # the rest still goes through
            print(f"{addon} not read ({error}); characters written without it", file=sys.stderr)
    return record


def refresh(path: Path, root: Path = ROOT, att_path: Path | None = None, ofa_path: Path | None = None) -> dict:
    record = read(path, att_path, ofa_path, root)
    (root / "data/characters.json").write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n")
    return {c["label"]: f"level {c['level']}, recorded {c['recorded_at']} by {c['recorded_by']}" for c in record["characters"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("file", type=Path, help="ForeverDB.lua from the account's SavedVariables folder")
    parser.add_argument("--allthethings", type=Path, help="AllTheThings.lua from the same folder")
    parser.add_argument("--oneforall", type=Path, help="OneForAll.lua from the same folder")
    args = parser.parse_args()
    print(json.dumps(refresh(args.file, att_path=args.allthethings, ofa_path=args.oneforall), indent=2))
