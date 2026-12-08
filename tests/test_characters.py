import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from auctionator import InvalidCapture
import characters

OWN, OWN2, OTHER = "Player-1-0000000A", "Player-1-0000000B", "Player-1-000000FF"


def record(guid, name, level, cls="Warlock", race="Orc"):
    return f'''["{guid}"] = {{
        ["name"] = "{name}", ["surname"] = "Secretsurname", ["guid"] = "{guid}", ["realm"] = "Hiddenrealm",
        ["class"] = "{cls}", ["race"] = "{race}", ["faction"] = "Horde", ["level"] = {level}, ["ilvl"] = 23.9,
        ["time"] = 1794228911, ["reason"] = "logout", ["build"] = "70862",
        ["gear"] = {{ [1] = {{ ["ilvl"] = 25, ["link"] = "|cnIQ2:|Hitem:7048::::::::1:1486::75:::::::|h[Shadow Circlet]|h|r" }},
                      [2] = false,
                      [5] = {{ ["ilvl"] = 20, ["link"] = "|cnIQ2:|Hitem:14096::::::::1:1486::75:::::::|h[Filigreed Shadow Gown]|h|r" }} }},
        ["talents"] = {{ ["import"] = "CIdBa0K", ["trees"] = {{ [1] = {{ ["groups"] = {{
            [1] = {{ ["name"] = "Affliction" }}, [2] = {{ ["name"] = "Demonology", ["spent"] = 20 }} }} }} }} }},
        ["professions"] = {{ [1] = {{ ["name"] = "Tailoring", ["rank"] = 130, ["max"] = 150 }} }},
        ["skills"] = {{ [1] = {{ ["name"] = "Wands", ["cat"] = "Weapon Skills", ["rank"] = 123, ["max"] = 145 }} }},
        ["reps"] = {{ [1] = {{ ["name"] = "Orgrimmar", ["id"] = 76, ["reaction"] = 6, ["standing"] = 10822, ["lo"] = 9000, ["hi"] = 21000 }},
                      [2] = {{ ["name"] = "Secretguild", ["id"] = 1168, ["reaction"] = 5, ["standing"] = 100, ["lo"] = 0, ["hi"] = 3000 }},
                      [3] = {{ ["name"] = "Unknownheader", ["reaction"] = 4 }} }},
        ["stats"] = {{ ["health"] = 1241, ["int"] = 99 }}, ["pvp"] = {{ ["hk"] = 3, ["honorPoints"] = 34 }},
        ["mounts"] = 2, ["pets"] = 4,
    }},'''


def lua(armory: str, own=(OWN, OWN2)) -> bytes:
    recaps = ", ".join(f'["{g}"] = {{}}' for g in own)
    return f'''ForeverDB_DB = {{
    ["armory"] = {{ {armory} }},
    ["coachRecaps"] = {{ {recaps} }},
    ["botSuspects"] = {{ ["Botname Verol-Realm"] = {{ ["n"] = 13 }} }},
    ["knowers"] = {{ ["mine"] = {{ ["Guildmate"] = 1 }} }},
    ["collections"] = {{ ["{OWN}"] = {{ ["name"] = "Mainname", ["mounts"] = {{ [1] = 1309208, [2] = 1309405 }}, ["titles"] = {{}} }} }},
}}
'''.encode()


SAMPLE = lua(record(OWN, "Mainname", 29) + record(OWN2, "Altname", 12) + record(OTHER, "Strangername", 60, "Rogue", "Troll"))


ATT = f'''\r
ATTCharacterData = {{\r
["{OWN}"] = {{\r
["guid"] = "{OWN}", ["name"] = "Mainname", ["realm"] = "Hiddenrealm", ["text"] = "|cff8788eeMainname Hiddenrealm-|r",\r
["lastPlayed"] = 1796736811, ["lvl"] = 29,\r
["Quests"] = {{ [2] = 1, [513] = 1, [92517] = 1, }},\r
["FlightPaths"] = {{ [10] = 1, [58] = 1, }},\r
["Exploration"] = {{ [480] = 1, }},\r
["Achievements"] = {{ [64280] = 1, }},\r
["Spells"] = {{ [2538] = 1, [12056] = 1, }},\r
["Lockouts"] = {{ }},\r
}},\r
["{OTHER}"] = {{ ["name"] = "Strangername", ["Quests"] = {{ [7] = 1, }}, }},\r
}}\r
ATTAccountWideData = {{\r
["Mounts"] = {{ [5784] = 1, [1309208] = 1, }},\r
["BattlePets"] = {{ [5161] = 1, }},\r
["Toys"] = {{ }},\r
["Sources"] = {{ [156265] = 1, [157157] = 1, [158564] = 1, }},\r
}}\r
AllTheThingsSettings = nil\r
AllTheThingsProfiles = {{ ["Profiles"] = {{ ["Mainname-Hiddenrealm"] = "Default", }}, }}\r
'''.encode()


class Characters(unittest.TestCase):
    def test_only_own_characters_under_labels(self):
        chars = characters.extract(SAMPLE)["characters"]
        self.assertEqual([c["label"] for c in chars], ["Orc Warlock", "Orc Warlock 2"])
        self.assertEqual([c["level"] for c in chars], [29, 12])

    def test_no_names_ids_realms_or_other_players(self):
        out = json.dumps(characters.extract(SAMPLE))
        for secret in ("Mainname", "Altname", "Strangername", "Secretsurname", "Hiddenrealm", "Player-", "Botname",
                       "Guildmate", "Verol", "Secretguild", "Unknownheader"):
            self.assertNotIn(secret, out)

    def test_progression_fields(self):
        c = characters.extract(SAMPLE)["characters"][0]
        self.assertEqual(c["gear"], [{"slot": "Head", "item": 7048, "name": "Shadow Circlet", "item_level": 25},
                                     {"slot": "Chest", "item": 14096, "name": "Filigreed Shadow Gown", "item_level": 20}])
        self.assertEqual(c["talents"], {"points": {"Affliction": 0, "Demonology": 20}, "loadout": "CIdBa0K"})
        self.assertEqual(c["professions"], [{"name": "Tailoring", "skill": 130, "max": 150}])
        self.assertEqual(c["reputations"], [{"name": "Orgrimmar", "standing": "Honored", "progress": 1822, "needed": 12000}])
        self.assertEqual(c["recorded_at"], "2026-11-09T12:55:11Z")
        self.assertEqual(c["collected"], {"mounts": 2, "pets": 4, "titles": 0})

    def test_no_own_characters_is_refused(self):
        with self.assertRaises(InvalidCapture):
            characters.extract(lua(record(OTHER, "Strangername", 60), own=()))

    def test_not_foreverdb_is_refused(self):
        with self.assertRaises(InvalidCapture):
            characters.extract(b"Auctionator = {}\n")

    def test_refresh_writes_the_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, source = Path(tmp), Path(tmp) / "ForeverDB.lua"
            (root / "data").mkdir()
            source.write_bytes(SAMPLE)
            characters.refresh(source, root)
            self.assertEqual(len(json.loads((root / "data/characters.json").read_text())["characters"]), 2)


    def test_allthethings_progress_under_labels(self):
        record = characters.extract(SAMPLE, ATT)
        main = record["characters"][0]
        self.assertEqual(main["label"], "Orc Warlock")
        self.assertEqual(main["allthethings"], {"last_played": "2026-12-08T13:33:31Z", "quests": [2, 513, 92517],
                                                "flight_paths": [10, 58], "explored_areas": [480], "achievements": [64280],
                                                "spells": [2538, 12056]})
        self.assertNotIn("allthethings", record["characters"][1])  # no AllTheThings record for this one
        self.assertEqual(record["account"]["allthethings"], {"mounts": [5784, 1309208], "pets": [5161], "toys": [],
                                                             "titles": [], "appearances": [156265, 157157, 158564]})

    def test_allthethings_copies_no_names_ids_or_strangers(self):
        out = json.dumps(characters.extract(SAMPLE, ATT))
        for secret in ("Mainname", "Hiddenrealm", "Strangername", "Player-", "Default"):
            self.assertNotIn(secret, out)

    def test_unreadable_allthethings_still_writes_the_snapshots(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "data").mkdir()
            (root / "ForeverDB.lua").write_bytes(SAMPLE)
            (root / "AllTheThings.lua").write_bytes(b"Something = {}\n")
            characters.refresh(root / "ForeverDB.lua", root, root / "AllTheThings.lua")
            record = json.loads((root / "data/characters.json").read_text())
            self.assertEqual(len(record["characters"]), 2)
            self.assertNotIn("account", record)

    def test_feed_counts_allthethings(self):
        import feed
        page = feed.characters(characters.extract(SAMPLE, ATT))
        self.assertIn("| Orc Warlock | 3 | 2 | 1 | 1 | 2 | 2026-12-08 13:33:31 UTC |", page)
        self.assertIn("Account-wide collections: 2 mounts, 1 pets, 0 toys, 0 titles, 3 appearances.", page)
        self.assertNotIn("Completion (AllTheThings)", feed.characters(characters.extract(SAMPLE)))


if __name__ == "__main__":
    unittest.main()
