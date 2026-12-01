"""Tests for chessbook.movetext: tokenizer, runs of moves, decoder, glyph model.

The OCR forms come from the Soviet Chess Primer (a ClearScan PDF), the first
book the project is tested on; the code itself knows no particular book.
"""
import sys
from pathlib import Path

import chess
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from chessbook.movetext import (  # noqa: E402
    LETTER_SETS, GlyphModel, clean_run, decode, decode_sequence, find_sequences,
    parse_move_text, tokenize,
)


def kinds(text, **kw):
    return [(t.kind, t.raw) for t in tokenize(text, **kw)]


def numbers(text):
    return [(t.raw, t.number, t.black) for t in tokenize(text) if t.kind == "number"]


def moves(text):
    return [t.raw for t in tokenize(text) if t.kind == "move"]


def sans(text, board=None, **kw):
    seqs = find_sequences(text)
    assert seqs, text
    return [d.san for d in decode(board or chess.Board(), seqs[0].tokens, **kw)]


# ---------------------------------------------------------------------------
# Tokenizer
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("text, number", [
    ("lO.\x1bd3t", 10), ("IO.i.xflt!", 10), ("ll.g4t", 11), ("l.e4", 1), ("I.e4", 1),
    ("1o.\x1bh8#", 10), ("s.\x18xf7", 8), ("12.e4", 12),
])
def test_ocr_move_numbers(text, number):
    toks = tokenize(text)
    assert toks[0].kind == "number" and toks[0].number == number and not toks[0].black
    assert toks[1].kind == "move"


def test_split_digit_numbers():
    assert numbers("1 8.g6") == [("1 8.", 18, False)]
    assert numbers("1 1 .i.xf6t") == [("1 1 .", 11, False)]
    assert moves("1 1 .i.xf6t") == ["i.xf6t"]
    assert numbers("3 1 .Wfg6t") == [("3 1 .", 31, False)]


def test_split_digits_not_joined_against_the_numbering():
    # "5" is Black's move f5 with the file lost, not part of a number "52"
    toks = tokenize("I.d4 5 2 . .ig5 h6")
    assert [(t.kind, t.raw) for t in toks] == [
        ("number", "I."), ("move", "d4"), ("move", "5"), ("number", "2 ."),
        ("move", ".ig5"), ("move", "h6")]


@pytest.mark.parametrize("text", ["16...Wfxe5", "16 ... Wfxe5", "16 .. . Wfxe5", "16…Wfxe5"])
def test_black_continuations(text):
    toks = tokenize(text)
    assert toks[0].kind == "number" and toks[0].number == 16 and toks[0].black
    assert toks[1].kind == "move" and toks[1].raw == "Wfxe5" and toks[1].black


def test_black_continuation_with_space_before_move():
    toks = tokenize("8 ... axb5")
    assert (toks[0].number, toks[0].black) == (8, True)
    assert toks[1].raw == "axb5"


def test_split_ellipsis_before_a_pawn_move():
    # KIA page 104 prints "13...f6", read "13 .. .f6": the third dot is the
    # ellipsis's, not a bishop's sign (it was read as 13...Bf6); a dot before
    # a piece's junk glyph (".ic4") stays the glyph's
    toks = tokenize("13 .. .f6 he would")
    assert (toks[0].kind, toks[0].number, toks[0].black) == ("number", 13, True)
    assert (toks[1].kind, toks[1].raw) == ("move", "f6")
    assert [t.raw for t in tokenize("13 .. .exds 14 c4")][1] == "exds"
    assert [t.raw for t in tokenize("13 .. .ic4")][1] == ".ic4"


def test_bare_ellipsis_before_black_move():
    toks = tokenize("Black has ... d5 available")
    assert [(t.kind, t.raw) for t in toks] == [
        ("other", "Black"), ("other", "has"), ("number", "..."), ("move", "d5"),
        ("other", "available")]
    assert toks[2].number is None and toks[2].black and toks[3].black


def test_number_glued_to_previous_move():
    toks = tokenize("9.\x18xd4t10.®c3 \x1bxd4")
    assert [(t.kind, t.raw) for t in toks] == [
        ("number", "9."), ("move", "\x18xd4t"), ("number", "10."), ("move", "®c3"),
        ("move", "\x1bxd4")]


def test_glued_number_cut_leaves_a_whole_move():
    # "Ngt66." is "Ngt6" + "6.", not "Ngt" + "66."
    assert moves("5.Ng5 Ngt66.Bd3 e6") == ["Ng5", "Ngt6", "Bd3", "e6"]


def test_number_one_merged_with_rook_glyph():
    # "U:g6" is 1.Rg6: the "1." and the first stroke of the rook's "E:" became a "U"
    assert kinds("U:g6 i>hs 2.i>f6") == [("number", "U"), ("move", ":g6"), ("move", "i>hs"),
                                         ("number", "2."), ("move", "i>f6")]
    assert tokenize("U:a6t i>d7")[0].number == 1
    # an ordinary word, and a "U" in the middle of moves, are left alone
    assert kinds("Ulysses: the game")[0] == ("other", "Ulysses:")
    assert [k for k, _ in kinds("3.Kf2 U:g6")] == ["number", "move", "move"]


def test_number_glued_to_rook_glyph_starts_a_run():
    # "38J:k7!" is 38.Rc7!: the dot merged into the rook glyph, the c joined to
    # its stroke as a "k"
    assert kinds("38J:k7! gal")[:2] == [("number", "38"), ("move", "J:k7!")]
    assert sans("1.\x1dh7 Kd8 2.J:k7", chess.Board("4k3/8/8/8/8/8/8/4K2R w - - 0 1"),
                glyphs=GlyphModel(seed=True)) == ["Rh7", "Kd8", "Rc7"]
    # a "k" within a word is no file
    assert kinds("the bk7 and")[1] == ("other", "bk7")


def test_ocr_number_forms_start_a_run():
    # OCR's text only (primer p271, p316, p194; gpa p125): a number glued to
    # a figurine's junk whose square OCR misread ("34J!bl!" for 34.Rb1!), or
    # with its 0 read as a letter ("3oJ:k5!" for 30.Rc5!), "1." read as "t."
    # or "L.", and a letter for a number of a book without dots ("S es NdS
    # 6" for 5 e5 Nd5 6) where the next number follows it
    assert kinds("Kxg8 A classic example. 34J!bl! As a rule")[4:6] == [
        ("number", "34"), ("move", "J!bl!")]
    assert kinds("Kxg8 A classic example. 34J!bl! As a rule", exact=True)[4][0] == "other"
    assert kinds("text 3oJ:k5! <it?gs 31.a4!")[1:3] == [("number", "3o"), ("move", "J:k5!")]
    assert tokenize("text 3oJ:k5! <it?gs")[1].number == 30
    assert kinds("Solution t.Yff2? l...i.xg2")[1:3] == [("number", "t."), ("move", "Yff2?")]
    assert kinds("L.mf3 2.i.xg3!")[:2] == [("number", "L."), ("move", "mf3")]
    toks = tokenize("will be slower. S es NdS 6 Bc4!", dotless=True)
    assert [(t.kind, t.raw, t.number) for t in toks[3:]] == [
        ("number", "S", 5), ("move", "es", 5), ("move", "NdS", 5), ("number", "6", 6),
        ("move", "Bc4!", 6)]
    # an initial, a word and prose numbers are left alone
    assert [k for k, _ in kinds("L. Kubbel")] == ["other", "other"]
    assert all(t.kind == "other" for t in tokenize("with 2 as 3 for", dotless=True))

def test_k_in_a_square_may_also_be_an_h():
    # OCR reads an h as a k as well as a c joined to the glyph before it: in
    # "1 ... .!k8" (Primer page 173) the king goes to h8, and "J:k7" may still be Rc7
    board = chess.Board("6k1/6pp/2r1q3/4B3/3pn3/1Q6/6PP/5RK1 b - - 0 1")
    assert sans("1...Kk8", board) == ["Kh8"]
    assert sans("1.Kk2", chess.Board("4k3/8/8/8/8/8/8/2K5 w - - 0 1")) == ["Kc2"]


def test_capital_c_before_a_rank_is_the_c_file():
    # OCR sets the c of a pawn move as a capital ("C4" for c4, "11 C3!"), and
    # a glyph before it keeps it a file ("èC7" for Qc7) ...
    assert sans("1.d4 d5 2.C4 e6 3.Nc3 C5") == ["d4", "d5", "c4", "e6", "Nc3", "c5"]
    b = chess.Board("k7/8/8/4Q3/8/8/8/4K3 w - - 0 1")
    assert sans("1.\x1bC7", b, glyphs=GlyphModel(seed=True)) == ["Qc7"]
    # ... but where C is the knight (French, Spanish), it stays a piece letter
    assert sans("1.e4 e5 2.C3", letters="French")[2].startswith("N")
    assert sans("1.e4 e5 2.Cc3", letters="Spanish")[2] == "Nc3"


def test_check_sign_printed_apart_from_its_move():
    # "'!Wfl t" is Qf1+ with the check sign set apart: the move is not lost
    assert moves("23. \x14d3 '!Wfl t 24. \x14c2 J.fl") == ["\x14d3", "'!Wfl t", "\x14c2", "J.fl"]
    # a word of prose before a "t" stays prose
    assert moves("2.Nf3 but t is") == ["Nf3"]


def test_two_moves_glued_after_a_one_character_glyph():
    assert moves("4.qa4ltlf6 5.0-0") == ["qa4", "ltlf6", "0-0"]
    assert moves("1.e4 e5 2.Nf3Nc6") == ["e4", "e5", "Nf3", "Nc6"]
    # in a text set in type, a square after a square is one move in long notation
    exact = [t.raw for t in tokenize("1.e2e4 e7e5 2.Ng1f3 Qd8h4+", exact=True) if t.kind == "move"]
    assert exact == ["e2e4", "e7e5", "Ng1f3", "Qd8h4+"]
    # in a text OCR read, it may be two moves whose space was lost: the
    # decoder reads it either way, as the board allows
    assert moves("1.e4e6 2.d4") == ["e4", "e6", "d4"]
    assert sans("1.e4e6 2.d4") == ["e4", "e6", "d4"]
    toks = tokenize("1.e2e4 e7e5 2.Ng1f3 Nb8c6")
    assert [d.san for d in decode(chess.Board(), toks)] == ["e4", None, "e5", None,
                                                            "Nf3", None, "Nc6", None]


def test_glyph_dot_after_number():
    # "3 . .ic4": the second dot belongs to the bishop glyph ".i"
    toks = tokenize("3 . .ic4 .ig4")
    assert (toks[0].raw, toks[0].black) == ("3 .", False)
    assert toks[1].raw == ".ic4"


def test_castling_promotion_annotations_checks():
    assert moves("5.0-0 O-O 6.0-0-0 o-o-o") == ["0-0", "O-O", "0-0-0", "o-o-o"]
    assert moves("1.e8=Q e1Q 2.a8\x1b") == ["e8=Q", "e1Q", "a8\x1b"]
    assert moves("1.e4!? e5?! 2.Qh5!! Nc6?? 3.Bc4 Nf6 4.Qxf7#") == [
        "e4!?", "e5?!", "Qh5!!", "Nc6??", "Bc4", "Nf6", "Qxf7#"]
    assert moves("12.Rxf7tt Kxf7 13.Qh5t") == ["Rxf7tt", "Kxf7", "Qh5t"]


def test_check_and_annotation_parsing():
    (p,) = [q for q in parse_move_text("Qa!+")]
    assert p["squares"] == ["a1"] and p["check"] == 1
    p = parse_move_text("\x18xd4t")[0]
    assert p["check"] == 1 and p["capture"] is True and "d4" in p["squares"]
    assert parse_move_text("Qxf7#")[0]["check"] == 3
    assert parse_move_text("e4!?")[0]["annotation"] == "!?"
    assert parse_move_text("0-0-0t") == [{"castle": "Q", "check": 1, "annotation": ""}]


def test_capture_mark_after_glyph_junk_stays_a_capture():
    # an "x" after a figurine's junk ("E:xfl t", primer p255) is the printed
    # capture, never part of the glyph: a quiet move read from it does not
    # take the capture mark as printed
    assert all(q["capture"] is True for q in parse_move_text("E:xfl t"))
    b = chess.Board("5r1k/6pp/8/8/8/8/6PP/6K1 b - - 0 24")
    (d,) = decode(b, find_sequences("24...E:xflt")[0].tokens)
    assert d.san == "Rf1+" and d.capture_mark is True

def test_slip_of_a_named_square_or_capture_mark():
    # a file letter or rank digit read as another square, or a capture mark
    # on a move that takes nothing, is a slip (Decoded.slip); OCR's shapes
    # that name no square ("s" for 5, "l" for 1) are none
    b = chess.Board("4q1k1/r4p1p/P3b1p1/R1b1p3/4P2P/6P1/3Q1P1K/8 b - - 0 40")
    (d,) = decode(b, find_sequences("40...Qc7")[0].tokens)
    assert (d.san, d.slip) == ("Qe7", True)
    (d,) = decode(b, find_sequences("40...Qe7")[0].tokens)
    assert (d.san, d.slip) == ("Qe7", False)
    b = chess.Board("4r1k1/5ppp/8/8/8/8/5PPP/3R2K1 b - - 0 31")
    (d,) = decode(b, find_sequences("31...Rxe1+")[0].tokens)
    assert (d.san, d.slip) == ("Re1+", True)
    b = chess.Board("6k1/5ppp/8/8/7P/8/5PP1/6K1 w - - 0 1")
    (d,) = decode(b, find_sequences("1.hs")[0].tokens)
    assert (d.san, d.slip) == ("h5", False)
    # an "o" whose rank was lost is no a-file square: the Primer's "go",
    # printed for Rf1, is no rook move to a1
    glyphs = GlyphModel()
    glyphs.learn([("g", "R")] * 10)
    b = chess.Board("5k2/2R2pp1/7p/4PK2/p7/2P3PP/5P2/4r3 w - - 0 42")
    decs = decode(b, find_sequences("42.h4 go 43.f4", lenient=True)[0].tokens, glyphs=glyphs)
    assert decs[1].raw == "go" and decs[1].san != "Ra1"
    # ... and a file whose rank the print lacks is read through a slip ("ga",
    # printed for Rf3, read as a rook move to the a-file)
    b = chess.Board("5k2/2R2pp1/7p/4PK2/7P/r1P3P1/5P2/8 b - - 0 43")
    (d,) = decode(b, find_sequences("43...ga", lenient=True)[0].tokens, glyphs=glyphs)
    assert d.san[:2] == "Ra" and d.slip


def test_lone_slip_of_a_square():
    # a square read as another square with nothing else in the print to bear
    # the move out is a lone slip (Decoded.lone_slip): a file letter or rank
    # digit read as another, an "l" after a file letter read as another rank
    # than the first, castling read to the other side
    def one(fen, text):
        (d,) = decode(chess.Board(fen), find_sequences(text)[0].tokens)
        return d.san, d.lone_slip
    queen = "4q1k1/r4p1p/P3b1p1/R1b1p3/4P2P/6P1/3Q1P1K/8 b - - 0 40"
    assert one(queen, "40...Qc7") == ("Qe7", True)
    assert one(queen, "40...Qe7") == ("Qe7", False)
    retreat = "r1bq1rk1/1pp2pbp/n4np1/p1P1p3/Q3P3/2N1BN1P/PP3PP1/3RKB1R w K - 2 12"
    assert one(retreat, "12.Qdl") == ("Qd7", True)          # planning p104 prints "12 Qd1"
    castle = "rn2k2r/ppqnbppp/2p1p1b1/3p4/6PN/3PPN1P/PPP1QPB1/R1B1K2R b KQkq - 4 11"
    assert one(castle, "11...0-0-0") == ("O-O", True)        # kia p291
    assert one(castle, "11...0-0") == ("O-O", False)
    # a check sign on a move that gives check, a capture mark on a move that
    # takes, and the square the piece leaves bear the reading out
    bishop = "7k/pp5p/8/b3p3/b1P1PpBn/2PP4/P6P/3N1NK1 b - - 2 43"
    assert one(bishop, "43...Bh6+") == ("Bb6+", False)       # the Primer p231 prints Bb6+
    assert one(bishop, "43...Bh6") == ("Bb6+", True)
    rook = "8/5pkp/4b1p1/2Q5/pp2P3/P5PP/1Pr2PB1/3R2K1 b - - 0 28"
    assert one(rook, "28...Rxe5") == ("Rxc5", False)         # kia p84 prints Rxc5
    # OCR's shapes that name no other square are no slip
    assert one("6k1/5ppp/8/8/7P/8/5PP1/6K1 w - - 0 1", "1.hs") == ("h5", False)
    assert one("6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1", "1.Rel") == ("Re1", False)


def test_square_left_over_is_no_certain_reading():
    # ".if3" prints Bf3. Where no bishop reaches f3 (the line went wrong before
    # it: kia p133, the Primer p265), the token still reads as a bishop's move
    # to f1, the "i" of the figurine's junk taken for the rank and "f3" left
    # over as a promotion's piece: such a reading is a lone slip, never
    # certain. Text after a promotion's square still reads as the piece
    # ("e8Q").
    g = GlyphModel()
    g.learn([(".i", "B")] * 10)
    toks = find_sequences("12 .if3 Qd7", dotless=True)[0].tokens
    b = chess.Board("rn3rk1/p1q1npbp/2p3p1/1p2p3/P1NpP1b1/2PP1NP1/1P3PBP/R1BQR1K1 w - - 1 12")
    d = decode(b, toks, glyphs=g)[0]
    assert d.raw == ".if3" and d.san in ("Bf1", "Bh1") and d.lone_slip
    b = chess.Board("rn3rk1/p1q1npbp/2p3p1/1p2p3/P1NpP1b1/2PP2P1/1P3PBP/R1BQR1K1 w - - 1 12")
    d = decode(b, toks, glyphs=g)[0]
    assert (d.san, d.status, d.lone_slip) == ("Bf3", "ok", False)
    b = chess.Board("6k1/4P3/8/8/8/8/8/4K3 w - - 0 1")
    (d,) = decode(b, find_sequences("1.e8Q")[0].tokens, glyphs=g)
    assert (d.san, d.status, d.lone_slip) == ("e8=Q+", "ok", False)


def test_half_point_as_ocr_prints_it():
    # "Yz-Yz" is OCR's "½-½" (kia pp. 23, 99, 154; gpa p58): the result, which
    # ends the game, and no move of it
    toks = tokenize("40.Rxf7+ Kg8 Yz-Yz", lenient=True)
    assert [(t.kind, t.raw) for t in toks][-2:] == [("move", "Kg8"), ("result", "Yz-Yz")]


def test_bang_read_as_1_after_a_square():
    # "c41?" is c4!? and "d3l" d3! with the "!" read as 1 or l, not a move to
    # the first rank ("Kh1", "Ne1") with "c4" read as junk
    b = chess.Board("r1bq1rk1/p2nbppp/4p3/1pppP3/8/3P1NP1/PPPN1PBP/R1BQR1K1 w - - 0 10")
    (d,) = decode(b, find_sequences("10.c41?")[0].tokens)
    assert (d.san, d.status, d.annotation) == ("c4", "ok", "!?")
    assert sans("1.e4 e5 2.Nf3 Nc6 3.d3l d6") == ["e4", "e5", "Nf3", "Nc6", "d3", "d6"]
    # ... also after a rank read as a letter ("hSI" for h5!)
    assert any("h5" in q["squares"] and q["annotation"] == "!" and q["prefix"] == ""
               for q in parse_move_text("hSI"))
    # a square followed by 1 is still the rank where nothing else reads
    assert "c1" in {s for q in parse_move_text("Rc1") for s in q["squares"]}


def test_check_sign_before_annotation_is_not_a_rank():
    # "t!" after a rank digit is a check and an annotation; "Nt!" is Nf1 ("t" = f, "!" = 1)
    p = parse_move_text("Vlxh5t!")
    assert all(q["check"] == 1 and q["annotation"] == "!" for q in p)
    assert "h5" in p[0]["squares"]
    assert parse_move_text("Nt!")[0]["squares"] == ["f1"]


def test_square_like_short_word_between_moves():
    (seq,) = find_sequences("14.d4 e5 15.Qf3 es 16.fxe5")
    assert [t.raw for t in seq.moves] == ["d4", "e5", "Qf3", "es", "fxe5"]
    seqs = find_sequences("A good answer to l .e4 is l ...e5. This")
    assert [(s.first_number, s.black_first, [t.raw for t in s.moves]) for s in seqs] == [
        (1, False, ["e4"]), (1, True, ["e5"])]


def test_english_words_are_not_moves():
    assert all(k == "other" for k, _ in kinds("a be Black and by a5 the pawn on e4"))
    # a lone "a5" is a move only within a numbered run
    assert kinds("3.e4 a5 4.d4")[2] == ("move", "a5")
    assert moves("17.g6! Black resigned, as 17 ... Wfxg6 would be met") == ["g6!", "Wfxg6"]
    assert moves("Vla5 \nmate. \n5.Vle2") == ["Vle2"]


def test_offsets_index_the_original_text():
    text = ("l.e4 e5 2.t!i)f3 \x1bf6? \nThe queen shouldn't be brought into play \n"
            "3.i.c4 \x1bg6 4.0-0 \x1bxe4? 5.i.xf7t '41e7 6.:Be1 \x1bf4 7.:Bxe5t! '4ixf7")
    for t in tokenize(text):
        assert text[t.start:t.end] == t.raw


def test_diagram_labels_do_not_break_a_run():
    text = "1.e4 e5 2.Nf3 \n5 \nNc6 3.Bb5"
    (seq,) = find_sequences(text)
    assert [t.raw for t in seq.moves] == ["e4", "e5", "Nf3", "Nc6", "Bb5"]


# ---------------------------------------------------------------------------
# Runs of moves
# ---------------------------------------------------------------------------
def test_note_run_starting_with_black():
    text = "Or 16 ... Wfxe5 17.Wfxe5 dxe5 1 8.g6 and mate is unstoppable."
    (seq,) = find_sequences(text)
    assert seq.first_number == 16 and seq.black_first and seq.depth == 0
    assert [(t.raw, t.number, t.black) for t in seq.moves] == [
        ("Wfxe5", 16, True), ("Wfxe5", 17, False), ("dxe5", 17, True), ("g6", 18, False)]


def test_parenthesised_sub_lines_have_depth():
    text = ("by 1 8.Wfc4t Wff7 (or 1 8 .. .1':!:£7; Black no longer has ... d5 available!) "
            "19.:B:h8#.")
    seqs = find_sequences(text)
    got = [(s.first_number, s.black_first, s.depth, [t.raw for t in s.moves]) for s in seqs]
    assert got == [
        (18, False, 0, ["Wfc4t", "Wff7"]),
        (18, True, 1, [".1':!:£7"]),
        (None, True, 1, ["d5"]),
        (19, False, 0, [":B:h8#"]),
    ]


def test_nested_parentheses():
    text = "12.Nf3 (12.Ne2 Nc6 (12...Nd7 13.f4) 13.d4) 12...Nc6 13.d4"
    got = [(s.first_number, s.black_first, s.depth) for s in find_sequences(text)]
    assert got == [(12, False, 0), (12, False, 1), (12, True, 2), (13, False, 1),
                   (12, True, 0)]


def test_a_long_square_bracket_stays_open_and_a_colon_joins_moves():
    """A note in square brackets runs on for a page (alekhine p27: "[ Topalov
    may have been better off entering the firestorm with 13.dxc5!? : Nxc3!
    ... 16.Qxe1 ( ... ) 16...Qxd3 17.Ne5! ... ]"): its runs keep their depth
    past a long comment and a closed parenthesis; and a colon set apart
    between two moves joins them."""
    prose = "The knight addresses the white queen with offensive brashness. " * 12
    text = (f"13.Be4 [ 13.dxc5!? : Nxc3! {prose} 14.bxc3 Bxc3 15.Bh6 Bxe1 16.Qxe1 "
            f"( 16.Bxf8 Kxf8 ) 16...Qxd3 17.Ne5! ] 13...cxd4")
    got = [(s.first_number, s.black_first, s.depth, [t.raw for t in s.moves])
           for s in find_sequences(text)]
    assert got == [
        (13, False, 0, ["Be4"]),
        (13, False, 1, ["dxc5!?", "Nxc3!"]),
        (14, False, 1, ["bxc3", "Bxc3", "Bh6", "Bxe1", "Qxe1"]),
        (16, False, 2, ["Bxf8", "Kxf8"]),
        (16, True, 1, ["Qxd3", "Ne5!"]),
        (13, True, 0, ["cxd4"]),
    ]


def test_run_side_settled_by_later_number():
    # "37.." could be either side; "3 8." two moves later shows it was White
    text = "37..1':!:d7 l:txd7 3 8.Axc4 bc4"
    (seq,) = find_sequences(text)
    assert (seq.first_number, seq.black_first, seq.side_known) == (37, False, True)
    assert [(t.number, t.black) for t in seq.moves] == [(37, False), (37, True), (38, False),
                                                       (38, True)]


def test_mate_ends_a_run():
    text = "6.i.xf7# \n5 \nI.e4 e5"
    seqs = find_sequences(text)
    assert [(s.first_number, [t.raw for t in s.moves]) for s in seqs] == [
        (6, ["i.xf7#"]), (1, ["e4", "e5"])]


# ---------------------------------------------------------------------------
# Decoding
# ---------------------------------------------------------------------------
def test_decode_clean_english():
    text = "1.e4 e5 2.Nf3 Nc6 3.Bb5 a6 4.Ba4 Nf6 5.O-O Be7 6.Re1 b5 7.Bb3 d6 8.c3 O-O"
    decs = decode(chess.Board(), find_sequences(text)[0].tokens)
    assert [d.san for d in decs] == ["e4", "e5", "Nf3", "Nc6", "Bb5", "a6", "Ba4", "Nf6",
                                     "O-O", "Be7", "Re1", "b5", "Bb3", "d6", "c3", "O-O"]
    assert all(d.status == "ok" for d in decs)
    assert decs[-1].fen == ("r1bq1rk1/2p1bppp/p1np1n2/1p2p3/4P3/1BP2N2/PP1P1PPP/RNBQR1K1 "
                            "w - - 1 9")


def test_decode_junk_glyphs():
    assert sans("1.e4 e5 2.ti)f3 ti)c6 3.i.b5 a6") == ["e4", "e5", "Nf3", "Nc6", "Bb5", "a6"]


PRIMER_LINE = "l.d4 g6 2.e4 Ag7 3.ti)f3 d6 4.ti)c3 \x18d7 5 . .ic4 ti)gf6?"
PRIMER_SANS = ["d4", "g6", "e4", "Bg7", "Nf3", "d6", "Nc3", "Nd7", "Bc4", "Ngf6"]


def test_decode_primer_line_with_seeded_glyphs():
    decs = decode(chess.Board(), find_sequences(PRIMER_LINE)[0].tokens,
                  glyphs=GlyphModel(seed=True))
    assert [d.san for d in decs] == PRIMER_SANS
    assert all(d.status == "ok" for d in decs)
    assert decs[-1].annotation == "?"


def test_decode_primer_line_without_any_glyph_knowledge():
    # The run itself settles the junk: "ti)gf6" needs two knights able to
    # reach f6, so "\x18d7" was a knight move, and "ti)" is a knight throughout.
    assert sans(PRIMER_LINE) == PRIMER_SANS


def test_decode_ocr_digits_and_squares():
    text = "1.e4 e5 2.ti)f3 ti)c6 3.i.c4 i.c5 4.0-0 ti)f6 5.J3el 0-0 6.c3 d6 7.h3 h6 8.d4 i.h6"
    assert sans(text, glyphs=GlyphModel(seed=True))[8] == "Re1"


def test_fl_ligature_reads_as_f2_when_the_moves_need_it():
    # OCR reads "f2" as the "fl" ligature: "i>fl" is Kf1 or Kf2, and the
    # following moves decide (here 3.Kf3 needs the king on f2)
    b = chess.Board("8/8/8/4k3/8/8/3Q4/4K3 w - - 0 1")
    text = "1.\x1bd7 <it>e4 2.i>fl i>e5 3.i>f3 <it>f6 4.i>f4"
    assert sans(text, b, glyphs=GlyphModel(seed=True)) == [
        "Qd7", "Ke4", "Kf2", "Ke5", "Kf3", "Kf6", "Kf4"]
    # an "l" of any other file is no 2: "el" is e1 or nothing
    assert all("e2" not in p["squares"] for p in parse_move_text("Rel"))
    assert any("f2" in p["squares"] for p in parse_move_text("Rfl"))
    # when both readings are legal and nothing decides, "fl" is f1
    b = chess.Board("4k3/8/8/8/8/8/8/4K2R w - - 0 1")
    assert sans("1.\x1dfl Kd7", b, glyphs=GlyphModel(seed=True)) == ["Rf1", "Kd7"]


def test_an_l_whose_file_letter_was_lost_is_the_fl_ligatures():
    # OCR lost the f of the "fl" ligature, or set it as another letter: the
    # Primer p255 prints "23.Rf2" for "J:Ul", p344 "16.Rf2" for "JU'l". The
    # "l" is then a 2 as well as a 1 or a 7 (here only the rook's f2 is legal)
    from chessbook.movetext import Token
    b = chess.Board("6k1/8/8/8/8/5P2/8/4BRK1 w - - 0 1")
    for raw in ("J:Ul", "JU'l"):
        d = decode(b, [Token("move", raw, 0, len(raw), number=1, black=False, shape=("R", 0.99))])[0]
        assert (d.san, d.status) == ("Rf2", "ok"), raw
    assert any("f2" in p["squares"] for p in parse_move_text("J:Ul"))
    # an "l" after a file letter that is no f stays a 1 or a 7
    assert all("e2" not in p["squares"] for p in parse_move_text("J:el"))
