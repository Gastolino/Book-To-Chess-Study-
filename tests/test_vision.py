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
