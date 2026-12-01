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
    assert not fits("B:cl", "Rc1", "r7/3KPk2/2R5/8/8/8/8/8 w - - 3 3", glyphs={})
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
    # the Primer p231 prints "43...Bb6+" for "i.h6t", kia p84 "28...Rxc5" for ":xes"
    bishop = "7k/pp5p/8/b3p3/b1P1PpBn/2PP4/P6P/3N1NK1 b - - 2 43"
    assert fits("i.h6t", "Bb6+", bishop)
    assert not fits("i.h6", "Bb6+", bishop)
    assert fits(":xes", "Rxc5", "8/5pkp/4b1p1/2Q5/pp2P3/P5PP/1Pr2PB1/3R2K1 b - - 0 28", {})
    # kia p95 prints "19 Nc3" where the program read Ne3, p308 "19 Nc6" (Ne5),
    # the Primer p271 "47.Kh4" for "b4" (right, but nothing bears it out)
    assert not fits("lbc6", "Ne5", "2rbqrk1/1bp2ppp/1pN1p3/p1n5/1P3B2/2P2QP1/P4PBP/3RR1K1 w - - 1 19", {})
    assert not fits("ct!.>b4", "Kh4", "6r1/6pp/kP2R3/6KP/6P1/8/8/8 w - - 1 47", {})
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
