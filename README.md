# Combat logs: start here

What's here, for reading and discussing performance. Everything is from the game's own combat log (advanced logging),
filed automatically from the player's own computer. Times are the game's clock (the player's local time). Characters
are named by labels (race and class, never names), as in `characters.md` on this branch, or, on the owner's `logs`
branch, `feed/characters.md` in main.

This is the repository's `logs` branch. Every path below is relative to it:
https://raw.githubusercontent.com/faresbn/Tazdingo/logs/<path> (browse: https://github.com/faresbn/Tazdingo/tree/logs).


**What's kept:** for each character below level 60, the last 14 days or the last 10 logs, whichever is more; older
ones are removed, and the branch keeps no history. Level-60 characters aren't filed here at all (their logs go to
Warcraft Logs).

## Two kinds of file

- **Instance runs** (`<time>-<instance>.txt`): the complete combat log of one dungeon, raid or battleground visit,
  exactly as the game wrote it, every player in the group included. Large (megabytes). They're kept unchanged so they
  can be uploaded to Warcraft Logs, and so any number can be checked.
- **Open world** (`<time>-open-world.md`): a summary of one logging session outside instances, for our own character
  and pet only: totals, damage done and taken by ability, healing, resources, casts and failed casts, kills, deaths
  with the hits that caused them, and every fight. Other players appear only as "another player".

## How to use this folder efficiently

1. Find the day below, then open that day's `index.md`: it lists each instance run with its encounters (boss, time,
   kill or wipe, fight length and the **line numbers** where each encounter starts and ends) and the group's players.
2. For open-world questions, the `-open-world.md` summary usually answers it; open nothing else.
3. Open an instance `.txt` only for a question the index can't answer. Read only the encounter's line range if you
   can. If the file is too large to read whole, say so and ask the player to attach it to the conversation so it can
   be analysed with code. Never estimate numbers you haven't read.

## Reading an instance log

Each line is `M/D/YYYY HH:MM:SS.ffff  EVENT,field,field,...` (two spaces after the time; quoted names may contain
commas, so parse as CSV). Fields are numbered from 0 at the event name:

- 1–4: source ID, name, flags, raid flags; 5–8: target ID, name, flags, raid flags. Flags: `0x1` ours (the logging
  character and its pets), `0x2` party, `0x4` raid, `0x400` a player, `0x800` an NPC.
- Spell events (`SPELL_*`, `RANGE_*`, `DAMAGE_SHIELD`): 9 spell ID, 10 spell name, 11 school; then 12–30 the unit's
  state (12 unit ID, 13 owner ID for pets, 14 current health, 15 maximum health, 26 map, 30 level).
- Damage (`SPELL_DAMAGE`, `SPELL_PERIODIC_DAMAGE`, `RANGE_DAMAGE`): 31 amount, 33 overkill (-1 none), 37 absorbed,
  38 critical (1). Melee (`SWING_DAMAGE`): 28 amount, 30 overkill, 35 critical. Count `SWING_DAMAGE` only:
  `SWING_DAMAGE_LANDED` is the same hit again.
- Healing (`SPELL_HEAL`, `SPELL_PERIODIC_HEAL`): 31 amount, 33 overhealing, 35 critical.
- `ENCOUNTER_START`: boss ID, name, difficulty, group size, instance ID. `ENCOUNTER_END`: boss ID, name, difficulty,
  group size, success (1 kill, 0 wipe), fight length in milliseconds.
- `COMBATANT_INFO` (at each encounter start): a player's stats, talents and gear.
- A player's damage per second for an encounter: their damage events (and their pets', by owner ID) between its
  `ENCOUNTER_START` and `ENCOUNTER_END` lines, divided by the fight length.

## What's here

Newest first. Each day's `index.md` has the details.

| Date | Character | What | Size | Day |
|---|---|---|---|---|
| 2026-12-11 18:53 | Orc Warlock | Alcaz Prison (5 encounters) | 6.5 MB | `orc-warlock/2026-12-11/index.md` |
| 2026-12-09 21:33 | Orc Warlock | Maraudon (8 encounters) | 23.0 MB | `orc-warlock/2026-12-09/index.md` |
| 2026-12-09 12:59 | Orc Warlock | Maraudon (4 encounters) | 18.6 MB | `orc-warlock/2026-12-09/index.md` |
| 2026-12-07 22:09 | Windshaper Skyborne Shaman | Scarlet Monastery (2 encounters) | 4.7 MB | `windshaper-skyborne-shaman/2026-12-07/index.md` |
| 2026-12-06 21:52 | Windshaper Skyborne Shaman | Razorfen Kraul (6 encounters) | 10.3 MB | `windshaper-skyborne-shaman/2026-12-06/index.md` |
| 2026-12-06 18:04 | Windshaper Skyborne Shaman | Razorfen Kraul (6 encounters) | 10.9 MB | `windshaper-skyborne-shaman/2026-12-06/index.md` |
| 2026-12-05 14:21 | Windshaper Skyborne Shaman | Excavation Site: Wetlands (3 encounters) | 6.3 MB | `windshaper-skyborne-shaman/2026-12-05/index.md` |
| 2026-12-05 11:49 | Windshaper Skyborne Shaman | Blackfathom Deeps (6 encounters) | 10.6 MB | `windshaper-skyborne-shaman/2026-12-05/index.md` |
| 2026-12-05 11:27 | Windshaper Skyborne Shaman | open world: Blackfathom Deeps, Ashenvale (15 fights) | summary | `windshaper-skyborne-shaman/2026-12-05/index.md` |
| 2026-12-04 15:52 | Windshaper Skyborne Shaman | Shadowfang Keep (8 encounters) | 5.9 MB | `windshaper-skyborne-shaman/2026-12-04/index.md` |
| 2026-12-04 13:34 | Windshaper Skyborne Shaman | The Deadmines (7 encounters) | 4.1 MB | `windshaper-skyborne-shaman/2026-12-04/index.md` |
| 2026-12-04 10:02 | Windshaper Skyborne Shaman | Wailing Caverns (8 encounters) | 9.1 MB | `windshaper-skyborne-shaman/2026-12-04/index.md` |
| 2026-12-02 21:35 | Windshaper Skyborne Shaman | Ruins of Lordaeron (6 encounters) | 5.7 MB | `windshaper-skyborne-shaman/2026-12-02/index.md` |
| 2026-12-01 21:40 | Windshaper Skyborne Shaman | Ragefire Chasm (4 encounters) | 4.8 MB | `windshaper-skyborne-shaman/2026-12-01/index.md` |
| 2026-11-28 18:46 | Orc Warlock | The Drowned City (4 encounters) | 15.3 MB | `orc-warlock/2026-11-28/index.md` |
| 2026-11-28 14:19 | Orc Warlock | Uldaman (8 encounters) | 12.9 MB | `orc-warlock/2026-11-28/index.md` |
| 2026-11-25 20:02 | Orc Warlock | Krol'dok Stronghold (7 encounters) | 12.9 MB | `orc-warlock/2026-11-25/index.md` |
| 2026-11-24 20:43 | Orc Warlock | Krol'dok Stronghold (9 encounters) | 17.6 MB | `orc-warlock/2026-11-24/index.md` |
| 2026-11-21 19:55 | Orc Warlock | Wailing Caverns (9 encounters) | 4.7 MB | `orc-warlock/2026-11-21/index.md` |
| 2026-11-21 17:49 | Orc Warlock | The Drowned City (6 encounters) | 18.4 MB | `orc-warlock/2026-11-21/index.md` |
| 2026-11-21 11:39 | Orc Warlock | open world: The Barrens, Undercity, Durotar, Riverglades (68 fights) | summary | `orc-warlock/2026-11-21/index.md` |
