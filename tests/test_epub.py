"""EPUB books (chessbook/epub.py): an EPUB is laid out into PDF pages, the
same bytes each time, beside the EPUB as <name>.epub.pdf; the book is then
read like a PDF book. The EPUB is built here (tests/epub_fixture.py)."""
import hashlib
import io
import os
import sys
import zipfile
from pathlib import Path

import pymupdf
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from chessbook import epub  # noqa: E402
from epub_fixture import make_epub  # noqa: E402

LOCKED = "This EPUB is locked by its seller, so the program cannot read it."
assert epub.LOCKED == LOCKED


def test_an_epub_is_known_by_its_first_bytes_or_its_name(tmp_path):
    head = make_epub(tmp_path / "x.epub").read_bytes()[:58]
    assert epub.is_epub(head)
    assert not epub.is_epub(b"%PDF-1.7\n" + bytes(49))
    # a book file saved from the library is a zip too, with no mimetype entry
    with zipfile.ZipFile(tmp_path / "x.chessbook", "w") as z:
        z.writestr("book.json", "{}")
    assert not epub.is_epub((tmp_path / "x.chessbook").read_bytes()[:58], "x.chessbook")
    assert epub.is_epub(b"PK\x03\x04", "Book.EPUB")


def test_convert_gives_the_same_pdf_each_time(tmp_path):
    data = make_epub(tmp_path / "x.epub").read_bytes()
    a, b = epub.convert(data), epub.convert(data)
    assert a[:5] == b"%PDF-"
    assert hashlib.sha256(a).hexdigest() == hashlib.sha256(b).hexdigest()
    doc = pymupdf.open("pdf", a)
    assert all((pg.rect.width, pg.rect.height) == epub.PAGE for pg in doc)
    assert doc.metadata["title"] == "Little Epub"
    assert [t[1] for t in doc.get_toc()] == ["Chapter 1", "Exercises"]
    assert doc.metadata["keywords"] == epub.fingerprint(data)
    # every picture lies on its page
    rects = [r for pg in doc for img in pg.get_images(full=True)
             for r in pg.get_image_rects(img[0]) if r in pg.rect]
    assert len(rects) == sum(len(pg.get_image_rects(img[0])) for pg in doc
                             for img in pg.get_images(full=True)) == 2


def test_as_pdf_writes_the_pdf_once_beside_the_epub(tmp_path, monkeypatch):
    src = make_epub(tmp_path / "x.epub")
    own = tmp_path / "x.pdf"
    own.write_bytes(b"%PDF-1.7 the reader's own file")
    pdf = epub.as_pdf(src)
    assert pdf == tmp_path / "x.epub.pdf" and pdf.stem == "x.epub"
    assert pdf.read_bytes()[:5] == b"%PDF-"
    t = pdf.stat().st_mtime_ns
    assert epub.as_pdf(src) == pdf and pdf.stat().st_mtime_ns == t
    assert own.read_bytes() == b"%PDF-1.7 the reader's own file"
    # a PDF comes back as it is
    assert epub.as_pdf(own) == own
    # a newer EPUB of the same bytes is the same book: its PDF is kept
    os.utime(src, ns=(t + 10**9, t + 10**9))
    assert epub.as_pdf(src) == pdf and pdf.stat().st_mtime_ns == t
    # another EPUB in its place is laid out again, even with an older date
    # (cp -p, unzip, rsync -t)
    make_epub(src, title="Another Epub")
    os.utime(src, ns=(t - 3600 * 10**9, t - 3600 * 10**9))
    epub.as_pdf(src)
    assert pymupdf.open(pdf).metadata["title"] == "Another Epub"
    # and so is a PDF laid out at another font size (or by another MuPDF)
    t = pdf.stat().st_mtime_ns
    monkeypatch.setattr(epub, "FONT", epub.FONT + 1)
    epub.as_pdf(src)
    assert pdf.stat().st_mtime_ns != t
    assert pymupdf.open(pdf).metadata["keywords"] == epub.fingerprint(src.read_bytes())


def test_a_zip_that_is_no_epub_or_a_locked_epub_is_refused(tmp_path):
    with zipfile.ZipFile(tmp_path / "plain.epub", "w") as z:
        z.writestr("a.txt", "no book")
    with pytest.raises(epub.EpubError, match="cannot read this file as an EPUB book"):
        epub.as_pdf(tmp_path / "plain.epub")
    locked = make_epub(tmp_path / "locked.epub", encrypted=True)
    with pytest.raises(epub.EpubError) as e:
        epub.convert(locked.read_bytes())
    assert str(e.value) == LOCKED
    # Adobe's lock (rights.xml) is a lock too
    with pytest.raises(epub.EpubError, match="locked by its seller"):
        epub.convert(make_epub(tmp_path / "adept.epub", rights=True).read_bytes())


def _zip(entries):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, text in entries.items():
            z.writestr(name, text)
    return zipfile.ZipFile(io.BytesIO(out.getvalue()))


def test_an_epub_that_only_hides_its_fonts_is_not_locked(tmp_path):
    """Publishers obfuscate the fonts of books with no DRM (encryption.xml with
    the IDPF or the Adobe font algorithm): MuPDF reads their text."""
    from epub_fixture import AES, IDPF_FONTS, encryption_xml
    data = make_epub(tmp_path / "fonts.epub", obfuscated_fonts=True).read_bytes()
    assert zipfile.ZipFile(tmp_path / "fonts.epub").read("META-INF/encryption.xml")
    doc = pymupdf.open("pdf", epub.convert(data))
    assert "Smith - Jones" in "".join(pg.get_text() for pg in doc)
    # the same encryption.xml that also encrypts a chapter is a lock
    z = zipfile.ZipFile(io.BytesIO(data))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as w:
        for info in z.infolist():
            body = z.read(info)
            if info.filename == "META-INF/encryption.xml":
                body = encryption_xml([(IDPF_FONTS, "OEBPS/fonts/a.otf"), (AES, "OEBPS/ch1.xhtml")])
            w.writestr(info, body)
    with pytest.raises(epub.EpubError, match="locked by its seller"):
        epub.convert(out.getvalue())
    enc = "META-INF/encryption.xml"
    # a font encrypted with another algorithm is no font obfuscation
    assert epub.is_locked(_zip({enc: encryption_xml([(AES, "OEBPS/f.otf")])}))
    # and the font algorithm on a picture hides more than a font
    assert epub.is_locked(_zip({enc: encryption_xml([(IDPF_FONTS, "OEBPS/board1.png")])}))
    assert not epub.is_locked(_zip({enc: encryption_xml([(IDPF_FONTS, "OEBPS/Fonts/Charis.TTF")])}))
    assert epub.is_locked(_zip({enc: "<not xml"}))
    assert epub.is_locked(_zip({"META-INF/sinf.xml": "<sinf/>"}))


def test_the_contents_point_at_the_laid_out_pages(tmp_path):
    """The table of contents' page numbers are those of the 432x648 layout,
    not of MuPDF's default one, which a long book shows."""
    doc = pymupdf.open("pdf", epub.convert(make_epub(tmp_path / "x.epub", prose=20).read_bytes()))
    toc = {t[1]: t[2] for t in doc.get_toc()}
    held = [i + 1 for i, pg in enumerate(doc) if "EXERCISES" in pg.get_text()]
    assert held and toc["Exercises"] == held[0]
    assert "Chapter 1" in doc[toc["Chapter 1"] - 1].get_text()


def test_ligatures_of_the_layout_read_as_their_letters(tmp_path):
    """MuPDF sets ff, fi and fl as ligatures: 8.Rff1 reads as the move of the
    rook on the f-file to f1, not as a move with no file."""
    from chessbook import pdftext
    from chessbook.assemble import build_book
    from test_assemble import line_titled, main_line, sans
    game = ["1.f4 a5 2.a4 b6 3.Ra3 c6", "4.Rf3 d6 5.Nh3 g6", "6.e3 Nd7 7.Be2 Bb7", "8.Rff1"]
    src = make_epub(tmp_path / "x.epub", game=game)
    doc = pymupdf.open(epub.as_pdf(src))
    raw = "".join(c["c"] for pg in doc for b in pg.get_text("rawdict", flags=pdftext._FLAGS)["blocks"]
                  for ln in b.get("lines", ()) for sp in ln["spans"] for c in sp["chars"])
    assert "\ufb00" in raw and "\ufb01" in raw  # the layout does make ligatures
    text = " ".join(ln["text"] for i in range(doc.page_count) for ln in pdftext.page_lines(doc, i))
    assert "Rff1" in text and not set(text) & set(pdftext.LIGATURES)
    book = build_book(src, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    line = line_titled(book, "Smith - Jones")
    assert line["status"] == "ok"
    assert sans(book, main_line(book, line))[-1] == "Rff1"


def test_an_epub_book_is_read_like_a_pdf_book(tmp_path):
    from chessbook.assemble import build_book
    from test_assemble import MAIN_SAN, line_titled, main_line, sans
    book = build_book(make_epub(tmp_path / "x.epub"), output_dir=tmp_path / "output",
                      books_dir=tmp_path / "books")
    assert (tmp_path / "output" / "x.epub" / "book.json").exists()
    assert book["title"] == "Little Epub" and book["pdf"] == "x.epub.pdf"
    game = line_titled(book, "Smith - Jones")
    assert (game["kind"], game["status"]) == ("game", "ok")
    assert sans(book, main_line(book, game)) == MAIN_SAN
    # the first exercise's board picture is a diagram, and its solution waits for its position
    board = book["pages"][2]["diagrams"][0]
    assert (board["kind"], board["label"]) == ("board", "1")
    assert line_titled(book, "Solutions 1")["diagram"] == board["id"]


def test_make_reader_takes_an_epub(tmp_path, monkeypatch, capsys):
    import make_reader
    from chessbook import assemble, corrections, selection
    monkeypatch.setattr(assemble, "OUTPUT_DIR", tmp_path / "output")
    monkeypatch.setattr(selection, "BOOKS_DIR", tmp_path / "books")
    monkeypatch.setattr(corrections, "BOOKS_DIR", tmp_path / "books")
    make_reader.main([str(make_epub(tmp_path / "x.epub")), "--passes", "1"])
    assert (tmp_path / "output" / "x.epub" / "reader" / "index.html").exists()
    assert (tmp_path / "x.epub.pdf").exists()
    locked = make_epub(tmp_path / "locked.epub", encrypted=True)
    capsys.readouterr()
    with pytest.raises(SystemExit) as e:
        make_reader.main([str(locked)])
    # the reason goes to stderr (SystemExit with a message exits with 1), as
    # "Cannot find" does, so that it shows when stdout is redirected
    assert e.value.code == LOCKED
    assert LOCKED not in capsys.readouterr().out


def test_the_command_lines_say_why_an_epub_is_refused(tmp_path, monkeypatch):
    import stage1_inspect
    from chessbook import assemble
    bad = tmp_path / "bad.epub"
    bad.write_bytes(b"not a zip")
    monkeypatch.setattr(assemble, "OUTPUT_DIR", tmp_path / "output")
    with pytest.raises(SystemExit) as e:
        assemble.main([str(bad)])
    assert e.value.code == epub.UNREADABLE
    locked = make_epub(tmp_path / "locked.epub", encrypted=True)
    monkeypatch.setattr(sys, "argv", ["stage1_inspect.py", str(locked)])
    with pytest.raises(SystemExit) as e:
        stage1_inspect.main()
    assert e.value.code == LOCKED


def test_stage1_inspect_reads_the_laid_out_pages(tmp_path, monkeypatch):
    """stage1_inspect x.epub reads x.epub.pdf, the pages the reader shows, and
    writes to output/x.epub/stage1, where the reader looks for them."""
    import json

    import stage1_inspect
    src = make_epub(tmp_path / "x.epub")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["stage1_inspect.py", str(src)])
    stage1_inspect.main()
    assert (tmp_path / "x.epub.pdf").exists()
    out = tmp_path / "output" / "x.epub" / "stage1"
    assert (out / "diagrams.json").exists() and not (tmp_path / "output" / "x").exists()
    assert len(json.loads((out / "diagrams.json").read_text())) == 2


def test_svg_boards_come_through_as_pictures(tmp_path):
    """MuPDF draws an EPUB's SVG board as a picture, so it is a diagram too."""
    from chessbook.assemble import build_book
    book = build_book(make_epub(tmp_path / "s.epub", svg=True), output_dir=tmp_path / "output",
                      books_dir=tmp_path / "books")
    assert [d["kind"] for pg in book["pages"] for d in pg["diagrams"]] == ["board", "board"]


# A game as calibre converts it from a Kindle book: the numbers have no dots,
# Black's move after a note is "2 ... Nc6", the game is bold and the notes are
# not, in spans of one paragraph.
def _spans(*parts):
    """A paragraph whose parts take turns: bold for the game's moves (the
    first part), plain for the notes."""
    return "<p>" + " ".join(f"<b>{t}</b>" if k % 2 == 0 else f"<span>{t}</span>"
                            for k, t in enumerate(parts)) + "</p>"


def _kindle_game(*paragraphs):
    return "<p><b>Smith - Jones,</b> London 1901</p>" + "".join(paragraphs)


def test_a_note_in_brackets_between_the_moves_of_the_game_is_a_variation(tmp_path):
    """"2 Nf3 (2 Bc4 Nf6!) 2 ... Nc6", the bracket in the notes' font between
    moves in the game's font: another second move for White and its answer,
    not Black's second move and White's third."""
    from chessbook.assemble import build_book
    from test_assemble import MAIN_SAN, _variation_after, line_titled, main_line, sans
    chapter = _kindle_game(
        _spans("1 e4 e5 2 Nf3", "(2 Bc4 Nf6!)", "2 ... Nc6 3 Bc4 Nf6"),
        "<p>Black defends with the knight.</p>",
        _spans("4 Ng5 d5 5 exd5 Nxd5", "(5 ... Na5 6 Bb5+)", "6 Nxf7 Kxf7 7 Qf3+ Ke6 8 Nc3"),
        "<p>White has a strong attack.</p>")
    book = build_book(make_epub(tmp_path / "x.epub", chapter=chapter),
                      output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    game = line_titled(book, "Smith - Jones")
    ids = main_line(book, game)
    assert sans(book, ids) == MAIN_SAN, [(u["text"], u["reason"]) for u in book["unattached"]]
    assert game["status"] == "ok"
    assert _variation_after(book, ids[1], ["Bc4", "Nf6"])
    assert _variation_after(book, ids[8], ["Na5", "Bb5+"])


def test_a_board_in_a_picture_with_a_margin_is_a_diagram(tmp_path):
    """An EPUB's diagrams saved as pictures wider than tall, each a whole
    board with white space round it, and no square picture in the book to
    measure a board by: they are boards, in the selection, and the lines
    that start from them read."""
    from chessbook.assemble import build_book
    from test_assemble import ENDING_FEN, line_titled, main_line, sans
    src = make_epub(tmp_path / "x.epub", margin=True)
    first = build_book(src, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    boards = [d for pg in first["pages"] for d in pg["diagrams"]]
    assert [(d["kind"], d["selected"], d["label"]) for d in boards] == [
        ("board_plus", True, "1"), ("board_plus", True, "2")]
    assert line_titled(first, "Solutions 1")["diagram"] == boards[0]["id"]
    book = build_book(src, output_dir=tmp_path / "output", books_dir=tmp_path / "books",
                      diagram_fens={boards[0]["id"]: ENDING_FEN})
    solution = line_titled(book, "Solutions 1")
    assert solution["status"] == "ok"
    assert sans(book, main_line(book, solution)) == ["Rd8+", "Kh7", "Rd7"]


def test_a_move_beside_a_quotation_mark_is_read(tmp_path):
    """An annotator quoted in curly quotes: the move that ends the quotation
    ("in view of 4 c3.’") and the number that opens one ("‘4 d4 exd4") are
    read, so that the moves after them have their place."""
    from chessbook.assemble import build_book
    from chessbook.movetext import find_sequences
    from test_assemble import MAIN_SAN, _variation_after, line_titled, main_line, sans
    seqs = find_sequences("in view of 18 Ng4.’ (Smith) or ‘18 Nd4 Bd7’ and “19 Nc4.”", dotless=True)
    # (the marks are no part of the moves)
    assert [[t.raw for t in s.tokens if t.kind == "move"] for s in seqs] == [
        ["Ng4"], ["Nd4", "Bd7"], ["Nc4"]]
    assert [s.first_number for s in seqs] == [18, 18, 19]
    chapter = _kindle_game(
        _spans("1 e4 e5 2 Nf3 Nc6 3 Bc4"),
        "<p>‘The direct 3 ... Bc5 was premature in view of 4 c3.’ (Brown) The computer does "
        "not agree with this: 4 ... Nf6 5 d4 exd4 with equal chances.</p>",
        _spans("3 ... Nf6"),
        "<p>Brown wrote: ‘4 d4 exd4 5 0-0 is the best line.’</p>",
        _spans("4 Ng5 d5 5 exd5 Nxd5 6 Nxf7 Kxf7 7 Qf3+ Ke6 8 Nc3"),
        "<p>White has a strong attack.</p>")
    book = build_book(make_epub(tmp_path / "x.epub", chapter=chapter),
                      output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    ids = main_line(book, line_titled(book, "Smith - Jones"))
    assert sans(book, ids) == MAIN_SAN
    unplaced = [(u["text"], u["reason"]) for u in book["unattached"]]
    assert _variation_after(book, ids[4], ["Bc5", "c3", "Nf6", "d4", "exd4"]), unplaced
    assert _variation_after(book, ids[5], ["d4", "exd4", "O-O"]), unplaced


def test_cyrillic_letters_that_look_latin_read_as_the_latin_ones(tmp_path):
    """A book translated from Russian keeps a Cyrillic "с", "е" or "а" in
    some squares ("с4", "Nс6", "е2-е4"): they read as c, e and a, in the
    game and in the notes. A Russian word stays as it is."""
    from chessbook import pdftext
    from chessbook.assemble import build_book
    from test_assemble import MAIN_SAN, _variation_after, line_titled, main_line, sans
    chapter = _kindle_game(
        _spans("1 е4 e5 2 Nf3 Nс6 3 Bс4 Nf6"),
        "<p>Black defends with the knight, as Каспаров did.</p>",
        _spans("4 Ng5 d5 5 exd5 Nxd5", "(5 ... Nа5 6 Bb5+)", "6 Nxf7 Kxf7 7 Qf3+ Ke6 8 Nc3"),
        "<p>White has a strong attack.</p>")
    src = make_epub(tmp_path / "x.epub", chapter=chapter)
    book = build_book(src, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    game = line_titled(book, "Smith - Jones")
    ids = main_line(book, game)
    assert sans(book, ids) == MAIN_SAN and game["status"] == "ok"
    assert _variation_after(book, ids[8], ["Na5", "Bb5+"])
    doc = pymupdf.open(epub.as_pdf(src))
    text = " ".join(ln["text"] for i in range(doc.page_count) for ln in pdftext.page_lines(doc, i))
    assert "1 e4 e5 2 Nf3 Nc6 3 Bc4 Nf6" in text and "Na5" in text
    assert "Каспаров" in text


def test_castling_on_a_line_above_a_board_is_a_move_not_its_label(tmp_path):
    """"7 0-0" on a line of its own above a board, as an annotated game
    prints the move that the diagram shows: the move of the game, and no
    label "70-0" of the board."""
    from chessbook.assemble import build_book
    from test_assemble import line_titled, main_line, sans
    chapter = _kindle_game(
        _spans("1 e4 e5 2 Nf3 Nc6 3 Bc4 Bc5"),
        "<p>The Giuoco Piano, the quiet game.</p>",
        _spans("4 0-0"),
        '<p><img src="board1.png" width="344" height="300" alt="Diagram"/></p>',
        _spans("4 ... Nf6 5 d3 d6 6 Bg5 h6 7 Bxf6 Qxf6 8 Nc3 Be6 9 Nd5 Qd8 10 c3 a6"),
        "<p>Black asks the bishop at once.</p>")
    import chess
    board = chess.Board()
    for san in ("e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5", "O-O"):
        board.push_san(san)
    src = make_epub(tmp_path / "x.epub", chapter=chapter, margin=True)
    first = build_book(src, output_dir=tmp_path / "output", books_dir=tmp_path / "books")
    boards = [d for pg in first["pages"] for d in pg["diagrams"]]
    assert [d["label"] for d in boards] == [None, "1", "2"]
    book = build_book(src, output_dir=tmp_path / "output", books_dir=tmp_path / "books",
                      diagram_fens={boards[0]["id"]: board.fen()})
    game = line_titled(book, "Smith - Jones")
    ids = main_line(book, game)
    assert game["status"] == "ok" and sans(book, ids)[:12] == [
        "e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5", "O-O", "Nf6", "d3", "d6", "Bg5", "h6"]
    assert len(ids) == 20 and len([x for x in book["lines"] if x["title"].startswith("Smith")]) == 1
