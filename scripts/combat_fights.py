"""Write one instance run as a report, fight files and the compressed original.

A combat log repeats long IDs, realm names and flags on every line, so a dungeon is over 20 MB. This keeps every
event for every player, boss and trash alike, in about a fifth of the space, in files small enough to read whole:

- report.md: damage, healing and tanking for everyone, boss and trash apart; every pull, boss fight and death.
- players.md: each player's stats, talents, gear and buffs at the boss fights.
- 01-trash.txt, 02-boss-<name>-<result>.txt, ...: every event in order. Long files are split into parts.
- original.txt.gz: the run exactly as the game wrote it, for Warcraft Logs or anything the fight files leave out.

Every line of the log belongs to exactly one section (a boss fight, a trash pull, or between fights), so the fight
files must add up to the original. write_run checks that (totals_from_files against the log) and says so if they don't.
How to read a fight file is explained once, in FORMAT, which goes into the logs branch's README.md.
"""
from __future__ import annotations

import csv
import gzip
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

PULL_GAP = timedelta(seconds=6)   # no hits between the group and enemies for longer than this ends a trash pull
PART = 90_000                     # a fight file is split when it reaches about this many bytes
GROUP, FRIENDLY, HOSTILE = 0x7, 0x10, 0x40
ENEMY = HOSTILE | 0x20            # neutral creatures fight back too
NOBODY = "0000000000000000"

SPELL_DAMAGE = {"SPELL_DAMAGE", "SPELL_PERIODIC_DAMAGE", "RANGE_DAMAGE", "DAMAGE_SHIELD", "SPELL_BUILDING_DAMAGE"}
HEALS = {"SPELL_HEAL", "SPELL_PERIODIC_HEAL"}
GAINS = {"SPELL_ENERGIZE", "SPELL_PERIODIC_ENERGIZE"}
DAMAGE = SPELL_DAMAGE | {"SWING_DAMAGE", "ENVIRONMENTAL_DAMAGE"}
CODES = {"SWING_DAMAGE": "MELEE", "SPELL_DAMAGE": "HIT", "SPELL_PERIODIC_DAMAGE": "DOT", "RANGE_DAMAGE": "SHOT",
         "DAMAGE_SHIELD": "SHIELD", "SPELL_BUILDING_DAMAGE": "SIEGE", "ENVIRONMENTAL_DAMAGE": "ENV", "SPELL_HEAL": "HEAL",
         "SPELL_PERIODIC_HEAL": "HOT", "SPELL_CAST_SUCCESS": "CAST", "SPELL_CAST_START": "START", "SPELL_CAST_FAILED": "FAIL",
         "SPELL_AURA_APPLIED": "+AURA", "SPELL_AURA_REMOVED": "-AURA", "SPELL_AURA_REFRESH": "=AURA",
         "SPELL_AURA_APPLIED_DOSE": "+STACK", "SPELL_AURA_REMOVED_DOSE": "-STACK", "SPELL_ENERGIZE": "GAIN",
         "SPELL_PERIODIC_ENERGIZE": "GAINTICK", "SPELL_ABSORBED": "ABSORB", "SPELL_MISSED": "MISSED",
         "SPELL_PERIODIC_MISSED": "DOTMISSED", "SWING_MISSED": "MELEEMISSED", "SWING_DAMAGE_LANDED": "LANDED"}
EVENTS = {code: event for event, code in CODES.items()}

FORMAT = """Each file starts with `units` and `spells`, which give the short codes used in it. `P` is a player, `T` a pet or
guardian, `E` an enemy, `N` anything else, such as a totem; a player's pets and totems have the player's code in
brackets. A player keeps the same code through the whole run. Each `#` line starts a section: a boss fight, a trash
pull, or the time between fights. Then one event per line:
`seconds from the section's start|event|source|target|spell ID|details`.

- `HIT` spell damage, `DOT` a damage tick, `SHOT` ranged, `SHIELD` damage reflected by a shield or aura, `ENV` falling, fire
  and so on: the amount, then any of `m` size before mitigation, `o` overkill, `r` resisted (negative: extra from a
  weakness), `b` blocked, `a` absorbed,
  `c` critical, `s` school (1 physical, 2 holy, 4 fire, 8 nature, 16 frost, 32 shadow, 64 arcane), `hp` the target's
  health after it. The amount includes overkill.
- `MELEE` the same with no spell ID; `gl` glancing, `cr` crushing.
- `HEAL`, `HOT`: the amount, which includes `o` overhealing; `a` absorbed, `c` critical, `hp` the target's health.
- `ABSORB`: source hit target, and a shield took some of it: who cast the shield, the shield's spell ID, the amount.
- `CAST` a finished cast: `hp` and `pw` the caster's health and power (mana, rage or energy), `cost`, `xy` position.
  `START` a cast begun, `FAIL` a failed one and why.
- `+AURA`, `-AURA`, `=AURA`: a buff or debuff gained, lost, refreshed. `+STACK`, `-STACK`: its stacks.
- `GAIN`, `GAINTICK`: power gained; `pt` 0 mana, 1 rage, 3 energy.
- `MISSED`, `DOTMISSED`, `MELEEMISSED`: MISS, DODGE, PARRY, BLOCK, RESIST, IMMUNE, ABSORB.
- Other events keep the game's own names (`UNIT_DIED`, where a final 1 is a hunter's Feign Death, `SPELL_INTERRUPT`, `SPELL_DISPEL`, `SPELL_SUMMON`...).
"""


# --- Reading ---------------------------------------------------------------------------------------

def parse(lines: list[bytes]) -> list[tuple[datetime, list[str], str]]:
    """(time, fields, the text after the time) for each line."""
    out, when = [], datetime(2000, 1, 1)
    for raw in lines:
        text = raw.decode("utf-8", "replace").rstrip("\r\n")
        head, _, body = text.partition("  ")
        try:
            when = datetime.strptime(head, "%m/%d/%Y %H:%M:%S.%f")
        except ValueError:   # not an event: kept as it is, at the time of the line before
            body = text
        if body:
            out.append((when, next(csv.reader([body]), [""]), body))
    return out


def flag(value: str) -> int:
    try:
        return int(value, 16)
    except ValueError:
        return 0


def whole(value: str) -> int:
    try:
        return int(float(value))
    except ValueError:
        return 0


def has_units(f: list[str]) -> bool:
    return len(f) > 8 and f[3].startswith("0x") and f[7].startswith("0x")


def damage_of(f: list[str]) -> dict | None:
    """A damage event's numbers, whichever layout it uses; None for any other event or a log without advanced logging."""
    if f[0] in SPELL_DAMAGE and len(f) > 38:
        spell, at, health = f[9], 31, f[14:16]
    elif f[0] == "SWING_DAMAGE" and len(f) > 35:
        spell, at, health = "", 28, None      # the advanced fields are the attacker's: the target's come with LANDED
    elif f[0] == "ENVIRONMENTAL_DAMAGE" and len(f) > 36:
        spell, at, health = f[28], 29, f[11:13]
    else:
        return None
    amount, over = whole(f[at]), max(whole(f[at + 2]), 0)
    return {"spell": spell, "amount": amount, "base": whole(f[at + 1]), "over": over, "landed": amount - over, "school": f[at + 3],
            "resisted": whole(f[at + 4]), "blocked": whole(f[at + 5]), "absorbed": whole(f[at + 6]),
            "crit": f[at + 7] == "1", "glancing": len(f) > at + 8 and f[at + 8] == "1",
            "crushing": len(f) > at + 9 and f[at + 9] == "1", "health": health}


def absorb_of(f: list[str]) -> dict | None:
    """SPELL_ABSORBED: who cast the shield, the shield, how much it took, and the spell it stopped (none for melee)."""
    at = 12 if len(f) >= 21 else 9   # a melee hit has no spell before the shield's caster
    if len(f) < at + 8:
        return None
    return {"caster": f[at], "shield": f[at + 4], "name": f[at + 5], "amount": whole(f[at + 7]), "stopped": f[9:11] if at == 12 else None}


# --- Sections: boss fights, trash pulls, and the time between -------------------------------------

def is_fighting(f: list[str]) -> bool:
    """A hit between our group and an enemy."""
    if f[0] not in DAMAGE or not has_units(f):
        return False
    source, target = flag(f[3]), flag(f[7])
    return bool((source & GROUP and target & ENEMY) or (target & GROUP and source & ENEMY))


def sections(events: list) -> list[dict]:
    """Every event in exactly one section [start, end), in order."""
    bosses, begun = [], None
    for i, (_, f, _) in enumerate(events):
        if f[0] == "ENCOUNTER_START":
            begun = i
        elif f[0] == "ENCOUNTER_END" and begun is not None and events[begun][1][1] == f[1]:
            seconds = whole(f[6]) / 1000 if len(f) > 6 else (events[i][0] - events[begun][0]).total_seconds()
            bosses.append({"kind": "boss", "name": f[2], "start": begun, "end": i + 1, "seconds": max(round(seconds), 1),
                           "result": "kill" if len(f) > 5 and f[5] == "1" else "wipe"})
            begun = None

    pulls = []
    for start, end in zip([0] + [b["end"] for b in bosses], [b["start"] for b in bosses] + [len(events)]):
        pull = None
        for i in range(start, end):
            if not is_fighting(events[i][1]):
                continue
            if pull and events[i][0] - events[pull["end"] - 1][0] <= PULL_GAP:
                pull["end"] = i + 1
            else:
                pull = {"kind": "trash", "name": "", "start": i, "end": i + 1, "result": ""}
                pulls.append(pull)
    for number, pull in enumerate(pulls, 1):
        pull["number"] = number
        pull["seconds"] = max(round((events[pull["end"] - 1][0] - events[pull["start"]][0]).total_seconds()), 1)
        foes = {}
        for _, f, _ in events[pull["start"]:pull["end"]]:
            if is_fighting(f):
                foes.update((unit, name) for unit, name, flags in ((f[1], f[2], f[3]), (f[5], f[6], f[7])) if flag(flags) & ENEMY)
        pull["name"] = ", ".join(f"{n} ×{c}" if c > 1 else n for n, c in Counter(foes.values()).most_common())

    out, at = [], 0
    for fight in sorted(pulls + bosses, key=lambda s: s["start"]):
        if fight["start"] > at:
            out.append({"kind": "between", "name": "", "start": at, "end": fight["start"]})
        out.append(fight)
        at = fight["end"]
    if at < len(events):
        out.append({"kind": "between", "name": "", "start": at, "end": len(events)})
    return out


# --- Who's who -------------------------------------------------------------------------------------

class Cast:
    """Short codes, display names and owners for every unit in a run."""

    def __init__(self, events: list, own: set[str]):
        self.code: dict[str, str] = {}
        self.name: dict[str, str] = {}
        self.owner: dict[str, str] = {}
        self.group: list[str] = []    # our group's players, in order of appearance
        self.own = own
        full: dict[str, str] = {}
        grouped: dict[str, None] = {}
        for _, f, _ in events:
            if not has_units(f):
                continue
            for unit, name, flags in ((f[1], f[2], f[3]), (f[5], f[6], f[7])):
                if unit == NOBODY or name == "nil":
                    continue
                if unit not in self.code:
                    letter = ("P" if unit.startswith("Player-") else "T" if flag(flags) & 0x3000 or unit.startswith("Pet-")
                              else "E" if flag(flags) & HOSTILE else "N")
                    self.code[unit] = f"{letter}{len(self.code) + 1}"
                    full[unit] = name
                if unit.startswith("Player-") and flag(flags) & GROUP:
                    grouped[unit] = None
            if f[0] == "SPELL_SUMMON":
                self.owner[f[5]] = f[1]
            for at in (9, 12):   # the advanced fields: a unit, then its owner
                if len(f) > at + 18 and "-" in f[at] and "-" in f[at + 1] and f[at + 1] != NOBODY:
                    self.owner[f[at]] = f[at + 1]
        self.group = list(grouped)
        first = Counter(n.split("-")[0] for u, n in full.items() if u.startswith("Player-"))
        for unit, name in full.items():
            short = name.split("-")[0]
            if not unit.startswith("Player-"):
                self.name[unit] = name
            elif first[short] == 1:
                self.name[unit] = short
            else:   # two players share a first name: keep enough of the realm to tell them apart
                self.name[unit] = "-".join(name.split("-")[:2])

    def player(self, unit: str) -> str | None:
        """The player behind a unit: itself, or its owner."""
        seen = set()
        while unit in self.owner and not unit.startswith("Player-") and unit not in seen:
            seen.add(unit)
            unit = self.owner[unit]
        return unit if unit.startswith("Player-") else None

    def legend(self, unit: str) -> str:
        owner = self.player(unit) if not unit.startswith("Player-") else None
        return f"{self.code[unit]}={self.name[unit]}" + (f"({self.code[owner]})" if owner in self.code else "")


# --- Fight files -----------------------------------------------------------------------------------

def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "unknown"


def some(letter: str, value: int) -> str:
    return f"{letter}{value}" if value else ""


class Writer:
    """Writes sections as numbered fight files, starting a new one at each boss and a new part when one is full."""

    def __init__(self, folder: Path, place: str, cast: Cast, part: int):
        self.folder, self.place, self.cast, self.part = folder, place, cast, part
        self.files: list[str] = []
        self.number, self.stem, self.parts = 0, "", []
        self.clear()

    def clear(self):
        self.rows: list[list[str]] = []
        self.size = 0
        self.units: dict[str, None] = {}
        self.spells: dict[str, str] = {}
        self.swings: dict[tuple, list] = defaultdict(list)

    def add(self, text: str) -> list[str]:
        row = [text]
        self.rows.append(row)
        self.size += len(text.encode()) + 1
        return row

    def unit(self, unit: str) -> str:
        if unit not in self.cast.code:
            return "-"
        self.units[unit] = None
        return self.cast.code[unit]

    def spell(self, number: str, name: str) -> str:
        self.spells[number] = name
        return number

    def flush(self):
        """End the current part."""
        if self.rows:
            units = "; ".join(self.cast.legend(u) for u in self.units)
            spells = "; ".join(f"{k}={v}" for k, v in self.spells.items())
            self.parts.append(f"units {units}\nspells {spells}\n" + "\n".join(r[0] for r in self.rows) + "\n")
        self.clear()

    def close(self):
        """Name and write the file, or its parts."""
        self.flush()
        if not self.parts:
            return
        self.number += 1
        for n, text in enumerate(self.parts, 1):
            name = f"{self.number:02d}-{self.stem}" + (f"-part-{n:02d}" if len(self.parts) > 1 else "") + ".txt"
            head = f"{self.place}: {name}" + (f" ({n} of {len(self.parts)})" if len(self.parts) > 1 else "")
            (self.folder / name).write_text(f"{head}. How to read it: the logs branch's README.md.\n{text}", encoding="utf-8")
            self.files.append(name)
        self.parts = []

    def section(self, section: dict, events: list) -> None:
        stem = f"boss-{slug(section['name'])}-{section['result']}" if section["kind"] == "boss" else "trash"
        if stem != self.stem or section["kind"] == "boss":
            self.close()
            self.stem = stem
        elif self.size > self.part:   # trash: the new part starts between pulls where possible
            self.flush()
        start = events[section["start"]][0]
        title = {"boss": f"Boss: {section['name']} | {section.get('result')} | {section.get('seconds')} s",
                 "trash": f"Pull {section.get('number')} | {section.get('seconds')} s | {section['name']}",
                 "between": "Between fights"}[section["kind"]]
        self.add(f"# {start:%H:%M:%S} | {title}")
        section["file_number"], section["part"] = self.number + 1, len(self.parts)
        for when, f, body in events[section["start"]:section["end"]]:
            if self.size > self.part * 1.2:   # one long fight: split it, repeating its heading
                self.flush()
                self.add(f"# {start:%H:%M:%S} | {title} | continued")
            self.event(f"{(when - start).total_seconds():.2f}", f, body)

    def file_of(self, section: dict) -> str:
        names = [n for n in self.files if n.startswith(f"{section['file_number']:02d}-")]
        return names[section["part"]]

    def event(self, at: str, f: list[str], body: str) -> None:
        if f[0] == "COMBATANT_INFO":
            self.add(f"{at}|COMBATANT_INFO|{self.unit(f[1])}|see players.md")
            return
        if not has_units(f):
            self.add(f"{at}|{body}")
            return
        source, target = self.unit(f[1]), self.unit(f[5])
        row = [at, CODES.get(f[0], f[0]), source, target]
        hit = damage_of(f)
        shield = absorb_of(f) if f[0] == "SPELL_ABSORBED" else None
        if f[0] == "SWING_DAMAGE_LANDED" and len(f) > 28:   # the same hit again, with the target's health
            waiting = self.swings.get((source, target, f[28]))
            if waiting:
                extra = f"|hp{f[11]}/{f[12]}"
                waiting.pop(0)[0] += extra
                self.size += len(extra)
                return
            row += [f[28], f"hp{f[11]}/{f[12]}"]
        elif hit:
            if hit["spell"]:
                row.append(self.spell(hit["spell"], f[10]) if f[0] in SPELL_DAMAGE else hit["spell"])
            row += [str(hit["amount"]), some("m", hit["base"] if hit["base"] != hit["amount"] else 0), some("o", hit["over"]),
                    some("r", hit["resisted"]), some("b", hit["blocked"]), some("a", hit["absorbed"]), "c" if hit["crit"] else "",
                    "gl" if hit["glancing"] else "", "cr" if hit["crushing"] else "",
                    f"s{hit['school']}" if f[0] in SPELL_DAMAGE else "", "hp" + "/".join(hit["health"]) if hit["health"] else ""]
        elif f[0] in HEALS and len(f) > 35:
            row += [self.spell(f[9], f[10]), str(whole(f[31])), some("o", whole(f[33])), some("a", whole(f[34])),
                    "c" if f[35] == "1" else "", f"hp{f[14]}/{f[15]}"]
        elif f[0] in GAINS and len(f) > 33:
            row += [self.spell(f[9], f[10]), str(whole(f[31])), some("o", whole(f[32])), f"pt{f[33]}"]
        elif f[0] == "SPELL_CAST_SUCCESS" and len(f) > 27:
            row += [self.spell(f[9], f[10]), f"hp{f[14]}/{f[15]}", f"pw{f[23]}/{f[24]}", some("cost", whole(f[25])), f"xy{f[26]},{f[27]}"]
        elif shield:
            row += [self.unit(shield["caster"]), self.spell(shield["shield"], shield["name"]), str(shield["amount"]),
                    f"from{self.spell(*shield['stopped'])}" if shield["stopped"] else ""]
        elif f[0].startswith(("SPELL_", "RANGE_", "DAMAGE_")) and len(f) > 10:
            row.append(self.spell(f[9], f[10]))
            advanced = len(f) > 30 and ("-" in f[12] or f[12] == NOBODY)
            row += ([f"hp{f[14]}/{f[15]}"] + f[31:]) if advanced else f[12:]
        else:
            row += f[9:]
        written = self.add("|".join(x for x in row if x and x != "nil"))
        if f[0] == "SWING_DAMAGE" and hit:
            self.swings[(source, target, f[28])].append(written)


# --- Checking: the fight files add up to the log ----------------------------------------------------

def totals_from_log(lines: list[bytes]) -> Counter:
    events = parse(lines)
    return totals(events, Cast(events, set()))


def totals(events: list, cast: Cast) -> Counter:
    """Damage, damage taken, mitigation, healing and shields by name, and how many of each event."""
    out = Counter()

    def who(unit: str) -> str:
        return cast.name.get(unit, "-")
    for _, f, _ in events:
        if not has_units(f):
            continue
        hit = damage_of(f)
        shield = absorb_of(f) if f[0] == "SPELL_ABSORBED" else None
        if hit:
            out["damage", who(f[1])] += hit["amount"]
            out["taken", who(f[5])] += hit["amount"]
            for key in ("over", "resisted", "blocked", "absorbed"):
                out[key, who(f[5])] += hit[key]
        elif f[0] in HEALS and len(f) > 35:
            out["healing", who(f[1])] += whole(f[31])
            out["overhealing", who(f[1])] += whole(f[33])
        elif shield:
            out["shielded", who(shield["caster"])] += shield["amount"]
        if f[0] != "SWING_DAMAGE_LANDED":
            out["events", f[0]] += 1
    return +out


def totals_from_files(folder: Path) -> Counter:
    """The same totals, read back from the fight files alone."""
    out = Counter()

    def detail(f: list[str], at: int, letter: str) -> int:
        return sum(int(x[1:]) for x in f[at:] if re.fullmatch(letter + r"-?\d+", x))
    for path in sorted(folder.glob("[0-9]*.txt")):
        name = {"-": "-"}
        for text in path.read_text(encoding="utf-8").splitlines()[1:]:
            if text.startswith("units "):
                for unit in text[6:].split("; "):
                    code, _, label = unit.partition("=")
                    name[code] = re.sub(r"\(P\d+\)$", "", label)
                continue
            f = text.split("|")
            if text.startswith(("spells ", "#")) or len(f) < 4 or f[2] not in name or f[3] not in name:
                continue
            event = EVENTS.get(f[1], f[1])
            if event in DAMAGE:
                at = 4 if event == "SWING_DAMAGE" else 5
                out["damage", name[f[2]]] += int(f[at])
                out["taken", name[f[3]]] += int(f[at])
                for key, letter in (("over", "o"), ("resisted", "r"), ("blocked", "b"), ("absorbed", "a")):
                    out[key, name[f[3]]] += detail(f, at + 1, letter)
            elif event in HEALS:
                out["healing", name[f[2]]] += int(f[5])
                out["overhealing", name[f[2]]] += detail(f, 6, "o")
            elif event == "SPELL_ABSORBED":
                out["shielded", name[f[4]]] += int(f[6])
            if event != "SWING_DAMAGE_LANDED":
                out["events", event] += 1
    return +out


# --- The report -------------------------------------------------------------------------------------

def table(headings: str, rows: list[str]) -> list[str]:
    return [f"| {headings} |", "|" + "---|" * (headings.count("|") + 1), *rows, ""]


def uptime(events: list, section: dict, cast: Cast) -> dict[tuple[str, str], float]:
    """{(player, debuff): share of the boss fight it was on the boss}."""
    start = events[section["start"]][0]
    finish = start + timedelta(seconds=section["seconds"])
    body = [(t, f) for t, f, _ in events[section["start"]:section["end"]] if has_units(f)]
    boss = {f[5] for _, f in body if f[6] == section["name"]}
    if not boss:   # a council, or a boss under another name: the enemy that took the most
        hurt = Counter()
        for _, f in body:
            if flag(f[7]) & ENEMY and damage_of(f):
                hurt[f[5]] += damage_of(f)["amount"]
        boss = {u for u, _ in hurt.most_common(1)}
    since, total = {}, Counter()
    for when, f in body:
        player = cast.player(f[1])
        if f[5] not in boss or not player or len(f) < 13 or f[12] != "DEBUFF":
            continue
        key = (player, f[10])
        if f[0] == "SPELL_AURA_APPLIED":
            since.setdefault(key, when)
        elif f[0] == "SPELL_AURA_REMOVED":
            total[key] += max((min(when, finish) - since.pop(key, start)).total_seconds(), 0)
    for key, when in since.items():
        total[key] += max((finish - when).total_seconds(), 0)
    return {k: min(v / section["seconds"], 1) for k, v in total.items()}


def report(events: list, parts: list[dict], cast: Cast, place: str, file_of) -> str:
    done, healed = defaultdict(Counter), defaultdict(Counter)      # {player: {"boss": n, "trash": n}}
    over, shielded, taken, received, blocked, absorbed, melee = (Counter() for _ in range(7))
    interrupts, dispels, died = Counter(), Counter(), Counter()
    biggest: dict[str, tuple[int, str]] = {}
    avoided = defaultdict(Counter)
    abilities = defaultdict(lambda: defaultdict(Counter))          # {player: {ability: {"boss", "trash", "hits", "crits"}}}
    heals = defaultdict(lambda: defaultdict(Counter))
    deaths, last_hits, debuffs = [], defaultdict(list), defaultdict(list)
    seconds = {k: sum(s["seconds"] for s in parts if s["kind"] == k) for k in ("boss", "trash")}
    group = set(cast.group)
    present = defaultdict(Counter)   # {player: {"boss": seconds, "trash": seconds, "boss fights": n, "trash fights": n}}
    for s in parts:
        there = set()
        kind = "boss" if s["kind"] == "boss" else "trash"
        s["done"], s["deaths"] = Counter(), 0
        for when, f, _ in events[s["start"]:s["end"]]:
            if not has_units(f):
                continue
            source, target = cast.player(f[1]), f[5]
            there.update((source, target))
            hit = damage_of(f)
            if hit:
                name = f[10] if f[0] in SPELL_DAMAGE else "Melee" if f[0] == "SWING_DAMAGE" else hit["spell"]
                if source in group and not flag(f[7]) & FRIENDLY:
                    done[source][kind] += hit["landed"]
                    s["done"][source] += hit["landed"]
                    ability = name + (f" ({cast.name[f[1]]})" if f[1] != source else "")
                    abilities[source][ability].update({kind: hit["landed"], "hits": 1, "crits": int(hit["crit"])})
                if target in group:
                    taken[target] += hit["landed"]
                    blocked[target] += hit["blocked"]
                    absorbed[target] += hit["absorbed"]
                    melee[target] += f[0] == "SWING_DAMAGE"
                    label = f"{cast.name.get(f[1], 'the environment')}: {name}"
                    if hit["landed"] > biggest.get(target, (0, ""))[0]:
                        biggest[target] = (hit["landed"], label)
                    last_hits[target] = last_hits[target][-4:] + [f"{label} {hit['landed']:,}"]
            elif f[0] in HEALS and len(f) > 35:
                effective = whole(f[31]) - whole(f[33])
                if source in group:
                    healed[source][kind] += effective
                    over[source] += whole(f[33])
                    heals[source][f[10]].update({"total": effective, "over": whole(f[33]), "casts": 1})
                if target in group:
                    received[target] += effective
            elif f[0] == "SPELL_ABSORBED" and absorb_of(f):
                caster = cast.player(absorb_of(f)["caster"])
                if caster in group:
                    shielded[caster] += absorb_of(f)["amount"]
            elif f[0].endswith("_MISSED") and target in group and flag(f[3]) & ENEMY:
                avoided[target][(f[9] if f[0] == "SWING_MISSED" else f[12] if len(f) > 12 else "MISS").lower()] += 1
            elif f[0] == "SPELL_INTERRUPT" and source in group:
                interrupts[source] += 1
            elif f[0] in ("SPELL_DISPEL", "SPELL_STOLEN") and source in group:
                dispels[source] += 1
            elif f[0] == "UNIT_DIED" and target in group and f[9:10] != ["1"]:   # 1: Feign Death
                died[target] += 1
                s["deaths"] += 1
                where = s["name"] if s["kind"] == "boss" else f"pull {s['number']}" if s["kind"] == "trash" else "between fights"
                deaths.append(f"- {when:%H:%M:%S} **{cast.name[target]}** ({where}). "
                              f"Last hits, oldest first: {'; '.join(last_hits.pop(target, [])) or 'none recorded'}.")
        if s["kind"] != "between":
            for player in there & group:
                present[player].update({kind: s["seconds"], f"{kind} fights": 1})
        if s["kind"] == "boss":
            for (player, name), share in uptime(events, s, cast).items():
                debuffs[player].append((name, share, s["seconds"]))

    def per(book: dict, player: str, kind: str) -> str:
        return f"{book[player][kind] / present[player][kind]:,.1f}" if present[player][kind] else "–"

    def fights(player: str) -> str:
        return f"{present[player]['boss fights']} + {present[player]['trash fights']}"

    def label(player: str) -> str:
        return f"**{cast.name[player]}**" if player in cast.own else cast.name[player]

    def best(s: dict, count: int) -> str:
        return ", ".join(f"{cast.name[p]} {n / s['seconds']:,.0f}" for p, n in s["done"].most_common(count))
    dealers = sorted((p for p in cast.group if sum(done[p].values())), key=lambda p: -sum(done[p].values()))
    healers = sorted((p for p in cast.group if sum(healed[p].values()) or shielded[p]), key=lambda p: -sum(healed[p].values()) - shielded[p])
    first, last = events[0][0], events[-1][0]
    out = [f"# {place}, {first:%-d %B %Y} {first:%H:%M}–{last:%H:%M}", "",
           f"{seconds['boss']:,} seconds of boss fights and {seconds['trash']:,} seconds of trash over "
           f"{sum(s['kind'] == 'trash' for s in parts)} pulls. Our own character is in bold. Pets and totems count for their owners. "
           "Damage excludes overkill; healing excludes overhealing. Fights is the boss fights + pulls a player was in, and per-second "
           "figures divide by the length of those only, so players who joined late or left early compare fairly.", "",
           "Gear, talents and stats: [players.md](players.md). Every event: the fight files named below.", "", "## Damage", ""]
    out += table("Player | Fights | Boss damage | Boss DPS | Trash damage | Trash DPS | Crit % | Interrupts | Deaths",
                 [f"| {label(p)} | {fights(p)} | {done[p]['boss']:,} | {per(done, p, 'boss')} | {done[p]['trash']:,} | {per(done, p, 'trash')} | "
                  f"{100 * sum(a['crits'] for a in abilities[p].values()) / max(sum(a['hits'] for a in abilities[p].values()), 1):.0f} | "
                  f"{interrupts[p]} | {died[p]} |" for p in dealers])
    out += ["## Healing", ""] + table(
        "Player | Fights | Boss healing | Boss HPS | Trash healing | Trash HPS | Overhealing | Shields absorbed | Dispels",
        [f"| {label(p)} | {fights(p)} | {healed[p]['boss']:,} | {per(healed, p, 'boss')} | {healed[p]['trash']:,} | {per(healed, p, 'trash')} | "
         f"{100 * over[p] / max(over[p] + sum(healed[p].values()), 1):.0f}% | {shielded[p]:,} | {dispels[p]} |" for p in healers])
    out += ["## Tanking", "", "Damage taken by everyone, most first.", ""] + table(
        "Player | Taken | Melee hits | Avoided | Blocked | Absorbed | Healing received | Biggest hit",
        [f"| {label(p)} | {n:,} | {melee[p]} | {', '.join(f'{k} {v}' for k, v in avoided[p].most_common()) or '–'} | {blocked[p]:,} | "
         f"{absorbed[p]:,} | {received[p]:,} | {biggest.get(p, (0, ''))[0]:,} {biggest.get(p, (0, ''))[1]} |" for p, n in taken.most_common()])
    out += ["## Boss fights", ""] + table(
        "Boss | Start | Result | Seconds | Group DPS | DPS by player | Deaths | File",
        [f"| {s['name']} | {events[s['start']][0]:%H:%M:%S} | {s['result']} | {s['seconds']} | {sum(s['done'].values()) / s['seconds']:,.0f} | "
         f"{best(s, 40)} | {s['deaths']} | `{file_of(s)}` |" for s in parts if s["kind"] == "boss"])
    out += ["## Trash pulls", ""] + table(
        "Pull | Start | Seconds | Enemies | Group DPS | Top DPS | Ours | Deaths | File",
        [f"| {s['number']} | {events[s['start']][0]:%H:%M:%S} | {s['seconds']} | {s['name']} | {sum(s['done'].values()) / s['seconds']:,.0f} | "
         f"{best(s, 3)} | {sum(s['done'][p] for p in cast.own) / s['seconds']:,.0f} | {s['deaths']} | `{file_of(s)}` |"
         for s in parts if s["kind"] == "trash"])
    out += ["## Abilities", "", "Each player's main abilities, boss and trash apart. Uptime is a debuff's share of the boss fights it was used in.", ""]
    for p in sorted(dealers, key=lambda p: p not in cast.own):
        total = sum(done[p].values())
        rows = sorted(abilities[p].items(), key=lambda kv: -kv[1]["boss"] - kv[1]["trash"])[:30 if p in cast.own else 12]
        out += [f"### {cast.name[p]}", ""] + table(
            "Ability | Boss | Trash | Share | Hits | Crit %",
            [f"| {name} | {a['boss']:,} | {a['trash']:,} | {100 * (a['boss'] + a['trash']) / total:.0f}% | {a['hits']} | "
             f"{100 * a['crits'] / a['hits']:.0f} |" for name, a in rows])
        shares = defaultdict(lambda: [0.0, 0])
        for name, share, length in debuffs[p]:
            shares[name][0] += share * length
            shares[name][1] += length
        if shares:
            ranked = sorted(((n, a / b) for n, (a, b) in shares.items()), key=lambda x: -x[1])[:12]
            out += ["Uptime on bosses: " + ", ".join(f"{n} {100 * share:.0f}%" for n, share in ranked) + ".", ""]
    everything = sum(sum(h.values()) for h in healed.values())
    out += ["## Healing spells", "", "For anyone who did over 5% of the group's healing.", ""]
    for p in healers:
        if sum(healed[p].values()) > 0.05 * everything:
            out += [f"### {cast.name[p]}", ""] + table(
                "Spell | Healed | Heals or ticks | Overhealing",
                [f"| {name} | {h['total']:,} | {h['casts']} | {100 * h['over'] / max(h['total'] + h['over'], 1):.0f}% |"
                 for name, h in sorted(heals[p].items(), key=lambda kv: -kv[1]["total"])[:12]])
    out += ["## Deaths", "", *(deaths or ["None."])]
    return "\n".join(out).rstrip() + "\n"


# --- Players: gear, talents, stats ------------------------------------------------------------------

def players_page(events: list, parts: list[dict], cast: Cast, place: str) -> str:
    """Each player's COMBATANT_INFO: once per different set of gear, talents and stats, with the buffs at each fight."""
    seen: dict[str, dict[tuple, list[tuple[str, str]]]] = defaultdict(lambda: defaultdict(list))
    for s in parts:
        for when, f, body in events[s["start"]:s["end"]]:
            if f[0] == "COMBATANT_INFO":
                head, _, rest = body.split(",", 2)[2].partition("[")
                groups = re.findall(r"\[([^\]]*)\]", "[" + rest) + ["", "", ""]   # talents, gear, buffs
                buffs = [x for x in groups[2].split(",") if x.isdigit() and int(x) > 100]
                seen[f[1]][(head, groups[0], groups[1])].append((f"{s['name'] or 'between fights'} {when:%H:%M}", ", ".join(buffs)))
    out = [f"# {place}: players", "",
           "From the game's record at the start of each boss fight. The game gives talents and items as numbers: talents are "
           "`entry ID:points`, gear is `item ID (item level)`, buffs are spell IDs. It doesn't give the class: the abilities in "
           "report.md show it.", ""]
    for unit, records in seen.items():
        out += [f"## {cast.name.get(unit, 'Unknown player')}", ""]
        for (head, talents, gear), fights in records.items():
            stats = [x for x in head.split(",") if x]
            talents = re.findall(r"\((\d+),(\d+),(\d+)\)", talents)
            gear = [(int(i), int(level)) for i, level in re.findall(r"\((\d+),(\d+),\(", gear)]
            worn = [level for i, level in gear if i and level > 1]   # empty slots, shirts and tabards don't count
            named = dict(zip(("Strength", "Agility", "Stamina", "Intellect", "Spirit"), stats[1:6]))
            out += [f"At: {', '.join(fight for fight, _ in fights)}.", "",
                    f"- Average item level: {sum(worn) / len(worn):.1f}" if worn else "- Average item level: unknown",
                    "- " + ", ".join(f"{k} {v}" for k, v in named.items()) + (f", Armour {stats[-2]}" if len(stats) > 7 else ""),
                    "- Talents: " + (", ".join(f"{entry}:{rank}" for _, entry, rank in talents) or "none recorded"),
                    "- Gear: " + (", ".join(f"{i} ({level})" for i, level in gear if i) or "none recorded"),
                    *(f"- Buffs at {fight}: {buffs or 'none recorded'}" for fight, buffs in fights), ""]
    if not seen:
        out.append("None recorded: the run has no boss fight.")
    return "\n".join(out).rstrip() + "\n"


# --- One run ----------------------------------------------------------------------------------------

def write_run(lines: list[bytes], folder: Path, place: str, own: set[str], part: int = PART) -> dict:
    """Write one instance run into folder. Returns its files (relative to folder's parent), encounters, pulls, the bytes
    stored, and whether the fight files add up to the log ("checked")."""
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.iterdir():
        old.unlink()
    (folder / "original.txt.gz").write_bytes(gzip.compress(b"".join(lines), 9, mtime=0))
    events = parse(lines)
    if len(events) > 1 and events[0][1][0] == "COMBAT_LOG_VERSION":   # the game log's first line, perhaps hours before this run
        events[0] = (events[1][0], *events[0][1:])
    cast = Cast(events, own)
    parts = sections(events)
    writer = Writer(folder, place, cast, part)
    for section in parts:
        writer.section(section, events)
    writer.close()
    try:
        checked = totals_from_files(folder) == totals(events, cast)
    except (ValueError, IndexError, KeyError):
        checked = False
    page = report(events, parts, cast, place, writer.file_of)
    if not checked:
        page = page.replace("\n\n", "\n\n**The fight files don't add up to the game's log for this run: trust original.txt.gz.**\n\n", 1)
    (folder / "report.md").write_text(page, encoding="utf-8")
    (folder / "players.md").write_text(players_page(events, parts, cast, place), encoding="utf-8")
    files = ["report.md", "players.md", *writer.files, "original.txt.gz"]
    return {"files": [f"{folder.name}/{n}" for n in files],
            "encounters": [{"name": s["name"], "time": f"{events[s['start']][0]:%H:%M}", "seconds": s["seconds"],
                            "result": s["result"], "file": writer.file_of(s)} for s in parts if s["kind"] == "boss"],
            "pulls": sum(s["kind"] == "trash" for s in parts),
            "stored": sum((folder / n).stat().st_size for n in files),
            "checked": checked}
