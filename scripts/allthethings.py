"""Collection and completion progress from AllTheThings.lua, under ForeverDB's labels.

AllTheThings saves one account-wide file (SavedVariables/AllTheThings.lua) with a record per character
(`ATTCharacterData`, keyed by player ID) and the account's collections (`ATTAccountWideData`). This keeps
only the ID lists named below: per character, the quests completed, flight paths known, areas explored,
achievements earned and spells (recipes included) known; for the account, the mounts, pets, toys, titles
and appearances collected. Each ID is the game's own number (ForeverDB and Wowhead look them up).

A character is copied only when ForeverDB's labels know its player ID, so it appears as "Orc Warlock",
never by name. Names, player IDs, realms, settings, profiles and debug data are never copied, and the
file itself is not committed (as with ForeverDB.lua; docs/DECISIONS.md, 8 December).

Read by scripts/characters.py, on the player's Mac; never during the build.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

from auctionator import InvalidCapture, LuaData

LIMIT = 50_000_000
PER_CHARACTER = (("Quests", "quests"), ("FlightPaths", "flight_paths"), ("Exploration", "explored_areas"),
                 ("Achievements", "achievements"), ("Spells", "spells"))
ACCOUNT = (("Mounts", "mounts"), ("BattlePets", "pets"), ("Toys", "toys"), ("Titles", "titles"),
           ("Sources", "appearances"))


def table(raw: bytes, name: str) -> dict:
    """One global table from the file (AllTheThings writes Windows line endings; the reader takes both)."""
    match = re.search(rb"^" + name.encode() + rb"\s*=\s*", raw, re.M)
    if not match:
        raise InvalidCapture(f"This isn't AllTheThings.lua: it has no {name}")
    value = LuaData(raw[match.end():]).value()
    if not isinstance(value, dict):
        raise InvalidCapture(f"AllTheThings.lua's {name} isn't a table")
    return value


def ids(value) -> list[int]:
    """The IDs AllTheThings marks as done or collected ({id: 1}), sorted."""
    if not isinstance(value, dict):
        return []
    return sorted(k for k, v in value.items() if isinstance(k, int) and v not in (None, False, 0))


def extract(raw: bytes, label_of: dict[str, str]) -> dict:
    """{"characters": {label: {...}}, "account": {...}}, for the characters ForeverDB has labelled."""
    if len(raw) > LIMIT:
        raise InvalidCapture("AllTheThings.lua is larger than expected")
    chars = {}
    for key, record in table(raw, "ATTCharacterData").items():
        label = label_of.get(key.decode("utf-8") if isinstance(key, bytes) else str(key))
        if not label or not isinstance(record, dict):
            continue
        played = record.get(b"lastPlayed")
        chars[label] = {
            "last_played": datetime.fromtimestamp(played, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                           if isinstance(played, int) and not isinstance(played, bool) else None,
            **{ours: ids(record.get(theirs.encode())) for theirs, ours in PER_CHARACTER},
        }
    account = table(raw, "ATTAccountWideData")
    return {"characters": chars, "account": {ours: ids(account.get(theirs.encode())) for theirs, ours in ACCOUNT}}
