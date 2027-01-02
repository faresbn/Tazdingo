# Tazdingo feed: start here

This is a map. It holds no prices or guide text; it tells you which file to open. Open only the files the question needs.

Every path below is in the public repository: https://raw.githubusercontent.com/faresbn/Tazdingo/main/<path>

## Where to go

- `feed/prices/forever-pvp-horde/index.md`: PvP Horde (Forever), 61460 items, latest scan 2027-01-02 08:34 UTC.
- `feed/prices/forever-pvp/index.md`: CAMWOW EU5 Realm 2 PvP (Horde) (Forever), 7206 items, latest scan 2026-11-18 16:01 UTC.
- `feed/prices/forever-beta-pvp/index.md`: Beta PvP realm (Forever Beta), 975 items, latest scan 2026-10-17 12:36 UTC, a Beta sample.
- `feed/prices/forever-beta-classicbetapvp/index.md`: Beta Classic PvP realm (Forever Beta), 6 items, latest scan 2026-10-17 12:36 UTC, a Beta sample.
- `feed/craft/index.md`: what to craft, by profession, with estimated margins.
- [Farm drops by level](https://faresbn.github.io/Tazdingo/prices/farm/): mob loot for levelling characters, with no gathering skill required.
- `feed/guides.md`: every class, spec, profession, world and More page, with its path and version.
- `feed/characters.md`: the account's own characters (level, gear, talents, professions, reputations), as last saved in the game, with quests, flight paths and collections; updated three times a day. Their level, gear, talents, professions and reputations minutes after each save: https://raw.githubusercontent.com/faresbn/Tazdingo/logs/characters.md (compare the recorded times, use the newer).
- Combat logs, on the repository's `logs` branch: https://raw.githubusercontent.com/faresbn/Tazdingo/logs/README.md is the guide and the list. Each dungeon and raid run has a report (damage, healing and tanking for every player, boss and trash apart) and a file per boss fight or stretch of trash with every event; open world is a summary of our own characters. Read the guide first.
- Auctionator's original files for Tuesdays and Fridays, on the `originals` branch: https://raw.githubusercontent.com/faresbn/Tazdingo/originals/README.md (large; their prices are in the files above).

## How the data stays current

- **Auction House prices:** each time the game saves Auctionator's file (a `/reload` or logout after a scan), the scan is imported and published within minutes. A save with no new scan adds nothing. Times quoted are when the scan was made, not when it was imported.
- **ForeverDB data** (recipes, trainers, abilities, vendor and other players' prices, item names): refreshed three times a day. When the game build changes, the full refresh takes a couple of hours.
- **Blizzard's posts:** collected every two hours.
- **Combat logs:** within about 40 minutes of the end of play, each finished combat log is filed on the `logs` branch: the last 14 days or 10 logs per character, whichever is more.
- **Characters:** within about 10 minutes of each logout or reload, each character's level, gear, talents, professions and reputations go to `characters.md` on the `logs` branch, under labels, not names. Three times a day `feed/characters.md` gets the same with completed quests, flight paths, collections and stats.

## How to answer

- **Prices:** open the market's map, then only the category file the item belongs to, or `alerts.md` for bargains, investments and movers. Quote the latest, typical or usual price with its scan time and steadiness. They're asking prices, not sales. Never mix markets.
- **Guides:** open the page from the guide map and say how current it is; Pre-launch means unverified in the live game.
- **Editing a page:** read it, keep everything still true, and submit the whole file through the inbox with its version from the guide map (instructions: TAZDINGO_INBOX.md in the project). If the page changed since, the inbox holds the edit; read it again.
- **People** use the website, not these files: https://faresbn.github.io/Tazdingo/

Item names, categories, vendor prices and recipes: Data from ForeverDB.net.
