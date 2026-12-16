import subprocess
import sys
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import originals

STAMP = 1_793_000_000  # 2026-10-26 07:33 UTC


def git(folder, *args):
    return subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, check=True).stdout.strip()


def stamp(text: str) -> int:
    return int(datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc).timestamp())


def name(text: str) -> str:
    return originals.moment(stamp(text)) + ".lua"


class Originals(unittest.TestCase):
    """Other addons' files, kept on main as they arrived."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = Path(self.dir.name)
        self.source = self.root / "AllTheThings.lua"
        self.source.write_bytes(b"ATTAccountWideData = {}\n")

    def tearDown(self):
        self.dir.cleanup()

    def test_kept_by_environment_addon_and_time(self):
        kept = originals.keep(self.root, self.source, "forever", "AllTheThings.lua", STAMP)
        self.assertEqual(kept.relative_to(self.root).as_posix(), "data/captures/forever/allthethings/2026-10-26T0733Z.lua")
        self.assertEqual(kept.read_bytes(), self.source.read_bytes())

    def test_same_file_twice_is_kept_once_and_a_different_one_gets_a_new_name(self):
        first = originals.keep(self.root, self.source, "forever", "AllTheThings", STAMP)
        self.assertEqual(originals.keep(self.root, self.source, "forever", "AllTheThings", STAMP), first)
        self.source.write_bytes(b"ATTAccountWideData = { x = 1 }\n")
        second = originals.keep(self.root, self.source, "forever", "AllTheThings", STAMP)
        self.assertEqual(second.name, "2026-10-26T0733Z-v2.lua")
        self.assertNotEqual(second.read_bytes(), first.read_bytes())

    def test_addon_names(self):
        self.assertEqual(originals.addon_slug("Auctionator.lua"), "auctionator")
        with self.assertRaises(ValueError):
            originals.addon_slug(".lua")


class AnchorDays(unittest.TestCase):
    """Auctionator's originals: the last file on or before each Tuesday and Friday (UTC)."""

    def kept(self, *times):
        return {n: [str(d) for d in days] for n, days in originals.select(name(t) for t in times).items()}

    def test_the_last_scan_of_each_anchor_day(self):
        kept = self.kept("2026-12-08 09:00", "2026-12-08 21:00", "2026-12-09 10:00", "2026-12-11 08:00",
                         "2026-12-11 23:59", "2026-12-12 01:00")
        self.assertEqual(kept, {name("2026-12-08 21:00"): ["2026-12-08"], name("2026-12-11 23:59"): ["2026-12-11"]},
                         "Saturday's scan settles Friday and serves no anchor day yet")

    def test_an_anchor_day_with_no_scan_takes_the_last_one_before_it(self):
        kept = self.kept("2026-12-07 10:00", "2026-12-08 22:00", "2026-12-10 12:00", "2026-12-12 09:00")
        self.assertEqual(kept[name("2026-12-10 12:00")], ["2026-12-11"], "Friday had no scan: Thursday's serves it")
        self.assertNotIn(name("2026-12-07 10:00"), kept)

    def test_two_anchor_days_can_share_one_file(self):
        kept = self.kept("2026-11-24 16:00", "2026-11-28 12:53", "2026-12-05 17:01")
        self.assertEqual(kept, {name("2026-11-24 16:00"): ["2026-11-24", "2026-11-27"],
                                name("2026-11-28 12:53"): ["2026-12-01", "2026-12-04"]})

    def test_the_newest_anchor_day_is_kept_before_it_is_settled(self):
        kept = self.kept("2026-12-14 19:00", "2026-12-15 08:00")
        self.assertEqual(kept[name("2026-12-15 08:00")], ["2026-12-15"])
        later = self.kept("2026-12-14 19:00", "2026-12-15 08:00", "2026-12-15 20:23")
        self.assertIn(name("2026-12-15 20:23"), later, "a later scan the same day takes the day over")
        self.assertNotIn(name("2026-12-15 08:00"), later)

    def test_only_the_last_30_days_of_anchor_days(self):
        times = [f"2026-{m:02d}-{d:02d} 12:00" for m, d in
                 [(10, 6), (10, 9), (10, 13), (10, 16), (10, 20), (10, 23), (10, 27), (10, 30),
                  (11, 3), (11, 6), (11, 10), (11, 13), (11, 17), (11, 20)]]
        kept = self.kept(*times)
        self.assertEqual(min(kept), name("2026-10-23 12:00"), "anchor days from 21 October, 30 days before the newest")
        self.assertEqual(len(kept), 9)

    def test_at_least_the_last_five_anchor_files(self):
        times = ["2026-08-04 12:00", "2026-08-11 12:00", "2026-08-18 12:00", "2026-09-01 12:00",
                 "2026-09-15 12:00", "2026-10-30 12:00", "2026-11-25 12:00"]
        kept = self.kept(*times)
        self.assertEqual(list(kept), [name(t) for t in times[1:6]],
                         "only 30 October serves an anchor day in the window, so the last five anchor files are kept; "
                         "the newest serves none yet")
        self.assertEqual(kept[name("2026-10-30 12:00")], ["2026-10-30", "2026-11-03", "2026-11-06", "2026-11-10",
                                                          "2026-11-13", "2026-11-17", "2026-11-20", "2026-11-24"])

    def test_fewer_than_five_files_are_all_kept(self):
        self.assertEqual(list(self.kept("2026-12-01 10:00", "2026-12-04 10:00")),
                         [name("2026-12-01 10:00"), name("2026-12-04 10:00")])

    def test_a_scan_saved_again_comes_after_the_first_copy(self):
        kept = originals.select(["2026-12-11T1528Z.lua", "2026-12-11T1528Z-v2.lua", "2026-12-11T0744Z-v3.lua"])
        self.assertEqual(list(kept), ["2026-12-11T1528Z-v2.lua"])
        with self.assertRaises(ValueError):
            originals.select(["Auctionator.lua"])

    def test_the_files_in_the_repository_on_16_december(self):
        names = ["2026-11-15T1755Z.lua", "2026-11-16T1711Z.lua", "2026-11-17T1015Z.lua", "2026-11-18T1601Z-v2.lua",
                 "2026-11-19T1823Z-v2.lua", "2026-11-20T0635Z.lua", "2026-11-20T0635Z-v2.lua", "2026-11-21T1823Z.lua",
                 "2026-11-23T1551Z-v2.lua", "2026-11-24T1600Z.lua", "2026-11-28T1037Z.lua", "2026-11-28T1253Z.lua",
                 "2026-12-05T1701Z-v2.lua", "2026-12-07T1315Z-v3.lua", "2026-12-08T1305Z.lua", "2026-12-09T0937Z.lua",
                 "2026-12-11T0744Z-v3.lua", "2026-12-11T1528Z.lua", "2026-12-11T1528Z-v2.lua", "2026-12-14T1900Z-v2.lua",
                 "2026-12-15T2023Z.lua"]
        self.assertEqual([n[:16] for n in originals.select(names)],
                         ["2026-11-17T1015Z", "2026-11-20T0635Z", "2026-11-24T1600Z", "2026-11-28T1253Z",
                          "2026-12-08T1305Z", "2026-12-11T1528Z", "2026-12-15T2023Z"])


class Branch(unittest.TestCase):
    """The originals branch: one commit, force-pushed; the newest file waits in the pending folder."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.remote, self.repo = base / "remote.git", base / "repo"
        self.out, self.pending, self.game = base / "originals-branch", base / "originals-pending", base / "Auctionator.lua"
        subprocess.run(["git", "init", "-q", "--bare", str(self.remote)], check=True)
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        git(self.repo, "remote", "add", "origin", str(self.remote))
        git(self.repo, "config", "user.name", "Test")
        git(self.repo, "config", "user.email", "test@example.com")

    def tearDown(self):
        self.tmp.cleanup()

    def scan(self, when, push=True):
        self.game.write_text(f"AUCTIONATOR_PRICE_DATABASE = {{ scanned = {when!r} }}\n")
        return originals.keep_scan(self.game, stamp(when), self.out, self.pending, self.repo, push=push)

    def on_branch(self):
        return sorted(f for f in git(self.remote, "ls-tree", "--name-only", "originals").split() if f.endswith(".lua"))

    def test_a_scan_waits_until_a_later_one_settles_its_anchor_day(self):
        self.scan("2026-12-08 13:05")                                      # a Tuesday
        self.scan("2026-12-10 09:00")                                      # Thursday: serves no anchor day yet
        self.assertEqual(self.on_branch(), [name("2026-12-08 13:05")])
        self.assertEqual([p.name for p in self.pending.iterdir()], [name("2026-12-10 09:00")])
        report = self.scan("2026-12-12 10:00")                             # Saturday: Thursday's file settles Friday
        self.assertEqual(self.on_branch(), [name("2026-12-08 13:05"), name("2026-12-10 09:00")])
        self.assertEqual(report["pending"], name("2026-12-12 10:00"))
        self.assertEqual([p.name for p in self.pending.iterdir()], [name("2026-12-12 10:00")])
        self.assertEqual(git(self.remote, "rev-list", "--count", "originals"), "1", "no history kept")
        self.assertEqual(git(self.remote, "show", f"originals:{name('2026-12-10 09:00')}"),
                         "AUCTIONATOR_PRICE_DATABASE = { scanned = '2026-12-10 09:00' }", "the bytes as the game wrote them")
        readme = git(self.remote, "show", "originals:README.md")
        self.assertIn(f"| `{name('2026-12-10 09:00')}` | Fri 11 Dec 2026 |", readme)
        self.assertEqual(git(self.out, "log", "-1", "--format=%ae"), "test@example.com")

    def test_files_the_rule_no_longer_wants_leave_the_branch(self):
        days = ["2026-10-06", "2026-10-09", "2026-10-13", "2026-10-16", "2026-10-20", "2026-10-23"]
        for day in days:
            self.scan(day + " 12:00")
        self.assertEqual(self.on_branch(), [name(d + " 12:00") for d in days])
        self.scan("2026-11-17 12:00")   # three files serve the window's anchor days: the last five anchor files stay
        self.assertEqual(self.on_branch(), [name(d + " 12:00") for d in days[2:] + ["2026-11-17"]])
        self.assertEqual(git(self.remote, "rev-list", "--count", "originals"), "1")

    def test_unchanged_is_not_pushed_again_and_a_failed_push_is_retried(self):
        self.scan("2026-12-08 13:05")
        self.assertEqual(originals.publish(self.out), "unchanged")
        self.scan("2026-12-11 10:00", push=False)
        self.assertEqual(self.on_branch(), [name("2026-12-08 13:05")], "nothing pushed yet")
        self.assertNotEqual(originals.publish(self.out), "unchanged")
        self.assertEqual(self.on_branch(), [name("2026-12-08 13:05"), name("2026-12-11 10:00")])

    def test_a_failure_is_logged_and_never_stops_the_import(self):
        import contextlib
        import io
        import ingest
        git(self.repo, "remote", "set-url", "origin", str(Path(self.tmp.name) / "no-such-remote.git"))
        self.game.write_text("AUCTIONATOR_PRICE_DATABASE = {}\n")
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors), contextlib.redirect_stdout(io.StringIO()):
            report = ingest.keep_original(self.game, "forever", stamp("2026-12-08 13:05"), out=self.out,
                                          pending=self.pending, repo=self.repo)
        self.assertIsNone(report)
        self.assertIn("ORIGINALS BRANCH NOT UPDATED", errors.getvalue())
        with contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertIsNone(ingest.keep_original(self.game, "era", stamp("2026-12-08 13:05")))
        self.assertIn("isn't kept", said.getvalue())

    def test_only_the_originals_branch_is_force_pushed(self):
        for branch in ("main", "logs", "originals-x"):
            with self.assertRaises(ValueError):
                originals.publish(self.out, branch)
            with self.assertRaises(ValueError):
                originals.checkout(self.out, self.repo, branch)


if __name__ == "__main__":
    unittest.main()
