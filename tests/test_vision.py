"""The vision reader's own parts that need no API call."""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "audit"))

from chessbook import vision  # noqa: E402


def test_run_moves_follows_the_printed_numbers():
    assert vision.run_moves("12.Re1! 12...f5? 13.Nxf5 Qxd1 14.Raxd1") == [
        (12, False, "Re1"), (12, True, "f5"), (13, False, "Nxf5"), (13, True, "Qxd1"),
        (14, False, "Raxd1")]


def test_run_moves_keeps_an_unread_move_and_long_notation():
    assert vision.run_moves("11...0-0 12 a4 Ng1-f3 13.?") == [
        (11, True, "O-O"), (12, False, "a4"), (12, True, "Ng1-f3"), (13, False, "?")]


def test_run_moves_needs_a_number():
    assert vision.run_moves("Bg7") == []


def test_a_page_renders_within_the_models_limits():
    for w, h in ((392.4, 633.6), (595, 842), (455, 680)):
        z = vision.render_zoom(w, h)
        assert max(w, h) * z <= vision.MAX_EDGE
        assert math.ceil(w * z / 28) * math.ceil(h * z / 28) <= vision.MAX_PATCHES


def test_the_comparison_keys_a_move_by_piece_and_square():
    import vision_compare
    assert vision_compare.key("Ng1-f3") == vision_compare.key("Nf3")
    assert vision_compare.key("Nxf3+") == vision_compare.key("Nf3")
    assert vision_compare.key("Bf3") != vision_compare.key("Nf3")
    assert vision_compare.key("e8=Q") != vision_compare.key("e8=N")


def test_run_moves_reads_an_l_as_the_digit_1():
    # p167 of Planning prints "38 R1xc5"; the model wrote "Rlxc5"
    assert vision.run_moves("38.Rlxc5 dxc5 39.Rxcl") == [
        (38, False, "R1xc5"), (38, True, "dxc5"), (39, False, "Rxc1")]


def test_each_run_is_aligned_on_its_own():
    # Planning p56: the page prints the game's 25...dxc5 26.Qxd5, then a note
    # 25...Rxc5; the model gave the note's run first
    printed = ["dxc5", "Qxd5", "Rxc5"]
    runs = [[(25, True, "Rxc5")], [(25, True, "dxc5"), (26, False, "Qxd5")]]

    def weight(r, j, i):
        return 1 if vision.move_key(runs[r][j][2])[1:2] == (printed[i][-2:],) else 0

    assert vision.align_runs(3, runs, weight) == {(1, 0): 0, (1, 1): 1, (0, 0): 2}


def test_the_comparison_aligns_runs_given_out_of_page_order():
    import vision_compare
    marks = [{"raw": "dxc5"}, {"raw": "'iVxd5"}, {"raw": "I:txc5"}]
    runs = [[(25, True, "Rxc5")], [(25, True, "dxc5"), (26, False, "Qxd5")]]
    pairs = vision_compare.align(marks, runs, {})
    assert pairs[(1, 0)] == 0 and pairs[(1, 1)] == 1 and pairs[(0, 0)] == 2


def test_the_square_must_be_the_printed_one():
    assert vision.square_agrees("e7+", "Qe7+")
    assert vision.square_agrees("Khl", "Kh1")          # OCR's "l" for the first rank
    assert vision.square_agrees("tLlo", "Nf3")         # ClearScan's sign for f3
    assert not vision.square_agrees("Nxe5", "Nxc5")
    assert vision.square_agrees("0-0", "O-O") and not vision.square_agrees("0-0", "O-O-O")


def test_the_piece_must_be_the_one_the_figurine_table_gives():
    from chessbook.movetext import GlyphModel
    g = GlyphModel()
    g.learn([("'iV", "Q")] * 12)
    assert vision.piece_agrees("'iVxd5", "Qxd5", g)
    assert not vision.piece_agrees("'iVxd5", "Rxd5", g)
    assert not vision.piece_agrees("@@xd5", "Qxd5", g)      # junk the table does not know
    assert vision.piece_agrees("@@xd5", "Qxd5", g, fixed={"@@": "Q"})   # named by the reader
    assert vision.piece_agrees("e7+", "e7+") and not vision.piece_agrees("e7+", "Qe7+")
    assert vision.piece_agrees("Rf3", "Rf3") and not vision.piece_agrees("Rf3", "Nf3")


def test_the_decoder_reads_a_token_as_the_second_readers_move_where_it_is_legal():
    import chess
    from dataclasses import replace
    from chessbook.movetext import decode, tokenize
    toks = tokenize("1.e4 e5 2.Rf3 Nc6")
    plain = decode(chess.Board(), toks, insert=False)
    assert plain[2].status != "ok" and not plain[2].filled
    filled = [replace(t, fill="Nf3") if t.raw == "Rf3" else t for t in toks]
    got = decode(chess.Board(), filled, insert=False)
    assert (got[2].san, got[2].status, got[2].filled) == ("Nf3", "ok", "fill")
    assert got[3].san == "Nc6"
    illegal = [replace(t, fill="Nd4") if t.raw == "Rf3" else t for t in toks]
    assert decode(chess.Board(), illegal, insert=False)[2].san != "Nd4"


def D(status, filled=None):
    from chessbook.movetext import Decoded
    return Decoded("", 0, 0, None, False, None, None, None, status, filled=filled)


def _decoder_with_queen_junk():
    from chessbook.assemble import _Decoder
    from chessbook.movetext import GlyphModel
    g = GlyphModel()
    g.learn([("'iV", "Q")] * 12)
    return _Decoder(g, None)


def test_only_an_unread_token_whose_print_agrees_is_filled(monkeypatch):
    from chessbook import assemble
    from chessbook.movetext import Token
    monkeypatch.setattr(assemble, "FILL_SOLE", True)
    dec = _decoder_with_queen_junk()
    toks = [Token("move", "e4", 0, 2), Token("move", "'iVxd5", 3, 9, vision="Qxd5"),
            Token("move", "@@xd5", 10, 15, vision="Qxd5"), Token("move", "'iVf3", 16, 21,
                                                                  vision="Rf3")]
    seen = []

    def read(ts):
        seen.append([(t.fill, t.fill_sole) for t in ts])
        return [D("ok" if (i == 0 or ts[i].fill) else "failed", "fill" if ts[i].fill else None)
                for i in range(len(ts))]

    out = dec.fill_seen(toks, read)
    # the queen's junk goes with the model's queen move; junk the table does
    # not know is filled only as the one legal move to its square (fill_sole,
    # decided by the decoder on the board); a rook for the queen's junk is
    # left unread
    assert seen[1] == [(None, False), ("Qxd5", False), ("Qxd5", True), (None, False)]
    assert [d.status for d in out] == ["ok", "ok", "ok", "failed"]
    assert out[1].filled == "failed"


def test_a_fill_that_loses_a_move_read_before_is_refused():
    from chessbook.movetext import Token
    dec = _decoder_with_queen_junk()
    toks = [Token("move", "'iVxd5", 0, 6, vision="Qxd5"), Token("move", "e4", 7, 9)]

    def read(ts):
        if ts[0].fill:      # the filled move leaves the next one no reading
            return [D(status="ok", filled="fill"), D(status="failed", filled=None)]
        return [D(status="failed", filled=None), D(status="ok", filled=None)]

    assert [d.status for d in dec.fill_seen(toks, read)] == ["failed", "ok"]


def test_a_fill_for_junk_no_table_knows_plays_only_as_the_sole_move_to_its_square():
    import chess
    from dataclasses import replace
    from chessbook.movetext import decode, tokenize
    # after 1.e4 e5 only the queen can reach h5: the square names the move
    toks = tokenize("1.e4 e5 2.@@h5 Nc6")
    toks = [replace(t, fill="Qh5", fill_sole=True) if t.raw == "@@h5" else t for t in toks]
    got = decode(chess.Board(), toks, insert=False)
    assert (got[2].san, got[2].filled) == ("Qh5", "fill")
    # after 1.e4 e5 2.Nf3 Nc6 the queen, the bishop and the king can all reach
    # e2: the square names no one move, so the fill does not play
    toks = tokenize("1.e4 e5 2.Nf3 Nc6 3.@@e2 Nf6")
    toks = [replace(t, fill="Be2", fill_sole=True) if t.raw == "@@e2" else t for t in toks]
    got = decode(chess.Board(), toks, insert=False)
    assert got[4].filled != "fill"


def test_a_reply_from_the_library_becomes_the_answer_kept():
    reply = {"stop_reason": "end_turn", "text": '{"runs": [{"role": "game", "after": null, '
             '"context": "", "moves": "12.Re1 f5"}], "diagrams": []}', "usage": {"input": 4752, "output": 900}}
    a = vision.answer_from_reply(26, "claude-haiku-5-5", "medium", reply)
    assert a["runs"][0]["moves"] == "12.Re1 f5" and a["usage"] == {"input": 4752, "output": 900}
    cut = vision.answer_from_reply(198, "claude-haiku-5-5", "medium",
                                   {"stop_reason": "max_tokens", "text": "", "usage": {}})
    assert cut["runs"] == [] and cut["stop_reason"] == "max_tokens"
    # the answers the library keeps: an answer cut short, or of another prompt, is left out
    old = dict(a, prompt="v0", page=30)
    got = vision.answers_from_store({"26": a, "198": cut, "30": old})
    assert got == {26: [[(12, False, "Re1"), (12, True, "f5")]]}


def test_only_a_scanned_book_asks_the_second_reader():
    import json
    import pymupdf
    import web_driver_path  # noqa: F401  (tests/web_driver_path.py puts web/ on the path)
    import driver
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "1.e4 e5 2.Nf3 Nc6")
    path = Path(__file__).resolve().parent / "_typeset.pdf"
    doc.save(path)
    try:
        assert json.loads(driver.vision_plan(str(path)))["pages"] == []
        req = json.loads(driver.vision_request(str(path), 1))
        assert req["model"] == vision.APP_MODEL and req["messages"][0]["content"][0]["type"] == "image"
    finally:
        path.unlink()


def test_without_fill_sole_junk_no_table_knows_stays_unread():
    from chessbook.movetext import Token
    dec = _decoder_with_queen_junk()
    toks = [Token("move", "e4", 0, 2), Token("move", "@@xd5", 3, 8, vision="Qxd5")]
    seen = []

    def read(ts):
        seen.append([t.fill for t in ts])
        return [D("ok"), D("failed")]

    dec.fill_seen(toks, read)
    assert seen == [[None, None]]


def test_a_promotion_written_without_its_sign_is_the_same_move():
    assert vision.move_key("d2-d1Q") == vision.move_key("d1=Q")
    assert vision.move_key("e8=Q#") == vision.move_key("e7-e8Q")
    assert vision.move_key("d1=Q") != vision.move_key("d1=N")
