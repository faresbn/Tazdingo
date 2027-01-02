# Combat logs: start here

What's here, for reading and discussing performance. Everything is from the game's own combat log (advanced logging),
filed automatically from the player's own computer. Times are the game's clock (the player's local time). Characters
are named by labels (race and class, never names), as in `characters.md` on this branch.

This is the repository's `logs` branch. Every path below is relative to it:
https://raw.githubusercontent.com/faresbn/Tazdingo/logs/<path> (browse: https://github.com/faresbn/Tazdingo/tree/logs).

**`characters.md`** has this player's characters (level, gear, talents, professions, reputations), as the game last saved them, updated within minutes of a save: read it first for questions about a character. Quests, flight paths and collections, updated three times a day, are in main: https://raw.githubusercontent.com/faresbn/Tazdingo/main/feed/characters.md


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

Each file starts with `units` and `spells`, which give the short codes used in it. `P` is a player, `T` a pet or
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

## What's here

Newest first. Each day's `index.md` has the details.

| Date | Character | What | Size | Day |
|---|---|---|---|---|
| 2026-12-29 22:41 | Orc Warlock | Stratholme (7 encounters) | 2.9 MB | `orc-warlock/2026-12-29/index.md` |
| 2026-12-29 21:14 | Orc Warlock | Blackrock Spire (8 encounters) | 4.6 MB | `orc-warlock/2026-12-29/index.md` |
| 2026-12-29 20:29 | Orc Warlock | open world: Orgrimmar, Winterspring, Mount Hyjal (3 fights) | summary | `orc-warlock/2026-12-29/index.md` |
| 2026-12-29 17:23 | Orc Warlock | The Barrow Deeps (11 encounters) | 11.7 MB | `orc-warlock/2026-12-29/index.md` |
| 2026-12-28 20:46 | Orc Warlock | Hyjal Summit (28 encounters) | 49.9 MB | `orc-warlock/2026-12-28/index.md` |
| 2026-12-28 15:16 | Orc Warlock | open world: Orgrimmar (3 fights) | summary | `orc-warlock/2026-12-28/index.md` |
| 2026-12-28 14:17 | Orc Warlock | Blackrock Spire (8 encounters) | 3.1 MB | `orc-warlock/2026-12-28/index.md` |
| 2026-12-27 23:06 | Orc Warlock | Stratholme (7 encounters) | 2.3 MB | `orc-warlock/2026-12-27/index.md` |
| 2026-12-27 21:14 | Orc Warlock | Stratholme (8 encounters) | 3.0 MB | `orc-warlock/2026-12-27/index.md` |
| 2026-12-27 20:42 | Orc Warlock | Undercity (0 encounters) | 0.8 MB | `orc-warlock/2026-12-27/index.md` |
| 2026-12-27 20:37 | Orc Warlock | Dire Maul (0 encounters) | 0.0 MB | `orc-warlock/2026-12-27/index.md` |
| 2026-12-27 20:22 | Orc Warlock | open world: Orgrimmar, Eastern Plaguelands, Stranglethorn Vale, Undercity (26 fights) | summary | `orc-warlock/2026-12-27/index.md` |
| 2026-12-27 19:16 | Orc Warlock | Blackrock Spire (8 encounters) | 5.3 MB | `orc-warlock/2026-12-27/index.md` |
| 2026-12-26 17:16 | Orc Warlock | Undercity (0 encounters) | 0.4 MB | `orc-warlock/2026-12-26/index.md` |
| 2026-12-26 16:39 | Orc Warlock | Scholomance (9 encounters) | 2.2 MB | `orc-warlock/2026-12-26/index.md` |
| 2026-12-23 20:54 | Orc Warlock | Blackrock Spire (7 encounters) | 2.3 MB | `orc-warlock/2026-12-23/index.md` |
| 2026-12-23 19:44 | Orc Warlock | open world: Undercity, Desolace, Searing Gorge, Western Plaguelands, Orgrimmar, Mount Hyjal, Winterspring (101 fights) | summary | `orc-warlock/2026-12-23/index.md` |
| 2026-12-23 18:27 | Orc Warlock | Blackrock Spire (7 encounters) | 5.3 MB | `orc-warlock/2026-12-23/index.md` |
| 2026-12-23 14:07 | Orc Warlock | Stratholme (15 encounters) | 3.7 MB | `orc-warlock/2026-12-23/index.md` |
| 2026-12-23 11:03 | Orc Warlock | Blackrock Depths (12 encounters) | 5.0 MB | `orc-warlock/2026-12-23/index.md` |
| 2026-12-23 08:54 | Orc Warlock | open world: Western Plaguelands (1 fights) | summary | `orc-warlock/2026-12-23/index.md` |
| 2026-12-23 08:08 | Orc Warlock | Western Plaguelands (11 encounters) | 2.2 MB | `orc-warlock/2026-12-23/index.md` |
| 2026-12-23 07:30 | Orc Warlock | Blackrock Depths (0 encounters) | 0.3 MB | `orc-warlock/2026-12-23/index.md` |
| 2026-12-23 03:07 | Orc Warlock | The Rootspire (0 encounters) | 0.0 MB | `orc-warlock/2026-12-23/index.md` |
| 2026-12-23 00:30 | Orc Warlock | The Barrow Deeps (6 encounters) | 6.5 MB | `orc-warlock/2026-12-23/index.md` |
| 2026-12-22 22:22 | Orc Warlock | Blackrock Spire (6 encounters) | 4.6 MB | `orc-warlock/2026-12-22/index.md` |
| 2026-12-22 20:44 | Orc Warlock | open world: Tirisfal Glades, Durotar, Orgrimmar (3 fights) | summary | `orc-warlock/2026-12-22/index.md` |
| 2026-12-22 19:41 | Orc Warlock | Western Plaguelands (11 encounters) | 3.1 MB | `orc-warlock/2026-12-22/index.md` |
| 2026-12-22 18:00 | Orc Warlock | Blackrock Spire (9 encounters) | 2.5 MB | `orc-warlock/2026-12-22/index.md` |
| 2026-12-22 17:33 | Orc Warlock | The Temple of Atal'Hakkar (2 encounters) | 0.6 MB | `orc-warlock/2026-12-22/index.md` |
| 2026-12-22 16:46 | Orc Warlock | The Shaper's Terrace (10 encounters) | 2.2 MB | `orc-warlock/2026-12-22/index.md` |
| 2026-12-21 22:39 | Orc Warlock | Blackmaw Hold (7 encounters) | 3.9 MB | `orc-warlock/2026-12-21/index.md` |
| 2026-12-21 20:45 | Orc Warlock | Western Plaguelands (10 encounters) | 2.8 MB | `orc-warlock/2026-12-21/index.md` |
| 2026-12-21 19:07 | Orc Warlock | Stratholme (6 encounters) | 2.1 MB | `orc-warlock/2026-12-21/index.md` |
| 2026-12-19 22:47 | Orc Warlock | Stratholme (4 encounters) | 1.9 MB | `orc-warlock/2026-12-19/index.md` |
| 2026-12-19 13:16 | Orc Warlock | Blackrock Depths (14 encounters) | 5.2 MB | `orc-warlock/2026-12-19/index.md` |
| 2026-12-19 10:21 | Orc Warlock | Dire Maul (5 encounters) | 2.0 MB | `orc-warlock/2026-12-19/index.md` |
| 2026-12-19 10:03 | Orc Warlock | open world: Feralas, Orgrimmar, Tirisfal Glades, Western Plaguelands, Eastern Plaguelands, Badlands, Arathi Highlands, Undercity (22 fights) | summary | `orc-warlock/2026-12-19/index.md` |
| 2026-12-19 09:08 | Orc Warlock | Dire Maul (5 encounters) | 1.5 MB | `orc-warlock/2026-12-19/index.md` |
| 2026-12-19 00:06 | Orc Warlock | Dire Maul (11 encounters) | 4.6 MB | `orc-warlock/2026-12-19/index.md` |
| 2026-12-07 22:09 | Windshaper Skyborne Shaman | Scarlet Monastery (2 encounters) | 0.9 MB | `windshaper-skyborne-shaman/2026-12-07/index.md` |
| 2026-12-06 21:52 | Windshaper Skyborne Shaman | Razorfen Kraul (6 encounters) | 2.0 MB | `windshaper-skyborne-shaman/2026-12-06/index.md` |
| 2026-12-06 18:04 | Windshaper Skyborne Shaman | Razorfen Kraul (6 encounters) | 2.0 MB | `windshaper-skyborne-shaman/2026-12-06/index.md` |
| 2026-12-05 14:21 | Windshaper Skyborne Shaman | Excavation Site: Wetlands (3 encounters) | 1.2 MB | `windshaper-skyborne-shaman/2026-12-05/index.md` |
| 2026-12-05 11:49 | Windshaper Skyborne Shaman | Blackfathom Deeps (6 encounters) | 2.1 MB | `windshaper-skyborne-shaman/2026-12-05/index.md` |
| 2026-12-05 11:27 | Windshaper Skyborne Shaman | open world: Blackfathom Deeps, Ashenvale (15 fights) | summary | `windshaper-skyborne-shaman/2026-12-05/index.md` |
| 2026-12-04 15:52 | Windshaper Skyborne Shaman | Shadowfang Keep (8 encounters) | 1.1 MB | `windshaper-skyborne-shaman/2026-12-04/index.md` |
| 2026-12-04 13:34 | Windshaper Skyborne Shaman | The Deadmines (6 encounters) | 0.8 MB | `windshaper-skyborne-shaman/2026-12-04/index.md` |
| 2026-12-04 10:02 | Windshaper Skyborne Shaman | Wailing Caverns (8 encounters) | 1.8 MB | `windshaper-skyborne-shaman/2026-12-04/index.md` |
| 2026-12-02 21:35 | Windshaper Skyborne Shaman | Ruins of Lordaeron (6 encounters) | 1.1 MB | `windshaper-skyborne-shaman/2026-12-02/index.md` |
