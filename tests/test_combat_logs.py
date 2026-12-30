import gzip
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import combat_logs

ME, PET, MATE, STRANGER = "Player-1-0000000A", "Pet-0-1-1-1-1-0000000P", "Player-1-0000000B", "Player-1-000000FF"
MOB, BOSS = "Creature-0-1-1-1-100-00000001", "Creature-0-1-1-1-200-00000002"
RUN = "orc-warlock/2026-11-11/1801-shadowfang-keep"
ADV = "{unit},0000000000000000,100,100,0,0,0,0,0,0,0,0,0,0,0.0,0.0,1424,0.0,25"   # the 19 advanced-logging fields


def line(t, body):
    return f"11/11/2026 18:{t}  {body}\n"


def hit(t, src, src_name, src_flags, dst, dst_name, dst_flags, amount, spell="17919,\"Searing Pain\",0x4"):
    adv = ADV.format(unit=dst)
    return line(t, f'SPELL_DAMAGE,{src},"{src_name}",{src_flags},0x80000000,{dst},"{dst_name}",{dst_flags},0x80000000,'
                   f'{spell},{adv},{amount},{amount},-1,4,0,0,0,nil,nil,nil,ST')


def sample() -> str:
    me = (ME, "Myname-Realm", "0x511")
    out = [line("00:00.0000", "COMBAT_LOG_VERSION,22,ADVANCED_LOG_ENABLED,1,BUILD_VERSION,1.60.1,PROJECT_ID,18"),
           line("00:00.0000", 'ZONE_CHANGE,0,"Hillsbrad Foothills",0'),
           hit("00:01.0000", *me, MOB, "Hillsbrad Footman", "0xa48", 50),
           hit("00:02.0000", PET, "Cenobrus", "0x1111", MOB, "Hillsbrad Footman", "0xa48", 30, '3110,"Firebolt",0x4'),
           hit("00:02.5000", STRANGER, "Strangername-Realm", "0x518", MOB, "Hillsbrad Footman", "0xa48", 999),
           line("00:03.0000", f'SPELL_HEAL,{STRANGER},"Strangername-Realm",0x518,0x80000000,{ME},"Myname-Realm",0x511,0x80000000,'
                              f'774,"Rejuvenation",0x8,{ADV.format(unit=ME)},20,20,0,0,nil'),
           line("00:04.0000", f'UNIT_DIED,0000000000000000,nil,0x80000000,0x80000000,{MOB},"Hillsbrad Footman",0xa48,0x80000000,0'),
           hit("00:05.0000", STRANGER, "Strangername-Realm", "0x548", "Player-1-00000099", "Bystander-Realm", "0x548", 5),
           line("01:00.0000", 'ZONE_CHANGE,33,"Silverpine Forest",0'),
           line("01:00.5000", 'ZONE_CHANGE,33,"Shadowfang Keep",1'),
           line("01:10.0000", 'ENCOUNTER_START,2748,"Rethilgore",1,5,33')]
    for n in range(120):
        out.append(hit(f"01:{11 + n // 10}.{n % 10}000", MATE, "Matename-Realm", "0x512", BOSS, "Rethilgore", "0x10a48", 10))
    out += [hit("01:30.0000", *me, BOSS, "Rethilgore", "0x10a48", 70),
            line("01:31.0000", 'ENCOUNTER_END,2748,"Rethilgore",1,5,1,21000'),
            line("02:00.0000", 'ZONE_CHANGE,0,"Silverpine Forest",0'),
            hit("02:01.0000", MOB, "Hillsbrad Footman", "0xa48", *me, 40)]
    return "".join(out)


def git(folder, *args):
    return subprocess.run(["git", "-C", str(folder), *args], check=True, capture_output=True, text=True).stdout.strip()


class CombatLogs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.out, self.game = base / "branch", base / "Logs"
        self.game.mkdir()
        self.log = self.game / "WoWCombatLog-111126_180000.txt"
        self.log.write_text(sample(), encoding="utf-8")
        self.age(self.log, hours=1)
        self.saved = combat_logs.foreverdb_labels
        combat_logs.foreverdb_labels = lambda path: {ME: "Orc Warlock"}

    def tearDown(self):
        combat_logs.foreverdb_labels = self.saved
        self.tmp.cleanup()

    def age(self, path, hours=0, days=0):
        when = time.time() - hours * 3600 - days * 86400
        os.utime(path, (when, when))

    def files(self):
        return {p.relative_to(self.out).as_posix() for p in self.out.rglob("*") if p.is_file() and ".git" not in p.parts}

    def entries(self):
        return json.loads((self.out / "sources.json").read_text())["sources"][self.log.name]

    # --- filing

    def test_instance_run_is_kept_exactly_with_its_header(self):
        combat_logs.refresh(self.game, None, self.out)
        run = self.out / RUN
        header, body = gzip.decompress((run / "original.txt.gz").read_bytes()).split(b"\n", 1)
        source = self.log.read_bytes()
        self.assertTrue(source.startswith(header + b"\n"))
        self.assertIn(body, source)
        self.assertTrue(body.startswith(b"11/11/2026 18:01:00.0000  ZONE_CHANGE,33"))
        self.assertNotIn(b'ZONE_CHANGE,0,"Silverpine Forest"', body)
        entry = self.entries()["written"][0]
        boss = entry["encounters"][0]
        self.assertEqual((boss["name"], boss["result"], boss["seconds"]), ("Rethilgore", "kill", 21))
        self.assertIn("ENCOUNTER_END", (run / boss["file"]).read_text())
        self.assertEqual(entry["players"], ["Matename-Realm"])
        self.assertEqual((entry["date"], entry["start"], entry["file"]), ("2026-11-11", "18:01", f"{RUN}/report.md"))
        self.assertEqual({f"{RUN}/{p.name}" for p in run.iterdir()}, set(entry["files"]))
        self.assertNotIn("unchecked", entry)

    def test_open_world_is_ours_only(self):
        combat_logs.refresh(self.game, None, self.out)
        summary = (self.out / "orc-warlock/2026-11-11/1800-open-world.md").read_text()
        for wanted in ("Searing Pain", "Firebolt (pet Cenobrus)", "Hillsbrad Footman", "From another player: Rejuvenation 20", "Kills: 1"):
            self.assertIn(wanted, summary)
        for other in ("Strangername", "Bystander", "Matename", "999", "Player-"):
            self.assertNotIn(other, summary)

    def test_indexes_and_guide(self):
        combat_logs.refresh(self.game, None, self.out)
        guide = (self.out / "README.md").read_text()
        self.assertIn("How to use this folder efficiently", guide)
        self.assertIn("raw.githubusercontent.com/faresbn/Tazdingo/logs/", guide)
        self.assertIn("`orc-warlock/2026-11-11/index.md`", guide)
        day = (self.out / "orc-warlock/2026-11-11/index.md").read_text()
        self.assertIn("| Rethilgore | 18:01 | kill | 21 | `1801-shadowfang-keep/02-boss-rethilgore-kill.txt` |", day)
        self.assertIn("(1801-shadowfang-keep/report.md)", day)
        self.assertIn("`MELEE`", guide, "the guide explains the fight files")
        self.assertNotIn("{", guide)
        self.assertIn("1800-open-world.md", day)

    def test_a_settling_log_waits_and_an_unchanged_one_is_left(self):
        combat_logs.refresh(self.game, None, self.out)
        self.assertEqual(combat_logs.refresh(self.game, None, self.out)["unchanged"], 1)
        fresh = self.game / "WoWCombatLog-111126_190000.txt"
        fresh.write_text(sample())
        self.assertEqual(combat_logs.refresh(self.game, None, self.out)["waiting"], [fresh.name])

    def test_a_dungeon_logged_with_the_continents_id_is_still_a_run(self):
        # Forever logs Razorfen Kraul as ZONE_CHANGE,1,"Razorfen Kraul",0: only its boss fights give it away.
        text = sample().replace('ZONE_CHANGE,33,"Silverpine Forest",0', 'ZONE_CHANGE,1,"The Barrens",0')
        text = text.replace('ZONE_CHANGE,33,"Shadowfang Keep",1', 'ZONE_CHANGE,1,"Razorfen Kraul",0')
        self.log.write_text(text)
        self.age(self.log, hours=1)
        combat_logs.refresh(self.game, None, self.out)
        self.assertIn("orc-warlock/2026-11-11/1801-razorfen-kraul/report.md", self.files())
        self.assertNotIn("barrens", " ".join(self.files()))

    def test_now_files_a_log_still_being_written(self):
        fresh = self.game / "WoWCombatLog-111126_190000.txt"
        fresh.write_text(sample().replace("11/11/2026", "11/13/2026"))
        self.assertIn(fresh.name, combat_logs.refresh(self.game, None, self.out, settled=0)["filed"])

    def test_a_log_that_grew_replaces_what_it_wrote(self):
        combat_logs.refresh(self.game, None, self.out)
        before = self.files()
        self.log.write_text(sample() + hit("03:00.0000", MOB, "Hillsbrad Footman", "0xa48", ME, "Myname-Realm", "0x511", 40))
        self.age(self.log, hours=1)
        combat_logs.refresh(self.game, None, self.out)
        self.assertEqual(self.files(), before, "the same files, not second copies")

    # --- what was filed before 23 December

    def test_a_log_skipped_at_level_60_is_filed_now(self):
        info = self.log.stat()
        self.out.mkdir()
        (self.out / "sources.json").write_text(json.dumps({"sources": {self.log.name: {
            "bytes": info.st_size, "modified": int(info.st_mtime), "written": [], "skipped": ["Orc Warlock"]}}}))
        self.assertEqual(combat_logs.refresh(self.game, None, self.out)["filed"], [self.log.name])
        self.assertIn(f"{RUN}/report.md", self.files())
        self.assertNotIn("skipped", self.entries())
        self.assertEqual(combat_logs.refresh(self.game, None, self.out)["unchanged"], 1)

    def test_an_old_run_is_converted_once(self):
        combat_logs.refresh(self.game, None, self.out)
        fresh = {f: (self.out / f).read_bytes() for f in self.files()}
        state = json.loads((self.out / "sources.json").read_text())
        written = state["sources"][self.log.name]["written"]
        old = f"{RUN}.txt"
        (self.out / old).write_bytes(gzip.decompress((self.out / RUN / "original.txt.gz").read_bytes()))
        for p in (self.out / RUN).iterdir():
            p.unlink()
        (self.out / RUN).rmdir()
        written[0] = {k: written[0][k] for k in ("kind", "character", "date", "place", "start", "end", "bytes", "lines", "players", "source")}
        written[0].update(file=old, encounters=[{"name": "Rethilgore", "start_line": 3, "end_line": 125}])
        (self.out / "sources.json").write_text(json.dumps(state))
        self.log.unlink()   # the game's copy may be long gone
        self.assertEqual(combat_logs.refresh(self.game, None, self.out)["converted"], [old])
        self.assertEqual({f: (self.out / f).read_bytes() for f in self.files()}, fresh, "as if it had been filed today")
        self.assertEqual(combat_logs.refresh(self.game, None, self.out)["converted"], [])

    # --- retention

    def test_retention_keeps_14_days_or_the_last_10_whichever_is_more(self):
        self.out.mkdir()
        today = datetime(2026, 12, 31)

        def entry(date, character="Orc Warlock"):
            path = f"{character.lower().replace(' ', '-')}/{date}/0100-x.txt"
            (self.out / path).parent.mkdir(parents=True, exist_ok=True)
            (self.out / path).write_text("x")
            return {"kind": "instance", "character": character, "date": date, "start": "01:00", "file": path}
        recent = [entry(f"2026-12-{d:02d}") for d in range(18, 32)]                    # 14 logs within 14 days: all kept
        old = [entry(f"2026-11-{d:02d}") for d in range(1, 6)]                         # older, beyond the last 10: removed
        idle = [entry(f"2026-10-{d:02d}", "Troll Rogue") for d in range(1, 13)]        # 12 old ones: the last 10 kept
        run = {**entry("2026-10-31"), "files": ["orc-warlock/2026-10-31/0100-run/report.md", "orc-warlock/2026-10-31/0100-run/original.txt.gz"]}
        run["file"] = run["files"][0]
        (self.out / "orc-warlock/2026-10-31/0100-run").mkdir()
        for f in run["files"]:
            (self.out / f).write_text("x")
        old.append(run)
        record = {"sources": {"a": {"written": recent + old + idle}}}
        removed = combat_logs.retain(record, self.out, today)
        self.assertFalse((self.out / "orc-warlock/2026-10-31/0100-run").exists(), "every file of a run goes")
        self.assertEqual(sorted(removed), sorted(e["file"] for e in old + idle[:2]))
        self.assertTrue(all((self.out / e["file"]).exists() for e in recent + idle[2:]))
        self.assertFalse(any((self.out / e["file"]).exists() for e in old + idle[:2]))
        self.assertTrue(all(e.get("expired") for e in old + idle[:2]))

    # --- the branch: one commit, force-pushed; pruning only what's safely pushed

    def setup_remote(self):
        base = Path(self.tmp.name)
        remote, repo = base / "remote.git", base / "repo"
        subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        git(repo, "remote", "add", "origin", str(remote))
        git(repo, "config", "user.name", "Test")
        git(repo, "config", "user.email", "test@example.com")
        return remote, repo

    def test_the_branch_never_keeps_history(self):
        remote, repo = self.setup_remote()
        report = combat_logs.run(self.game, None, self.out, repo)
        self.assertNotEqual(report["published"], "unchanged")
        self.assertEqual(git(remote, "rev-list", "--count", "logs"), "1")
        self.assertIn(f"{RUN}/report.md", git(remote, "ls-tree", "-r", "--name-only", "logs"))
        self.assertEqual(combat_logs.run(self.game, None, self.out, repo)["published"], "unchanged")
        second = self.game / "WoWCombatLog-111226_180000.txt"
        second.write_text(sample().replace("11/11/2026", "11/12/2026"))
        self.age(second, hours=1)
        combat_logs.run(self.game, None, self.out, repo)
        self.assertEqual(git(remote, "rev-list", "--count", "logs"), "1", "still a single commit")
        self.assertIn("orc-warlock/2026-11-12/index.md", git(remote, "ls-tree", "-r", "--name-only", "logs"))
        self.assertEqual(git(self.out, "log", "-1", "--format=%ae"), "test@example.com")

    def test_a_co_players_branch_with_their_characters(self):
        remote, repo = self.setup_remote()
        fdb = Path(self.tmp.name) / "ForeverDB.lua"
        fdb.write_text("x")
        page = {"characters": [{"label": "Orc Warlock"}]}
        with unittest.mock.patch("characters.read", lambda *paths: page), \
             unittest.mock.patch("feed.characters", lambda record: "# Characters: progression\n\nOrc Warlock\n"):
            combat_logs.run(self.game, fdb, self.out, repo, branch="logs-someone", with_characters=True)
        files = git(remote, "ls-tree", "-r", "--name-only", "logs-someone")
        self.assertIn("characters.md", files)
        self.assertIn(f"{RUN}/report.md", files)
        guide = git(remote, "show", "logs-someone:README.md")
        self.assertIn("raw.githubusercontent.com/faresbn/Tazdingo/logs-someone/", guide)
        self.assertIn("`characters.md`", guide)
        self.assertNotIn("logs", git(remote, "branch", "--list", "logs"), "the owner's branch is untouched")

    def test_character_status_is_published_with_no_new_log(self):
        remote, repo = self.setup_remote()
        fdb, ofa = Path(self.tmp.name) / "ForeverDB.lua", Path(self.tmp.name) / "OneForAll.lua"
        fdb.write_text("x")
        for level in (29, 30):
            ofa.write_text(str(level))
            with unittest.mock.patch("characters.read", lambda foreverdb, att, oneforall: oneforall.read_text()), \
                 unittest.mock.patch("feed.characters", lambda record: f"level {record}\n"):
                report = combat_logs.run(self.game, fdb, self.out, repo, with_characters=True, oneforall=ofa)
            self.assertNotEqual(report["published"], "unchanged")
            self.assertEqual(git(remote, "show", "logs:characters.md"), f"level {level}")

    def test_an_upload_sends_only_what_changed(self):
        remote, repo = self.setup_remote()
        git(remote, "config", "receive.unpackLimit", "1")   # keep each upload as the pack that was sent
        git(remote, "config", "receive.autogc", "false")
        combat_logs.run(self.game, None, self.out, repo)
        (self.out / "big.bin").write_bytes(os.urandom(300_000))   # stands in for the logs already on the branch
        combat_logs.publish(self.out)
        size = lambda: sum(p.stat().st_size for p in (remote / "objects/pack").glob("*.pack"))
        before = size()
        (self.out / "characters.md").write_text("level 30\n")
        combat_logs.publish(self.out)
        self.assertLess(size() - before, 20_000, "the new page, not the whole branch again")
        self.assertEqual(git(remote, "rev-list", "--count", "logs"), "1")

    def test_a_failed_push_is_retried_next_run(self):
        remote, repo = self.setup_remote()
        combat_logs.run(self.game, None, self.out, repo)
        (self.out / "characters.md").write_text("level 30\n")
        git(self.out, "remote", "set-url", "origin", str(Path(self.tmp.name) / "offline.git"))   # the network drops
        with self.assertRaises(RuntimeError):
            combat_logs.publish(self.out)
        git(self.out, "remote", "set-url", "origin", str(remote))
        self.assertNotEqual(combat_logs.publish(self.out), "unchanged", "committed but never pushed (29 December)")
        self.assertEqual(git(remote, "show", "logs:characters.md"), "level 30")
        self.assertEqual(combat_logs.publish(self.out), "unchanged")

    def test_unreadable_characters_never_stop_the_logs(self):
        remote, repo = self.setup_remote()
        fdb = Path(self.tmp.name) / "ForeverDB.lua"
        fdb.write_text("x")   # not a ForeverDB file: characters.read refuses it
        report = combat_logs.run(self.game, fdb, self.out, repo, with_characters=True)
        self.assertIn("not read", report["characters"])
        self.assertIn(f"{RUN}/report.md", git(remote, "ls-tree", "-r", "--name-only", "logs"))

    def test_old_game_logs_go_only_once_pushed(self):
        remote, repo = self.setup_remote()
        combat_logs.checkout(self.out, repo)
        combat_logs.refresh(self.game, None, self.out)
        self.age(self.log, days=8)
        self.assertEqual(combat_logs.prune(self.game, self.out), [], "nothing is pushed yet")
        combat_logs.run(self.game, None, self.out, repo)   # re-files (its time changed), pushes, then prunes
        self.assertFalse(self.log.exists())
        self.assertIn(f"{RUN}/original.txt.gz", git(remote, "ls-tree", "-r", "--name-only", "logs"))

    def test_a_game_log_stays_if_any_of_its_files_is_missing(self):
        remote, repo = self.setup_remote()
        combat_logs.run(self.game, None, self.out, repo)
        (self.out / RUN / "original.txt.gz").unlink()
        combat_logs.publish(self.out)
        info = self.log.stat()
        with unittest.mock.patch("combat_logs.KEEP_DAYS", 0):
            self.assertEqual(combat_logs.prune(self.game, self.out, now=info.st_mtime + 60), [])
        self.assertTrue(self.log.exists())


if __name__ == "__main__":
    unittest.main()
