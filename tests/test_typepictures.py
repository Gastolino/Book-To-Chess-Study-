"""Tests for chessbook.typepictures: words that the text layer kept only as
pictures (ClearScan keeps a word it cannot read as a small image of the
scan, with no text under it), read by the book's own glyphs.

The generated book of test_assemble is changed as such a book is made: the
text of one move is taken out of the page and a picture of the move, as the
page drew it, is put in its place.
"""
import sys
from pathlib import Path

import pymupdf
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from chessbook import pdftext, typepictures  # noqa: E402
from chessbook.assemble import build_book  # noqa: E402
from test_assemble import MAIN_SAN, make_book  # noqa: E402

pytestmark = pytest.mark.skipif(not typepictures.usable(), reason="numpy and OpenCV are needed")


def keep_as_picture(src, dst, page, word, nth=0):
    """dst: the book src with the nth word `word` of page (1-based) kept only
    as a picture: its text taken out, a picture of it (as the page drew it,
    at 300 dpi, black and white) put in its place. Returns the word's box."""
    doc = pymupdf.open(src)
    pg = doc[page - 1]
    rect = pg.search_for(word)[nth]
    box = pymupdf.Rect(rect.x0 - 1, rect.y0, rect.x1 + 1, rect.y1)
    pix = pg.get_pixmap(matrix=pymupdf.Matrix(300 / 72, 300 / 72), clip=box,
                        colorspace=pymupdf.csGRAY, alpha=False)
    # black and white, as a scan's picture
    samples = bytes(0 if v < 128 else 255 for v in pix.samples)
    bw = pymupdf.Pixmap(pymupdf.csGRAY, pix.width, pix.height, samples, False)
    pg.add_redact_annot(rect)
    pg.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE)
    pg.insert_image(box, pixmap=bw)
    doc.save(dst)
    return box


@pytest.fixture(scope="module")
def pictured(tmp_path_factory):
    d = tmp_path_factory.mktemp("typepictures")
    src = d / "book.pdf"
    make_book(src)
    dst = d / "pictured.pdf"
    box = keep_as_picture(src, dst, 4, "Nc6")
    return dst, box


def test_the_picture_is_found_and_read(pictured):
    path, box = pictured
    doc = pymupdf.open(path)
    assert "Nc6" not in doc[3].get_text()          # the text layer lost the move
    lines = pdftext.page_lines(doc, 3)
    got = [ln for ln in lines if ln.get("picture")]
    assert [ln["text"] for ln in got] == ["Nc6"]
    assert got[0]["role"] == "moves"               # in the font of the move beside it
    assert pymupdf.Rect(got[0]["bbox"]).intersects(box)


def test_no_picture_of_type_where_the_text_is_whole(tmp_path):
    src = tmp_path / "book.pdf"
    make_book(src, box=True)       # a shaded box: a picture, but no type
    doc = pymupdf.open(src)
    for i in range(doc.page_count):
        assert not [ln for ln in pdftext.page_lines(doc, i) if ln.get("picture")]


def test_a_move_read_from_a_picture_is_guessed_and_its_line_goes_on(pictured, tmp_path):
    path, box = pictured
    book = build_book(path, output_dir=tmp_path / "out", books_dir=tmp_path / "books",
                      write=False, corrections={})
    nodes = book["nodes"]
    marks = [m for pg in book["pages"] if pg["page"] == 4 for m in pg["marks"]]
    pic = [m for m in marks if m["node"] and pymupdf.Rect(m["bbox"]).intersects(box)]
    assert len(pic) == 1
    n = nodes[pic[0]["node"]]
    assert n["san"] == "Nc6" and n["number"] == 2 and n["black"]
    # the program's reading of a picture, not the print's text: never green
    assert n["status"] == "guessed" and pic[0]["status"] == "guessed"
    # the line runs on through it as printed
    line, cur = [], pic[0]["node"]
    while nodes[cur].get("parent") is not None and nodes[cur].get("san"):
        line.append(nodes[cur]["san"])
        cur = nodes[cur]["parent"]
    assert list(reversed(line)) == MAIN_SAN[:4]
    after = [c for c in nodes[pic[0]["node"]]["children"] if nodes[c]["san"] == "Bc4"]
    assert after and nodes[after[0]]["status"] == "ok"
