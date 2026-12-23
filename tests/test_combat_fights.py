import gzip
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import combat_fights as cf

ME, PET, TANK, HEALER = "Player-1-0000000A", "Pet-0-1-1-1-1-0000000P", "Player-1-0000000B", "Player-1-0000000C"
MOB, BOSS = "Creature-0-1-1-1-100-00000001", "Creature-0-1-1-1-200-00000002"
UNIT = {ME: '"Myname-Realm",0x511', PET: '"Cenobrus",0x1111', TANK: '"Tankname-Realm",0x512', HEALER: '"Healname-Realm",0x512',
        MOB: '"Trash Mob",0xa48', BOSS: '"Big Boss",0x10a48'}


def adv(unit, hp=900, owner="0000000000000000"):
    return f"{unit},{owner},{hp},1000,10,20,30,0,0,0,0,400,500,5,1.50,2.50,1,0.0,60"   # the 19 advanced-logging fields


def head(event, src, dst):
    return f"{event},{src},{UNIT[src]},0x80000000,{dst},{UNIT[dst]},0x80000000"


def line(clock, body):
    return f"12/22/2026 20:{clock}  {body}\r\n".encode()


def spell(clock, src, dst, amount, over=-1, event="SPELL_DAMAGE", name='172,"Corruption",0x20', crit="nil"):
    return line(clock, f"{head(event, src, dst)},{name},{adv(dst)},{amount},{amount},{over},32,0,0,0,{crit},nil,nil,ST")


def swing(clock, src, dst, amount, blocked=0, owner="0000000000000000"):
    tail = f"{amount},1400,-1,1,0,{blocked},0,nil,nil,nil"
    return [line(clock, f"{head('SWING_DAMAGE', src, dst)},{adv(src, owner=owner)},{tail}"),
            line(clock, f"{head('SWING_DAMAGE_LANDED', src, dst)},{adv(dst, hp=555)},{tail}")]


def aura(clock, event, src, dst):
    return line(clock, f'{head(event, src, dst)},172,"Corruption",0x20,DEBUFF')


INFO = (f"COMBATANT_INFO,{ME},0,61,60,240,268,167,0,0,1633,1490,[(105900,130630,1),(105902,130632,2)],(0,0,0,0),"
        f"[(18467,62,(),(),()),(270225,50,(),(),()),(19121,51,(),(),()),(53,1,(),(),()),(0,0,(),(),())],[{TANK},403511,1],1,0,0,0")


def sample():
    return [line("00:00.0000", "COMBAT_LOG_VERSION,22,ADVANCED_LOG_ENABLED,1,BUILD_VERSION,1.60.1,PROJECT_ID,18"),
            line("00:00.0000", 'ZONE_CHANGE,99,"The Barrows",1'),
            # pull 1: 10 seconds
            spell("01:00.0000", ME, MOB, 100),
            *swing("01:02.0000", MOB, TANK, 300, blocked=80),
            *swing("01:04.0000", PET, MOB, 50, owner=ME),
            line("01:05.0000", f"{head('SPELL_HEAL', HEALER, TANK)},774,\"Renew\",0x2,{adv(TANK)},200,200,150,0,1"),
            line("01:06.0000", f"{head('SPELL_ABSORBED', MOB, TANK)},{HEALER},{UNIT[HEALER]},0x80000000,17,\"Shield\",0x2,45,100,nil"),
            spell("01:10.0000", ME, MOB, 100, over=40),
            # between: buffing
            line("01:30.0000", f'{head("SPELL_CAST_SUCCESS", HEALER, TANK)},1243,"Fortitude",0x2,{adv(HEALER)}'),
            # pull 2: one hit
            spell("02:00.0000", TANK, MOB, 500, name='1,"Slam",0x1'),
            # the boss: 20 seconds
            line("03:00.0000", 'ENCOUNTER_START,7,"Big Boss",1,40,99'),
            line("03:00.0000", INFO),
            aura("03:05.0000", "SPELL_AURA_APPLIED", ME, BOSS),
            spell("03:06.0000", ME, BOSS, 1000, event="SPELL_PERIODIC_DAMAGE", crit="1"),
            *swing("03:07.0000", BOSS, TANK, 900),
            line("03:08.0000", f"{head('SWING_MISSED', BOSS, TANK)},DODGE,nil"),
            line("03:10.0000", f'UNIT_DIED,0000000000000000,nil,0x80000000,0x80000000,{TANK},{UNIT[TANK]},0x80000000,0'),
            aura("03:15.0000", "SPELL_AURA_REMOVED", ME, BOSS),
            line("03:20.0000", 'ENCOUNTER_END,7,"Big Boss",1,40,1,20000')]


class CombatFights(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name) / "2000-the-barrows"

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, lines=None, **options):
        return cf.write_run(lines or sample(), self.folder, "The Barrows", {ME}, **options)

    def text(self):
        return "\n".join(p.read_text() for p in sorted(self.folder.glob("[0-9]*.txt")))

    def test_every_line_belongs_to_one_section(self):
        events = cf.parse(sample())
        sections = cf.sections(events)
        self.assertEqual([s["kind"] for s in sections], ["between", "trash", "between", "trash", "boss"])
        self.assertEqual((sections[0]["start"], sections[-1]["end"]), (0, len(events)))
        for before, after in zip(sections, sections[1:]):
            self.assertEqual(before["end"], after["start"])
        pull, boss = sections[1], sections[-1]
        self.assertEqual((pull["seconds"], boss["seconds"], boss["name"], boss["result"]), (10, 20, "Big Boss", "kill"))

    def test_a_neutral_creature_that_fights_is_a_pull(self):
        lines = [l.replace(b'"Trash Mob",0xa48', b'"Trash Mob",0xa28') for l in sample()]
        self.assertEqual(sum(s["kind"] == "trash" for s in cf.sections(cf.parse(lines))), 2)

    def test_a_boss_fight_the_log_never_ends_counts_as_trash(self):
        cut = [l for l in sample() if b"ENCOUNTER_END" not in l]
        self.assertNotIn("boss", [s["kind"] for s in cf.sections(cf.parse(cut))])

    def test_the_original_is_kept_byte_for_byte(self):
        self.write()
        first = (self.folder / "original.txt.gz").read_bytes()
        self.assertEqual(gzip.decompress(first), b"".join(sample()))
        self.write()
        self.assertEqual((self.folder / "original.txt.gz").read_bytes(), first, "the same input gives the same file")

    def test_fight_files_add_up_to_the_original(self):
        self.assertTrue(self.write()["checked"])
        totals = cf.totals_from_log(sample())
        self.assertEqual(cf.totals_from_files(self.folder), totals)
        self.assertEqual((totals["damage", "Myname"], totals["damage", "Cenobrus"]), (1200, 50))
        self.assertEqual((totals["taken", "Tankname"], totals["blocked", "Tankname"]), (1200, 80))
        self.assertEqual((totals["healing", "Healname"], totals["overhealing", "Healname"]), (200, 150))
        self.assertEqual(totals["shielded", "Healname"], 45)

    def test_a_weakness_is_a_negative_resist(self):
        lines = [l.replace(b",-1,32,0,0,0,", b",-1,32,-25,0,0,") for l in sample()]
        self.assertTrue(self.write(lines)["checked"])
        self.assertIn("|r-25|", self.text())

    def test_feign_death_is_not_a_death(self):
        lines = [l.replace(b"0x80000000,0\r\n", b"0x80000000,1\r\n") if b"UNIT_DIED" in l else l for l in sample()]
        self.write(lines)
        self.assertIn("None.", (self.folder / "report.md").read_text().split("## Deaths")[1])

    def test_the_run_starts_when_the_run_does_not_the_log(self):
        self.write([sample()[0].replace(b"20:00:00", b"15:30:00"), *sample()[1:]])
        self.assertIn("20:00–20:03", (self.folder / "report.md").read_text().splitlines()[0])

    def test_a_mismatch_is_said_in_the_report(self):
        saved, cf.totals_from_files = cf.totals_from_files, lambda folder: {}
        try:
            self.assertFalse(self.write()["checked"])
        finally:
            cf.totals_from_files = saved
        self.assertIn("don't add up", (self.folder / "report.md").read_text())

    def test_detail_for_every_role_survives(self):
        self.write()
        text = self.text()
        self.assertRegex(text, r"MELEE\|E\d+\|P\d+\|300\|m1400\|b80\|hp555/1000", "size before mitigation, block, target's health")
        self.assertRegex(text, r"CAST\|P\d+\|P\d+\|1243\|hp900/1000\|pw400/500\|cost5\|xy1\.50,2\.50")
        self.assertRegex(text, r"MELEEMISSED\|E\d+\|P\d+\|DODGE")
        self.assertRegex(text, r"T\d+=Cenobrus\(P\d+\)", "a pet names its owner")
        self.assertNotIn("-Realm", text)
        self.assertNotIn("LANDED", text, "the same hit isn't written twice")

    def test_boss_and_trash_have_their_own_files_in_order(self):
        written = self.write()
        names = sorted(p.name for p in self.folder.glob("[0-9]*.txt"))
        self.assertEqual(names, ["01-trash.txt", "02-boss-big-boss-kill.txt"])
        self.assertEqual({(self.folder.parent / f).name for f in written["files"]},
                         {*names, "report.md", "players.md", "original.txt.gz"})
        self.assertEqual(written["encounters"], [{"name": "Big Boss", "time": "20:03", "seconds": 20, "result": "kill",
                                                  "file": "02-boss-big-boss-kill.txt"}])
        self.assertEqual(written["pulls"], 2)

    def test_a_long_fight_is_split_and_still_adds_up(self):
        lines = sample()
        lines[-1:-1] = [spell("03:16.0000", ME, BOSS, 7) for _ in range(300)]
        self.assertTrue(self.write(lines, part=3000)["checked"])
        parts = sorted(self.folder.glob("02-boss-*"))
        self.assertGreater(len(parts), 2)
        self.assertEqual(parts[0].name, "02-boss-big-boss-kill-part-01.txt")
        self.assertTrue(all(p.stat().st_size < 4500 for p in parts))
        self.assertTrue(all("\nunits " in p.read_text() for p in parts), "each part can be read alone")

    def test_the_report_separates_boss_and_trash_for_everyone(self):
        self.write()
        report = (self.folder / "report.md").read_text()
        # Myname: trash 100 + 60 landed + the pet's 50, over the 10 s pull they were in, not the other; boss 1,000 over 20 s
        self.assertIn("| **Myname** | 1 + 1 | 1,000 | 50.0 | 210 | 21.0 |", report)
        self.assertIn("| Tankname | 1 + 2 | 0 | 0.0 | 500 | 45.5 |", report)
        for heading in ("## Damage", "## Healing", "## Tanking", "## Boss fights", "## Trash pulls", "## Abilities", "## Deaths"):
            self.assertIn(heading, report)
        self.assertIn("Corruption 50%", report, "10 of 20 seconds on the boss")
        self.assertIn("Tankname", report.split("## Deaths")[1])

    def test_players_have_stats_talents_gear_and_buffs(self):
        self.write()
        players = (self.folder / "players.md").read_text()
        for wanted in ("## Myname", "Average item level: 54.3", "Stamina 240", "130632:2", "18467 (62)", "Buffs at Big Boss 20:03: 403511"):
            self.assertIn(wanted, players)

    def test_two_players_with_one_first_name_stay_apart(self):
        self.write([l.replace(b"Tankname-Realm", b"Myname-Otherrealm") for l in sample()])
        report = (self.folder / "report.md").read_text()
        self.assertIn("Myname-Realm", report)
        self.assertIn("Myname-Otherrealm", report)


if __name__ == "__main__":
    unittest.main()
