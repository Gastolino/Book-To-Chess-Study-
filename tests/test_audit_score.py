"""The audit's score (tools/audit/score.py): which prints count as the move read.

Each case is a print as a text layer holds it, the position before it, and
the move the program read; the pages named show the move as printed.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "audit"))
import score  # noqa: E402

PRIMER = {"g": "R", "B:": "R", "E!": "R", "i.": "B", "'it>": "K", "Wf": "Q", "\x14": "K"}
GLYPHS = score.glyph_pieces({}, {j: {p: 10} for j, p in PRIMER.items()})


def fits(raw, san, fen, glyphs=GLYPHS):
    return score.agrees_here(raw, san, fen, glyphs)


def test_promotion_shows_no_square_after_its_sign():
    # the Primer p400 prints "3.c8=Q+": the queen's figurine and the check
    # ("Wft") are no square f1
    fen = "k3K3/2P4b/8/1p6/8/7B/8/1q6 w - - 0 3"
    assert fits("c8=Wft", "c8=Q+", fen)
    assert not fits("c8=Wft", "c8=N", fen)          # the junk names the queen
    assert score.agrees("e8=Q+", "e8=Q+") and not score.agrees("e8=R", "e8=Q")
    assert not score.agrees("d8=Q", "e8=Q")
    # a promotion's print is no piece's move (p211 prints "3.b8=Q", read as Bb8)
    assert not fits("b8='i'", "Bb8", "8/1P6/2k5/8/8/5B2/8/K7 w - - 0 3")
    assert score.agrees("Rd8=", "Rd8")              # an evaluation after a move


def test_glyph_table_whole_and_by_share():
    # a junk names a piece from three uses on, nine in ten of them that piece
    g = score.glyph_pieces({}, {"W": {"K": 87, "Q": 50}, "E!": {"R": 6}, "t[}": {"N": 2},
                                "'it>": {"K": 206}})
    assert g == {"E!": "R", "'it>": "K"}
    # a junk is looked up as the book prints it, apostrophes and all
    assert score.printed_junk("'ii'h1", 2) == "'ii'" and score.printed_junk("Wg3", 1) == "W"
    # without the state, book.json's short list
    assert score.glyph_pieces({"glyphs": [{"junk": "g", "piece": "R", "count": 306.0}]}) == {"g": "R"}


def test_junk_that_begins_with_a_letter():
    # the Primer p297 prints "3.Rc1" for "B:cl": "B:" is the rook's figurine
    assert fits("B:cl", "Rc1", "r7/3KPk2/2R5/8/8/8/8/8 w - - 3 3")
    # (p296 prints "1...Rb8+" for "B:bst": without the table, a king's move shows as well)
    assert fits("B:bst", "Rb8+", "8/4K3/1r6/8/2k5/8/4P3/R7 b - - 0 1")
    assert not fits("B:bs", "Rb8", "8/4K3/1r6/2k5/8/8/4P3/R7 b - - 0 1", glyphs={})
    assert not score.agrees("Bc1", "Rc1", GLYPHS)
    # p339 prints "20...Rxf7" for "gxf'7": "g" is the rook's, no pawn takes there
    fen = "2r2rk1/pp2bNpp/3q1n2/3n1RB1/3P4/1B5Q/PP4PP/3R2K1 b - - 0 20"
    assert fits("gxf'7", "Rxf7", fen)
    assert not fits("gxf'7", "Kxf7", fen)
    # ... and where a pawn takes there as well, the print does not tell
    assert not fits("gxf'6", "Rxf6", "6k1/8/5n2/6P1/8/8/8/5RK1 w - - 0 1")
    # a junk learnt with an apostrophe (p331 prints "3...Kf7" for "'it>t7")
    assert fits("'it>t7", "Kf7", "2r2rk1/1ppbq1p1/pb1p1p1p/3PpP2/6PP/2PP4/PP2Q1BK/R1B2R2 b - - 0 3")


def test_check_sign_chooses_among_the_twins():
    # the Primer p300 prints "3...Rc8+" for "f:kst": c5 or c8, and only Rc8 checks
    fen = "4K3/2r2P2/6k1/8/8/3R4/8/8 b - - 0 3"
    assert fits("f:kst", "Rc8+", fen)
    assert not fits("f:kst", "Rc5", fen)
    assert not fits("f:ks", "Rc8+", fen)            # no check sign: either square


def test_file_twins_need_a_second_witness():
    # the Primer p231 prints "43...Bb6+" for "i.h6t", Planning p125 "36 Nh4+" for "lbb4+"
    bishop = "7k/pp5p/8/b3p3/b1P1PpBn/2PP4/P6P/3N1NK1 b - - 2 43"
    assert fits("i.h6t", "Bb6+", bishop)
    assert not fits("i.h6", "Bb6+", bishop)
    assert fits("lbb4+", "Nh4+", "r7/4p2p/1p3pp1/3PPkb1/R7/5N1P/1R2KPP1/8 w - - 1 36", {"lb": "N"})
    # a capture mark bears nothing out: Planning p93 prints "38 Rxh6", read Rxb6
    assert not fits("l:txh6", "Rxb6", "2R5/3rkp2/1r1p1n1p/6p1/1R4PP/1B6/PP3P2/6K1 w - - 0 37", {})
    # c and e are no twins, whatever bears the move out: kia p35 prints
    # "18...Nxc5" (read Nxe5), the Primer p66 "2.Qe5+" (read Qc5+); kia p84
    # prints "28...Rxc5" for ":xes", which the print cannot tell from those
    assert not fits("ltlxc5", "Nxe5", "r3k2r/p1q2ppp/1pn1p3/2N1P3/2Pp1B1P/6P1/PP2QP2/3R1RK1 b kq - 0 18", {})
    assert not fits("Wfe5t", "Qc5+", "8/8/8/4Q3/8/5K2/6r1/6k1 w - - 2 2")
    assert not fits(":xes", "Rxc5", "8/5pkp/4b1p1/2Q5/pp2P3/P5PP/1Pr2PB1/3R2K1 b - - 0 28", {})
    # kia p95 prints "19 Nc3" where the program read Ne3, p308 "19 Nc6" (Ne5),
    # the Primer p271 "47.Kh4" for "b4" (right, but nothing bears it out)
    assert not fits("lbc6", "Ne5", "2rbqrk1/1bp2ppp/1pN1p3/p1n5/1P3B2/2P2QP1/P4PBP/3RR1K1 w - - 1 19", {})
    assert not fits("ct!.>b4", "Kh4", "6r1/6pp/kP2R3/6KP/6P1/8/8/8 w - - 1 47", {})
    # an "l" after another file letter than f is the first rank: Planning p104
    # prints "12 Qd1" (read Qd7), the Primer p400 "3.Nc1!!" (read Nc7)
    assert not fits("'ifdl", "Qd7", "r1bq1rk1/1pp2pbp/n4np1/p1P1p3/Q3P3/2N1BN1P/PP3PP1/3RKB1R w K - 2 12",
                    {"'if": "Q"})
    assert not fits("\x18cl!!", "Nc7", "4N1K1/8/5p1p/5B1k/5PpP/6P1/7r/r7 w - - 2 3", {"\x18": "N"})
    # a rank digit is never another digit (kia p271 prints "12 Nf1", read Nxf7)
    assert not fits("ltlf1", "Nxf7", "r2qnrk1/pp1nbppp/2p3b1/3pN3/4P1P1/3P3P/PPPN1PB1/R1B1QRK1 w - - 1 12", {})


def test_long_notation_names_the_square_left():
    # Brunthaler p124 prints "1...Qc5-f2" for ":ifc5-fl" (a rook reaches f7 too)
    fen = "3k3r/3r2p1/p3B2p/1pq2Q2/5P2/8/PPP3PP/2K1R3 b - - 0 1"
    assert fits(":ifc5-fl", "Qf2", fen, {})
    assert not fits(":ifc5-fl", "Rf7", fen, {})
    # p105 prints "1...Bd6-h2+" for ".id6-hH": the H is a rank and the check
    assert fits(".id6-hH", "Bh2+", "6k1/5p2/2Rb1Ppp/1q1P4/6P1/2Q4P/1r1B4/6K1 b - - 0 1", {})
    # p120 prints "2...Qd7-d3+" for "ifd7-dH", but Qd1 checks as well: not told apart
    assert not fits('"ifd7-dH', "Qd3+", "5k2/pp1q1pp1/8/2P1P3/2P2n1p/P4Q1P/1B3P1r/R4K2 b - - 2 2", {})
    # p136 prints "1...f4-f3+" for "f4-fl+": the queen's capture on f1 is no move from f4
    assert fits("f4-fl+", "f3+", "3r1b1k/pp4p1/2p1Qp2/5N2/PP2Pp2/2Pq4/5PKP/5R2 b - - 0 1", {})
    # p138 prints "1...Qg3-h3+" for "'Wg 3-hH": the junk is "'W", the queen's, not the king's "W"
    assert fits("'Wg 3-hH", "Qh3+", "2r3k1/p4pp1/1p2p2p/4P3/1P6/3r2q1/P4R2/BQ1R1K2 b - - 0 1",
                {"W": "K", "'W": "Q"})
    # p140 prints "1...Kg8xf8": no rook's capture from f7
    assert not fits("'1f;>g8xf'8", "Rxf8+", "5rk1/5R2/p2q4/1pnQ2Np/8/P1P5/1P4PP/7K w - - 1 2", {})


def test_glyph_for_a_piece_and_its_file():
    # kia p142 prints "37...Kf8" for "\x9e8": the font draws the king and the f
    # as one glyph, which the reading's table holds as the king's on the f-file
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from chessbook.movetext import GlyphModel
    model = GlyphModel()
    model.lig_counts["\x9e"][("K", 5)] = 10
    model.use_counts["\x9e"] = 10
    model.lig_counts["\x18"][("N", 5)] = 4          # junk printed with a file as a rule
    model.use_counts["\x18"] = 40
    model.lig_counts["ț"][("N", 3)] = 5        # the knight and the d: no f-file square
    model.use_counts["ț"] = 5
    counts = score.with_ligatures({}, model)
    assert counts == {(score.LIGATURE, "\x9e"): ("K", "f"), (score.LIGATURE, "ț"): ("N", "d")}
    g = score.glyph_pieces({}, counts)
    fen = "6k1/1r3pp1/3b4/4p3/1P1nP2P/6P1/R2B1P2/5BK1 b - - 0 37"
    assert fits("\x9e8", "Kf8", fen, g)
    assert not fits("\x9e8", "Bf8", fen, g) and not fits("\x9e8", "Kh8", fen, g)
    assert not fits("\x9e8", "Kf8", fen, {})        # the bishop reaches f8 as well
    # the Primer p77 prints "30...Rd1+" for "J\x1dM1t", p329 "16...Rf6" for "\xdfU6"
    g = score.glyph_pieces({}, {(score.LIGATURE, "J\x1dM"): ("R", "d"),
                                (score.LIGATURE, "\xdfU"): ("R", "f")})
    fen = "3r2k1/5ppp/8/8/8/8/5PPP/3QR1K1 b - - 0 30"
    assert fits("J\x1dM1t", "Rd1", fen, g) and not fits("J\x1dM1t", "Rd2", fen, g)
    assert not fits("J\x1dM1t", "Rxd1", fen, g)     # a capture prints its mark
    assert fits("\xdfU6", "Rf6", "3q1rk1/6pp/8/8/8/8/6PP/3Q1NK1 b - - 0 16", g)
    assert not fits("\xdfU6", "Rf6", "3q1rk1/6pp/8/8/8/8/6PP/3Q1NK1 b - - 0 16", {})


# --- the path the print gives a move (MISPLACED) -------------------------------
#
# Small readings made by hand: a book's nodes (the program's moves) and its
# pages' marks (the printed moves, in the order of the text), as book.json
# holds them.

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


def reading(moves, start=START):
    """moves, in the order of the text: (id, parent id or None, san or None,
    print, status, page, x, line); a move with san None is a failed one that
    the program passed over, with san "?Bc6" a failed one where it made Bc6. ("again", id, page, x, line) prints the move id
    once more. Each mark stands at x on its page's text line (line 0 at y
    100, line 1 at y 120, ...)."""
    import chess
    nodes = {"R": {"san": None, "fen": start, "parent": None, "children": [], "status": "root"}}
    rows = [r for r in moves if r[0] != "again"]
    while len(nodes) <= len(rows):          # a parent may be printed after its move
        for nid, parent, san, raw, status, page, x, line in rows:
            if nid in nodes or (parent or "R") not in nodes:
                continue
            par = nodes[parent or "R"]
            board = chess.Board(par["fen"])
            assumed = san[1:] if san and san.startswith("?") else None
            if san:
                board.push_san(assumed or san)
            nodes[nid] = {"san": None if assumed else san, "fen": board.fen(),
                          "parent": parent or "R", "children": [], "status": status,
                          "raw": raw, "page": page, "assumed": assumed}
            par["children"].append(nid)
    pages = {}
    for row in moves:
        if row[0] == "again":
            _, nid, page, x, line = row
        else:
            nid, page, x, line = row[0], row[5], row[6], row[7]
        n = nodes[nid]
        y = 100 + 20 * line
        key = f"{page}:{x},{y}:{n['raw']}"
        n.setdefault("key", key)
        pages.setdefault(page, []).append({"key": key, "bbox": [x, y, x + 20, y + 10],
                                           "node": nid, "status": n["status"], "raw": n["raw"]})
    return {"nodes": nodes,
            "pages": [{"page": p, "width": 600, "marks": pages[p], "diagrams": []}
                      for p in sorted(pages)]}


def classes(book, **kw):
    """score() of the reading, and each mark's class by its print and place."""
    det = {}
    out = score.score(book, detail=det, **kw)
    return out, {k.split(":", 2)[2] + "@" + k.split(":")[1]: v[:2] for k, v in det.items()}


def test_a_move_hung_from_a_move_printed_after_it_is_misplaced():
    # kia p214: a note's run hung under a move that the book prints two pages on
    book = reading([
        ("a", None, "e4", "e4", "ok", 1, 10, 0),
        ("b", "a", "e5", "e5", "ok", 1, 40, 0),
        ("v", "c", "Nc6", "Nc6", "ok", 1, 70, 1),       # printed before its parent
        ("w", "v", "Bb5", "Bb5", "ok", 1, 100, 1),
        ("c", "b", "Nf3", "Nf3", "ok", 2, 10, 0),
    ])
    out, cls = classes(book)
    assert cls["Nc6@70,120"] == ("misplaced", "order")
    assert cls["Bb5@100,120"] == ("misplaced", "order")    # and the moves after it
    assert cls["Nf3@10,100"] == ("read",)
    assert out["read"] == 3 and out["misplaced"] == 2 and out["wrong"] == 0
    # without the path check, the counts as before it
    assert score.score(book, path=False) == {"tokens": 5, "read": 5, "wrong": 0, "rate": 100.0}


def test_a_print_of_the_parent_right_before_the_move_witnesses_it():
    # kia p296 prints "b) 10 Qe2 Qe7 ..." before the game's own "9 e3 Bd6 10 Qe2"
    book = reading([
        ("a", None, "e4", "e4", "ok", 1, 10, 0),
        ("c", "b", "Nf3", "Nf3", "ok", 1, 40, 1),       # the note names the game's move
        ("v", "c", "Nc6", "Nc6", "ok", 1, 70, 1),       # and its own answer to it
        ("b", "a", "e5", "e5", "ok", 1, 10, 2),
        ("again", "c", 1, 40, 2),
    ])
    _, cls = classes(book)
    assert cls["Nc6@70,120"] == ("read",)
    # but a move hung from a print of another line is not witnessed so (kia p287
    # prints the plan "23...Qb7 ... 24 Rc2 and 25 Rec1", read as the game's 25.Rec1)
    book = reading([
        ("a", None, "e4", "e4", "ok", 1, 10, 0),
        ("p", "a", "c5", "c5", "ok", 1, 40, 0),         # the plan's line
        ("c", "b", "Nf3", "Nf3", "ok", 1, 70, 0),       # its "and 2 Nf3", read as the game's
        ("b", "a", "e5", "e5", "ok", 1, 10, 1),
        ("again", "c", 1, 40, 1),
    ])
    _, cls = classes(book)
    assert cls["Nf3@70,100"] == ("misplaced", "order")
    assert cls["Nf3@40,120"] == ("read",)


def test_a_move_hung_from_a_move_inside_closed_brackets_is_misplaced():
    # kia p275: "(... 15 d4 c3! when 16 Bxc3 ...) 15...Rb8 ... 16 Bc3", the
    # 16 Bc3 after the bracket read in the bracket's line
    book = reading([
        ("a", None, "e4", "e4", "ok", 1, 10, 0),
        ("b", "a", "e5", "e5", "ok", 1, 40, 0),
        ("v", "a", "c5", "c5", "ok", 1, 100, 0),        # (1...c5 2.Nf3)
        ("w", "v", "Nf3", "Nf3", "ok", 1, 130, 0),
        ("x", "w", "d6", "d6", "ok", 1, 200, 0),        # after the bracket, hung inside it
        ("c", "b", "Nf3", "Nf3", "ok", 1, 230, 0),
    ])
    brackets = {1: {"lines": [[0, 95, 600, 115]], "brackets": [[0, 90, "("], [0, 160, ")"]]}}
    out, cls = classes(book, brackets=brackets)
    assert cls["d6@200,100"] == ("misplaced", "bracket")
    assert cls["Nf3@230,100"] == ("read",) and cls["Nf3@130,100"] == ("read",)
    assert out["misplaced"] == 1
    # a ")" inside a move's print is a figurine's junk (kia's "lt)b4"): the
    # bracket stays open
    brackets = {1: {"lines": [[0, 95, 600, 115]], "brackets": [[0, 90, "("], [0, 205, ")"]]}}
    _, cls = classes(book, brackets=brackets)
    assert cls["d6@200,100"] == ("read",)
    # without the print's brackets, nothing is decided
    _, cls = classes(book)
    assert cls["d6@200,100"] == ("read",)
    # a label's ")" at a line's head is no bracket ("b1) 10...Qxf4", "B) 19.Rf2")
    assert score.LABEL.fullmatch("b1") and score.LABEL.fullmatch("B") and score.LABEL.fullmatch("c31")


def test_a_mark_stands_on_the_text_line_nearest_its_middle():
    # kia p33: the text layer's line "ample, 3...c5 ... 8 c3 0-0 (after 8...b6 9 e5
    # Qc7 10" has a box as tall as two lines, over the next line's "Re1 h6 11 h4
    # ... Chapter Two)": 10 Re1 is on the second line, inside the bracket
    book = reading([
        ("a", None, "e4", "e4", "ok", 1, 10, 0),
        ("b", "a", "e5", "e5", "ok", 1, 40, 0),
        ("v", "a", "c5", "c5", "ok", 1, 160, 0),        # (1...c5 2.Nf3
        ("w", "v", "Nf3", "Nf3", "ok", 1, 190, 0),
        ("x", "w", "d6", "d6", "ok", 1, 10, 1),         # 2...d6) on the next line
        ("c", "b", "Nf3", "Nf3", "ok", 1, 330, 1),
    ])
    brackets = {1: {"lines": [[0, 95, 600, 135], [0, 115, 600, 135]],
                    "brackets": [[0, 150, "("], [1, 300, ")"]]}}
    _, cls = classes(book, brackets=brackets)
    assert cls["d6@10,120"] == ("read",)
    assert cls["Nf3@330,120"] == ("read",)


def test_a_typeset_print_without_capture_mark_is_no_capture():
    # Tangborn p20 prints the threat "16.Ra5", read 16.Rxa5 after 15...a5
    fen = "4k3/8/8/8/8/5p2/8/4K1N1 w - - 0 1"
    book = reading([("a", None, "Nxf3", "Nf3", "ok", 1, 10, 0),
                    ("b", "a", "Kd7", "Kd7", "ok", 1, 40, 0)], start=fen)
    _, cls = classes(book)
    assert cls["Nf3@10,100"] == ("misplaced", "capture")
    assert cls["Kd7@40,100"] == ("misplaced", "capture")
    # in a scanned book OCR may swallow the mark: no such check
    _, cls = classes(book, twins=True, typeset=False)
    assert cls["Nf3@10,100"] == ("read",)


def test_a_typeset_pawns_print_is_no_pieces_move():
    # Grand Prix p86 prints "14...f6", read Qf6, and "15...f5", read Qf5
    book = reading([
        ("a", None, "e4", "e4", "ok", 1, 10, 0),
        ("b", "a", "e5", "e5", "ok", 1, 40, 0),
        ("c", "b", "Qf3", "Qf3", "ok", 1, 70, 0),
        ("d", "c", "Nc6", "Nc6", "ok", 1, 100, 0),
        ("e", "d", "Qf6", "f6", "ok", 1, 130, 0),
        ("f", "e", "Nd4", "Nd4", "ok", 1, 160, 0),
    ])
    _, cls = classes(book)
    assert cls["f6@130,100"] == ("misplaced", "piece")
    assert cls["Nd4@160,100"] == ("misplaced", "piece")
    assert cls["Qf3@70,100"] == ("read",)


def test_a_sure_figurine_junk_names_its_piece():
    # the Primer p255 prints "25...Rxf1+" for "E:xfl t", read Qxf1+: "E:" is
    # the rook's junk 176 times and never the queen's
    counts = {"E:": {"R": 176.0}}
    fen = "5rk1/4q3/8/8/8/8/6PP/5RK1 b - - 0 1"
    book = reading([("a", None, "Rxf1+", "E:xfl t", "ok", 1, 10, 0),
                    ("b", "a", "Kxf1", "Kxfl", "ok", 1, 40, 0)], start=fen)
    _, cls = classes(book, twins=True, counts=counts)
    assert cls["E:xfl t@10,100"] == ("read",)
    fen = "5qk1/4r3/8/8/8/8/6PP/5RK1 b - - 0 1"
    book = reading([("a", None, "Qxf1+", "E:xfl t", "ok", 1, 10, 0),
                    ("b", "a", "Kxf1", "Kxfl", "ok", 1, 40, 0)], start=fen)
    _, cls = classes(book, twins=True, counts=counts)
    assert cls["E:xfl t@10,100"] == ("misplaced", "piece")
    assert cls["Kxfl@40,100"] == ("misplaced", "piece")
    # a junk seen a few times only decides nothing (Planning's "lb" prints a
    # knight 46 times and, in bold, a rook), nor does a file letter ("hxc4"
    # prints bxc4 in the Primer)
    _, cls = classes(book, twins=True, counts={"E:": {"R": 6.0}})
    assert cls["E:xfl t@10,100"] == ("read",)
    assert score.printed_figurine("hxc4") is None and score.printed_figurine("E:xfl t") == "E:"


def test_moves_after_a_doubtful_move_whose_print_shows_another_move():
    # Grand Prix p105 prints "18 Nd6!", read Rd6 (guessed): the moves after
    # it stand on another board, until the boards meet again
    fen = "6k1/5ppp/8/2q5/8/8/5PPP/1R4K1 b - - 0 34"
    book = reading([
        ("a", None, "Qc4", "Qa5", "guessed", 1, 10, 0),
        ("b", "a", "Rb8+", "Rb8+", "ok", 1, 40, 0),
        ("c", "b", "Qc8", "Qc8", "ok", 1, 70, 0),
    ], start=fen)
    _, cls = classes(book)
    assert cls["Rb8+@40,100"] == ("misplaced", "board")
    assert cls["Qc8@70,100"] == ("misplaced", "board")
    # Alekhine p79 prints "18.Be2N", failed and read as Bc6: from 21.Bf3 on the
    # boards are one again
    fen = "6k1/5ppp/8/1B6/8/8/5PPP/6K1 w - - 0 18"
    # (the bishop on b5 goes to c6 where the book has it go to e2)
    book = reading([
        ("a", None, "?Bc6", "Be2N", "failed", 1, 10, 0),
        ("b", "a", "h6", "h6", "ok", 1, 40, 0),
        ("c", "b", "Bf3", "Bf3", "ok", 1, 70, 0),
        ("d", "c", "h5", "h5", "ok", 1, 100, 0),
    ], start=fen)
    _, cls = classes(book)
    assert cls["h6@40,100"] == ("misplaced", "board")
    assert cls["Bf3@70,100"] == ("read",) and cls["h5@100,100"] == ("read",)
    # a failed move the program passed over leaves the board as it was
    book = reading([
        ("a", None, "e4", "e4", "ok", 1, 10, 0),
        ("f", "a", None, "Qg4!", "failed", 1, 40, 0),
        ("b", "f", "e5", "e5", "ok", 1, 70, 0),
    ])
    _, cls = classes(book)
    assert cls["e5@70,100"] == ("read",)


def test_a_diagram_after_a_move_that_contradicts_its_board():
    # kia p215: the moves start from another position than the diagram after
    # them shows (the a-pawns on a5 and a6, printed on a4 and a7)
    book = reading([
        ("a", None, "Kd2", "Kd2", "ok", 1, 10, 0),
        ("b", "a", "Kd8", "Kd8", "ok", 1, 40, 0),
        ("c", "b", "Kc3", "Kc3", "ok", 2, 10, 0),
    ], start="4k3/8/p7/P7/8/8/8/4K3 w - - 0 1")
    shown = {"id": "p1-1", "kind": "board", "selected": True, "rect": [200, 130, 400, 330],
             "fen": "3k4/p7/8/8/P7/8/3K4/8 w - - 0 1", "reading": {"doubtful": []}}
    book["pages"][0]["diagrams"] = [shown]
    _, cls = classes(book)
    assert cls["Kd2@10,100"] == ("misplaced", "diagram")
    assert cls["Kd8@40,100"] == ("misplaced", "diagram")
    assert cls["Kc3@10,100"] == ("misplaced", "diagram")
    # where the squares apart are ones the board reader doubted, nothing is told
    shown["reading"]["doubtful"] = ["a7", "a6", "a5", "a4"]
    _, cls = classes(book)
    assert cls["Kd8@40,100"] == ("read",)
    # a diagram a move on (a move the text gives in words), or another
    # problem's diagram (other men), contradicts nothing
    shown["reading"]["doubtful"] = []
    book = reading([("a", None, "Kd2", "Kd2", "ok", 1, 10, 0)],
                   start="4k3/p7/8/8/P7/8/8/4K3 w - - 0 1")
    book["pages"][0]["diagrams"] = [shown]
    _, cls = classes(book)
    assert cls["Kd2@10,100"] == ("read",)
    shown["fen"] = "3k4/p7/8/8/P7/8/3K4/7R w - - 0 1"
    _, cls = classes(book)
    assert cls["Kd2@10,100"] == ("read",)


def test_prose_that_names_one_sides_moves_leaves_the_move_between_out():
    # kia p265: "so that 16...Nxg2 and 17...Nxe4 no longer wins a pawn", the
    # game's "16...Nxg2 17 Kxg2" printed on the next line
    rows = [
        ("a", None, "e4", "e4", "ok", 1, 10, 0),
        ("b", "a", "e5", "e5", "ok", 1, 40, 0),         # prose: "1...e5 and 2...Nc6"
        ("v", "c", "Nc6", "Nc6", "ok", 1, 90, 0),
        ("again", "b", 1, 10, 1),                       # the game: "1...e5 2 Nf3"
        ("c", "b", "Nf3", "Nf3", "ok", 1, 40, 1),
    ]
    _, cls = classes(reading(rows))
    assert cls["Nc6@90,100"] == ("read",)
    # but a move on another line than the move it follows by two, or in a
    # bracket of its own ("2.Qd3-g3 (threatening 3.Qg3-b8+)"), is no such phrase
    rows[2] = ("v", "c", "Nc6", "Nc6", "ok", 1, 300, 0)
    _, cls = classes(reading(rows))
    assert cls["Nc6@300,100"] == ("misplaced", "order")
    rows[2] = ("v", "c", "Nc6", "Nc6", "ok", 1, 90, 0)
    brackets = {1: {"lines": [[0, 95, 600, 115], [0, 115, 600, 135]],
                    "brackets": [[0, 80, "("], [0, 120, ")"]]}}
    _, cls = classes(reading(rows), brackets=brackets)
    assert cls["Nc6@90,100"] == ("misplaced", "order")


def test_a_caption_under_a_diagram_of_the_moves_board_is_in_place():
    # Grand Prix p116: "Diagram 2 (B) / Position after 4 g3", printed under the
    # board before the game's own "4 g3! (Diagram 2)"
    rows = [
        ("a", None, "e4", "e4", "ok", 1, 10, 0),
        ("d", "a", "c5", "c5", "ok", 1, 30, 12),        # "Black plays 1...c5", another caption
        ("c", "b", "Nf3", "Nf3", "ok", 1, 250, 12),     # the caption, under the board
        ("b", "a", "e5", "e5", "ok", 1, 40, 14),
        ("again", "c", 1, 10, 15),
    ]
    after = "rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2"
    board = {"id": "p1-1", "kind": "board", "selected": True, "rect": [200, 100, 400, 300],
             "fen": after, "reading": {"doubtful": []}}
    book = reading(rows)
    book["pages"][0]["diagrams"] = [board]
    _, cls = classes(book)
    assert cls["Nf3@250,340"] == ("read",)
    # a board that shows another position, or a move that stands away from
    # under the board, witnesses nothing
    board["fen"] = "rnbqkbnr/pppp1ppp/8/4p3/4P3/2N5/PPPP1PPP/R1BQKBNR b KQkq - 1 2"
    _, cls = classes(book)
    assert cls["Nf3@250,340"] == ("misplaced", "order")
    board["fen"] = after
    board["rect"] = [200, 100, 400, 250]
    _, cls = classes(book)
    assert cls["Nf3@250,340"] == ("misplaced", "order")


def test_a_move_on_a_board_the_print_gives_before_it_is_in_place():
    # kia p8: "1 e4 c5 2 Nf3 e6 3 d3 ... after 3 d4", read on the board of the
    # game's own 1 e4 c5 2 Nf3 e6, printed further down the page
    rows = [
        ("a", None, "e4", "e4", "ok", 1, 10, 0),        # the first line: 1 e4 e5 2 Nf3
        ("b", "a", "e5", "e5", "ok", 1, 40, 0),
        ("c", "b", "Nf3", "Nf3", "ok", 1, 70, 0),
        ("v", "z", "Nc6", "Nc6", "ok", 1, 10, 2),       # "... after 2...Nc6"
        ("x", None, "Nf3", "Nf3", "ok", 1, 10, 4),      # the game: 1 Nf3 e5 2 e4
        ("y", "x", "e5", "e5", "ok", 1, 40, 4),
        ("z", "y", "e4", "e4", "ok", 1, 70, 4),
    ]
    _, cls = classes(reading(rows))
    assert cls["Nc6@10,140"] == ("read",)
    # the same board printed two pages before witnesses nothing
    rows = [r[:5] + (r[5] + 2,) + r[6:] if r[0] in "vxyz" else r for r in rows]
    _, cls = classes(reading(rows))
    assert cls["Nc6@10,140"] == ("misplaced", "order")


def test_a_diagram_of_another_answer_to_the_move_before_contradicts_nothing():
    # kia p265: "18 Rd1 Nd5 ... the only reasonable alternative is 18...Qb8",
    # and under it the board after 18...Nd5
    book = reading([
        ("a", None, "Kd2", "Kd2", "ok", 1, 10, 0),
        ("b", "a", "Kd8", "Kd8", "ok", 1, 40, 0),
    ], start="4k3/p7/8/8/P7/8/8/4K3 w - - 0 1")
    shown = {"id": "p1-1", "kind": "board", "selected": True, "rect": [200, 130, 400, 330],
             "fen": "8/p3k3/8/8/P7/8/3K4/8 w - - 0 1", "reading": {"doubtful": []}}
    book["pages"][0]["diagrams"] = [shown]
    _, cls = classes(book)
    assert cls["Kd8@40,100"] == ("read",) and cls["Kd2@10,100"] == ("read",)
    # a board that no answer to Kd2 reaches is a contradiction
    shown["fen"] = "8/p1k5/8/8/P7/8/3K4/8 w - - 0 1"
    _, cls = classes(book)
    assert cls["Kd8@40,100"] == ("misplaced", "diagram")


def test_a_diagram_whose_moves_begin_again_is_another_position():
    # the Primer p297: "8.Rd4? ... on account of 8...Ra6+" above the board of
    # the next study, Diagram 430c, whose moves begin "1...Ra8+"
    rows = [
        ("a", None, "Kd2", "Kd2", "ok", 1, 10, 0),
        ("b", "a", "Kd8", "Kd8", "ok", 1, 40, 0),
        ("c", None, "Kf2", "Kf2", "ok", 1, 10, 12),    # under the board
    ]
    book = reading(rows, start="4k3/p7/8/8/P7/8/8/4K3 w - - 0 1")
    for nid, num, black in (("a", 1, False), ("b", 1, True), ("c", 1, False)):
        book["nodes"][nid].update(number=num, black=black)
    book["pages"][0]["diagrams"] = [{
        "id": "p1-1", "kind": "board", "selected": True, "rect": [200, 130, 400, 330],
        "fen": "8/p1k5/8/8/P7/8/3K4/8 w - - 0 1", "reading": {"doubtful": []}}]
    _, cls = classes(book)
    assert cls["Kd8@40,100"] == ("read",)
    # where the moves under the board go on from the move above it, the board
    # is the game's
    book["nodes"]["c"].update(number=2, black=False)
    _, cls = classes(book)
    assert cls["Kd8@40,100"] == ("misplaced", "diagram")


def test_a_move_after_a_bracket_on_the_board_printed_before_it():
    # the Primer p307: "If 49...b5 50.Kb4 Kc6 (or the other way round, 49...Kc6
    # 50.Kb4 b5) 51.Ka5", read after the bracket's 50...b5: the same board
    rows = [
        ("a", None, "e4", "e4", "ok", 1, 10, 0),
        ("b", "a", "e5", "e5", "ok", 1, 40, 0),
        ("c", "b", "Nf3", "Nf3", "ok", 1, 70, 0),
        ("d", "c", "Nc6", "Nc6", "ok", 1, 100, 0),
        ("v", "a", "Nc6", "Nc6", "ok", 1, 160, 0),      # (1...Nc6 2.Nf3 e5)
        ("w", "v", "Nf3", "Nf3", "ok", 1, 190, 0),
        ("x", "w", "e5", "e5", "ok", 1, 220, 0),
        ("y", "x", "Bb5", "Bb5", "ok", 1, 280, 0),      # 3.Bb5, after the bracket
    ]
    brackets = {1: {"lines": [[0, 95, 600, 115]], "brackets": [[0, 150, "("], [0, 250, ")"]]}}
    _, cls = classes(reading(rows), brackets=brackets)
    assert cls["Bb5@280,100"] == ("read",)
    # where the line before the bracket reaches another board, the move hangs
    # from the bracket's line
    rows[3] = ("d", "c", "Nf6", "Nf6", "ok", 1, 100, 0)
    _, cls = classes(reading(rows), brackets=brackets)
    assert cls["Bb5@280,100"] == ("misplaced", "bracket")


def test_a_bracket_that_closes_in_a_moves_print_closes():
    # the Primer p400: "(or 2...Kc5 3.Bf2+! Qxf2 4.Nd7+! Kd5 5.Nf6+! and wins)",
    # then "3.Nc4+"; and p286 "(... then 2.g6!).", the ")" in the move's print
    book = reading([
        ("a", None, "e4", "e4", "ok", 1, 10, 0),
        ("b", "a", "e5", "e5", "ok", 1, 40, 0),
        ("v", "a", "c5", "c5", "ok", 1, 100, 0),        # (1...c5 2.Nf3).
        ("w", "v", "Nf3", "Nf3).", "ok", 1, 130, 0),
        ("x", "w", "d6", "d6", "ok", 1, 200, 0),        # after the bracket, hung inside it
    ])
    brackets = {1: {"lines": [[0, 95, 600, 115]], "brackets": [[0, 90, "("], [0, 148, ")"]]}}
    _, cls = classes(book, brackets=brackets)
    assert cls["d6@200,100"] == ("misplaced", "bracket")
    # a bracket inside a figurine's junk before the square is none ("lt)b4")
    assert not score.text_bracket("lt)b4", ")") and not score.text_bracket("d2(d3)!!", ")")
    assert score.text_bracket("Wff6#).", ")")
