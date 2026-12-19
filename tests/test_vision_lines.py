"""The second reader's lines (chessbook/vision_lines.py): the print as witness."""
import chess

from chessbook import vision_lines as vl
from chessbook.vision import SeenRun


def say(fen, raw, san):
    board = chess.Board(fen)
    return vl.witness(raw, san, board, board.parse_san(san), None)


START = chess.STARTING_FEN
# 1.e4 d5: the e-pawn can take on d5
SCANDI = "rnbqkbnr/ppp1pppp/8/3p4/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2"


def test_the_print_bears_a_pawn_move_and_a_capture():
    assert say(START, "e4", "e4") == "bears"
    assert say(SCANDI, "exd5", "exd5") == "bears"


def test_a_printed_capture_denies_a_move_that_takes_nothing():
    # Planning p64 prints "gxh6": a run played from a parent whose board has
    # nothing on h6 is on the wrong board
    assert say(START, "gxf3", "f3") == "denies"


def test_a_pawn_capture_must_be_of_the_printed_file():
    assert say(SCANDI, "cxd5", "exd5") == "denies"


def test_another_square_denies():
    assert say(START, "e3", "e4") == "denies"


def test_junk_no_table_knows_bears_only_the_one_move_to_its_square():
    # only the queen reaches h5 after 1.e4 e5; the king, the queen and the
    # bishop all reach e2
    open_ = "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2"
    assert say(open_, "@@h5", "Qh5") == "bears"
    assert say(open_, "@@e2", "Be2") == "silent"


def test_no_token_says_nothing():
    board = chess.Board()
    assert vl.witness("", "e4", board, board.parse_san("e4"), None) == "silent"


def test_a_parent_is_scored_by_the_moves_the_print_bears_out():
    run = SeenRun([(1, False, "e4"), (1, True, "d5"), (2, False, "exd5")], "variation")
    raws = {0: "e4", 1: "d5", 2: "exd5"}
    assert vl.borne(START, run, 0, raws, None) == 3
    # from a board where e4 is already played, the run's first move is no move
    after_e4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"
    assert vl.borne(after_e4, run, 0, raws, None) == 0
    assert vl.legal_run(START, run) == 3


def test_a_run_keeps_its_role_and_parent():
    from chessbook.vision import seen_run
    r = seen_run({"role": "threat", "after": "12.Qd3", "moves": "13.Bxb7 Bxb7"})
    assert r == [(13, False, "Bxb7"), (13, True, "Bxb7")]
    assert (r.role, r.after) == ("threat", "12.Qd3")
    import pickle
    back = pickle.loads(pickle.dumps(r))
    assert back == r and back.role == "threat"


def test_a_capture_printed_with_a_square_sign_denies_a_plain_move():
    # Planning p60: "gxO" prints 15.gxf3 (ClearScan's "O" for f3), and was
    # aligned with the model's 14.f3, a move that takes nothing
    assert say(START, "gxO", "f3") == "denies"
