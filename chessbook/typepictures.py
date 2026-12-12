"""Read the words that a book's text layer kept only as pictures.

A book traced from a scan (ClearScan, or OCR that keeps what it cannot read)
replaces the scanned type by fonts, but where it could not read a word it
keeps the word's picture: a small image the height of a line of type, with no
text under it. A move kept so ("26 ... [picture of ...Qb6]") is missing from
the text, and the line of moves that runs through it breaks there. This
module finds those pictures and reads them by the book's own glyphs.

How a picture is read
---------------------
1. Which. An image on the page whose height is that of a line of type
   (TYPE_MIN to TYPE_MAX times the size of the text beside it, or of the
   nearest text above or below it), wider than a dot, and that no text of the
   page covers (find_pictures).
2. The glyphs it is compared with. The glyphs of the fonts it may be set in:
   the font of the text on its line (a move number beside it), or else the
   fonts of its page of about that size. Each glyph of such a font is cut
   from pages where the text layer draws it (the ink whose parts have their
   centre in the glyph's box), up to SAMPLES times, cut tightly and scaled to
   S x S with its proportions kept, as figshapes cuts figurines. A glyph is
   named by the text the layer gives it: "b", "6", or the junk that OCR made
   of a figurine ("'ii'"), which the move decoder reads as it reads that junk
   anywhere else.
3. Its characters. The picture is drawn as the page shows it and its ink is
   split into parts; parts that stand over one another (the dot of "!", the
   two of ":") are one character, and a small round part at the foot of the
   line is a dot. Each character takes the name of the glyph it looks most
   like, by its shape and by its height and width in type sizes, if that
   glyph is near enough (NEAR); two characters that touch are cut apart where
   both halves are glyphs. A picture with a character like no glyph is not
   read. A gap wider than SPACE of the type size is a space.
4. The words. A picture whose text holds a square or a castling is given to
   the line reader as a line of the page, in the font of the glyphs it was
   read by, so that it is read in its place as any line is; the line is
   marked "picture", and the assembler shows a move read from it as guessed,
   never as read: its text is the program's reading of a picture, not the
   text of the print.

numpy and OpenCV are needed (as for boards.py); without them nothing is read.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict

try:
    import cv2
    import numpy as np
except ImportError:          # the app may run without them
    cv2 = np = None

import pymupdf

S = 32                  # pixels per side of a character's normalised picture
BLUR = 1.0              # sigma of its blur
ZOOM = 4.0              # the scale at which pages are drawn (288 dpi)
TYPE_MIN, TYPE_MAX = 0.75, 2.1   # a picture of type: its height in type sizes
WIDE_MIN = 1.0          # ... and its width, at least, in type sizes (a square)
FONT_PAGES = 40         # pages drawn to cut a font's glyphs, at most
SIZE_TOL = 0.25         # the fonts of the page within 25 % of the size of the text near
SAMPLES = 2             # cuts per glyph, at most
NEAR = 0.2              # a character is a glyph when its picture is this near (RMS, 0..1)
SIZE_WEIGHT = 0.15      # weight of the difference of height and width (in type sizes)
SPACE = 0.28            # a gap this wide (in type sizes) is a space
FEW = 0.02              # what a glyph used once costs more (its name is less sure)
MEAN_USES = 3           # glyphs used this often are samples of their square character
SQUARE_CHARS = "abcdefgh12345678"
MARGIN = 0.02           # glyphs this much less like a character than the nearest are readings too
MERGE = 0.5             # parts that overlap this much horizontally are one character
DOT = 0.3               # a part at most this high and wide (in type sizes) at the foot is a dot
MOVE_RE = re.compile(r"[a-h][1-8]|[0O]-[0O]")


def usable():
    return cv2 is not None and np is not None


def normalise(mask):
    """A character's ink scaled to fit S x S, its proportions kept, blurred."""
    h, w = mask.shape
    k = (S - 2) / max(h, w)
    nh, nw = max(1, round(h * k)), max(1, round(w * k))
    small = cv2.resize(mask.astype(np.float32), (nw, nh), interpolation=cv2.INTER_AREA)
    out = np.zeros((S, S), np.float32)
    y, x = (S - nh) // 2, (S - nw) // 2
    out[y:y + nh, x:x + nw] = small
    return cv2.GaussianBlur(out, (0, 0), BLUR).ravel()


def _ink(page, clip):
    """The ink of the page inside clip (points), drawn at ZOOM."""
    pix = page.get_pixmap(matrix=pymupdf.Matrix(ZOOM, ZOOM), clip=clip,
                          colorspace=pymupdf.csGRAY, alpha=False)
    a = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.stride)[:, :pix.w]
    return a < 128


def _parts(ink):
    """The connected parts of the ink: [(x0, y0, x1, y1, mask)] in pixels."""
    n, lab, stats, _ = cv2.connectedComponentsWithStats(ink.astype(np.uint8), connectivity=8)
    out = []
    for k in range(1, n):
        x, y, w, h, area = stats[k]
        if area < 2:
            continue
        out.append((int(x), int(y), int(x + w), int(y + h), lab[y:y + h, x:x + w] == k))
    return out


def _tight(mask):
    ys, xs = np.nonzero(mask)
    if not len(ys):
        return None
    return mask[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def characters(ink, size_px):
    """The characters of a line of ink, left to right: parts that overlap
    horizontally by MERGE of the narrower are one character.
    [(x0, y0, x1, y1, mask)] in pixels."""
    parts = sorted(_parts(ink), key=lambda p: p[0])
    # specks far smaller than a dot are dust
    parts = [p for p in parts if (p[2] - p[0]) + (p[3] - p[1]) >= 0.06 * size_px]
    chars = []
    for p in parts:
        if chars:
            c = chars[-1]
            ov = min(c[2], p[2]) - max(c[0], p[0])
            if ov > MERGE * min(c[2] - c[0], p[2] - p[0]):
                x0, y0, x1, y1 = min(c[0], p[0]), min(c[1], p[1]), max(c[2], p[2]), max(c[3], p[3])
                m = np.zeros((y1 - y0, x1 - x0), bool)
                for q in (c, p):
                    m[q[1] - y0:q[3] - y0, q[0] - x0:q[2] - x0] |= q[4]
                chars[-1] = (x0, y0, x1, y1, m)
                continue
        chars.append(p)
    return chars


def glyph_places(doc, pages):
    """The glyphs of the text layer on the pages: {(font, gid): [(page, char
    bbox, origin, size, text)]}, the text being the characters the layer gives
    the glyph (a glyph that draws a cluster of characters stands for all)."""
    out = defaultdict(list)
    for i in pages:
        for span in doc[i].get_texttrace():
            chars, font, size = span["chars"], span["font"], span["size"]
            for j, ch in enumerate(chars):
                if ch[1] < 0 or ch[0] == 32:
                    continue
                text, k = chr(ch[0]), j + 1
                while k < len(chars) and chars[k][1] < 0:
                    text += chr(chars[k][0])
                    k += 1
                if text.strip():
                    out[(font, ch[1])].append((i, ch[3], ch[2], size, text))
    return out


def cut_glyph(ink, bbox, origin, size):
    """The ink of the glyph drawn at bbox (its advance box; origin its
    baseline's start) on a page drawn at ZOOM: the parts whose centre lies in
    the box, cut tightly; None where there is none."""
    X0, X1 = int(bbox[0] * ZOOM) - 2, int(bbox[2] * ZOOM) + 3
    Y0, Y1 = int((origin[1] - 1.05 * size) * ZOOM), int((origin[1] + 0.4 * size) * ZOOM) + 1
    pad = int(0.6 * size * ZOOM)
    a0, a1 = max(0, X0 - pad), min(ink.shape[1], X1 + pad)
    b0, b1 = max(0, Y0), min(ink.shape[0], Y1)
    if a1 <= a0 or b1 <= b0:
        return None
    sub = ink[b0:b1, a0:a1]
    keep = np.zeros_like(sub)
    for px0, py0, px1, py1, m in _parts(sub):
        if X0 + 1 <= a0 + (px0 + px1) / 2 <= X1 - 1:
            keep[py0:py1, px0:px1] |= m
    return _tight(keep)


DRAW = 20.0             # points at which a font's glyphs are drawn by themselves ...
DRAW_ZOOM = 2.0         # ... and the zoom of their picture (40 pixels to the em)


def _bare(name):
    """A font's name without its subset prefix and its encoding."""
    name = name.split("+")[-1]
    return name[:-len("-Identity-H")] if name.endswith("-Identity-H") else name


def draw_font(doc, font, keys, places):
    """{(font, gid): [(ink mask, pixels to the em)]} of the glyphs keys of
    font, each drawn by itself: a copy of a page that uses the font, its
    content replaced by the glyphs in rows. Only a font whose codes are its
    glyph ids (Type0, Identity-H) can be drawn so; {} for another."""
    pages = sorted({p[0] for k in keys for p in places[k]})
    ref = None
    for i in pages[:3]:
        for f in doc[i].get_fonts():
            if f[2] == "Type0" and f[5] == "Identity-H" and _bare(f[3]) == font:
                ref = (i, f[4])
                break
        if ref:
            break
    if ref is None:
        return {}
    i, name = ref
    rect = doc[i].rect
    back = ~doc[i].transformation_matrix
    # each glyph in a cell of its own width (its advance, from the text layer) and a gap
    width = {k: max(1.0, max((p[1][2] - p[1][0]) / max(p[3], 1) for p in places[k])) for k in keys}
    tmp = pymupdf.open()
    out = {}
    todo = list(keys)
    row_h = 2.6 * DRAW
    while todo:
        page = tmp.new_page(width=rect.width, height=rect.height)
        page.show_pdf_page(page.rect, doc, i)
        cmds, cells = [], []
        x, y = 5.0, 5.0
        while todo:
            k = todo[0]
            w = (width[k] + 1.2) * DRAW
            if x + w > rect.width - 5:
                x, y = 5.0, y + row_h
            if y + row_h > rect.height - 5:
                break
            todo.pop(0)
            # the form holds the page's content in the PDF's own coordinates
            at = pymupdf.Point(x + 0.6 * DRAW, y + 1.6 * DRAW) * back
            cmds.append(f"BT /{name} {DRAW} Tf 1 0 0 1 {at.x:.2f} {at.y:.2f} Tm <{k[1]:04x}> Tj ET")
            cells.append((k, x, y, w))
            x += w
        if not cells:
            break
        forms = [f for f in tmp.get_page_xobjects(page.number) if f[1] == "fullpage"]
        if not forms:
            return {}
        tmp.update_stream(forms[0][0], "\n".join(cmds).encode())
        try:
            pix = page.get_pixmap(matrix=pymupdf.Matrix(DRAW_ZOOM, DRAW_ZOOM),
                                  colorspace=pymupdf.csGRAY, alpha=False)
        except (RuntimeError, ValueError):
            return {}
        a = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.stride)[:, :pix.w] < 128
        for k, cx, cy, w in cells:
            m = _tight(a[int(cy * DRAW_ZOOM):int((cy + row_h) * DRAW_ZOOM),
                         int(cx * DRAW_ZOOM):int((cx + w) * DRAW_ZOOM)])
            if m is not None and m.sum() > 3:
                out[k] = [(m, DRAW * DRAW_ZOOM)]
    return out


class Glyphs:
    """The pictures of the glyphs of a book's fonts, cut where the text layer
    draws them (each font cut once, when a picture first needs it)."""

    def __init__(self, doc):
        self.doc = doc
        self.places = None    # {(font, gid): [(page, bbox, origin, size, text)]}
        self.by_font = {}     # font -> [(font, gid)]
        self.refs = {}        # (font, gid) -> (vector, height, width (type sizes), text, size)

    def _index(self):
        if self.places is None:
            self.places = glyph_places(self.doc, range(self.doc.page_count))
            for key in self.places:
                self.by_font.setdefault(key[0], []).append(key)

    def font_sizes(self, i):
        """{font: (size, glyphs)} of the glyphs drawn on page i: the size most
        used and how many glyphs."""
        self._index()
        sizes = defaultdict(Counter)
        for key, places in self.places.items():
            for p in places:
                if p[0] == i:
                    sizes[key[0]][round(p[3], 1)] += 1
        return {f: (c.most_common(1)[0][0], sum(c.values())) for f, c in sizes.items()}

    def _cut_font(self, font):
        keys = self.by_font.get(font, [])
        # a font whose codes are its glyph ids is drawn glyph by glyph; the
        # glyphs of another are cut from the pages that draw them
        cuts = draw_font(self.doc, font, keys, self.places)
        need = {k: SAMPLES for k in keys if k not in cuts}
        per_page = defaultdict(list)
        for k in need:
            for p in self.places[k]:
                per_page[p[0]].append((k, p))
        drawn = 0
        # the pages that draw most of the font's glyphs first
        for i in sorted(per_page, key=lambda i: -len({k for k, _ in per_page[i]})):
            todo = [(k, p) for k, p in per_page[i] if need[k] > 0]
            if not todo:
                continue
            if drawn >= FONT_PAGES:
                break
            drawn += 1
            ink = _ink(self.doc[i], self.doc[i].rect)
            for k, (_, bbox, origin, size, text) in todo:
                if need[k] <= 0:
                    continue
                m = cut_glyph(ink, bbox, origin, size)
                if m is not None and m.sum() > 3:
                    cuts.setdefault(k, []).append((m, size * ZOOM))
                    need[k] -= 1
        for k in keys:
            if not cuts.get(k):
                self.refs[k] = None
                continue
            cs = cuts[k]
            text = Counter(p[4] for p in self.places[k]).most_common(1)[0][0]
            size = Counter(round(p[3], 1) for p in self.places[k]).most_common(1)[0][0]
            self.refs[k] = (np.mean([normalise(m) for m, _ in cs], axis=0),
                            float(np.median([m.shape[0] / em for m, em in cs])),
                            float(np.median([m.shape[1] / em for m, em in cs])),
                            text, size)

    def means(self, font):
        """{character: (vector, height, width)} of the square characters (a-h,
        1-8) of font: the mean of its glyphs named by the character and used
        MEAN_USES times or more, by their uses. A glyph that OCR named by the
        twin of what it draws ("b" for a blotted h) is one of many there."""
        out = {}
        groups = defaultdict(list)
        for k in self.by_font.get(font, []):
            r = self.refs.get(k)
            if r is not None and r[3] in SQUARE_CHARS and len(self.places[k]) >= MEAN_USES:
                groups[r[3]].append((r, len(self.places[k])))
        for ch, rs in groups.items():
            w = np.array([n for _, n in rs], np.float32)
            out[ch] = tuple(sum(r[j] * n for r, n in rs) / w.sum() for j in range(3))
        return out

    def of(self, fonts):
        """The glyphs of fonts that have pictures: [(font, gid)]."""
        self._index()
        out = []
        for f in fonts:
            if not any(k in self.refs for k in self.by_font.get(f, [])[:1]):
                self._cut_font(f)
            out += [k for k in self.by_font.get(f, []) if self.refs.get(k) is not None]
        return out


def find_pictures(page, lines):
    """The images of page that hold type no text covers: [(rect, size, fonts,
    base)], with the size and baseline of the text beside the picture (the
    span whose band holds the picture's middle, nearest to it) and the fonts
    of the spans in that band, the nearest first; fonts is empty and base None
    where no text stands beside it, and the size is then that of the nearest
    text above or below it. lines: the raw lines of the page
    (pdftext._raw_page)."""
    spans = [s for rl in lines for s in rl["spans"] if s.get("vis")]
    out = []
    for info in page.get_image_info():
        r = pymupdf.Rect(info["bbox"]) & page.rect
        if r.is_empty or r.height > 50:
            continue
        cy = (r.y0 + r.y1) / 2
        band, near, covered = [], None, False
        for s in spans:
            b = pymupdf.Rect(s["bbox"])
            if b.intersects(r) and abs(b & r) > 0.3 * abs(b):
                covered = True      # text over the picture: the picture is no lost word
                break
            if b.y0 - 1 <= cy <= b.y1 + 1:
                band.append((min(abs(b.x0 - r.x1), abs(r.x0 - b.x1)), s))
            elif min(b.x1, r.x1) - max(b.x0, r.x0) > 0:
                dv = min(abs(b.y0 - r.y1), abs(r.y0 - b.y1))
                if near is None or dv < near[0]:
                    near = (dv, s)
        band.sort(key=lambda x: x[0])
        s = band[0][1] if band else (near[1] if near else None)
        if covered or s is None:
            continue
        size = s["size"]
        if not (TYPE_MIN * size <= r.height <= TYPE_MAX * size and r.width >= WIDE_MIN * size
                and r.width <= 0.8 * page.rect.width):
            continue
        fonts = []
        for _, x in band:
            if x["font"] not in fonts:
                fonts.append(x["font"])
        out.append((r, size, fonts, s["base"] if band else None))
    return out


def _match(m, em_px, vecs, hs, ws, few=0.0):
    """(cost, rms) of the character mask m against every glyph, its type size
    em_px pixels; few: what each glyph costs more (FEW for a glyph used once)."""
    v = normalise(m)
    rms = np.sqrt(((vecs - v) ** 2).mean(1))
    dh = np.abs(hs - m.shape[0] / em_px) + np.abs(ws - m.shape[1] / em_px)
    return rms + SIZE_WEIGHT * dh + few, rms


def _options(m, em_px, table, depth=0):
    """The readings of the character mask m: [(cost, [(key, x0, x1)])], the
    best first, x in m's pixels. The glyphs it looks like (within MARGIN of
    the nearest, near enough, each text once) or, where it looks like none
    and is wide, the glyphs of the two halves it is best cut into. [] where
    none fits."""
    keys, vecs, hs, ws, _, few = table
    cost, rms = _match(m, em_px, vecs, hs, ws, few)
    order = np.argsort(cost)
    out, texts = [], set()
    for k in order[:40]:
        if rms[k] > NEAR or cost[k] > cost[order[0]] + MARGIN:
            continue
        text = table[4][k]
        if text not in texts:
            texts.add(text)
            out.append((float(cost[k]), [(keys[k], 0, m.shape[1])]))
    if out or depth >= 2 or m.shape[1] < 0.7 * em_px:
        return out
    col = m.sum(0)
    w = m.shape[1]
    lo, hi = int(0.25 * w), int(0.75 * w)
    found = None
    for c in sorted(range(lo, hi), key=lambda c: col[c])[:4]:
        left, right = _tight_x(m[:, :c]), _tight_x(m[:, c:])
        if left is None or right is None:
            continue
        a = _options(_tight(m[:, :c]), em_px, table, depth + 1)
        b = _options(_tight(m[:, c:]), em_px, table, depth + 1)
        if not a or not b:
            continue
        score = a[0][0] + b[0][0]
        if found is None or score < found[0]:
            found = (score, [(k, x0 + left[0], x1 + left[0]) for k, x0, x1 in a[0][1]]
                     + [(k, x0 + c + right[0], x1 + c + right[0]) for k, x0, x1 in b[0][1]])
    return [found] if found else []


def _square_char(glyphs, means, key, m, em_px):
    """The text of the glyph key that a character m was found like; where it is
    one square character, the square character whose mean picture in the
    glyph's font it is nearest (OCR names some glyphs by the twin letter)."""
    text = glyphs.refs[key][3]
    mine = means.get(key[0]) or {}
    if text not in SQUARE_CHARS or text not in mine:
        return text
    m = _tight(m)
    if m is None:
        return text
    v = normalise(m)
    best = None
    for ch, (vec, h, w) in mine.items():
        cost = float(np.sqrt(((vec - v) ** 2).mean())) + SIZE_WEIGHT * (
            abs(h - m.shape[0] / em_px) + abs(w - m.shape[1] / em_px))
        if best is None or cost < best[0]:
            best = (cost, ch)
    return best[1]


def _tight_x(mask):
    xs = np.nonzero(mask.any(0))[0]
    return (int(xs.min()), int(xs.max()) + 1) if len(xs) else None


def read_picture(page, rect, size, fonts, glyphs):
    """The text of the picture of type at rect on page, read by the glyphs of
    fonts: ([(text, x0, x1, glyph key)] in page points, a space being " ",
    font, size, baseline), or None where a character is like no glyph. Where a character
    is about as like glyphs named otherwise, the reading that holds a square
    or a castling is taken."""
    keys = glyphs.of(fonts)
    if not keys:
        return None
    ink = _ink(page, rect)
    em = size * ZOOM
    chars = characters(ink, em)
    if not chars:
        return None
    table = (keys, np.array([glyphs.refs[k][0] for k in keys], np.float32),
             np.array([glyphs.refs[k][1] for k in keys], np.float32),
             np.array([glyphs.refs[k][2] for k in keys], np.float32),
             [glyphs.refs[k][3] for k in keys],
             np.array([FEW if len(glyphs.places[k]) < 2 else 0.0 for k in keys], np.float32))
    means = {f: glyphs.means(f) for f in fonts}
    tall = [c for c in chars if c[3] - c[1] >= 0.45 * em]
    if not tall:
        return None
    foot = float(np.median([c[3] for c in tall]))
    slots = []          # per character: [(cost, [(text, x0, x1, key)])]
    for x0, y0, x1, y1, m in chars:
        if (x1 - x0) <= DOT * em and (y1 - y0) <= DOT * em and abs(y1 - foot) <= 0.12 * em \
                and 0.5 <= (x1 - x0) / max(1, y1 - y0) <= 2:
            slots.append([(0.0, [(".", x0, x1, None)])])
            continue
        opts = _options(m, em, table)
        if not opts:
            return None
        slots.append([(c, [(_square_char(glyphs, means, k, m[:, a:b], em), x0 + a, x0 + b, k)
                            for k, a, b in parts])
                      for c, parts in opts[:3]])
    pick = [0] * len(slots)

    def text_of(pick):
        return "".join(p[0] for j, k in enumerate(pick) for p in slots[j][k][1])

    def moves(text):
        return sum(bool(MOVE_RE.search(w)) for w in text.split())

    # the nearest glyph for each character, then, one character at a time,
    # the reading about as near that makes more words moves
    while True:
        have = moves(text_of(pick))
        better = None
        for j, opts in enumerate(slots):
            for k in range(len(opts)):
                if k == pick[j]:
                    continue
                trial = pick[:j] + [k] + pick[j + 1:]
                n = moves(text_of(trial))
                cost = opts[k][0] - opts[pick[j]][0]
                if n > have and (better is None or (n, -cost) > better[0]):
                    better = ((n, -cost), trial)
        if better is None:
            break
        pick = better[1]
    best = (None, [p for j, k in enumerate(pick) for p in slots[j][k][1]])
    named = best[1]
    used = Counter((k[0], glyphs.refs[k][4]) for *_, k in named if k is not None)
    if not used:
        return None
    (font, fsize), _ = used.most_common(1)[0]
    out, last = [], None
    for text, a, b, key in named:
        if last is not None and (a - last) / em > SPACE:
            out.append((" ", rect.x0 + last / ZOOM, rect.x0 + a / ZOOM, None))
        out.append((text, rect.x0 + a / ZOOM, rect.x0 + b / ZOOM, key))
        last = b
    return out, font, fsize, rect.y0 + foot / ZOOM


def page_words(doc, i, lines, glyphs):
    """The lines of type that page i kept as pictures, read: [(chars, font,
    size, base)], chars being [(character, x0, x1, glyph key)] as pdftext
    builds a line from (a glyph named by several characters shares its width
    among them, and gives none of them its key).
    Only pictures whose text holds a square or a castling are given."""
    if not usable():
        return []
    page = doc[i]
    out = []
    pics = find_pictures(page, lines)
    if not pics:
        return out
    sizes = None
    for rect, size, fonts, base in pics:
        # the fonts of the text beside it, the nearest first, then the other
        # fonts of the page of about its size, the most used first
        sizes = glyphs.font_sizes(i) if sizes is None else sizes
        tries = list(fonts) + [f for f, (sz, _) in sorted(sizes.items(), key=lambda x: -x[1][1])
                               if f not in fonts and abs(sz - size) <= SIZE_TOL * size]
        got = None
        for f in tries:
            got = read_picture(page, rect, size, [f], glyphs)
            if got is not None:
                break
        if got is None:
            continue
        chars, f, fsize, foot = got
        if not MOVE_RE.search("".join(c[0] for c in chars)):
            continue
        flat = []
        for text, x0, x1, key in chars:
            step = (x1 - x0) / len(text)
            flat += [(ch, x0 + j * step, x0 + (j + 1) * step, key if len(text) == 1 else None)
                     for j, ch in enumerate(text)]
        out.append((flat, f, fsize, base if base is not None else foot))
    return out
