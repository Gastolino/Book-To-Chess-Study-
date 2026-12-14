"""Reading the file letters and ranks of a ClearScan book by their glyphs' pictures.

The generated page is set in an embedded font whose text layer names some
glyphs by another character, as ClearScan's OCR does: the glyph of the
Cyrillic "һ", drawn as an h, is named "b"; that of the Cyrillic "а",
drawn as an a, is named "8"; that of the Cyrillic "х", drawn as an x, is
named "b" too; that of the Cyrillic "с", drawn as a c, is named "f", a
letter that is no twin of c.
"""
import re

import numpy as np
import pymupdf
import pytest

from chessbook import pdftext as pt

from chessbook import letterglyphs as lg  # noqa: E402

NAMED = {"һ": "b", "а": "8", "х": "b", "с": "f"}
LINES = ["1 b4 h5 b6 h3 b4 h5 2 b3 h4 b5 h6 a5 a6 8.",
         "3 bxa3 hxg4 b5 h6 b3 h4 a4 a3 18 28",
         "4 b6 h5 b2 h2 b7 h7 a6 a5 38 48",
         "5 a2 a7 b1 h1 58 68 78 88 a4 a8",
         "Here 22 һ4! is strong, and 25 а3!! too.",
         "In 1983 the х was born, 23 а4 a2.",
         "24 Qeх and Kfх+ win.",
         "6 c4 c5 c6 c3 c2 c7 f4 f5 f6 f3 f2 f7 c4 f4",
         "7 c5 f5 c6 f6 c3 f3 and 26 Qс5 wins."]


def fake_clearscan(path):
    """The page, with the text layer naming NAMED's glyphs by their twins."""
    doc = pymupdf.open()
    page = doc.new_page(width=420, height=360)
    page.insert_font(fontname="F0", fontbuffer=pymupdf.Font("tiro").buffer)
    y = 40
    for line in LINES:
        page.insert_text((20, y), line, fontname="F0", fontsize=12)
        y += 22
    # the text layer: each glyph named by the character it was set for, or
    # by NAMED's twin
    names = {}
    for span in page.get_texttrace():
        for ch in span["chars"]:
            names[ch[1]] = NAMED.get(chr(ch[0]), chr(ch[0]))
    body = "".join(f"<{gid:04x}> <{ord(c):04x}>\n" for gid, c in sorted(names.items()) if gid >= 0)
    cmap = ("/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
            "/CIDSystemInfo <</Registry(Adobe)/Ordering(UCS)/Supplement 0>> def\n"
            "/CMapName /Adobe-Identity-UCS def /CMapType 2 def\n"
            "1 begincodespacerange <0000> <FFFF> endcodespacerange\n"
            f"{len(names)} beginbfchar\n{body}endbfchar\n"
            "endcmap CMapName currentdict /CMap defineresource pop end end")
    xref = page.get_fonts()[0][0]
    doc.update_stream(int(doc.xref_get_key(xref, "ToUnicode")[1].split()[0]), cmap.encode())
    doc.save(path)
    return pymupdf.open(path)


def glyph_of(doc, drawn):
    """(font, glyph id) of the glyph that draws the character drawn."""
    font = pymupdf.Font("tiro")
    gid = font.has_glyph(ord(drawn))
    fonts = {s["font"] for s in doc[0].get_texttrace()}
    assert len(fonts) == 1
    return fonts.pop(), gid


def test_fake_page_names_glyphs_by_their_twins(tmp_path):
    doc = fake_clearscan(tmp_path / "cs.pdf")
    text = doc[0].get_text()
    assert "22 b4!" in text and "25 8" in text and "the b was" in text


def test_glyph_drawn_as_the_twin_of_its_name_reads_as_drawn(tmp_path):
    """The glyph named b that draws an h, and the glyph named 8 that draws an
    a, used once each, are read as what they draw; the glyph named b that
    draws an x is no b and no h, and is left as named, and so are the
    glyphs drawn as they are named."""
    doc = fake_clearscan(tmp_path / "cs.pdf")
    assert lg.drawn_squares(doc) == {glyph_of(doc, "һ"): "h", glyph_of(doc, "а"): "a"}


def test_glyph_drawn_as_another_letter_than_a_twin_reads_as_drawn():
    """A glyph used once whose picture is the font's f as closely as the
    samples of f are (KIA p207: the text names it "d" in "id8", printed Bf8),
    and far from the font's d, reads as f, though d and f are no twins; one
    that lies only nearer another letter than its own (KIA p159's "b" of
    "Rb4", a blot nearer the a's mean) keeps its name."""
    rng = np.random.default_rng(1)
    shapes = {x: rng.random(lg.S * lg.S).astype(np.float32) for x in "abdf"}
    pictures, named, uses = {}, {}, {}
    for x, base in shapes.items():
        for j in range(4):
            k = ("F", f"{x}{j}")
            pictures[k] = base + rng.normal(0, 0.02, base.shape).astype(np.float32)
            named[k], uses[k] = x, 20
    pictures[("F", "lone")] = shapes["f"] + rng.normal(0, 0.02, lg.S * lg.S).astype(np.float32)
    named[("F", "lone")], uses[("F", "lone")] = "d", 1
    pictures[("F", "blot")] = 0.4 * shapes["b"] + 0.6 * shapes["a"]
    named[("F", "blot")], uses[("F", "blot")] = "b", 1
    out = lg.name_glyphs(pictures, named, uses)
    assert out == {("F", "lone"): "f"}


def test_letter_map_reads_a_glyph_as_another_letter_than_a_twin(tmp_path):
    """The glyph named f that draws a c reads as c in the square of a move
    ("26 Qf5" printed Qc5), and the other f glyphs stay f."""
    doc = fake_clearscan(tmp_path / "cs.pdf")
    assert "26 Qf5" in doc[0].get_text()
    pt.set_letter_map(doc, {glyph_of(doc, "с"): "c"})
    text = " ".join(ln["text"] for ln in pt.page_lines(doc, 0))
    assert "26 Qc5" in text and "c4 f4" in text


def test_glyph_the_moves_read_as_named_keeps_its_name(tmp_path):
    """A glyph the moves showed to draw what it is named by is a sample of
    that character, not a glyph to read otherwise."""
    doc = fake_clearscan(tmp_path / "cs.pdf")
    key = glyph_of(doc, "һ")
    assert key not in lg.drawn_squares(doc, known={key: "b"})


def test_digit_glyph_drawn_as_a_file_reads_as_that_file(tmp_path):
    """A glyph named as a digit that draws a file letter reads as that file
    where it stands before a rank ("25 'ii'83!!" for Qa3), and nowhere else:
    a digit beside other digits (a year) stays a digit."""
    doc = fake_clearscan(tmp_path / "cs.pdf")
    mapping = {glyph_of(doc, "һ"): "h", glyph_of(doc, "а"): "a"}
    before = " ".join(ln["text"] for ln in pt.page_lines(doc, 0))
    assert "22 b4!" in before and re.search(r"25 8\S*!!", before)
    pt.set_letter_map(doc, mapping)
    text = " ".join(ln["text"] for ln in pt.page_lines(doc, 0))
    assert "22 h4!" in text
    assert re.search(r"25 a\S*!!", text) and "23 a4" in text
    assert "1983" in text


def test_letter_glyph_drawn_as_a_rank_reads_as_that_rank(tmp_path):
    """A glyph named as a letter that draws a rank (KIA's "a" for the 8 of
    "Qe8") reads as that rank where it stands after a file letter, and as
    named elsewhere."""
    doc = fake_clearscan(tmp_path / "cs.pdf")
    pt.set_letter_map(doc, {glyph_of(doc, "\u0445"): "8"})
    text = " ".join(ln["text"] for ln in pt.page_lines(doc, 0))
    assert "24 Qe8 and Kf8+ win." in text
    assert "the b was" in text


def test_square_twins_takes_the_pictures_where_the_moves_do_not_tell(tmp_path):
    """The last pass reads the glyphs of the squares by what they draw:
    assemble.square_twins gives the glyphs the moves read as another letter,
    and the glyphs whose pictures draw another where no move tells."""
    from types import SimpleNamespace
    from chessbook.assemble import square_twins
    doc = fake_clearscan(tmp_path / "cs.pdf")
    twins = square_twins(SimpleNamespace(nodes={}), doc)
    assert twins == {glyph_of(doc, "һ"): "h", glyph_of(doc, "а"): "a"}
