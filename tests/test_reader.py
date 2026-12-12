"""Tests for chessbook.reader and make_reader.py.

The generated book of test_assemble checks the files the reader writes; the
Primer's reader is checked in Chromium by tests/reader_e2e.js (Playwright).
"""
import html as htmlmod
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from chessbook import reader, style  # noqa: E402
from chessbook.assemble import build_book  # noqa: E402
from chessbook.selection import Selection, parse_selection_text  # noqa: E402
from test_assemble import make_book  # noqa: E402

PDF = ROOT / "primer.pdf"
PRIMER_READER = ROOT / "output" / "primer" / "reader"
NODE = shutil.which("node") or "/opt/node22/bin/node"
NODE_PATH = "/opt/node22/lib/node_modules"
CHROMIUM = Path("/opt/pw-browsers/chromium")
HEDGES = ("probably", "perhaps", "arguably", "possibly", "somewhat")


@pytest.fixture(scope="module")
def little(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("reader")
    pdf = make_book(tmp / "little.pdf")
    book = build_book(pdf, output_dir=tmp / "output", books_dir=tmp / "books")
    out = tmp / "output" / "little" / "reader"
    rep = reader.build_reader(book, pdf, out)
    return out, book, rep


def script_json(text, sid):
    m = re.search(r'<script type="application/json" id="' + sid + r'">(.*?)</script>', text, re.S)
    assert m, sid
    return json.loads(m.group(1).replace("<\\/", "</"))


def visible_text(text):
    t = re.sub(r"<script.*?</script>|<style.*?</style>|<svg.*?</svg>", " ", text, flags=re.S)
    t = re.sub(r"<[^>]+>", " ", t)
    return htmlmod.unescape(re.sub(r"\s+", " ", t))


def test_files(little):
    out, book, rep = little
    assert (out / "index.html").exists() and (out / "ch01.html").exists()
    assert (out.parent / "pgn" / "ch01.pgn").exists()
    assert set(rep["files"]) >= {"index.html", "ch01.html"}
    for name, size in rep["files"].items():
        assert size < reader.MAX_BYTES, name


@pytest.mark.parametrize("name", ["index.html", "ch01.html"])
def test_self_contained_and_themed(little, name):
    out, _, _ = little
    text = (out / name).read_text(encoding="utf-8")
    urls = re.findall(r"https?://[^\s\"'<>)]+", text)
    assert set(urls) <= {"http://www.w3.org/2000/svg", "http://www.w3.org/1999/xlink"}, urls
    assert "<link" not in text and "@import" not in text
    assert re.search(r":root\{[^}]*--bg:", text)
    assert '@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){' in text
    assert ':root[data-theme="dark"]{' in text
    assert re.search(r"body\{[^}]*background:var\(--bg\)", text)
    # every colour of the design guide, light and dark
    for k, (light, dark) in style.TOKENS.items():
        assert f"--{k}:{light}" in text and f"--{k}:{dark}" in text, k
    # DM Sans (variable, upright and italic) and Geist Mono 400 and 500, embedded
    assert text.count("src:url(data:font/woff2;base64,") == 4
    assert 'font-family:"DM Sans";' in text and 'font-family:"Geist Mono";' in text
    assert "font-weight:100 1000" in text
    assert 'name="viewport"' in text
    assert re.search(r"<title>[^<]{3,60}</title>", text)


def test_chapter_page(little):
    out, book, _ = little
    text = (out / "ch01.html").read_text(encoding="utf-8")
    data = script_json(text, "data")
    images = script_json(text, "images")
    ch = book["chapters"][1]
    assert set(map(int, images)) == set(range(ch["start"], ch["end"] + 1))
    assert set(map(int, data["pages"])) == set(range(ch["start"], ch["end"] + 1))
    for p in data["pages"].values():
        for m in p["marks"]:
            assert m["node"] is None or m["node"] in data["nodes"]
    game = next(x for x in data["lines"].values() if x["title"].startswith("Smith - Jones"))
    assert game["root"] in data["nodes"]
    assert "[White \"Smith\"]" in data["pgn"] and data["pgnName"] == "ch01.pgn"
    for needle in ("window.readerState", "Download PGN", "Chess board", "id=\"bflip\"",
                   "ArrowRight", "Board reading (Stage 3) could not read that diagram", "href=\"index.html\"",
                   'id="showread"', 'aria-label="Show reading"', style.icon("reading"),
                   ">On this page<", 'aria-label="Contents"', style.icon("contents"),
                   'id="chips"', 'id="dpanel"'):
        assert needle in text, needle
    # the dropdown and the pill chips are gone
    assert 'id="linesel"' not in text and 'class="chip' not in text
    # the move controls are line icons drawn as strokes
    assert text.count("<svg viewBox='0 0 20 20' aria-hidden='true'>") >= 7
    # python-chess's own piece drawings
    assert 'id="white-knight"' in text and 'id="black-queen"' in text


def test_index_page(little):
    out, book, _ = little
    text = (out / "index.html").read_text(encoding="utf-8")
    assert text.count('class="pcb"') == book["page_count"]
    n_diag = sum(len(p["diagrams"]) for p in book["pages"])
    assert text.count('<button class="d"') == n_diag
    assert text.count('class="ccb"') == sum(1 for c in book["chapters"] if c["end"] >= c["start"])
    assert text.count("<details>") == text.count('class="ccb"')
    for needle in ("Copy selection", "Download selection.json", "Undo changes",
                   "paste it into the chat", 'href="ch01.html"', '>Open</a>',
                   reader.page_range(reader._folios(book), 3, 9)):
        assert needle in text, needle
    data = script_json(text, "data")
    assert data["pageCount"] == book["page_count"]
    assert data["excludedKinds"] == ["partial", "illustration", "icon", "front"]


def test_bookmarks_on_the_contents_page(little, tmp_path):
    """A build given bookmarks lists them on the contents page, each a link
    that opens the chapter at that page and move; one per page at most, in
    page order; and both pages carry the bookmark store and the warm yellow
    token, used by the icon, the ribbon and the line under the current move
    outside reading mode alone."""
    out, book, _ = little
    plain = (out / "index.html").read_text(encoding="utf-8")
    assert '<p class="summary small" id="bmlist"></p>' in plain
    assert "chessbook-bookmarks:" in plain and "makeBookmarks(" in plain
    chapter = (out / "ch01.html").read_text(encoding="utf-8")
    for needle in ('id="bmbtn"', 'id="mbm"', 'id="ribbon"', 'id="bmnote"', "chessbook-bookmarks:",
                   "Bookmark removed.", 'aria-label="Bookmark this page"', style.ICONS["bookmark"]):
        assert needle in chapter, needle
    assert "--bookmark:#f2b705" in chapter and "--bookmark:#f2b705" in plain
    css = re.sub(r"/\*.*?\*/", "", _css_of(chapter), flags=re.S)
    uses = re.findall(r"[^{}]*\{[^}]*var\(--bookmark\)[^}]*\}", css)
    assert uses and all(re.match(r"\s*(#bmbtn|#mbm|\.ribbon|body:not\(\.reading\) \.mark\.current\{)", u)
                        for u in uses), uses
    assert "var(--bookmark)" not in _css_of(plain) and "var(--bookmark)" not in style.base_css()
    node = next(nid for nid, n in book["nodes"].items() if n.get("page") == 4 and n.get("san"))
    marked = dict(book, bookmarks=[{"page": 9, "node": None, "at": 2}, {"page": 4, "node": node, "at": 1},
                                   {"page": 4, "node": None, "at": 3}, {"page": 99, "at": 4}, "x"])
    reader.build_reader(marked, out.parent.parent.parent / "little.pdf", tmp_path / "reader", chapters=set())
    index = (tmp_path / "reader" / "index.html").read_text(encoding="utf-8")
    line = re.search(r'<p class="summary small" id="bmlist">(.*?)</p>', index).group(1)
    assert line == (f'Bookmarks: <a href="ch01.html#at=4:{node}">page 4</a>, '
                    '<a href="ch01.html#at=9:">page 9</a>.'), line
    data = script_json(index, "data")
    assert [b["page"] for b in data["bookmarks"]] == [4, 9]
    assert data["chapters"][1]["file"] == "ch01.html" and len(data["folios"]) == book["page_count"]
    assert reader.bookmarks_of({"bookmarks": None, "page_count": 3}) == []


def test_writing_style(little):
    out, _, _ = little
    for name in ("index.html", "ch01.html"):
        t = visible_text((out / name).read_text(encoding="utf-8"))
        assert "—" not in t, name
        low = t.lower()
        for w in HEDGES:
            assert not re.search(r"\b" + w + r"\b", low), (name, w)
    for chunk in (reader.CHAPTER_JS, reader.INDEX_JS):
        for s in re.findall(r'"([A-Z][^"]{20,})"', chunk):
            assert "—" not in s and not any(re.search(r"\b" + w + r"\b", s.lower())
                                                for w in HEDGES), s


def test_make_reader_selection_option(tmp_path, monkeypatch):
    """make_reader --selection saves a pasted selection as the book's selection."""
    import make_reader
    from chessbook import selection as selmod
    pasted = tmp_path / "pasted.txt"
    pasted.write_text("Here it is:\n```json\n{\"version\": 1, \"pages\": {\"exclude\": [[1, 2]]},"
                      " \"diagrams\": {\"exclude\": [\"p5-1\"], \"include\": []}}\n```\n",
                      encoding="utf-8")
    saved = {}

    def fake_build(*a, **k):
        raise SystemExit(0)

    monkeypatch.setattr(selmod, "BOOKS_DIR", tmp_path / "books")
    monkeypatch.setattr(make_reader.assemble, "build_book", fake_build)
    pdf = make_book(tmp_path / "little.pdf")
    with pytest.raises(SystemExit):
        make_reader.main([str(pdf), "--selection", str(pasted)])
    path = tmp_path / "books" / "little" / "selection.json"
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["pages"]["exclude"] == [[1, 2]] and saved["diagrams"]["exclude"] == ["p5-1"]


# ------------------------------------------------------------------ the Primer in a browser

def _browser_ready():
    if not Path(NODE).exists() or not CHROMIUM.exists():
        return False
    return Path(NODE_PATH, "playwright").exists()


def _ensure_primer_reader():
    """The Primer's reader for the chapter holding page 250 and the index."""
    book_path = ROOT / "output" / "primer" / "book.json"
    if not book_path.exists():
        subprocess.run([sys.executable, str(ROOT / "make_reader.py"), str(PDF), "--chapters", "0,7"],
                       cwd=str(ROOT), check=True)
        return
    book = json.loads(book_path.read_text(encoding="utf-8"))
    if "symbols" not in book or "corrections" not in book:
        # written before the reader could review and correct: assemble again
        subprocess.run([sys.executable, str(ROOT / "make_reader.py"), str(PDF), "--chapters", "0,7"],
                       cwd=str(ROOT), check=True)
        return
    ch = next(c for c in book["chapters"] if c["start"] <= 250 <= c["end"])
    # the browser test also opens the front matter (chapter 0)
    if not all((PRIMER_READER / f).exists() for f in ("index.html", ch["file"], "ch00.html")):
        subprocess.run([sys.executable, str(ROOT / "make_reader.py"), str(PDF), "--reuse",
                        "--chapters", f"0,{ch['index']}"], cwd=str(ROOT), check=True)


@pytest.mark.skipif(not PDF.exists(), reason="primer.pdf is not in the project folder")
@pytest.mark.skipif(not _browser_ready(), reason="node, Playwright or Chromium is missing")
def test_primer_reader_in_chromium(tmp_path, monkeypatch):
    _ensure_primer_reader()
    screens = PRIMER_READER / "screens"
    env = dict(os.environ, NODE_PATH=NODE_PATH)
    proc = subprocess.run([NODE, str(ROOT / "tests" / "reader_e2e.js"), str(PRIMER_READER), "250",
                           str(screens)], capture_output=True, text=True, env=env, timeout=300)
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("{")]
    assert lines, proc.stdout + proc.stderr
    res = json.loads(lines[-1])
    failed = [c for c in res["checks"] if not c["ok"]]
    assert res["ok"], (res.get("failure"), failed, res["errors"])
    assert proc.returncode == 0
    assert res["errors"] == []
    names = {c["name"] for c in res["checks"]}
    assert {"readerState.fen equals the move's FEN", "ArrowRight advances to the next move",
            "clicking a diagram opens the diagram panel", "no sideways scroll at 390 px",
            "no console errors"} <= names
    assert len(res["checks"]) >= 50
    for shot in ("reader_1280.png", "reader_390.png", "index_1280.png", "index_390.png",
                 "index_chapter_1280.png"):
        assert (screens / shot).stat().st_size > 10000, shot
    # the selection the index page builds reads back with selection.py
    sel = Selection(parse_selection_text(res["selection"]))
    assert not sel.page_selected(250) and sel.page_selected(251)
    # the front matter (page 5 is in it) keeps the run's selection: a fresh run reads it by default
    # (selection.py), while a book.json made before that change still leaves pages 1 to 13 out
    run = json.loads((PRIMER_READER.parent / "book.json").read_text(encoding="utf-8"))["selection"]
    assert sel.page_selected(5) == Selection(run).page_selected(5)
    for shot in ("review_move_1280_light.png", "review_move_390_dark.png", "review_diagram_390_light.png",
                 "review_diagram_1280_dark.png", "review_symbol_390_light.png"):
        assert (screens / shot).stat().st_size > 10000, shot
    print(json.dumps({k: res[k] for k in ("chapter", "clicked", "advanced", "diagram", "symbol")}))
    _read_again_from_the_command_line(res, tmp_path, monkeypatch)


TURN_CHECKS = {
    "during a swipe the page box moves with the finger", "on release the next page slides in",
    "the slide ends on the next page", "a short swipe stays on the page",
    "a vertical scroll that starts on the page scrolls the window and does not turn the page",
    "an enlarged page that can still scroll sideways scrolls first",
    "at its edge the enlarged page follows the finger",
    "enlarged, a turn forward ends at the next page's top left",
    "enlarged, a turn back ends at the previous page's bottom right, above the board and the bar",
    "with reduced motion the page changes at once", "the page arrow turns with the slide",
    "enlarged, Page Down ends at the next page's top left",
    "enlarged, Page Up ends at the previous page's bottom right",
    "with reduced motion the arrow keys change the page at once", "no console errors"}


def _turn_e2e(out, page, screens):
    """Runs tests/turn_e2e.js on a reader and returns its result, every check passed."""
    env = dict(os.environ, NODE_PATH=NODE_PATH)
    proc = subprocess.run([NODE, str(ROOT / "tests" / "turn_e2e.js"), str(out), str(page), str(screens)],
                          capture_output=True, text=True, env=env, timeout=900)
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("{")]
    assert lines, proc.stdout + proc.stderr
    res = json.loads(lines[-1])
    failed = [c for c in res["checks"] if not c["ok"]]
    # (the places in full: a landing a pixel off says little without them)
    assert res["ok"], json.dumps({"failure": res.get("failure"), "failed": failed, "errors": res["errors"]})
    assert proc.returncode == 0
    assert res["errors"] == []
    names = {c["name"] for c in res["checks"]}
    assert TURN_CHECKS <= names, TURN_CHECKS - names
    # by touch on an iPhone 13 and an iPad held upright and sideways, by the keys on a desktop
    assert {c["mode"] for c in res["checks"]} >= {"iphone13", "ipad_upright", "ipad_sideways", "desktop"}
    for shot in res["screenshots"]:
        assert (Path(screens) / shot).stat().st_size > 10000, shot
    return res


@pytest.mark.skipif(not _browser_ready(), reason="node, Playwright or Chromium is missing")
def test_page_turn_in_chromium(tmp_path):
    """The page turn (tests/turn_e2e.js) on the Primer's reader, or on the
    generated book when the Primer is missing: the page follows the finger and
    slides out while the next one slides in, a short swipe springs back, a
    vertical scroll does not turn the page, an enlarged page lands at the next
    page's top left and the previous page's bottom right, and with reduced
    motion the page changes at once; on an iPhone 13, an iPad held upright and
    sideways, and a desktop."""
    if PDF.exists():
        _ensure_primer_reader()
        out, page = PRIMER_READER, 250
    else:
        pdf = make_book(tmp_path / "little.pdf", second=True)
        book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
        out = tmp_path / "output" / "little" / "reader"
        reader.build_reader(book, pdf, out)
        page = 5
    _turn_e2e(out, page, ROOT / "output" / "screens" / "turn")


@pytest.mark.skipif(not _browser_ready(), reason="node, Playwright or Chromium is missing")
def test_page_turn_into_the_next_chapter_in_chromium(tmp_path):
    """The page turn on the generated book with two chapters (tests/turn_e2e.js),
    and a turn from the first chapter's last page into the second chapter's
    reader and back, the page enlarged: the place of the next page slides in,
    and the other reader shows the page there, at its top left after a turn
    forward and at its bottom right after a turn back."""
    pdf = make_book(tmp_path / "little.pdf", second=True)
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    out = tmp_path / "output" / "little" / "reader"
    reader.build_reader(book, pdf, out)
    res = _turn_e2e(out, 5, ROOT / "output" / "screens" / "turn_chapters")
    names = {c["name"] for c in res["checks"] if c["mode"] == "chapters"}
    assert {"past the chapter's last page, the place of the next page slides in",
            "the next chapter's reader shows its first page enlarged, at its top left",
            "before the first page of a chapter, the place of the previous page slides in",
            "a turn back shows the previous chapter's last page enlarged, at its bottom right where its place was"} <= names


@pytest.mark.skipif(not _browser_ready(), reason="node, Playwright or Chromium is missing")
def test_inverted_page_in_chromium(tmp_path):
    """The invert button beside the bookmark (tests/invert_e2e.js), on a
    desktop, an iPhone 13 and an iPad held sideways: white print on black,
    the diagrams inverted with the page, and the choice kept across a reload."""
    pdf = make_book(tmp_path / "little.pdf", second=True)
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    out = tmp_path / "output" / "little" / "reader"
    reader.build_reader(book, pdf, out)
    screens = ROOT / "output" / "screens"
    env = dict(os.environ, NODE_PATH=NODE_PATH)
    proc = subprocess.run([NODE, str(ROOT / "tests" / "invert_e2e.js"), str(out), str(screens)],
                          capture_output=True, text=True, env=env, timeout=600)
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("{")]
    assert lines, proc.stdout + proc.stderr
    res = json.loads(lines[-1])
    failed = [c for c in res["checks"] if not c["ok"]]
    assert res["ok"], (res.get("failure"), failed, res["errors"])
    assert res["errors"] == []
    names = {c["name"] for c in res["checks"]}
    assert {"the invert button sits beside the bookmark icon", "the page picture turns dark with light print",
            "the diagram is inverted with the page", "the inverted page survives a reload",
            "the invert button shows within the screen"} <= names


@pytest.mark.skipif(not _browser_ready(), reason="node, Playwright or Chromium is missing")
def test_bookmarks_in_chromium(tmp_path):
    """Setting, keeping and removing bookmarks (tests/bookmark_e2e.js) on the
    generated book, on a desktop, an iPhone 13 and an iPad held sideways: the
    icon, the ribbon, Undo, the contents page's links, and the warm yellow on
    no other element."""
    pdf = make_book(tmp_path / "little.pdf", second=True)
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    out = tmp_path / "output" / "little" / "reader"
    reader.build_reader(book, pdf, out)
    screens = ROOT / "output" / "screens"
    env = dict(os.environ, NODE_PATH=NODE_PATH)
    proc = subprocess.run([NODE, str(ROOT / "tests" / "bookmark_e2e.js"), str(out), str(screens)],
                          capture_output=True, text=True, env=env, timeout=600)
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("{")]
    assert lines, proc.stdout + proc.stderr
    res = json.loads(lines[-1])
    failed = [c for c in res["checks"] if not c["ok"]]
    assert res["ok"], (res.get("failure"), failed, res["errors"])
    assert res["errors"] == []
    names = {c["name"] for c in res["checks"]}
    assert {"the icon fills in the warm yellow", "the ribbon covers no move box or diagram",
            "the warm yellow colours no element but the icon, the ribbon and the current move",
            "the current move on the page is underlined in the warm yellow",
            "the bookmark persists after a reload", "a tap on the ribbon removes the bookmark",
            "Undo brings the bookmark back", "the contents page lists the bookmarks",
            "the link opens the chapter at the bookmarked page and move",
            "the phone bar holds the bookmark icon within the screen"} <= names
    for name in ("bookmark_1280_light.png", "bookmark_1280_dark.png", "bookmark_removed_1280_light.png",
                 "bookmark_390_light.png", "bookmark_390_dark.png", "bookmark_removed_390_light.png",
                 "bookmark_1194_light.png", "bookmark_1194_dark.png", "bookmark_index_1280_light.png"):
        assert (screens / name).stat().st_size > 10000, name


@pytest.mark.skipif(not _browser_ready(), reason="node, Playwright or Chromium is missing")
def test_pencil_in_chromium(tmp_path):
    """The pencil, joining and splitting lines, and a correction applied live
    (tests/pencil_e2e.js), on the generated book with a garbled game."""
    from chessbook import live
    from test_corrections import GARBLED, NOTE, game_nodes, key_of
    pdf = make_book(tmp_path / "garbled.pdf", game=GARBLED, note7=NOTE, ocr=True)
    state = {}
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books",
                      state=state)
    out = tmp_path / "output" / "garbled" / "reader"
    reader.build_reader(book, pdf, out)
    ch = book["chapters"][1]
    old = reader.chapter_data(book, ch, "")
    _, nodes = game_nodes(book)
    live.apply(state, book, {"moves": {key_of(nodes, "Zq9"): {"san": "Nxd5"}}})
    patch, _ = live.chapter_patch(book, ch, old)
    (tmp_path / "patch.json").write_text(json.dumps(patch), encoding="utf-8")
    screens = ROOT / "output" / "screens"
    env = dict(os.environ, NODE_PATH=NODE_PATH)
    proc = subprocess.run([NODE, str(ROOT / "tests" / "pencil_e2e.js"), str(out / ch["file"]),
                           str(tmp_path / "patch.json"), str(screens)],
                          capture_output=True, text=True, env=env, timeout=300)
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("{")]
    assert lines, proc.stdout + proc.stderr
    res = json.loads(lines[-1])
    failed = [c for c in res["checks"] if not c["ok"]]
    assert res["ok"], (res.get("failure"), failed, res["errors"])
    assert res["errors"] == []
    for name in ("pencil_move_1280_light.png", "pencil_line_1280_dark.png",
                 "pencil_move_390_light.png", "pencil_move_390_dark.png",
                 "pencil_patched_1280_light.png"):
        assert (screens / name).stat().st_size > 10000, name


@pytest.mark.skipif(not _browser_ready(), reason="node, Playwright or Chromium is missing")
def test_gap_in_chromium(tmp_path):
    """A tap on a red move opens its corrector, and a gap in the text is filled
    (tests/gap_e2e.js), on the generated book whose game lacks two moves."""
    from chessbook import live
    from test_corrections import GAPPED, gap_of
    pdf = make_book(tmp_path / "gapped.pdf", game=GAPPED)
    state = {}
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books",
                      state=state)
    out = tmp_path / "output" / "gapped" / "reader"
    reader.build_reader(book, pdf, out)
    ch = book["chapters"][1]
    old = reader.chapter_data(book, ch, "")
    live.apply(state, book, {"gaps": {gap_of(book)["gap"]: {"san": ["Nxd5", "Nxf7"]}}})
    patch, _ = live.chapter_patch(book, ch, old)
    (tmp_path / "patch.json").write_text(json.dumps(patch), encoding="utf-8")
    screens = ROOT / "output" / "screens"
    env = dict(os.environ, NODE_PATH=NODE_PATH)
    proc = subprocess.run([NODE, str(ROOT / "tests" / "gap_e2e.js"), str(out / ch["file"]),
                           str(tmp_path / "patch.json"), str(screens)],
                          capture_output=True, text=True, env=env, timeout=300)
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("{")]
    assert lines, proc.stdout + proc.stderr
    res = json.loads(lines[-1])
    failed = [c for c in res["checks"] if not c["ok"]]
    assert res["ok"], (res.get("failure"), failed, res["errors"])
    for name in ("gap_move_1280_light.png", "gap_filled_1280_light.png", "gap_patched_1280_light.png",
                 "gap_move_390_light.png", "gap_fill_390_light.png"):
        assert (screens / name).stat().st_size > 10000, name


@pytest.mark.skipif(not _browser_ready(), reason="node, Playwright or Chromium is missing")
def test_bare_move_join_in_chromium(tmp_path):
    """A move printed without its number after a comment, which the moves
    after it do not confirm (Black's ninth move is printed as a move that is
    not legal), is an item of the Review list, and the pencil joins it to
    the line after the move it follows (tests/bare_e2e.js)."""
    from chessbook import live
    from test_lines import _bare_book
    pdf = _bare_book([
        "A good alternative is 7.Nf3 Every swap helps Black, so White",
        "retreats. Nbd7 8.Qc2 Re8 9.Bd3 Qb2 10.O-O Nf8 and so on."]).save(tmp_path / "bare.pdf")
    state = {}
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books",
                      state=state)
    out = tmp_path / "output" / "bare" / "reader"
    reader.build_reader(book, pdf, out)
    (u,) = [u for u in book["unattached"] if u["text"] == "Nbd7"]
    ch = next(c for c in book["chapters"] if c["start"] <= u["page"] <= c["end"])
    old = reader.chapter_data(book, ch, "")
    live.apply(state, book, {"connect": {u["key"]: {"after": u["after"]}}})
    patch, _ = live.chapter_patch(book, ch, old)
    (tmp_path / "patch.json").write_text(json.dumps(patch), encoding="utf-8")
    screens = ROOT / "output" / "screens"
    env = dict(os.environ, NODE_PATH=NODE_PATH)
    proc = subprocess.run([NODE, str(ROOT / "tests" / "bare_e2e.js"), str(out / ch["file"]),
                           str(tmp_path / "patch.json"), str(screens)],
                          capture_output=True, text=True, env=env, timeout=300)
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("{")]
    assert lines, proc.stdout + proc.stderr
    res = json.loads(lines[-1])
    failed = [c for c in res["checks"] if not c["ok"]]
    assert res["ok"], (res.get("failure"), failed, res["errors"])
    assert res["errors"] == []
    for name in ("bare_item_1280_light.png", "bare_joined_1280_light.png"):
        assert (screens / name).stat().st_size > 10000, name


@pytest.mark.skipif(not _browser_ready(), reason="node, Playwright or Chromium is missing")
def test_reading_a_section_in_chromium(tmp_path):
    """Reading a section of the page that the program missed (tests/region_e2e.js),
    on the reader opened from a file: the button arms the tool, a drag draws the
    section and its corners and inside change it, a typed move is checked as it
    is typed, and attached after the chosen move it continues the main line,
    shows in the move list and as a box on the page, and stays after a reload;
    on a desktop, a phone by touch, and a tablet upright and sideways."""
    from test_corrections import MISSED
    pdf = make_book(tmp_path / "missed.pdf", note7=MISSED)
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    out = tmp_path / "output" / "missed" / "reader"
    reader.build_reader(book, pdf, out)
    ch = book["chapters"][1]
    screens = ROOT / "output" / "screens"
    env = dict(os.environ, NODE_PATH=NODE_PATH)
    proc = subprocess.run([NODE, str(ROOT / "tests" / "region_e2e.js"), str(out / ch["file"]), str(screens)],
                          capture_output=True, text=True, env=env, timeout=600)
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("{")]
    assert lines, proc.stdout + proc.stderr
    res = json.loads(lines[-1])
    failed = [c for c in res["checks"] if not c["ok"]]
    assert res["ok"], (res.get("failure"), failed, res["errors"])
    assert res["errors"] == []
    for name in ("region_sheet_1280_light.png", "region_sheet_1280_dark.png", "region_added_1280_light.png",
                 "region_added_1280_dark.png", "region_draw_390_light.png", "region_sheet_390_light.png",
                 "region_sheet_390_dark.png", "region_added_390_light.png", "region_sheet_820_light.png",
                 "region_sheet_820_dark.png", "region_sheet_1180_light.png", "region_sheet_1180_dark.png"):
        assert (screens / name).stat().st_size > 10000, name


# a7 holds a white pawn, so that a move on the board can promote
PAWN_FEN = "6k1/P4pp1/7p/8/8/8/5PPP/3R2K1 w - - 0 1"


@pytest.mark.skipif(not _browser_ready(), reason="node, Playwright or Chromium is missing")
def test_board_moves_in_chromium(tmp_path):
    """Moving pieces on the board (tests/boardmove_e2e.js): the book's move steps,
    another move asks whether it corrects the main line or the variation or
    adds a variation, an added variation goes on and is removed, a pawn
    promotes, on a desktop, a phone and a tablet. The patches are those the
    browser app's worker makes (chessbook/live.py) for the corrections the
    test stores, one after the other."""
    from chessbook import live
    pdf = make_book(tmp_path / "little.pdf")
    state = {}
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books",
                      state=state, diagram_fens={"p5-1": PAWN_FEN})
    out = tmp_path / "output" / "little" / "reader"
    reader.build_reader(book, pdf, out)
    ch = book["chapters"][1]
    data = reader.chapter_data(book, ch, "")
    key = next(n["key"] for n in book["nodes"].values() if n["san"] == "Nf3" and n["main"])
    patches = []
    for fix in ({"added": {key: [{"san": ["d6"]}]}}, {"added": {key: [{"san": ["d6", "d4"]}]}}, {}):
        live.apply(state, book, fix)
        patch, data = live.chapter_patch(book, ch, data)
        patches.append(patch)
    (tmp_path / "patches.json").write_text(json.dumps(patches), encoding="utf-8")
    screens = ROOT / "output" / "screens"
    env = dict(os.environ, NODE_PATH=NODE_PATH)
    proc = subprocess.run([NODE, str(ROOT / "tests" / "boardmove_e2e.js"), str(out / ch["file"]),
                           str(tmp_path / "patches.json"), str(screens)],
                          capture_output=True, text=True, env=env, timeout=600)
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("{")]
    assert lines, proc.stdout + proc.stderr
    res = json.loads(lines[-1])
    failed = [c for c in res["checks"] if not c["ok"]]
    assert res["ok"], (res.get("failure"), failed, res["errors"])
    assert res["errors"] == []
    for name in ("boardmove_chooser_1280_light.png", "boardmove_chooser_1280_dark.png",
                 "boardmove_added_1280_light.png", "boardmove_added_1280_dark.png",
                 "boardmove_promotion_1280_light.png",
                 "boardmove_chooser_390_light.png", "boardmove_chooser_390_dark.png",
                 "boardmove_added_390_light.png", "boardmove_added_390_dark.png",
                 "boardmove_chooser_1180_light.png", "boardmove_chooser_1180_dark.png",
                 "boardmove_added_1180_light.png", "boardmove_added_1180_dark.png"):
        assert (screens / name).stat().st_size > 10000, name


@pytest.mark.skipif(not _browser_ready(), reason="node, Playwright or Chromium is missing")
def test_free_play_from_a_diagram_in_chromium(tmp_path):
    """Playing from a diagram that no line starts from or reaches (tests/freeplay_e2e.js):
    the panel asks who is to move, its board starts the reader's own line, which goes on,
    branches, steps with the arrows, survives a reload and is removed; an unread board is
    set up with the corrector and then played from; on a desktop and an iPhone 14. The
    patch is the one the browser app's worker makes (chessbook/live.py) for the line."""
    from chessbook import live
    from test_corrections import LONE_FENS
    pdf = make_book(tmp_path / "lone.pdf", lone="3")
    state = {}
    book = build_book(pdf, output_dir=tmp_path / "read", books_dir=tmp_path / "books", state=state,
                      diagram_fens=LONE_FENS)
    out = tmp_path / "read" / "lone" / "reader"
    reader.build_reader(book, pdf, out)
    ch = book["chapters"][1]
    data = reader.chapter_data(book, ch, "")
    live.apply(state, book, {"own": {"p9-1": {"turn": "w", "lines": [["h3", "h6", "Ra8+"]]}}})
    patch, _ = live.chapter_patch(book, ch, data)
    (tmp_path / "patches.json").write_text(json.dumps([patch]), encoding="utf-8")
    # the same diagram, which board reading read without a white king
    kingless = {"fen": "6k1/5ppp/8/8/8/8/5PPP/R7 w - - 0 1", "status": "read", "confidence": 0.5,
                "doubtful": ["g1"], "turn": "w", "turn_from": None, "flipped": False}
    unread = build_book(pdf, output_dir=tmp_path / "unread", books_dir=tmp_path / "books",
                        diagram_fens={"p5-1": LONE_FENS["p5-1"]}, readings={"p9-1": kingless})
    out2 = tmp_path / "unread" / "lone" / "reader"
    reader.build_reader(unread, pdf, out2)
    screens = ROOT / "output" / "screens"
    env = dict(os.environ, NODE_PATH=NODE_PATH)
    proc = subprocess.run([NODE, str(ROOT / "tests" / "freeplay_e2e.js"), str(out / ch["file"]),
                           str(out2 / ch["file"]), str(tmp_path / "patches.json"), str(screens)],
                          capture_output=True, text=True, env=env, timeout=600)
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("{")]
    assert lines, proc.stdout + proc.stderr
    res = json.loads(lines[-1])
    failed = [c for c in res["checks"] if not c["ok"]]
    assert res["ok"], (res.get("failure"), failed, res["errors"])
    assert res["errors"] == []
    for stage in ("question", "before", "three", "corrector"):
        for size in ("1280", "390"):
            for scheme in ("light", "dark"):
                name = f"freeplay_{stage}_{size}_{scheme}.png"
                assert (screens / name).stat().st_size > 10000, name


# the diagram on page 5 as a mate in one for White, and the first exercise diagram on page 6 as a
# position where White, in check, can only block (1.Rb1) and is mated next move, for the
# analysis test (the book's solution gives White the move there)
MATE_W_FEN = "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1"
MATE_B_FEN = "6k1/1R6/8/8/8/8/6PP/r6K w - - 0 1"
ENGINE_DIR = Path(os.environ.get("CHESSBOOK_ENGINE", ROOT / "local" / "engine"))


def _engine_ready():
    from chessbook import engine_files
    return engine_files.present(ENGINE_DIR)


@pytest.mark.skipif(not _browser_ready(), reason="node, Playwright or Chromium is missing")
@pytest.mark.skipif(not _engine_ready(), reason="the engine files are missing (tools/fetch_engine.py local/engine)")
def test_engine_in_chromium(tmp_path):
    """Analysis with Stockfish (tests/engine_e2e.js): the engine loads from the
    files beside the reader, a mate in one shows M1 and the mating move, the
    eval bar follows the sign, the settings persist, stepping restarts the
    search, a suggestion opens the board-move chooser, turning analysis off
    ends the worker, and offline the engine loads from the browser's storage;
    on a desktop, an iPhone 13 and an iPad held sideways."""
    from chessbook import engine_files
    pdf = make_book(tmp_path / "little.pdf")
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books",
                      diagram_fens={"p5-1": MATE_W_FEN, "p6-1": MATE_B_FEN})
    out = tmp_path / "output" / "little" / "reader"
    engine_files.copy(ENGINE_DIR, out / "engine")
    reader.build_reader(book, pdf, out, engine=True)
    ch = book["chapters"][1]
    text = (out / ch["file"]).read_text(encoding="utf-8")
    assert '"engine":true' in text and 'id="bcpu"' in text and 'id="evalbar"' in text
    screens = ROOT / "output" / "screens"
    env = dict(os.environ, NODE_PATH=NODE_PATH)
    proc = subprocess.run([NODE, str(ROOT / "tests" / "engine_e2e.js"), str(out), str(out / ch["file"]),
                           str(screens)], capture_output=True, text=True, env=env, timeout=900)
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("{")]
    assert lines, proc.stdout + proc.stderr
    res = json.loads(lines[-1])
    failed = [c for c in res["checks"] if not c["ok"]]
    assert res["ok"], (res.get("failure"), failed, res["errors"])
    assert res["errors"] == []
    names = {c["name"] for c in res["checks"]}
    assert {"the engine loads from the local files", "the mate in one shows M1 as the top line",
            "Black's mate shows −M1 and an empty bar", "the settings persist across a reload",
            "stepping moves restarts the search on the shown position",
            "turning analysis off ends the worker and hides the bar",
            "a tap on a suggestion opens the board-move chooser",
            "offline, the engine loads from the browser's storage and runs",
            "on a phone the icon in the bar turns analysis on",
            "on a tablet the icon in the panel turns analysis on", "no console errors"} <= names
    for name in ("engine_board_1280_light.png", "engine_board_1280_dark.png", "engine_settings_1280_light.png",
                 "engine_settings_1280_dark.png", "engine_board_390_light.png", "engine_board_390_dark.png",
                 "engine_settings_390_light.png", "engine_settings_390_dark.png", "engine_board_1180_light.png",
                 "engine_board_1180_dark.png", "engine_settings_1180_light.png", "engine_settings_1180_dark.png"):
        assert (screens / name).stat().st_size > 10000, name
    print(json.dumps(res["timings"]))


def _repeat_book(path):
    """A game whose note repeats its first moves before it branches off
    ("1.e4 c5 2.Nf3 Nc6 3.Bb5 d6"), and goes on over two more pages."""
    from test_start_choice import _Book, _front
    b = _Book()
    _front(b)
    b.page()
    b.prose(2)
    b.line("Smith - Jones, London 1901", bold=True)
    b.line("1.e4 c5 2.Nf3 d6 3.Bb5+", bold=True)
    b.line("Sosonko once preferred 1.e4 c5 2.Nf3 Nc6 3.Bb5 d6 with a quiet game.")
    b.line("3...Bd7 4.Bxd7+ Qxd7 5.O-O Nc6", bold=True)
    b.prose(20)
    b.page()
    b.prose(2)
    b.line("6.c3 Nf6 7.Re1 e6 8.d4 cxd4", bold=True)
    b.line("Or 8...Be7 9.d5 with an edge.")
    b.prose(20)
    b.page()
    b.prose(2)
    b.line("9.cxd4 d5 10.e5 Ne4 11.Nbd2", bold=True)
    b.prose(20)
    return b.save(path)


@pytest.fixture(scope="module")
def repeat(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("repeat")
    pdf = _repeat_book(tmp / "repeat.pdf")
    book = build_book(pdf, output_dir=tmp / "output", books_dir=tmp / "books")
    out = tmp / "output" / "repeat" / "reader"
    reader.build_reader(book, pdf, out)
    return out, book, pdf


def test_a_note_that_repeats_the_line_prints_its_moves_again(repeat, tmp_path):
    """The book the reader's place is tested on: the note's e4, c5 and Nf3
    are boxes of the game's moves, its Nc6 a variation of 2.Nf3; each box
    has its own key. A bookmark keeps the key of its box, and the contents
    page links to it ("#at=PAGE:NODE:KEY")."""
    out, book, pdf = repeat
    pg = next(p for p in book["pages"] if [m["raw"] for m in p["marks"]].count("c5") == 2)
    marks = pg["marks"]
    raws = [m["raw"] for m in marks]
    c5 = [i for i, r in enumerate(raws) if r == "c5"]
    nf3 = [i for i, r in enumerate(raws) if r == "Nf3"]
    assert marks[c5[0]]["node"] == marks[c5[1]]["node"] and marks[nf3[0]]["node"] == marks[nf3[1]]["node"]
    nc6 = book["nodes"][marks[nf3[1] + 1]["node"]]
    assert nc6["san"] == "Nc6" and nc6["parent"] == marks[nf3[1]]["node"] and not nc6["main"]
    assert len({m["key"] for m in marks}) == len(marks)
    key = marks[c5[1]]["key"]
    marked = dict(book, bookmarks=[{"page": pg["page"], "node": marks[c5[1]]["node"], "key": key, "at": 1}])
    assert reader.bookmarks_of(marked)[0]["key"] == key
    reader.build_reader(marked, pdf, tmp_path / "reader", chapters=set())
    index = (tmp_path / "reader" / "index.html").read_text(encoding="utf-8")
    line = re.search(r'<p class="summary small" id="bmlist">(.*?)</p>', index).group(1)
    href = htmlmod.unescape(re.search(r'href="([^"]+)"', line).group(1))
    assert href == f'ch01.html#at={pg["page"]}:{marks[c5[1]]["node"]}:' + urllib.parse.quote(key, safe="")


@pytest.mark.skipif(not _browser_ready(), reason="node, Playwright or Chromium is missing")
def test_staying_on_the_line_in_chromium(repeat):
    """The reader's place is a box (tests/stay_e2e.js): a tap on a repeated
    move lights that box alone, the arrows stay in the sentence being read and
    turn the page only their way, the address names the box, and every box of
    the book passes the walk (one box lit at most, no page turned against the
    arrow)."""
    out, _, _ = repeat
    env = dict(os.environ, NODE_PATH=NODE_PATH)
    proc = subprocess.run([NODE, str(ROOT / "tests" / "stay_e2e.js"), str(out / "ch01.html")],
                          capture_output=True, text=True, env=env, timeout=600)
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("{")]
    assert lines, proc.stdout + proc.stderr
    res = json.loads(lines[-1])
    failed = [c for c in res["checks"] if not c["ok"]]
    assert res["ok"], (res.get("failure"), failed, res["errors"])
    assert res["errors"] == []


def test_reader_without_the_engine(little):
    """A reader built without the engine files still carries the icon, and the
    page says that the engine is not installed instead of loading one."""
    out, _, _ = little
    text = (out / "ch01.html").read_text(encoding="utf-8")
    assert '"engine":false' in text and 'id="bcpu"' in text and 'id="bgear"' in text
    assert "The engine is not installed beside this reader." in text
    assert "stockfish-19-lite-single.js" in text and "chessbook-engine" in text


def _read_again_from_the_command_line(res, tmp_path, monkeypatch):
    """The corrections the browser test made, pasted into make_reader
    --corrections (the command line's Read again): every kind is applied."""
    import make_reader
    from chessbook import assemble, corrections
    from chessbook import selection as selmod
    fix = corrections.parse_corrections_text(res["corrections"])
    assert all(fix[k] for k in ("diagrams", "moves", "unattached", "glyphs")), fix
    pasted = tmp_path / "pasted.txt"
    pasted.write_text("Here are my corrections:\n```json\n" + res["corrections"] + "\n```\n", encoding="utf-8")
    monkeypatch.setattr(selmod, "BOOKS_DIR", tmp_path / "books")
    monkeypatch.setattr(corrections, "BOOKS_DIR", tmp_path / "books")
    monkeypatch.setattr(assemble, "OUTPUT_DIR", tmp_path / "output")
    make_reader.main([str(PDF), "--corrections", str(pasted), "--chapters", "7"])
    book = json.loads((tmp_path / "output" / "primer" / "book.json").read_text(encoding="utf-8"))
    assert book["corrections"] == fix
    (key, v), = fix["moves"].items()
    node = next(n for n in book["nodes"].values() if n.get("key") == key)
    assert node["corrected"] == "move" and node["san"] == v["san"]
    (did, d), = fix["diagrams"].items()
    dg = next(x for p in book["pages"] for x in p["diagrams"] if x["id"] == did)
    assert dg["status"] == "corrected" and dg["fen"] == d["fen"]
    for key, v in fix["unattached"].items():
        placed = [u for u in book["attached"] + book["dismissed"] if u["key"] == key]
        left = [u for u in book["unattached"] if u["key"] == key]
        # a sequence goes where the reader tied it when its moves are legal there, and says
        # why not otherwise
        assert placed or (left and "you tied it to" in left[0]["reason"]), (key, v)
        if v["attach_to"] == "dismiss":
            assert placed and placed[0] in book["dismissed"]
    assert book["stats"]["corrected"]["symbols"] == 1 and book["stats"]["corrected"]["symbol_moves"] > 0
    index = (tmp_path / "output" / "primer" / "reader" / "index.html").read_text(encoding="utf-8")
    assert "The run used your corrections of" in index


@pytest.mark.skipif(not PRIMER_READER.exists(), reason="the Primer's reader has not been built")
def test_primer_reader_sizes():
    files = sorted(PRIMER_READER.glob("ch*.html"))
    assert files
    for f in files:
        assert f.stat().st_size < reader.MAX_BYTES, f.name


def test_reader_after_the_audit(little):
    """The selection is kept in the browser and shared by both kinds of page,
    the contents page previews each diagram, and the wording names what the
    text recognition read instead of claiming what the book prints."""
    out, book, _ = little
    index = (out / "index.html").read_text(encoding="utf-8")
    chapter = (out / "ch01.html").read_text(encoding="utf-8")
    for text in (index, chapter):
        assert "localStorage" in text and "chessbook-selection:" in text
    # the contents page holds no diagram previews; its outlines switch a diagram on and off
    assert 'id="crops"' not in index and 'id="lightbox"' not in index
    assert "is now left out" in index and "is left out." in index
    assert "Use this diagram" in chapter
    for needle in ('id="usepage"', "usediag", "hashchange", "The text recognition read",
                   "The program places this diagram after", 'id="mini"', "sideStep",
                   'id="boardblock"', "position:sticky;bottom:var(--barh"):
        assert needle in chapter, needle
    assert "The book prints" not in chapter
    data = script_json(chapter, "data")
    assert data["selBase"] == script_json(index, "data")["selBase"]
    # no internal diagram ids or picture-kind codes in the visible text
    seen = visible_text(index) + visible_text(chapter)
    assert not re.search(r"\bp\d+-\d+\b", seen) and "board_plus" not in seen
    # the chapter heading has no colon between book, chapter and title
    assert "<h1>Chapter 1, First Steps</h1>" in chapter


def test_chapter_heading_and_plurals():
    ch = {"label": "Chapter 7", "subtitle": "How to Begin a Game", "title": "Chapter 7: How to Begin a Game"}
    assert reader.chapter_heading(ch) == "Chapter 7, How to Begin a Game"
    counts = {"lines": 1, "games": 1, "fragments": 0, "variations": 2, "unattached": 1, "waiting": 1,
              "moves": {"ok": 1, "guessed": 0, "ambiguous": 0, "failed": 0, "waiting": 1}}
    t = reader._counts_line(counts)
    assert '<span class="num">1</span> line ·' in t and '<span class="num">1</span> move read' in t
    assert '<span class="num">1</span> waiting for board reading' in t
    counts["lines"] = 2400
    assert '<span class="num">2,400</span> lines' in reader._counts_line(counts)
    # figures of 0 are left out of the line, and the columns hold all five
    assert "chosen" not in t and "not read" not in t
    assert reader._count_cells(counts).count('class="cn small num"') == 5
    # pages without a printed number are named by their PDF page
    assert reader.page_range([None, 1, 2, 3], 1, 4) == "PDF page 1, pages 1 to 3"
    assert reader.page_range([None, None], 1, 2) == "pages 1 to 2"
    assert reader.page_range([5, 6, None], 1, 3) == "pages 5 to 6, PDF page 3"
    assert reader.page_label([None, 7], 2) == "7"
    assert reader.page_label([None, 7], 1) == "PDF 1"


def _css_of(text):
    return "".join(re.findall(r"<style>(.*?)</style>", text, flags=re.S))


def test_design_guide(little):
    """The rules of DESIGN.md that a style sheet can break: no all-caps or
    letter-spaced text, no shadows, gradients or rounded shapes, weights 400
    and 500 only, and every page on the shared fonts and colour tokens."""
    import stage1_inspect
    out, _, _ = little
    sheets = {name: _css_of((out / name).read_text(encoding="utf-8"))
              for name in ("index.html", "ch01.html")}
    sheets["stage1"] = style.page_css() + stage1_inspect.REPORT_CSS
    for name, css in sheets.items():
        css = re.sub(r"@font-face\{[^}]*\}", "", css)
        # the tint of selected text is the browser's, not a fill of an element
        low = re.sub(r"::selection\{[^}]*\}", "", css).lower()
        assert "uppercase" not in low and "small-caps" not in low, name
        assert "box-shadow" not in low and "text-shadow" not in low, name
        assert "gradient(" not in low, name
        # check boxes are drawn in hairlines, not as the browser's filled control
        assert "accent-color" not in low and "appearance:none" in low, name
        # buttons and outlines carry no fill: no background other than none, transparent or
        # the page colour
        for v in re.findall(r"background(?:-color)?:([^;}]+)", low):
            assert v.strip() in ("none", "transparent", "var(--bg)") or v.strip().startswith("var(--ok)") \
                or v.strip() in ("var(--doubt)", "var(--fail)", "var(--muted)") \
                or v.strip() in ("var(--board-light)", "var(--board-dark)") \
                or v.strip() == "var(--line)" \
                or v.strip() == "var(--page)", (name, v)  # a page on its way; the cover of a hidden move
        # prose sets 1.5 and the move list 1.7
        for v in re.findall(r"line-height:([^;}]+)", low):
            assert v.strip() in ("1.5", "1.7", "1.35", "1.3", "1.25", "0"), (name, v)
        for v in re.findall(r"letter-spacing:([^;}]+)", low):
            assert v.strip() in ("0", "-0.01em"), (name, v)
        for v in re.findall(r"border-radius:([^;}]+)", low):
            assert v.strip() in ("0", "1px", "2px", "50%"), (name, v)
        for v in re.findall(r"font-weight:([^;}]+)", low):
            assert v.strip() in ("400", "500"), (name, v)
        assert "bold" not in low, name
        assert style.base_css() in css and style.tokens_css() in css, name


HIDE_SENTENCE = ("While Hide next moves is on, a plain box in the paper colour with a 1px dotted outline "
                 "covers each printed move the reader has not reached.")


def test_hide_controls(little):
    """Hide next moves has its icon, its buttons beside Show reading (the panel's
    and the phone bar's), the cover drawn in the paper colour, its stored
    setting, and the sentence of DESIGN.md that allows the cover."""
    out, _, _ = little
    assert "hide" in style.ICONS and "page" in style.TOKENS
    text = (out / "ch01.html").read_text(encoding="utf-8")
    assert 'id="bhide"' in text and 'id="mhide"' in text and "__ICON_" not in text
    assert style.icon("hide") in text
    assert ".mark.hid" in reader.CHAPTER_CSS and '"chessbook-hide"' in reader.CHAPTER_JS
    guide = re.sub(r"\s+", " ", (ROOT / "DESIGN.md").read_text(encoding="utf-8"))
    assert HIDE_SENTENCE in guide


HIDE_CHECKS = ("hide button", "tree hidden", "page covers", "wrong move", "try again", "right move",
               "reply played", "right arrow reveals", "end stops at uncovered", "hidden click goes before",
               "reload keeps mode", "page turn keeps covers", "inverted cover", "analysis off",
               "off shows all", "no console errors",
               # the review of the mode: the unread move is never named, the moves reached outlast a
               # patch, the focus stays in the move list, the arrow steps after a covered box, the
               # numbers of covered moves, the room of the phone bar's current move
               "an unread move stays hidden", "a patch keeps the moves reached", "focus stays in the move list",
               "the arrow after a covered box steps", "covered moves keep their numbers",
               "the current move fits the bar")


@pytest.mark.skipif(not _browser_ready(), reason="node, Playwright or Chromium is missing")
def test_hide_next_moves_in_chromium(little):
    """Hide next moves (tests/hide_e2e.js), from the start of the first game: the
    moves after the current one are covered in the move list and on the page; a
    wrong move on the board is refused and Try again brings the board back; the
    book's move uncovers itself and the book's reply is played; the right arrow
    shows the book's move; End stops at the last move uncovered; a click on a
    covered move goes to the position before it; the mode outlasts a reload and
    the covers a page turn; the inverted page inverts the covers; the engine's
    moves are hidden; turning the mode off shows every move. Screenshots in the
    light and dark schemes and on an iPhone 13."""
    out, _, _ = little
    screens = ROOT / "output" / "screens"
    env = dict(os.environ, NODE_PATH=NODE_PATH)
    from test_assemble import MAIN_SAN
    proc = subprocess.run([NODE, str(ROOT / "tests" / "hide_e2e.js"), str(out / "ch01.html"), str(screens),
                           json.dumps(MAIN_SAN)], capture_output=True, text=True, env=env, timeout=600)
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("{")]
    assert lines, proc.stdout + proc.stderr
    res = json.loads(lines[-1])
    failed = [c for c in res["checks"] if not c["ok"]]
    assert res["ok"], (res.get("failure"), failed, res["errors"])
    assert res["errors"] == []
    done = {c["name"] for c in res["checks"] if c["ok"]}
    assert set(HIDE_CHECKS) <= done, set(HIDE_CHECKS) - done
    for name in ("hide_1280_light.png", "hide_1280_dark.png", "hide_390_light.png"):
        assert (screens / name).stat().st_size > 10000, name


PUZZLE_SENTENCE = ("Puzzle mode (the Puzzles icon, a piece of a jigsaw puzzle) covers the moves of a puzzle's "
                   "solution with the same box until the reader checks an answer to that puzzle.")


def test_puzzle_controls(little):
    """The puzzles' switch (the panel's and the phone bar's), My answers, the
    question's place and the list's section are in the chapter page, with the
    cover of a hidden move for puzzle mode, the key the answers are kept
    under and the sentence of DESIGN.md; the contents page holds the line of
    the tally. The little book is no puzzle book: its two puzzles are in its
    data, and no question is asked."""
    out, book, _ = little
    assert "puzzle" in style.ICONS
    text = (out / "ch01.html").read_text(encoding="utf-8")
    for el in ('id="bpuzzle"', 'id="mpuzzle"', 'id="pzbtn"', 'id="pzask"', 'id="pzsec"'):
        assert el in text, el
    assert style.icon("puzzle") in text and "__ICON_" not in text
    assert "body.puzzling .mark.hid" in reader.CHAPTER_CSS and '"chessbook-puzzles:"' in reader.CHAPTER_JS
    data = script_json(text, "data")
    assert data["puzzleBook"]["likely"] is False and data["puzzleBook"]["count"] == 2
    assert [it["diagram"] for it in data["puzzles"]] == ["p6-1", "p6-2"]
    index = (out / "index.html").read_text(encoding="utf-8")
    assert 'id="pzline"' in index and '"chessbook-puzzles:"' in index
    assert [it["label"] for it in script_json(index, "data")["puzzles"]] == ["1", "2"]
    guide = re.sub(r"\s+", " ", (ROOT / "DESIGN.md").read_text(encoding="utf-8"))
    assert PUZZLE_SENTENCE in guide


PUZZLE_CHECKS = ("prompt shows", "prompt answer stored", "prompt shows once", "solution covered on the page",
                 "no solution SAN in the tree", "covered move says why", "diagram opens the puzzle", "engine arrow off",
                 "move noted on the board", "note says noted", "wrong answer differs", "side line", "tries counted",
                 "solution shown", "right answer matches", "my answers list", "tally", "note solution asks",
                 "own mark stored", "check all", "answers survive reload", "checked solutions uncovered", "index tally",
                 "toggle turns the mode off", "phone light", "phone dark", "no console errors",
                 # the review of the mode
                 "the two answers on one line", "solution in words covered", "the arrow stays on the page of solutions",
                 "my answers in the chapter of solutions", "a covered move offers its puzzle",
                 "the puzzle opens in its chapter", "a second tap keeps the answer", "a reload keeps the answer",
                 "forward arrows off in a puzzle", "the focus stays on the button pressed",
                 "a move chosen closes my answers", "partly matches", "off with a puzzle open",
                 "no sideways scroll at 360px")


@pytest.mark.skipif(not _browser_ready(), reason="node, Playwright or Chromium is missing")
def test_puzzles_in_chromium(tmp_path):
    """Puzzle mode (tests/puzzle_e2e.js) in the reader of the puzzle book of
    tests/test_puzzles.py: the question to a likely puzzle book, asked once
    and stored; the solutions covered in the chapter of solutions; a puzzle
    opened from its diagram, answered on the board, noted and checked (a
    wrong move differs, the book's side line, a right move matches, a
    solution in words marked by the reader); My answers and its tally; the
    answers after a reload; the tally of the contents page; the switch off.
    Screenshots in the light and dark schemes, on a desktop and on an iPhone
    13."""
    from test_puzzles import make_puzzle_book, puzzle_fens
    pdf = make_puzzle_book(tmp_path / "puzzles.pdf")
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books",
                      diagram_fens=puzzle_fens())
    assert book["puzzles"]["likely"]
    out = tmp_path / "output" / "puzzles" / "reader"
    reader.build_reader(book, pdf, out)
    screens = ROOT / "output" / "screens"
    env = dict(os.environ, NODE_PATH=NODE_PATH)
    proc = subprocess.run([NODE, str(ROOT / "tests" / "puzzle_e2e.js"), str(out), str(screens)],
                          capture_output=True, text=True, env=env, timeout=600)
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("{")]
    assert lines, proc.stdout + proc.stderr
    res = json.loads(lines[-1])
    failed = [c for c in res["checks"] if not c["ok"]]
    assert res["ok"], (res.get("failure"), failed, res["errors"])
    assert res["errors"] == []
    done = {c["name"] for c in res["checks"] if c["ok"]}
    assert set(PUZZLE_CHECKS) <= done, set(PUZZLE_CHECKS) - done
    for name in ("puzzle_1280_light.png", "puzzle_1280_dark.png", "puzzle_390_light.png", "puzzle_390_dark.png"):
        assert (screens / name).stat().st_size > 10000, name


STAGE1_REPORT = ROOT / "output" / "primer" / "stage1" / "inspect.html"


@pytest.mark.skipif(not STAGE1_REPORT.exists(), reason="the Stage 1 report has not been written")
def test_stage1_report_follows_the_guide():
    """The Stage 1 report uses the shared fonts and colours, marks each row's
    status with a dot and words instead of a coloured row, and keeps to the
    writing rules."""
    text = STAGE1_REPORT.read_text(encoding="utf-8")
    assert style.page_css() in text
    assert "<tr class=" not in text
    rows = re.findall(r'<i class="dot (ok|doubt|fail)"></i>([A-Z][^<]+)</td>', text)
    assert rows and {k for k, _ in rows} <= {"ok", "doubt", "fail"}
    assert all(words.strip() for _, words in rows)
    # figures in the prose are not bold, and the series names are in sentence case
    assert not re.search(r"<b[ >]", text.split("</style>", 1)[1])
    assert not re.search(r"<td>(main|other|none|circled)</td>", text)
    # no paragraph without a verb, no figure the program did not count, no claim about books
    for s in ("The main series, each number", "The other numbers, grouped",
              "two or three boards", "A book prints many positions"):
        assert s not in text, s
    seen = visible_text(text)
    assert "—" not in seen
    for w in HEDGES + ("usually", "commonly", "nearly"):
        assert not re.search(r"\b" + w + r"\b", seen.lower()), w
    assert not re.search(r"\bI\b", seen)
