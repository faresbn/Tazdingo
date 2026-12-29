# Settled decisions

Each line is something Fares decided, or approved, with the reason and the date. Flag it before proposing to change one. Newest first within each group.

## Site design overhaul (30 October)

Asked for by Fares on 30 October ("I want to very quickly notice there's nothing there I want to skim through") and built while he was away; plan, brief and reviews in `docs/sessions/2026-10-30-design-overhaul/`.
- **Guide pages are tabbed** (was: one long scroll with an aside). Classes, specs, professions and world pages open on a cheatsheet and our take; the rest sits in tabs (In depth, Hybrid builds, Macros, Abilities, Trainers and recipes, Where to gather, Field findings, Sources). Every section is still in the page and reads in order without JavaScript; any `#anchor` opens its tab. More lists stay single pages.
- **"At a glance" became "Cheatsheet"** (supersedes the first of the four sections below). It assumes the basics are known and gives the build, priority, stats, key levels and traps, with standard labels per page type (docs/chatgpt/UPDATING.md). "Pick it for" is lifted onto cards in place of the meta summaries. The old heading is still accepted. A changed cheatsheet goes to review, like the recommendation.
- **Menus carry one link per page**, open under their own word, and leave out summaries. "Sources and credits" lives in the footer only.
- **Auction House:** the overview is a tabbed board (Deals, Investments, Short supply, Movers, Always listed, Patterns) under a strip of headline figures; market pages are the searchable list with views. Deals are items at least 20% under their usual price (was: 30% and outside the normal spread, which left 2 of 89); exceptional ones keep the old test and come first. "Below vendor price" is flagged only for Rare or better items and recipes worth at least 1 silver a unit.
- **Professions overview leads with the gold-making pages** (What to craft, Materials, Camping, Waylaid Crates); the professions follow as a compact grid.
- **Oxblood is used** as the design decision below always said: for the open tab, the menu rule and the cheatsheet's margin line only.

## Fewer ForeverDB API requests (22 December)

Approved by Fares on 22 December, to stay inside the free allowance.

- **The full item list is no longer fetched** (243 of about 300 requests at each new build), nor the poisons, dungeons, battlegrounds and zones lists, which nothing read. Categories come from each item's own details. The list had also covered two small gaps: items that were blank when saved and have since become known are now asked for again once `item_names.py` (no key) has a name for them; an item ForeverDB later recategorises keeps its old category until `fetch --full`, as vendor prices already do.
- **Every API run logs its request count, any limit it hit, and the allowance ForeverDB states.**
- **The pace stays at about one request a second**, though the key's limits turned out to be 30 requests a minute and 5,000 a day (stated by the API on 22 December; the script was written for 60 and 10,000). Fares: with the volume cut, slow it down later only if limits still cause problems. The fix then is `PAUSE` in `scripts/foreverdb_api.py`, from 1.05 to about 2.1 seconds.

## Auctionator originals off main; faster imports (16 December)

Approved by Fares on 16 December.

- **Auctionator originals are no longer kept on `main`** (supersedes, for Auctionator, 30 October's "Original Lua files are committed" and 15 December's "one original a day"). Each file is about 13 MB, they grow, and nothing reads them: the extracts in `data/market/` hold every price and daily figure. A few are kept on the **`originals` branch**, rebuilt as one commit and force-pushed by each import, like the `logs` branch (`scripts/originals.py`):
  - anchor days are every Tuesday and Friday (UTC days, as scan days are);
  - for each anchor day D, the last original whose scan time is on or before the end of D is kept; it may be from an earlier day when D had no scan, and one file can serve two anchor days;
  - a day's file is settled only once a scan from after D arrives;
  - files are kept for the anchor days within the last 30 days, counting back from the newest scan; if that leaves fewer than 5 files, the last 5 anchor files are kept instead.

  The Mac keeps the branch's clone (`~/Library/Application Support/Tazdingo/originals-branch`) and the newest original (`originals-pending/` beside it, so a later scan can settle the previous anchor day), both outside iCloud and created on first use. A failure there is logged (`ORIGINALS BRANCH NOT UPDATED`) and never blocks or undoes the scan import. Originals sent through the inbox are filed as scans and not kept. Other addons' files are still committed to `main` as they arrive. The old originals stay in `main`'s history until a one-time rewrite on the Mac.
- **A scan import runs only the import's own tests and the build before it pushes** (an exception to "run what GitHub Actions runs before every push", for `ingest.py` only): `IMPORT_TESTS` in `scripts/ingest.py` (ingestion, the market store, market prices, the feed, originals), then `build.py`; either failing still undoes the import. A scan changes data, not code, and GitHub's publish run (`pages.yml`) still runs every test, the build and the site check, and publishes nothing if one fails. Every other push still runs the full checks first.
- **The ForeverDB API is refreshed every 56 hours** (three a week; was 3½ days, 84 hours). The timing lives in the watcher on the Mac.

## Keeping the repository small (15 December)

Fares asked for avoidable failures to be found and for bloat to be eliminated and avoided over time; the plan was approved ("Yes, all of it").

- **One original Auctionator.lua a day, the first of each UTC day** (superseded on 16 December: Auctionator's originals moved to the `originals` branch; reconsiders 30 October, which kept every upload). Each is about 13 MB and holds 21 days of history, so a copy per scan made up about 70% of the repository's growth; every scan's prices are still in its scan record. Other addons' files are still kept every time. The history already written stays: removing it would mean force-pushing `main`.
- **The daily archive is one file per day** (`data/market/<market>/daily/<YYYY-MM-DD>.json`), written when the day is finished and rewritten only if a later upload changes it. The month files were rewritten whole by every import (20 MB on 15 December, about 53 MB by the month's end), which iCloud uploaded again each time and which hit a size cap on 13 December. `market_store.py split-months` converted them; all 48 days came out identical.
- **Limits get room to grow:** Auctionator.lua up to 64 MiB in the parser; 30 minutes for the publish build and the older ingest workflow. The inbox Site's 25 MB upload limit stays until it is redeployed (through Codex, `inbox-site/README.md`); the Mac watcher doesn't use it.

## AllTheThings (8 December)

- **The 8-hourly job adds AllTheThings' progress to the character snapshots** (Fares: "I want to add AllTheThings to the update scripts"; plan approved "Yes, build it"). Per character: the IDs of quests completed, flight paths, areas explored, achievements and spells known; for the account, mounts, pets, toys, titles and appearances. `feed/characters.md` shows the counts; `data/characters.json` keeps the ID lists.
- **The same labels and the same exception as ForeverDB.lua:** a character is copied only when ForeverDB has labelled its player ID; names, IDs, realms, settings and profiles aren't copied, and AllTheThings.lua isn't committed (it names the account's characters).
- **Counts and IDs, not names,** for now: our data has no quest, flight-path or area name tables, and the game's IDs are enough to look one up.

## A co-player's PC (12 November)

- **A co-player gets a free GitHub account** (Fares: "Free GitHub account"), set up by Fares and fully controlled by Codex on their Windows PC ("it will only be for this sort of stuff"). Codex there must say what access it needs when it's blocked, not work around it.
- **Their scans go through the inbox** (no writes to `main`); **their characters and combat logs go to their own branch, `logs-<username>`**, rebuilt and force-pushed like `logs`, by the same retention and level-60 rules. Their characters live there (`characters.md`), since `feed/characters.md` in `main` is the owner's. `data/game.json` `co_players` lists the branches for the feed map.

## ForeverDB's API on a new build (11 November)

- **A build change refetches the lists, not every item** (was: everything again, about two hours): item details (vendor prices, categories) are copied from the previous build's cache and only new items are fetched. Fares: "I don't think you need to download the whole new build". `foreverdb_api.py fetch --full` still fetches everything, for a big patch.

## Update order (29 December)

Decided by Fares on 29 December, after the Hyjal Summit raid of the night before waited 15 hours behind a failed ForeverDB download.
- **Each upload is a task of its own, in this order: combat logs, character status (gear, talents, profession levels), Auction House prices, character details (quests, performance), ForeverDB last** ("the ForeverDB download is a separate task entirely and is the lowest priority of the upload tasks"). One failing never stops the next.
- **Combat logs upload by themselves,** checked every 10 minutes: once the game is closed, or after 30 minutes without a new line while it's open. They need nothing from ForeverDB and don't wait for an import.
- **Character status comes from the OneForAll addon and uploads with the combat logs** ("Yes, build it"): level, gear with enchant numbers, talent points per tree, professions and reputations, as `characters.md` on the `logs` branch within about 10 minutes of a `/reload` or logout. It goes there, not to `main`, because a push to `main` waits for about 15 minutes of website checks. Whichever addon saved a character last wins, and each part of the page says when it was recorded. ForeverDB's addon had stopped recording one character on 23 December.
- **The same labels and the same exception as ForeverDB.lua:** only characters ForeverDB has labelled; names, IDs, realms, places, bags and bank aren't copied, and OneForAll.lua isn't committed.
- **Character details have their own job and their own publish**, before the ForeverDB download, so when both change the checks run twice.
- **A health check whose commands were refused doesn't count as the day's check.** It keeps the evidence and tries again at the next time.

## Combat logs, compact and at every level (23 December)

Approved by Fares on 23 December ("the logs need to be streamlined to remove bloat but still contain all the different pieces that make them comprehensive"). Supersedes the lines marked below in the 11 November list.
- **Each instance run is a folder, not one raw file** (`scripts/combat_fights.py`): `report.md` (damage, healing and tanking for everyone, boss and trash apart), `players.md` (stats, gear, talents, buffs), numbered fight files with every event of every pull and boss fight in short form, and `original.txt.gz`. It's for studying trash as well as bosses, any role, and anyone in the group, with ChatGPT reading one fight at a time; a raw log was 20 to 30 MB and only its boss fights could be found. A run takes about a fifth of the space, or a tenth once GitHub packs it.
- **Nothing is dropped, and that's checked.** Every line belongs to one section, and each run's totals are added back up from the fight files and compared with the log; a run that doesn't match says so in its report. The compressed original is exact, so it still uploads to Warcraft Logs once unzipped.
- **Level 60 is filed like any other level** (was: none of it). The logs skipped since 19 December are filed by the first run.
- **Per-second figures use only the fights a player was in,** so someone who joined halfway compares fairly.
- **Level-60 game logs are deleted from the Mac after a week too,** once the branch has the compressed original.

## Combat logs (11 November)

Decided by Fares on 11 November.
- **Combat logs are filed in the public repository, on its own `logs` branch** (was: `logs/` in `main`, for an evening), by the 8-hourly job (`scripts/combat_logs.py`). The branch is rebuilt as a single commit and force-pushed each run, so GitHub keeps no history of old logs; Fares approved that force-push ("Logs branch"). It's the only branch ever force-pushed. The 76 MB filed into `main` on 11 November stays in `main`'s history (rewriting `main` wasn't asked for).
- **Retention:** for each character (below level 60 only, until 23 December), the last 14 days or the last 10 logs, whichever keeps more ("sometimes a character hasn't been played for days so we need 10 logs instead").
- **Level 60: none of it** (superseded 23 December). A level-60 character's logs aren't filed or deleted ("I'll just upload to Warcraft Logs at level 60").
- **Instance runs are kept exactly as the game wrote them** (compressed, beside a readable form, since 23 December)**,** every player and name included, so they upload to Warcraft Logs: "there's no big deal with the logs being on my repo even if it's public. The logs would be public on Warcraft Logs anyway." No second, relabelled copy ("I don't want duplicates of them").
- **Open world keeps only our own characters,** as concise but thorough summaries; other players appear only as "another player".
- **ChatGPT gets the complete instance logs,** through `logs/README.md`: a guide to using the folder efficiently and an index of everything in it, with each encounter's line numbers.
- **Game logs over a week old are deleted** from `_forever_/Logs` once filed.

## Characters (9 November)

Decided by Fares on 9 November.
- **The 8-hourly job tracks the account's characters** from ForeverDB.lua, alongside the public ForeverDB data: "the idea was that the 8 hourly job reads the ForeverDB.lua and updates Tazdingo with the public website data as well."
- **Labels, not names** ("Orc Warlock"): the repository is public. Character names, player IDs and realms aren't copied.
- **ForeverDB.lua itself isn't committed**, an exception to committing addon files unchanged: it also holds other players (guild members, inspected players, ForeverDB's suspected-bot list). Only the extract in `data/characters.json` is kept. Nothing about characters goes on the website.

## A public repository, a feed and an inbox (30 October)

Decided by Fares on 30 October; the plan, research and review are in `docs/sessions/2026-10-30-public-inbox/`.
- **The repository is public** (was: private, only `dist/` published): "there's no actual added value in keeping the repo private". The site stays impersonal; the repository isn't. Commits from 30 October use the GitHub private address (`195290664+faresbn@users.noreply.github.com`); older commits keep the work address.
- **Original Lua files are committed** (for Auctionator's, superseded on 16 December by the `originals` branch; was: never commit SavedVariables): "lua files are not secrets ... They're just game data". Any addon's file, kept unchanged at `data/captures/<environment>/<addon>/`.
- **ChatGPT reads the repository, visitors read the website.** `feed/index.md` is a map only ("a guide that sends ChatGPT into each file as needed"); prices are small committed markdown files in `feed/`; guide pages are read straight from `content/`. "I still want the website to be the main place that faresbn.github.io/Tazdingo/ takes visitors."
- **ChatGPT writes through the inbox** (was: ChatGPT commits directly). Codex and Claude still commit to `main`; Fares can override either on request.
- **A route for anyone without GitHub exists** (was: parked), for Fares and any co-player: a hidden form at `inbox/` on the site, a personal key each, and the instructions in `docs/chatgpt/TAZDINGO_INBOX.md`.
- **The receiver is a second ChatGPT Site** (`inbox-site/`), so the system gains no new service: "the more third-party services we throw in, the harder it is to keep track of an otherwise very simple system". A Cloudflare Worker is the fallback; Vercel and Google Apps Script were rejected. The news relay keeps its rule of never holding GitHub credentials; the inbox Site holds a token limited to this repository.
- **Truth is checked by provenance, attribution and review, not by code.** Enforced rules: findings need a confidence, a date and how they're known, and are never deleted; source summaries link their sources; costs name their source; links are plain and real. Personal keys make every submission attributable. Fares approves, as pull requests: a page set Live, a changed recommendation, a finding marked outdated, a site no page has cited before. A free GitHub Models comment was left out for now.
- **"Co-player", not a name,** in the docs: "not for anonymity but for inclusivity (it can be anyone)".

## The Auction House (27 October, evening)

- **The Auction House is the priority** (Fares): "push the envelope on AH tracking" while still improving the rest.
- **Every scan is kept** (Fares): per-scan tracking "up to and including the past 30 scans or 30 days (whichever is further back in time)"; older scans fold into a permanent daily archive. Three or four scans a day are planned after launch.
- **Alerts and investments** (Fares): unusually low prices on the homepage; track what's worth investing in; study patterns by time of day, weekday and raid season, and how well things sell. The data holds no sales, so "how well it sells" is shown as listing activity and every alert says which scan recorded it (`scripts/market.py`).
- **The investment watch skips volatile, too-new and thinly listed items**, following the gold-making rule below.
- **PvP lives with classes and specs** (Fares): a dedicated PvP section per class and spec; no general PvP section yet, as no full dungeon and raid section is needed yet. Writing it belongs to the next content phase.
- **Taken autonomously on Fares's instruction, reversible:** the menu says "Auction House" (addresses stay `prices/`); the strapline is "An unofficial field guide and market tracker for World of Warcraft: Forever" (Fares disliked "A Horde-side field guide"; the game name stays spelled out); More has an overview page; search sits on every page; ForeverDB API data is fetched from the Mac (an Actions secret would be a repository settings change). See `docs/sessions/2026-10-27-site-plan/plan.md`.

## What the site is

- **No homepage repository changelog** (27 Oct): Fares removed “Latest in Tazdingo” from the front page. The class picker takes the full row. Individual pages retain their source/update history.

- **A nest in the corner, not a competitor** (26 Oct). ForeverDB, Wowhead and others do databases and guides at scale; Tazdingo records our own prices and findings and curates the best of everyone else, credited. ForeverDB's Auction House is a second opinion, not a rival.
- **Everything is the journal** (26 Oct). There are no "journal entries": the site is made of living pages (one per spec, class, profession, world topic and More list) that grow over time. Updates come from conversations in the shared ChatGPT project.
- **Who it's for** (26 Oct). It's public and impersonal: it never names Fares or any co-player and never mentions ChatGPT. ChatGPT reads the plain-text files; people read the pages.
- **The front page is a dashboard** (27 Oct): countdown with a Pre-launch checklist tag, the Auction House card, Blizzard's latest posts, class picker (the changelog was removed, below). Fares found the earlier front page "a bit meaningless" and asked for a blue tracker.

## Name and brand

- **Authentic imagery first** (27 Oct): Fares authorised official/publicly reusable Warcraft scenes, creatures, weapons and objects, with sources and credits. This supersedes the earlier generated-only/own-screenshots-only restriction. Use documented reuse terms; distinguish Classic art from Forever screenshots; keep original compositions and separate site branding.

- **Tazdingo** (27 Oct): selected by Fares; rename the site and repository, keep GitHub Pages. Horde identity comes through races, landmarks and perspective rather than red faction colour. Alliance content remains welcome. "Loktar Ogar" can be used playfully in wider Horde/Orc contexts.
- **News classification** (27 Oct): read full Blizzard posts and linked articles, classify dedicated Forever news versus mixed roundups, and hold ambiguous/unreadable articles back. Mixed roundups get a tag on the inner page and never appear on the homepage.
- **Visitor refresh** (27 Oct): a small read-only relay is authorised, with cache/load controls. It is separate from Pages hosting; GitHub Actions continues to collect directly from Blizzard. No private publishing credentials enter browser code.


- **Historical name: Forever Ledger, "Ledger" for short** (26 Oct, superseded by Tazdingo on 27 Oct), with the sub-header "An unofficial journal for World of Warcraft: Forever" (game name spelt out, for legal clarity). Trail & Tally ("T&T") is the alternative Fares liked. The name lives in one constant (`SITE_NAME` in scripts/pages.py).
- **Domain: not yet chosen** (26 Oct). Blizzard's Legal FAQ says no to domains containing "some portion of your product names", so "forever" in a domain carries some risk; Fares decides when he buys one.
- **Earlier generated-only direction, superseded above** (26 Oct): no logos, key art, screenshots we didn't take, game typefaces or lookalikes, official frames or copied layouts. Footer: not affiliated, plus Blizzard's trademark notice.
- **Images must look like they're from inside the game** (27 Oct): in-game scenes and item-like objects, high-definition and hand-painted in feel, never abstract art. Originally generated through Codex until launch; superseded by authentic sourced imagery above.
- **The design is a quartermaster's field ledger** (27 Oct, after a design consultation): a canvas work surface, a paper sheet, spruce-ink links, an oxblood accent; gold, silver and copper only for money; class colours only for classes. Literata for headings, Source Sans 3 for text. Light and dark follow the device, with a toggle.

## Content

- **Summaries, never copies** (26 Oct): every page summarises guides in our own words, cites them, and links them. Diversify: Wowhead, Icy Veins, ForeverDB, WoWSims, Method, Warcraft Tavern and others, not ForeverDB alone.
- **Pre-launch data is labelled and replaceable** (26 Oct). Pages are Pre-launch by default and become Live only when checked in the live game (27 Oct, after the senior review).
- **Four sections per page** (27 Oct): At a glance (a Cheatsheet since 30 Oct), What the guides say, Field findings, Read more. Findings are dated entries with a confidence (idea, testing, tested, outdated), never deleted, only marked outdated.
- **Per-spec pages with hover menus** (27 Oct). Specs include hybrid builds; placeholder pages are acceptable but link to the best guides.
- **Scope of tracking** (26 Oct): prices and volatility, classes and specs, professions, camping, Legacy, Merchant's Favor, rares, zones, dungeons and raids, collections, addons, macros, known issues (including macOS).

## Prices

- **Typical price is the median of daily lows over the last seven days** (26 Oct), after real Beta data showed troll listings and one-day spikes.
- **Volatility matters as much as the price** (26 Oct): every item shows steadiness, and the gold-making tables skip volatile or thinly traded items.
- **Beta data is a reference sample** (26 Oct): only the items the tables need, labelled Beta; the full Beta catalogue isn't published. The launch level cap is 60 (the Beta's was 30).

## How updates arrive

- **ChatGPT commits directly** (26 Oct; superseded on 30 Oct by the inbox, above). A route for someone without a GitHub account was parked on 27 Oct and built on 30 Oct.
- **When to write is ChatGPT's call** (26 Oct), guided by UPDATING.md.
- **A record and a backup of every change** (27 Oct): kept automatically by the archive Action in `archive/`, so the record doesn't depend on ChatGPT.

## Working practice

- **Checkpoints to GitHub every 25–40 minutes on long runs, with updates in chat** (26 Oct).
- **Update the packages the repo's work needs** (27 Oct): for this repo, keep tools current (Node, Codex, Python) when they're outdated or vulnerable.
- **Leave a running record** (27 Oct): docs/HANDOVER.md, kept current, so another thread, LLM or machine can carry on.


## Recommendation evidence (27 October 2026)

Each guide now distinguishes a short **Tazdingo recommendation** from attributed source detail and Field findings. It should resolve obsolete factual conflicts against later official changes, and explain real trade-offs by role, level, equipment and encounter rather than vote between websites. Source dates and model snapshots do not establish in-game verification. Market tables describe estimated listing margins and priced fill bundles; they cannot establish sales, demand, total crate cost or guaranteed profit. See `docs/sessions/2026-10-27-content-review/review.md` for the initial sweep's scope and remaining uncertainty.
