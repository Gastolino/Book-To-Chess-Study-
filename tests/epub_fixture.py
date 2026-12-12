"""A little EPUB chess book, built with zipfile: a title page, a chapter with
a game (its main line in <b>, a note in <i>), two exercise boards as PNG
pictures (or, with svg, as SVG drawings, which give no board picture) and
their solutions. tests/test_epub.py and the library tests read it."""
import sys
import zipfile
from pathlib import Path

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_assemble import GAME_EN, PROSE  # noqa: E402

MIMETYPE = b"application/epub+zip"
CONTAINER = """<?xml version="1.0"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>"""


MARGIN = (52, 30)   # the white space left and right of, and above and below, a board with a margin


def board_png(px=240, margin=False):
    """The chequered board of test_assemble._Writer.picture, px pixels wide.
    With margin it stands in a picture wider than tall, white space round it
    (MARGIN), as a publisher's conversion to EPUB saves a diagram."""
    sq = px // 8
    mx, my = MARGIN if margin else (0, 0)
    pix = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.IRect(0, 0, px + 2 * mx, px + 2 * my), False)
    pix.clear_with(255)
    for r in range(8):
        for c in range(8):
            if (r + c) % 2:
                pix.set_rect(pymupdf.IRect(mx + c * sq, my + r * sq, mx + c * sq + sq,
                                           my + r * sq + sq), (110,))
    return pix.tobytes("png")


def board_svg(px=240):
    sq = px // 8
    dark = "".join(f'<rect x="{c * sq}" y="{r * sq}" width="{sq}" height="{sq}" fill="#6e6e6e"/>'
                   for r in range(8) for c in range(8) if (r + c) % 2)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{px}" height="{px}">'
            f'<rect width="{px}" height="{px}" fill="#fff"/>{dark}</svg>')


def _page(title, body):
    return f"""<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">
<head><title>{title}</title></head>
<body>{body}</body>
</html>"""


def _prose(n):
    return " ".join(PROSE[k % len(PROSE)] for k in range(n))


def encryption_xml(entries):
    """META-INF/encryption.xml that names each (algorithm, file) of entries."""
    data = "".join(
        '<enc:EncryptedData xmlns:enc="http://www.w3.org/2001/04/xmlenc#">'
        f'<enc:EncryptionMethod Algorithm="{alg}"/>'
        f'<enc:CipherData><enc:CipherReference URI="{uri}"/></enc:CipherData></enc:EncryptedData>'
        for alg, uri in entries)
    return f'<encryption xmlns="urn:oasis:names:tc:opendocument:xmlns:container">{data}</encryption>'


AES = "http://www.w3.org/2001/04/xmlenc#aes128-cbc"
IDPF_FONTS = "http://www.idpf.org/2008/embedding"
ADOBE_FONTS = "http://ns.adobe.com/pdf/enc#RC"


def make_epub(path, title="Little Epub", game=GAME_EN, svg=False, encrypted=False,
              obfuscated_fonts=False, rights=False, prose=1, chapter=None, margin=False):
    """Write the book to path and return it. chapter is the game of the
    chapter as HTML (its header, moves and notes), in place of the one made
    from game. margin sets each exercise board in a picture wider than tall,
    with white space round the board (board_png). encrypted adds
    META-INF/encryption.xml that encrypts the chapters, as a seller's lock
    does; obfuscated_fonts embeds a font and an encryption.xml that only
    obfuscates it, as publishers do in books with no lock; rights adds
    META-INF/rights.xml (Adobe's lock). prose makes the prose that many times
    longer."""
    path = Path(path)
    words = lambda n: _prose(n * prose)  # noqa: E731
    if svg:
        board = lambda n: f"<p>{n}</p><div>{board_svg()}</div><p>White to move</p>"  # noqa: E731
    else:
        w, h = (240 + 2 * MARGIN[0], 240 + 2 * MARGIN[1]) if margin else (240, 240)
        board = lambda n: (f'<p>{n}</p><p><img src="board{n}.png" width="{w}" height="{h}" '  # noqa: E731
                           f'alt="Diagram {n}"/></p><p>White to move</p>')
    if chapter is None:
        chapter = (
            f"<p><b>Smith - Jones,</b> London 1901</p><p><b>{game[0]}</b></p>"
            "<p><i>Better is 3...Bc5 4.c3 Nf6 with a quiet game.</i></p>"
            f"<p><b>{game[1]}</b></p><p><b>{game[2]}</b></p>"
            "<p><i>The king has to walk into the open.</i></p>"
            f"<p><b>{game[3]}</b></p><p>White has a strong attack.</p><p><b>1-0</b></p>")
    pages = {
        "title.xhtml": _page(title, f"<h1>{title}</h1><p>A chess book for beginners.</p>"),
        "ch1.xhtml": _page("Chapter 1", (
            f"<h1>Chapter 1</h1><p>{words(60)}</p><h2>SHORT GAMES</h2>{chapter}"
            f"<p>{words(80)}</p>")),
        "ex.xhtml": _page("Exercises", f"<h2>EXERCISES</h2>{board(1)}<p>{words(30)}</p>{board(2)}"),
        "sol.xhtml": _page("Solutions", (
            "<h2>SOLUTIONS</h2><p><b>1. 1.Rd8+ Kh7 2.Rd7</b></p><p>2. White wins with 1.Nf6+.</p>"
            f"<p>{words(40)}</p>")),
    }
    nav = _page("Contents", (
        '<nav epub:type="toc"><ol><li><a href="ch1.xhtml">Chapter 1</a></li>'
        '<li><a href="ex.xhtml">Exercises</a></li></ol></nav>'))
    ncx = """<?xml version="1.0" encoding="utf-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1"><head/><docTitle><text>T</text></docTitle>
<navMap><navPoint id="n1" playOrder="1"><navLabel><text>Chapter 1</text></navLabel><content src="ch1.xhtml"/></navPoint>
<navPoint id="n2" playOrder="2"><navLabel><text>Exercises</text></navLabel><content src="ex.xhtml"/></navPoint>
</navMap></ncx>"""
    items = "".join(f'<item id="{n[:-6]}" href="{n}" media-type="application/xhtml+xml"/>' for n in pages)
    if obfuscated_fonts:
        items += '<item id="font" href="fonts/a.otf" media-type="font/otf"/>'
    pics = "" if svg else "".join(f'<item id="b{n}" href="board{n}.png" media-type="image/png"/>'
                                  for n in (1, 2))
    spine = "".join(f'<itemref idref="{n[:-6]}"/>' for n in pages)
    opf = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="id">little-epub</dc:identifier>
<dc:title>{title}</dc:title><dc:language>en</dc:language></metadata>
<manifest>{items}{pics}<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>
<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/></manifest>
<spine toc="ncx">{spine}</spine>
</package>"""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(zipfile.ZipInfo("mimetype"), MIMETYPE, compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml", CONTAINER)
        if encrypted:
            z.writestr("META-INF/encryption.xml", encryption_xml(
                [(AES, "OEBPS/ch1.xhtml"), (AES, "OEBPS/ex.xhtml")]))
        elif obfuscated_fonts:
            z.writestr("META-INF/encryption.xml", encryption_xml(
                [(IDPF_FONTS, "OEBPS/fonts/a.otf"), (ADOBE_FONTS, "OEBPS/fonts/a.otf")]))
            z.writestr("OEBPS/fonts/a.otf", bytes(range(256)) * 8)
        if rights:
            z.writestr("META-INF/rights.xml", "<rights/>")
        z.writestr("OEBPS/content.opf", opf)
        z.writestr("OEBPS/nav.xhtml", nav)
        z.writestr("OEBPS/toc.ncx", ncx)
        for name, text in pages.items():
            z.writestr("OEBPS/" + name, text)
        if not svg:
            png = board_png(margin=margin)
            for n in (1, 2):
                z.writestr(f"OEBPS/board{n}.png", png)
    return path
