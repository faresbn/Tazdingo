# Auctionator originals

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
| `2026-12-25T0832Z.lua` | Fri 25 Dec 2026 |
| `2026-12-22T1314Z.lua` | Tue 22 Dec 2026 |
| `2026-12-18T2018Z.lua` | Fri 18 Dec 2026 |
| `2026-12-15T2023Z.lua` | Tue 15 Dec 2026 |
| `2026-12-11T1528Z-v2.lua` | Fri 11 Dec 2026 |
| `2026-12-08T1305Z.lua` | Tue 08 Dec 2026 |
| `2026-11-28T1253Z.lua` | Tue 01 Dec 2026, Fri 04 Dec 2026 |
| `2026-11-24T1600Z.lua` | Fri 27 Nov 2026 |
