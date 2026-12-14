"""Reading the file letters and ranks of a ClearScan book by their glyphs' pictures.

The generated page is set in an embedded font whose text layer names some
glyphs by another character, as ClearScan's OCR does: the glyph of the
Cyrillic "һ", drawn as an h, is named "b"; that of the Cyrillic "а",
drawn as an a, is named "8"; that of the Cyrillic "х", drawn as an x, is
named "b" too.
"""
import re
from collections import defaultdict

import pymupdf
import pytest

from chessbook import pdftext as pt

from chessbook import letterglyphs as lg  # noqa: E402

NAMED = {"һ": "b", "а": "8", "х": "b"}
LINES = ["1 b4 h5 b6 h3 b4 h5 2 b3 h4 b5 h6 a5 a6 8.",
         "3 bxa3 hxg4 b5 h6 b3 h4 a4 a3 18 28",
         "4 b6 h5 b2 h2 b7 h7 a6 a5 38 48",
         "5 a2 a7 b1 h1 58 68 78 88 a4 a8",
         "Here 22 һ4! is strong, and 25 а3!! too.",
         "In 1983 the х was born, 23 а4 a2.",
         "24 Qeх and Kfх+ win."]


def fake_clearscan(path):
    """The page, with the text layer naming NAMED's glyphs by their twins."""
    doc = pymupdf.open()
    page = doc.new_page(width=420, height=300)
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


def fake_two_fonts(path):
    """A page set in two fonts, as ClearScan traces a book's body and its
    bold moves into fonts of their own: the regular font draws b and h often,
    the bold font draws one line, "22 һ4! b5 b6", whose Cyrillic "һ" (an h)
    the text layer names "b", and no h of its own."""
    doc = pymupdf.open()
    page = doc.new_page(width=420, height=200)
    page.insert_font(fontname="F0", fontbuffer=pymupdf.Font("tiro").buffer)
    page.insert_font(fontname="F1", fontbuffer=pymupdf.Font("tibo").buffer)
    y = 40
    for line in ["1 b4 h5 b6 h3 b4 h5 2 b3 h4 b5 h6 b2 h2",
                 "3 b5 h6 b3 h4 b1 h1 b7 h7 b8 h8 b2 h3"]:
        page.insert_text((20, y), line, fontname="F0", fontsize=12)
        y += 22
    page.insert_text((20, y), "22 һ4! b5 b6", fontname="F1", fontsize=12)
    names = defaultdict(dict)
    for span in page.get_texttrace():
        for ch in span["chars"]:
            names[span["font"]][ch[1]] = NAMED.get(chr(ch[0]), chr(ch[0]))
    for f in page.get_fonts():
        font = next(k for k in names if k.replace("-", "") == f[3].replace(" ", ""))
        body = "".join(f"<{gid:04x}> <{ord(c):04x}>\n" for gid, c in sorted(names[font].items())
                       if gid >= 0)
        cmap = ("/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
                "/CIDSystemInfo <</Registry(Adobe)/Ordering(UCS)/Supplement 0>> def\n"
                "/CMapName /Adobe-Identity-UCS def /CMapType 2 def\n"
                "1 begincodespacerange <0000> <FFFF> endcodespacerange\n"
                f"{len(names[font])} beginbfchar\n{body}endbfchar\n"
                "endcmap CMapName currentdict /CMap defineresource pop end end")
        doc.update_stream(int(doc.xref_get_key(f[0], "ToUnicode")[1].split()[0]), cmap.encode())
    doc.save(path)
    return pymupdf.open(path)


def test_glyph_of_a_font_with_few_samples_is_compared_across_fonts(tmp_path):
    """A glyph of a font that draws too few b's and h's of its own to tell
    them apart (the bold "һ" named "b") is compared with the samples of the
    book's other fonts: it is nearer their h than their b, and reads as h."""
    doc = fake_two_fonts(tmp_path / "two.pdf")
    assert "22 b4!" in doc[0].get_text()
    bold = next(s["font"] for s in doc[0].get_texttrace() if "Bold" in s["font"])
    gid = pymupdf.Font("tibo").has_glyph(ord("һ"))
    assert lg.drawn_squares(doc) == {(bold, gid): "h"}
