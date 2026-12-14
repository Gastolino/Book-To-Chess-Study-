"""Read the file letters and ranks of a ClearScan book by the pictures of their glyphs.

A ClearScan PDF replaces the scan by fonts traced from the scanned glyphs:
each shape found on the pages becomes a glyph of a font, and the text layer
names each glyph by the letter OCR read for it. A glyph is drawn the same way
wherever it stands, and the text layer names it the same way too, so a glyph
traced from a blotted "h" that OCR took for a "b" is a "b" in the text
everywhere it is used. Most such glyphs are used once or twice, too seldom
for the moves to show what they draw (assemble.square_twins needs three moves
that tell). Their pictures do.

How the glyphs are read
-----------------------
1. Which. Every glyph that draws one character alone (the text layer names
   it by one character, not by a cluster of them) and that the text names as
   a file letter or a rank (a-h, 1-8) is drawn once, by itself, at a fixed
   size: a page of the book is copied with its fonts, its content replaced by
   a grid of the font's glyphs (draw_glyphs).
2. Compare. The picture is cut tightly and scaled to S x S as figshapes cuts
   figurines (normalise_glyph). The glyphs that a book uses often
   (MIN_USES times or more) are the samples of the character they are named
   by, or of the character the moves showed them to draw (known); the
   samples of one font give the mean picture of each of its characters.
3. Name. A glyph named by one character of a pair of twins (PAIRS: b and h,
   c and e, the ranks 1 and 7, 3, 5, 6 and 8, and "8" for the a-file) is
   compared with the means of both characters in its own font, along the
   difference between them (a linear discriminant whose weights are the
   difference of the means over the spread of the samples, so that a blot
   where both characters have ink counts for nothing). The two means stand
   at -1 and +1. A glyph at FLIP or more on the side of the twin, and near
   enough to the twin's mean to be one of the pair (no accented letter, no
   italic, no other sign), draws the twin.
4. Any other. A glyph used seldom that lies as near the mean of another
   character of its kind (file letter or rank) in its font as that
   character's samples lie (CLOSE spreads), and APART times farther from
   the mean of the character it is named by, draws that character (KIA's
   lone glyph of "f" that the text names "d").

No sample of the book is labelled by hand. numpy and OpenCV are needed; the
caller reads the book as before where they are missing.
"""
from __future__ import annotations

from collections import Counter, defaultdict

import numpy as np
import pymupdf

SQUARE_CHARS = frozenset("abcdefgh12345678")
# the pairs of characters whose glyphs OCR names by each other's names: the
# twins of the decoder's FILE_READ and RANK_READ, and the a that bold type
# draws much like an 8
PAIRS = (("b", "h"), ("c", "e"), ("1", "7"), ("3", "8"), ("5", "8"), ("6", "8"), ("a", "8"))
S = 32              # pixels per side of a glyph's normalised picture
BLUR = 1.0          # sigma of its blur
MIN_USES = 5        # glyphs used this often are samples of their character
SIZE = 30           # points at which a glyph is drawn ...
ZOOM = 1.6          # ... and the zoom of its picture
CELL = 3.0          # side of a glyph's cell in the grid, in sizes
MEAN_USES = 10      # uses of a font's samples of a character, at least, for its mean
FLIP = 0.5          # how far past the middle, on the twin's side, a glyph draws the twin
SPREAD_MIN = 0.11   # the least spread of the samples (a typeset font draws each the same)
NEAR = 1.5          # how much farther from the twin's mean than its samples, at most
NEAR_MAX = 0.23      # ... and in any case (RMS of the pictures, 0..1): farther, it is another sign
CLOSE = 0.5         # a glyph this near another character's mean (in spreads of the samples) ...
APART = 5.0         # ... and this many times farther from its own name's mean draws that character


def glyph_texts(doc):
    """The glyphs of doc's text layer: ({(font, gid): Counter of the text each
    stands for}, {font: (0-based page, font's resource name)}). A glyph that
    draws a cluster of characters stands for all of them (the text layer gives
    the first character the glyph and the others none)."""
    texts = defaultdict(Counter)
    where = {}
    for i in range(doc.page_count):
        page = doc[i]
        fonts = None
        for span in page.get_texttrace():
            font, chars = span["font"], span["chars"]
            for j, ch in enumerate(chars):
                if ch[1] < 0:
                    continue
                text, k = chr(ch[0]), j + 1
                while k < len(chars) and chars[k][1] < 0:
                    text += chr(chars[k][0])
                    k += 1
                texts[(font, ch[1])][text] += 1
            if font not in where:
                # a font whose codes are its glyph ids (Identity-H), so that
                # a glyph can be drawn by its id
                fonts = fonts if fonts is not None else page.get_fonts()
                for f in fonts:
                    if f[2] == "Type0" and f[5] == "Identity-H" and _bare(f[3]) == _bare(font):
                        where[font] = (i, f[4])
                        break
    return texts, where


def _bare(name):
    """A font's name without its encoding and with letters and digits alone
    (the text trace and the font list spell it differently)."""
    name = name.split("+")[-1]
    if name.endswith("-Identity-H"):
        name = name[:-len("-Identity-H")]
    return "".join(c for c in name if c.isalnum())


def draw_glyphs(doc, where, keys):
    """{(font, gid): ink mask} of the glyphs keys, each drawn by itself: a copy
    of a page that uses the font, its content replaced by a grid of glyphs."""
    by_font = defaultdict(list)
    for font, gid in keys:
        if font in where:
            by_font[font].append(gid)
    out = {}
    tmp = pymupdf.open()
    cell = SIZE * CELL
    for font, gids in by_font.items():
        pno, ref = where[font]
        rect = doc[pno].rect
        per_row = max(1, int((rect.width - 10) // cell))
        per_page = per_row * max(1, int((rect.height - 10) // cell))
        for start in range(0, len(gids), per_page):
            chunk = gids[start:start + per_page]
            page = tmp.new_page(width=rect.width, height=rect.height)
            page.show_pdf_page(page.rect, doc, pno)
            cmds, cells = [], []
            for k, gid in enumerate(chunk):
                cx, cy = 5 + (k % per_row) * cell, 5 + (k // per_row) * cell
                cmds.append(f"BT /{ref} {SIZE} Tf 1 0 0 1 {cx + 0.3 * cell:.2f} "
                            f"{rect.height - cy - 0.6 * cell:.2f} Tm <{gid:04x}> Tj ET")
                cells.append((gid, cx, cy))
            forms = [x for x in tmp.get_page_xobjects(page.number) if x[1] == "fullpage"]
            if not forms:
                continue
            tmp.update_stream(forms[0][0], "\n".join(cmds).encode())
            try:
                pix = page.get_pixmap(matrix=pymupdf.Matrix(ZOOM, ZOOM), colorspace=pymupdf.csGRAY,
                                      alpha=False)
            except (RuntimeError, ValueError):
                continue
            a = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.stride)[:, :pix.w]
            for gid, cx, cy in cells:
                ink = a[int(cy * ZOOM):int((cy + cell) * ZOOM), int(cx * ZOOM):int((cx + cell) * ZOOM)] < 128
                ys, xs = np.nonzero(ink)
                if len(ys):
                    out[(font, gid)] = ink[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    return out


def name_glyphs(pictures, named, uses, known=None, why=None):
    """{(font, gid): character} of the glyphs whose picture draws the twin of
    the character they are named by. pictures: {key: vector}; named: {key:
    character}; uses: {key: count}; known: {key: character} that the moves
    showed some glyphs to draw (they are samples of that character)."""
    known = known or {}
    label = {k: known.get(k, c) for k, c in named.items()}
    keys = [k for k in pictures if k in label]
    if not keys:
        return {}
    X = np.array([pictures[k] for k in keys], np.float32)
    lab = np.array([label[k] for k in keys])
    fonts = np.array([k[0] for k in keys])
    sure = np.array([uses.get(k, 0) >= MIN_USES for k in keys])
    out = {}
    for a, b in PAIRS:
        # the means of each character in each font, from its samples
        means = {}
        for x in (a, b):
            for f in set(fonts[sure & (lab == x)]):
                sel = sure & (lab == x) & (fonts == f)
                w = np.array([uses[keys[i]] for i in np.nonzero(sel)[0]], np.float32)
                if w.sum() < MEAN_USES:
                    continue
                means[(f, x)] = (X[sel] * w[:, None]).sum(0) / w.sum()
        both = sorted(f for f in set(fonts) if (f, a) in means and (f, b) in means)
        if not both:
            continue
        # the spread of the samples about their own font's mean
        dev = [X[i] - means[(fonts[i], lab[i])] for i in np.nonzero(sure & np.isin(lab, (a, b)))[0]
               if fonts[i] in both]
        if len(dev) < 2:
            continue
        D = np.array(dev)
        var = (D ** 2).mean(0) + 0.01
        spread = max(float(np.quantile(np.sqrt((D ** 2).mean(1)), 0.9)), SPREAD_MIN)
        for f in both:
            ma, mb = means[(f, a)], means[(f, b)]
            w = (mb - ma) / var
            mid = (ma + mb) / 2
            scale = float((mb - mid) @ w)
            if scale <= 0:
                continue
            for i in np.nonzero((fonts == f) & np.isin(lab, (a, b)))[0]:
                k = keys[i]
                if k in known or named[k] not in (a, b):
                    continue
                t = float((X[i] - mid) @ w) / scale
                twin, m = (b, mb) if named[k] == a else (a, ma)
                if (t if twin == b else -t) < FLIP:
                    continue
                own = ma if twin == b else mb
                near, far = np.sqrt(((X[i] - m) ** 2).mean()), np.sqrt(((X[i] - own) ** 2).mean())
                if why is not None:
                    why[k] = (round(t, 2), round(float(near), 3), round(float(far), 3), round(spread, 3))
                if near > min(NEAR * spread, NEAR_MAX):
                    continue
                out[k] = twin
    # any other character of its kind (a file letter for a file letter, a
    # rank for a rank) that a glyph draws as closely as the samples of that
    # character draw it, far from what it is named by: KIA's one "d" of
    # "id8" draws the font's f, as its picture shows beyond doubt
    means, dev = {}, []
    for f in set(fonts):
        for x in SQUARE_CHARS:
            sel = sure & (lab == x) & (fonts == f)
            if not sel.any():
                continue
            w = np.array([uses[keys[i]] for i in np.nonzero(sel)[0]], np.float32)
            if w.sum() < MEAN_USES:
                continue
            means[(f, x)] = (X[sel] * w[:, None]).sum(0) / w.sum()
            dev += [float(np.sqrt(((X[i] - means[(f, x)]) ** 2).mean())) for i in np.nonzero(sel)[0]]
    if len(dev) < 2:
        return out
    spread = max(float(np.quantile(dev, 0.9)), SPREAD_MIN)
    for i, k in enumerate(keys):
        c = named[k]
        if k in out or k in known or sure[i] or (fonts[i], c) not in means:
            continue
        kind = "abcdefgh" if c.isalpha() else "12345678"
        dist = {x: float(np.sqrt(((X[i] - means[(fonts[i], x)]) ** 2).mean()))
                for x in kind if (fonts[i], x) in means}
        x = min(dist, key=dist.get)
        if x != c and dist[x] <= CLOSE * spread and dist[c] >= APART * dist[x]:
            if why is not None:
                why[k] = (x, round(dist[x], 3), round(dist[c], 3), round(spread, 3))
            out[k] = x
    return out


def drawn_squares(doc, known=None, why=None):
    """{(font, gid): character} of the glyphs of doc that the text layer names
    as one square character (a-h, 1-8) and whose picture draws another
    (see name_glyphs). known: {(font, gid): character} that the moves showed."""
    texts, where = glyph_texts(doc)
    named, uses = {}, {}
    for k, c in texts.items():
        if len(c) == 1:
            (text, n), = c.items()
            if len(text) == 1 and text in SQUARE_CHARS:
                named[k], uses[k] = text, n
    if not named:
        return {}
    masks = draw_glyphs(doc, where, list(named))
    pictures = {k: normalise_glyph(m) for k, m in masks.items()}
    return name_glyphs(pictures, named, uses, known, why)


def normalise_glyph(mask):
    """A glyph's ink scaled to fit S x S, as figshapes.normalise does for figurines."""
    import cv2
    h, w = mask.shape
    k = (S - 2) / max(h, w)
    nh, nw = max(1, round(h * k)), max(1, round(w * k))
    small = cv2.resize(mask.astype(np.float32), (nw, nh), interpolation=cv2.INTER_AREA)
    out = np.zeros((S, S), np.float32)
    y, x = (S - nh) // 2, (S - nw) // 2
    out[y:y + nh, x:x + nw] = small
    return cv2.GaussianBlur(out, (0, 0), BLUR).ravel()
