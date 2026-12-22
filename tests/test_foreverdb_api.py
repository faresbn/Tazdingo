import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import foreverdb_api


class ReuseOnABuildChange(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.cache = base / "foreverdb-api"
        for build, price in (("1.60.1.70532", 1), ("1.60.1.70862", 7)):
            old = base / f"foreverdb-api-{build}"
            old.mkdir()
            (old / "items_123.json").write_text(json.dumps({"data": {"id": 123, "price": price}}))
            (old / "professions_alchemy_limit-100_offset-0.json").write_text(json.dumps({"data": ["stale"]}))
        self.patches = [mock.patch.object(foreverdb_api, "CACHE", self.cache),
                        mock.patch("urllib.request.urlopen", side_effect=AssertionError("no download expected")),
                        mock.patch("time.sleep")]
        for p in self.patches:
            p.start()
        reuse = mock.patch.object(foreverdb_api, "REUSE", foreverdb_api.previous_cache("1.60.1.70888"))
        reuse.start()
        self.patches.append(reuse)

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_the_newest_earlier_build_is_used(self):
        self.assertEqual(foreverdb_api.REUSE.name, "foreverdb-api-1.60.1.70862")

    def test_item_details_are_copied_not_downloaded(self):
        self.assertEqual(foreverdb_api.get("/items/123", "key")["data"]["price"], 7)
        self.assertTrue((self.cache / "items_123.json").is_file())

    def test_lists_and_new_items_are_downloaded(self):
        for path in ("/professions/alchemy?limit=100&offset=0", "/items/456"):
            with self.assertRaises(AssertionError):
                foreverdb_api.get(path, "key")

    def test_full_reuses_nothing(self):
        with mock.patch.object(foreverdb_api, "REUSE", None), self.assertRaises(AssertionError):
            foreverdb_api.get("/items/123", "key")



class RefusedKey(unittest.TestCase):
    """A refused key stops at once with exit 3 and ForeverDB's own reason, so the watcher can say what to do."""

    def test_a_refused_key_says_why(self):
        import io, contextlib, urllib.error
        body = io.BytesIO(json.dumps({"error": {"code": "website_unverified", "message": "This key's website isn't verified."}}).encode())
        refused = urllib.error.HTTPError(foreverdb_api.API + "/meta", 403, "Forbidden", {}, body)
        err = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(foreverdb_api, "CACHE", Path(tmp)), \
                mock.patch("urllib.request.urlopen", side_effect=refused) as opened, mock.patch("time.sleep"), \
                contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as stop:
            foreverdb_api.get("/meta", "key", fresh=True)
        self.assertEqual(stop.exception.code, 3)
        self.assertEqual(opened.call_count, 1, "no retries")
        self.assertIn("refused the key (HTTP 403): This key's website isn't verified.", err.getvalue())

class Requests(unittest.TestCase):
    """What a refresh asks for: only what the site uses, and it reports what it spent."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.cache = self.root / "tmp/foreverdb-api"
        self.cache.mkdir(parents=True)
        (self.root / "data").mkdir()
        (self.root / "data/items.json").write_text(json.dumps({"names": {"1": "Known", "2": "Now Known"}}))
        for item, data in ((1, {"id": 1, "class": "Armor"}), (2, None), (3, {"id": 3, "hidden": True})):
            (self.cache / f"items_{item}.json").write_text(json.dumps({"data": data}))
        self.asked = []
        for p in (mock.patch.object(foreverdb_api, "ROOT", self.root), mock.patch.object(foreverdb_api, "CACHE", self.cache),
                  mock.patch.object(foreverdb_api, "REUSE", None), mock.patch.object(foreverdb_api, "USAGE", foreverdb_api.Usage()),
                  mock.patch.object(foreverdb_api, "market_items", lambda: {1, 2, 3}),
                  mock.patch("urllib.request.urlopen", side_effect=self.answer), mock.patch("time.sleep")):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    def answer(self, request, timeout=None):
        path = request.full_url.removeprefix(foreverdb_api.API)
        self.asked.append(path)
        data = {"build": "1.60.1.71542", "levelCap": 60} if path == "/meta" else {"id": 2, "class": "Weapon"} if path == "/items/2" else []
        response = mock.MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = json.dumps({"data": data}).encode()
        response.headers = {"X-Daily-Limit": "1000", "X-Daily-Remaining": "940", "Server": "x"}
        return response

    def run_fetch(self) -> str:
        import contextlib, io
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            foreverdb_api.fetch("key")
            foreverdb_api.USAGE.report()
        return out.getvalue()

    def test_only_what_the_site_uses(self):
        self.run_fetch()
        self.assertFalse([p for p in self.asked if p.startswith("/items?")], "the item list isn't used")
        self.assertFalse(set(self.asked) & {"/poisons", "/dungeons", "/battlegrounds", "/zones"})
        self.assertIn("/disenchant", self.asked)

    def test_a_blank_item_is_asked_for_again_once_it_has_a_name(self):
        self.run_fetch()
        self.assertEqual([p for p in self.asked if p.startswith("/items/")], ["/items/2"])
        self.assertEqual(json.loads((self.cache / "items_2.json").read_text())["data"]["class"], "Weapon")

    def test_the_log_says_what_was_spent_and_what_is_left(self):
        out = self.run_fetch()
        self.assertIn(f"{len(self.asked)} requests", out)
        self.assertIn("x-daily-remaining 940", out)
        self.assertNotIn("server", out.lower())

    def test_a_limit_is_logged(self):
        import contextlib, io, urllib.error
        limited = urllib.error.HTTPError(foreverdb_api.API, 429, "Too Many Requests", {"Retry-After": "30", "x-daily-remaining": "0"},
                                         io.BytesIO(json.dumps({"error": {"message": "Daily limit reached."}}).encode()))
        out = io.StringIO()
        with mock.patch("urllib.request.urlopen", side_effect=[limited, self.answer(mock.Mock(full_url=foreverdb_api.API + "/disenchant"))]), \
                contextlib.redirect_stdout(out):
            foreverdb_api.get("/disenchant", "key")
            foreverdb_api.USAGE.report()
        self.assertIn("limit reached (HTTP 429) on /disenchant: Daily limit reached. Waiting 31 s", out.getvalue())
        self.assertIn("2 requests, 1 of them turned away", out.getvalue())


class Slim(unittest.TestCase):
    def test_categories_come_from_item_details(self):
        import contextlib, io
        from foreverdb_slim import slim
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            cache = Path(tmp)
            (cache / "items_9.json").write_text(json.dumps({"data": {"class": "Armor", "subclass": "Cloth", "quality": "Rare", "sellPrice": 5}}))
            slim(cache, cache / "out.json", "credit", "2026-12-22")
            self.assertEqual(json.loads((cache / "out.json").read_text())["items"],
                             {"9": {"class": "Armor", "subclass": "Cloth", "quality": "Rare", "sell": 5}})


if __name__ == "__main__":
    unittest.main()
