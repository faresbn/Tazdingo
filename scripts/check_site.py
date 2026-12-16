"""Check the built site before it's published: links, headings, data files agree.

The pages are read in parallel, one process per processor core (about 69,000 of them in December
2026); the results are gathered in path order, so a run reports the same first problem every time.
"""
import csv
import json
import os
import re
from concurrent.futures import ProcessPoolExecutor
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.h1, self.title, self._in_title, self.ids = [], 0, "", False, set()

    def handle_starttag(self, tag, attrs):
        self.h1 += tag == "h1"
        self._in_title = tag == "title"
        self.handlers = getattr(self, "handlers", []) + [f"<{tag} {k}>" for k, _ in attrs if k.startswith("on")]
        for key, value in attrs:
            if key == "id" and value:
                if value in self.ids:
                    self.duplicate_ids = getattr(self, "duplicate_ids", []) + [value]
                self.ids.add(value)
            if key in ("href", "src", "action") and value and value.strip().lower().startswith(("javascript:", "data:text", "ledger:")):
                self.handlers.append(f"<{tag} {key}={value[:30]}>")
            if key in ("href", "src", "srcset", "action") and value:
                self.links.append(value.split()[0])

    def handle_endtag(self, tag):
        self._in_title = False if tag == "title" else self._in_title

    def handle_data(self, data):
        if self._in_title:
            self.title += data


PRIVATE = re.compile(r"\b(?:ChatGPT|Fares|Mike)\b", re.I)
HOSTS = re.compile(r"faresbn\.github\.io|[a-z0-9-]+\.fact-special-2007\.chatgpt\.site")
TEXT = (".html", ".txt", ".json", ".tsv", ".xml", ".css", ".js", ".svg")


def local_target(out: Path, base: str, link: str) -> Path | None:
    """The file a site link points to, or None for an outside link or a bare #fragment."""
    parts = urlsplit(link)
    if parts.scheme or parts.netloc or not parts.path or link.startswith("#"):
        return None
    assert parts.path.startswith(base), f"Link outside the site's base path: {link}"
    target = (out / unquote(parts.path[len(base):])).resolve()
    assert target.is_relative_to(out.resolve()), f"Link escapes the site: {link}"
    return target / "index.html" if parts.path.endswith("/") else target


def mentions(path: Path, text: str) -> list[str]:
    """The public site never names the people behind it or the assistant they use (the faresbn.github.io
    address and our ChatGPT Sites hosts are the exceptions: hosts' names, not text)."""
    return sorted(set(PRIVATE.findall(HOSTS.sub("", text)))) if path.suffix in TEXT else []


def read_page(job: tuple[str, str, str]) -> dict:
    """One HTML page's checks, in a worker process: its first problem (as check() words it), its section ids,
    its links that name a section, and any name the site mustn't mention."""
    path, out, base = Path(job[0]), Path(job[1]), job[2]
    page = Page()
    text = path.read_text()
    page.feed(text)
    result = {"path": str(path.resolve()), "ids": page.ids, "fragments": [], "problem": None, "mentions": mentions(path, text)}
    try:
        assert page.h1 == 1, f"Expected exactly one h1: {path}"
        assert not getattr(page, "handlers", []), f"Event handler or script link in {path}: {page.handlers}"
        assert page.title.strip(), f"Missing title: {path}"
        assert not getattr(page, "duplicate_ids", []), f"Duplicate section ids in {path}: {page.duplicate_ids[:5]}"
        assert "noindex" not in text or path == out / "inbox/index.html", f"Page hidden from search: {path}"  # only the inbox form is hidden
        assert len(re.findall(r"<script(?![^>]*\bsrc=)", text)) <= 1, f"Unexpected inline script in {path}"  # only the theme snippet
        for link in page.links:
            target = local_target(out, base, link)
            assert target is None or is_file(str(target)), f"Broken link in {path.relative_to(out)}: {link}"
            fragment = urlsplit(link).fragment
            if fragment and (target is not None or link.startswith("#")):
                result["fragments"].append((str(target.resolve()) if target else result["path"], fragment, link))
    except AssertionError as problem:
        result["problem"] = str(problem)
    return result


_files: dict[str, bool] = {}


def is_file(path: str) -> bool:
    """Every page links the same menu: ask the file system about each target once per process."""
    if path not in _files:
        _files[path] = Path(path).is_file()
    return _files[path]


def read_text_file(path: str) -> list[str]:
    return mentions(Path(path), Path(path).read_text())


def check(out=None, base="/Tazdingo/", workers: int | None = None):
    out = Path(out or ROOT / "dist")
    manifest = json.loads((out / "data/manifest.json").read_text())
    assert not list(out.rglob("*.lua")), "Raw Lua in public output"
    for required in ("index.html", "llms.txt", "llms-full.txt", "sitemap.xml", "search.json", "prices/index.html", "prices/craft/index.html",
                     "prices/crates/index.html", "prices/materials/index.html", "prices/farm/index.html", "classes/index.html", "professions/index.html",
                     "world/index.html", "more/addons/index.html", "more/macros/index.html", "more/known-issues/index.html", "more/about/index.html"):
        assert (out / required).is_file(), f"Missing {required}"

    def local(link):
        return local_target(out, base, link)

    # Every page the game data promises must exist.
    game = json.loads((ROOT / "data/game.json").read_text())
    expected = ["classes/", "professions/", "world/", "prices/", "more/", "more/about/"]
    expected += [f"classes/{c['slug']}/" for c in game["classes"]] + [f"classes/{c['slug']}/{s['slug']}/" for c in game["classes"] for s in c["specs"]]
    expected += [f"professions/{p['slug']}/" for p in game["professions"]] + [f"world/{t['slug']}/" for t in game["world"]]
    expected += [f"more/{m['slug']}/" for m in game["more"]]
    for route in expected:
        assert (out / route / "index.html").is_file(), f"Missing page {route}"

    html = sorted(out.rglob("*.html"))
    others = sorted(p for p in out.rglob("*") if p.suffix in TEXT and p.suffix != ".html" and p.is_file())
    workers = workers or os.cpu_count() or 1
    with ProcessPoolExecutor(max_workers=workers) as pool:
        pages_read = list(pool.map(read_page, [(str(p), str(out), base) for p in html], chunksize=max(1, min(500, len(html) // (workers * 8) or 1))))
        other_mentions = list(pool.map(read_text_file, [str(p) for p in others], chunksize=64))
    parsed, fragments = {}, []
    for path, page in zip(html, pages_read):
        assert page["problem"] is None, page["problem"]
        parsed[Path(page["path"])] = page
        fragments += [(path, Path(target), fragment, link) for target, fragment, link in page["fragments"]]
    for source, target, fragment, link in fragments:
        assert fragment in parsed[target]["ids"], f"Link in {source.relative_to(out)} points to a missing section: {link}"
    pages = len(parsed)

    for market in manifest["markets"]:
        prices = json.loads((out / market["prices_json"].removeprefix(base)).read_text())
        assert prices["revision"] == manifest["revision"], "Stale prices.json"
        assert len(prices["rows"]) == market["items"]
        with open(out / market["prices_tsv"].removeprefix(base), newline="") as handle:
            rows = list(csv.DictReader(handle, delimiter="\t"))
        assert len(rows) == market["items"], "TSV and catalogue disagree"
        assert all(r["typical_copper"].isdigit() and r["latest_copper"].isdigit() for r in rows), "Non-integer price"
        assert len({r["item_key"] for r in rows}) == len(rows), "Duplicate item key"
        history = json.loads((out / market["history_json"].removeprefix(base)).read_text())
        assert set(history["history"]) == {r["item_key"] for r in rows}
    # The public site never names the people behind it or the assistant they use (see mentions()).
    for path, found in sorted(list(zip(html, (p["mentions"] for p in pages_read))) + list(zip(others, other_mentions))):
        assert not found, f"{path.relative_to(out)} mentions {found}"
    full = (out / "llms-full.txt").read_text()
    for market in manifest["markets"]:
        assert market["name"] in full, f"{market['name']} missing from llms-full.txt"
    search = json.loads((out / "search.json").read_text())
    for title, url, _ in search:
        target = local(url)
        assert target is None or target.is_file(), f"Search result {title!r} points nowhere: {url}"
        fragment = urlsplit(url).fragment
        if target is not None and fragment and fragment != "prices":
            assert fragment in parsed[target.resolve()]["ids"], f"Search result {title!r} points to a missing section: {url}"
    print(f"Checked {pages} pages, {len(manifest['markets'])} markets, {len(manifest['pages_with_notes'])} pages of notes "
          f"and {len(search):,} search entries (revision {manifest['revision']}).")


if __name__ == "__main__":
    check()
