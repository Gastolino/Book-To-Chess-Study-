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


def test_pawn_capture_printed_by_its_files():
    # Dvoretsky's Endgame Manual prints a pawn's capture by its files (p71
    # "2 ef gf 3 g4!", p116 "4 ef gf.", p40 "(instead of 3 cb)", "3...fe!"
    # set "fet"): there such a word is that capture, and no other move
    assert "dvoretsky" in score.FILES_BOOKS
    assert score.files_agrees("gf.", "gxf6") and score.files_agrees("cb).", "cxb4")
    assert score.files_agrees("fet", "fxe5") and not score.files_agrees("gf.", "Kxf4")
    assert score.files_agrees("Nf3", "Nf3") is None
    # in the other books it is prose or a figurine's junk: the score reads it
    # as before ("de" of "de Firmian" is no dxe4)
    assert not (score.FILES_BOOKS & {"ivanchuk", "gpa", "planning", "alekhine", "kia", "primer",
                                     "brunthaler", "tangborn", "silman", "tal", "supergm"})
    assert not score.agrees("de", "dxe4")


def test_clearscan_signs_for_f3():
    # Silman's ClearScan sets f3 as "B" after a piece letter (p488 prints
    # "6.Nf3" where the text layer holds "NB", p322 "37...Qxf3" for "QxB")
    # and as "8" alone for a pawn's move (p553 prints "9.f3")
    assert score.agrees("NB", "Nf3") and score.agrees("QxB", "Qxf3") and score.agrees("RB.", "Rf3")
    assert score.agrees("8", "f3") and not score.agrees("8", "Nf3") and not score.agrees("8", "f8")
    # a lone "B" is a figurine's junk as well (Dvoretsky p288, the rook of
    # "Rxh2"): no f3
    assert not score.agrees("B", "f3")
    assert not score.agrees("NB", "Nf6")


def test_a_possessive_word_is_no_twin_of_a_move():
    # Silman p466 prints "16.Bf6 White's now a piece up", which the reading
    # took for a green 16...Re8: with the apostrophe dropped, its "es" would
    # read as e8 in a scanned book. Silman's text layer is ClearScan's, whose
    # twins the score was not shown to read as printed: no scanned book.
    fen = "r5k1/8/8/8/8/8/8/4R1K1 b - - 0 1"
    assert not score.agrees_here("White's", "Re8", fen)
    assert not score.agrees_here("Black's.", "Re8", fen)
    assert "silman" not in score.TWIN_BOOKS


def test_the_scanned_books_of_the_unseen_four():
    # Tal's text layer is ClearScan's OCR, whose twins show the printed
    # move ("rs" for f5, p267 "12 f5"; ":rs" for Rf8, p401): a scanned book.
    # Dvoretsky's is not counted so: its twins let wrong moves pass.
    assert "tal" in score.TWIN_BOOKS
    assert not ({"dvoretsky", "silman", "supergm"} & score.TWIN_BOOKS)
    fen = "r6k/8/8/8/8/8/8/6K1 b - - 0 1"
    assert not score.agrees(":rs", "Rf8") and score.agrees_here(":rs", "Rf8", fen)
