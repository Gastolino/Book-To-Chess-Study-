"""Tests for the reader's corrections (chessbook/corrections.py) and how
build_book applies them: a diagram's position, a move token, a sequence that
found no place, and a piece symbol that the text recognition garbled.

A generated book with a garbled game checks each kind exactly; the Primer
checks that correcting one failed move lets the moves after it decode.
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from chessbook import corrections as fixes  # noqa: E402
from chessbook import reader  # noqa: E402
from chessbook.assemble import build_book, own_node_id  # noqa: E402
from chessbook.movetext import junk_prefix  # noqa: E402
from test_assemble import ENDING_FEN, line_titled, main_line, make_book  # noqa: E402

PDF = ROOT / "primer.pdf"
# the game of the generated book, with the knight printed as OCR junk ("tLl") and
# 5...Nxd5 printed as nothing a reader can parse ("Zq9")
GARBLED = ["1.e4 e5 2.tLlf3 tLlc6 3.Bc4 tLlf6", "4.tLlg5 d5 5.exd5 Zq9",
           "6.tLlxf7 Kxf7 7.Qf3+ Ke6", "8.tLlc3"]
SANS = ["e4", "e5", "Nf3", "Nc6", "Bc4", "Nf6", "Ng5", "d5", "exd5", "Nxd5", "Nxf7", "Kxf7",
        "Qf3+", "Ke6", "Nc3"]
NOTE = "Or 12.Qh5+ g6 is also strong."


@pytest.fixture(scope="module")
def garbled(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("garbled")
    pdf = make_book(tmp / "garbled.pdf", game=GARBLED, note7=NOTE, ocr=True)
    book = build_book(pdf, output_dir=tmp / "output", books_dir=tmp / "books")
    return tmp, pdf, book


def rebuild(tmp, pdf, fix):
    return build_book(pdf, output_dir=tmp / "output", books_dir=tmp / "books", corrections=fix)


def game_nodes(book):
    g = line_titled(book, "Smith - Jones")
    return g, [book["nodes"][i] for i in main_line(book, g)]


def key_of(nodes, raw):
    return next(n["key"] for n in nodes if n["raw"] == raw)


def test_the_garbled_book_needs_corrections(garbled):
    _, _, book = garbled
    _, nodes = game_nodes(book)
    zq9 = next(n for n in nodes if n["raw"] == "Zq9")
    assert zq9["status"] == "failed" and zq9["san"] is None
    assert all(n.get("key") for n in nodes)
    assert book["symbols"] == {"tLl": 6}
    (u,) = book["unattached"]
    assert u["text"] == "12.Qh5+ g6" and u["key"].endswith(":Qh5+")
    assert book["stats"]["corrected"] == {"moves": 0, "symbol_moves": 0, "diagrams": 0,
                                          "sequences": 0, "symbols": 0, "connections": 0,
                                          "splits": 0, "gap_moves": 0, "added_moves": 0}


def test_corrected_move_decodes_and_the_line_goes_on(garbled):
    tmp, pdf, book = garbled
    _, nodes = game_nodes(book)
    key = key_of(nodes, "Zq9")
    fixed = rebuild(tmp, pdf, {"moves": {key: {"san": "Nxd5"}}})
    g, nodes = game_nodes(fixed)
    assert [n["san"] for n in nodes] == SANS
    zq9 = next(n for n in nodes if n["raw"] == "Zq9")
    assert zq9["status"] == "ok" and zq9["corrected"] == "move"
    # the moves after it decode from the corrected position
    after = nodes[nodes.index(zq9) + 1:]
    assert all(n["status"] in ("ok", "guessed", "ambiguous") and n["san"] for n in after)
    mark = next(m for p in fixed["pages"] for m in p["marks"] if m.get("key") == key)
    assert mark["corrected"] == "move"
    assert fixed["stats"]["corrected"]["moves"] == 1


def test_a_corrected_move_that_is_not_legal_says_so(garbled):
    tmp, pdf, book = garbled
    _, nodes = game_nodes(book)
    fixed = rebuild(tmp, pdf, {"moves": {key_of(nodes, "Zq9"): {"san": "Qh5"}}})
    _, nodes = game_nodes(fixed)
    zq9 = next(n for n in nodes if n["raw"] == "Zq9")
    assert zq9["status"] == "failed" and "is not legal" in zq9["reason"]


def test_glyph_correction_applies_throughout_the_book(garbled):
    tmp, pdf, book = garbled
    _, before = game_nodes(book)
    assert any(n["status"] != "ok" for n in before if n["raw"].startswith("tLl"))
    fixed = rebuild(tmp, pdf, {"glyphs": {"tLl": "N"}})
    _, nodes = game_nodes(fixed)
    knights = [n for n in nodes if n["raw"].startswith("tLl")]
    assert len(knights) == 6
    assert all(n["status"] == "ok" and n["san"].startswith("N") and n["corrected"] == "symbol"
               for n in knights)
    assert fixed["stats"]["corrected"]["symbols"] == 1
    assert fixed["stats"]["corrected"]["symbol_moves"] == 6


def test_glyph_correction_still_needs_a_legal_move_and_a_move_correction_wins(garbled):
    tmp, pdf, book = garbled
    _, nodes = game_nodes(book)
    # a wrong piece for the symbol: no bishop reaches f3 after 1.e4 e5, so 2.tLlf3 fails
    wrong = rebuild(tmp, pdf, {"glyphs": {"tLl": "B"}})
    _, w = game_nodes(wrong)
    assert next(n for n in w if n["raw"] == "tLlf3")["san"] != "Bf3"
    # a correction of the one move overrides the symbol's piece
    both = rebuild(tmp, pdf, {"glyphs": {"tLl": "B"},
                              "moves": {key_of(nodes, "tLlf3"): {"san": "Nf3"}}})
    _, b = game_nodes(both)
    nf3 = next(n for n in b if n["raw"] == "tLlf3")
    assert nf3["san"] == "Nf3" and nf3["corrected"] == "move"


def test_diagram_correction_wins_over_the_reading(garbled):
    tmp, pdf, book = garbled
    assert line_titled(book, "Diagram 12")["status"] == "waiting"
    fixed = rebuild(tmp, pdf, {"diagrams": {"p5-1": {"fen": ENDING_FEN}}})
    w = line_titled(fixed, "Diagram 12")
    assert w["status"] == "ok" and w["start_fen"] == ENDING_FEN
    assert [fixed["nodes"][i]["san"] for i in main_line(fixed, w)] == ["Rd8+", "Kh7", "Rd7", "Kg8"]
    d = fixed["pages"][4]["diagrams"][0]
    assert d["status"] == "corrected" and d["corrected"] and d["fen"] == ENDING_FEN
    assert fixed["stats"]["corrected"]["diagrams"] == 1


def test_unattached_sequence_is_placed_or_dismissed(garbled):
    tmp, pdf, book = garbled
    _, nodes = game_nodes(book)
    seq = book["unattached"][0]["key"]
    target = key_of(nodes, "Qf3+")
    fixed = rebuild(tmp, pdf, {"unattached": {seq: {"attach_to": target}}})
    assert fixed["unattached"] == [] and len(fixed["attached"]) == 1
    g, nodes = game_nodes(fixed)
    qf3 = next(n for n in nodes if n["raw"] == "Qf3+")
    parent = fixed["nodes"][qf3["parent"]]
    alt = fixed["nodes"][parent["children"][1]]
    assert alt["san"] == "Qh5+" and alt["corrected"] == "placed" and not alt["main"]
    assert fixed["nodes"][alt["children"][0]]["san"] == "g6"
    assert fixed["stats"]["corrected"]["sequences"] == 1
    gone = rebuild(tmp, pdf, {"unattached": {seq: {"attach_to": "dismiss"}}})
    assert gone["unattached"] == [] and gone["dismissed"][0]["key"] == seq
    assert not any(m["status"] == "unattached" for p in gone["pages"] for m in p["marks"])


def test_corrections_file_is_read_by_default(garbled):
    tmp, pdf, book = garbled
    path = fixes.corrections_path(pdf, tmp / "books")
    fixes.save({"glyphs": {"tLl": "N"}}, path)
    try:
        fixed = build_book(pdf, output_dir=tmp / "output", books_dir=tmp / "books")
        assert fixed["corrections"]["glyphs"] == {"tLl": "N"}
        assert fixed["stats"]["corrected"]["symbol_moves"] == 6
    finally:
        path.unlink()


def test_schema_and_pasted_text():
    data = fixes.parse_corrections_text(
        "Here they are:\n```json\n{\"version\": 1, \"diagrams\": {\"p5-1\": {\"fen\": \"" + ENDING_FEN +
        "\"}}, \"moves\": {\"4:116,496:Zq9\": {\"san\": \"Nxd5\"}}, \"unattached\": "
        "{\"4:258,68:Qh5+\": {\"attach_to\": \"dismiss\"}}, \"glyphs\": {\"tLl\": \"n\"},}\n```")
    assert data["glyphs"] == {"tLl": "N"} and data["moves"]["4:116,496:Zq9"] == {"san": "Nxd5"}
    assert data["unattached"]["4:258,68:Qh5+"] == {"attach_to": "dismiss"}
    assert fixes.count(data) == {"diagrams": 1, "moves": 1, "unattached": 1, "glyphs": 1,
                                 "connect": 0, "disconnect": 0, "gaps": 0, "added": 0,
                                 "declined": 0, "own": 0}
    for bad in ({"diagrams": {"p5-1": {"fen": "8/8/8/8/8/8/8/8 w - - 0 1"}}},
                {"diagrams": {"page five": {"fen": ENDING_FEN}}},
                {"moves": {"Zq9": {"san": "Nxd5"}}},
                {"glyphs": {"tLl": "X"}}):
        with pytest.raises(ValueError):
            fixes.normalise(bad)
    with pytest.raises(ValueError):
        fixes.parse_corrections_text("no corrections here")
    assert fixes.token_key(4, [115.6, 496.2, 130, 505], "Zq9") == "4:116,496:Zq9"
    idx = fixes.TokenIndex({"4:116,496:Zq9": {"san": "Nxd5"}})
    assert idx.find(4, [117.4, 495.1, 0, 0], "Zq9")[1] == {"san": "Nxd5"}
    assert idx.find(4, [125, 496, 0, 0], "Zq9") == (None, None)
    assert idx.find(5, [116, 496, 0, 0], "Zq9") == (None, None)


def test_junk_prefix():
    assert junk_prefix("tLlxf6t") == "tLl"
    assert junk_prefix("\x18f3") == "\x18"
    for clean in ("Nf3", "exd5", "e4", "O-O", "Rd8+", "♘f3"):
        assert junk_prefix(clean) is None, clean
    assert junk_prefix("Sf3", "German") is None and junk_prefix("Sf3") == "S"
    # in long notation the symbol stands before the square the piece leaves
    assert junk_prefix("tLlg8-f7#") == "tLl" and junk_prefix("llf8xd8") == "ll"
    for clean in ("Ng1-f3", "e2-e4", "d2xd3", "Qh4xe1"):
        assert junk_prefix(clean) is None, clean


def test_make_reader_corrections_option(tmp_path, monkeypatch):
    """make_reader --corrections saves pasted corrections as the book's corrections."""
    import make_reader
    from chessbook import selection as selmod
    pasted = tmp_path / "pasted.txt"
    pasted.write_text("```json\n{\"glyphs\": {\"tLl\": \"N\"}, \"moves\": {}}\n```\n", encoding="utf-8")

    def fake_build(*a, **k):
        raise SystemExit(0)

    monkeypatch.setattr(selmod, "BOOKS_DIR", tmp_path / "books")
    monkeypatch.setattr(fixes, "BOOKS_DIR", tmp_path / "books")
    monkeypatch.setattr(make_reader.assemble, "build_book", fake_build)
    pdf = make_book(tmp_path / "little.pdf")
    with pytest.raises(SystemExit):
        make_reader.main([str(pdf), "--corrections", str(pasted)])
    saved = json.loads((tmp_path / "books" / "little" / "corrections.json").read_text(encoding="utf-8"))
    assert saved["glyphs"] == {"tLl": "N"}


def test_reader_data_for_review(garbled, tmp_path):
    tmp, pdf, book = garbled
    rep = reader.build_reader(book, pdf, tmp_path / "reader")
    assert "ch01.html" in rep["files"]
    text = (tmp_path / "reader" / "ch01.html").read_text(encoding="utf-8")
    from test_reader import script_json
    data = script_json(text, "data")
    zq9 = next(n for n in data["nodes"].values() if n["raw"] == "Zq9")
    assert ["Nxd5", "f6d5"] in zq9["legal"] and zq9["before"]
    assert data["symbols"] == {"tLl": 6}
    assert data["unattached"][0]["key"].endswith(":Qh5+")
    assert any(m.get("symbol") == "tLl" for p in data["pages"].values() for m in p["marks"])
    for needle in ('id="reviewbtn"', 'id="revlist"', 'id="fix"', 'id="symmenu"',
                   "chessbook-corrections:", "Corrected by you", "Not a variation",
                   "Save the position", "Remove your correction"):
        assert needle in text, needle
    index = (tmp_path / "reader" / "index.html").read_text(encoding="utf-8")
    assert 'id="copyfix"' in index and "chessbook-corrections:" in index


def test_contents_page_counts_corrections(garbled, tmp_path):
    tmp, pdf, book = garbled
    _, nodes = game_nodes(book)
    fixed = rebuild(tmp, pdf, {"glyphs": {"tLl": "N"}, "moves": {key_of(nodes, "Zq9"): {"san": "Nxd5"}},
                               "diagrams": {"p5-1": {"fen": ENDING_FEN}}})
    reader.build_reader(fixed, pdf, tmp_path / "reader", chapters=set())
    index = (tmp_path / "reader" / "index.html").read_text(encoding="utf-8")
    assert ("The run used your corrections of <span class=\"num\">1</span> move, "
            "<span class=\"num\">1</span> diagram and <span class=\"num\">1</span> piece symbol.") in index


# ------------------------------------------------------------------ moves the text lacks

# the game with Black's fifth move and White's sixth missing from the text: after
# 5.exd5 the score goes on with 6...Kxf7, which no move of Black's reads there
GAPPED = ["1.e4 e5 2.Nf3 Nc6 3.Bc4 Nf6", "4.Ng5 d5 5.exd5", "6...Kxf7 7.Qf3+ Ke6", "8.Nc3"]


@pytest.fixture(scope="module")
def gapped(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("gapped")
    pdf = make_book(tmp / "gapped.pdf", game=GAPPED)
    state = {}
    book = build_book(pdf, output_dir=tmp / "output", books_dir=tmp / "books", state=state)
    return tmp, pdf, book, state


def gap_of(book):
    _, nodes = game_nodes(book)
    return next(n for n in nodes if n.get("gap") and not n["san"])


def test_a_gap_in_the_text_is_a_gap_node(gapped):
    _, _, book, _ = gapped
    _, nodes = game_nodes(book)
    hole = gap_of(book)
    assert hole["status"] == "failed" and hole["missing"] == 2 and hole["fill"] == []
    assert "lacks Black's move 5 and the 1 move after it" in hole["reason"]
    # the key of the gap is the key of the first printed move after it
    after = nodes[nodes.index(hole) + 1]
    assert after["raw"] == "Kxf7" and after["key"] == hole["gap"] and after["status"] == "failed"


def test_filling_a_gap_reads_the_line_on(gapped):
    tmp, pdf, book, _ = gapped
    key = gap_of(book)["gap"]
    fixed = rebuild(tmp, pdf, {"gaps": {key: {"san": ["Nxd5", "Nxf7"]}}})
    _, nodes = game_nodes(fixed)
    assert [n["san"] for n in nodes] == SANS
    assert not any(n.get("gap") and not n["san"] for n in nodes)
    given = [n for n in nodes if n.get("corrected") == "filled"]
    assert [n["san"] for n in given] == ["Nxd5", "Nxf7"] and all(n["gap"] == key for n in given)
    assert all(n["status"] == "ok" for n in nodes)
    assert line_titled(fixed, "Smith - Jones")["status"] == "ok"
    assert fixed["stats"]["corrected"]["gap_moves"] == 2


def test_a_partial_fill_keeps_a_smaller_gap(gapped):
    tmp, pdf, book, _ = gapped
    key = gap_of(book)["gap"]
    fixed = rebuild(tmp, pdf, {"gaps": {key: {"san": ["Nxd5"]}}})
    _, nodes = game_nodes(fixed)
    hole = gap_of(fixed)
    assert hole["gap"] == key and hole["fill"] == ["Nxd5"] and hole["missing"] == 1
    assert "lacks White's move 6," in hole["reason"]
    before = fixed["nodes"][hole["parent"]]
    assert before["san"] == "Nxd5" and before["corrected"] == "filled"
    after = nodes[nodes.index(hole) + 1]
    assert after["raw"] == "Kxf7" and after["status"] == "failed"


def test_a_fill_that_is_not_legal_is_ignored_with_the_reason(gapped):
    tmp, pdf, book, _ = gapped
    key = gap_of(book)["gap"]
    for fill, words in ((["Qh5"], "Qh5, is not a legal move for Black"),
                        (["Nxd5", "Nxf7", "h3"], "You gave 3 moves here, but the text lacks only 2")):
        fixed = rebuild(tmp, pdf, {"gaps": {key: {"san": fill}}})
        hole = gap_of(fixed)
        assert hole["fill"] == [] and hole["missing"] == 2 and words in hole["reason"], hole["reason"]
        assert fixed["stats"]["corrected"]["gap_moves"] == 0


def test_gap_corrections_round_trip(tmp_path):
    data = fixes.parse_corrections_text('{"gaps": {"4:238,54:Kxf7": {"san": ["Nxd5", " Nxf7 "]}}}')
    assert data["gaps"] == {"4:238,54:Kxf7": {"san": ["Nxd5", "Nxf7"]}}
    assert fixes.normalise({"gaps": {"4:238,54:Kxf7": "Nxd5"}})["gaps"]["4:238,54:Kxf7"] == {"san": ["Nxd5"]}
    assert fixes.count(data)["gaps"] == 1
    path = fixes.save(data, tmp_path / "corrections.json")
    assert fixes.normalise(json.loads(path.read_text(encoding="utf-8"))) == data
    for bad in ({"gaps": {"Kxf7": {"san": ["Nxd5"]}}}, {"gaps": {"4:238,54:Kxf7": {"san": []}}},
                {"gaps": {"4:238,54:Kxf7": {"san": [""]}}}):
        with pytest.raises(ValueError):
            fixes.normalise(bad)


def test_a_gap_is_filled_live(gapped):
    """The browser app's worker: live.apply replays the line of the gap at once,
    with the result of a fresh build, and the chapter's patch carries it."""
    import copy
    from chessbook import live
    tmp, pdf, book, state = gapped
    book = copy.deepcopy(book)
    key = gap_of(book)["gap"]
    ch = book["chapters"][1]
    old = reader.chapter_data(book, ch, "")
    hole_id = next(k for k, n in old["nodes"].items() if n.get("gap") and not n["san"])
    assert old["nodes"][hole_id]["fill"] == [] and old["nodes"][hole_id]["missing"] == 2
    assert old["nodes"][hole_id]["legal"] and ["Nxd5", "f6d5"] in old["nodes"][hole_id]["legal"]
    fix = {"gaps": {key: {"san": ["Nxd5"]}}}
    res = live.apply(state, book, fix)
    assert res["lines"] and key in book["corrections"]["gaps"]
    patch, new = live.chapter_patch(book, ch, old)
    assert any(n.get("corrected") == "filled" and n["san"] == "Nxd5" for n in patch["nodes"].values())
    hole = next(n for n in new["nodes"].values() if n.get("gap") and not n["san"])
    assert hole["fill"] == ["Nxd5"] and hole["missing"] == 1
    fresh = rebuild(tmp, pdf, fix)
    _, a = game_nodes(book)
    _, b = game_nodes(fresh)
    assert [(n["san"], n["status"], n.get("corrected")) for n in a] == \
        [(n["san"], n["status"], n.get("corrected")) for n in b]
    # the whole gap: the line reads on
    live.apply(state, book, {"gaps": {key: {"san": ["Nxd5", "Nxf7"]}}})
    _, a = game_nodes(book)
    assert [n["san"] for n in a] == SANS
    assert book["stats"]["corrected"]["gap_moves"] == 2
    live.apply(state, book, {})
    assert gap_of(book)["fill"] == []


# ------------------------------------------------------------------ the Primer

@pytest.mark.skipif(not PDF.exists(), reason="primer.pdf is not in the project folder")
def test_primer_correcting_a_failed_move_decodes_the_moves_after_it(tmp_path):
    """On PDF page 66 the text recognition reads 2.Qa1+ as "'l!Y", which the
    program cannot read, and the note's moves after it stay unread. Once the
    reader gives 2.Qa1+, it reads as that move, and the moves after it
    (Rg1 and Qh8#) decode from there."""
    book = build_book(PDF, output_dir=tmp_path / "out", books_dir=tmp_path / "books")
    nid, node = next((k, n) for k, n in book["nodes"].items()
                     if n["page"] == 66 and n["raw"] == "'l!Y")
    assert node["status"] == "failed" and node["san"] is None
    before = {n.get("key"): n["san"] for n in book["nodes"].values() if n["page"] == 66}
    fixed = build_book(PDF, output_dir=tmp_path / "out", books_dir=tmp_path / "books",
                       corrections={"moves": {node["key"]: {"san": "Qa1+"}}})
    hit = next(n for n in fixed["nodes"].values() if n.get("key") == node["key"])
    assert hit["san"] == "Qa1+" and hit["status"] == "ok" and hit["corrected"] == "move"
    after = [n for n in fixed["nodes"].values() if n["page"] == 66 and n["san"]
             and not before.get(n.get("key"))]
    assert {n["san"] for n in after} >= {"Qa1+", "Rg1", "Qh8#"}, [n["san"] for n in after]
    assert fixed["stats"]["corrected"]["moves"] == 1
    m = fixed["stats"]["moves"]
    b = book["stats"]["moves"]
    decoded = lambda s: s["ok"] + s["guessed"] + s["ambiguous"]  # noqa: E731
    assert decoded(m) >= decoded(b) + 3 and m["failed"] < b["failed"]


def test_a_named_symbol_binds_its_moves_as_a_certain_shape():
    # the reader named "1:'!"; the book's glyph model may know the longer junk "1:'!:"
    # of "1:'!:el", but the named piece wins wherever it is legal
    import chess
    from chessbook.assemble import _Decoder
    from chessbook.movetext import GlyphModel, tokenize
    dec = _Decoder(GlyphModel(), None, {"1:'!": "N"})
    tok = tokenize("1.1:'!:el")[1]
    assert dec.named(tok).shape == ("N", 1.0)
    assert dec.named(tokenize("1.e4")[1]).shape is None
    out = dec.run("4k3/8/8/8/8/8/8/R3K1N1 w - - 0 1", tokenize("1.1:'!:f3"))
    assert [d.san for d in out] == ["Nf3"]


# ------------------------------------------------------------------ variations added on the board

@pytest.fixture(scope="module")
def clean(tmp_path_factory):
    """The little book with a clean game (4.c3 and 5...Na5 are the book's variations)."""
    from test_assemble import make_book as mk
    tmp = tmp_path_factory.mktemp("clean")
    pdf = mk(tmp / "clean.pdf")
    state = {}
    book = build_book(pdf, output_dir=tmp / "output", books_dir=tmp / "books", state=state)
    return tmp, pdf, book, state


def game_tree(book):
    """[(depth, SAN, main, corrected)] of the game, depth first."""
    g = line_titled(book, "Smith - Jones")
    out = []

    def walk(nid, d):
        n = book["nodes"][nid]
        out.append((d, n["san"], n["main"], n.get("corrected")))
        for c in n["children"]:
            walk(c, d + 1)
    walk(g["root"], 0)
    return out


def node_with(book, san, **kw):
    return next(k for k, n in book["nodes"].items() if n["san"] == san
                and all(n.get(a) == b for a, b in kw.items()))


def test_added_variations_round_trip(tmp_path):
    data = {"added": {"4:79,458:Nf3": [{"san": ["d6", " d4 "]}, {"san": "d6 Bc4", "note": "Quiet."},
                                       {"san": ["d6", "d4"]}],
                      "4:48,458:e4": [{"san": ["d4"], "before": True}]}}
    fix = fixes.normalise(data)
    assert fix["added"] == {"4:79,458:Nf3": [{"san": ["d6", "d4"]},
                                             {"san": ["d6", "Bc4"], "note": "Quiet."}],
                            "4:48,458:e4": [{"san": ["d4"], "before": True}]}
    assert fixes.count(fix)["added"] == 2
    path = fixes.save(fix, tmp_path / "corrections.json")
    assert fixes.normalise(json.loads(path.read_text(encoding="utf-8"))) == fix
    assert fixes.parse_corrections_text("Mine:\n```json\n" + json.dumps(data) + "\n```")["added"] == fix["added"]
    for bad in ({"added": {"Nf3": [{"san": ["d6"]}]}}, {"added": {"4:79,458:Nf3": [{"san": []}]}},
                {"added": {"4:79,458:Nf3": [{"san": [""]}]}}):
        with pytest.raises(ValueError):
            fixes.normalise(bad)


def test_the_builder_adds_the_readers_variations(clean):
    tmp, pdf, book, _ = clean
    nf3 = book["nodes"][node_with(book, "Nf3", main=True)]["key"]
    e4 = book["nodes"][node_with(book, "e4", main=True)]["key"]
    fix = {"added": {nf3: [{"san": ["d6", "d4"]}, {"san": ["d6", "Bc4"], "note": "Quiet."}],
                     e4: [{"san": ["d4", "d5"], "before": True}]}}
    fixed = rebuild(tmp, pdf, fix)
    added = [t for t in game_tree(fixed) if t[3] == "added"]
    assert [(t[1], t[2]) for t in added] == [("d6", False), ("d4", False), ("Bc4", False),
                                             ("d4", False), ("d5", False)]
    d6 = fixed["nodes"][node_with(fixed, "d6", corrected="added")]
    # variations that begin alike share their first move
    assert [fixed["nodes"][c]["san"] for c in d6["children"]] == ["d4", "Bc4"]
    assert d6["added"] == nf3 and not d6.get("added_before") and not d6["comment"]
    assert fixed["nodes"][node_with(fixed, "Bc4", corrected="added")]["comment"] == "Quiet."
    assert d6["number"] == 2 and d6["black"]
    d4 = fixed["nodes"][node_with(fixed, "d4", corrected="added", added=e4)]
    assert d4["added_before"] and fixed["nodes"][d4["parent"]]["parent"] is None
    assert fixed["stats"]["corrected"]["added_moves"] == 5
    # the moves the reader added are not moves of the book
    assert fixed["stats"]["moves"] == book["stats"]["moves"]
    assert fixed["stats"]["variation_moves"] == book["stats"]["variation_moves"]
    # the PGN has them as variations
    from chessbook import pgnout
    text = pgnout.chapter_pgn(fixed, 1)[0]
    flat = " ".join(text.split())
    assert "( 2... d6 { Added by the reader. } 3. d4 ( 3. Bc4 { Quiet. } ) )" in flat, text
    assert "( 1. d4 { Added by the reader. } 1... d5 )" in flat, text
    assert pgnout.validate(text, pgnout.chapter_pgn(fixed, 1)[1]) == []
    # the contents page counts them
    from chessbook import reader as rd
    import re
    assert "5 moves you added" in re.sub(r"<[^>]+>", "", rd._corrected_sentence(fixed["stats"]["corrected"]))


def test_an_added_variation_extends_and_its_illegal_tail_is_left_out(clean):
    tmp, pdf, book, _ = clean
    nf3 = book["nodes"][node_with(book, "Nf3", main=True)]["key"]
    fixed = rebuild(tmp, pdf, {"added": {nf3: [{"san": ["d6", "d4", "exd4"]}]}})
    assert [t[1] for t in game_tree(fixed) if t[3] == "added"] == ["d6", "d4", "exd4"]
    fixed = rebuild(tmp, pdf, {"added": {nf3: [{"san": ["d6", "d4", "Qxf7", "exd4"]}]}})
    assert [t[1] for t in game_tree(fixed) if t[3] == "added"] == ["d6", "d4"]
    node = fixed["nodes"][node_with(fixed, "Nf3", main=True)]
    assert "goes on with Qxf7, which is not a legal move for Black" in node["added_stale"]
    fixed = rebuild(tmp, pdf, {"added": {nf3: [{"san": ["Qxf7", "d4"]}]}})
    assert not [t for t in game_tree(fixed) if t[3] == "added"]
    node = fixed["nodes"][node_with(fixed, "Nf3", main=True)]
    assert "The variation you added after 2.Nf3 starts with Qxf7, which is not a legal move " \
        "for Black there, so the program leaves it out." == node["added_stale"]


def test_a_variation_that_repeats_the_books_move_is_left_out(clean):
    tmp, pdf, book, _ = clean
    nf3 = book["nodes"][node_with(book, "Nf3", main=True)]["key"]
    fixed = rebuild(tmp, pdf, {"added": {nf3: [{"san": ["Nc6", "Bb5"]}, {"san": ["Qxf7"]}]}})
    assert not [t for t in game_tree(fixed) if t[3] == "added"]
    stale = fixed["nodes"][node_with(fixed, "Nf3", main=True)]["added_stale"]
    assert "The line plays Nc6 after 2.Nf3 itself" in stale
    assert "starts with Qxf7, which is not a legal move for Black" in stale


def test_correcting_a_main_line_and_a_variation_move_on_the_board(clean):
    """The board's "Correct the main line" and "Correct this variation" store a
    "moves" correction on the printed move, which the line replays from."""
    tmp, pdf, book, _ = clean
    nc3 = book["nodes"][node_with(book, "Nc3", main=True)]["key"]
    c3 = book["nodes"][node_with(book, "c3", main=False)]["key"]
    fixed = rebuild(tmp, pdf, {"moves": {nc3: {"san": "d3"}, c3: {"san": "d3"}}})
    main = fixed["nodes"][node_with(fixed, "d3", main=True)]
    var = fixed["nodes"][node_with(fixed, "d3", main=False)]
    assert main["key"] == nc3 and main["corrected"] == "move"
    assert var["key"] == c3 and var["corrected"] == "move"
    # the variation reads on from the corrected move: 4...Nf6 is legal after 4.d3
    assert [fixed["nodes"][c]["san"] for c in var["children"]] == ["Nf6"]


def test_added_variations_apply_live_as_a_fresh_build(clean):
    import copy
    from chessbook import live
    tmp, pdf, book, state = clean
    book = copy.deepcopy(book)
    ch = book["chapters"][1]
    old = reader.chapter_data(book, ch, "")
    nf3 = book["nodes"][node_with(book, "Nf3", main=True)]["key"]
    fix = {"added": {nf3: [{"san": ["d6"]}]}}
    res = live.apply(state, book, fix)
    g = line_titled(book, "Smith - Jones")
    assert res["lines"] == [g["id"]]
    patch, new = live.chapter_patch(book, ch, old)
    d6 = node_with(book, "d6", corrected="added")
    assert patch["nodes"][d6]["corrected"] == "added" and patch["corrections"]["added"] == fix["added"]
    assert new["nodes"][d6]["added"] == nf3
    # extending the variation: its move keeps its place in the reader
    fix = {"added": {nf3: [{"san": ["d6", "d4"]}]}}
    live.apply(state, book, fix)
    patch, _ = live.chapter_patch(book, ch, new)
    assert patch["renamed"].get(d6, d6) == node_with(book, "d6", corrected="added")
    fresh = rebuild(tmp, pdf, fix)
    assert game_tree(book) == game_tree(fresh)
    assert book["stats"]["corrected"]["added_moves"] == fresh["stats"]["corrected"]["added_moves"] == 2
    live.apply(state, book, {})
    assert not [t for t in game_tree(book) if t[3] == "added"]


# ------------------------------------------------------------------ sections of a page the reader read

# a note that names a move without its number, which the program reads in no line
MISSED = "White can also try Qe4 here."


@pytest.fixture(scope="module")
def missed(tmp_path_factory):
    """The little book whose note after 7...Ke6 names 8.Qe4 without a number: the
    program finds no move there, and the game ends with 8.Nc3."""
    from test_assemble import make_book as mk
    tmp = tmp_path_factory.mktemp("missed")
    pdf = mk(tmp / "missed.pdf", note7=MISSED)
    state = {}
    book = build_book(pdf, output_dir=tmp / "output", books_dir=tmp / "books", state=state)
    return tmp, pdf, book, state


def word_box(pdf, page, word):
    """The box of a printed word, in PDF points, as the text layer gives it."""
    import pymupdf
    with pymupdf.open(pdf) as doc:
        return [round(v, 1) for v in next(w[:4] for w in doc[page - 1].get_text("words") if w[4] == word)]


def grown(box, by=1.5):
    return [round(box[0] - by, 1), round(box[1] - by, 1), round(box[2] + by, 1), round(box[3] + by, 1)]


def marks_of(book, page, nid):
    return [m for m in book["pages"][page - 1]["marks"] if m["node"] == nid]


def test_section_entries_round_trip(tmp_path):
    data = {"added": {"4:232,80:Nc3": [
        {"san": ["Nb4", "Qe4"], "page": "4", "rect": [225.04, 92.46, 380, 105.81], "text": "White has",
         "main": True},
        {"san": ["Qe4"], "page": 4, "rect": [307, 65, 327.2, 81.3], "before": True, "main": True},
        {"san": ["Nb4", "Qe4", "Kd7"], "page": 4, "rect": [300, 60, 330, 80], "first": 2}]}}
    fix = fixes.normalise(data)
    a, b, c = fix["added"]["4:232,80:Nc3"]
    assert a == {"san": ["Nb4", "Qe4"], "page": 4, "rect": [225.0, 92.5, 380.0, 105.8], "text": "White has",
                 "main": True}
    # the keys in the order in which the browser writes them, so that it tells a stored entry from a new one
    assert list(a) == ["san", "page", "rect", "text", "main"]
    # alternatives before a move never continue the main line
    assert b == {"san": ["Qe4"], "before": True, "page": 4, "rect": [307.0, 65.0, 327.2, 81.3]}
    assert c["first"] == 2 and "main" not in c
    assert fixes.count(fix)["added"] == 1
    path = fixes.save(fix, tmp_path / "corrections.json")
    assert fixes.normalise(json.loads(path.read_text(encoding="utf-8"))) == fix
    assert fixes.parse_corrections_text("Mine:\n```json\n" + json.dumps(fix) + "\n```")["added"] == fix["added"]
    # the browser's stored form, read back by the app's worker, is the same
    stored = json.loads(json.dumps({"corrections": fix}))["corrections"]
    assert fixes.normalise(stored) == fix
    for bad in ({"page": 4, "rect": [10, 10, 20]}, {"page": 4, "rect": [30, 10, 20, 20]},
                {"page": 0, "rect": [10, 10, 20, 20]}, {"page": "four", "rect": [10, 10, 20, 20]},
                {"page": True, "rect": [10, 10, 20, 20]}, {"rect": [10, 10, 20, 20]},
                {"page": 4, "rect": [10, 10, 20, 20], "first": 1}):
        with pytest.raises(ValueError):
            fixes.normalise({"added": {"4:232,80:Nc3": [dict({"san": ["Nb4"]}, **bad)]}})


def test_a_section_after_the_last_move_continues_the_main_line(missed):
    tmp, pdf, book, _ = missed
    g = line_titled(book, "Smith - Jones")
    nc3 = book["nodes"][main_line(book, g)[-1]]
    assert nc3["san"] == "Nc3" and not book["unattached"]
    # the section holds no printed move ("White has a strong attack."): its box stands for its moves
    rect = word_box(pdf, 4, "attack.")
    fixed = rebuild(tmp, pdf, {"added": {nc3["key"]: [{"san": ["Nb4", "Qe4"], "page": 4, "rect": rect,
                                                       "main": True}]}})
    g = line_titled(fixed, "Smith - Jones")
    ids = main_line(fixed, g)
    line = [fixed["nodes"][i] for i in ids]
    assert [n["san"] for n in line] == SANS[:-1] + ["Nc3", "Nb4", "Qe4"]
    nb4, qe4 = line[-2:]
    assert all(n["main"] and n["corrected"] == "added" and n["region"] == {"page": 4, "rect": rect}
               for n in (nb4, qe4))
    assert nb4["number"] == 8 and nb4["black"] and qe4["number"] == 9 and not qe4["black"]
    assert g["moves"] == 17 and g["status"] == "ok"
    (m,) = marks_of(fixed, 4, ids[-2])
    assert m["bbox"] == rect and m["corrected"] == "added" and m["status"] == "ok" and not m.get("key")
    assert not marks_of(fixed, 4, ids[-1])
    # the PGN plays them in the game, marked as the reader's
    from chessbook import pgnout
    text, written = pgnout.chapter_pgn(fixed, 1)[:2]
    flat = " ".join(text.split())
    assert "8. Nc3 { White has a strong attack. } 8... Nb4 { Added by the reader from the page. } 9. Qe4 1-0" \
        in flat, text
    assert pgnout.validate(text, written) == []
    # they count as corrections, not as moves the program read
    assert fixed["stats"]["corrected"]["added_moves"] == 2
    assert fixed["stats"]["moves"] == book["stats"]["moves"]


def test_a_section_before_a_move_adds_alternatives_with_a_box_per_move(missed):
    tmp, pdf, book, _ = missed
    g = line_titled(book, "Smith - Jones")
    nc3 = book["nodes"][main_line(book, g)[-1]]
    word = word_box(pdf, 4, "Qe4")
    fixed = rebuild(tmp, pdf, {"added": {nc3["key"]: [{"san": ["Qe4"], "page": 4, "rect": grown(word),
                                                       "text": "Qe4", "before": True, "main": True}]}})
    qid, q = next((k, n) for k, n in fixed["nodes"].items() if n.get("region"))
    assert q["san"] == "Qe4" and not q["main"] and q["added_before"] and q["number"] == 8 and not q["black"]
    parent = fixed["nodes"][q["parent"]]
    assert parent["san"] == "Ke6" and [fixed["nodes"][c]["san"] for c in parent["children"]] == ["Nc3", "Qe4"]
    # the section prints one move: its box is the box of the printed word
    (m,) = marks_of(fixed, 4, qid)
    assert m["bbox"] == word and q["bbox"] == word
    # the page's marks stay in reading order: the box after 7...Ke6 and before 8.Nc3
    order = [x["raw"] for x in fixed["pages"][3]["marks"] if x["line"] == g["id"]]
    assert order.index("Qe4") == order.index("Ke6") + 1
    from chessbook import pgnout
    flat = " ".join(pgnout.chapter_pgn(fixed, 1)[0].split())
    assert "( 8. Qe4 { Added by the reader from the page. } )" in flat


def test_a_section_after_a_move_inside_the_line_is_a_variation(missed):
    tmp, pdf, book, _ = missed
    nf3 = book["nodes"][node_with(book, "Nf3", main=True)]["key"]
    fixed = rebuild(tmp, pdf, {"added": {nf3: [{"san": ["d6", "d4"], "page": 4, "rect": [40, 400, 200, 420],
                                                "main": True}]}})
    d6 = fixed["nodes"][node_with(fixed, "d6", corrected="added")]
    assert not d6["main"] and d6["region"]["page"] == 4
    assert fixed["nodes"][d6["parent"]]["san"] == "Nf3"
    assert [fixed["nodes"][c]["san"] for c in d6["children"]] == ["d4"]
    g = line_titled(fixed, "Smith - Jones")
    assert [fixed["nodes"][i]["san"] for i in main_line(fixed, g)] == SANS[:-1] + ["Nc3"]


def test_a_move_of_a_section_that_is_not_legal_is_left_out_with_the_reason(missed):
    tmp, pdf, book, _ = missed
    g = line_titled(book, "Smith - Jones")
    nc3_id = main_line(book, g)[-1]
    key = book["nodes"][nc3_id]["key"]
    sect = {"page": 4, "rect": [300, 60, 330, 80]}
    # a move of the wrong side: it is Black's move after 8.Nc3
    fixed = rebuild(tmp, pdf, {"added": {key: [dict(sect, san=["Qe4"], main=True)]}})
    assert not any(n.get("region") for n in fixed["nodes"].values())
    assert fixed["nodes"][nc3_id]["added_stale"] == (
        "The moves you read on the page after 8.Nc3 start with Qe4, which is not a legal move for Black "
        "there, so the program leaves them out.")
    # a later move: the moves before it are played
    fixed = rebuild(tmp, pdf, {"added": {key: [dict(sect, san=["Nb4", "Zz9"], main=True)]}})
    assert [n["san"] for n in fixed["nodes"].values() if n.get("region")] == ["Nb4"]
    assert "go on with Zz9, which is not a move in standard notation, so the program leaves out the " \
        "moves from it on." in fixed["nodes"][nc3_id]["added_stale"]
    assert len([m for p in fixed["pages"] for m in p["marks"] if m.get("corrected") == "added"]) == 1


def test_a_printed_piece_move_read_as_a_pawn_move_is_unsure(missed):
    """region.read(): "Qe4" printed after 8.Nc3, where it is Black's move, reads
    only as the pawn move 8...e4 by dropping the queen the text prints; that
    reading is offered as unsure. From the position before 8.Nc3, where it is
    White's move, the same text reads as 8.Qe4 without doubt."""
    from chessbook import region
    from chessbook.assemble import _Decoder
    from chessbook.movetext import GlyphModel
    tmp, pdf, book, _ = missed
    g = line_titled(book, "Smith - Jones")
    nc3 = book["nodes"][main_line(book, g)[-1]]
    ke6 = book["nodes"][nc3["parent"]]
    dec = _Decoder(GlyphModel(seed=True), book.get("letters"))
    after = region.read(dec, nc3["fen"], "try Qe4 here.")
    assert after and all(c["unsure"] >= 1 for c in after), after
    assert region.read(dec, ke6["fen"], "try Qe4 here.")[0] == {"san": ["Qe4"], "cost": 0.0, "unsure": 0}
    # a clean reading still counts as sure
    assert region.read(dec, nc3["fen"], "Nb4")[0]["unsure"] == 0


def test_sections_survive_a_rebuild_and_apply_live(missed):
    """The corrections file keeps a section, and the browser app's worker
    applies it to the assembled book with the result of a fresh build;
    taking the correction away takes its moves and boxes away."""
    import copy
    from chessbook import live
    tmp, pdf, book, state = missed
    g = line_titled(book, "Smith - Jones")
    nc3 = book["nodes"][main_line(book, g)[-1]]
    fix = {"added": {nc3["key"]: [{"san": ["Nb4"], "page": 4, "rect": grown(word_box(pdf, 4, "attack.")),
                                   "main": True},
                                  {"san": ["Qe4"], "page": 4, "rect": grown(word_box(pdf, 4, "Qe4")),
                                   "before": True}]}}
    path = fixes.corrections_path(pdf, tmp / "books")
    fixes.save(fix, path)
    try:
        saved = build_book(pdf, output_dir=tmp / "output", books_dir=tmp / "books")
    finally:
        path.unlink()
    fresh = rebuild(tmp, pdf, fix)
    assert game_tree(saved) == game_tree(fresh)
    # (depth first: 8.Nc3 and the move after it, then the alternative to 8.Nc3)
    assert [t[1] for t in game_tree(fresh) if t[3] == "added"] == ["Nb4", "Qe4"]

    def page_marks(b):
        return [(m["raw"], m["bbox"], m.get("corrected")) for m in b["pages"][3]["marks"]]
    assert page_marks(saved) == page_marks(fresh)
    # live, in the app's worker
    book = copy.deepcopy(book)
    ch = book["chapters"][1]
    old = reader.chapter_data(book, ch, "")
    res = live.apply(state, book, fix)
    assert 4 in res["pages"]
    assert game_tree(book) == game_tree(fresh) and page_marks(book) == page_marks(fresh)
    assert line_titled(book, "Smith - Jones")["moves"] == 16
    patch, new = live.chapter_patch(book, ch, old)
    nb4 = next(k for k, n in new["nodes"].items() if n["san"] == "Nb4")
    assert patch["nodes"][nb4]["region"]["page"] == 4 and patch["nodes"][nb4]["main"]
    assert any(m["node"] == nb4 for m in patch["pages"]["4"]["marks"])
    # removed: the moves and their boxes go
    live.apply(state, book, {})
    assert not [t for t in game_tree(book) if t[3] == "added"]
    assert not any(m.get("corrected") == "added" for m in book["pages"][3]["marks"])
    assert line_titled(book, "Smith - Jones")["moves"] == 15


# ------------------------------------------------------------------ the reader's own line from a diagram

# the lone diagram on page 9 (make_book lone): no line starts from it or reaches it, its caption gives no
# side to move, and board reading reads it as this position
LONE_FEN = "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1"
LONE_FENS = {"p5-1": "6k1/P4pp1/7p/8/8/8/5PPP/3R2K1 w - - 0 1", "p9-1": LONE_FEN}


@pytest.fixture(scope="module")
def lone(tmp_path_factory):
    """The little book with a lone diagram on page 9 (Diagram 3), read as LONE_FEN."""
    from test_assemble import make_book as mk
    tmp = tmp_path_factory.mktemp("lone")
    pdf = mk(tmp / "lone.pdf", lone="3")
    state = {}
    book = build_book(pdf, output_dir=tmp / "output", books_dir=tmp / "books", state=state,
                      diagram_fens=LONE_FENS)
    return tmp, pdf, book, state


def rebuild_lone(tmp, pdf, fix, fens=LONE_FENS, readings=None):
    return build_book(pdf, output_dir=tmp / "output", books_dir=tmp / "books", corrections=fix,
                      diagram_fens=fens, readings=readings)


def own_tree(book, did="p9-1"):
    """[(depth, SAN, main)] of the reader's own line from diagram did, depth first."""
    L = next(x for x in book["lines"] if x["id"] == "own-" + did)
    out = []

    def walk(nid, d):
        n = book["nodes"][nid]
        out.append((d, n["san"], n["main"]))
        for c in n["children"]:
            walk(c, d + 1)
    walk(L["root"], 0)
    return out


def diagram_of(book, did):
    return next(d for pg in book["pages"] for d in pg["diagrams"] if d["id"] == did)


def test_own_lines_round_trip(tmp_path):
    data = {"own": {"p9-1": {"lines": [["h3", " h6 "], "h3 g6", ["h3", "h6"]], "turn": "w"},
                    "p6-2": {"turn": "b"}, "p6-1": {}}}
    fix = fixes.normalise(data)
    # the side first, then the variations, each once; an entry that holds neither is none
    assert fix["own"] == {"p9-1": {"turn": "w", "lines": [["h3", "h6"], ["h3", "g6"]]},
                          "p6-2": {"turn": "b"}}
    assert list(fix["own"]["p9-1"]) == ["turn", "lines"]
    assert fixes.count(fix)["own"] == 2
    path = fixes.save(fix, tmp_path / "corrections.json")
    assert fixes.normalise(json.loads(path.read_text(encoding="utf-8"))) == fix
    assert fixes.parse_corrections_text("Mine:\n```json\n" + json.dumps({"own": data["own"]}) + "\n```")["own"] == \
        fix["own"]
    for bad in ({"own": {"page nine": {"lines": [["h3"]]}}}, {"own": {"p9-1": {"turn": "white"}}},
                {"own": {"p9-1": {"lines": [[]]}}}, {"own": {"p9-1": {"lines": [["h3", ""]]}}},
                {"own": {"p9-1": "h3"}}):
        with pytest.raises(ValueError):
            fixes.normalise(bad)


def test_the_lone_diagram_starts_no_line(lone):
    _, _, book, _ = lone
    d = diagram_of(book, "p9-1")
    assert d["fen"] == LONE_FEN and d["lines"] == [] and d["after_node"] is None and not d.get("side")
    assert not any(L.get("own") for L in book["lines"])


def test_the_builder_plays_the_readers_own_line_from_a_diagram(lone):
    tmp, pdf, book, _ = lone
    fix = {"own": {"p9-1": {"turn": "w", "lines": [["h3", "h6", "Ra8+"], ["h3", "g6"], ["Kf1"]]}}}
    fixed = rebuild_lone(tmp, pdf, fix)
    L = next(x for x in fixed["lines"] if x.get("own"))
    assert L["id"] == "own-p9-1" and L["title"] == "Your line from Diagram 3" and L["diagram"] == "p9-1"
    assert L["page"] == L["end_page"] == 9 and L["chapter"] == 1 and L["status"] == "ok"
    assert L["start_fen"] == "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1" and L["moves"] == 3 and not L["start_note"]
    # the first variation is the main line; those that begin alike share their first moves
    assert own_tree(fixed) == [(0, None, True), (1, "h3", True), (2, "h6", True), (3, "Ra8+", True),
                               (2, "g6", False), (1, "Kf1", False)]
    # the ids the reader's page builds them with (review_js ownBuild): the line's, and for each move a
    # hash of the moves that lead to it, so that a move keeps its id when the reader adds others
    assert fixed["nodes"]["own-p9-1.1"]["parent"] is None
    for path in (["h3"], ["h3", "h6"], ["h3", "h6", "Ra8+"], ["h3", "g6"], ["Kf1"]):
        assert fixed["nodes"][own_node_id("own-p9-1", path)]["san"] == path[-1], path
    assert own_node_id("own-p9-1", ["h3", "h6", "Ra8+"]) == own_node_id("own-p9-1", ["h3", "h6", "Ra8"])
    assert own_node_id("own-p9-1", ["h3", "g6"]) != own_node_id("own-p9-1", ["h3", "h6"])
    assert own_node_id("own-p9-1", ["h3"]) == "own-p9-1.m13gpht8"     # (the same in review_js ownNodeId)
    for nid, n in fixed["nodes"].items():
        if n["line"] == "own-p9-1" and n["parent"] is not None:
            assert n["corrected"] == "added" and n["added"] == "p9-1" and n["page"] == 9 and not n.get("key")
    h6 = fixed["nodes"][own_node_id("own-p9-1", ["h3", "h6"])]
    assert h6["number"] == 1 and h6["black"] and h6["fen"].startswith("6k1/5pp1/7p/")
    # the diagram names its line; no mark of a page changes
    assert diagram_of(fixed, "p9-1")["lines"] == ["own-p9-1"]
    assert [pg["marks"] for pg in fixed["pages"]] == [pg["marks"] for pg in book["pages"]]
    # the line is the reader's: the book's counts stay, the moves count as moves the reader added
    for k in ("lines", "games", "fragments", "variations", "variation_moves", "moves", "line_status"):
        assert fixed["stats"][k] == book["stats"][k], k
    assert fixed["stats"]["corrected"]["added_moves"] == 5
    # a puzzle stays a puzzle
    assert fixed["puzzles"]["items"] == book["puzzles"]["items"]
    assert any(it["diagram"] == "p9-1" for it in fixed["puzzles"]["items"])
    # the PGN holds it as a game from the diagram's position
    from chessbook import pgnout
    text, written, _ = pgnout.chapter_pgn(fixed, 1)
    game = text[text.index('[Event "Your line from Diagram 3"]'):]
    game = " ".join(game[:game.index("\n\n[") if "\n\n[" in game else len(game)].split())
    assert '[FEN "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1"]' in game and '[Diagram "p9-1"]' in game
    assert "1. h3 { Added by the reader. } ( 1. Kf1 { Added by the reader. } ) 1... h6 ( 1... g6 ) 2. Ra8+ *" \
        in game, game
    assert pgnout.validate(text, written) == []
    # the reader of the chapter carries it, marked as the reader's own
    data = reader.chapter_data(fixed, fixed["chapters"][1], "")
    assert data["lines"]["own-p9-1"]["own"] is True and "own-p9-1" in data["lineOrder"]
    assert not any(x.get("own") for k, x in data["lines"].items() if k != "own-p9-1")


def test_an_own_line_takes_its_side_and_leaves_out_moves_that_are_not_legal(lone):
    tmp, pdf, _, _ = lone
    # Black to move, as the reader chose
    fixed = rebuild_lone(tmp, pdf, {"own": {"p9-1": {"turn": "b", "lines": [["Kf8", "Ra8+", "Ke7"]]}}})
    assert own_tree(fixed) == [(0, None, True), (1, "Kf8", True), (2, "Ra8+", True), (3, "Ke7", True)]
    first = fixed["nodes"][own_node_id("own-p9-1", ["Kf8"])]
    assert first["number"] == 1 and first["black"]
    # without a side the reader chose, the caption's or the board's marker gives it
    reading = {"fen": LONE_FEN.replace(" w ", " b "), "turn": "b", "turn_from": "marker", "doubtful": []}
    fixed = rebuild_lone(tmp, pdf, {"own": {"p9-1": {"lines": [["Kf8"]]}}},
                         fens=dict(LONE_FENS, **{"p9-1": LONE_FEN}), readings={"p9-1": reading})
    assert own_tree(fixed)[1][1] == "Kf8"
    # a move that is not legal ends its variation, and the line says why
    fixed = rebuild_lone(tmp, pdf, {"own": {"p9-1": {"turn": "w", "lines": [["h3", "Qh5", "h6"], ["Kf8"]]}}})
    assert own_tree(fixed) == [(0, None, True), (1, "h3", True)]
    note = next(x for x in fixed["lines"] if x.get("own"))["start_note"]
    assert note == ("Your line from Diagram 3 on page 9 goes on with Qh5, which is not a legal move for Black "
                    "there, so the program leaves out the moves from it on. A variation of your line from "
                    "Diagram 3 on page 9 starts with Kf8, which is not a legal move for White there, so the "
                    "program leaves it out."), note
    # a side chosen before the first move is kept, and makes no line
    fixed = rebuild_lone(tmp, pdf, {"own": {"p9-1": {"turn": "b"}}})
    assert fixed["corrections"]["own"] == {"p9-1": {"turn": "b"}}
    assert not any(L.get("own") for L in fixed["lines"]) and diagram_of(fixed, "p9-1")["lines"] == []


def test_an_own_line_never_starts_with_the_other_king_in_check(lone):
    tmp, pdf, _, _ = lone
    # the white rook on g1 checks the black king on g8: White cannot be to move
    check = "6k1/5p1p/8/8/8/8/5P1P/6RK w - - 0 1"
    fens = dict(LONE_FENS, **{"p9-1": check})
    # the side the reader chose is not possible: the only side that is plays, and a king is never taken
    fixed = rebuild_lone(tmp, pdf, {"own": {"p9-1": {"turn": "w", "lines": [["Rxg8"], ["Kf8"]]}}}, fens=fens)
    L = next(x for x in fixed["lines"] if x.get("own"))
    assert L["start_fen"] == "6k1/5p1p/8/8/8/8/5P1P/6RK b - - 0 1"
    assert own_tree(fixed) == [(0, None, True), (1, "Kf8", True)]
    assert "starts with Rxg8, which is not a legal move for Black there" in L["start_note"]
    # with no side chosen, the only side that is possible
    fixed = rebuild_lone(tmp, pdf, {"own": {"p9-1": {"lines": [["Kh8"]]}}}, fens=fens)
    assert own_tree(fixed) == [(0, None, True), (1, "Kh8", True)]
    # the side the book prints is not possible: the position cannot occur, and no line starts from it
    reading = {"fen": check, "turn": "w", "turn_from": "caption", "doubtful": []}
    fixed = rebuild_lone(tmp, pdf, {"own": {"p9-1": {"lines": [["Kf8"]]}}}, fens=fens, readings={"p9-1": reading})
    assert not any(L.get("own") for L in fixed["lines"])
    # both kings in check: no side can be to move
    both = "6k1/5p1r/8/8/8/8/5P2/6RK w - - 0 1"
    fixed = rebuild_lone(tmp, pdf, {"own": {"p9-1": {"turn": "b", "lines": [["Kf8"]]}}},
                         fens=dict(LONE_FENS, **{"p9-1": both}))
    assert not any(L.get("own") for L in fixed["lines"])


def test_an_own_line_needs_a_position_the_reader_may_set_up(lone):
    tmp, pdf, _, _ = lone
    kingless = {"fen": "6k1/5ppp/8/8/8/8/5PPP/R7 w - - 0 1", "doubtful": ["g1"], "turn": "w",
                "turn_from": None}
    fens = {"p5-1": LONE_FENS["p5-1"]}
    own = {"p9-1": {"turn": "w", "lines": [["h4"]]}}
    fixed = rebuild_lone(tmp, pdf, {"own": own}, fens=fens, readings={"p9-1": kingless})
    d = diagram_of(fixed, "p9-1")
    assert d["status"] == "unread" and d["fen"] is None and d["reading"]["fen"] == kingless["fen"]
    # no position, no line: the moves wait in the corrections
    assert not any(L.get("own") for L in fixed["lines"]) and fixed["corrections"]["own"] == own
    # the reader sets the position up: the line plays from it
    given = "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1"
    fixed = rebuild_lone(tmp, pdf, {"own": own, "diagrams": {"p9-1": {"fen": given}}}, fens=fens,
                         readings={"p9-1": kingless})
    assert own_tree(fixed) == [(0, None, True), (1, "h4", True)]
    assert diagram_of(fixed, "p9-1")["status"] == "corrected"
    # the side the reader gave with the position, when the line names none
    fixed = rebuild_lone(tmp, pdf, {"own": {"p9-1": {"lines": [["Kf8"]]}},
                                    "diagrams": {"p9-1": {"fen": given.replace(" w ", " b ")}}},
                         fens=fens, readings={"p9-1": kingless})
    assert own_tree(fixed)[1][1] == "Kf8"


def test_own_lines_apply_live_as_a_fresh_build(lone):
    import copy
    from chessbook import live
    tmp, pdf, book, state = lone
    book = copy.deepcopy(book)
    ch = book["chapters"][1]
    old = reader.chapter_data(book, ch, "")
    fix = {"own": {"p9-1": {"turn": "w", "lines": [["h3"]]}}}
    res = live.apply(state, book, fix)
    assert res["lines"] == ["own-p9-1"] and res["removed"] == []
    patch, new = live.chapter_patch(book, ch, old)
    assert patch["lines"]["own-p9-1"]["own"] and patch["corrections"]["own"] == fix["own"]
    h3 = own_node_id("own-p9-1", ["h3"])
    assert patch["nodes"][h3]["san"] == "h3" and patch["nodes"][h3]["added"] == "p9-1"
    assert patch["pages"]["9"]["diagrams"][0]["lines"] == ["own-p9-1"]
    assert "Your line from Diagram 3" in patch["pgn"]
    # longer, with a variation: the moves keep their ids
    fix = {"own": {"p9-1": {"turn": "w", "lines": [["h3", "h6", "Ra8+"], ["h3", "g6"]]}}}
    live.apply(state, book, fix)
    patch, new = live.chapter_patch(book, ch, new)
    assert not patch["removed"] and new["nodes"][h3]["san"] == "h3"
    fresh = rebuild_lone(tmp, pdf, fix)
    assert own_tree(book) == own_tree(fresh)
    mine = {k: v for k, v in book["nodes"].items() if v["line"] == "own-p9-1"}
    assert mine == {k: v for k, v in fresh["nodes"].items() if v["line"] == "own-p9-1"}
    timing = ("seconds", "pass_seconds")
    assert {k: v for k, v in book["stats"].items() if k not in timing} == \
        {k: v for k, v in fresh["stats"].items() if k not in timing}
    # a correction of the diagram's position replays the line from it
    live.apply(state, book, dict(fix, diagrams={"p9-1": {"fen": "6k1/5ppp/8/8/8/7P/5PP1/R5K1 w - - 0 1"}}))
    assert own_tree(book) == [(0, None, True)]
    assert "starts with h3, which is not a legal move for White" in \
        next(x for x in book["lines"] if x.get("own"))["start_note"]
    # removed: the line goes
    live.apply(state, book, {})
    patch, _ = live.chapter_patch(book, ch, new)
    assert "own-p9-1" not in patch["lines"] and h3 in patch["removed"]
    assert diagram_of(book, "p9-1")["lines"] == []
    assert book["stats"]["corrected"]["added_moves"] == 0
