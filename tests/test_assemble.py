"""Tests for chessbook.assemble and chessbook.pgnout.

A small book generated here (two columns, Times-Roman notes, Times-Bold main
lines, English or German piece letters) checks the assembly rules exactly;
the Primer checks the same rules on a real OCR'd book. Primer-specific facts
belong here and nowhere in the library code.
"""
import io
import json
import sys
from pathlib import Path

import chess
import chess.pgn
import pymupdf
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from chessbook import pdftext as pt  # noqa: E402
from chessbook import pgnout  # noqa: E402
from chessbook.assemble import WAIT_REASON, build_book, display_title, parse_game_header  # noqa: E402

PDF = ROOT / "primer.pdf"

# ------------------------------------------------------------------ a generated book

PROSE = ("The position shows a typical idea that every player should know well. White has "
         "developed quickly and looks for a way to open lines against the black king, while "
         "Black hopes to finish his development in time. Such positions arise often in "
         "practice and deserve careful study by every beginner who wants to improve.").split()
W, H = 420, 600
COLS = (40, 225)
COL_W = 158
GAME_EN = ["1.e4 e5 2.Nf3 Nc6 3.Bc4 Nf6", "4.Ng5 d5 5.exd5 Nxd5", "6.Nxf7 Kxf7 7.Qf3+ Ke6",
           "8.Nc3"]
GAME_DE = ["1.e4 e5 2.Sf3 Sc6 3.Lc4 Sf6", "4.Sg5 d5 5.exd5 Sxd5", "6.Sxf7 Kxf7 7.Df3+ Ke6",
           "8.Sc3"]
MAIN_SAN = ["e4", "e5", "Nf3", "Nc6", "Bc4", "Nf6", "Ng5", "d5", "exd5", "Nxd5", "Nxf7", "Kxf7",
            "Qf3+", "Ke6", "Nc3"]
ENDING_FEN = "6k1/5pp1/7p/8/8/8/5PPP/3R2K1 w - - 0 1"
OCR_PRODUCER = "Adobe Acrobat 9.0 Paper Capture Plug-in with ClearScan"


class _Writer:
    def __init__(self):
        self.doc = pymupdf.open()
        self.word = 0
        self.folio = 1
        self.board = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.IRect(0, 0, 64, 64), False)
        self.board.clear_with(255)
        for r in range(8):
            for c in range(8):
                if (r + c) % 2:
                    self.board.set_rect(pymupdf.IRect(c * 8, r * 8, c * 8 + 8, r * 8 + 8), (110,))

    def page(self, head=True):
        if self.doc.page_count:
            self.foot()
        self.pg = self.doc.new_page(width=W, height=H)
        if head:
            self.pg.insert_text((40, 30), "Chapter 1 - First Steps", fontname="tiro", fontsize=9)
        self.col(0)

    def foot(self):
        self.pg.insert_text((W / 2 - 4, H - 22), str(self.folio), fontname="tiro", fontsize=9)
        self.folio += 1

    def col(self, i):
        self.x0, self.y = COLS[i], 64

    def line(self, text, bold=False, size=10, indent=0, x=None):
        self.pg.insert_text((x if x is not None else self.x0 + indent, self.y), text,
                            fontname="tibo" if bold else "tiro", fontsize=size)
        self.y += 13

    def mixed(self, parts, indent=0):
        x = self.x0 + indent
        for text, bold in parts:
            # (bold may name a font of its own: "helv" for a number set apart)
            font = bold if isinstance(bold, str) else "tibo" if bold else "tiro"
            self.pg.insert_text((x, self.y), text, fontname=font, fontsize=10)
            x += pymupdf.get_text_length(text, font, 10)
        self.y += 13

    def number_apart(self, number, rest):
        """A move number and the rest of its printed line ("5." / ". . . Nxd5")
        that the text layer holds as two lines: OCR set the dots in a font of
        their own, under the number's trailing space (primer p271 "41. ••
        gg8"). The rest is written first, so that the number, written after
        it and to its left, starts a line of its own."""
        x = self.x0 + pymupdf.get_text_length(number + " ", "tibo", 10) - 2
        self.pg.insert_text((x, self.y), "\u2022 \u2022 ", fontname="helv", fontsize=4)
        x += pymupdf.get_text_length("\u2022 \u2022 ", "helv", 4)
        self.pg.insert_text((x, self.y), rest, fontname="tibo", fontsize=10)
        self.pg.insert_text((self.x0, self.y), number + " ", fontname="tibo", fontsize=10)
        self.y += 13

    def prose(self, n=None, until=None):
        k = 0
        while (n is None or k < n) and (until is None or self.y < until):
            words = []
            while True:
                w = PROSE[self.word % len(PROSE)]
                if pymupdf.get_text_length(" ".join(words + [w]), "tiro", 10) > COL_W:
                    break
                words.append(w)
                self.word += 1
            self.line(" ".join(words))
            k += 1

    def picture(self, label, caption="White to move"):
        cx = self.x0 + COL_W / 2
        self.line(label, x=cx - 5)
        rect = pymupdf.Rect(cx - 60, self.y - 6, cx + 60, self.y + 114)
        self.pg.insert_image(rect, pixmap=self.board)
        for k, f in enumerate("abcdefgh"):
            self.pg.insert_text((rect.x0 + 6 + 15 * k, rect.y1 + 9), f, fontname="helv", fontsize=7)
        for k in range(8):
            self.pg.insert_text((rect.x0 - 7, rect.y0 + 10 + 15 * k), str(8 - k), fontname="helv",
                                fontsize=7)
        self.y = rect.y1 + 24
        self.line(caption, x=cx - pymupdf.get_text_length(caption, "tiro", 10) / 2)
        self.y += 6

    def save(self, path):
        self.foot()
        self.doc.save(path)


def make_book(path, game=GAME_EN, note7="The king has to walk into the open.", second=False,
              ocr=False, tail=(), note5="Safer is 5...Na5 6.Bb5+ c6", box=False, lone=None):
    """The little test book: one chapter, or with second a second chapter
    after it (pages 10 and 11) that holds another game. Set in type, its text
    is exact (pdftext.exact_text); with ocr, its producer is an OCR program,
    for a game printed as OCR's junk (test_corrections.GARBLED). tail: lines
    (text, bold) printed right after the result of the first game. A line of
    the game or note5 may be a list of (text, bold) parts, for a line set in
    both fonts. note7 may be a list of lines. box: a shaded box across the
    column (a picture, as a scan prints a question's background) right under
    the last line of the game's moves. lone: the label of a diagram printed
    in the second column of page 9, which no line starts from or reaches and
    whose caption gives no side to move."""
    w = _Writer()

    def put(text, bold, indent=0):
        if isinstance(text, str):
            w.line(text, bold=bold, indent=indent)
        elif isinstance(text, tuple):
            w.number_apart(*text)
        else:
            w.mixed(text, indent)

    w.page(head=False)
    w.pg.insert_text((80, 120), "A Little Chess Book", fontname="tiro", fontsize=26)
    w.page(head=False)
    w.pg.insert_text((40, 60), "Contents", fontname="tiro", fontsize=20)
    w.pg.insert_text((40, 90), "Chapter 1 First Steps 3", fontname="tiro", fontsize=10)
    if second:
        w.pg.insert_text((40, 105), "Chapter 2 Further Steps 10", fontname="tiro", fontsize=10)
    # page 3: chapter title
    w.page(head=False)
    w.pg.insert_text((40, 80), "Chapter 1", fontname="tiro", fontsize=24)
    w.pg.insert_text((40, 112), "First Steps", fontname="tiro", fontsize=18)
    w.y = 150
    w.prose(until=H - 60)
    w.col(1)
    w.y = 150
    w.prose(until=H - 60)
    # page 4: a game across both columns
    w.page()
    w.prose(until=H - 60 - 8 * 13)
    w.line("SHORT GAMES", bold=True, size=11, x=COLS[0] + 40)
    w.mixed([("Smith - Jones, ", True), ("London 1901", False)])
    put(game[0], True)
    w.line("Better is 3...Bc5 4.c3 Nf6 with a", indent=8)
    w.line("quiet game.")
    put(game[1], True)
    put(note5, False, indent=8)
    w.line("7.dxc6 bxc6.")
    w.col(1)
    put(game[2], True)
    for text in [note7] if isinstance(note7, str) else note7:
        w.line(text, indent=8)
    put(game[3], True)
    if box:
        rect = pymupdf.Rect(w.x0, w.y - 4, w.x0 + COL_W, w.y + 36)
        w.pg.insert_image(rect, pixmap=pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.IRect(0, 0, 64, 16),
                                                      False))
        w.y += 50
    w.line("White has a strong attack.", indent=8)
    w.line("1-0", bold=True)
    for text, bold in tail:
        w.line(text, bold=bold, indent=0 if bold else 8)
    w.prose(until=H - 60)
    # page 5: a position from a diagram
    w.page()
    w.picture("12")
    w.line("White wins a pawn by force.", indent=8)
    w.line("1.Rd8+ Kh7 2.Rd7 Kg8", bold=True)
    w.line("Or 2.Rd3 Kg6 3.h4 with a slow win.", indent=8)
    w.prose(until=H - 60)
    w.col(1)
    w.prose(until=H - 60)
    # page 6: exercises
    w.page()
    w.line("EXERCISES", bold=True, size=11, x=COLS[0] + 40)
    w.picture("1")
    w.prose(until=H - 60)
    w.col(1)
    w.picture("2")
    w.prose(until=H - 60)
    # page 7: solutions
    w.page()
    w.line("SOLUTIONS", bold=True, size=11, x=COLS[0] + 40)
    w.line("1. 1.Rd8+ Kh7 2.Rd7", bold=True)
    w.line("2. White wins with 1.Nf6+.")
    w.prose(until=H - 60)
    w.col(1)
    w.prose(until=H - 60)
    # pages 8-9: more text, so that the statistics have enough to learn from
    for k in range(2):
        w.page()
        w.prose(n=10)
        w.line("1.d4 d5 2.c4 e6 3.Nc3 Nf6", bold=True)
        w.prose(until=H - 60)
        w.col(1)
        if lone and k:
            w.picture(lone, caption="A position to study")
        w.prose(until=H - 60)
    if second:
        w.page(head=False)
        w.pg.insert_text((40, 80), "Chapter 2", fontname="tiro", fontsize=24)
        w.pg.insert_text((40, 112), "Further Steps", fontname="tiro", fontsize=18)
        w.y = 150
        w.prose(until=H - 60)
        w.col(1)
        w.y = 150
        w.prose(until=H - 60)
        w.page()
        w.prose(n=6)
        w.mixed([("Brown - Green, ", True), ("Paris 1902", False)])
        w.line("1.e4 e5 2.Nf3 Nc6 3.Bb5 a6 4.Ba4 Nf6", bold=True)
        w.line("The main line of the Spanish game.", indent=8)
        w.line("5.O-O Be7 6.Re1 b5 7.Bb3 d6 8.c3 O-O", bold=True)
        w.line("Both sides have completed their development.", indent=8)
        w.line("9.h3 Na5 10.Bc2 c5 11.d4 Qc7 1/2-1/2", bold=True)
        w.prose(until=H - 60)
        w.col(1)
        w.prose(until=H - 60)
    if ocr:
        w.doc.set_metadata({"producer": OCR_PRODUCER})
    w.save(path)
    return path


@pytest.fixture(scope="module")
def little(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("little")
    pdf = make_book(tmp / "little.pdf")
    book = build_book(pdf, output_dir=tmp / "output", books_dir=tmp / "books")
    return tmp, pdf, book


def main_line(book, line):
    out, nid = [], line["root"]
    while book["nodes"][nid]["children"]:
        nid = book["nodes"][nid]["children"][0]
        out.append(nid)
    return out


def sans(book, ids):
    return [book["nodes"][i]["san"] for i in ids]


def line_titled(book, start):
    hits = [x for x in book["lines"] if x["title"].startswith(start)]
    assert hits, f"no line titled {start!r}: {[x['title'] for x in book['lines']]}"
    return hits[0]


def test_book_json_written(little):
    tmp, pdf, book = little
    path = tmp / "output" / "little" / "book.json"
    assert path.exists()
    assert json.loads(path.read_text(encoding="utf-8"))["page_count"] == book["page_count"] == 9
    for key in ("title", "pages", "chapters", "lines", "nodes", "unattached", "waiting", "stats"):
        assert key in book
    assert [c["label"] for c in book["chapters"]] == ["Front matter", "Chapter 1"]
    page = book["pages"][4]
    assert set(page) >= {"page", "width", "height", "chapter", "selected", "diagrams", "marks"}
    assert page["diagrams"][0] == {**page["diagrams"][0], "id": "p5-1", "label": "12",
                                   "fen": None, "status": "unread"}


def test_game_across_columns(little):
    _, _, book = little
    g = line_titled(book, "Smith - Jones")
    assert (g["kind"], g["status"], g["result"]) == ("game", "ok", "1-0")
    assert g["header"]["white"] == "Smith" and g["header"]["black"] == "Jones"
    assert g["header"]["site"] == "London" and g["header"]["year"] == "1901"
    ids = main_line(book, g)
    assert sans(book, ids) == MAIN_SAN
    nodes = book["nodes"]
    board = chess.Board()
    for i in ids:
        board.push_san(nodes[i]["san"])
        assert nodes[i]["fen"] == board.fen()
        assert nodes[i]["main"] and nodes[i]["status"] == "ok"
    # the main line continues from the left column into the right one
    nf6, nxf7 = nodes[ids[5]], nodes[ids[10]]
    assert nf6["page"] == nxf7["page"] == 4
    assert nf6["bbox"][2] < 210 < nxf7["bbox"][0]


def test_variations_and_comments(little):
    _, _, book = little
    g = line_titled(book, "Smith - Jones")
    nodes = book["nodes"]
    ids = main_line(book, g)
    # 3...Bc5 4.c3 Nf6 is an alternative to 3...Nf6
    parent = nodes[nodes[ids[5]]["parent"]]
    assert len(parent["children"]) == 2 and parent["children"][0] == ids[5]
    alt = parent["children"][1]
    var = [nodes[alt]["san"]]
    while nodes[alt]["children"]:
        alt = nodes[alt]["children"][0]
        var.append(nodes[alt]["san"])
    assert var == ["Bc5", "c3", "Nf6"]
    assert not nodes[parent["children"][1]]["main"]
    # 5...Na5 6.Bb5+ c6 7.dxc6 bxc6 is an alternative to 5...Nxd5
    parent = nodes[nodes[ids[9]]["parent"]]
    alt = parent["children"][1]
    assert nodes[alt]["san"] == "Na5"
    assert g["variations"] == 2
    # the book's notes are the comments of the moves they follow
    assert nodes[ids[5]]["comment"] == "Better is 3...Bc5 4.c3 Nf6 with a quiet game."
    assert nodes[ids[9]]["comment"] == "Safer is 5...Na5 6.Bb5+ c6 7.dxc6 bxc6."
    assert nodes[ids[13]]["comment"] == "The king has to walk into the open."
    assert nodes[ids[14]]["comment"] == "White has a strong attack."


def test_marks_cover_every_move_token(little):
    _, _, book = little
    page = book["pages"][3]
    marks = [m for m in page["marks"] if m["node"]]
    nodes = book["nodes"]
    g = line_titled(book, "Smith - Jones")
    assert {m["node"] for m in marks} >= set(main_line(book, g))
    for m in page["marks"]:
        x0, y0, x1, y1 = m["bbox"]
        assert 0 <= x0 < x1 <= page["width"] and 0 <= y0 < y1 <= page["height"]
        if m["node"]:
            n = nodes[m["node"]]
            assert m["status"] == n["status"] and n["page"] == 4
    # the mark of 3.Bc4 sits on the printed "3.Bc4" (after the number)
    bc4 = next(m for m in marks if nodes[m["node"]]["san"] == "Bc4" and nodes[m["node"]]["main"])
    assert bc4["raw"] == "Bc4"


def test_waiting_line_from_diagram(little):
    _, _, book = little
    w = line_titled(book, "Diagram 12")
    assert (w["kind"], w["status"], w["diagram"], w["start_fen"]) == ("fragment", "waiting", "p5-1",
                                                                     None)
    nodes = book["nodes"]
    ids = main_line(book, w)
    assert [nodes[i]["raw"] for i in ids] == ["Rd8+", "Kh7", "Rd7", "Kg8"]
    assert all(nodes[i]["status"] == "waiting" and nodes[i]["fen"] is None for i in ids)
    # the note's 2.Rd3 branches off 2.Rd7 by its number alone
    parent = nodes[nodes[ids[2]]["parent"]]
    assert [nodes[c]["raw"] for c in parent["children"]] == ["Rd7", "Rd3"]
    entry = next(x for x in book["waiting"] if x["line"] == w["id"])
    assert entry["reason"] == WAIT_REASON == "needs the diagram position (Stage 3)"
    assert entry["diagram"] == "p5-1" and entry["page"] == 5
    assert book["pages"][4]["diagrams"][0]["lines"] == [w["id"]]


def test_solutions_find_their_exercise_diagrams(little):
    _, _, book = little
    by_diagram = {x["diagram"]: x for x in book["lines"] if x["page"] == 7}
    assert set(by_diagram) == {"p6-1", "p6-2"}
    assert by_diagram["p6-1"]["title"] == "Solutions 1"
    assert by_diagram["p6-2"]["title"] == "Solutions 2"
    nodes = book["nodes"]
    assert nodes[nodes[by_diagram["p6-2"]["root"]]["children"][0]]["raw"] == "Nf6+"


def make_day_book(path, plain=False):
    """An exercise book in the manner of a daily puzzle book, as OCR read it:
    boards captioned "Day 14" and "Day 1S" (OCR's S for 5), one captioned
    "Diagram 3 (B)" with the side to move, and the solutions later with the
    number in the margin beside the paragraph, no dot after it and spaced by
    OCR ("1 4"), printed in another order than the boards (15, then 14).
    The solutions' main lines are bold, a variation in brackets between
    them; with plain, OCR set the solutions' page all in the body font."""
    w = _Writer()
    w.page(head=False)
    w.pg.insert_text((80, 120), "Daily Exercises", fontname="tiro", fontsize=26)
    w.page()
    w.picture("Day 14", caption="")
    w.prose(until=H - 60)
    w.col(1)
    w.picture("Day 1S", caption="")
    w.prose(until=H - 60)
    w.page()
    w.picture("Diagram 3 (B)", caption="")
    w.prose(until=H - 60)
    w.col(1)
    w.prose(until=H - 60)
    w.page()
    for num, first, then in (("1S", "1.Nf6+ Kh8", "2.Qh7#"), ("1 4", "1.Rd8+ Kh7", "2.Rd7")):
        w.y += 8
        w.pg.insert_text((COLS[0], w.y), num, fontname="tiro" if plain else "tibo", fontsize=11)
        w.x0 = COLS[0] + 34
        w.line("A quick blow decides,")
        w.line("as the king has no air:")
        w.line(first, bold=not plain, indent=8)
        w.line("[1...Kg7 2.Qf7#]", indent=8)
        w.line(then, bold=not plain, indent=8)
        w.line("And Black is lost.")
        w.line("1.Qa1 Kb8 is no better.", indent=8)
    w.x0 = COLS[0]
    w.prose(until=H - 60)
    w.col(1)
    w.prose(until=H - 60)
    for _ in range(2):
        w.page()
        w.prose(n=10)
        w.line("1.d4 d5 2.c4 e6 3.Nc3 Nf6", bold=True)
        w.prose(until=H - 60)
        w.col(1)
        w.prose(until=H - 60)
    w.doc.set_metadata({"producer": OCR_PRODUCER})
    w.save(path)
    return path


def test_solutions_numbered_in_the_margin(tmp_path):
    """A solution number in the margin with no dot ("1 4") ties the solution
    to the board labelled with it ("Day 14"), whatever the order the
    solutions are printed in; OCR's S in a label is the 5 that the labels'
    sequence wants ("Day 1S" after "Day 14"); the solution's later paragraph
    stays with it; the side in a caption ("(B)") is kept with the label."""
    import stage1_inspect as s1
    pdf = make_day_book(tmp_path / "days.pdf")
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    diagrams = json.loads((tmp_path / "output" / "days" / "stage1" / "diagrams.json").read_text())
    assert [(d["page"], d["label"], d["side"]) for d in diagrams] == [
        (2, "14", None), (2, "15", None), (3, "3", "b")]
    assert s1.LABEL_RE.match("Diagram 12 {W)").groups() == ("12", "W")
    by_diagram = {x["diagram"]: x for x in book["lines"] if x["page"] == 4}
    assert set(by_diagram) == {"p2-1", "p2-2"}
    nodes = book["nodes"]
    first = {d: nodes[nodes[x["root"]]["children"][0]]["raw"] for d, x in by_diagram.items()}
    assert first == {"p2-1": "Rd8+", "p2-2": "Nf6+"}
    qa1 = [n for n in nodes.values() if n.get("raw") == "Qa1"]
    assert len(qa1) == 2 and {n["line"] for n in qa1} == {x["id"] for x in by_diagram.values()}


def test_main_lines_that_ocr_set_in_the_body_font(tmp_path):
    """On a page where OCR set the bold main lines in the body font (no word
    of the page in the move font), a line of moves alone is a main line where
    it starts at move 1 or goes on with one: the solution reads 1.Nf6+ Kh8
    2.Qh7#, and the bracketed moves between are its variation."""
    pdf = make_day_book(tmp_path / "days.pdf", plain=True)
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    line = next(x for x in book["lines"] if x["diagram"] == "p2-2")
    assert [book["nodes"][i]["raw"] for i in main_line(book, line)] == ["Nf6+", "Kh8", "Qh7#"]
    nodes = book["nodes"]
    kg7 = next(n for n in nodes.values() if n.get("raw") == "Kg7" and n["line"] == line["id"])
    assert not kg7["main"] and nodes[kg7["parent"]]["raw"] == "Nf6+"


def test_note_after_the_result_stays_with_its_game(tmp_path):
    """A note printed after a game's result, before the next game begins
    (here with no header the program finds), discusses the game that ended:
    its moves are a variation of that game, never of the next one."""
    pdf = make_book(tmp_path / "little.pdf", tail=[
        ("White's attack is too strong: after 8...h6", False),
        ("9.d3 Black cannot hold the centre.", False),
        ("1.e4 e5 2.Nf3 Nc6 3.Bb5 a6 4.Ba4 Nf6", True),
        ("5.O-O Be7 6.Re1 b5 7.Bb3 d6 8.c3 O-O", True),
        ("9.h3 Na5 1/2-1/2", True)])
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    g = line_titled(book, "Smith - Jones")
    nodes = book["nodes"]
    assert sans(book, [i for i in main_line(book, g) if nodes[i]["main"]]) == MAIN_SAN
    second = next(x for x in book["lines"] if x["page"] == 4 and x["id"] != g["id"])
    assert sans(book, main_line(book, second))[:4] == ["e4", "e5", "Nf3", "Nc6"]
    h6 = [n for n in nodes.values() if n["raw"] == "h6" and n["page"] == 4]
    assert len(h6) == 1 and h6[0]["line"] == g["id"] and not h6[0]["main"]
    assert nodes[h6[0]["parent"]]["san"] == "Nc3" and nodes[h6[0]["parent"]]["main"]
    assert [nodes[c]["san"] for c in h6[0]["children"]] == ["d3"]
    assert not any(n["line"] == second["id"] and not n["main"] for n in nodes.values()
                   if n["parent"] is not None)


def test_note_after_moves_left_out_comes_with_the_join(tmp_path):
    """After the result, the game goes on with "9.d4 c6 10.Bg5": Black's
    eighth move is missing, so the run stands in no line, and so does the
    note after it ("Instead 10.Bd2"), which is still the game's. When the
    reader joins the run to the game, the note comes with it as a variation
    of 10.Bg5."""
    from chessbook import live
    pdf = make_book(tmp_path / "little.pdf", tail=[
        ("9.d4 c6 10.Bg5", True),
        ("Instead 10.Bd2 is quieter.", False)])
    state = {}
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books",
                      state=state)
    g = line_titled(book, "Smith - Jones")
    marks = {m["raw"]: m for m in book["pages"][3]["marks"]}
    assert marks["d4"]["node"] is None and marks["Bd2"]["node"] is None
    nc3 = next(n for n in book["nodes"].values() if n["line"] == g["id"] and n["san"] == "Nc3")
    live.apply(state, book, {"connect": {marks["d4"]["key"]: {"after": nc3["key"],
                                                              "before": ["Nce7"]}}})
    nodes = book["nodes"]
    bd2 = next(n for n in nodes.values() if n.get("key") == marks["Bd2"]["key"])
    assert bd2["line"] == g["id"] and bd2["san"] == "Bd2" and not bd2["main"]
    assert [nodes[c]["san"] for c in nodes[bd2["parent"]]["children"]] == ["Bg5", "Bd2"]


def test_decoded_once_the_diagram_is_read(tmp_path):
    pdf = make_book(tmp_path / "little.pdf")
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books",
                      diagram_fens={"p5-1": ENDING_FEN})
    w = line_titled(book, "Diagram 12")
    assert w["status"] == "ok" and w["start_fen"] == ENDING_FEN
    ids = main_line(book, w)
    assert sans(book, ids) == ["Rd8+", "Kh7", "Rd7", "Kg8"]
    nodes = book["nodes"]
    parent = nodes[nodes[ids[2]]["parent"]]
    alt = parent["children"][1]
    assert nodes[alt]["san"] == "Rd3" and nodes[nodes[alt]["children"][0]]["san"] == "Kg6"
    assert book["pages"][4]["diagrams"][0]["status"] == "read"
    assert not any(x["line"] == w["id"] for x in book["waiting"])


def test_type_set_book_keeps_its_printed_squares(tmp_path):
    # A misprint, or a line gone wrong before it: "3.Be4" where only a bishop
    # to c4 can go. The generated book is set in type, its text layer holds
    # the letters as printed: the move fails, and is not read as Bc4 (OCR's
    # e for a c) and shown as certain.
    pdf = make_book(tmp_path / "little.pdf", game=["1.e4 e5 2.Nf3 Nc6 3.Be4 Nf6", *GAME_EN[1:]])
    assert pt.exact_text(pdf)
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    marks = [m for p in book["pages"] for m in p["marks"] if m["raw"] == "Be4"]
    assert marks and all(m["status"] == "failed" for m in marks)
    assert not any(n.get("raw") == "Be4" and n.get("status") in ("ok", "guessed")
                   for n in book["nodes"].values())


def test_misread_square_after_a_doubtful_move_is_not_certain(tmp_path):
    """OCR's slip of a square ("Qf8+" read as Qf3+, the 8 for a 3) or of a
    capture mark is a reading of the move, but where the line went doubtful
    a few moves before it ("xd5", Nxd5 guessed), the move the print names
    may be the line's, and the line may have gone wrong: the move is shown
    guessed, not ok. The same slip in a line read without doubt stays ok."""
    def statuses(tmp, fifth):
        tmp.mkdir()
        game = [GAME_EN[0], "4.Ng5 d5 5.exd5 " + fifth, "6.Nxf7 Kxf7 7.Qf8+ Ke6", GAME_EN[3]]
        pdf = make_book(tmp / "little.pdf", game=game, ocr=True)
        book = build_book(pdf, output_dir=tmp / "output", books_dir=tmp / "books")
        ids = main_line(book, line_titled(book, "Smith - Jones"))
        assert sans(book, ids) == MAIN_SAN
        return [book["nodes"][i]["status"] for i in ids]
    doubted = statuses(tmp_path / "a", "xd5")
    assert doubted[9] == "guessed" and doubted[12] == "guessed"
    assert doubted[10] == doubted[11] == doubted[13] == "ok"
    clear = statuses(tmp_path / "b", "Nxd5")
    assert clear[12] == "ok" and all(st == "ok" for st in clear)


def test_square_read_as_another_square_needs_a_second_witness(tmp_path):
    """OCR sets a square's letter or digit as its twin ("3.Be4" for Bc4, the
    c an e; "8.Ne3" for Nc3), and the same reading fits a line that went
    wrong unseen (kia p308 prints "19 Nc6", read as Ne5 in a note placed a
    move late; planning p104 prints "12 Qd1", read as Qd7). Nothing but the
    square tells the two apart, so such a move is a guess in a line read
    without any doubt too. A check sign on a move that gives check
    ("7.Qf8+" for Qf3+) or a capture mark on a move that takes ("5...Nxd6"
    for Nxd5) bears the reading out, and it stays certain."""
    def statuses(tmp, game):
        tmp.mkdir()
        pdf = make_book(tmp / "little.pdf", game=game, ocr=True)
        book = build_book(pdf, output_dir=tmp / "output", books_dir=tmp / "books")
        ids = main_line(book, line_titled(book, "Smith - Jones"))
        assert sans(book, ids) == MAIN_SAN
        return [book["nodes"][i]["status"] for i in ids]
    lone = statuses(tmp_path / "a", ["1.e4 e5 2.Nf3 Nc6 3.Be4 Nf6", *GAME_EN[1:3], "8.Ne3"])
    assert lone[4] == "guessed" and lone[14] == "guessed"
    assert all(st == "ok" for k, st in enumerate(lone) if k not in (4, 14))
    borne = statuses(tmp_path / "b", [GAME_EN[0], "4.Ng5 d5 5.exd5 Nxd6",
                                      "6.Nxf7 Kxf7 7.Qf8+ Ke6", GAME_EN[3]])
    assert all(st == "ok" for st in borne)


def test_rank_glyph_named_as_another_rank(tmp_path):
    """A font may hold a glyph of its own for a digit that its text layer
    names as another (gpa's bold font draws the 7 of "19...Qe7" and
    "18...Qc7" with a glyph named "1"). Here the "1" of a second font stands
    where the game moves to the seventh rank, three times, and nowhere as a
    1: the moves show what the glyph draws, and the last pass reads it so.
    The moves are then read as printed, with no slip and no doubt."""
    game = [GAME_EN[0], GAME_EN[1],
            [("6.Nxf", True), ("1", "hebo"), (" Kxf", True), ("1", "hebo"), (" 7.Qf3+ Ke6", True)],
            [("8.Nc3 Nce", True), ("1", "hebo")]]
    pdf = make_book(tmp_path / "little.pdf", game=game, ocr=True)
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    nodes = book["nodes"]
    ids = main_line(book, line_titled(book, "Smith - Jones"))
    assert sans(book, ids) == MAIN_SAN + ["Ne7"]
    assert [nodes[i]["raw"] for i in ids][10:12] == ["Nxf7", "Kxf7"] and nodes[ids[15]]["raw"] == "Nce7"
    assert all(nodes[i]["status"] == "ok" for i in ids)


def test_misread_square_where_a_note_leaves_the_line_is_not_certain(tmp_path):
    """A note's first move off the line read through a slip of its square
    ("5...Na6", where the knight reaches a5, not a6) may stand at another move
    than the one the note means (kia p141 "19...Bc6 and 20...Bb5", read as
    20...Bh8 after the game's 20.Nxc6): it is shown guessed, not ok. The
    note's moves after it, and the game, read as before."""
    pdf = make_book(tmp_path / "little.pdf", ocr=True, note5="Safer is 5...Na6 6.Bb5+ c6")
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    ids = main_line(book, line_titled(book, "Smith - Jones"))
    assert sans(book, ids) == MAIN_SAN
    assert all(book["nodes"][i]["status"] == "ok" for i in ids)
    na5 = [n for n in book["nodes"].values() if n.get("san") == "Na5" and not n.get("main")]
    assert len(na5) == 1 and na5[0]["status"] == "guessed"
    bb5 = [n for n in book["nodes"].values() if n.get("san") == "Bb5+" and not n.get("main")]
    assert len(bb5) == 1 and bb5[0]["status"] == "ok"


def test_piece_letter_read_as_another_piece_is_not_certain(tmp_path):
    """A piece letter of the notation read as another piece ("7.Bf3+", where
    no bishop reaches f3, read as Qf3+) is the print taken for another move:
    where the line went wrong before it (gpa p32 "8 Ba4" made 8.a4, p94
    "Bxf8" made Qxf8), the move the print names is not this one. It is shown
    guessed, never ok; the moves after it read as before."""
    game = [GAME_EN[0], GAME_EN[1], "6.Nxf7 Kxf7 7.Bf3+ Ke6", GAME_EN[3]]
    pdf = make_book(tmp_path / "little.pdf", game=game, ocr=True)
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    ids = main_line(book, line_titled(book, "Smith - Jones"))
    assert sans(book, ids) == MAIN_SAN
    st = [book["nodes"][i]["status"] for i in ids]
    assert st[12] == "guessed"
    assert all(s == "ok" for k, s in enumerate(st) if k != 12)


def test_move_over_a_shaded_box_is_no_coordinate(tmp_path):
    """A scan prints a question on a shaded box across the column, which the
    text layer holds as a picture (kia p48: "11 es" over the box of the
    question under it). The moves printed just above it are moves, not the
    coordinates of a board: a coordinate stands beside a board, and a board
    is square. The game reads on to its last move."""
    game = [GAME_EN[0], GAME_EN[1], GAME_EN[2], "8.C3"]
    pdf = make_book(tmp_path / "little.pdf", game=game, ocr=True, box=True)
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    ids = main_line(book, line_titled(book, "Smith - Jones"))
    assert sans(book, ids) == MAIN_SAN[:-1] + ["c3"]


def test_text_drawn_by_ocr_is_not_exact(tmp_path):
    # an OCR layer: the text is drawn invisibly over the picture of the page
    w = _Writer()
    w.page(head=False)
    w.pg.insert_text((40, 60), "1.e4 e5 2.Nf3 Nc6 3.Bc4 Nf6 " * 3, fontname="tiro", fontsize=10,
                     render_mode=3)
    w.save(tmp_path / "scan.pdf")
    assert not pt.exact_text(tmp_path / "scan.pdf")
    # a PDF whose producer is an OCR program
    w = _Writer()
    w.page(head=False)
    w.pg.insert_text((40, 60), "1.e4 e5 2.Nf3 Nc6 3.Bc4 Nf6", fontname="tiro", fontsize=10)
    w.doc.set_metadata({"producer": OCR_PRODUCER})
    w.save(tmp_path / "clearscan.pdf")
    assert not pt.exact_text(tmp_path / "clearscan.pdf")


def test_german_letters(tmp_path):
    pdf = make_book(tmp_path / "klein.pdf", game=GAME_DE)
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books",
                      letters="German")
    g = line_titled(book, "Smith - Jones")
    assert sans(book, main_line(book, g)) == MAIN_SAN and g["status"] == "ok"


def test_capital_c_of_a_pawn_move_is_the_c_file(tmp_path):
    """OCR (and some text layers) set the c of a pawn move as a capital:
    "2.C4" is 2.c4, read without doubt, not a piece move to the fourth rank,
    and the line goes on from the right board. The capital is OCR's, so the
    book is one an OCR program made (a typeset book is read as printed)."""
    game = ["1.d4 d5 2.C4 e6 3.Nc3 Nf6", "4.Bg5 Be7 5.e3 O-O", "6.Nf3 Nbd7 7.Rc1 C6",
            "8.Bd3"]
    pdf = make_book(tmp_path / "little.pdf", game=game, ocr=True)
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    g = line_titled(book, "Smith - Jones")
    ids = main_line(book, g)
    assert sans(book, ids) == ["d4", "d5", "c4", "e6", "Nc3", "Nf6", "Bg5", "Be7", "e3", "O-O",
                               "Nf3", "Nbd7", "Rc1", "c6", "Bd3"]
    assert book["nodes"][ids[2]]["status"] == "ok" and book["nodes"][ids[13]]["status"] == "ok"


def test_bang_read_as_1_after_a_square_is_the_annotation(tmp_path):
    """OCR reads the "!" printed after a move as 1, l or I ("10 c4!?" as
    "c41?", "11 h4!" as "h4l"): the move is the square before it, read
    without doubt, not a move to the first rank (10.Kh1), and the game goes
    on from the right board."""
    game = ["1.Nf3 d5 2.g3 Nf6 3.Bg2 e6", "4.O-O Be7 5.d3 O-O 6.Nbd2 c5",
            "7.e4 Nc6 8.Re1 b5 9.e5 Nd7", "10.c41? b4 11.h4l a5"]
    pdf = make_book(tmp_path / "little.pdf", game=game)
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    g = line_titled(book, "Smith - Jones")
    ids = main_line(book, g)
    assert sans(book, ids)[18:] == ["c4", "b4", "h4", "a5"]
    assert all(book["nodes"][i]["status"] == "ok" for i in ids[18:])


@pytest.mark.parametrize("tail", [["6.Nxf7 Kxf7 7.Qf3+", "8...Ke6 8.Nc3"],
                                  ["6.Nxf7 Kxf7", "8.Qf3+ Ke6 8.Nc3"]])
def test_move_number_misprinted_one_ahead_is_read_where_the_next_number_puts_it(tmp_path, tail):
    """A typeset book misprints the number of the move that resumes the game
    after a note one move ahead, and the next number of the same printed line
    is right (Tangborn p110 "20...Nxe3+ 20.Qxe3" for 19...Nxe3+, p34 "40.Ke1
    Bh4+ 40.Kf1" for 39.Ke1): the moves are the line's next ones, and the
    game goes on, not broken at a gap that the text does not have."""
    pdf = make_book(tmp_path / "little.pdf", game=[*GAME_EN[:2], *tail])
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    g = line_titled(book, "Smith - Jones")
    ids = main_line(book, g)
    assert sans(book, ids) == MAIN_SAN
    assert all(book["nodes"][i]["status"] == "ok" for i in ids)


def test_move_number_in_a_font_of_its_own_numbers_the_move_after_it(tmp_path):
    """The book sets move numbers and their dots in a font of their own,
    neither the notes' nor the moves' ("However, the reply 2 ... ds!", gpa
    p8): after a word of the notes, the number still goes with the move it
    numbers, so that the move is read where the number puts it, and the game
    goes on after it instead of stopping short."""
    game = [GAME_EN[0], "4.Ng5 d5 5.exd5",
            [("The usual reply is ", False), ("5", "helv"), (" ... ", "helv"), ("Nxd5", True)],
            "6.Nxf7 Kxf7 7.Qf3+ Ke6 8.Nc3"]
    pdf = make_book(tmp_path / "little.pdf", game=game)
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    g = line_titled(book, "Smith - Jones")
    ids = main_line(book, g)
    assert sans(book, ids) == MAIN_SAN
    assert all(book["nodes"][i]["status"] == "ok" for i in ids)


def test_square_split_by_an_ocr_space_is_one_move(tmp_path):
    """OCR sets a space inside a square of a long-notation move ("Qd1-f 3+",
    "Nf3-g S" with its S for 5, "Nb8-c 6"): each is one move, read as
    printed, and no phantom move is made of the rank after the space."""
    game = ["1.e4 e5 2.Nf3 Nb8-c 6 3.Bf1-c4 Nf6", "4.Nf3-g S d5 5.exd5 Nxd5",
            "6.Nxf7 Kxf7 7.Qd1-f 3+ Ke6", "8.Nb1-c 3"]
    pdf = make_book(tmp_path / "little.pdf", game=game, ocr=True)
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    g = line_titled(book, "Smith - Jones")
    ids = main_line(book, g)
    assert sans(book, ids) == MAIN_SAN
    assert all(book["nodes"][i]["status"] == "ok" for i in ids)


def test_two_squares_glued_by_ocr_are_two_moves(tmp_path):
    """OCR loses the space between two pawn moves ("1 e4 e6" as "1.e4e6"):
    the word is two moves, not one in long notation (nothing stands on e4 at
    move 1), and the game is read from its first move."""
    game = ["1.e4e6 2.d4 d5 3.Nc3 Bb4", "4.e5 c5 5.a3 Bxc3+", "6.bxc3 Ne7 7.Qg4 Qc7",
            "8.Qxg7"]
    pdf = make_book(tmp_path / "little.pdf", game=game, ocr=True)
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    g = line_titled(book, "Smith - Jones")
    ids = main_line(book, g)
    assert sans(book, ids) == ["e4", "e6", "d4", "d5", "Nc3", "Bb4", "e5", "c5", "a3", "Bxc3+",
                               "bxc3", "Ne7", "Qg4", "Qc7", "Qxg7"]
    assert all(book["nodes"][i]["status"] == "ok" for i in ids)


def test_moves_that_ocr_set_in_the_body_font_at_a_line_end(tmp_path):
    """OCR sets the last moves of a line of the game in the body font now and
    then ("3.Bc4 Nf6" with Nf6 in the body font, "8. Nc3"): they are the
    moves the numbering expects, and belong to the main line. In a note, a
    move whose number and signs OCR set in the move font ("6.Bb5+!" with the
    square b5 in the body font) is a move of the note: its square decides."""
    game = [[("1.e4 e5 2.Nf3 Nc6 3.Bc4 ", True), ("Nf6", False)], "4.Ng5 d5 5.exd5 Nxd5",
            [("6.Nxf7 Kxf7 7.Qf3+ ", True), ("Ke6", False)], [("8. ", True), ("Nc3", False)]]
    note5 = [("Safer is 5...Na5 ", False), ("6.B", True), ("b5", False), ("+!", True),
             (" c6", False)]
    pdf = make_book(tmp_path / "little.pdf", game=game, ocr=True, note5=note5)
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    g = line_titled(book, "Smith - Jones")
    ids = main_line(book, g)
    assert sans(book, ids) == MAIN_SAN
    assert all(book["nodes"][i]["status"] == "ok" for i in ids)
    assert any(n.get("san") == "Bb5+" and not n.get("main") for n in book["nodes"].values())


def test_a_move_number_that_ocr_set_in_the_body_font_at_a_line_start(tmp_path):
    """OCR sets a move number that starts a printed line in the body font
    now and then, its move in the move font ("1." plain, "e4 e5 2.Nf3" bold;
    kia p100 "7 C3"): the number goes with its move into the main line."""
    game = [[("1. ", False), ("e4 e5 2.Nf3 Nc6 3.Bc4 Nf6", True)]] + GAME_EN[1:]
    pdf = make_book(tmp_path / "little.pdf", game=game, ocr=True)
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    g = line_titled(book, "Smith - Jones")
    ids = main_line(book, g)
    assert sans(book, ids) == MAIN_SAN
    assert all(book["nodes"][i]["status"] == "ok" for i in ids)


def test_a_black_move_that_ocr_set_in_the_body_font_after_its_number(tmp_path):
    """OCR sets a Black move of the main line in the body font now and then,
    its number and dots, printed apart ("7 . . . Bc5", kia p246; "s . . .
    Bxf3", p143), in the move font: the move goes with its number into the
    main line, which would else break there and lose the moves after it."""
    game = ["1.e4 e5 2.Nf3 Nc6 3.Bc4 Nf6", "4.Ng5 d5 5.exd5",
            [("5 . . . ", True), ("Nxd5", False)], "6.Nxf7 Kxf7 7.Qf3+ Ke6 8.Nc3"]
    pdf = make_book(tmp_path / "little.pdf", game=game, ocr=True)
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    g = line_titled(book, "Smith - Jones")
    ids = main_line(book, g)
    assert sans(book, ids) == MAIN_SAN
    assert all(book["nodes"][i]["status"] == "ok" for i in ids)


def test_a_black_move_printed_without_its_number_after_a_heading(tmp_path):
    """A book of questions and answers resumes the game after the answer with
    Black's move alone, in the move font, its number left out ("QUESTION:
    ... / ANSWER: / 1. ... / b6 Intending ...c5. 6.d4", alekhine p126; "Rac8
    20.Rec1", p23): the move is Black's before the next number and goes into
    the main line, which would else break there and lose the rest of the game."""
    game = ["1.e4 e5 2.Nf3 Nc6 3.Bc4 Nf6", "4.Ng5 d5 5.exd5", "Nxd5 6.Nxf7 Kxf7 7.Qf3+ Ke6",
            "8.Nc3"]
    pdf = make_book(tmp_path / "little.pdf", game=game, note5="ANSWER:")
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    g = line_titled(book, "Smith - Jones")
    ids = main_line(book, g)
    assert sans(book, ids) == MAIN_SAN
    assert all(book["nodes"][i]["status"] == "ok" for i in ids)


def test_a_black_move_number_whose_dots_the_text_layer_sets_apart(tmp_path):
    """OCR sets the dots of Black's move number in a font of their own, which
    the text layer holds as a line apart from the number ("41." / "• • gg8
    42.ge6", primer p271; "21." / "• • £5", p316): the number alone on its
    line is a move number, not the number of an exercise, and the move after
    the dots goes into the main line, which would else break there."""
    game = ["1.e4 e5 2.Nf3 Nc6 3.Bc4 Nf6", "4.Ng5 d5 5.exd5",
            ("5.", "Nxd5 6.Nxf7 Kxf7 7.Qf3+ Ke6"), "8.Nc3"]
    pdf = make_book(tmp_path / "little.pdf", game=game)
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    g = line_titled(book, "Smith - Jones")
    ids = main_line(book, g)
    assert sans(book, ids) == MAIN_SAN
    assert all(book["nodes"][i]["status"] == "ok" for i in ids)


def test_a_threat_is_a_variation_of_the_move_it_threatens(tmp_path):
    """A numbered threat after a move ("22...Qd2! Threatening 23...Rxg2+",
    primer p182; "11...Nb4 with the threat of 12...Nxc2", kia p125) is the
    moving side's next move: a variation of the line's move with its number,
    from the position after the reply the line gives, when the moves read
    the same with the reply passed over. A later move of the same side
    ("and 9.d4") skips the reply between and stays in no line."""
    pdf = make_book(tmp_path / "little.pdf", note5="Black threatens 6...Nf4.",
                    note7="White plans 8.Qe4 and 9.d4.")
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    g = line_titled(book, "Smith - Jones")
    ids = main_line(book, g)
    assert sans(book, ids) == MAIN_SAN
    nodes = book["nodes"]
    nf4 = [i for i, n in nodes.items() if n.get("san") == "Nf4"]
    assert len(nf4) == 1 and nodes[nf4[0]]["status"] == "ok"
    assert nodes[nf4[0]]["parent"] == ids[10]          # after 6.Nxf7, beside 6...Kxf7
    qe4 = [i for i, n in nodes.items() if n.get("san") == "Qe4"]
    assert len(qe4) == 1 and nodes[qe4[0]]["parent"] == ids[13]  # beside 8.Nc3
    assert any("9.d4" in u["text"] and "threat" in u["reason"] for u in book["unattached"])


def test_a_plan_of_piece_routes_stays_in_no_line(tmp_path):
    """A plan printed as piece routes, the other side's moves left out ("with
    the idea Nf3-d2-c4"), is no line any board can show: it stays text, in
    no line, while a numbered threat beside it ("Black threatens 6...Nf4")
    is shown as a variation of the move it threatens."""
    pdf = make_book(tmp_path / "little.pdf", note5="Black threatens 6...Nf4.",
                    note7="White plans Nb1-c3-e4.")
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    g = line_titled(book, "Smith - Jones")
    ids = main_line(book, g)
    assert sans(book, ids) == MAIN_SAN
    nodes = book["nodes"]
    nf4 = [i for i, n in nodes.items() if n.get("san") == "Nf4"]
    assert len(nf4) == 1 and nodes[nf4[0]]["parent"] == ids[10]
    sans_all = [n.get("san") for n in nodes.values()]
    assert not [s for s in sans_all if s and s.startswith("Ne4")]


def test_a_threat_that_no_longer_reads_stays_in_no_line(tmp_path):
    """A threat whose moves no longer read after the reply the line gives
    ("threatens 6...Qxg5", but 6.Nxf7 took the knight away) is not placed
    there; nor is a threat the text says was made before the move it follows
    ("7...Ke6 White was threatening 8.Qf7+", when the king stood on f7),
    which a threat named after that move ("White threatens 8.Qf7+") is."""
    pdf = make_book(tmp_path / "little.pdf", note5="Black threatens 6...Qxg5.",
                    note7="White was threatening 8.Qf7+.")
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    g = line_titled(book, "Smith - Jones")
    assert sans(book, main_line(book, g)) == MAIN_SAN
    sans_all = [n.get("san") for n in book["nodes"].values()]
    assert "Qxg5" not in sans_all and "Qg5" not in sans_all and "Qf7+" not in sans_all
    reasons = {u["text"]: u["reason"] for u in book["unattached"]}
    assert "threat" in reasons["6...Qxg5"] and "threat" in reasons["8.Qf7+"]
    pdf = make_book(tmp_path / "now.pdf", note7="White threatens 8.Qf7+.")
    book = build_book(pdf, output_dir=tmp_path / "output2", books_dir=tmp_path / "books2")
    ids = main_line(book, line_titled(book, "Smith - Jones"))
    qf7 = [i for i, n in book["nodes"].items() if n.get("san") == "Qf7+"]
    assert len(qf7) == 1 and book["nodes"][qf7[0]]["parent"] == ids[13]


def test_game_named_in_a_note_across_a_line_break_is_no_header(tmp_path):
    # Alekhine p103: "The position is unclear as in S." over "Lakatos-D.Majer,
    # correspondence 2009" over "since White ...": the sentence names a game
    # and runs on; its second line is no game header, and the game's moves
    # after the note stay in the game.
    pdf = make_book(tmp_path / "cite.pdf", note7=[
        "The king walks out, as in S.", "Lakatos-D.Majer, correspondence 2009",
        "where White won quickly."])
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    assert not any("Lakatos" in (ln.get("title") or "") for ln in book["lines"])
    g = line_titled(book, "Smith - Jones")
    assert sans(book, main_line(book, g)) == MAIN_SAN


def _variation_after(book, parent, want):
    """The moves of want (SAN) as a chain of nodes from parent, or None."""
    nodes, cur = book["nodes"], parent
    for san in want:
        kids = [k for k in nodes[cur]["children"] if nodes[k].get("san") == san]
        if len(kids) != 1 or nodes[kids[0]]["status"] != "ok":
            return None
        cur = kids[0]
    return cur


@pytest.mark.parametrize("note5", [
    # alekhine p27 "13.dxc5!? : Nxc3! The knight addresses ... 14.bxc3"
    "Safer is 5...Na5 6.Bb5+ : c6 and Black holds.",
    # alekhine p10 "69.Ra1! and Black can't make progress. If Ke2 White can play 70.Kxc4!"
    "Safer is 5...Na5 6.Bb5+ and the bishop pins. If c6 White can play",
    # gpa p45 "11...0-0 ... falls in with White's plans: 12 Qh4 f6"
    "Safer is 5...Na5, which falls in with White's plans: 6.Bb5+ c6",
])
def test_an_unnumbered_reply_or_a_plan_goes_on_with_its_variation(tmp_path, note5):
    """A reply printed without its number, set after a colon ("6.Bb5+ : c6")
    or after "if" with the side that answers it ("If c6 White can play
    7.dxc6"), is the variation's next move, so that the numbered moves after
    it go on from it; and numbered moves right after the noun "plans" are
    the line the plan is, not a threat that stays in no line."""
    pdf = make_book(tmp_path / "little.pdf", note5=note5)
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    ids = main_line(book, line_titled(book, "Smith - Jones"))
    assert sans(book, ids) == MAIN_SAN
    assert _variation_after(book, ids[8], ["Na5", "Bb5+", "c6", "dxc6", "bxc6"]), \
        [(u["text"], u["reason"]) for u in book["unattached"]]


GAME_CHECK = ["1.e4 e5 2.Nf3 Nc6 3.Bc4 Nf6", "4.Ng5 d5 5.exd5 Nxd5", "6.Nxf7 Kxf7 7.Qf3+",
              "7...Ke6 8.Nc3"]


@pytest.mark.parametrize("note7, want", [
    # alekhine p8 "18.Bh4 Daring Black to play ...g5.": the reply to the
    # line's move printed right before the words
    ("Daring Black to play ...Kg8.", [(12, ["Kg8"])]),
    # tangborn p142 "31.Rxh7 would have been met simply by ...Rxh7": the
    # reply to the last move of the variation printed before the words
    (["Not 7...Ke8 8.Bxd5, which would", "have been met simply by ...Qe7."],
     [(12, ["Ke8", "Bxd5", "Qe7"])]),
    # an idea, a regret, and a move of the side that has just moved stay out
    ("Black wants to play ...Kg8.", []),
    ("Black's failure to play ...Kg8.", []),
    (["Not 7...Ke8, which would have", "been met by ...Qe7."], [(12, ["Ke8"])]),
])
def test_an_unnumbered_reply_goes_on_from_the_move_before_its_words(tmp_path, note7, want):
    """A move printed without its number after words that name it the reply
    to the move printed right before them ("met by", "Daring Black to play",
    "in view of") goes on from that move, the line's own or the last of the
    variation before it, where its dots name the other side and it reads as
    printed. Words that make it an idea ("wants to play") or name no reply
    leave it in no line, and so does a reply of the side that has just
    moved."""
    pdf = make_book(tmp_path / "little.pdf", game=GAME_CHECK, note7=note7)
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    ids = main_line(book, line_titled(book, "Smith - Jones"))
    assert sans(book, ids) == MAIN_SAN
    placed = {n.get("san") for n in book["nodes"].values()}
    for at, chain in want:
        assert _variation_after(book, ids[at], chain), \
            [(u["text"], u["reason"]) for u in book["unattached"]]
    if not want or want == [(12, ["Ke8"])]:
        assert "Kg8" not in placed and "Qe7" not in placed
        assert any(u["text"] in ("...Kg8", "...Qe7") for u in book["unattached"])


def test_moves_a_player_intended_are_a_variation_and_a_plan_stays_out(tmp_path):
    """Moves the text says a player intended ("Fischer probably intended
    29.hxg6 hxg6", tangborn p17) are a variation from where they would have
    been played, while a plan that skips the replies ("White's plan is 9.d4
    and 10.Bf4") stays in no line."""
    pdf = make_book(tmp_path / "little.pdf", note7="Black probably intended 7...Kg8 8.Qxd5+.")
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    ids = main_line(book, line_titled(book, "Smith - Jones"))
    assert sans(book, ids) == MAIN_SAN
    assert _variation_after(book, ids[12], ["Kg8", "Qxd5+"])
    pdf = make_book(tmp_path / "plan.pdf", note7="White's plan is 9.d4 and 10.Bf4.")
    book = build_book(pdf, output_dir=tmp_path / "output2", books_dir=tmp_path / "books2")
    assert sans(book, main_line(book, line_titled(book, "Smith - Jones"))) == MAIN_SAN
    sans_all = [n.get("san") for n in book["nodes"].values()]
    assert "Bf4" not in sans_all
    reasons = {u["text"]: u["reason"] for u in book["unattached"]}
    assert any("10.Bf4" in t and "plan" in r for t, r in reasons.items()), reasons


CHAPTER_GAMES = [GAME_EN,
                 ["1.d4 d5 2.c4 e6 3.Nc3 Nf6", "4.Bg5 Be7 5.e3 O-O", "6.Nf3 Nbd7 7.Rc1 c6",
                  "8.Bd3"],
                 ["1.e4 c5 2.Nf3 d6 3.d4 cxd4", "4.Nxd4 Nf6 5.Nc3 a6", "6.Be3 e5 7.Nb3 Be6",
                  "8.f3"],
                 ["1.Nf3 d5 2.g3 Nf6 3.Bg2 e6", "4.O-O Be7 5.d3 O-O", "6.Nbd2 c5 7.e4 Nc6",
                  "8.Re1"],
                 ["1.e4 e6 2.d4 d5 3.Nc3 Bb4", "4.e5 c5 5.a3 Bxc3+", "6.bxc3 Ne7 7.Qg4 Qc7",
                  "8.Qxg7"]]


def make_chapter_book(path):
    """A book as a converter sets it, with no running heads: each chapter
    opens with "Chapter N" in the move font at the top of its page, and its
    game goes on at the top of the next page, at the same height."""
    w = _Writer()
    w.page(head=False)
    w.pg.insert_text((80, 120), "A Book of Games", fontname="tiro", fontsize=26)
    for n, game in enumerate(CHAPTER_GAMES, 1):
        w.page(head=False)
        w.y = 36
        w.line(f"Chapter {n}", bold=True)
        w.y = 64
        w.prose(n=8)
        w.mixed([("Smith - Jones, ", True), (f"London {1900 + n}", False)])
        w.line(game[0], bold=True)
        w.line("The usual way to play this opening.", indent=8)
        w.line(game[1], bold=True)
        w.prose(until=H - 60)
        w.col(1)
        w.prose(until=H - 60)
        w.page(head=False)
        w.y = 36
        w.line(game[2], bold=True)
        w.line("Black has to defend with care.", indent=8)
        w.line(game[3], bold=True)
        w.line("1-0", bold=True)
        w.prose(until=H - 60)
        w.col(1)
        w.y = 36
        w.prose(until=H - 60)
    w.save(path)
    return path


def test_numbered_chapter_titles_are_no_running_head(tmp_path):
    """"Chapter 1" .. "Chapter 5" at the tops of their pages are no running
    head that recurs on many pages: the game lines printed at the same
    height at the top of the next pages are moves, and the games read
    whole."""
    pdf = make_chapter_book(tmp_path / "chapters.pdf")
    doc = pymupdf.open(pdf)
    tops = [pt.page_lines(doc, i)[0] for i in range(2, doc.page_count, 2)]
    assert [ln["text"] for ln in tops] == [g[2] for g in CHAPTER_GAMES]
    assert [ln["role"] for ln in tops] == ["moves"] * 5
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    games = [x for x in book["lines"] if x["title"].startswith("Smith - Jones")]
    assert len(games) == 5
    for g, game in zip(games, CHAPTER_GAMES):
        board, san = chess.Board(), []
        for tok in " ".join(game).split(" "):
            san.append(board.san(board.parse_san(tok.split(".")[-1])))
            board.push_san(san[-1])
        assert sans(book, main_line(book, g)) == san


def test_notes_after_a_diagram_at_the_end_of_a_chapter(tmp_path):
    """Notes after a diagram that no line has reached, at the end of the
    chapter, start a line from the diagram; each later note of it is placed
    in that line, and none is left without a box."""
    w = _Writer()
    w.page(head=False)
    w.pg.insert_text((80, 120), "A Little Chess Book", fontname="tiro", fontsize=26)
    w.page()
    w.prose(n=6)
    w.mixed([("Smith - Jones, ", True), ("London 1901", False)])
    for k, part in enumerate(GAME_EN):
        w.line(part, bold=True)
        w.line("A natural move in this position.", indent=8)
    w.line("1-0", bold=True)
    w.prose(until=H - 60)
    w.col(1)
    w.prose(until=H - 60)
    w.page()
    w.prose(n=4)
    w.picture("12")
    w.line("White wins after 1.Rd8+ Kh7 2.Rd7, and if", indent=8)
    w.line("then 2...Kg6 3.Rxf7 Kxf7 the ending is won.")
    w.save(tmp_path / "little.pdf")
    book = build_book(tmp_path / "little.pdf", output_dir=tmp_path / "output",
                      books_dir=tmp_path / "books", diagram_fens={"p3-1": ENDING_FEN})
    marks = [m for m in book["pages"][2]["marks"]]
    assert [m["raw"] for m in marks] == ["Rd8+", "Kh7", "Rd7", "Kg6", "Rxf7", "Kxf7"]
    assert all(m["status"] == "ok" and m["node"] for m in marks)



# a pattern the book draws without White's king: Black's castled king and
# rook, the knight on g5 and the bishop on c4
PARTIAL_FEN = "5rk1/5ppp/8/6N1/2B5/8/8/8 w - - 0 1"


def test_a_board_drawn_without_a_king_is_a_position(tmp_path):
    """A diagram that the book draws without a king, to show a pattern of a
    few pieces, and that the board reading read surely, is the position its
    notes start from: they are read on it, not left waiting. A board that
    lacks a king and has that colour's queen (the king read as its likeness),
    or that has a doubtful square besides its kings, is not used."""
    from chessbook.assemble import usable_fens
    sure = {"fen": PARTIAL_FEN, "confidence": 1.0, "doubtful": ["g8"]}
    assert usable_fens({"p3-1": sure}) == {"p3-1": PARTIAL_FEN}
    queen = {"fen": "1R3Q1k/8/6Pp/3b4/4n3/8/8/8 w - - 0 1", "confidence": 1.0, "doubtful": ["h8"]}
    unsure = dict(sure, doubtful=["g8", "c4"])
    assert usable_fens({"p1-1": queen, "p2-1": unsure}) == {}
    # runs read on such a board teach the glyph model nothing
    from types import SimpleNamespace
    from chessbook.assemble import on_full_board
    assert not on_full_board([SimpleNamespace(fen=PARTIAL_FEN)])
    assert on_full_board([SimpleNamespace(fen=ENDING_FEN)])
    w = _Writer()
    w.page(head=False)
    w.pg.insert_text((80, 120), "A Little Chess Book", fontname="tiro", fontsize=26)
    w.page()
    w.prose(n=6)
    w.mixed([("Smith - Jones, ", True), ("London 1901", False)])
    for k, part in enumerate(GAME_EN):
        w.line(part, bold=True)
        w.line("A natural move in this position.", indent=8)
    w.line("1-0", bold=True)
    w.prose(until=H - 60)
    w.col(1)
    w.prose(until=H - 60)
    w.page()
    w.prose(n=4)
    w.picture("12")
    w.line("White wins the exchange: 1.Nxf7 Rxf7 2.Bxf7+ Kxf7, and", indent=8)
    w.line("the ending is a matter of technique.")
    w.save(tmp_path / "little.pdf")
    book = build_book(tmp_path / "little.pdf", output_dir=tmp_path / "output",
                      books_dir=tmp_path / "books",
                      diagram_fens=usable_fens({"p3-1": sure}))
    marks = [m for m in book["pages"][2]["marks"]]
    assert [m["raw"] for m in marks] == ["Nxf7", "Rxf7", "Bxf7+", "Kxf7"]
    assert all(m["status"] == "ok" and m["node"] for m in marks)


# the position after 1.e4 e5 2.Nf3 Nc6 3.Bc4 Bc5, White to move
GIUOCO_FEN = "r1bqk1nr/pppp1ppp/2n5/2b1p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4"


def test_notes_after_a_diagram_wait_for_the_move_it_leads_to(tmp_path):
    """A game whose text lacks Black's third move goes on from the diagram
    printed after 3.Bc4 (the picture shows 3...Bc5). The notes printed
    between the diagram and 4.c3 are numbered for White's fourth move, which
    the game reaches only after the diagram: they are alternatives to 4.c3,
    from the diagram's position, not moves the game before the diagram
    "does not reach"."""
    w = _Writer()
    w.page(head=False)
    w.pg.insert_text((80, 120), "A Little Chess Book", fontname="tiro", fontsize=26)
    w.page()
    w.prose(n=3)
    w.mixed([("Smith - Jones, ", True), ("London 1901", False)])
    w.line("1.e4 e5 2.Nf3 Nc6 3.Bc4", bold=True)
    w.line("Both sides develop their pieces.", indent=8)
    w.picture("12")
    w.line("Instead 4.b4 Bxb4 5.c3 is the Evans", indent=8)
    w.line("Gambit, and 4.d3 d6 is a slow game.")
    w.line("4.c3 Nf6 5.d4 exd4 6.cxd4 Bb4+", bold=True)
    w.line("1-0", bold=True)
    w.prose(until=H - 60)
    w.col(1)
    w.prose(until=H - 60)
    w.save(tmp_path / "little.pdf")
    book = build_book(tmp_path / "little.pdf", output_dir=tmp_path / "output",
                      books_dir=tmp_path / "books", diagram_fens={"p2-1": GIUOCO_FEN})
    nodes = book["nodes"]
    frag = [x for x in book["lines"] if x["start_fen"] == GIUOCO_FEN]
    assert frag, [(x["title"], x["start_fen"]) for x in book["lines"]]
    root = nodes[frag[0]["root"]]
    assert [nodes[c]["san"] for c in root["children"]] == ["c3", "b4", "d3"]
    marks = {m["raw"]: m for m in book["pages"][1]["marks"]}
    for raw in ("b4", "Bxb4", "d3", "d6"):
        assert marks[raw]["status"] == "ok" and marks[raw]["node"], marks[raw]
    assert not [u for u in book["unattached"] if "does not reach" in (u["reason"] or "")]


def test_note_after_a_diagram_the_game_does_not_reach_starts_from_it(tmp_path):
    """A note of a game shows, in a diagram with no caption, the ending that
    another game reached, and its moves go on right after the picture,
    numbered for move 30, which the game never reaches: they start from the
    diagram's position (they read there), and the note's next run, which
    goes on with them, joins them. Before, both stood in no line: "the line
    does not reach White's move 30"."""
    w = _Writer()
    w.page(head=False)
    w.pg.insert_text((80, 120), "A Little Chess Book", fontname="tiro", fontsize=26)
    w.page()
    w.prose(n=3)
    w.mixed([("Smith - Jones, ", True), ("London 1901", False)])
    w.line("1.e4 e5 2.Nf3 Nc6 3.Bc4", bold=True)
    w.line("Years later the same opening led to this ending:", indent=8)
    w.picture(" ", caption=" ")
    w.line("Now 30.Rd8+ Kh7 31.Rd7 wins a pawn; after", indent=8)
    w.line("that 31...Kg6 32.Rxf7 Kxf7 is a won ending.")
    w.line("A knight would help: 33.Nd2 and then", indent=8)
    w.line("33.Kf1 Ke6 34.Ke2 brings the king in.")
    w.line("3...Nf6 4.Ng5 d5 5.exd5 Nxd5", bold=True)
    w.line("1-0", bold=True)
    w.prose(until=H - 60)
    w.col(1)
    w.prose(until=H - 60)
    w.save(tmp_path / "little.pdf")
    book = build_book(tmp_path / "little.pdf", output_dir=tmp_path / "output",
                      books_dir=tmp_path / "books", diagram_fens={"p2-1": ENDING_FEN})
    nodes = book["nodes"]
    marks = {m["raw"]: m for m in book["pages"][1]["marks"]}
    for raw in ("Rd8+", "Kh7", "Rd7", "Kg6", "Rxf7", "Kxf7"):
        assert marks[raw]["status"] == "ok" and marks[raw]["node"], marks[raw]
    frag = nodes[marks["Rd8+"]["node"]]["line"]
    line = next(x for x in book["lines"] if x["id"] == frag)
    assert line["diagram"] == "p2-1" and line["start_fen"].split()[:2] == ENDING_FEN.split()[:2]
    assert nodes[marks["Kg6"]["node"]]["line"] == frag
    assert nodes[marks["Kg6"]["node"]]["parent"] == marks["Rd7"]["node"]
    # a run that found no place ("33.Nd2": no knight) ends the note's moves
    # under the diagram: the run after it may not hang from them
    assert marks["Nd2"]["status"] == "unattached"
    assert marks["Kf1"]["status"] == "unattached" and not marks["Kf1"]["node"]
    game = next(x for x in book["lines"] if x["title"].startswith("Smith"))
    sans, nid = [], game["root"]
    while nodes[nid]["children"]:
        nid = nodes[nid]["children"][0]
        sans.append(nodes[nid]["san"])
    assert sans[:10] == ["e4", "e5", "Nf3", "Nc6", "Bc4", "Nf6", "Ng5", "d5", "exd5", "Nxd5"]
    assert not [u for u in book["unattached"] if "does not reach" in (u["reason"] or "")
                and "Rd8" in u["text"]]


def test_note_under_a_diagram_of_the_game_itself_stays_out(tmp_path):
    """A diagram that shows the game's own position after 3.Bc4 (Black to
    move) and a note under it, "Black is afraid of 12.Ng5", that the game
    does not reach: the note is no line from the picture (that would play
    Ng5 for White in a position where Black is to move)."""
    fen = "r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R b KQkq - 3 3"
    w = _Writer()
    w.page(head=False)
    w.pg.insert_text((80, 120), "A Little Chess Book", fontname="tiro", fontsize=26)
    w.page()
    w.prose(n=3)
    w.mixed([("Smith - Jones, ", True), ("London 1901", False)])
    w.line("1.e4 e5 2.Nf3 Nc6 3.Bc4", bold=True)
    w.line("The bishop eyes the weak pawn on f7.", indent=8)
    w.picture(" ", caption=" ")
    w.line("Black is afraid of 12.Ng5 here.", indent=8)
    w.line("3...Bc5 4.c3 Nf6 5.d4 exd4", bold=True)
    w.line("1-0", bold=True)
    w.prose(until=H - 60)
    w.col(1)
    w.prose(until=H - 60)
    w.save(tmp_path / "little.pdf")
    book = build_book(tmp_path / "little.pdf", output_dir=tmp_path / "output",
                      books_dir=tmp_path / "books", diagram_fens={"p2-1": fen})
    marks = {m["raw"]: m for m in book["pages"][1]["marks"]}
    assert marks["Ng5"]["status"] == "unattached" and not marks["Ng5"]["node"]
    assert [x["title"] for x in book["lines"]] == ["Smith - Jones, London 1901"]


def test_analysis_after_the_game_goes_back_to_its_moves(tmp_path):
    """After the game's result, the analysis printed in the moves' font goes
    back to an earlier move of the game ("the right course was: 4...Bc5"):
    it starts from the position the game reached before that move, when its
    moves read there cleanly, rather than standing in no line because no
    diagram comes before it."""
    w = _Writer()
    w.page(head=False)
    w.pg.insert_text((80, 120), "A Little Chess Book", fontname="tiro", fontsize=26)
    w.page()
    w.prose(n=3)
    w.mixed([("Smith - Jones, ", True), ("London 1901", False)])
    for part in GAME_EN:
        w.line(part, bold=True)
        w.line("A natural move in this position.", indent=8)
    w.line("1-0", bold=True)
    w.line("Afterwards Jones showed that the right course was:", indent=8)
    w.line("4...Bc5 5.Nxf7 Bxf2+ 6.Kf1 Qe7", bold=True)
    w.line("with a wild game.", indent=8)
    w.prose(until=H - 60)
    w.col(1)
    w.prose(until=H - 60)
    w.save(tmp_path / "little.pdf")
    book = build_book(tmp_path / "little.pdf", output_dir=tmp_path / "output",
                      books_dir=tmp_path / "books")
    nodes = book["nodes"]
    marks = {m["raw"]: m for m in book["pages"][1]["marks"]}
    for raw in ("Bc5", "Bxf2+", "Kf1", "Qe7"):
        assert marks[raw]["status"] == "ok" and marks[raw]["node"], marks[raw]
    first = nodes[marks["Bc5"]["node"]]
    parent = nodes[first["parent"]]
    # from the position after 4.Ng5, Black to move
    assert parent["fen"].split()[:2] == [
        "r1bqkb1r/pppp1ppp/2n2n2/4p1N1/2B1P3/8/PPPP1PPP/RNBQK2R", "b"]
    game = next(x for x in book["lines"] if x["title"].startswith("Smith"))
    assert game["moves"] == 15


def _note_under_ending(tmp_path, note, readings=None, name="little.pdf"):
    """The little book of test_note_after_a_diagram_the_game_does_not_reach_
    starts_from_it, with the note printed under the ending's diagram given."""
    w = _Writer()
    w.page(head=False)
    w.pg.insert_text((80, 120), "A Little Chess Book", fontname="tiro", fontsize=26)
    w.page()
    w.prose(n=3)
    w.mixed([("Smith - Jones, ", True), ("London 1901", False)])
    w.line("1.e4 e5 2.Nf3 Nc6 3.Bc4 Nf6", bold=True)
    w.line("Years later the same opening led to this ending:", indent=8)
    w.picture(" ", caption=" ")
    w.line(note, indent=8)
    w.line("4.Ng5 d5 5.exd5 Nxd5", bold=True)
    w.line("1-0", bold=True)
    w.prose(until=H - 60)
    w.col(1)
    w.prose(until=H - 60)
    w.save(tmp_path / name)
    return build_book(tmp_path / name, output_dir=tmp_path / ("out-" + name),
                      books_dir=tmp_path / ("books-" + name), diagram_fens={"p2-1": ENDING_FEN},
                      readings=readings)


def test_one_move_or_a_doubtful_board_starts_no_line_under_a_diagram(tmp_path):
    """A note under a diagram starts a line from it only when its moves prove
    the board: one move does not ("Now 30.Rd8+ wins"), and two do not where
    the reading of the picture is doubtful (a square misread that the moves
    do not touch would pass unseen); two moves on a confident reading do."""
    sure = {"p2-1": {"fen": ENDING_FEN, "confidence": 0.95, "doubtful": [], "turn": "w",
                     "turn_from": "default"}}
    doubt = {"p2-1": {"fen": ENDING_FEN, "confidence": 0.02, "doubtful": ["f2", "a1"],
                      "turn": "w", "turn_from": "default"}}
    book = _note_under_ending(tmp_path, "Now 30.Rd8+ wins a pawn at once.", sure, "one.pdf")
    marks = {m["raw"]: m for m in book["pages"][1]["marks"]}
    assert marks["Rd8+"]["status"] == "unattached" and not marks["Rd8+"]["node"]
    book = _note_under_ending(tmp_path, "Now 30.Rd8+ Kh7 wins a pawn.", doubt, "doubt.pdf")
    marks = {m["raw"]: m for m in book["pages"][1]["marks"]}
    assert marks["Rd8+"]["status"] == "unattached" and not marks["Rd8+"]["node"]
    assert marks["Kh7"]["status"] == "unattached" and not marks["Kh7"]["node"]
    book = _note_under_ending(tmp_path, "Now 30.Rd8+ Kh7 wins a pawn.", sure, "sure.pdf")
    marks = {m["raw"]: m for m in book["pages"][1]["marks"]}
    assert marks["Rd8+"]["status"] == "ok" and marks["Kh7"]["status"] == "ok"


def test_note_under_a_diagram_of_the_move_just_printed_stays_out(tmp_path):
    """A note of the game gives "29.Qxh5 Rf8 30.Qg4 Rf6" (moves its line
    does not reach) and then a diagram with no side printed, which shows the position
    after 30...Rf6; the note under it, "30...Rf5 31.Qh4 h5", is an
    alternative to 30...Rf6 and starts from the position before it, not from
    the picture (where it would move the rook from f6, with Black to move in
    a position where White is)."""
    fen = "6k1/5pp1/5r2/7p/6Q1/8/5PPP/6K1 w - - 0 1"
    w = _Writer()
    w.page(head=False)
    w.pg.insert_text((80, 120), "A Little Chess Book", fontname="tiro", fontsize=26)
    w.page()
    w.prose(n=3)
    w.mixed([("Smith - Jones, ", True), ("London 1901", False)])
    w.line("1.e4 e5 2.Nf3 Nc6 3.Bc4 Nf6", bold=True)
    w.line("Many moves later the game went 29.Qxh5 Rf8 30.Qg4 Rf6", indent=8)
    w.picture(" ", caption=" ")
    w.line("Better was 30...Rf5 31.Qh4 Kh7 with chances.", indent=8)
    w.line("4.Ng5 d5 5.exd5 Nxd5", bold=True)
    w.line("1-0", bold=True)
    w.prose(until=H - 60)
    w.col(1)
    w.prose(until=H - 60)
    w.save(tmp_path / "little.pdf")
    book = build_book(tmp_path / "little.pdf", output_dir=tmp_path / "output",
                      books_dir=tmp_path / "books", diagram_fens={"p2-1": fen},
                      readings={"p2-1": {"fen": fen, "confidence": 1.0, "doubtful": [],
                                         "turn": "w", "turn_from": "default"}})
    marks = {m["raw"]: m for m in book["pages"][1]["marks"]}
    for raw in ("Rf5", "Qh4", "Kh7"):
        assert marks[raw]["status"] != "ok" and not marks[raw]["node"], marks[raw]


def test_analysis_after_the_game_shows_no_green_after_a_failed_move(tmp_path):
    """Analysis after the game's result that starts from an earlier move of
    the game (test_analysis_after_the_game_goes_back_to_its_moves) holds a
    move that reads nowhere ("14...h4": the pawn cannot get there), after
    more moves than a start is tested with: the move filled in for it is a
    guess, and the moves after it are not shown as read."""
    w = _Writer()
    w.page(head=False)
    w.pg.insert_text((80, 120), "A Little Chess Book", fontname="tiro", fontsize=26)
    w.page()
    w.prose(n=3)
    w.mixed([("Smith - Jones, ", True), ("London 1901", False)])
    for part in GAME_EN:
        w.line(part, bold=True)
        w.line("A natural move in this position.", indent=8)
    w.line("1-0", bold=True)
    w.line("Afterwards Jones showed that the right course was:", indent=8)
    w.line("4...Bc5 5.Nxf7 Bxf2+ 6.Kf1 Qe7 7.Nxh8 d5 8.exd5", bold=True)
    w.line("Nd4 9.c3 Bg4 10.Qa4+ Kf8 11.cxd4 Bxd4 12.h3", bold=True)
    w.line("Bh5 13.Nc3 Re8 14.d3 h4 15.Bb5 a6 16.Bd2", bold=True)
    w.line("with a wild game.", indent=8)
    w.prose(until=H - 60)
    w.col(1)
    w.prose(until=H - 60)
    w.save(tmp_path / "little.pdf")
    book = build_book(tmp_path / "little.pdf", output_dir=tmp_path / "output",
                      books_dir=tmp_path / "books")
    marks = {m["raw"]: m for m in book["pages"][1]["marks"]}
    for raw in ("Bc5", "Bxf2+", "Kf1", "Qe7"):
        assert marks[raw]["status"] == "ok" and marks[raw]["node"], marks[raw]
    assert marks["h4"]["status"] == "failed"
    for raw in ("Bb5", "a6", "Bd2"):
        assert marks[raw]["status"] != "ok", marks[raw]


def test_misprinted_move_number_confirmed_by_the_next_number(tmp_path):
    """The game's next move is printed with a number one digit off ("4...h6"
    for 8...h6, a move legal at both places) and the moves after it go on
    with the right numbers ("9.h3"): the game goes on with it, rather than
    taking it as a variation at move 4 and losing the moves after it."""
    w = _Writer()
    w.page(head=False)
    w.pg.insert_text((80, 120), "A Little Chess Book", fontname="tiro", fontsize=26)
    w.page()
    w.prose(n=3)
    w.mixed([("Smith - Jones, ", True), ("London 1901", False)])
    w.line("1.e4 e5 2.Nf3 Nc6 3.Bb5 a6 4.Ba4 Nf6", bold=True)
    w.line("5.O-O Be7 6.Re1 b5 7.Bb3 d6 8.c3", bold=True)
    w.line("The usual position of the Spanish game.", indent=8)
    w.line("4...h6 9.h3 Na5 10.Bc2 c5", bold=True)
    w.line("1-0", bold=True)
    w.prose(until=H - 60)
    w.col(1)
    w.prose(until=H - 60)
    w.save(tmp_path / "little.pdf")
    book = build_book(tmp_path / "little.pdf", output_dir=tmp_path / "output",
                      books_dir=tmp_path / "books")
    nodes = book["nodes"]
    game = next(x for x in book["lines"] if x["title"].startswith("Smith"))
    sans, nid = [], game["root"]
    while nodes[nid]["children"]:
        nid = nodes[nid]["children"][0]
        sans.append(nodes[nid]["san"])
    assert sans[14:] == ["c3", "h6", "h3", "Na5", "Bc2", "c5"], sans
    marks = {m["raw"]: m for m in book["pages"][1]["marks"]}
    assert marks["Bc2"]["status"] == "ok"


def test_game_goes_on_from_the_diagram_after_a_box(tmp_path):
    """A game whose text lacks Black's third move goes on from the diagram
    printed after 3.Bc4 (the picture shows 3...Bc5), even when a box that
    reads as a heading ("QUESTION", as a scanned book's shaded box of a
    question reads) stands between the diagram and the game's next move:
    the print's rule is that the game goes on from the diagram printed
    before its next move. 4.c3 finds its start there, and the notes
    hanging from it are read."""
    w = _Writer()
    w.page(head=False)
    w.pg.insert_text((80, 120), "A Little Chess Book", fontname="tiro", fontsize=26)
    w.page()
    w.prose(n=3)
    w.mixed([("Smith - Jones, ", True), ("London 1901", False)])
    w.line("1.e4 e5 2.Nf3 Nc6 3.Bc4", bold=True)
    w.line("Both sides develop their pieces.", indent=8)
    w.picture("12")
    w.line("The bishops face each other on the long diagonals.", indent=8)
    w.line("QUESTION", bold=True, size=11, x=COLS[0] + 40)
    w.line("Why did Black not play the sharper knight move?", indent=8)
    w.line("4.c3 Nf6 5.d4 exd4 6.cxd4 Bb4+", bold=True)
    w.line("Or 5.d3 d6 with a slow game.", indent=8)
    w.line("1-0", bold=True)
    w.prose(until=H - 60)
    w.col(1)
    w.prose(until=H - 60)
    w.save(tmp_path / "little.pdf")
    book = build_book(tmp_path / "little.pdf", output_dir=tmp_path / "output",
                      books_dir=tmp_path / "books", diagram_fens={"p2-1": GIUOCO_FEN})
    nodes = book["nodes"]
    marks = {m["raw"]: m for m in book["pages"][1]["marks"]}
    for raw in ("c3", "d4", "exd4", "cxd4", "Bb4+", "d3", "d6"):
        m = marks[raw]
        assert m["status"] == "ok" and m["node"], (m, book["unattached"])
    frag = [x for x in book["lines"] if x["start_fen"] == GIUOCO_FEN]
    assert frag, [(x["title"], x["start_fen"]) for x in book["lines"]]
    ids = main_line(book, frag[0])
    assert sans(book, ids) == ["c3", "Nf6", "d4", "exd4", "cxd4", "Bb4+"]
    assert nodes[marks["d3"]["node"]]["parent"] == ids[1]


def test_game_does_not_skip_its_unread_moves_after_a_diagram(tmp_path):
    """When the game's first moves after the diagram find no place (here
    "4.Qxh7", which cannot be played there, as a badly read move would), its
    later moves do not go on from the diagram: they would skip the moves
    between it and them and read from a position the book does not show."""
    w = _Writer()
    w.page(head=False)
    w.pg.insert_text((80, 120), "A Little Chess Book", fontname="tiro", fontsize=26)
    w.page()
    w.prose(n=3)
    w.mixed([("Smith - Jones, ", True), ("London 1901", False)])
    w.line("1.e4 e5 2.Nf3 Nc6 3.Bc4", bold=True)
    w.line("Both sides develop their pieces.", indent=8)
    w.picture("12")
    w.line("The bishops face each other on the long diagonals.", indent=8)
    w.line("QUESTION", bold=True, size=11, x=COLS[0] + 40)
    w.line("Why did Black not play the sharper knight move?", indent=8)
    w.line("4.Qxh7", bold=True)
    w.line("A surprising idea that the reader should look at closely.", indent=8)
    w.line("5.d3 a6 6.O-O d6 7.a4", bold=True)
    w.line("1-0", bold=True)
    w.prose(until=H - 60)
    w.col(1)
    w.prose(until=H - 60)
    w.save(tmp_path / "little.pdf")
    book = build_book(tmp_path / "little.pdf", output_dir=tmp_path / "output",
                      books_dir=tmp_path / "books", diagram_fens={"p2-1": GIUOCO_FEN})
    marks = {m["raw"]: m for m in book["pages"][1]["marks"]}
    for raw in ("d3", "a6", "O-O", "d6"):
        assert marks[raw]["status"] != "ok", (marks[raw], [x["title"] for x in book["lines"]])
    assert not [x for x in book["lines"] if x["start_fen"] == GIUOCO_FEN]


# the position after 4.c3 Nf6 5.d3 a6 6.O-O from GIUOCO_FEN, as a board
# reading gives it: the side to move is not printed, and White is the default
CASTLED_FEN = "r1bqk2r/1ppp1ppp/p1n2n2/2b1p3/2B1P3/2PP1N2/PP3PPP/RNBQ1RK1 w kq - 0 1"


def test_game_goes_on_from_a_diagram_among_its_unplaced_moves(tmp_path):
    """The game's moves after a diagram whose earlier moves found no place
    are not lost with them. Here the text lacks White's fourth move (4.c3,
    as a badly read move would be), so the run from 4...Nf6 has no position
    to start from: the diagram before it shows the position after 3...Bc5.
    A second diagram printed among its moves, after 6.O-O, shows the
    position, and the moves after it ("6...d6 7.a4") go on from there. The side to move is the one their
    number gives (6...d6: Black), not the board reading's default; the notes
    to them are read as well."""
    w = _Writer()
    w.page(head=False)
    w.pg.insert_text((80, 120), "A Little Chess Book", fontname="tiro", fontsize=26)
    w.page()
    w.prose(n=3)
    w.mixed([("Smith - Jones, ", True), ("London 1901", False)])
    w.line("1.e4 e5 2.Nf3 Nc6 3.Bc4 Bc5", bold=True)
    w.line("Both sides develop their pieces.", indent=8)
    w.picture("12")
    w.line("The bishops face each other on the long diagonals.", indent=8)
    w.line("4...Nf6 5.d3 a6 6.O-O", bold=True)
    w.picture("", caption="")
    w.line("6...d6 7.a4 Ba7 8.h3", bold=True)
    w.line("Or 7...Bg4 8.Nbd2 with a quiet game.", indent=8)
    w.line("1-0", bold=True)
    w.prose(until=H - 60)
    w.col(1)
    w.prose(until=H - 60)
    w.save(tmp_path / "little.pdf")
    book = build_book(tmp_path / "little.pdf", output_dir=tmp_path / "output",
                      books_dir=tmp_path / "books",
                      diagram_fens={"p2-1": GIUOCO_FEN, "p2-2": CASTLED_FEN})
    nodes = book["nodes"]
    marks = {}
    for m in book["pages"][1]["marks"]:
        marks.setdefault(m["raw"], m)
    for raw in ("Nf6", "d3", "a6"):
        assert marks[raw]["status"] != "ok", marks[raw]
    frag = [x for x in book["lines"] if x["start_fen"].split(" ")[:2] == CASTLED_FEN.split(" ")[:1] + ["b"]]
    assert frag, [(x["title"], x["start_fen"]) for x in book["lines"]]
    ids = main_line(book, frag[0])
    assert sans(book, ids) == ["d6", "a4", "Ba7", "h3"]
    for raw in ("d6", "a4", "Ba7", "h3", "Bg4", "Nbd2"):
        m = marks[raw]
        assert m["status"] == "ok" and m["node"], (m, book["unattached"])
    assert nodes[marks["Bg4"]["node"]]["parent"] == ids[1]



# the Ruy Lopez after 3...a6 (the book printed 3.Bc4 for 3.Bb5), as a board
# reading gives it (White to move by default)
RUY_FEN = "r1bqkbnr/1ppp1ppp/p1n5/1B2p3/4P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 0 1"


def _sure(*fens):
    return {did: {"fen": fen, "confidence": 0.95, "doubtful": [], "turn": "w",
                  "turn_from": "default", "flipped": False} for did, fen in fens}


def _misprinted_game(tmp_path, after):
    w = _Writer()
    w.page(head=False)
    w.pg.insert_text((80, 120), "A Little Chess Book", fontname="tiro", fontsize=26)
    w.page()
    w.prose(n=3)
    w.mixed([("Smith - Jones, ", True), ("London 1901", False)])
    w.line("1.e4 e5 2.Nf3 Nc6 3.Bc4 a6", bold=True)
    w.line("Black asks the bishop at once where it is going.", indent=8)
    w.picture("12")
    w.line("The bishop keeps its diagonal.", indent=8)
    w.line(after, bold=True)
    w.line("1-0", bold=True)
    w.prose(until=H - 60)
    w.col(1)
    w.prose(until=H - 60)
    w.save(tmp_path / "little.pdf")


def test_game_goes_on_from_a_sure_diagram_it_does_not_reach(tmp_path):
    """A line that reads but has gone wrong (here the book misprints 3.Bb5 as
    3.Bc4, which is legal) runs on past the diagram that shows the true
    position: the diagram, read surely, shows the bishop on b5, and the moves
    printed after it ("4.Ba4 Nf6 5.O-O Be7 6.Re1 b5 7.Bb3 d6") read cleanly
    from it but not from the line (no bishop of c4 reaches a4). The game goes
    on from the diagram, and the line's moves before it, which no diagram
    confirms, are doubtful (not green): one of them is wrong."""
    _misprinted_game(tmp_path, "4.Ba4 Nf6 5.O-O Be7 6.Re1 b5 7.Bb3 d6")
    book = build_book(tmp_path / "little.pdf", output_dir=tmp_path / "output",
                      books_dir=tmp_path / "books", diagram_fens={"p2-1": RUY_FEN},
                      readings=_sure(("p2-1", RUY_FEN)))
    marks = {}
    for m in book["pages"][1]["marks"]:
        marks.setdefault(m["raw"], m)
    frag = [x for x in book["lines"] if x["start_fen"].split(" ")[0] == RUY_FEN.split(" ")[0]]
    assert frag, [(x["title"], x["start_fen"]) for x in book["lines"]]
    assert sans(book, main_line(book, frag[0])) == ["Ba4", "Nf6", "O-O", "Be7", "Re1", "b5",
                                                    "Bb3", "d6"]
    for raw in ("Ba4", "Nf6", "O-O", "Be7", "Re1", "b5", "Bb3", "d6"):
        assert marks[raw]["status"] == "ok" and marks[raw]["node"], marks[raw]
    for raw in ("Bc4", "a6"):
        assert marks[raw]["status"] != "ok", marks[raw]
    # (the diagram contradicts no move before the first that moves to c4 or b5)
    for raw in ("e4", "e5", "Nf3"):
        assert marks[raw]["status"] == "ok", marks[raw]


def test_line_ignores_a_sure_diagram_its_moves_do_not_read_from(tmp_path):
    """A diagram read surely that shows another position than the line (here
    the Ruy Lopez after a game that does reach 3.Bc4 a6) does not overrule
    the line when the moves printed after it do not read from it ("4.Bxf7+"
    needs the bishop of c4): the line goes on, green, and stays whole."""
    _misprinted_game(tmp_path, "4.Bxf7+ Kxf7 5.Nxe5+ Nxe5 6.d4 Nc6")
    book = build_book(tmp_path / "little.pdf", output_dir=tmp_path / "output",
                      books_dir=tmp_path / "books", diagram_fens={"p2-1": RUY_FEN},
                      readings=_sure(("p2-1", RUY_FEN)))
    marks = {}
    for m in book["pages"][1]["marks"]:
        marks.setdefault(m["raw"], m)
    assert not [x for x in book["lines"] if x["start_fen"].split(" ")[0] == RUY_FEN.split(" ")[0]]
    game = [x for x in book["lines"] if x["kind"] == "game"]
    assert sans(book, main_line(book, game[0]))[4:] == ["Bc4", "a6", "Bxf7+", "Kxf7", "Nxe5+",
                                                        "Nxe5", "d4", "Nc6"]
    for raw in ("Nc6", "a6", "Bxf7+", "Kxf7", "Nxe5+", "d4"):
        assert marks[raw]["status"] == "ok" and marks[raw]["node"], marks[raw]


ADAMS_GAME = ["1.e4 c5 2.Nf3 d6 3.d4 cxd4 4.Nxd4 Nf6", "5.Nc3 a6 6.Be3 e6 7.Be2 Qc7",
              "8.Qd2 b5 9.a3 Bb7 10.f3 Nc6", "11.O-O-O b4 12.axb4 Nxb4 13.g4 Be7",
              "14.g5 Nd7 15.h4 Nc5 16.Kb1 Rb8", "17.h5 O-O 18.g6 Bf6 19.Rdg1 Na8",
              "20.gxh7+ Kh8"]


def test_late_misprint_does_not_reread_a_clear_early_move(tmp_path):
    """Adams - Kasparov, Linares 2005, in an OCR text with 19...Ba8 read "Na8"
    (as the Art of Planning's OCR gives it): no knight reaches a8, but one from c5
    could reach a6 had the a-pawn gone to a5, so a reading of the clear
    "5...a6" as a5, set aside thirty moves before, came back to explain the
    misprint, and the game read wrongly from its fifth move. A reading that
    lost on the token it parted at does not come back so: 5...a6 is read as
    printed, and the moves after it as well."""
    w = _Writer()
    w.page(head=False)
    w.pg.insert_text((80, 120), "A Little Chess Book", fontname="tiro", fontsize=26)
    w.page()
    w.prose(n=3)
    w.mixed([("Adams - Kasparov, ", True), ("Linares 2005", False)])
    for part in ADAMS_GAME:
        w.line(part, bold=True)
    w.line("0-1", bold=True)
    w.prose(until=H - 60)
    w.col(1)
    w.prose(until=H - 60)
    w.doc.set_metadata({"producer": OCR_PRODUCER})      # an OCR text: squares may be misread
    w.save(tmp_path / "little.pdf")
    book = build_book(tmp_path / "little.pdf", output_dir=tmp_path / "output",
                      books_dir=tmp_path / "books")
    nodes = book["nodes"]
    game = line_titled(book, "Adams - Kasparov")
    got = sans(book, main_line(book, game))
    assert got[9] == "a6", got
    marks = {m["raw"]: m for m in book["pages"][1]["marks"]}
    assert marks["a6"]["status"] == "ok"
    for raw in ("Be3", "Nxb4", "Kb1", "Rdg1"):
        assert marks[raw]["status"] == "ok" and nodes[marks[raw]["node"]]["san"] == raw


# a game with Black's sixth move missing from the text ("6.Nb3 7.Qe2")
LOST_REPLY = ["1.e4 c5 2.Nf3 e6 3.d4 cxd4", "4.Nxd4 a6 5.Bd3 Bc5", "6.Nb3 7.Qe2 d6 8.Be3 Nf6",
              "9.Bxa7 Rxa7"]
LOST_PRINTED = {"Qe2": (7, False), "d6": (7, True), "Be3": (8, False), "Nf6": (8, True),
                "Bxa7": (9, False), "Rxa7": (9, True)}


def test_printed_numbers_anchor_the_line(tmp_path):
    """A move lost from the text does not shift the moves after it: 7.Qe2 is
    never read as Black's sixth move, d6 as Black's sixth, nor 9...Rxa7 as
    8...Ra7; the moves after the gap are read at their printed numbers, or
    not at all."""
    pdf = make_book(tmp_path / "lost.pdf", game=LOST_REPLY)
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    ids = main_line(book, line_titled(book, "Smith - Jones"))
    assert sans(book, ids[:11]) == ["e4", "c5", "Nf3", "e6", "d4", "cxd4", "Nxd4", "a6", "Bd3",
                                    "Bc5", "Nb3"]
    assert all(book["nodes"][i]["status"] == "ok" for i in ids[:11])
    nodes = [book["nodes"][i] for i in ids]
    out_of_step = [(n["number"], n["black"], n["raw"], n["san"]) for n in nodes
                   if n["raw"] in LOST_PRINTED and n["san"]
                   and (n["number"], n["black"]) != LOST_PRINTED[n["raw"]]]
    assert out_of_step == []


def test_excluded_page_has_no_lines(tmp_path):
    pdf = make_book(tmp_path / "little.pdf")
    sel = tmp_path / "books" / "little" / "selection.json"
    sel.parent.mkdir(parents=True)
    sel.write_text(json.dumps({"pages": {"exclude": [[1, 2], [4, 4]]}}), encoding="utf-8")
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    assert not any(x["page"] == 4 for x in book["lines"])
    assert book["pages"][3]["selected"] is False and book["pages"][3]["marks"] == []
    assert book["selection_from_file"] is True


def test_pgn_files(little):
    tmp, _, book = little
    rep = pgnout.write_pgn(book, tmp / "pgn")
    assert rep[1]["problems"] == [] and rep[1]["games"] >= 2
    text = (tmp / "pgn" / "ch01.pgn").read_text(encoding="utf-8")
    stream = io.StringIO(text)
    games = []
    while True:
        g = chess.pgn.read_game(stream)
        if g is None:
            break
        games.append(g)
    smith = next(g for g in games if g.headers["White"] == "Smith")
    assert smith.headers["Black"] == "Jones" and smith.headers["Site"] == "London"
    assert smith.headers["Date"] == "1901.??.??" and smith.headers["Result"] == "1-0"
    board = smith.board()
    got = []
    for mv in smith.mainline_moves():
        got.append(board.san(mv))
        board.push(mv)
    assert got == MAIN_SAN
    assert "SetUp" not in smith.headers
    nf6 = smith.next()
    for _ in range(5):
        nf6 = nf6.next()
    assert nf6.comment.startswith("Better is 3...Bc5")
    assert [v.san() for v in nf6.parent.variations] == ["Nf6", "Bc5"]
    # waiting lines are counted, not written
    assert rep[1]["waiting"] == sum(1 for x in book["lines"] if x["status"] == "waiting")


def test_pgn_setup_tags(tmp_path):
    pdf = make_book(tmp_path / "little.pdf")
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books",
                      diagram_fens={"p5-1": ENDING_FEN})
    line = line_titled(book, "Diagram 12")
    game = pgnout.line_game(book, line)
    assert game.headers["SetUp"] == "1" and game.headers["FEN"] == ENDING_FEN
    assert [game.board().san(m) for m in list(game.mainline_moves())[:1]] == ["Rd8+"]


def test_helpers():
    assert display_title("SOLUTIONS TO FUN EXERCISES") == "Solutions to Fun Exercises"
    assert display_title("1. THE OPENING AND ITS TASKS") == "1. The Opening and Its Tasks"
    h = parse_game_header("Alekhine - N.N., New York (simul) 1924")
    assert (h["white"], h["black"], h["site"], h["year"]) == ("Alekhine", "N.N.", "New York", "1924")


# ------------------------------------------------------------------ the Primer

primer = pytest.mark.skipif(not PDF.exists(), reason="primer.pdf is not in the project folder")


@pytest.fixture(scope="module")
def pbook(tmp_path_factory):
    out = tmp_path_factory.mktemp("primer_out")
    return build_book(PDF, output_dir=out)


@primer
def test_primer_counts(pbook):
    st = pbook["stats"]
    print(json.dumps({k: st[k] for k in ("lines", "games", "fragments", "line_status", "moves",
                                         "variations", "unattached", "waiting", "seconds")}))
    # board reading (Stage 3) gives most diagram lines their starting position
    assert st["lines"] > 400 and st["waiting"] < 60
    decoded = st["lines"] - st["line_status"].get("waiting", 0)
    assert decoded >= 600 and st["line_status"]["ok"] >= 350
    m = st["moves"]
    read = m["ok"] + m["guessed"] + m["ambiguous"]
    assert read >= 9000 and m["failed"] <= 0.06 * read
    assert st["variations"] > 1000
    assert st["seconds"] < 240
    # the book's figurine junk was learnt: the knight's "\x18" among others
    learnt = {(g["junk"], g["piece"]) for g in pbook["glyphs"]}
    assert ("\x18", "N") in learnt and ("\x1b", "Q") in learnt


@primer
def test_primer_front_matter_is_left_out(pbook):
    assert not any(x["page"] <= 13 for x in pbook["lines"])
    assert all(not p["marks"] for p in pbook["pages"][:13])


@primer
def test_primer_short_game(pbook):
    g = next(x for x in pbook["lines"] if x["page"] == 30 and x["title"] == "Short Games 1")
    assert sans(pbook, main_line(pbook, g)) == ["f4", "e5", "g3", "exf4", "gxf4", "Qh4#"]
    assert g["status"] == "ok" and g["kind"] == "game"


@primer
def test_primer_page_250(pbook):
    lines = {x["title"]: x for x in pbook["lines"] if x["page"] == 250}
    fy = lines["Fine -Yudovich, Moscow 1937"]
    assert (fy["diagram"], fy["kind"]) == ("p250-1", "game")
    # the diagram's position was read, so the game no longer waits for it
    assert fy["status"] != "waiting" and fy["start_fen"]
    assert not any(w["line"] == fy["id"] for w in pbook["waiting"])
    frag = next(x for x in lines.values() if x["start_fen"] == chess.STARTING_FEN)
    ids = main_line(pbook, frag)
    assert sans(pbook, ids) == ["e4", "e5", "Nf3", "Nc6", "Bb5", "Nf6", "d3", "Ne7", "Nxe5", "c6"]
    assert all(pbook["nodes"][i]["status"] == "ok" for i in ids)
    root = pbook["nodes"][frag["root"]]
    assert root["comment"] == "This position arises after the opening moves"
    page = pbook["pages"][249]
    assert {m["node"] for m in page["marks"]} >= set(ids)


@primer
def test_primer_annotated_game(pbook):
    g = next(x for x in pbook["lines"] if x["title"].startswith("Alekhine - Sanchez"))
    nodes = pbook["nodes"]
    ids = main_line(pbook, g)
    assert sans(pbook, ids)[:6] == ["e4", "e6", "d4", "d5", "Nd2", "c5"]
    assert g["variations"] >= 5
    # "Better was 6...exd5": an alternative to Black's sixth move
    six = next(i for i in ids if nodes[i]["number"] == 6 and nodes[i]["black"])
    alts = [nodes[c]["san"] for c in nodes[nodes[six]["parent"]]["children"][1:]]
    assert "exd5" in alts
    assert "Better was 6...exd5." in nodes[six]["comment"]
    assert g["result"] == "1-0"


@primer
def test_primer_solutions_follow_circled_diagrams(pbook):
    sol = [x for x in pbook["lines"] if x["page"] == 397 and x["diagram"]]
    by_title = {}
    for x in sol:
        by_title.setdefault(x["title"], x["diagram"])
    # the two-movers' solutions 1 and 4 point at the first and fourth two-mover
    assert by_title["Solutions to Problems 1"] == "p379-1"
    assert by_title["Solutions to Problems 4"] == "p379-4"


@primer
def test_primer_nodes_are_consistent(pbook):
    nodes = pbook["nodes"]
    for line in pbook["lines"]:
        root = nodes[line["root"]]
        assert root["parent"] is None and root["line"] == line["id"]
    for nid, n in nodes.items():
        assert len(set(n["children"])) == len(n["children"])
        for c in n["children"]:
            assert nodes[c]["parent"] == nid
        if n["parent"] is None or n["status"] == "waiting":
            continue
        parent_fen = nodes[n["parent"]]["fen"]
        if n["san"] and parent_fen:
            b = chess.Board(parent_fen)
            b.push_san(n["san"])
            assert b.fen() == n["fen"], nid
        if n["raw"]:
            assert n["page"] and n["bbox"], nid
        else:
            # a gap: the book's text lacks this move, so nothing is printed for it
            assert n["status"] == "failed" and n["san"] is None and n.get("reason"), nid


@primer
def test_primer_pgn(pbook, tmp_path):
    rep = pgnout.write_pgn(pbook, tmp_path)
    assert all(r["problems"] == [] for r in rep.values())
    assert rep[7]["games"] >= 8
    assert sum(r["games"] for r in rep.values()) >= 50


def test_glyph_ending_in_digit_and_dot_stays_whole():
    """movetext fix: rook junk such as "'!1." ("'!1.c7" for Rc7) is one move,
    not a move followed by a glued move number "1."."""
    from chessbook.movetext import tokenize
    toks = [(t.kind, t.raw) for t in tokenize("23.%Yg7 '!1.£8 24.'!1.c7! %Yxc7")]
    assert toks == [("number", "23."), ("move", "%Yg7"), ("move", "'!1.£8"), ("number", "24."),
                    ("move", "'!1.c7!"), ("move", "%Yxc7")]
    # a real glued number still splits
    assert [t.raw for t in tokenize("9.\x18xd4t10.®c3")] == ["9.", "\x18xd4t", "10.", "®c3"]


def test_well_taught_symbols_get_no_eye():
    """A mark whose piece symbol the book taught well is "known" (the reader
    draws no eye on it); the symbol of "E:h7#" counts as known through the
    "E:" the book prints for the rook, and a symbol taught as two pieces is not."""
    from chessbook.assemble import _symbol_counts
    from chessbook.movetext import GlyphModel
    g = GlyphModel()
    g.learn([("i>", "K")] * 20 + [("E:", "R")] * 20 + [("W", "K")] * 8 + [("W", "Q")] * 5)
    marks = {40: [{"raw": "i>fl"}, {"raw": "E:h7#"}, {"raw": "Wf6"}, {"raw": "e4"}]}
    counts = _symbol_counts(marks, None, {}, g)
    assert set(counts) == {"i>", "E", "W"}
    assert [m.get("known", False) for m in marks[40]] == [True, True, False, False]


# ------------------------------------------------------------------ fixes after the audit

def test_rook_junk_is_not_white_space():
    """"\x1d" (OCR's rook) counts as white space for str.strip(); it must stay
    a piece glyph, so "\x1dg3!" is a rook move, not the pawn move g3."""
    from chessbook.movetext import parse_move_text
    assert {p["prefix"] for p in parse_move_text("\x1dg3!")} == {"\x1d"}


def test_glyph_that_includes_the_capture_mark():
    """Junk such as "h" printed for "Bx": once the book shows it on captures
    without an "x", a capture costs nothing and a quiet move costs more."""
    from chessbook.movetext import GlyphModel, decode, find_sequences
    g = GlyphModel()
    g.learn([("h", "B")] * 6)
    g.capture_counts["h"][True] += 6
    assert g.implies_capture("h")
    board = chess.Board("rn1qkbnr/ppp2p1p/3p2p1/4N3/2B1P1b1/2N5/PPPP1PPP/R1BQK2R b KQkq - 0 5")      # Legal's mate after 5.Nxe5
    (d,) = decode(board, find_sequences("5...hdl")[0].tokens, glyphs=g)
    assert d.san == "Bxd1"


def test_weak_glyph_does_not_move_the_printed_square():
    """Junk learnt once as a king ("l3") must not turn the printed h3 into h8."""
    from chessbook.movetext import GlyphModel, decode, find_sequences
    g = GlyphModel()
    g.learn([("l3", "K")] + [("\x18", "N")] * 20)
    board = chess.Board("6k1/5ppp/pb2p3/1p2P3/1P2bPnP/P1r5/1B4QP/R4R1K b - - 1 25")
    (d,) = decode(board, find_sequences("25...l3h3!")[0].tokens, glyphs=g)
    assert d.san == "Rh3" and d.status != "ok"


def test_no_move_is_invented_and_a_numbered_skip_keeps_the_side():
    from chessbook.movetext import decode, find_sequences
    toks = find_sequences("1.e4 e5 2.Nf3 3.Bb5 a6")[0].tokens
    decs = decode(chess.Board(), toks, insert=False)
    assert all(d.missing_before is None for d in decs)


def test_tokenizer_fixes():
    from chessbook.movetext import tokenize
    kinds = lambda t, lenient=False: [(x.kind, x.raw) for x in tokenize(t, lenient)]  # noqa: E731
    # a rank digit split from its move, and a move number whose dot was lost
    assert ("move", "i.xd 1") in kinds("7 ... i.xd 1 8.i.b5t c6")
    assert ("number", "5") in kinds("4.Bc4 \x18f6 5 \x1bb3 Bxf3")
    # "IJ" printed for "1." before a rook glyph
    assert kinds("IJ\x1dd2! Kf3")[:2] == [("number", "I"), ("move", "J\x1dd2!")]
    # junk where the numbering expects a move, in text set in the move font
    assert ("move", "gam") in kinds("16.b3 gam 17.i.b2 e5", lenient=True)
    assert ("move", "gam") not in kinds("16.b3 gam 17.i.b2 e5")
    assert ("other", ",") in kinds("1.\x14xc3t, 2.Wfxf5t", lenient=True)
    # a number after "Position" is not a move number
    assert ("number", "68.") not in kinds("as in Position 68. 1he stalemate")
    # a glyph split from its square
    assert ("move", "ttl d4") in kinds("9.i.xf3 ttl d4 10.cxd4")
    # a square split by OCR's space, with a sign, OCR's digit or the rest of a
    # long move after the rank; never in a text set in type
    assert kinds("1...Ng4-e 3+ 2.Kg2xh 3")[1] == ("move", "Ng4-e 3+")
    assert ("move", "Kf2-e l") in kinds("3.Kf2-e l Rh3-h1#")
    assert ("move", "ttlg 3-h5#") in kinds("3.ttlg 3-h5#", lenient=True)
    assert [x.raw for x in tokenize("1.Qh5-e 3+ Kd8", exact=True)][:2] == ["1.", "Qh5-e"]


def test_readable_comment_moves():
    from chessbook.assemble import readable_move
    from chessbook.movetext import GlyphModel
    g = GlyphModel()
    g.learn([("tLl", "N")] * 5 + [("Wf", "Q")] * 5)
    assert readable_move("tLlxf6t", g) == "Nxf6+"
    assert readable_move("Wfxd5t", g) == "Qxd5+"
    assert readable_move("cx:d4", g) == "cxd4"
    assert readable_move("c!L!f3t", g) is None        # junk the model does not know stays


def test_repeated_waiting_moves_merge_by_printed_square():
    from chessbook.assemble import _same_printed_move as same
    assert same("\x18xf6t", "tLlxf6t") and same("e4", "e4!")
    assert not same("gxf6", "\x1bxf6!!") and not same("exd5", "cxd5")


def test_stage1_split_move_number_is_not_a_label():
    import stage1_inspect as s1
    r = pymupdf.Rect(34, 315, 48, 328)
    assert s1.continues_as_move(r, [("17", r), ("• .ixf6t \x1bxf6", pymupdf.Rect(45, 315, 223, 328))])
    assert not s1.continues_as_move(r, [("17", r)])
    assert s1.LABEL_RE.match("b") is None and s1.LABEL_RE.match("14a")


def test_stacked_boards_get_their_own_ids():
    from chessbook import selection as sl
    pic = {"page": 79, "rect": [42, 84, 201, 520], "pixels": [1320, 3640], "label": "118",
           "partial": True, "tall": True,
           "boards": [{"rect": [42, 84, 201, 231], "label": "118", "partial": False},
                      {"rect": [42, 373, 201, 520], "label": "119", "partial": False}]}
    other = {"page": 79, "rect": [242, 84, 401, 231], "pixels": [1320, 1232], "label": "120",
             "partial": False, "tall": False}
    recs = sl.expand_boards([pic, other])
    assert sl.diagram_ids(recs) == ["p79-1a", "p79-1b", "p79-2"]
    assert [r["label"] for r in recs] == ["118", "119", "120"]
    s = sl.Selection({"diagrams": {"exclude": ["p79-1"]}})
    assert not s.diagram_selected("p79-1b") and s.diagram_selected("p79-2")


def test_small_square_corner_is_partial():
    from chessbook import selection as sl
    full = [{"page": 20 + i, "rect": [0, 0, 148, 148], "partial": False, "coords": [8, 8]}
            for i in range(5)]
    corner = {"page": 44, "rect": [0, 0, 75, 74], "partial": False, "coords": [4, 4]}
    small_whole = {"page": 45, "rect": [0, 0, 75, 74], "partial": False, "coords": [8, 0]}
    kinds = sl.picture_kinds(full + [corner, small_whole], 1)
    assert kinds["p44-1"] == "partial" and kinds["p45-1"] == "board"


@primer
def test_primer_audit_regressions(pbook):
    lines, nodes = pbook["lines"], pbook["nodes"]
    by = lambda start: next(x for x in lines if x["title"].startswith(start))  # noqa: E731
    # Rotlewi - Rubinstein ends with 25...Rh3 as printed
    rot = by("Rotlewi - Rubinstein")
    assert nodes[main_line(pbook, rot)[-1]]["san"] == "Rh3"
    # no move is ever supplied by the program; Capablanca - Kevitz stops at a gap
    assert pbook["stats"]["moves"]["inserted"] == 0
    cap = by("Capablanca - Kevitz")
    last = nodes[main_line(pbook, cap)[-1]]
    assert last["status"] == "failed" and last["san"] is None and "lacks" in last["reason"]
    # the Evans Gambit on page 359 reads as printed
    ev = next(x for x in lines if x["page"] == 359 and x["start_fen"] == chess.STARTING_FEN)
    assert sans(pbook, main_line(pbook, ev))[:8] == ["e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5",
                                                     "b4", "Bxb4"]
    # endings and problems do not read from the initial position
    assert not [x for x in lines if x["page"] in (127, 156, 165, 299)
                and x["start_fen"] == chess.STARTING_FEN]
    # "hdl" is Bxd1 in Short Games 6 and in Legal's mate
    for page in (31, 80):
        assert any(n["page"] == page and n["raw"].startswith("hdl") and n["san"] == "Bxd1"
                   for n in nodes.values())
    # Furman - Spassky reaches its last move
    fs = by("Furman - Spassky")
    assert nodes[main_line(pbook, fs)[-1]]["san"] == "Ne1" and fs["result"] == "0-1"
    # a game header without a place starts a game from the first move
    yud = by("Mikhail Yudovich - N.N.")
    assert yud["kind"] == "game" and yud["start_fen"] == chess.STARTING_FEN
    # every decoded move is labelled with the number and side of its position
    for n in nodes.values():
        if n["san"] and n["parent"] and nodes[n["parent"]]["fen"]:
            b = chess.Board(nodes[n["parent"]]["fen"])
            assert (n["number"], n["black"]) == (b.fullmove_number, b.turn == chess.BLACK)


@primer
def test_primer_diagrams_and_solutions(pbook):
    diag = {d["id"]: d for p in pbook["pages"] for d in p["diagrams"]}
    # move numbers split from their moves are not diagram labels
    assert diag["p253-2"]["label"] is None and diag["p253-3"]["label"] is None
    # stacked boards are diagrams of their own
    assert diag["p79-1a"]["label"] == "118" and diag["p79-1b"]["label"] == "119"
    assert diag["p290-1b"]["lines"]
    # small corners of a board are left out by default
    assert diag["p44-1"]["kind"] == "partial" and not diag["p44-1"]["selected"]
    # solutions that start with Black's move are solutions of their own
    titles = {x["title"] for x in pbook["lines"] if x["page"] == 211}
    assert {"Answers and Solutions 20", "Answers and Solutions 26",
            "Answers and Solutions 32"} <= titles
    two = {}
    for x in pbook["lines"]:                 # the two-movers come first on the page
        if x["page"] == 397:
            two.setdefault(x["title"], x["diagram"])
    assert two["Solutions to Problems 2"] == "p379-2" and two["Solutions to Problems 3"] == "p379-3"
    # Position 79: 1.Kf7 is the main line and the try 1.g6+ a variation
    d79 = next(x for x in pbook["lines"] if x["diagram"] == "p48-1")
    first = pbook["nodes"][pbook["nodes"][d79["root"]]["children"][0]]
    assert first["raw"].endswith("f7") and len(pbook["nodes"][d79["root"]]["children"]) == 2
    assert any(x["diagram"] == "p48-2" for x in pbook["lines"])


@primer
def test_primer_structure_fixes(pbook):
    secs = {c["index"]: [s["title"] for s in c["sections"]] for c in pbook["chapters"]}
    assert "1. CHECKMATE" in secs[2] and "PIN" in secs[3]
    assert any("(OR EIGHTH) RANK" in s and "CONQUE" in s for s in secs[3])
    assert len(secs[11]) == len(set(secs[11]))
    assert pbook["folio_offset"] == 1 and pbook["pages"][197]["folio"] == 197
    flohr = next(x for x in pbook["lines"] if x["title"].startswith("Flohr - Horowitz"))
    assert flohr["header"]["year"] == "1945"
    reasons = {u["reason"] for u in pbook["unattached"]}
    assert any("threat" in r for r in reasons)
    assert not any("no game or diagram before it" in r for r in reasons)


@primer
def test_primer_pgn_keeps_notes_out_of_the_score(pbook, tmp_path):
    rep = pgnout.write_pgn(pbook, tmp_path)
    assert all(r["problems"] == [] for r in rep.values())
    text = (tmp_path / "ch05.pgn").read_text(encoding="utf-8")
    games = []
    stream = io.StringIO(text)
    while True:
        g = chess.pgn.read_game(stream)
        if g is None:
            break
        games.append(g)
    fr = next(g for g in games if g.headers["White"] == "Fischer")
    board = fr.board()
    for mv in fr.mainline_moves():
        last = board.san(mv)
        board.push(mv)
    assert last == "Ne6"             # 11...Kxe6 12.Qd5+ is a note, not the game
    # a Capablanca game whose text lacks moves ends where the text stops
    # (board reading lets other Capablanca games of the chapter start from
    # their diagrams, so the chapter holds several)
    caps = [g for g in games if g.headers["White"] == "Capablanca"]
    assert any(g.headers["Result"] == "*" and "lacks" in g.end().comment for g in caps)
    assert all(g.headers["BookPage"] != g.headers["PDFPage"] for g in games)


# ---------------------------------------------------------------- the book's title
def _titled_pdf(tmp_path, meta_title="", title_lines=()):
    """A PDF with body text over a few pages; title_lines [(text, size, y)] on
    its first page."""
    doc = pymupdf.open()
    page = doc.new_page()
    for text, size, y in title_lines:
        page.insert_text((60, y), text, fontsize=size)
    for _ in range(3):
        p = doc.new_page()
        for k in range(30):
            p.insert_text((60, 60 + 20 * k), "White plays for the centre and Black for the wings.",
                          fontsize=10)
    doc.set_metadata({"title": meta_title})
    path = tmp_path / "some_file_name.pdf"
    doc.save(path)
    return pymupdf.open(path), path


def test_title_from_the_title_page(tmp_path):
    from chessbook.assemble import _book_title
    doc, path = _titled_pdf(tmp_path, title_lines=[
        ("Neil McDonald", 18, 80), ("THE ART OF", 28, 180), ("PLANNING IN CHESS", 28, 212),
        ("move by move", 18, 240), ("Contents", 30, 700)])
    # the largest type with the same size right below it, the subtitle close under them;
    # the author's name stands apart and "Contents" is a heading
    assert _book_title(doc, {}, path) == "The Art of Planning in Chess: Move by Move"


def test_title_from_the_pdf_without_converter_words(tmp_path):
    from chessbook.assemble import _book_title
    doc, path = _titled_pdf(tmp_path, meta_title="Microsoft Word - Ivanchuk-Kasparov, Linares 1991.doc",
                            title_lines=[("Big Words", 30, 100)])
    assert _book_title(doc, {}, path) == "Ivanchuk-Kasparov, Linares 1991"


def test_title_from_the_file_name(tmp_path):
    from chessbook.assemble import _book_title, _file_title
    doc, path = _titled_pdf(tmp_path)          # no recorded title, no title page
    assert _book_title(doc, {}, path) == "Some File Name"
    # an author's names before an article, and "Author - Title", are left out
    assert _file_title("lakdawala_cyrus_the_alekhine_defence_move_by_move") == \
        "The Alekhine Defence Move by Move"
    assert _file_title("Brunthaler, Heinz - My daily exercise 365 tactical tests") == \
        "My Daily Exercise 365 Tactical Tests"


def test_title_case():
    from chessbook.assemble import _title_case
    assert _title_case("THE ART OF PLANNING IN CHESS") == "The Art of Planning in Chess"
    assert _title_case("The King's Indian attack") == "The King's Indian Attack"
    # capitals and digits inside a word stay as printed
    assert _title_case("beating the 1 e4 e5 by McDonald") == "Beating the 1 e4 e5 by McDonald"


# ------------------------------------------------------------------ Lakdawala, The Alekhine Defence

ALEKHINE = ROOT / "corpus" / "alekhine.pdf"
alekhine = pytest.mark.skipif(not ALEKHINE.exists(), reason="corpus/alekhine.pdf is not in the project folder")


def _variation(book, root, *sans):
    """The node reached from root by the moves sans, each among the children."""
    nodes = book["nodes"]
    nid = root
    for san in sans:
        kids = {nodes[c]["san"]: c for c in nodes[nid]["children"]}
        assert san in kids, f"{san} is not among {list(kids)} after {nodes[nid]['san']}"
        nid = kids[san]
    return nid


@alekhine
def test_alekhine_page_13_bare_replies(tmp_path):
    """Page 13 prints Black's replies without their numbers after comments
    ("10.Nd3 Every swap helps Black, so White agrees to the loss of time and
    retreats. b5 11.Bb3 a5"): the 6.Nd2 variation reads through 15...Rad8,
    "Be6 7.Bc4" goes on with 6.Qf3, and "familiar with: Qxd4!" ends the
    7.c4? variation in its bracket. A bare move elsewhere that the moves do
    not confirm is an item with the move it follows, and the pencil's join
    places it there."""
    from chessbook import live
    state = {}
    book = build_book(ALEKHINE, output_dir=tmp_path, write=False, passes=1, boards=False,
                      shapes=False, state=state)
    game = next(L for L in book["lines"] if L["page"] == 13 and L["kind"] == "game")
    main = ["e4", "Nf6", "e5", "Nd5", "d4", "d6", "Nf3", "dxe5", "Nxe5", "c6"]
    c6 = _variation(book, game["root"], *main)
    nd2 = _variation(book, c6, "Nd2", "g6", "Ndf3", "Bg7", "Bc4", "O-O", "O-O", "Nd7", "Nd3",
                     "b5", "Bb3", "a5", "a3", "N7b6", "Nfe5", "Qc7", "Re1", "Bf5", "c3", "Rad8")
    assert book["nodes"][nd2]["number"] == 15 and book["nodes"][nd2]["status"] == "ok"
    b5 = _variation(book, c6, "Nd2", "g6", "Ndf3", "Bg7", "Bc4", "O-O", "O-O", "Nd7", "Nd3", "b5")
    assert book["nodes"][b5]["raw"] == "b5" and book["nodes"][b5]["black"]
    _variation(book, c6, "Qf3", "Be6", "Bc4", "g6", "O-O", "Bg7", "c3", "O-O", "Nd2", "c5")
    qxd4 = _variation(book, c6, "Qf3", "Be6", "c4", "Nb4", "Qc3", "Qxd4")
    assert book["nodes"][qxd4]["raw"] == "Qxd4!" and not book["nodes"][qxd4]["children"]
    # "Threat: Qxf7 mate!" stays text
    assert not [m for p in book["pages"] if p["page"] == 13 for m in p["marks"] if m["raw"].startswith("Qxf7")]
    assert not [u for u in book["unattached"] if u["page"] == 13 and "11.Bb3" in u["text"]]
    # the pencil's join of a bare move the moves did not confirm, on a real page
    # (of any chapter: the book holds a few)
    items = [u for u in book["unattached"] if u.get("after")]
    assert items, "no bare move stands in no line in the book"
    u = items[0]
    nodes = book["nodes"]
    target = next(n for n in nodes.values() if n.get("key") == u["after"])
    live.apply(state, book, {"connect": {u["key"]: {"after": u["after"]}}})
    nodes = book["nodes"]
    joined = next(n for n in nodes.values() if n.get("key") == u["key"])
    assert joined["corrected"] == "connected" and nodes[joined["parent"]].get("key") == target["key"]
    assert not [x for x in book["unattached"] if x["key"] == u["key"]]


def _long_note_book(path, tail):
    """A game with a long bracketed note: its variation 4.d3 Nf6 5.O-O, many
    lines of prose, and then tail, the moves that go on from the variation,
    printed so far from the bracket that the reader of the text no longer
    counts it open (Alekhine p55: "61.Kc4 ( ... ) 61...d1Q 62.b8Q+ Kh7")."""
    w = _Writer()
    w.page(head=False)
    w.pg.insert_text((80, 120), "A Little Chess Book", fontname="tiro", fontsize=26)
    w.page()
    w.prose(n=2)
    w.mixed([("Smith - Jones, ", True), ("London 1901", False)])
    w.line("1.e4 e5 2.Nf3 Nc6 3.Bc4 Bc5 4.c3 Nf6", bold=True)
    w.line("[ Quieter is 4.d3 Nf6 5.O-O when", indent=8)
    w.prose(n=26)
    w.line(tail, indent=8)
    w.line("with a slow game. ]")
    w.line("5.d4 exd4 6.cxd4 Bb4+ 7.Bd2", bold=True)
    w.line("1-0", bold=True)
    w.col(1)
    w.prose(until=H - 60)
    w.save(path)
    return path


def test_a_run_goes_on_from_the_variation_before_it_after_a_long_note(tmp_path):
    """A run that goes on from the variation printed just before it in the
    same note ("5...d6 6.c3 a6" after "4.d3 Nf6 5.O-O" and a page of prose)
    is placed after that variation, though the bracket the variation stands
    in is no longer counted open where the run is printed."""
    pdf = _long_note_book(tmp_path / "little.pdf", "5...d6 6.c3 a6")
    book = build_book(pdf, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    nodes = book["nodes"]
    marks = {}
    for pg in book["pages"]:
        for m in pg["marks"]:
            marks.setdefault(m["raw"], m)
    g = line_titled(book, "Smith - Jones")
    ids = main_line(book, g)
    assert sans(book, ids)[:9] == ["e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5", "c3", "Nf6", "d4"]
    for raw in ("d6", "a6"):
        m = marks[raw]
        assert m["status"] == "ok" and m["node"], (m, book["unattached"])
    castle = nodes[nodes[marks["d6"]["node"]]["parent"]]
    assert castle["san"] == "O-O" and nodes[castle["parent"]]["san"] == "Nf6"


def test_a_run_that_reads_after_two_variations_is_not_placed(tmp_path):
    """When the run reads as well after two variations printed before it, at
    different positions, the program does not choose between them."""
    w = _Writer()
    w.page(head=False)
    w.pg.insert_text((80, 120), "A Little Chess Book", fontname="tiro", fontsize=26)
    w.page()
    w.prose(n=2)
    w.mixed([("Smith - Jones, ", True), ("London 1901", False)])
    w.line("1.e4 e5 2.Nf3 Nc6 3.Bc4 Bc5 4.c3 Nf6", bold=True)
    # (both notes are closed before the run: an open "[" would place it)
    w.line("[ Quieter is 4.d3 Nf6 5.O-O ]", indent=8)
    w.prose(n=12)
    w.line("( or 4.d3 Nf6 5.h3 )", indent=8)
    w.prose(n=12)
    w.line("5...d6 6.c3 a6", indent=8)
    w.line("with a slow game.")
    w.line("5.d4 exd4 6.cxd4 Bb4+ 7.Bd2", bold=True)
    w.line("1-0", bold=True)
    w.col(1)
    w.prose(until=H - 60)
    w.save(tmp_path / "two.pdf")
    book = build_book(tmp_path / "two.pdf", output_dir=tmp_path / "output",
                      books_dir=tmp_path / "books")
    marks = {}
    for pg in book["pages"]:
        for m in pg["marks"]:
            marks.setdefault(m["raw"], m)
    assert marks["d6"]["status"] != "ok" or not marks["d6"]["node"], marks["d6"]
