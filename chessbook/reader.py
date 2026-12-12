"""The interactive book reader: a contents page and one page per chapter.

build_reader(book, pdf_path, out_dir) writes, from an assembled book
(assemble.build_book) and its PDF:

    out_dir/index.html    the contents: every chapter with its counts and a
                          picture of each of its pages, with boxes to include
                          or leave out chapters and pages, diagram outlines
                          that switch a diagram on or off, and the selection
                          to copy back into the chat
    out_dir/chNN.html     one self-contained reader per chapter: the book page
                          with clickable boxes over every move and diagram,
                          and a live board with the move tree beside it

Every file is self-contained: the fonts and page images are embedded as
base64, the board is drawn as SVG with python-chess's piece drawings, and no
file loads anything from the network. The look follows DESIGN.md through
chessbook.style.

Changes to the selection made on the contents page or in a chapter reader
are kept in the browser (localStorage, one entry per book) until the reader
copies them into the chat; both kinds of page read and write the same entry,
so a change survives moving between them. The entry is dropped when the
program has since been run with another selection.
"""
from __future__ import annotations

import base64
import hashlib
import html
import json
import urllib.parse
from pathlib import Path

import chess.svg
import pymupdf

from . import corrections, pgnout, style
from .chess_js import CHESS_JS
from .engine_js import ENGINE_CSS, ENGINE_JS
from .puzzle_js import INDEX_PUZZLE_JS, PUZZLE_CSS, PUZZLE_JS
from .region_js import REGION_CSS, REGION_JS
from .review_js import CORRECTIONS_JS, EYE_SVG, REVIEW_CSS, REVIEW_JS
from .movetext import LETTER_SETS, junk_prefix
from .selection import EXCLUDED_KINDS

# Moves the Review view lists: those the program chose between readings or could not read.
REVIEW_STATUSES = ("guessed", "ambiguous", "failed")
PIECE_WORDS = {"K": "King", "Q": "Queen", "R": "Rook", "B": "Bishop", "N": "Knight", "P": "Pawn"}

PAGE_DPI = 120
PAGE_QUALITY = 60
THUMB_DPI = 40
THUMB_QUALITY = 50
MAX_BYTES = 15 * 1024 * 1024
TARGET_BYTES = 14 * 1024 * 1024

# The status of a move, in words. The chapter reader shows these beside the
# current move and in the legend of the outlines.
STATUS_WORDS = {
    "ok": "Read without doubt",
    "guessed": "Chosen from several readings",
    "ambiguous": "Chosen from several equal readings",
    "failed": "Not read",
    "inserted": "Supplied by the program",
    "waiting": "Waits for board reading (Stage 3)",
    "unattached": "Placed in no line",
    "corrected": "Corrected by you",
    "added": "Added by you",
    "auto": "Joined by the program",
}

# What each kind of picture is, in words for the reader.
KIND_WORDS = {
    "board": "a whole board",
    "board_plus": "a board with text or another board printed in the same picture",
    "partial": "part of a board only",
    "illustration": "a drawing rather than a board",
    "icon": "an ornament rather than a board",
    "front": "a picture before the first chapter",
}
NOT_A_POSITION = ("illustration", "icon", "front")


# ---------------------------------------------------------------- images

def page_jpeg(doc, page, dpi, quality, clip=None):
    pix = doc[page - 1].get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY,
                                   clip=pymupdf.Rect(clip) if clip else None)
    return pix.tobytes("jpg", jpg_quality=quality)


def thumb(doc, page):
    """A page thumbnail of the contents page, as base64 JPEG."""
    return _b64(page_jpeg(doc, page, THUMB_DPI, THUMB_QUALITY))


def _b64(data):
    return base64.b64encode(data).decode("ascii")


def _plural(k, one, many=None):
    return f"{k} {one if k == 1 else (many or one + 's')}"


def _selection_base(book):
    """A short fingerprint of the selection a build used: an edit stored in
    the browser applies only to the build it was made against."""
    sel = book.get("selection") or {}
    text = json.dumps({"pages": sel.get("pages"), "diagrams": sel.get("diagrams")},
                      sort_keys=True)
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def _folios(book):
    """The printed page number of every PDF page (None where the book prints
    none), as a list indexed by PDF page minus one."""
    by_page = {p["page"]: p.get("folio") for p in book["pages"]}
    return [by_page.get(p) for p in range(1, book["page_count"] + 1)]


def page_label(folios, p):
    """'249' for a page with a printed number and 'PDF 1' for one without; a
    book that prints no page numbers at all is counted in PDF pages."""
    f = folios[p - 1] if 0 < p <= len(folios) else None
    if f is not None:
        return str(f)
    return f"PDF {p}" if any(x is not None for x in folios) else str(p)


def page_range(folios, a, b):
    """'pages 241 to 260' in printed numbers where the book prints them; pages
    without a printed number at either end are named by their PDF page:
    'PDF page 1, pages 1 to 12'."""
    if not any(x is not None for x in folios):
        return f"page {a}" if a == b else f"pages {a} to {b}"
    x, y = a, b
    while x <= b and folios[x - 1] is None:
        x += 1
    while y >= x and folios[y - 1] is None:
        y -= 1
    parts = []
    if x > a:
        parts.append(f"PDF page {a}" if x - 1 == a else f"PDF pages {a} to {x - 1}")
    if x <= y:
        f, g = folios[x - 1], folios[y - 1]
        parts.append(f"page {f}" if x == y else f"pages {f} to {g}")
    if y < b and x <= b:
        parts.append(f"PDF page {b}" if y + 1 == b else f"PDF pages {y + 1} to {b}")
    return ", ".join(parts)


# The selection model shared by the contents page and the chapter readers.
SELECTION_JS = r"""
function makeSelection(S0, opts){
  // S0: the selection the build used ({pages:{exclude}, diagrams:{exclude, include}}).
  const key = "chessbook-selection:" + opts.pdf + ":" + opts.pageCount;
  const kinds = opts.kinds || {};
  const offKinds = opts.excludedKinds || [];
  function fresh(src){
    return {pagesOff: (src.pages && src.pages.exclude || []).map(r => [r[0], r[1]]),
            exclude: new Set(src.diagrams && src.diagrams.exclude || []),
            include: new Set(src.diagrams && src.diagrams.include || [])};
  }
  let st = fresh(S0), stored = false;
  try {
    const raw = localStorage.getItem(key);
    if (raw) {
      const v = JSON.parse(raw);
      if (v && v.base === opts.base && v.selection) { st = fresh(v.selection); stored = true; }
      else localStorage.removeItem(key);
    }
  } catch (e) { stored = false; }
  function idKey(id){
    const m = /^p(\d+)-(\d+)([a-z]?)$/.exec(id) || [0, 1e9, 0, ""];
    return [parseInt(m[1], 10), parseInt(m[2], 10), m[3]];
  }
  function cmp(a, b){
    const x = idKey(a), y = idKey(b);
    return x[0] - y[0] || x[1] - y[1] || (x[2] < y[2] ? -1 : x[2] > y[2] ? 1 : 0);
  }
  function parentOf(id){ const m = /^(p\d+-\d+)[a-z]$/.exec(id); return m ? m[1] : null; }
  const api = {
    pageOn(p){ return !st.pagesOff.some(r => r[0] <= p && p <= r[1]); },
    diagOwn(id){
      if (st.include.has(id)) return true;
      const par = parentOf(id);
      return !(st.exclude.has(id) || (par && st.exclude.has(par)));
    },
    diagOn(id){ const m = /^p(\d+)-/.exec(id); return api.pageOn(parseInt(m[1], 10)) && api.diagOwn(id); },
    setPages(a, b, on){
      const off = new Set();
      for (const r of st.pagesOff) for (let p = r[0]; p <= r[1]; p++) off.add(p);
      for (let p = a; p <= b; p++) { if (on) off.delete(p); else off.add(p); }
      const list = Array.from(off).sort((x, y) => x - y), out = [];
      for (const p of list) {
        if (out.length && out[out.length - 1][1] === p - 1) out[out.length - 1][1] = p;
        else out.push([p, p]);
      }
      st.pagesOff = out; api.save();
    },
    setDiag(id, on){
      if (on) {
        st.exclude.delete(id);
        const par = parentOf(id);
        if (offKinds.indexOf(kinds[id]) >= 0 || (par && st.exclude.has(par))) st.include.add(id);
      } else { st.include.delete(id); st.exclude.add(id); }
      api.save();
    },
    object(note){
      return {version: 1, pages: {exclude: st.pagesOff.map(r => [r[0], r[1]])},
              diagrams: {exclude: Array.from(st.exclude).sort(cmp),
                         include: Array.from(st.include).sort(cmp)},
              note: note || ("Selection made in the book reader of " + opts.title + ".")};
    },
    text(){ return JSON.stringify(api.object(), null, 1); },
    changed(){
      const a = api.object(""), b = makeSelection.canon(S0);
      return JSON.stringify(a.pages) !== JSON.stringify(b.pages) ||
        JSON.stringify(a.diagrams) !== JSON.stringify(b.diagrams);
    },
    save(){
      stored = api.changed();
      try {
        if (stored) localStorage.setItem(key, JSON.stringify({base: opts.base, selection: api.object()}));
        else localStorage.removeItem(key);
      } catch (e) { /* the browser keeps no storage: the change lives in this page only */ }
    },
    reset(){ st = fresh(S0); api.save(); },
    stored(){ return stored; },
    cmp: cmp
  };
  return api;
}
makeSelection.canon = function(S0){
  const sortIds = (l) => Array.from(l || []).sort((a, b) => {
    const k = (id) => { const m = /^p(\d+)-(\d+)([a-z]?)$/.exec(id) || [0, 1e9, 0, ""];
      return [parseInt(m[1], 10), parseInt(m[2], 10), m[3]]; };
    const x = k(a), y = k(b);
    return x[0] - y[0] || x[1] - y[1] || (x[2] < y[2] ? -1 : x[2] > y[2] ? 1 : 0);
  });
  return {pages: {exclude: (S0.pages && S0.pages.exclude || []).map(r => [r[0], r[1]])},
          diagrams: {exclude: sortIds(S0.diagrams && S0.diagrams.exclude),
                     include: sortIds(S0.diagrams && S0.diagrams.include)}};
};
"""

# The bookmarks of a book, shared by the contents page and the chapter readers:
# one per page at most, with the move chosen when it was set, the chapter file
# and the time. The browser keeps them under one entry per book, as it keeps
# the corrections; the app's library sends that entry to its store and puts it
# into the book file (web/library.js).
BOOKMARKS_JS = r"""
function makeBookmarks(B0, opts){
  // B0: the bookmarks the build was given (none from the command line as a rule)
  const key = "chessbook-bookmarks:" + opts.pdf + ":" + opts.pageCount;
  function canon(list){
    const out = [], seen = {};
    for (const b of (Array.isArray(list) ? list : [])) {
      const p = parseInt(b && b.page, 10);
      if (!(p >= 1 && p <= opts.pageCount) || seen[p]) continue;
      seen[p] = true;
      out.push({page: p, node: b.node || null, key: b.key || null, chapter: b.chapter || null, at: b.at || 0});
    }
    return out.sort((a, b) => a.page - b.page);
  }
  let st = canon(B0), stored = false;
  function load(){
    try {
      const raw = localStorage.getItem(key);
      const v = raw ? JSON.parse(raw) : null;
      if (v && v.bookmarks) { st = canon(v.bookmarks); stored = true; }
    } catch (e) { /* the browser keeps no storage */ }
  }
  load();
  const api = {
    key: key,
    all(){ return st.slice(); },
    get(p){ return st.find(b => b.page === p) || null; },
    set(b){ st = canon(st.filter(x => x.page !== b.page).concat([b])); api.save(); },
    remove(p){ st = st.filter(b => b.page !== p); api.save(); },
    save(){
      try { localStorage.setItem(key, JSON.stringify({bookmarks: st})); stored = true; }
      catch (e) { /* no storage: the bookmarks live in this page only */ }
      if (window.CHESSBOOK_APP) parent.postMessage({bookmarksChanged: true}, "*");
    },
    stored(){ return stored; },
    reload: load
  };
  return api;
}
"""

# ---------------------------------------------------------------- chapter page

CHAPTER_CSS = r"""
.bar{display:flex;align-items:center;gap:8px 28px;padding:14px 24px;border-bottom:1px solid var(--line)}
.where{flex:1 1 auto;min-width:0;display:flex;flex-wrap:wrap;align-items:baseline;gap:2px 16px}
.where .book{color:var(--muted);min-width:0;overflow-wrap:anywhere}
.where h1{font-size:17px;line-height:1.35;min-width:0;overflow-wrap:anywhere}
.tools{display:flex;align-items:center;gap:24px;flex:none}
#showread[aria-pressed="true"],#bhide[aria-pressed="true"]{color:var(--accent)}
/* A touch screen keeps a tapped button in :hover until the next tap elsewhere, which would paint a
   switch just turned off in the accent colour of a switch that is on */
@media (hover:none){.ib[aria-pressed="false"]:not(:disabled):hover{color:var(--fg)}}
/* The tools that correct what the program read belong to reading mode: outside it the page holds
   only the book, and none of them shows (or acts on a tap) */
body:not(.reading) .rtool{display:none}
/* in the wide bar the reading tools stand in the row with the others (their group adds no box) */
.rtools{display:contents}
/* Show reading sits in the row under the board, between the arrows and the board's own buttons, so
   that it is at hand where the moves are corrected (in the compact layout, where that row follows the
   page, the bar at the foot of the window holds it too). In the wide bar, which stands at the right,
   the reading tools come first and keep their room while hidden (the chapter's title then wraps the
   same way in both modes); in the compact layout they appear in a strip under the bar (below). */
@media (min-width:701px) and (orientation:landscape),(min-width:1101px){
.tools .rtool{order:-1}
/* the fitted page fits the window's height too, so that the whole page shows at once
   (--pagetop: the page's top in the column; --pageratio: its width over its height) */
.pagescroll:not(.zoom) .pagebox{margin:0 auto;
max-width:calc((100vh - var(--pagetop,180px) - 24px) * var(--pageratio,0.7))}
.pagewrap .edgeturn{display:flex}
body:not(.reading) .tools .rtool{display:inline-block;visibility:hidden}}
.pnav{display:flex;align-items:center}
.pnav .ib{padding:4px 6px}
.pnav .ib svg{width:16px;height:16px}
#pagenum{width:3.6em}
.ptotal{white-space:nowrap;margin:0 2px 0 6px;font-variant-numeric:tabular-nums}
/* a page whose picture the app has not sent yet: a light sheet of the page's size */
.pagebox.waiting{background:var(--line)}
.pagebox.waiting img{visibility:hidden}
.notes{padding:8px 24px;border-bottom:1px solid var(--line)}
.notes p:empty,.notes:not(:has(p:not(:empty))){display:none}
.reader{display:grid;grid-template-columns:minmax(0,1fr) 50vw;align-items:start}
.pagecol{min-width:0;padding:24px 32px 40px 24px}
.offpage{margin:0 0 16px;padding-left:12px;border-left:1px solid var(--doubt)}
.offpage:empty,.diagnote:empty{display:none}
.diagnote{margin:0 0 16px}
.provnote{display:none;margin:0 0 16px}
.reading.first .provnote{display:block}
.key{display:grid;margin:16px 0 0}
.key > *{grid-area:1/1}
.legend{display:none;flex-wrap:wrap;align-content:start;gap:4px 20px}
.reading .legend{display:flex}
body:not(.reading) .key{display:none}
.reading .key .help{visibility:hidden}
.legend > span{display:inline-flex;align-items:center;gap:8px;white-space:nowrap}
.legend .ls{white-space:normal}
.legend .dot{margin:0}
.legend .u{display:inline-block;width:14px;height:9px;border-bottom:1px dotted var(--muted)}
.k{position:relative;display:inline-block;flex:none;width:14px;height:9px;border:1px solid var(--doubt)}
.k.fail{border-color:var(--fail)}
.k.fail::after,.reading .mark.st-failed::after{content:"";position:absolute;right:-5px;top:-1px;width:9px;
height:0;border-top:1px solid var(--fail);transform:rotate(-45deg)}
.k.wait{border:1px dotted var(--muted)}
.k.unatt{border:1px dashed var(--muted)}
.k.off{width:12px;height:12px;border:1px dashed var(--muted)}
.k.cover{border:1px dotted var(--muted);background:var(--page)}
/* the cover's meaning shows while a mode covers moves, with or without reading mode */
.legend .coverkey{display:none}
.hiding .legend,.puzzling .legend{display:flex}
.hiding .legend .coverkey,.puzzling .legend .coverkey{display:inline-flex}
.hiding:not(.reading) .legend > span:not(.coverkey),.puzzling:not(.reading) .legend > span:not(.coverkey){display:none}
body.hiding:not(.reading) .key,body.puzzling:not(.reading) .key{display:grid}
/* the fitted page never scrolls sideways, so that a page sliding in during a turn adds no scroll
   bar; the enlarged page does, and a strip as wide as it keeps its scroll range while the page
   slides (otherwise the browser would shorten the range and hold the page still) */
.pagescroll{width:100%;overflow-x:hidden}
.pagescroll.zoom{overflow-x:auto}
.pagescroll.zoom::after{content:"";display:block;width:200%;height:1px;margin-top:-1px;pointer-events:none}
.pagebox{position:relative;width:100%;outline:1px solid var(--line)}
/* buttons at the page's edges that turn it (wide layout only; a phone swipes) */
.pagewrap{position:relative}
.edgeturn{display:none;position:absolute;top:50%;z-index:6;width:28px;height:56px;margin-top:-28px;
padding:0;align-items:center;justify-content:center;border:1px solid var(--line);border-radius:2px;
background:var(--bg);color:var(--fg);opacity:.75;cursor:pointer}
.edgeturn:hover{opacity:1}
.edgeturn:disabled{visibility:hidden}
.edgeturn svg{width:16px;height:16px}
#edgeprev{left:-24px}
#edgenext{right:-30px}
.pagescroll.zoom .pagebox{width:200%}
.pagebox img{display:block;width:100%;height:auto;user-select:none;-webkit-user-select:none}
/* the picture that comes while its place shows fades in over that place */
.pagebox.fading{background:var(--line)}
/* A turn of the page: what showed of the page going out (a copy, its picture on a canvas) slides
   on a stage over the page's place, clipped to it as the page itself is, under the board and the
   bar at the foot of the window. */
.turnstage{position:fixed;z-index:7;overflow:hidden;pointer-events:none}
.turnpart{position:absolute;top:0;overflow:hidden}
.turnpart .pagebox{position:absolute;top:0}
.turnpart canvas{display:block;width:100%;height:100%}
.ov{position:absolute;inset:0}
.mark,.diag{position:absolute;padding:0;margin:0;border:0;border-radius:0;background:none;
cursor:pointer;min-width:0;min-height:0;overflow:visible;outline:0 solid transparent;outline-offset:0}
.diag{z-index:1}
.mark{z-index:2}
.mark.current,.diag.current{z-index:3}
/* Outside reading mode the boxes draw nothing on the page, on any device and under a pointer too,
   except the current move: it is underlined in the bookmark's yellow, the one other use of that
   colour (DESIGN.md), so that the place in the book stands out as the bookmark does. A pointer over
   a box turns to a hand, which says that a click chooses the move. */
body:not(.reading) .mark.current{border-bottom:2px solid var(--bookmark)}
/* In reading mode each box shows what the program made of it */
.reading .diag.excluded{outline:1px dashed var(--muted)}
.reading .mark.st-guessed,.reading .mark.st-ambiguous,.reading .mark.st-inserted{outline:1px solid var(--doubt)}
.reading .mark.st-failed{outline:1px solid var(--fail)}
.reading .mark.st-waiting{outline:1px dotted var(--muted)}
.reading .mark.st-unattached{outline:1px dashed var(--muted)}
.reading .mark:hover,.reading .diag:hover{outline:1px solid var(--accent)}
.reading .mark.current,.reading .diag.current{outline:1.5px solid var(--accent)}
/* Hide next moves: a move the reader has not reached is covered by a plain box in the paper colour
   (DESIGN.md), over any outline of its status, and in the move list it shows as a dotted blank */
body.hiding .mark.hid{background:var(--page);outline:1px dotted var(--muted);cursor:pointer}
body.hiding .mark.hid::after,body.hiding .eye.hid{display:none}
.tree .mv.hid .san{color:var(--muted)}
.tree .mv.hid{border-bottom:1px dotted var(--muted)}
.mark:focus-visible,.diag:focus-visible,.reading .mark:focus-visible,.reading .diag:focus-visible{
outline:1.5px solid var(--accent);outline-offset:1px;z-index:4}
.pagefoot{margin-top:16px;display:grid;gap:8px}
.pagefoot .row{display:flex;flex-wrap:wrap;align-items:center;gap:8px 24px}
.onpage{display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 16px}
.onpage .lab{color:var(--muted);font-weight:500}
.onpage .none{color:var(--muted)}
.onlines{display:contents}
.tl{background:none;border:0;border-radius:0;padding:0;margin:0;text-align:left;color:var(--muted);
cursor:pointer;font:inherit;text-underline-offset:3px;text-decoration-thickness:1px}
.tl:hover{color:var(--fg);text-decoration:underline}
.tl.on{color:var(--fg)}
label.use{display:inline-flex;align-items:center;gap:8px;cursor:pointer}
.chnav{display:flex;gap:24px}
.chnav:empty{display:none}
.pgn{display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 16px;margin-top:16px;padding-top:16px;
border-top:1px solid var(--line)}
.panel{position:sticky;top:0;height:100vh;overflow:auto;border-left:1px solid var(--line);
padding:16px 24px;min-width:0;display:flex;flex-direction:column}
.panel > *{flex:none}
.panel > .treesec{flex:0 1 auto;min-height:0;display:flex;flex-direction:column}
.panel > .treesec .tree{flex:1 1 auto;min-height:0;overflow:auto}
.panel > #infosec{max-height:36vh;overflow:auto}
.sec{border-top:1px solid var(--line);padding:12px 0}
.sec:last-child{padding-bottom:0}
.sec[hidden]{display:none}
.boardwrap svg{display:block;width:100%;height:auto}
.boardwrap,.dpanel canvas.pic{margin:0 auto;max-width:min(100%,calc(100vh - 140px))}
svg.board .sl{fill:var(--board-light)}
svg.board .sd{fill:var(--board-dark)}
svg.board .lm{fill:none;stroke:var(--accent);stroke-width:1.5px;vector-effect:non-scaling-stroke}
svg.board .dq{fill:none;stroke:var(--doubt);stroke-width:1.5px;stroke-dasharray:4 3;vector-effect:non-scaling-stroke}
svg.board .bo{fill:none;stroke:var(--line);stroke-width:1px}
svg.board .co{fill:var(--muted);font-family:"DM Sans",system-ui,sans-serif}
canvas.pic{display:block;width:100%;height:auto;outline:1px solid var(--line)}
.boardnote{margin:8px 0 0}
/* Outside reading mode the page holds only the book: the program's own
   explanations show while "Show reading" is on. */
body:not(.reading) .help,body:not(.reading) .boardnote,body:not(.reading) #linemeta,
body:not(.reading) .lsec.generic,body:not(.reading) .where h1.generic,
body:not(.reading) .pagefoot label.use,body:not(.reading) .pgn .muted,
body:not(.reading) .offpage{display:none}
.boardnote:empty{display:none}
.boardarea.diagram .boardrow,.boardarea.diagram #boardnote{display:none}
.dpanel{display:grid;gap:8px}
.dpanel[hidden]{display:none}
.dfree{display:grid;gap:6px}
.dfree p{margin:0}
.reading .nrtool{display:none}
/* (the panel's board as wide as the board it gives way to after the first move) */
.dpanel > .boardwrap{width:100%}
/* a move typed: on the panel of a diagram no line reaches, and beside the reader's own line */
.dfree .lab,#info .lab{color:var(--muted)}
.dfree .typed,#info .typed{display:flex;align-items:baseline;gap:12px;flex-wrap:wrap}
#info .typed{margin-top:8px}
.dfree input[type=text],#info input[type=text]{width:10em;text-align:left;
font-family:"Geist Mono",ui-monospace,Menlo,Consolas,monospace}
.dfree .choices:empty,#info .choices:empty{display:none}
#info .choices{margin-top:6px}
@media (pointer:coarse){.dfree .tb,#fixadded{min-height:44px;padding:12px 0}}
.dhead{display:flex;align-items:baseline;justify-content:space-between;gap:12px;margin-top:8px}
.links{list-style:none;margin:0;padding:0}
.links li{margin:2px 0}
.controls{display:flex;flex-wrap:wrap;align-items:center;margin:8px -8px 4px}
@media (max-width:400px){.controls .ib{padding:8px 6px}}
@media (max-width:340px){.controls .ib{padding:8px 4px}}
.controls .gap{flex:1}
.controls #bgear svg{width:16px;height:16px}
.ltitle{font-size:17px;line-height:1.35}
#linemeta{margin-top:2px}
#linemeta:empty{display:none}
.tree{position:relative;font-family:"Geist Mono",ui-monospace,Menlo,Consolas,monospace;font-size:15px;
line-height:1.7;overflow-wrap:anywhere;font-variant-ligatures:none}
.tree .mv{background:none;border:0;border-radius:0;padding:0;margin:0;font:inherit;cursor:pointer;
color:var(--fg);font-weight:500;text-align:left;vertical-align:baseline}
.tree .mn{color:var(--muted);font-weight:400}
.tree .san{text-underline-offset:3px;text-decoration-thickness:1px}
.tree .mv:hover .san{text-decoration-line:underline}
.tree .mv.cur .san,.tree .mv.cur:hover .san{color:var(--accent);text-decoration-line:none}
.tree .var{display:block;margin:0;padding:0 0 0 12px;border-left:1px solid var(--line)}
.tree .var .mv{color:var(--muted);font-weight:400}
.tree .mv.raw .san{font-weight:400;color:var(--muted);text-decoration:underline dotted 1px var(--muted)}
.tree .mv.raw:hover .san{text-decoration-style:solid}
.tree .mv.raw.cur .san{color:var(--accent);text-decoration:underline dotted 1px var(--accent)}
.tree .mv .dot{margin-right:4px}
.tree .pair{white-space:nowrap}
.tree .start{font-family:"DM Sans",system-ui,sans-serif;font-size:13px;color:var(--muted);
font-weight:400;margin-right:6px}
.tree .start.cur{color:var(--accent)}
.tree .none{font-family:"DM Sans",system-ui,sans-serif;font-size:13px;color:var(--muted)}
.info{display:grid;gap:8px}
.comment{white-space:pre-wrap}
.status{display:grid;gap:4px}
.dot{display:inline-block;width:6px;height:6px;border-radius:50%;margin-right:8px;vertical-align:2px;
background:var(--muted)}
.dot.st-ok{background:var(--ok)}
.dot.st-guessed,.dot.st-ambiguous,.dot.st-inserted{background:var(--doubt)}
.dot.st-failed{background:var(--fail)}
/* The bookmark: the warm yellow (DESIGN.md), which only it and the line under
   the current move use. The icon fills in on a bookmarked page, and a ribbon
   hangs from the top edge of the page picture, sized with the page as the
   marks are. */
#bmbtn[aria-pressed="true"],#mbm[aria-pressed="true"]{color:var(--bookmark)}
#bmbtn[aria-pressed="true"] svg,#mbm[aria-pressed="true"] svg{fill:var(--bookmark)}
.ribbon{position:absolute;top:0;width:4.5%;padding:0;margin:0;border:0;border-radius:0;background:none;
cursor:pointer;z-index:5;line-height:0}
.ribbon[hidden]{display:none}
/* Inverted page: white print on black. The whole page box (the picture and
   everything drawn over it, boards included) is inverted as one. */
.inverted .pagebox{-webkit-filter:invert(1);filter:invert(1)}
/* except the bookmark's yellow, which keeps its meaning: the ribbon and the line under the current
   move are inverted once more, back to their own colour */
.inverted .ribbon,.inverted:not(.reading) .mark.current{-webkit-filter:invert(1);filter:invert(1)}
#invbtn[aria-pressed="true"]{color:var(--accent)}
.ribbon svg{display:block;width:100%;height:auto;fill:var(--bookmark)}
.ribbon:hover svg{opacity:.85}
.ribbon:focus-visible{outline:1px solid var(--accent);outline-offset:2px}
.bmnote{position:absolute;top:2%;right:2%;z-index:6;margin:0;padding:4px 8px;background:var(--bg);
border:1px solid var(--line);white-space:nowrap}
.bmnote:empty{display:none}
.bmnote .tb{margin-left:4px}
.boardblock{display:flow-root}
.mbar,.mini,.touch{display:none}
/* on a touch screen, in reading mode, a faint line under each box shows where a tap lands */
@media (hover:none) and (pointer:coarse){.touch{display:block}.mouse{display:none}
.reading .mark{border-bottom:1px solid color-mix(in srgb,var(--accent) 45%,transparent)}}
/* the compact layout: phones, and tablets held upright (one column, the board at the foot of the
   window, the bar under it) */
@media (max-width:700px),(max-width:1100px) and (orientation:portrait){
.bar{flex-wrap:wrap;padding:12px 16px}
.where{flex-basis:100%;white-space:normal;flex-wrap:wrap;gap:0 12px}
.where h1{white-space:normal}
/* the page's controls on one row in plain mode, down to a 375 px phone: a small least gap (the row
   spreads them out) and narrower sides on the icons, which keep a tap target of 32 px and more */
.tools{width:100%;justify-content:space-between;gap:4px}
.tools > .ib{padding:8px 6px}
/* the reading tools: a strip under the bar, over the page, while reading mode is on, so that turning
   it on moves nothing on the page (the app's slip of words under its bar does the same) */
.bar{position:relative}
.rtools{position:absolute;left:0;right:0;top:100%;z-index:6;display:flex;align-items:center;gap:4px 20px;
padding:4px 16px;background:var(--bg);border-bottom:1px solid var(--line)}
body:not(.reading) .rtools{display:none}
.notes{padding-left:16px;padding-right:16px}
.reader{grid-template-columns:minmax(0,1fr)}
.pagecol{padding:16px 16px 8px}
.key > *{grid-area:auto}
.legend{display:none;visibility:visible}
.reading .legend,.hiding .legend,.puzzling .legend{display:flex}
/* (an entry wider than a phone's window wraps rather than scroll the page sideways) */
.legend > span{white-space:normal}
.reading .key .help{display:none}
.panel{position:static;height:auto;display:block;overflow:visible;border-left:0;padding:0 16px 32px}
.panel > .pagefoot{border-top:1px solid var(--line);padding-top:12px}
.panel > .treesec .tree,.panel > #infosec{overflow:visible;max-height:none}
.boardwrap,.dpanel canvas.pic{max-width:none}
body{padding-bottom:64px}
.mbar{display:flex;align-items:center;gap:16px;position:fixed;left:0;right:0;bottom:0;z-index:10;
padding:8px 16px;background:var(--bg);border-top:1px solid var(--line)}
.mside{flex:1;min-width:0;display:flex;align-items:center;gap:4px 12px}
.mtxt{flex:1;min-width:5em;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
/* (the icons close together, as in the bar at the top, so that the current move keeps its room
   beside them; the words Board and Moves stand further apart) */
.mbtns{display:flex;align-items:center;justify-content:flex-end;flex-wrap:wrap;gap:0 4px;flex:0 1 auto;min-width:0}
.mbtns .tb{margin-left:8px}
.mbar .ib{padding:8px 6px}
@media (max-width:420px){.mbar .ib{padding:8px 4px}}
#mboard[aria-pressed="true"],#mzoom[aria-pressed="true"],#mread[aria-pressed="true"],#mhide[aria-pressed="true"]{color:var(--accent)}
/* the bar's magnifier enlarges the page: the button under the page is for wider screens */
#zoom{display:none}
/* The board follows the page picture (the script moves it there from the panel) and, while
   "Board" is on, stays at the foot of the window just above the bar as the page scrolls by
   (position: sticky, so the browser moves it, smoothly); at the end of the page picture it
   lets go and scrolls up with the page foot and the move list. */
.pagescroll{margin-bottom:16px}
.boardblock{margin:0 -16px;padding:8px 16px 0;border-top:1px solid var(--line);background:var(--bg)}
.stickboard .boardblock{position:sticky;bottom:var(--barh,50px);z-index:8;overflow:hidden auto;
max-height:calc(100vh - var(--barh,50px) - 96px)}
.boardblock .boardrow{justify-content:center}
.boardblock .boardrow > .boardwrap,.boardblock .dpanel canvas.pic,.boardblock .dpanel .boardwrap{
max-width:min(100%,55vh)}
.boardblock .controls{margin-bottom:0}
.boardblock .dpanel code{overflow-wrap:anywhere}
/* while a correction is open a smaller board stays beside the bar's controls */
.mini.on{display:block;flex:none;width:188px}
.mbar.withboard{align-items:stretch}
.mbar.withboard .mside{flex-direction:column;align-items:stretch;justify-content:space-between}
.mbar.withboard .mtxt{flex:none;padding-top:4px}
.mbar.withboard .mbtns{justify-content:flex-start;margin:0 0 0 -6px;flex-wrap:wrap}
.mini svg,.mini canvas{display:block;width:100%;height:auto}
.mini .co{display:none}
/* while the thread asks for a move the board stands at the foot of the window, above the bar, with the
   sheet above it, wherever the page is scrolled */
.threadboard .boardblock{position:fixed;left:0;right:0;bottom:var(--barh,50px);z-index:8;margin:0;
overflow:hidden auto;max-height:calc(100vh - var(--barh,50px) - 96px)}}
/* the bar's bookmark stands in the top bar too: a phone in reading mode (whose bar holds the pencil) and
   the narrowest phone leave it out of the bar, so that the current move keeps its room */
@media (max-width:480px){.reading #mbm{display:none}}
@media (max-width:360px){#mbm{display:none}}
/* a tablet held upright: the compact layout with the room it has. The board at the foot of the
   window has the line's title, the analysis and the move list beside it (#side, which the script
   makes), so that page, position and moves show together; the move list scrolls in its own box,
   as tall as the board */
@media (min-width:701px) and (max-width:1100px) and (orientation:portrait){
/* the book and the chapter on one line across the top, the page's controls on the line under them */
.bar{padding:12px 24px}
.rtools{padding:4px 24px}
.where{flex-wrap:nowrap;white-space:nowrap}
.where .book{flex:0 1 auto;max-width:45%;overflow:hidden;text-overflow:ellipsis;overflow-wrap:normal}
.where h1{flex:0 1 auto;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;overflow-wrap:normal}
.tools{gap:24px}
.pagecol{padding:16px 24px 8px}
.panel{padding:0 24px 32px}
.notes{padding-left:24px;padding-right:24px}
.boardblock{margin:0 -24px;padding:12px 24px 0;display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);
column-gap:24px;align-items:start}
.boardblock > .boardarea{grid-column:1;grid-row:1}
.boardblock > .controls{grid-column:1;grid-row:2}
/* the board takes about a third of the height, so that the page keeps the larger part of the screen */
.boardblock .boardrow > .boardwrap,.boardblock .dpanel .boardwrap,.boardblock .dpanel canvas.pic{max-width:min(100%,34vh)}
#side{grid-column:2;grid-row:1 / span 2;align-self:stretch;position:relative;min-height:160px}
#side > .sidein{position:absolute;inset:0;display:flex;flex-direction:column;overflow:hidden}
#side .sec{flex:none;padding:0 0 8px;border-top:0}
#side .sec + .sec{border-top:1px solid var(--line);padding-top:8px}
#side #evalsec{max-height:40%;overflow:auto}
#side .treesec{flex:1 1 auto;min-height:0;display:flex;flex-direction:column}
#side .treesec .tree{flex:1 1 auto;min-height:0;overflow:auto}
.mbar{padding:10px 24px}
.mbtns{gap:0 20px}
.mini.on{width:260px}}
""" + REVIEW_CSS + ENGINE_CSS + REGION_CSS + PUZZLE_CSS

CHAPTER_JS = r"""
(function(){
"use strict";
const D = JSON.parse(document.getElementById("data").textContent);
const IMG = JSON.parse(document.getElementById("images").textContent);
window.READER = D;
const $ = (id) => document.getElementById(id);
const S = {page: null, node: null, line: null, flip: false, diagram: null, mini: null,
  at: null, last: null, wanted: null, dfen: null, flipLine: null, flipBack: false};
// mini: the "Board" button of the phone's bar (null: on while a move or diagram is shown)
// dfen: the position the diagram panel's board takes moves from (and the engine reads), or null
// flipLine: the reader's own line whose diagram turned the board (ownFlip), flipBack: the side the
// reader had turned it to before
// at: the box the reader is on, {page, key} (the key of a printed move, which a new reading keeps),
// or null; last: the last box lit, from which the arrows go on after a step that lit none
// wanted: the place the hash asked for that this reading does not hold yet, {page, node, key}
// Hide next moves: on; the side the reader plays ("first": the side to move at the line's start,
// "w", "b" or "both"); seen: the moves reached, which show (not stored: a reload covers the rest);
// timer: the book's reply to come
const HM = {on: false, side: "first", seen: new Set(), timer: 0};
// a move is hidden while the mode is on and the reader has not reached it; a line's start never is,
// nor a move of the reader's own line from a diagram (the book has no move there to check against).
// Puzzle mode hides with the same cover the moves of the solutions whose answers the reader has not
// checked (pzHidden, chessbook/puzzle_js.py)
function hidden(id){
  const n = D.nodes[id];
  return !!n && n.parent != null && !ownOf(id) && ((HM.on && !HM.seen.has(id)) || pzHidden(id));
}
function seedSeen(){ for (let id = S.node; id != null && D.nodes[id]; id = D.nodes[id].parent) HM.seen.add(id); }
const imgCache = {};
const IMG_KEEP = 4;  // decoded page pictures kept for the diagram crops: the last few pages only
// the compact layout (one column, the board at the foot of the window): phones, and tablets held
// upright, which also put the line's moves beside the board (TABLET)
const SMALL = window.matchMedia("(max-width:700px), (max-width:1100px) and (orientation:portrait)");
const TABLET = window.matchMedia("(min-width:701px) and (max-width:1100px) and (orientation:portrait)");
// the reader's setting for less motion: the pages change at once, with no slide and no fade
const REDUCED = window.matchMedia("(prefers-reduced-motion: reduce)");
const ROW = 25.5;  // the height of one row of the move list: 15px type at line height 1.7
window.readerState = {fen: null, nodeId: null, page: null};
const kinds = {};
for (const p in D.pages) for (const d of D.pages[p].diagrams) kinds[d.id] = d.kind;
const SEL = makeSelection(D.selection, {pdf: D.book.pdf, pageCount: D.pageCount, base: D.selBase,
  kinds: kinds, excludedKinds: D.excludedKinds, title: D.book.title});
const MARKS = makeBookmarks(D.bookmarks, {pdf: D.book.pdf, pageCount: D.pageCount});
const NUMBER_WORDS = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"];
// moves and squares inside running text: 12.Nf3, 3...Bd3+, exd5, e4, O-O, e1-h4
const SAN_RE = new RegExp("(\\b\\d{1,3}\\.(?:\\.\\.)?\\s?)?(?:\\b(?:[KQRBN][a-h]?[1-8]?x?[a-h][1-8]" +
  "(?:=[QRBN])?|[a-h]x[a-h][1-8](?:=[QRBN])?|[a-h][1-8](?:-[a-h][1-8])?(?:=[QRBN])?)|" +
  "\\b(?:O-O(?:-O)?|0-0(?:-0)?)(?![\\w-]))[+#]?(?:[!?]{1,2})?", "g");
const PLACEHOLDER = "<i class=ph role=img aria-label='a sign the text recognition could not name'></i>";

function esc(t){ return String(t == null ? "" : t).replace(/[&<>"']/g,
  c => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[c])); }
// the text recognition's reading of a move: as plain text (for tooltips) and as HTML, where a
// sign it could not name is drawn as a small box
function shown(raw){ return String(raw || "").replace(/[\u0000-\u001f]/g, "▫"); }
function shownHtml(raw){ return esc(raw).replace(/[\u0000-\u001f]/g, PLACEHOLDER); }
function cap(t){ t = String(t || ""); return t.charAt(0).toUpperCase() + t.slice(1); }
function lcfirst(t){ t = String(t || ""); return t.charAt(0).toLowerCase() + t.slice(1); }
function words(k){ return k < NUMBER_WORDS.length ? NUMBER_WORDS[k] : String(k); }
// player names and the parts of a heading are joined by an en dash, as the book prints them
function title(t){ return String(t || "").replace(/\s+-\s*|\s*-\s+/g, " – ").replace(/\s+,/g, ","); }

/* ---------------------------------------------------------------- notation in running text */
// A printed move, read cleanly or garbled by the text recognition ("E:a7t", "<it>h6", "lt:\c3",
// "ltlxc8"): it holds a square, or is castling, and apart from its squares it holds at most eight
// signs, no run of five lowercase letters and no hyphen joined to a word ("h3-pawn"). After a
// move number, or after x, a square may end in l, the recognition's reading of 1 ("26.zadl", "xfl").
function moveLike(t, numbered){
  if (/^(?:O-O(?:-O)?|0-0(?:-0)?)[+#t!?]*$/.test(t)) return true;
  let rest = t.replace(/[a-h][1-8]/g, "");
  if (rest === t) {
    const l = numbered ? /[a-h]l(?![a-z])/g : /(?<=x)[a-h]l(?![a-z])/g;
    rest = t.replace(l, "");
    if (rest === t) return false;
  }
  if (/[a-z]{3,}-|-[a-z]{3,}/.test(t)) return false;
  return rest.length <= 8 && !/[a-z]{5,}/.test(rest);
}
// a short run of signs that is not a word: the reading of a figurine move after a move number
function garbled(t){
  return t.length <= 8 && /[A-Za-z0-9]/.test(t) && !/^[A-Za-z]+$/.test(t) && !/[a-z]{3,}/.test(t);
}
function split(tok){
  // [opening signs, the token, closing signs]
  const m = /^([(\[“"‘]*)(.*?)([,;)\]”"’.]*)$/.exec(tok);
  return m ? [m[1], m[2], m[3]] : ["", tok, ""];
}
function wrapN(t){ return "<span class=n>" + esc(t) + "</span>"; }
// short words that the text recognition glues to the move that follows them
const GLUED = /^(and|by|for|of|or|to|then|with|after|if|while)(?=[^a-z])(.+)$/;
function token(tok){
  const [lead, core, tail] = split(tok);
  const g = GLUED.exec(core);
  if (g) {
    const inner = token(g[2] + tail);
    if (inner.indexOf("<span class=n>") === 0) return esc(lead + g[1]) + inner;
  }
  const m = /^(\d{1,3}\.{1,4})?(.*)$/.exec(core);
  if (m[2] && (moveLike(m[2], !!m[1]) || (m[1] && garbled(m[2]))))
    return esc(lead) + wrapN(core) + esc(tail);
  // squares and moves inside a word: "h3-pawn"
  return esc(tok).replace(SAN_RE, (x) => "<span class=n>" + x + "</span>");
}
function notation(text){
  // every move of the text is set as notation in one piece, with its move number
  const parts = String(text == null ? "" : text).split(/(\s+)/);
  let out = "";
  for (let i = 0; i < parts.length; i += 2) {
    const tok = parts[i], sp = parts[i + 1] || "";
    // a move number standing alone before its move: "3... Bd3+", "2... c;!;>"
    const m = /^([(\[“"‘]*)(\d{1,3})(\.{1,4})$/.exec(tok);
    if (m && sp === " " && i + 2 < parts.length) {
      const [lead2, core, tail] = split(parts[i + 2]);
      if (!lead2 && core && (moveLike(core, true) || (m[3].length >= 3 && garbled(core)))) {
        out += esc(m[1]) + wrapN(m[2] + m[3] + " " + core) + esc(tail) + esc(parts[i + 3] || "");
        i += 2;
        continue;
      }
    }
    out += token(tok) + esc(sp);
  }
  return out;
}

/* ---------------------------------------------------------------- page pictures */
// A reader built from the command line holds the pictures of its pages (base64 JPEGs). In the
// browser app the pictures come from the app, ten pages at a time (a window: pages 1 to 10, 11 to
// 20, ...): the window of the page shown first, then the one ahead and the one behind. A page whose
// picture has not come yet shows a light placeholder of its size. The reader keeps the pictures of
// the window shown and of the windows next to it, and lets the others go.
const WIN = 10;
const urls = {};            // page -> object URL of a picture the app sent (a Blob)
const waitCrop = {};        // page -> diagram crops waiting for its picture
const win = (p) => Math.floor((p - 1) / WIN);
let lateView = null;        // the view the app gave back, applied again when the page's picture comes
function picSrc(p){
  const v = IMG[p];
  if (!v) return null;
  if (typeof v === "string") return "data:image/jpeg;base64," + v;
  if (!urls[p]) urls[p] = URL.createObjectURL(v);
  return urls[p];
}
function pageImage(p){
  const src = picSrc(p);
  if (!src) return null;
  if (!imgCache[p] || imgCache[p].src !== src) {
    const im = new Image(); im.src = src; imgCache[p] = im;
    const keys = Object.keys(imgCache);
    if (keys.length > IMG_KEEP) delete imgCache[keys[0]];
  }
  return imgCache[p];
}
// the app keeps the windows around the page shown: it is told which page that is
function wantPictures(p){
  if (window.CHESSBOOK_APP) parent.postMessage({pictures: {page: p, start: D.chapter.start, end: D.chapter.end}}, "*");
}
function dropFar(){
  if (!window.CHESSBOOK_APP || !S.page) return;
  const w = win(S.page);
  for (const k in IMG) {
    if (Math.abs(win(+k) - w) <= 1) continue;
    delete IMG[k];
    delete imgCache[k];
    if (urls[k]) { URL.revokeObjectURL(urls[k]); delete urls[k]; }
  }
}
let fadeNext = false;       // the first picture fades in: this reader came from a turn in another chapter
function showPicture(p){
  const img = $("pageimg"), box = $("pagebox"), src = picSrc(p);
  if (!src) {
    box.classList.add("waiting");
    box.dataset.wait = "picture";
    img.removeAttribute("src");
    return;
  }
  if (img.getAttribute("src") !== src) img.src = src;
  // The picture shows once it is decoded, and its place shows meanwhile: a changed picture would
  // otherwise keep the last page's picture under this page's outlines for a moment. A picture
  // that came while its place showed fades in over the place.
  let done = false;
  const shown = () => {
    if (done || S.page !== p || img.getAttribute("src") !== src) return;
    done = true;
    const fade = box.classList.contains("waiting") && !REDUCED.matches && (fadeNext || box.dataset.wait === "picture");
    box.classList.remove("waiting");
    delete box.dataset.wait;
    fadeNext = false;
    if (fade) {
      box.classList.add("fading");
      const end = () => box.classList.remove("fading");
      img.animate([{opacity: 0}, {opacity: 1}], {duration: 240, easing: "ease-out"}).finished.then(end, end);
    }
    // the app shows a reader that loaded in the background once its page shows
    if (window.CHESSBOOK_APP) parent.postMessage({pictureShown: p}, "*");
  };
  if (img.complete && img.naturalWidth) { shown(); return; }
  if (!box.classList.contains("waiting")) box.dataset.wait = "decode";
  box.classList.add("waiting");
  // decoded is enough (the load event may come a little later)
  img.addEventListener("load", shown, {once: true});
  if (img.decode) img.decode().then(shown, () => null);
}
function picturesCame(pics){
  let n = 0;
  for (const k in pics) {
    const p = parseInt(k, 10);
    if (!(p in D.pages) || !pics[k]) continue;
    if (urls[p]) { URL.revokeObjectURL(urls[p]); delete urls[p]; }
    IMG[p] = pics[k];
    delete imgCache[p];
    n++;
    // (a page left by a turn into another chapter keeps that page's place)
    if (p === S.page && !leaving) {
      showPicture(p);
      if (lateView) {
        const v = lateView;
        lateView = null;
        const img = $("pageimg"), again = () => requestAnimationFrame(() => applyView(v));
        if (img.complete) again(); else img.addEventListener("load", again, {once: true});
      }
    }
    for (const f of waitCrop[p] || []) f();
    delete waitCrop[p];
  }
  window.picturesShown = (window.picturesShown || 0) + n;
  dropFar();
}
window.addEventListener("message", (e) => {
  if (e.source !== window.parent || e.source === window) return;
  if (e.data && e.data.pictures) picturesCame(e.data.pictures);
});
function folio(p){ const f = D.folios[p - 1]; return f == null ? null : String(f); }
const HAS_FOLIOS = D.folios.some(f => f != null);
// the number of a page as the reader types it: the printed number, or "PDF 1" for a page without one
function label(p){ const f = folio(p); return f ? f : (HAS_FOLIOS ? "PDF " + p : String(p)); }
function pageName(p){ const f = folio(p); return f ? "page " + f : (HAS_FOLIOS ? "PDF page " : "page ") + p; }
// the number of the book's last page, as the page counter shows it: the highest printed page
// number, or the number of pages of a book that prints none
const LAST = (() => {
  let m = 0;
  for (const f of D.folios) if (f != null && /^\d+$/.test(String(f))) m = Math.max(m, parseInt(f, 10));
  return HAS_FOLIOS && m ? String(m) : String(D.pageCount);
})();
function nodeFen(id){ const n = D.nodes[id]; return n && n.fen ? n.fen : null; }
function setState(){
  window.readerState = {fen: S.node ? nodeFen(S.node) : null, nodeId: S.node, page: S.page};
  if (S.diagram) window.readerState.diagram = S.diagram;
  if (PZ.id) Object.assign(window.readerState, {puzzle: PZ.id, fen: PZ.fen});
  // the app's library keeps the page, the move and its box last read, to open the book there again
  if (window.CHESSBOOK_APP && S.page) {
    parent.postMessage({position: {page: S.page, node: S.node || null, key: atKey(), label: label(S.page)}}, "*");
  }
  const t = $("mtxt");
  if (!t) return;
  // (while the thread asks for a move, the bar names the move its board shows)
  if (TH.on && TH.fen) { threadLabel(); return; }
  if (PZ.id && PZ.items[PZ.id]) { t.textContent = pzName(PZ.items[PZ.id]); return; }
  // (a move of the reader's own line from a diagram carries the dot of a move added by you, as in the move
  // list: on a phone the page's message may be out of sight)
  if (S.node) t.innerHTML = (ownOf(S.node) ? "<i class='dot st-added' title='" + esc(D.words.added) + "'></i>" : "") +
    (D.nodes[S.node].parent == null ? "Start position" : "<span class=n>" + moveHtml(S.node, true) + "</span>");
  else if (S.diagram) t.textContent = cap(diagramLabel(S.diagram));
  else t.innerHTML = "<span class=muted>No move chosen</span>";
}

// The view, for the app: the page, move and box as the position message gives them, and how the
// screen stands (the board's side, the small board on a phone, the enlarged page, and the scroll
// of the window, the enlarged page, the panel and the move list). The app keeps it, and gives it
// back in the hash ("#at=PAGE:NODE:KEY&v=...") when it reopens the book where the reader was.
function readerView(){
  const ps = $("pagescroll"), panel = $("panel"), tree = $("tree");
  // (f: the side the reader turned the board to, not the side of the reader's own line from a diagram)
  const flip = S.flipLine ? S.flipBack : S.flip;
  return {page: S.page, node: S.node || null, key: atKey(), label: S.page ? label(S.page) : null, f: flip ? 1 : 0,
    m: S.mini === null ? null : (S.mini ? 1 : 0), z: ps && ps.classList.contains("zoom") ? 1 : 0,
    y: Math.round(window.scrollY || 0), x: ps ? Math.round(ps.scrollLeft) : 0,
    p: panel ? Math.round(panel.scrollTop) : 0, t: tree ? Math.round(tree.scrollTop) : 0};
}
window.readerView = readerView;
// The page enlarged to twice the width (it then scrolls sideways), or fitted: the button under
// the page and the magnifier in the phone's bar.
function setZoom(on){
  $("pagescroll").classList.toggle("zoom", on);
  $("zoom").textContent = on ? "Fit page" : "Enlarge page";
  const m = $("mzoom");
  if (m) {
    m.setAttribute("aria-pressed", String(on));
    m.setAttribute("aria-label", on ? "Fit the page to the screen" : "Enlarge the page");
  }
}
function applyView(v){
  if (!v) return;
  if (S.flipLine) S.flipBack = !!v.f;
  else if (!!v.f !== S.flip) { S.flip = !!v.f; renderBoard(); }
  if (v.m === 0 || v.m === 1) { S.mini = !!v.m; renderMini(); }
  const ps = $("pagescroll");
  if (v.z && ps && !ps.classList.contains("zoom")) setZoom(true);
  if (ps) ps.scrollLeft = v.x || 0;
  if ($("panel")) $("panel").scrollTop = v.p || 0;
  if ($("tree")) $("tree").scrollTop = v.t || 0;
  window.scrollTo({top: v.y || 0, left: 0, behavior: "auto"});
}
let viewTimer = 0;
// the app takes the view a moment after it changes (and at once when the page is hidden)
function viewChanged(){
  if (!window.CHESSBOOK_APP) return;
  clearTimeout(viewTimer);
  viewTimer = setTimeout(() => parent.postMessage({view: true}, "*"), 400);
}

/* ---------------------------------------------------------------- page */
function chapterFor(p){
  for (const c of D.chapters) if (p >= c.start && p <= c.end) return c;
  return null;
}
function say(msg){ $("pagemsg").textContent = msg || ""; }
function pageFromInput(v){
  v = String(v || "").trim().toLowerCase();
  if (!v) return null;
  const pdf = /^pdf\s*(?:page\s*)?(\d+)$/.exec(v);
  if (pdf) { const k = parseInt(pdf[1], 10); return k >= 1 && k <= D.pageCount ? k : null; }
  for (let i = 0; i < D.folios.length; i++)
    if (D.folios[i] != null && String(D.folios[i]).toLowerCase() === v) return i + 1;
  const k = /^\d+$/.test(v) ? parseInt(v, 10) : NaN;
  if (!HAS_FOLIOS && k >= 1 && k <= D.pageCount) return k;
  return null;
}
function typedPage(){
  const v = String($("pagenum").value).trim();
  if (!v || v.toLowerCase() === label(S.page).toLowerCase()) { $("pagenum").value = label(S.page); return; }
  const p = pageFromInput(v);
  if (p === null) { say("The book has no page " + v + "."); $("pagenum").value = label(S.page); return; }
  if (p !== S.page) goPage(p);
}
// Inside the browser app the page has no address of its own, so it asks the
// app to open another file; on its own it follows the link.
function openFile(href){
  if (window.CHESSBOOK_APP) {
    const m = /^([^#]+)(#.*)?$/.exec(href);
    parent.postMessage({open: m[1], hash: m[2] || ""}, "*");
  } else {
    location.href = href;
  }
}
function goPage(p, keepHash){
  p = parseInt(p, 10);
  if (isNaN(p) || p < 1 || p > D.pageCount) { $("pagenum").value = label(S.page); return; }
  say("");
  // the reader turned the page: the place an address asked for is not waited for any longer
  S.wanted = null;
  if (!(p in D.pages)) {
    const c = chapterFor(p);
    if (c && c.file && !c.empty) { openFile(c.file + "#page=" + p); }
    return;
  }
  showPage(p);
  if (!keepHash) history.replaceState(null, "", "#page=" + p);
}

/* ---------------------------------------------------------------- turning the page */
// A turn by a swipe, the page arrows or Page Up and Page Down slides the page out the way it goes
// while the next page slides in from the other edge, the two as one strip. What showed of the
// page going out is copied onto a stage over the page's place (its picture drawn on a canvas,
// which shows at once where a copied image may wait for its decoding), so that the page itself
// takes the next page at once; the stage is clipped to the page's place, as the page is. With
// less motion the page changes at once.
const TURN_MS = 300, TURN_GAP = 24, TURN_EASE = "cubic-bezier(.25,.8,.3,1)";
let turning = null;   // the slide on the screen: its stage (if any) and its animations
let leaving = null;   // a turn into another chapter, until that chapter's reader shows (no turns meanwhile)
let landed = null;    // the last landing, done again while the window settles (a bar that goes away)
let arrived = null;   // the turn in another chapter's reader that opened this one (its address says so)

// The part of the window where the page can be read: below a top bar that stays on the screen,
// and above the bar of the current move, an open editor and the board that stays at the foot of
// the window (the space revealMark keeps the current move in).
function viewTop(){
  const bar = document.querySelector("header.bar");
  const pos = bar ? getComputedStyle(bar).position : "";
  return pos === "fixed" || pos === "sticky" ? Math.max(0, bar.getBoundingClientRect().bottom) : 0;
}
function viewBottom(){
  const bar = $("mbar");
  let b = (bar && getComputedStyle(bar).display !== "none" ? bar.getBoundingClientRect().top : window.innerHeight) -
    bottomCover();
  if (SMALL.matches && !bottomCover() && document.body.classList.contains("stickboard")) {
    // the board's place while it stays at the foot of the window (sticky, just above the bar)
    const blk = $("boardblock");
    b = Math.min(b, window.innerHeight - (parseFloat(getComputedStyle(blk).bottom) || 0) -
      blk.getBoundingClientRect().height);
  }
  return b;
}
// Where the view lands after a turn, so that the reading goes on where it naturally does: on an
// enlarged page at the new page's top left after a turn forward, and at its bottom right after a
// turn back; on a page fitted to the width at its top after a turn forward when the top of the
// page had gone up out of view, and where the window stands otherwise. y: where the reader of the
// chapter before or after left the place of this page in the window, its top (its foot after a
// turn back on an enlarged page), so that the page shows where its place was; an enlarged page's
// foot stays above a board that stays at the foot of this window, though.
function land(dir, zoom, y){
  const ps = $("pagescroll"), given = y !== undefined && isFinite(y);
  if (zoom) ps.scrollLeft = dir > 0 ? 0 : ps.scrollWidth - ps.clientWidth;
  const r = $("pagebox").getBoundingClientRect(), top = viewTop();
  let by = 0;
  if (zoom && dir < 0) by = r.bottom - (given ? Math.min(y, viewBottom()) : viewBottom());
  else if (zoom) by = r.top - top;
  else if (given) by = r.top - y;
  else if (dir > 0 && r.top < top - 1) by = r.top - top;
  if (Math.abs(by) >= 0.5) window.scrollTo({top: window.scrollY + by, left: window.scrollX, behavior: "auto"});
  landed = {dir, zoom, y, until: performance.now() + 1500};
}
// what shows of the page now, its finger offset included: a copy of the page box in a clip of the
// part in view, with its place in the window
function snapshot(){
  const box = $("pagebox"), ps = $("pagescroll"), img = $("pageimg");
  const r = box.getBoundingClientRect(), f = ps.getBoundingClientRect();
  const left = Math.max(r.left, f.left), right = Math.min(r.right, f.left + ps.clientWidth);
  const copy = box.cloneNode(true);
  copy.removeAttribute("id");
  for (const el of copy.querySelectorAll("[id]")) el.removeAttribute("id");
  copy.style.transform = "";
  copy.style.left = (r.left - left) + "px";
  copy.style.width = r.width + "px";
  copy.style.height = r.height + "px";
  const pic = copy.querySelector("img");
  if (pic && img.complete && img.naturalWidth) {
    // drawn at the size it shows at, no larger than the picture
    const cv = document.createElement("canvas");
    const k = Math.min(1, r.width * (window.devicePixelRatio || 1) / img.naturalWidth);
    cv.width = Math.max(1, Math.round(img.naturalWidth * k));
    cv.height = Math.max(1, Math.round(img.naturalHeight * k));
    cv.getContext("2d").drawImage(img, 0, 0, cv.width, cv.height);
    cv.className = img.className;   // "scan": dimmed in the dark scheme as the picture is
    pic.replaceWith(cv);
  }
  // the ribbon of a bookmarked page goes out as a picture too, so that the warm yellow stays the
  // colour of the ribbon and the bookmark icon alone (DESIGN.md)
  const rib = $("ribbon"), copied = copy.querySelector(".ribbon");
  if (copied && !rib.hidden) {
    const q = rib.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
    const cv = document.createElement("canvas"), g = cv.getContext("2d");
    cv.width = Math.max(1, Math.round(q.width * dpr));
    cv.height = Math.max(1, Math.round(q.height * dpr));
    g.fillStyle = getComputedStyle(rib.querySelector("svg")).fill;
    g.scale(cv.width / 20, cv.height / 64);   // the ribbon's polygon, drawn in its 20 by 64 box
    g.beginPath(); g.moveTo(0, 0); g.lineTo(20, 0); g.lineTo(20, 64); g.lineTo(10, 54); g.lineTo(0, 64); g.fill();
    cv.style.cssText = "position:absolute;z-index:5;left:" + (q.left - r.left) + "px;top:" + (q.top - r.top) +
      "px;width:" + q.width + "px;height:" + q.height + "px";
    copied.replaceWith(cv);
  } else if (copied) copied.remove();
  // so does the line under the current move outside reading mode, which is in the same yellow
  const cur = $("ov").querySelector(".mark.current"), curCopy = copy.querySelector(".mark.current");
  const cs = cur && getComputedStyle(cur), lw = cs ? parseFloat(cs.borderBottomWidth) || 0 : 0;
  if (curCopy && lw > 0 && cs.borderBottomStyle !== "none") {
    const q = cur.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
    const cv = document.createElement("canvas"), g = cv.getContext("2d");
    cv.width = Math.max(1, Math.round(q.width * dpr));
    cv.height = Math.max(1, Math.round(lw * dpr));
    g.fillStyle = cs.borderBottomColor;
    g.fillRect(0, 0, cv.width, cv.height);
    cv.style.cssText = "position:absolute;z-index:3;left:" + (q.left - r.left) + "px;top:" + (q.bottom - lw - r.top) +
      "px;width:" + q.width + "px;height:" + lw + "px";
    curCopy.style.borderBottom = "0";
    copy.append(cv);
  }
  const part = document.createElement("div");
  part.className = "turnpart";
  part.append(copy);
  return {el: part, left: left, right: right, top: r.top, height: r.height};
}
// the page's place in the window, which clips the slide as it clips the page (null when none of
// it shows)
function pageClip(){
  const ps = $("pagescroll"), f = ps.getBoundingClientRect(), h = $("pagebox").getBoundingClientRect().height;
  const c = {left: f.left, right: f.left + ps.clientWidth, top: Math.max(f.top, viewTop(), 0),
             bottom: Math.min(f.top + h, window.innerHeight)};
  return c.bottom - c.top > 1 && c.right - c.left > 1 ? c : null;
}
function stageAt(clip){
  const st = document.createElement("div");
  st.className = "turnstage";
  st.setAttribute("aria-hidden", "true");
  st.inert = true;
  st.style.cssText = "left:" + clip.left + "px;top:" + clip.top + "px;width:" + (clip.right - clip.left) +
    "px;height:" + (clip.bottom - clip.top) + "px";
  document.body.append(st);
  return st;
}
// (a page fitted to the window's height ends at its own foot, which may differ a little from the
// last page's: the stage carries on at the taller of the two)
function sameClip(st, clip){
  const r = st.getBoundingClientRect();
  if (!(Math.abs(r.left - clip.left) < 1 && Math.abs(r.top - clip.top) < 1 && Math.abs(r.width - (clip.right - clip.left)) < 1))
    return false;
  if (clip.bottom - clip.top > r.height) st.style.height = (clip.bottom - clip.top) + "px";
  return true;
}
function putOn(st, clip, part){
  const s = part.el.style;
  s.left = (part.left - clip.left) + "px"; s.top = (part.top - clip.top) + "px";
  s.width = (part.right - part.left) + "px"; s.height = part.height + "px";
  st.append(part.el);
}
function dropStage(st){
  // the canvas gives its memory back at once (a phone's browser keeps it a while otherwise)
  for (const cv of st.querySelectorAll("canvas")) { cv.width = 0; cv.height = 0; }
  st.remove();
}
// the slide of the strip: the part going out and the page coming in move by the same distance,
// a little faster when a swipe has taken the page part of the way
function slide(out, inc, from, width){
  const opts = {duration: Math.round(TURN_MS - 50 + 50 * Math.min(1, Math.abs(from) / (width + TURN_GAP))),
                easing: TURN_EASE};
  return [out.animate([{transform: "translateX(0)"}, {transform: "translateX(" + -from + "px)"}], opts),
          inc.animate([{transform: "translateX(" + from + "px)"}, {transform: "translateX(0)"}], opts)];
}
function endTurn(){
  const t = turning;
  if (!t) return;
  turning = null;
  for (const a of t.anims) a.cancel();
  if (t.stage) dropStage(t.stage);
  $("pagebox").style.transform = "";
  $("pagescroll").classList.remove("turning");
  unhold();
}
// A turn while the last one still slides: each part stops where it stands (the page going out on
// its stage, the page coming in as far as it has come), so that the next slide goes on from there
// with no jump back. Returns the stage and its parts, which the next slide moves on.
function settle(){
  const t = turning;
  if (!t) return null;
  turning = null;
  for (const a of t.anims) {
    try { a.commitStyles(); } catch (e) { /* an element no longer shown keeps no style */ }
    a.cancel();
  }
  $("pagescroll").classList.remove("turning");
  return t.stage;
}
// What stands above the page may change with it (a note that goes with the page going out, the
// note of the page coming in). The window scrolls by as much, so that the page coming in starts
// level with the page going out and the reading place does not move; what the window cannot take
// up (at the top of the window) is held as a margin over the page until the slide ends, and then
// given back with a short glide rather than a jump.
function holdLevel(top){
  const ps = $("pagescroll"), box = $("pagebox");
  const d = box.getBoundingClientRect().top - top;
  if (Math.abs(d) < 0.5) return;
  window.scrollTo({top: window.scrollY + d, left: window.scrollX, behavior: "auto"});
  const rest = top - box.getBoundingClientRect().top;
  if (Math.abs(rest) >= 0.5) ps.style.marginTop = ((parseFloat(ps.style.marginTop) || 0) + rest) + "px";
}
function unhold(){
  const ps = $("pagescroll"), h = parseFloat(ps.style.marginTop) || 0;
  if (!h) return;
  ps.style.marginTop = "";
  if (!REDUCED.matches) ps.animate([{transform: "translateY(" + h + "px)"}, {transform: "none"}],
    {duration: 180, easing: TURN_EASE});
}
// a swipe too short to turn the page: the page goes back to its place
function springBack(dx){
  const box = $("pagebox");
  box.style.transform = "";
  if (!dx || REDUCED.matches) return;
  const t = turning = {stage: null, anims: [box.animate([{transform: "translateX(" + dx + "px)"},
    {transform: "translateX(0)"}], {duration: 220, easing: TURN_EASE})]};
  $("pagescroll").classList.add("turning");
  t.anims[0].onfinish = () => { if (turning === t) endTurn(); };
}
// The place of a page that another chapter's reader holds: a light sheet of this page's size, as
// a page that waits for its picture, and that page's number in the page counter. That reader
// opens once the sheet has come in, and shows its page in the same place.
function sheetFor(p){
  $("pageimg").removeAttribute("src");
  $("pagebox").classList.add("waiting");
  $("ov").innerHTML = "";
  $("ribbon").hidden = true;
  closeSymMenu();
  bmNote("");
  say("");
  $("pagenum").value = label(p);
}
// the turn into another chapter did not lead away (the browser came back to this page, or the
// app did not open the other chapter): this page shows again
function stayHere(){
  if (!leaving) return;
  clearTimeout(leaving.timer);
  leaving = null;
  endTurn();
  showPage(S.page);
}
// dir: 1 forward, -1 back; dx: how far a swipe has taken the page already
function turnPage(dir, dx){
  dx = dx || 0;
  if (leaving) return;
  const p = S.page + dir, box = $("pagebox"), ps = $("pagescroll");
  // a page past the chapter's first or last page: the reader of the chapter that holds it
  const away = p >= 1 && p <= D.pageCount && !(p in D.pages) ? chapterFor(p) : null;
  if (p < 1 || p > D.pageCount || (away ? !away.file || away.empty : !(p in D.pages))) { endTurn(); springBack(dx); return; }
  const zoom = ps.classList.contains("zoom");
  // (a slide that still runs stops where it stands, and the page is copied there)
  let prev = REDUCED.matches ? (endTurn(), null) : settle();
  const out = REDUCED.matches ? null : snapshot();
  box.style.transform = "";
  if (away) sheetFor(p); else goPage(p);
  if (out && !zoom) holdLevel(out.top);
  land(dir, zoom);
  let leave = null;
  if (away) {
    // that reader is told of the turn in its address (page=, turn=, and z= for an enlarged page,
    // which lands there by the same rule as here: its top left, or its bottom right above the
    // board and the bar); a page fitted to the width also gets y=, the sheet's top in the window
    // when that reader opens, after the slide (the app's top bar may have gone meanwhile), so that
    // it shows where its place was. Should that reader not show, this page comes back.
    leave = () => openFile(away.file + "#page=" + p + "&turn=" + dir +
      (zoom ? "&z=1" : "&y=" + Math.round(box.getBoundingClientRect().top)));
    leaving = {timer: setTimeout(stayHere, 30000)};
  }
  const clip = out && pageClip();
  // the stage of the slide that stopped carries on when it covers the same place
  if (prev && !(clip && sameClip(prev, clip))) { dropStage(prev); prev = null; }
  if (!clip) { unhold(); if (leave) leave(); return; }
  const st = prev || stageAt(clip), before = prev ? Array.from(prev.children) : [];
  putOn(st, clip, out);
  // the page coming in starts just beyond the edge of the part going out
  const from = dir > 0 ? out.right + TURN_GAP - clip.left : out.left - TURN_GAP - clip.right;
  box.style.transform = "translateX(" + from + "px)";
  ps.classList.add("turning");
  const t = turning = {stage: st, anims: []}, img = $("pageimg");
  const go = () => {
    if (turning !== t) return;
    box.style.transform = "";
    // a picture not decoded in the time slides in as its place, and fades in when it comes
    if (box.classList.contains("waiting") && !(img.complete && img.naturalWidth)) box.dataset.wait = "picture";
    t.anims = slide(out.el, box, from, clip.right - clip.left);
    // the parts of the slide that stopped go on out with the strip, from where they stand
    for (const el of before) {
      const at = el.style.transform || "translateX(0)";
      t.anims.push(el.animate([{transform: at}, {transform: at + " translateX(" + -from + "px)"}], t.anims[0].effect.getTiming()));
    }
    t.anims[1].onfinish = () => {
      if (turning !== t) return;
      endTurn();
      // the place holds: whatever moved the window or the page meanwhile (a late layout, a
      // scroll that was still running) does not move the reading away from it
      if (landed && performance.now() < landed.until) land(landed.dir, landed.zoom, landed.y);
      if (leave) leave();
    };
  };
  // a picture still being decoded gets a moment (a tenth of a second at most), so that the page
  // coming in seldom shows its place for a few frames only
  if (!img.getAttribute("src") || (img.complete && img.naturalWidth)) go();
  else Promise.race([img.decode().catch(() => null), new Promise((r) => setTimeout(r, 120))]).then(go);
}
function pct(v, total){ return (100 * v / total).toFixed(3) + "%"; }
function diagramName(d, p){
  if (d.label) return "Diagram " + d.label;
  return "Unnumbered diagram on " + pageName(p);
}
// the words of a box on the page, as its tooltip and its name; a hidden move says only that it is
function markTitle(b, m){
  const n = m.node ? D.nodes[m.node] : null;
  let t = n ? (n.san || n.assumed || "“" + shown(m.raw) + "”") : "“" + shown(m.raw) + "”";
  t += ": " + lcfirst(m.auto || (n && n.auto) ? D.words.auto : m.corrected || (n && n.corrected) ? D.words.corrected :
    (D.words[m.status] || m.status));
  if (m.reason) t += ", because " + m.reason;
  t += ".";
  if (m.ref && n) t = "“" + shown(m.raw) + "” names " + moveText(m.node, true) + ", a move the line has played.";
  if (b.classList.contains("hid")) t = "A hidden move";
  b.title = t;
  b.setAttribute("aria-label", t);
}
function showPage(p){
  const P = D.pages[p];
  S.page = p;
  const img = $("pageimg");
  showPicture(p);
  img.alt = cap(pageName(p)) + " of the book";
  $("pagebox").style.aspectRatio = P.w + " / " + P.h;
  const ov = $("ov");
  ov.innerHTML = "";
  for (const d of P.diagrams) {
    const b = document.createElement("button");
    b.className = "diag" + (S.diagram === d.id ? " current" : "");
    b.dataset.diagram = d.id;
    const r = d.rect;
    b.style.left = pct(r[0], P.w); b.style.top = pct(r[1], P.h);
    b.style.width = pct(r[2] - r[0], P.w); b.style.height = pct(r[3] - r[1], P.h);
    ov.appendChild(b);
  }
  P.marks.forEach((m, i) => {
    const b = document.createElement("button");
    b.className = "mark st-" + m.status;
    const x = m.bbox;
    const pad = 1.0;
    b.style.left = pct(x[0] - pad, P.w); b.style.top = pct(x[1] - pad, P.h);
    b.style.width = pct(x[2] - x[0] + 2 * pad, P.w); b.style.height = pct(x[3] - x[1] + 2 * pad, P.h);
    if (m.node) b.dataset.node = m.node;
    if (m.seq) b.dataset.seq = m.seq;
    b.dataset.mark = i;
    if ((m.node && hidden(m.node)) || (m.seq && pzHiddenSeq(m.seq))) b.classList.add("hid");
    markTitle(b, m);
    ov.appendChild(b);
  });
  pageEyes();
  closeSymMenu();
  bmNote("");
  bookmarkState();
  $("pagenum").value = label(p);
  $("pagenum").title = "PDF page " + p + " of " + D.pageCount;
  $("pagetotal").textContent = "of " + LAST;
  $("prevpage").disabled = p <= 1;
  $("nextpage").disabled = p >= D.pageCount;
  $("edgeprev").disabled = p <= 1;
  $("edgenext").disabled = p >= D.pageCount;
  wantPictures(p);
  dropFar();
  pageState();
  renderChips();
  highlightMark(false);
  hideRefresh();
  if (S.diagram && !P.diagrams.some(d => d.id === S.diagram)) closeDiagram();
  setState();
}
function pageState(){
  // the page's place in the selection: the box under the page, the notes above it and the
  // dashed outline of each diagram that the selection leaves out
  const p = S.page, P = D.pages[p], on = SEL.pageOn(p);
  $("usepage").checked = on;
  $("offpage").textContent = !P.selected ?
    "The program left this page out when it read the book, so it shows no moves here." +
    (on ? " You have ticked it again, and the next run reads it." : "") :
    (on ? "" : "You have left this page out. The next run skips it.");
  $("offpage").classList.toggle("on", !on || !P.selected);
  const off = [];
  for (const d of P.diagrams) {
    const dOn = SEL.diagOn(d.id);
    const b = document.querySelector(".diag[data-diagram='" + d.id + "']");
    if (b) {
      b.classList.toggle("excluded", !dOn);
      b.title = diagramName(d, p) + (dOn ? "" : ", left out of the selection");
      b.setAttribute("aria-label", b.title);
    }
    if (!dOn) off.push(d);
  }
  let note = "";
  if (on && off.length) {
    const named = off.filter(d => d.label);
    if (off.length === 1)
      note = (named.length ? "Diagram " + off[0].label : "The picture in the dashed outline") +
        " is left out of the selection.";
    else if (named.length === off.length)
      note = "Diagrams " + named.slice(0, -1).map(d => d.label).join(", ") + " and " +
        named[named.length - 1].label + " are left out of the selection.";
    else note = "The pictures in dashed outlines are left out of the selection.";
  }
  $("diagnote").textContent = note;
}

/* ---------------------------------------------------------------- bookmarks */
// The icons say whether this page holds a bookmark, and the ribbon shows on
// a bookmarked page only.
function bookmarkState(){
  const b = MARKS.get(S.page);
  for (const id of ["bmbtn", "mbm"]) {
    const el = $(id);
    if (!el) continue;
    el.setAttribute("aria-pressed", String(!!b));
    el.setAttribute("aria-label", b ? "Bookmarked page: a tap removes the bookmark" : "Bookmark this page");
    el.title = b ? "This page holds a bookmark. A tap removes it." : "Bookmark: a tap marks this page and the chosen move.";
  }
  const r = $("ribbon");
  r.hidden = !b;
  if (b) placeRibbon();
}
// The ribbon hangs in the right margin of the page where the margin has room
// for it beside the moves and diagrams printed near the top, and at the
// page's right edge otherwise, so that it covers no move box.
function placeRibbon(){
  const P = D.pages[S.page];
  const w = 0.045 * P.w, pad = 0.01 * P.w, h = w * 3.2;
  let right = 0;
  for (const d of P.diagrams) if (d.rect[1] < h + pad) right = Math.max(right, d.rect[2]);
  for (const m of P.marks) if (m.bbox[1] < h + pad) right = Math.max(right, m.bbox[2]);
  let x = P.w - w - 2 * pad;
  if (right > x - pad) x = right + pad + w <= P.w ? right + pad : P.w - w;
  $("ribbon").style.left = pct(x, P.w);
}
let bmTimer = 0, bmUndo = null;
// one quiet line over the page's corner: "Bookmark removed. Undo", for a few seconds
function bmNote(text, undo){
  const el = $("bmnote");
  clearTimeout(bmTimer);
  el.textContent = text;
  if (!undo) return;
  const u = document.createElement("button");
  u.type = "button"; u.className = "tb"; u.id = "bmundo"; u.textContent = "Undo";
  u.addEventListener("click", () => {
    if (bmUndo) { MARKS.set(bmUndo); bmUndo = null; }
    bmNote(""); bookmarkState();
    say("The bookmark is back on " + pageName(S.page) + ".");
  });
  el.appendChild(u);
  bmTimer = setTimeout(() => bmNote(""), 8000);
}
function setBookmark(){
  // the chosen move and its box go with the bookmark when it is printed on this page (a move
  // chosen on the page before stays chosen while the pages turn)
  const box = litBox();
  const b = {page: S.page, node: box ? box.node : null, key: box ? box.key : null, chapter: D.chapter.file, at: Date.now()};
  const node = b.node;
  MARKS.set(b);
  bmNote("");
  bookmarkState();
  say("Bookmark set on " + pageName(S.page) + (node ? ", at " + moveText(node, true) : "") + ".");
}
function removeBookmark(){
  const b = MARKS.get(S.page);
  if (!b) return;
  MARKS.remove(S.page);
  bmUndo = b;
  bookmarkState();
  bmNote("Bookmark removed.", true);
  say("");
}
function toggleBookmark(){ if (MARKS.get(S.page)) removeBookmark(); else setBookmark(); }

function linesHere(){
  return D.lineOrder.filter(id => { const L = D.lines[id]; return L.page <= S.page && S.page <= L.end_page; });
}
function renderChips(){
  const box = $("chips");
  const ids = linesHere();
  box.innerHTML = "";
  if (!ids.length) {
    box.innerHTML = "<span class=none>" + (D.reading === "pages" ? "The program has not read the moves of this chapter yet." :
      D.lineOrder.length ? "The program found no line on this page." :
      "The program found no line in this chapter.") + "</span>";
    return;
  }
  for (const id of ids) {
    const b = document.createElement("button");
    b.className = "tl" + (S.line === id ? " on" : "");
    b.dataset.line = id;
    const L = D.lines[id];
    b.textContent = title(L.title) + (L.page < S.page ? ", from " + pageName(L.page) : "");
    if (S.line === id) b.setAttribute("aria-current", "true");
    box.appendChild(b);
  }
}

// One box at most is lit: the reader's box, or else the current move's box on this page nearest the
// last box lit, never the other boxes of the same move.
function highlightMark(scroll){
  for (const el of document.querySelectorAll(".mark.current")) el.classList.remove("current");
  const b = litBox();
  const el = b ? document.querySelector("#ov .mark[data-mark='" + b.i + "']") : null;
  if (!el) return;
  el.classList.add("current");
  if (scroll) revealMark(el);
}
// Hide next moves: the moves of the move list and the boxes of the page that are hidden (hidden())
// are covered, the others show; only what changed is drawn again
function hideRefresh(){
  let changed = false, focused = null;
  for (const el of $("tree").querySelectorAll(".mv[data-node]")) {
    const id = el.dataset.node;
    if (!D.nodes[id] || el.classList.contains("hid") === hidden(id)) continue;
    if (el === document.activeElement) focused = id;
    // (a hidden move keeps whether it shows its number, for when it shows again)
    el.outerHTML = mvHtml(id, el.dataset.need === "1" || !!el.querySelector(".mn"));
    changed = true;
  }
  if (changed) markTreeCurrent(false);
  // (the button that had the focus is drawn again: its new one takes it, so that the reader keeps
  // their place in the move list)
  if (focused) {
    const el = $("tree").querySelector(".mv[data-node='" + focused + "']");
    if (el) el.focus({preventScroll: true});
  }
  const P = S.page ? D.pages[S.page] : null;
  if (!P) return;
  for (const el of $("ov").querySelectorAll(".mark[data-node],.mark[data-seq]")) {
    const hid = el.dataset.node ? hidden(el.dataset.node) : pzHiddenSeq(el.dataset.seq);
    if (el.classList.contains("hid") === hid) continue;
    el.classList.toggle("hid", hid);
    markTitle(el, P.marks[parseInt(el.dataset.mark, 10)]);
    const eye = $("ov").querySelector(".eye[data-eye='" + el.dataset.mark + "']");
    if (eye) eye.classList.toggle("hid", hid);
  }
}

// Keep the current move in the part of the screen that is free: above the
// board that stays at the foot of the window on a phone (and above the bar
// and an open editor), and inside the enlarged page when it scrolls
// sideways. The page moves only when the move leaves the middle of that
// space, so stepping through a line does not make it jump.
function revealMark(el){
  const bar = $("mbar");
  const barH = bar && getComputedStyle(bar).display !== "none" ? bar.offsetHeight : 0;
  if (!barH) { el.scrollIntoView({block: "nearest", inline: "nearest"}); return; }
  const r = el.getBoundingClientRect();
  let free = window.innerHeight - barH - bottomCover();
  if (SMALL.matches && !bottomCover()) {
    const b = $("boardblock").getBoundingClientRect();
    const stuck = document.body.classList.contains("stickboard") && b.bottom >= free - 2;
    // the board in its own place below the page is in view: stepping through the
    // moves keeps the reader at the board and the move list
    if (!stuck && b.top < free) return;
    if (stuck) free = b.top;
  }
  const cy = r.top + r.height / 2;
  if (cy < free * 0.2 || cy > free * 0.8) {
    // above an open editor the space is small: the page moves at once
    window.scrollBy({top: cy - free * 0.45, behavior: bottomCover() ? "auto" : "smooth"});
  }
  // (only an enlarged page scrolls sideways: the fitted page never does)
  const ps = $("pagescroll");
  if (ps && ps.classList.contains("zoom") && ps.scrollWidth > ps.clientWidth) {
    const p = ps.getBoundingClientRect();
    const cx = r.left + r.width / 2;
    if (cx < p.left + p.width * 0.2 || cx > p.right - p.width * 0.2) {
      ps.scrollBy({left: cx - (p.left + p.width / 2), behavior: "smooth"});
    }
  }
}

/* ---------------------------------------------------------------- board */
const SQ = 45, M = 14, TOP = 1, BW = M + 8 * SQ + 1;
const EMPTY = "8/8/8/8/8/8/8/8 w - - 0 1";
function boardSvg(fen, flip, uci, doubt){
  const rows = fen.split(" ")[0].split("/");
  const W = BW, H = TOP + 8 * SQ + M;
  let s = "<svg class='board' xmlns='http://www.w3.org/2000/svg' xmlns:xlink='http://www.w3.org/1999/xlink' " +
    "viewBox='0 0 " + W + " " + H + "' role='img' aria-label='Chess board: " + esc(fen) + "'" +
    (flip ? " data-flip='1'" : "") + ">";
  const hl = [];
  for (let i = 0; i < 8; i++) {
    for (let f = 0; f < 8; f++) {
      const rank = 7 - i;
      const x = M + (flip ? 7 - f : f) * SQ, y = TOP + (flip ? 7 - i : i) * SQ;
      const name = "abcdefgh"[f] + (rank + 1);
      const light = (f + rank) % 2 === 1;
      s += "<rect class='" + (light ? "sl" : "sd") + "' x='" + x + "' y='" + y + "' width='" + SQ +
        "' height='" + SQ + "'/>";
      if (uci && uci.length >= 4 && (uci.slice(0, 2) === name || uci.slice(2, 4) === name)) hl.push([x, y]);
    }
  }
  s += "<rect class='bo' x='" + (M - 0.5) + "' y='" + (TOP - 0.5) + "' width='" + (8 * SQ + 1) +
    "' height='" + (8 * SQ + 1) + "' vector-effect='non-scaling-stroke'/>";
  const names = {p:"pawn", n:"knight", b:"bishop", r:"rook", q:"queen", k:"king"};
  rows.forEach((row, i) => {
    let f = 0;
    for (const ch of row) {
      if (/\d/.test(ch)) { f += parseInt(ch, 10); continue; }
      const color = ch === ch.toUpperCase() ? "white" : "black";
      const x = M + (flip ? 7 - f : f) * SQ, y = TOP + (flip ? 7 - i : i) * SQ;
      s += "<use href='#" + color + "-" + names[ch.toLowerCase()] + "' xlink:href='#" + color + "-" +
        names[ch.toLowerCase()] + "' data-at='" + "abcdefgh"[f] + (8 - i) + "' transform='translate(" + x + "," +
        y + ")'/>";
      f += 1;
    }
  });
  // squares the board reading is unsure of: a dashed outline inside the square
  for (const sq of (doubt || [])) {
    const f = "abcdefgh".indexOf(sq[0]), rank = parseInt(sq[1], 10) - 1;
    if (f < 0 || !(rank >= 0 && rank < 8)) continue;
    const x = M + (flip ? 7 - f : f) * SQ, y = TOP + (flip ? rank : 7 - rank) * SQ;
    s += "<rect class='dq' x='" + (x + 2.5) + "' y='" + (y + 2.5) + "' width='" + (SQ - 5) + "' height='" +
      (SQ - 5) + "'/>";
  }
  // the last move: an outline inside each of its two squares, like the current move on the page
  for (const [x, y] of hl)
    s += "<rect class='lm' x='" + (x + 1.5) + "' y='" + (y + 1.5) + "' width='" + (SQ - 3) + "' height='" +
      (SQ - 3) + "'/>";
  for (let k = 0; k < 8; k++) {
    const file = "abcdefgh"[flip ? 7 - k : k];
    const rank = flip ? k + 1 : 8 - k;
    s += "<text class='co' font-size='11' x='" + (M + k * SQ + SQ / 2) + "' y='" + (H - 2.5) +
      "' text-anchor='middle'>" + file + "</text>";
    s += "<text class='co' font-size='11' x='" + (M / 2 - 0.5) + "' y='" + (TOP + k * SQ + SQ / 2 + 3.5) +
      "' text-anchor='middle'>" + rank + "</text>";
  }
  return s + "</svg>";
}
// the move the thread offers (a Play button), drawn as an arrow from its square to its target
function offerArrow(svg, uci, flip){
  if (!uci || uci.length < 4) return svg;
  const mid = (sq) => {
    const f = "abcdefgh".indexOf(sq[0]), r = 8 - parseInt(sq[1], 10);
    return [M + (flip ? 7 - f : f) * SQ + SQ / 2, TOP + (flip ? 7 - r : r) * SQ + SQ / 2];
  };
  const [x1, y1] = mid(uci.slice(0, 2)), [x2, y2] = mid(uci.slice(2, 4));
  const dx = x2 - x1, dy = y2 - y1, len = Math.hypot(dx, dy);
  if (!len) return svg;
  const ux = dx / len, uy = dy / len, head = 12, back = 9, ex = x2 - ux * head, ey = y2 - uy * head;
  const a = "<line class='thoff' pointer-events='none' x1='" + (x1 + ux * 10) + "' y1='" + (y1 + uy * 10) + "' x2='" + ex +
    "' y2='" + ey + "'/><polygon class='thoffh' pointer-events='none' points='" +
    [x2, y2, ex - uy * back * 0.7, ey + ux * back * 0.7, ex + uy * back * 0.7, ey - ux * back * 0.7].join(",") + "'/>";
  return svg.replace(/<\/svg>$/, a + "</svg>");
}
function sizeCoords(root){
  // the coordinates come out at 10px on screen, whatever the size of the board
  for (const svg of (root || document).querySelectorAll("svg.board")) {
    const w = svg.getBoundingClientRect().width;
    if (!w) continue;
    const size = (10 * BW / w).toFixed(2);
    for (const t of svg.querySelectorAll(".co")) t.setAttribute("font-size", size);
  }
}
function diagramInfo(id){
  for (const p in D.pages) for (const d of D.pages[p].diagrams) if (d.id === id) return [parseInt(p, 10), d];
  return [null, null];
}
function cropInto(canvas, id){
  if (!canvas) return false;
  const [p, d] = diagramInfo(id);
  if (!d) return false;
  const P = D.pages[p];
  const im = pageImage(p);
  if (!im) {
    // the picture of the page has not come yet: the crop is drawn when it comes
    (waitCrop[p] = waitCrop[p] || []).push(() => cropInto(canvas, id));
    return true;
  }
  const draw = () => {
    const k = im.naturalWidth / P.w;
    const r = d.rect;
    const sw = (r[2] - r[0]) * k, sh = (r[3] - r[1]) * k;
    canvas.width = Math.round(sw); canvas.height = Math.round(sh);
    canvas.getContext("2d").drawImage(im, r[0] * k, r[1] * k, sw, sh, 0, 0, sw, sh);
  };
  if (im.complete && im.naturalWidth) draw(); else im.addEventListener("load", draw, {once: true});
  return true;
}
const PIC = "<canvas class='pic scan' aria-label='Diagram picture from the book'></canvas>";
function diagramLabel(id){
  const [p, d] = diagramInfo(id);
  if (!d) return "a diagram";
  return d.label ? "Diagram " + d.label : "the unnumbered diagram on " + pageName(p);
}
function boardFor(){
  // [kind, html or diagram id, note]
  // a move asked for on the board (the thread): its position, with the move offered drawn on it
  if (TH.on && TH.fen) return ["svg", offerArrow(boardSvg(TH.fen, S.flip, TH.uci), TH.offer, S.flip), ""];
  // a puzzle open: its position, and the answer played on it so far
  if (PZ.id) return PZ.fen ? ["svg", boardSvg(PZ.fen, S.flip, PZ.uci), pzBoardNote()] : ["crop", PZ.id, pzBoardNote()];
  if (S.preview) return ["svg", boardSvg(S.preview.fen, S.flip, S.preview.uci), S.preview.note];
  const n = S.node ? D.nodes[S.node] : null;
  const fen = n ? nodeFen(S.node) : null;
  if (fen) return ["svg", boardSvg(fen, S.flip, n.uci), ""];
  const known = n ? beforeGap(S.node) : null;
  if (known) return ["svg", boardSvg(nodeFen(known), S.flip, D.nodes[known].uci), gapBoardNote(S.node, known)];
  const L = S.line ? D.lines[S.line] : null;
  if (n && n.reason) return ["empty", null, n.reason];
  if (L && L.diagram) return ["crop", L.diagram, "This line starts from " + diagramLabel(L.diagram) +
    ". Board reading (Stage 3) could not read that diagram, so the picture from the book stands in for the board."];
  // a line chosen but no move yet: the line's starting position
  if (!n && L && nodeFen(L.root)) return ["svg", boardSvg(nodeFen(L.root), S.flip, null), ""];
  return ["empty", null, "The board shows a position once you choose a move on the page."];
}
function beforeGap(id){
  // the last move with a known position before a gap in the text that move id is or follows
  const n = D.nodes[id];
  if (!n || n.fen || n.parent == null || !gapKeyOf(id)) return null;
  let cur = n.parent;
  while (cur != null && !D.nodes[cur].fen) cur = D.nodes[cur].parent;
  return cur;
}
function gapBoardNote(id, known){
  const n = D.nodes[id];
  const at = D.nodes[known].parent != null ? ", after " + moveText(known, true) : ", at the start of the line";
  return (n.gap ? "The book's text lacks this move." : "The position here is unknown, because the book's text " +
    "lacks a move before it.") + " The board shows the position before the gap" + at + ".";
}
// The board of the reader's own line from a diagram is turned as the book prints the diagram (the
// panel's board is); the reader's own setting comes back when they leave the line. (A turn of the
// board with the button while in the line holds until then.)
function ownFlip(){
  const L = S.line ? D.lines[S.line] : null, own = L && L.own ? L.id : null;
  if (own === S.flipLine) return;
  if (own) {
    if (S.flipLine == null) S.flipBack = S.flip;
    const [, d] = diagramInfo(L.diagram);
    S.flip = !!(d && d.reading && d.reading.flipped);
  } else S.flip = S.flipBack;
  S.flipLine = own;
}
function renderBoard(){
  ownFlip();
  const [kind, x, note] = boardFor();
  const box = $("board");
  if (kind === "svg") box.innerHTML = x;
  else if (kind === "crop") { box.innerHTML = PIC; cropInto(box.querySelector("canvas"), x); }
  else box.innerHTML = boardSvg(EMPTY, S.flip, null);
  sizeCoords(box);
  $("boardnote").textContent = note;
  renderMini();
  evShown();
}
function placeBoard(){
  // on a phone the board follows the page picture, so that it can stay at the foot of the
  // window while the page scrolls by (CSS sticky needs a parent that spans the page), and the
  // line and its moves follow the board, with the page's foot (the lines on the page, the
  // chapters) after them; on a wider screen the board heads the panel
  const blk = $("boardblock"), ps = $("pagescroll"), panel = $("panel");
  const foot = document.querySelector(".pagefoot"), col = document.querySelector(".pagecol");
  if (SMALL.matches) {
    if (blk.previousElementSibling !== ps) ps.after(blk);
    if (foot.parentElement !== panel) panel.append(foot);
  } else {
    if (panel.firstElementChild !== blk) panel.prepend(blk);
    if (foot.parentElement !== col) col.append(foot);
  }
  placeSide();
}
function placeSide(){
  // a tablet held upright: the analysis, the line's title and its moves beside the board; elsewhere
  // back in the panel, in their own order (the analysis before the settings, the line and its
  // moves before the comment)
  const blk = $("boardblock"), tree = $("tree").parentElement;
  let side = $("side");
  if (TABLET.matches) {
    if (!side) {
      side = document.createElement("div");
      side.id = "side";
      side.innerHTML = "<div class=sidein></div>";
      blk.append(side);
    }
    const inner = side.firstElementChild;
    for (const el of [$("evalsec"), $("lsec"), tree]) if (el.parentElement !== inner) inner.append(el);
  } else if (side) {
    $("evset").before($("evalsec"));
    $("infosec").before($("lsec"));
    $("infosec").before(tree);
    side.remove();
  }
}
function toMoves(){
  // "Moves" on a phone: the board in its place below the page, with the line's moves under it
  const ps = $("pagescroll");
  window.scrollTo({top: Math.max(0, ps.getBoundingClientRect().bottom + window.scrollY + 16), behavior: "auto"});
}
function renderMini(){
  // on a phone the board below the page stays at the foot of the window, above the bar, while
  // "Board" is on; while a correction is open a smaller board sits in the bar instead, beside
  // its controls, so that the editor above the bar and the page above it both keep their room
  const mini = $("mini"), bar = $("mbar");
  let [kind, x] = boardFor();
  if (S.diagram && !S.node) { kind = "crop"; x = S.diagram; }
  // (while a section of the page is drawn, the board keeps off the page as it does for an editor)
  const editing = !!(RV.edit && document.getElementById("fix") && !$("fix").hidden) || RG.draw;
  const want = S.mini === null ? !!(S.node || S.diagram || PZ.id || editing) : S.mini;
  $("mboard").setAttribute("aria-pressed", String(want));
  // while the thread asks for a move, the move is made on the full board: it stands at the foot of the
  // window under the sheet, and the small board is not shown (one board, with squares a finger fits)
  const thread = SMALL.matches && editing && RV.edit && RV.edit.kind === "thread" && kind === "svg";
  document.body.classList.toggle("threadboard", !!thread);
  document.body.classList.toggle("stickboard", SMALL.matches && want && kind !== "empty" && !editing);
  const show = SMALL.matches && want && kind !== "empty" && editing && !thread && !(RV.edit && RV.edit.kind === "diagram");
  mini.classList.toggle("on", show);
  bar.classList.toggle("withboard", show);
  const box = $("minibox");
  if (!show) box.innerHTML = "";
  else if (kind === "svg") box.innerHTML = x;
  else { box.innerHTML = PIC; cropInto(box.querySelector("canvas"), x); }
  barHeight();
  paintBoards();
}
function barHeight(){
  // the board stays just above the bar: its height, for the sticky board's place
  // (to the fraction of a pixel, less one pixel under the bar's edge, so that no line of the
  // page shows between them)
  const h = $("mbar").getBoundingClientRect().height;
  if (h) document.documentElement.style.setProperty("--barh", (h - 1) + "px");
}

let overPage = false;       // the pointer is over the page: the left and right arrows turn it
function fitPage(){
  // the fitted page's height fits the window (wide layout): its shape, and where its top is
  const img = $("pageimg"), ps = $("pagescroll"), root = document.documentElement.style;
  if (img.naturalWidth && img.naturalHeight)
    root.setProperty("--pageratio", (img.naturalWidth / img.naturalHeight).toFixed(4));
  if (ps) root.setProperty("--pagetop", Math.max(0, ps.getBoundingClientRect().top + window.scrollY) + "px");
}

/* ---------------------------------------------------------------- moves */
function cont(id){
  // the move that continues the line from this node in the move list (main moves follow main moves)
  const n = D.nodes[id];
  if (!n) return null;
  if (n.main) { for (const c of n.children) if (D.nodes[c].main) return c; return null; }
  return n.children.length ? n.children[0] : null;
}
function nextMove(id){
  // the move the right arrow goes to: the continuation, or else the first variation
  const c = cont(id);
  if (c) return c;
  const n = D.nodes[id];
  return n && n.children.length ? n.children[0] : null;
}
function siblings(id){
  const n = D.nodes[id];
  return n && n.parent != null ? D.nodes[n.parent].children : [id];
}

/* ---------------------------------------------------------------- the reader's place */
// A move may be printed more than once: a note that repeats the line before it branches off
// prints its moves again, and "Bf1–b5" names a move the line has played (a reference). The
// reader's place is one box (S.at), and the arrows follow the boxes in reading order, so that they
// stay in the sentence being read; they turn the page only the way they go.
let OCC = {};   // move -> its boxes in reading order
let ORD = [];   // every box that carries a move, the references left out, in reading order
let BOX = {};   // box key -> box
let SPOT = {};  // "page:index" -> box
// a box: {page, i: its index among the page's marks, key, node, ref, pos: its place in reading order}
function boxKey(m, p, i){ return m.key || (m.local ? "rg:" + m.node : p + ":#" + i); }
function indexBoxes(){
  OCC = {}; ORD = []; BOX = {}; SPOT = {};
  // the marks of a page are in reading order already, two columns included
  for (const p of Object.keys(D.pages).map(Number).sort((a, b) => a - b))
    D.pages[p].marks.forEach((m, i) => {
      if (!m.node || !D.nodes[m.node]) return;
      const b = {page: p, i, key: boxKey(m, p, i), node: m.node, ref: !!m.ref, pos: p * 1e5 + i};
      if (BOX[b.key]) return;
      BOX[b.key] = b; SPOT[p + ":" + i] = b;
      (OCC[m.node] = OCC[m.node] || []).push(b);
      if (!b.ref) ORD.push(b);
    });
}
// the box a place names, while this reading holds it on that page
function boxAt(at){ const b = at && BOX[at.key]; return b && b.page === at.page ? b : null; }
function placeOf(b){ return b ? {page: b.page, key: b.key} : null; }
// the box of a button on the page shown
function markBox(el){ return el && el.dataset.mark != null ? SPOT[S.page + ":" + el.dataset.mark] || null : null; }
function boxesOn(id, p){ return (OCC[id] || []).filter(b => b.page === p); }
// the box nearest to box a in reading order (the first one when there is no a)
function nearest(boxes, a){
  if (!a) return boxes[0] || null;
  let best = null;
  for (const b of boxes) if (!best || Math.abs(b.pos - a.pos) < Math.abs(best.pos - a.pos)) best = b;
  return best;
}
// the box next to a in reading order: the first after it (dir 1) or the last before it (dir -1)
function nextBox(a, dir){
  let lo = 0, hi = ORD.length;
  while (lo < hi) { const mid = (lo + hi) >> 1; if (ORD[mid].pos <= a.pos) lo = mid + 1; else hi = mid; }
  if (dir > 0) return ORD[lo] || null;
  let k = lo - 1;
  if (k >= 0 && ORD[k].pos === a.pos) k--;
  return k >= 0 ? ORD[k] : null;
}
// a box that prints its move again (a note's repeat of the line, or a reference)
function repeatBox(b){
  const n = D.nodes[b.node];
  return b.ref || (n.key ? b.key !== n.key : (OCC[b.node] || [])[0] !== b);
}
// node id comes after node from in its line
function descends(id, from){
  for (let c = D.nodes[id] ? D.nodes[id].parent : null; c != null; c = D.nodes[c] ? D.nodes[c].parent : null)
    if (c === from) return true;
  return false;
}
// the reader's place as the steps read it: {node, at: its box, last: the last box lit, page shown, line}
function placeNow(){ return {node: S.node, at: boxAt(S.at), last: boxAt(S.last), page: S.page, line: S.line}; }
// the box lit: the reader's box on the page shown, or else the move's box here nearest the last box
function litOf(P){
  if (!P.node) return null;
  if (P.at && P.at.page === P.page && P.at.node === P.node) return P.at;
  const here = boxesOn(P.node, P.page);
  return here.length ? nearest(here, P.last && P.last.page === P.page ? P.last : null) : null;
}
function litBox(){ return litOf(placeNow()); }
// the key of the box the reader is on, for the address and the app
function atKey(){ const b = litBox(); return b ? b.key : null; }
// Where a step forward goes from box a (or, when the move has no box here, from the anchor: the
// last box lit on this page): the next box in reading order when it holds the next move of the
// sentence; or else the line's next move (want: that move), at its first box after a on this page
// or the next, else at its box on this page, else at its next box after a on a later page.
// {node, box}; box null: the board steps, the page stays and nothing is lit.
function forwardFrom(P, a, anchor, want){
  const X = P.node, n = D.nodes[X];
  if (a) {
    const b = nextBox(a, 1);
    if (b && D.nodes[b.node].parent === X &&
        (want ? b.node === want : b.node === nextMove(X) || repeatBox(a) || !n.main)) return {node: b.node, box: b};
  }
  const Y = want || nextMove(X);
  if (!Y) return null;
  const from = a || anchor, occ = OCC[Y] || [];
  let box = from ? occ.find(o => o.pos > from.pos && o.page <= from.page + 1) || null : null;
  if (!box) box = nearest(boxesOn(Y, P.page), from);
  if (!box && from) box = occ.find(o => o.pos > from.pos) || null;
  return {node: Y, box};
}
// A step back: the box before a in reading order when it holds the move before; or else that
// move's nearest box before a on this page or the one before, else its box on this page, else its
// last box on an earlier page; none for the start position.
function backFrom(P, a, anchor){
  const X = P.node, par = D.nodes[X].parent;
  if (par == null || !D.nodes[par]) return null;
  if (a) { const b = nextBox(a, -1); if (b && b.node === par) return {node: par, box: b}; }
  const from = a || anchor, occ = OCC[par] || [];
  let box = from ? occ.filter(o => o.pos < from.pos && o.page >= from.page - 1).pop() || null : null;
  if (!box) box = nearest(boxesOn(par, P.page), from);
  if (!box && from) box = occ.filter(o => o.pos < from.pos).pop() || null;
  return {node: par, box};
}
// where a step goes (dir 1 forward, -1 back): {node, box} or null
function stepPlace(P, dir, want){
  if (!P.node || !D.nodes[P.node]) return null;
  const a = litOf(P), anchor = !a && P.last && P.last.page === P.page ? P.last : null;
  if (a || anchor) return dir > 0 ? forwardFrom(P, a, anchor, want) : backFrom(P, a, anchor);
  // the reader turned to a page that does not print the move: the arrows go on from this page,
  // forward to the first move of the line here that comes after it (else the line's first move
  // here), back to the last one before it (else the line's last move here)
  if (!want) {
    const here = ORD.filter(b => b.page === P.page && D.nodes[b.node].line === P.line);
    if (here.length) {
      const b = dir > 0 ? here.find(o => descends(o.node, P.node)) || here[0] :
        here.filter(o => descends(P.node, o.node)).pop() || here[here.length - 1];
      return {node: b.node, box: b};
    }
  }
  // no move of the line on this page: the board steps alone (a move made on the board shows at its
  // box on this page, if it has one)
  const id = want || (dir > 0 ? nextMove(P.node) : D.nodes[P.node].parent);
  return id != null && D.nodes[id] ? {node: id, box: want ? boxesOn(want, P.page)[0] || null : null} : null;
}
// the place after a step: what the next step goes from
function stepped(P, t){
  return {node: t.node, at: t.box, last: t.box || P.last, page: t.box ? t.box.page : P.page,
    line: D.nodes[t.node].line};
}
// The box a move chosen by name shows at (the move list, the Review list, the pencil and the
// links to moves): its box on this page, nearest the last box; else, unless here, its nearest box.
function placeFor(id, here){
  const last = boxAt(S.last), ref = last && last.page === S.page ? last : {page: S.page, pos: S.page * 1e5};
  const on = boxesOn(id, S.page);
  if (on.length) return nearest(on, ref);
  return here ? null : nearest(OCC[id] || [], ref);
}
function moveNumber(id, needNumber){
  const n = D.nodes[id];
  return n.number != null && (needNumber || !n.black) ? n.number + (n.black ? "…" : ".") : "";
}
function decoded(n){ return !!(n.san || (n.status === "failed" && n.assumed)); }
function moveBody(id){
  const n = D.nodes[id];
  if (n.san) return n.san;
  if (n.status === "failed" && n.assumed) return n.assumed;
  return n.raw ? shown(n.raw) : "…";
}
function moveBodyHtml(id){
  const n = D.nodes[id];
  return decoded(n) || !n.raw ? esc(moveBody(id)) : shownHtml(n.raw);
}
function moveText(id, needNumber){ return moveNumber(id, needNumber) + moveBody(id); }
function moveHtml(id, needNumber){ return esc(moveNumber(id, needNumber)) + moveBodyHtml(id); }
function mvHtml(id, needNumber){
  const n = D.nodes[id];
  // a hidden move: a blank, its move never written into the page; its number shows, which tells
  // nothing of the move and which covered move it is
  if (hidden(id)) {
    const hn = moveNumber(id, needNumber);
    return "<button class='mv hid' tabindex='-1' data-node='" + id + "'" + (needNumber ? " data-need='1'" : "") +
      " title='A hidden move'>" + (hn ? "<span class=mn>" + esc(hn) + "</span>" : "") + "<span class=san>…</span></button>";
  }
  let tip = n.auto ? (n.corrected === "assumed" ? D.words.inserted : D.words.auto) : n.corrected === "added" ? D.words.added :
    n.corrected ? D.words.corrected : (D.words[n.status] || n.status);
  if (n.status === "failed" && n.assumed) tip += "; the program assumed " + n.assumed;
  if (n.raw && n.status !== "ok") tip += "; the text recognition read “" + shown(n.raw) + "”";
  const num = moveNumber(id, needNumber);
  const cls = "mv" + (decoded(n) ? "" : " raw");
  // the first move of a variation the reader added on the board carries a dot
  const mine = n.corrected === "added" && !(D.nodes[n.parent] && D.nodes[n.parent].corrected === "added");
  return "<button class='" + cls + "' tabindex='-1' data-node='" + id + "' title='" + esc(tip) + "'>" +
    (n.status === "failed" ? "<i class='dot st-failed'></i>" : "") + (mine ? "<i class='dot st-added'></i>" : "") +
    (n.auto ? "<i class='dot st-auto'></i>" : "") +
    (num ? "<span class=mn>" + esc(num) + "</span>" : "") + "<span class=san>" + moveBodyHtml(id) +
    "</span></button>";
}
function renderLine(id, need){
  // the moves that follow node id, each variation on its own indented line; a white move and the
  // black reply that follows it stay together on one line
  let out = "";
  while (id) {
    const c = cont(id);
    const others = D.nodes[id].children.filter(x => x !== c);
    if (!c) { for (const v of others) out += variation(v); break; }
    const r = cont(c);
    if (!others.length && !D.nodes[c].black && r && D.nodes[r].black) {
      out += "<span class=pair>" + mvHtml(c, need) + " " + mvHtml(r, false) + "</span> ";
      need = false;
      for (const v of D.nodes[c].children.filter(x => x !== r)) { out += variation(v); need = true; }
      id = r;
    } else {
      out += mvHtml(c, need) + " ";
      need = false;
      for (const v of others) { out += variation(v); need = true; }
      id = c;
    }
  }
  return out;
}
function variation(v){
  const n = D.nodes[v], r = cont(v);
  if (!n.black && r && D.nodes[r].black) {
    const rOthers = n.children.filter(x => x !== r);
    let out = "<span class=pair>" + mvHtml(v, true) + " " + mvHtml(r, false) + "</span> ";
    for (const w of rOthers) out += variation(w);
    return "<span class=var>" + out + renderLine(r, rOthers.length > 0) + "</span>";
  }
  return "<span class=var>" + mvHtml(v, true) + " " + renderLine(v, false) + "</span>";
}
function lineMeta(L){
  // one sentence: where the line starts, from which position, and how it ends
  let from = "";
  let diag = "";
  if (L.diagram) {
    const [p, d] = diagramInfo(L.diagram);
    diag = d && !d.label && p === L.page ? "the unnumbered diagram" : diagramLabel(L.diagram);
  } else if (L.start_fen && L.start_fen.split(" ")[0] === "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR")
    from = "the initial position";
  else if (L.start_fen) from = "a set position";
  // the diagram's name opens its panel (its reading, Use this diagram, Correct the position)
  let s = (L.own ? "Your line starts" : "The line starts") + (diag ? " from <a href='#' class=dlink data-diagram='" +
    esc(L.diagram) + "'>" + esc(diag) + "</a>" : from ? " from " + esc(from) : "") + " on " + esc(pageName(L.page));
  const parts = [];
  if (L.end_page !== L.page) parts.push("runs to " + esc(pageName(L.end_page)));
  if (L.result) parts.push("ends <span class=n>" + esc(L.result) + "</span>");
  if (parts.length) s += (parts.length > 1 ? ", " + parts[0] + " and " + parts[1] : " and " + parts[0]);
  s += ".";
  if (L.event && L.title.indexOf(L.event) < 0) s = "The book names the event as " + esc(L.event) + ". " + s;
  if (L.start_note) s += " " + esc(L.start_note);
  return s;
}
function renderTree(){
  const L = S.line ? D.lines[S.line] : null;
  const box = $("tree");
  if (!L) {
    // (the panel of a diagram no line reaches: the reader's line from it, to come)
    const free = S.diagram && freeInfo(S.diagram);
    box.innerHTML = "<span class=none>" + (free ? "Your moves from this diagram show here." :
      "No line is chosen. A click on a move on the page chooses its line.") + "</span>";
    $("linetitle").textContent = free ? "Your line from " + diagramLabel(S.diagram) : "No line chosen";
    $("linemeta").innerHTML = "";
    $("lsec").classList.add("generic");
    return;
  }
  const root = D.nodes[L.root];
  const first = root.children.length ? "" : "<span class=none>This line holds no moves.</span>";
  box.innerHTML = "<button class='mv start" + (S.node === L.root ? " cur" : "") + "' tabindex='-1' data-node='" +
    L.root + "' title='Start position'>Start</button>" + renderLine(L.root, true) + first;
  $("linetitle").textContent = title(L.title);
  // a title the program made up ("Page 12") is an explanation, not the book's
  $("lsec").classList.toggle("generic", !L.header);
  $("linemeta").innerHTML = lineMeta(L);
  for (const a of $("linemeta").querySelectorAll(".dlink"))
    a.addEventListener("click", (e) => { e.preventDefault(); showDiagram(a.dataset.diagram, {focus: !e.detail}); });
  hideRefresh();
}
function fitTree(){
  // on wide screens the move list gives way to the comment, but keeps at least three rows, and it
  // is cut at a whole row so that no row shows only in part
  const box = $("tree"), sec = box.parentElement;
  box.style.height = ""; sec.style.minHeight = "";
  if (SMALL.matches) return;
  sec.style.minHeight = (Math.min(3 * ROW, box.scrollHeight) + 24) + "px";
  const h = box.clientHeight;
  if (box.scrollHeight > h + 1) box.style.height = Math.max(ROW, Math.floor(h / ROW) * ROW) + "px";
}
function markTreeCurrent(scroll){
  const box = $("tree");
  for (const el of box.querySelectorAll(".mv.cur")) { el.classList.remove("cur"); el.removeAttribute("aria-current"); }
  for (const el of box.querySelectorAll(".mv[tabindex='0']")) el.tabIndex = -1;
  const el = S.node ? box.querySelector(".mv[data-node='" + S.node + "']") : null;
  const stop = el || box.querySelector(".mv");
  if (stop) stop.tabIndex = 0;  // the move list is one stop for the Tab key; the arrow keys move inside it
  if (!el) return;
  el.classList.add("cur");
  el.setAttribute("aria-current", "true");
  if (!scroll || box.scrollHeight <= box.clientHeight + 1) return;
  // scroll the move list inside its own box, never the window, and stop at a whole row
  const r = el.getBoundingClientRect(), b = box.getBoundingClientRect();
  if (r.top < b.top || r.bottom > b.bottom) {
    const top = r.top - b.top + box.scrollTop;
    box.scrollTop = Math.max(0, Math.floor((top - box.clientHeight / 3) / ROW) * ROW);
  }
}
function layoutPanel(scroll){ fitTree(); markTreeCurrent(scroll); }
function readings(n){
  const all = [n.san || n.assumed].concat(n.alternatives || []).filter(Boolean);
  return all.map(x => "<span class=n>" + esc(x) + "</span>").join(", ");
}
function statusLines(n){
  // the status of a move in words: [dot class, label html, [detail sentences]]
  const out = [];
  const k = 1 + (n.alternatives ? n.alternatives.length : 0);
  let lab = esc(D.words[n.status] || n.status);
  const mine = n.key ? FIX.get("moves", n.key) : null;
  if (mine && FIX.pending("moves", n.key))
    out.push("You corrected this move to <span class=n>" + esc(mine.san) + "</span>. " + esc(applyWords()));
  if (n.corrected === "added")
    return ["added", esc(D.words.added), [n.region ? "You read this move in a section of " + esc(pageName(n.region.page)) +
      " where the program had found no move." : ownOf(n.id) ? "You played this move on the board, in your own line from " +
      esc(diagramLabel(ownOf(n.id))) + "." : "You added this move on the board, in a variation of your own."].concat(out)];
  // a move the program supplied, or the first of the moves it joined, when it read on after a correction
  if (n.auto && (n.corrected === "assumed" || n.corrected === "connected"))
    return n.corrected === "assumed" ? ["guessed", esc(D.words.inserted),
      ["The book's text lacks this move: the program supplied it, from the moves printed after it."].concat(out)] :
      ["auto", esc(D.words.auto), ["The program joined these moves to the line here."].concat(out)];
  if (n.corrected) {
    const why = n.corrected === "move" ? "You gave this move." :
      n.corrected === "placed" ? "You placed this variation here." :
      n.corrected === "connected" ? "You joined these moves to the line here." :
      n.corrected === "split" ? "You started a new line with this move." :
      n.corrected === "filled" ? "You gave this move, which the book's text lacks." :
      "You named its piece symbol “<span class=n>" + shownHtml(n.symbol || "") + "</span>”.";
    return ["corrected", esc(D.words.corrected), (n.raw ? ["The text recognition read “<span class=n>" +
      shownHtml(n.raw) + "</span>”."] : []).concat([why], out)];
  }
  if ((n.status === "guessed" || n.status === "ambiguous") && n.alternatives && n.alternatives.length)
    lab = "Chosen from " + words(k) + (n.status === "ambiguous" ? " equal" : "") + " readings: " + readings(n);
  if (n.raw && n.status !== "ok")
    out.push("The text recognition read “<span class=n>" + shownHtml(n.raw) + "</span>”.");
  if (n.status === "failed" && n.raw)
    out.push(n.assumed ? "The program assumed <span class=n>" + esc(n.assumed) +
      "</span> here so that the line goes on." : "The program could not read this move.");
  if (n.reason) out.push(esc(n.reason));
  if (n.added_stale) out.push(esc(n.added_stale));
  const known = beforeGap(n.id);
  if (known) out.push("The board shows the position before the gap" + (D.nodes[known].parent != null ?
    ", after <span class=n>" + esc(moveText(known, true)) + "</span>" : ", at the start of the line") + ".");
  if (/[\u0000-\u001f]/.test(n.raw || ""))
    out.push("The box " + PLACEHOLDER + " stands for a sign that the text recognition could not name, " +
      "such as a figurine.");
  return [n.status, lab, out];
}
function reading(){ return document.body.classList.contains("reading"); }
function renderInfo(){
  const n = S.node ? D.nodes[S.node] : null;
  const box = $("info");
  let h = "";
  if (n) {
    const L = D.lines[n.line];
    if (n.comment) h += "<p class=comment>" + notation(n.comment) + "</p>";
    if (S.node === L.root || n.parent == null) {
      if (L.diagram && !L.start_fen)
        h += "<div class='status small muted'><p><i class=dot></i>" + esc(D.words.waiting) + "</p></div>";
      // the reader's own line: why moves played there are left out (a position corrected since)
      else if (L.own && L.start_note)
        h += "<div class='status small muted'><p><i class='dot st-failed'></i>" + esc(L.start_note) + "</p></div>";
    } else if (n.status !== "ok" || reading() || n.corrected || n.added_stale) {
      // a move read without doubt needs no word, except while Show reading is on
      const [st, lab, more] = statusLines(n);
      h += "<div class='status small muted'><p><i class='dot st-" + esc(st) + "'></i>" + lab + "</p>" +
        more.map(x => "<p>" + x + "</p>").join("") + "</div>";
      const gk = gapKeyOf(S.node);
      if (gk && !(RV.edit && RV.edit.kind === "gap"))
        h += "<p class='small rtool'><button class=tb id=fixgapbtn>" + esc(n.gap && n.san ? "Change the moves you gave" :
          gapTitle(gk)) + "</button></p>";
      else if (n.key && beforeFen(n) && !(RV.edit && (RV.edit.node === S.node || RV.edit.kind === "thread")))
        h += "<p class='small rtool'><button class=tb id=fixthis>Correct this move</button></p>";
      else if (n.corrected === "added" && !(RV.edit && RV.edit.node === S.node))
        h += "<p class=small><button class=tb id=fixadded>" + (ownOf(S.node) ? "Change your line" :
          "Change your variation") + "</button></p>";
      // the program's own correction (read on after one of the reader's): the reader may remove it
      const own = autoEntry(S.node);
      if (own && !(RV.edit && RV.edit.kind === "thread"))
        h += "<p class='small rtool'><button class=tb id=fixauto>" + esc(autoWords(S.node)) + "</button></p>";
    }
    // the reader's own line from a diagram: a move typed goes on from here, as on the board
    if (L.own && n.fen && !PZ.id) h += typedHtml("ownsan");
  }
  // (a move typed in the field: the field keeps the focus as the reader goes on)
  const typing = document.activeElement && document.activeElement.id === "ownsan";
  box.innerHTML = h;
  $("infosec").hidden = !h;
  if ($("ownsan")) { wireTyped("ownsan", $("board")); if (typing) $("ownsan").focus({preventScroll: true}); }
  if ($("fixthis")) $("fixthis").addEventListener("click", () => openMove(S.node));
  if ($("fixadded")) $("fixadded").addEventListener("click", () => openAdded(S.node));
  if ($("fixgapbtn")) $("fixgapbtn").addEventListener("click", () => openGap(gapKeyOf(S.node)));
  if ($("fixauto")) $("fixauto").addEventListener("click", () => removeAuto(S.node));
}

function openIfFailed(id){
  // in reading mode, a move the program could not read (red in the move list) opens its corrector
  // at once; outside it the correction tools are hidden, and a tap only chooses the move
  const n = D.nodes[id];
  if (reading() && n && n.parent != null && n.status === "failed") openMove(id);
}
// Choose a move. opts.at: the box it shows at (a box, or null for none: the page stays); a step
// and a tap on the page give it. opts.fromPage: its box on this page, or none, and the page stays.
// Otherwise (a move chosen by name) its box on this page, or else its nearest box, whose page shows
// (opts.page: the page to show when it has none). opts.keepWanted: the place the address asked
// for is still awaited.
function selectNode(id, opts){
  opts = opts || {};
  const n = D.nodes[id];
  if (!n) return;
  // (a puzzle's solution, hidden until the reader checks an answer, is not chosen)
  if (pzBlocks(id)) return;
  // (My answers takes the move list's place: a move chosen brings the list back)
  if (!$("pzsec").hidden) setAnswers(false);
  const treeFocus = $("tree").contains(document.activeElement);
  if (S.diagram) closeDiagram();
  if (PZ.id) puzzleClose(true);
  S.preview = null;
  if (RV.edit && !(RV.edit.kind === "move" && RV.edit.node === id) && RV.edit.kind !== "symbol" &&
      RV.edit.kind !== "region" && !(RV.edit.kind === "gap" && gapKeyOf(id) === RV.edit.key) &&
      !(RV.edit.kind === "thread" && TH.self)) closeFix();
  const lineChanged = S.line !== n.line;
  S.node = id; S.line = n.line;
  seedSeen();
  clearTimeout(HM.timer);
  if (!opts.keepWanted) S.wanted = null;   // the reader chose a move: the wanted place is forgotten
  const box = "at" in opts ? opts.at : placeFor(id, !!opts.fromPage);
  S.at = placeOf(box);
  if (box) S.last = S.at;
  const target = box ? box.page : opts.page;
  if (target && target !== S.page && (target in D.pages)) showPage(target);
  if (lineChanged) { renderTree(); renderChips(); }
  renderBoard();
  renderInfo();
  // (the moves reached show before the move list is marked and given the focus: drawn again after,
  // the focused button would be taken away)
  hideRefresh();
  layoutPanel(opts.scrollTree !== false);
  highlightMark(!!opts.scrollPage);
  if (treeFocus) { const el = $("tree").querySelector(".mv.cur"); if (el) el.focus({preventScroll: true}); }
  placeHash();
  setState();
  // the moves of a section being read go with the move chosen
  regionFollow(id);
}
// the address of the place: "#at=PAGE:NODE:KEY", the key of the box lit (encoded)
function placeHash(){
  if (!S.node) return;
  const k = atKey();
  history.replaceState(null, "", "#at=" + S.page + ":" + S.node + (k ? ":" + encodeURIComponent(k) : ""));
}
function firstLineHere(){
  return linesHere()[0] || D.lineOrder[0];
}
// the arrows: the next box of the sentence, the page turned only the way they go
function step(dir){
  S.wanted = null;
  if (PZ.id) { puzzleStep(dir); return; }
  // the panel of a diagram no line reaches: the arrows stay on it (its line is the reader's, to come)
  if (freePanel()) return;
  if (!S.node) {
    const lid = openLine(S.line || firstLineHere());
    if (lid) selectNode(D.lines[lid].root, {at: null, scrollPage: true});
    return;
  }
  const t = stepPlace(placeNow(), dir);
  if (t) selectNode(t.node, {at: t.box, scrollPage: true});
}
// the panel of a diagram no line reaches is open with no line of the reader's own yet: what to do
// instead of a step (true), said on the page
function freePanel(){
  const f = S.diagram && !S.line ? freeInfo(S.diagram) : null;
  if (!f) return false;
  say(f.impossible || !f.pos ? freeLead(f, diagramInfo(S.diagram)[1], reading()) : !f.turn ?
    "Choose the side to move first: White to move or Black to move." : "Make a move on the board to play from this position.");
  return true;
}
// a move made on the board that the line holds: the step the right arrow makes, to that move
function stepTo(id){
  const t = D.nodes[id] && D.nodes[id].parent === S.node ? stepPlace(placeNow(), 1, id) : null;
  selectNode(id, t ? {at: t.box, scrollPage: true} : {fromPage: true, scrollPage: true});
}
// up and down: the move's other variations, at the box nearest this one (a page away at most)
function sideStep(dir){
  S.wanted = null;
  if (!S.node || PZ.id) return;
  const sib = siblings(S.node);
  let j = sib.indexOf(S.node) + dir;
  // (a hidden variation is skipped: Hide next moves)
  while (j >= 0 && j < sib.length && hidden(sib[j])) j += dir;
  if (j < 0 || j >= sib.length) return;
  const id = sib[j], P = placeNow(), from = litOf(P) || (P.last && P.last.page === S.page ? P.last : null);
  let box = nearest(boxesOn(id, S.page), from);
  if (!box) box = nearest((OCC[id] || []).filter(b => Math.abs(b.page - S.page) === 1), from || {pos: S.page * 1e5});
  selectNode(id, {at: box, scrollPage: true});
}
// Home: the start position, on this page; End: the forward steps to the end of the line, or to the
// last move shown while Hide next moves is on
function toEnd(dir){
  S.wanted = null;
  if (PZ.id) { if (dir < 0) puzzleRestart(); return; }
  if (freePanel()) return;
  if (!S.line) S.line = firstLineHere();
  S.line = openLine(S.line);
  if (!S.line) return;
  const root = D.lines[S.line].root;
  if (dir < 0) { selectNode(root, {at: null, scrollPage: true}); return; }
  let P = placeNow();
  if (!P.node) P = {node: root, at: null, last: P.last, page: S.page, line: S.line};
  for (let k = 0; k < 5000; k++) {
    const t = stepPlace(P, 1);
    if (!t || hidden(t.node)) break;
    P = stepped(P, t);
  }
  S.last = placeOf(P.last);
  selectNode(P.node, {at: P.at, scrollPage: true});
}
// the line lid, or, when puzzle mode covers it (a puzzle's solution), the first line here it does not
function openLine(lid){
  if (!lid || !D.lines[lid] || !pzHiddenRoot(D.lines[lid].root)) return lid;
  return linesHere().find(l => D.lines[l] && !pzHiddenRoot(D.lines[l].root)) || lid;
}
// a click on a hidden move: the position before it (a line's first move: the start position)
function hiddenClick(id){
  if (pzHidden(id)) { puzzleHiddenClick(D.solNodes[id]); return; }
  selectNode(D.nodes[id].parent, {at: null, scrollPage: true});
  // (the pointer is still over the page, where the arrow keys turn it: the next one steps the moves,
  // as the message says, until the pointer comes back to the page)
  overPage = false;
  say("This move is hidden. Find it on the board, or use the Next move arrow under the board (or the right arrow key) to see the book's move.");
}
function governing(){
  // a line that began on an earlier page and goes on here: [line, its last move before this page]
  for (const id of linesHere()) {
    const L = D.lines[id];
    if (L.page >= S.page) continue;
    let last = null, nid = L.root;
    for (;;) {
      const c = cont(nid);
      if (!c) break;
      const pg = D.nodes[c].page;
      if (pg && pg >= S.page) break;
      nid = c;
      if (pg) last = c;
    }
    if (last) return [id, last];
  }
  return null;
}
function defaultView(){
  // no move chosen: the line that goes on from an earlier page, at the position at the top of the
  // page, or else the first line on the page, at its starting position
  const g = governing();
  if (g) {
    selectNode(g[1], {fromPage: true, keepWanted: true});
    // an explanation, so it shows only while "Show reading" is on
    if (reading()) say("The line “" + title(D.lines[g[0]].title) + "” begins on " + pageName(D.lines[g[0]].page) +
      " and goes on here. The board shows its position at the top of this page.");
    return;
  }
  S.node = null; S.at = null;
  S.line = linesHere()[0] || null;
  renderChips(); renderTree(); renderBoard(); renderInfo(); layoutPanel(false); highlightMark(false);
  setState();
}

/* ---------------------------------------------------------------- diagrams */
// A tap on a diagram on the page: when reading, the line the book starts from it, at its starting
// position (the arrows then step through the line), or the move it shows the position after, or
// else the reader's own line from it, at its start; in reading mode, and for a diagram no line
// reaches, the diagram's own panel (its reading, a board to play from, Use this diagram, Correct
// the position).
function openDiagram(id, opts){
  // puzzle mode: a puzzle's diagram opens the puzzle, and the line of its solution stays hidden
  if (PZ.on && PZ.items[id] && PZ.items[id].here) { puzzleOpen(id); return; }
  const [, d] = diagramInfo(id);
  if (d && !reading()) {
    const ls = (d.lines || []).filter(l => D.lines[l]);
    const lid = ls.find(l => !D.lines[l].own);
    if (lid) { selectNode(D.lines[lid].root, {fromPage: true}); return; }
    if (d.after_node && D.nodes[d.after_node]) { selectNode(d.after_node, {fromPage: true}); return; }
    const own = ls.find(l => D.lines[l].own);
    if (own) { selectNode(D.lines[own].root, {fromPage: true}); return; }
  }
  showDiagram(id, opts);
}
// The diagram's panel. opts.focus: the panel takes the focus (the reader opened it from the keyboard)
function showDiagram(id, opts){
  const [p, d] = diagramInfo(id);
  if (!d) return;
  if (RV.edit) closeFix();
  if (PZ.id) puzzleClose(true);
  if (!$("pzsec").hidden) setAnswers(false);
  S.diagram = id;
  for (const el of document.querySelectorAll(".diag.current")) el.classList.remove("current");
  const el = document.querySelector(".diag[data-diagram='" + id + "']");
  if (el) el.classList.add("current");
  // the move list shows this diagram's first line (the book's before the reader's own), with no move
  // chosen
  S.node = null; S.at = null;
  const ls = (d.lines || []).filter(l => D.lines[l]);
  S.line = ls.find(l => !D.lines[l].own) || ls[0] || null;
  // a diagram no line starts from or reaches: the reader plays from its position on this board
  const own = S.line && D.lines[S.line].own ? D.lines[S.line] : null, free = own ? null : freeInfo(id);
  // the position read from the picture (or the one the reader gave), drawn as the book draws it (the
  // picture itself is on the page above); the picture only when no position is known. The engine
  // reads the position the board takes moves from.
  const pos = own ? nodeFen(own.root) : free ? (free.fen || free.pos) : d.fen;
  S.dfen = own ? pos : free ? free.fen : d.fen;
  renderTree(); renderChips();
  renderBoard(); renderInfo(); highlightMark(false);
  $("board").innerHTML = "";  // the diagram view takes the board's place
  const box = $("dpanel");
  const R = d.reading || null;
  // (the position the reader set up, for a diagram the reader plays from: the reading no longer counts)
  const given = !!(own || free) && !!(FIX.get("diagrams", id) || d.corrected);
  const doubt = FIX.get("diagrams", id) || d.corrected ? null : R && R.doubtful;
  let h = pos ? "<div class=boardwrap>" + boardSvg(pos, !!(R && R.flipped), null, doubt) + "</div>" : PIC;
  h += "<div class=dhead><h3 tabindex=-1>" + esc((d.label ? "Diagram " + d.label : "Unnumbered diagram") + ", " +
    pageName(p)) + "</h3><button class=tb id=dclose>Close</button></div>";
  if (free) h += freeWords(d, free);
  const lines = [];
  if (given) lines.push("You set up this position.");
  else if (D.notPosition.indexOf(d.kind) >= 0)
    lines.push("The program takes this picture for " + esc(D.kindWords[d.kind]) + ", so no line starts from it.");
  else {
    if (d.kind !== "board" && D.kindWords[d.kind])
      lines.push("The program takes this picture for " + esc(D.kindWords[d.kind]) + ".");
    lines.push(diagramReading(d));
  }
  if (!d.selected) lines.push("The program left this diagram out when it read the book.");
  if (d.after_node && D.nodes[d.after_node])
    lines.push((d.checked ? "The line reaches the position of this diagram after "
                          : "The program places this diagram after ") +
      "<a href='#node=" + esc(d.after_node) + "' data-goto='" +
      esc(d.after_node) + "' class=n>" + moveHtml(d.after_node, true) + "</a>.");
  if (d.corrected && !given) lines.push("You gave this position.");
  // (a diagram the reader plays from takes the position at once: no line of the book waits for it)
  if (!given && FIX.get("diagrams", id) && FIX.pending("diagrams", id))
    lines.push("You have corrected this position. " + esc(applyWords()));
  lines.push("<span id=dpageoff></span>");
  h += "<div class='small muted'>" + lines.map(x => "<p>" + x + "</p>").join("") + "</div>";
  h += "<label class=use><input type=checkbox id=usediag autocomplete=off> Use this diagram</label>";
  // every picture may be corrected: a part of a board, a reading without a king, or a picture the
  // program took for something else may show a board (a diagram the reader plays from offers it with
  // the board, above)
  if (!free) h += "<p class='small rtool'><button class=tb id=dfix>Correct the position</button></p>";
  // the lines that start from the diagram, except the one the panel already names
  const others = (d.lines || []).filter(l => D.lines[l] && l !== S.line);
  if (others.length) {
    h += "<div><p class='small muted'>" + (others.length === 1 ? "Another line starts from the diagram:" :
      "Other lines start from the diagram:") + "</p><ul class=links>";
    for (const lid of others)
      h += "<li><a href='#line=" + esc(lid) + "' data-goto='" + esc(D.lines[lid].root) + "'>" +
        esc(title(D.lines[lid].title)) + "</a></li>";
    h += "</ul></div>";
  }
  box.innerHTML = h;
  box.hidden = false;
  if (free) freeLabel(free);
  $("boardarea").classList.add("diagram");
  cropInto(box.querySelector("canvas"), id);
  sizeCoords(box);
  paintBoards();
  diagramState(id);
  $("dclose").addEventListener("click", () => { closeDiagram(); renderBoard(); layoutPanel(false); });
  if (!free && $("dfix")) $("dfix").addEventListener("click", () => openDiagramFix(id));
  if (free) wireFree(id);
  $("usediag").addEventListener("change", (e) => {
    // ticking a diagram on a page that is left out uses the page again, as on the contents page
    if (e.target.checked && !SEL.pageOn(p)) SEL.setPages(p, p, true);
    SEL.setDiag(id, e.target.checked);
    pageState(); diagramState(id); selNote();
  });
  for (const b of box.querySelectorAll("[data-goto]"))
    b.addEventListener("click", (e) => { e.preventDefault(); selectNode(b.dataset.goto, {scrollPage: true}); });
  layoutPanel(false);
  setState();
  if (opts && opts.focus) focusPanel();
}
// the panel takes the focus (from the keyboard, or once the reader set its position up): the question
// of the side to move while it waits for an answer, else the panel's heading
function focusPanel(){
  const box = $("dpanel"), f = S.diagram ? freeInfo(S.diagram) : null;
  const ask = f && f.pos && !f.turn && !f.impossible ? box.querySelector(".dfree [data-turn]") : null;
  const el = ask || box.querySelector(".dhead h3");
  if (el) el.focus({preventScroll: SMALL.matches});
}
// What the reader can do with a diagram no line starts from or reaches: play from its position (once
// the side to move is known), or set its position up first. The first sentence (HTML; mode: the
// words for reading mode, true, or outside it, false; both, each in its own mode, when undefined)
function freeLead(f, d, mode){
  const two = (plain, rd) => mode === true ? rd : mode === false ? plain :
    "<span class=nrtool>" + plain + "</span><span class=rtool>" + rd + "</span>";
  if (!f.pos) return D.notPosition.indexOf(d.kind) >= 0 ?
    two("If this picture shows a board, set its position up to play from it.",
        "If this picture shows a board, correct the position to set it up, then make moves from it.") :
    two("The program does not know this position. Set it up, then make moves from it.",
        "The program does not know this position. Correct the position to set it up, then make moves from it.");
  const name = (t) => t === "w" ? "White" : "Black";
  if (f.impossible) {
    const wc = CJ.inCheck(sideFen(f.pos, "w")), bc = CJ.inCheck(sideFen(f.pos, "b"));
    const who = wc && bc ? "Both kings are in check here" : (FIX.get("diagrams", d.id) || d.corrected ?
      "You gave " : "The book gives ") + name(f.printed) + " the move, but " +
      name(f.printed === "w" ? "b" : "w") + "'s king is in check";
    return who + ", so this position cannot occur. Correct the position to play from it.";
  }
  if (!f.turn) return "The book does not say who is to move here. Choose the side, then make a move on the board.";
  // (the only side that can be to move: the side whose king is in check)
  return (f.forced ? name(f.turn) + " is to move here: the " + name(f.turn).toLowerCase() + " king is in check. " : "") +
    "Make a move on the board to play from this position.";
}
function freeWords(d, f){
  let h = "<div class=dfree><p class=small>" + freeLead(f, d) + "</p>";
  // the side to move, when either side can be (the reader may change it before the first move)
  if (f.pos && !f.impossible && f.sides.length > 1)
    h += "<div class='side small' role=group aria-label='Side to move'>" +
      [["w", "White to move"], ["b", "Black to move"]].map(([t, w]) => "<button class=tb data-turn=" + t +
        " aria-pressed='" + (f.turn === t) + "'>" + w + "</button>").join("") + "</div>";
  // the keyboard's way to play: a move typed, or chosen from the legal moves
  if (f.fen) h += typedHtml("freesan");
  // the position set up by the reader: Set up the position (Correct the position in reading mode, with
  // the other corrections), also for a board the program read wrongly
  if (f.impossible) h += "<p class=small><button class=tb id=dfix>Correct the position</button></p>";
  else h += "<p class=small>" + (f.pos ? "<span class=nrtool>Is the board wrong? </span>" : "") +
    "<button class='tb nrtool' id=dsetup>Set up the position</button>" +
    "<button class='tb rtool' id=dfix>Correct the position</button></p>";
  return h + "</div>";
}
function wireFree(id){
  const box = $("dpanel");
  for (const b of box.querySelectorAll(".dfree [data-turn]"))
    b.addEventListener("click", (e) => setOwnTurn(id, b.dataset.turn, !e.detail));
  for (const b of box.querySelectorAll(".dfree #dsetup, .dfree #dfix"))
    b.addEventListener("click", () => openDiagramFix(id));
  wireTyped("freesan", box);
}
// the free-play block drawn again (the side to move changed), with the board and the engine
function freeRedraw(id){
  const box = $("dpanel"), old = box.querySelector(".dfree"), f = freeInfo(id), [, d] = diagramInfo(id);
  if (S.diagram !== id) return;
  if (!old || !f) { showDiagram(id); return; }
  S.dfen = f.fen;
  old.outerHTML = freeWords(d, f);
  wireFree(id);
  freeLabel(f);
  paintBoards();
  evShown();
}
// the name of the panel's board: its position, with the side to move once it is known
function freeLabel(f){
  const svg = $("dpanel").querySelector(".boardwrap svg.board");
  if (svg && (f.fen || f.pos)) svg.setAttribute("aria-label", "Chess board: " + (f.fen ||
    f.pos.split(" ")[0] + ", the side to move not known"));
}
function squareList(sqs){
  const a = sqs.map(x => "<span class=num>" + esc(x) + "</span>");
  return a.length === 1 ? a[0] : a.slice(0, -1).join(", ") + " and " + a[a.length - 1];
}
function diagramReading(d){
  // what board reading (Stage 3) made of the picture, in words (the placement of the pieces only, when
  // nothing printed with the diagram gives the side to move)
  const R = d.reading || null;
  if (d.fen) {
    const side = d.side || (R && (R.turn_from === "caption" || R.turn_from === "marker"));
    let t = "Board reading (Stage 3) read this position from the picture as <code>" +
      esc(side ? d.fen : d.fen.split(" ")[0]) + "</code>.";
    const dq = (R && R.doubtful) || [];
    if (dq.length)
      t += " The program is unsure of " + (dq.length === 1 ? "the square " : "the squares ") + squareList(dq) +
        ", which " + (dq.length === 1 ? "carries" : "carry") + " a dashed outline on the board above.";
    if (R && R.flipped) t += " The book shows this board from Black's side, and so does the board above.";
    if (R && R.turn_from === "caption") t += " The caption gives the side to move.";
    if (R && R.turn_from === "marker") t += " The square printed beside the board gives the side to move.";
    return t;
  }
  if (d.status === "partial") return "The picture shows part of a board only, so board reading (Stage 3) does not read it.";
  if (R && R.fen) return "Board reading (Stage 3) read <code>" + esc(R.fen.split(" ")[0]) + "</code> from the picture, " +
    "but that position does not hold one king of each side, so no line starts from it.";
  return "Board reading (Stage 3) could not read this picture, so the program does not know this position.";
}
function diagramState(id){
  const [p] = diagramInfo(id);
  const u = $("usediag");
  if (!u) return;
  u.checked = SEL.diagOn(id);
  $("dpageoff").textContent = SEL.pageOn(p) ? "" :
    "You have left this page out, so the diagram is left out as well. A tick uses the page and the diagram again.";
  $("dpageoff").parentElement.hidden = SEL.pageOn(p);
}
function closeDiagram(){
  S.diagram = null;
  S.dfen = null;
  $("dpanel").hidden = true;
  $("dpanel").innerHTML = "";
  $("boardarea").classList.remove("diagram");
  for (const el of document.querySelectorAll(".diag.current")) el.classList.remove("current");
  setState();
}
function selNote(){
  $("selnote").textContent = SEL.stored() ? (window.CHESSBOOK_APP ?
    "You have changed the selection. Read again at the top of the page reads the book with it." :
    "You have changed the selection. The contents page shows the change and copies it for the chat.") : "";
  if (window.CHESSBOOK_APP && SEL.stored()) parent.postMessage({selectionChanged: true}, "*");
}
function setReading(on){
  document.body.classList.toggle("reading", on);
  // the icon's name says what a tap does
  const name = on ? "Hide reading" : "Show reading";
  for (const b of [$("showread"), $("mread")]) {
    if (!b) continue;
    b.setAttribute("aria-pressed", String(on));
    b.setAttribute("aria-label", name);
    b.title = name;
  }
  try { localStorage.setItem("chessbook-reading", on ? "1" : "0"); } catch (e) { /* no storage */ }
  if (on) return;
  // the correction tools show in reading mode only, so none of them may stay at work unseen: the
  // pencil goes off, and Review and the correction close
  if (PEN.on) setPencil(false);
  if (RV.on) setReview(false);
  if (RV.edit) closeFix();
  // nor may one wait for the next tap: a join of lines ("Continue the line…") or the menu of a
  // piece symbol (the section tool ends by itself, initRegion)
  if (PEN.connect) { stopConnect(); say(""); }
  closeSymMenu();
}

// Hide next moves: the moves after the one reached are covered until the reader plays them on the
// board (boardMove) or shows the book's move with the right arrow
function setHide(on, quiet){
  HM.on = on;
  document.body.classList.toggle("hiding", on);
  const name = on ? "Show next moves" : "Hide next moves";
  for (const b of [$("bhide"), $("mhide")]) {
    if (!b) continue;
    b.setAttribute("aria-pressed", String(on));
    b.setAttribute("aria-label", name);
    b.title = name + " (H)";
  }
  $("bfwd").title = on ? "Show the book's move (right arrow)" : "Next move (right arrow)";
  $("bfwd").setAttribute("aria-label", on ? "Show the book's move" : "Next move");
  try { localStorage.setItem("chessbook-hide", on ? "1" : "0"); } catch (e) { /* no storage */ }
  HM.seen.clear();
  seedSeen();
  clearTimeout(HM.timer);
  hideRefresh();
  // (the engine's moves would tell the next move)
  if (EV.on) evRenderNow();
  if (!quiet) say(!on ? "Every move is shown." : ownHere() ? "The next moves of the book's lines are hidden. " +
    "Your own moves stay shown: the book has no moves there to check yours against." :
    "The next moves are hidden. " + hideSideWords() + " Play your move on the board.");
}
// the side the reader plays in this line: "w", "b" or "both" ("first": the side to move at its start)
function hideMe(){
  if (HM.side !== "first") return HM.side;
  const L = S.line ? D.lines[S.line] : null;
  return ((L && (L.start_fen || nodeFen(L.root))) || "- w").split(" ")[1] === "b" ? "b" : "w";
}
function hideSideWords(){
  const me = hideMe();
  return (me === "both" ? "You play both sides" : "You play " + (me === "b" ? "Black" : "White")) +
    " (Settings, the gear under the board, changes it).";
}
function setHideSide(v){
  HM.side = v;
  try { localStorage.setItem("chessbook-hide-side", v); } catch (e) { /* no storage */ }
}

function setInverted(on){
  document.body.classList.toggle("inverted", on);
  $("invbtn").setAttribute("aria-pressed", String(on));
  try { localStorage.setItem("chessbook-invert", on ? "1" : "0"); } catch (e) { /* no storage */ }
}

/* ---------------------------------------------------------------- wiring */
let pendingView = null;
function fromHash(){
  const h = location.hash.replace(/^#/, "");
  // "at=PAGE:NODE:KEY" (the place the app's library or a bookmark stored, or this reader's own
  // address; "at=PAGE:NODE" from before): the page always shows. The box of the key is chosen
  // when this reading holds it on that page, else the move when that page prints it, else the
  // page's own place (defaultView)
  const at = /^at=(\d+):([^:&]*)(?::([^&]*))?(?:&v=(.*))?$/.exec(h);
  if (at) {
    let view = null;
    if (at[4]) { try { view = JSON.parse(decodeURIComponent(at[4])); } catch (e) { view = null; } }
    pendingView = view;
    let key = "";
    try { key = at[3] ? decodeURIComponent(at[3]) : ""; } catch (e) { key = ""; }
    const p = parseInt(at[1], 10);
    goPage(p, true);
    if (S.page !== p) return true;
    const b = key ? BOX[key] : null;
    if (b && b.page === p) { selectNode(b.node, {at: b, scrollPage: !view}); return true; }
    // (a move printed nowhere, such as the start position or a move the reader added, is chosen
    // when its line runs on that page)
    const n = at[2] ? D.nodes[at[2]] : null, L = n ? D.lines[n.line] : null;
    if (n && (boxesOn(at[2], p).length || (!OCC[at[2]] && L && L.page <= p && p <= L.end_page))) {
      selectNode(at[2], {fromPage: true, scrollPage: !view}); return true;
    }
    defaultView();
    // a place this reading does not hold yet (the app is still reading the book): chosen when it
    // comes, on this page only
    if (at[2] || key) S.wanted = {page: p, node: at[2] || null, key: key || null};
    return true;
  }
  // "page=PAGE&turn=1&z=1&y=Y": the reader of the chapter before (or after) turned to this page,
  // enlarged (z) or not, and left its place at Y in the window
  const tn = /^page=(\d+)&turn=(-?1)((?:&\w+=[^&]*)*)$/.exec(h);
  if (tn) {
    const q = new URLSearchParams(tn[3]);
    arrived = {dir: parseInt(tn[2], 10), zoom: q.get("z") === "1", y: q.has("y") ? parseFloat(q.get("y")) : undefined};
    goPage(tn[1], true);
    return true;
  }
  const pz = /^page=(\d+)&puzzle=([^&]+)$/.exec(h);
  if (pz) {
    goPage(pz[1], true);
    let did = "";
    try { did = decodeURIComponent(pz[2]); } catch (e) { did = ""; }
    if (PZ.on && PZ.items[did] && PZ.items[did].here) puzzleOpen(did);
    return true;
  }
  const m = /^(page|node|line)=(.+)$/.exec(h);
  if (!m) return false;
  if (m[1] === "page") { goPage(m[2], true); return true; }
  if (m[1] === "node" && D.nodes[m[2]]) { if (S.node !== m[2]) selectNode(m[2], {scrollPage: true}); return true; }
  if (m[1] === "line" && D.lines[m[2]]) {
    const L = D.lines[m[2]];
    selectNode(L.root, {at: null, page: L.page, scrollPage: true});
    return true;
  }
  return false;
}
function readingState(){
  // while the app reads the book: "pages" (no moves read yet) or "first" (a first reading)
  document.body.classList.toggle("first", D.reading === "first");
  document.body.classList.toggle("pagesonly", D.reading === "pages");
}
window.readingState = readingState;
function init(){
  placeBoard();
  readingState();
  // (where a finger touched the page: the browser moves a tap onto a small target near it, and the
  // eye on a box's corner is smaller than its box, so that a tap inside a box went to the eye. A tap
  // the finger made on a box, off the eye's own drawing, is the box's)
  let touched = null;
  $("ov").addEventListener("pointerdown", (e) => { touched = e.pointerType === "touch" ? [e.clientX, e.clientY] : null; }, true);
  $("ov").addEventListener("click", (e) => {
    let b = e.target.closest("button");
    const at = e.detail ? touched : null;
    touched = null;
    if (!b) return;
    if (b.dataset.eye && at) {
      const under = document.elementFromPoint(at[0], at[1]), box = under && under.closest("#ov .mark");
      if (box) b = box;
    }
    S.wanted = null;
    // a hidden move: the position before it, where the reader may find it on the board (a pencil's
    // tap included, which would show the move in its corrector). A tap that joins lines, anchors a
    // section's moves or attaches a sequence names the move and shows nothing of it: it goes on, as
    // in the move list
    if (b.dataset.node && b.classList.contains("mark") && hidden(b.dataset.node) && !PEN.connect && !regionOpen() &&
        !(RV.edit && RV.edit.kind === "seq")) { hiddenClick(b.dataset.node); return; }
    // (a puzzle's solution in words, covered until the reader checks an answer)
    if (b.dataset.seq && !b.dataset.node && pzHiddenSeq(b.dataset.seq)) { puzzleHiddenClick(D.solMarks[b.dataset.seq]); return; }
    if (penClick(b)) return;
    if (b.dataset.eye) { openSymMenu(b); return; }
    if (RV.edit && RV.edit.kind === "seq" && b.dataset.node) {
      const n = D.nodes[b.dataset.node];
      if (n && n.main && n.key && n.parent != null) { attachTo(RV.edit.key, n.key); return; }
    }
    if (b.dataset.seq && RV.on) {
      const i = RV.items.findIndex(it => it.kind === "seq" && it.key === b.dataset.seq);
      if (i >= 0) { openItem(i); return; }
    }
    // a tap on a box: the reader is on that box (a reference, or a note's repeat, included)
    if (b.dataset.node) { selectNode(b.dataset.node, {at: markBox(b)}); openIfFailed(b.dataset.node); return; }
    // (from the keyboard, Enter or Space on the diagram's box: the panel takes the focus)
    if (b.dataset.diagram) { openDiagram(b.dataset.diagram, {focus: !e.detail}); return; }
    if (b.dataset.mark) {
      const m = D.pages[S.page].marks[parseInt(b.dataset.mark, 10)];
      $("info").innerHTML = "<p class=comment>“<span class=n>" + shownHtml(m.raw) + "</span>”</p>" +
        "<div class='status small muted'><p><i class=dot></i>" + esc(D.words.unattached) + "</p><p>" +
        "The program found this move in the text but placed it in no line" +
        (m.reason ? ", because " + esc(m.reason) : "") + ".</p></div>";
      $("infosec").hidden = false;
      layoutPanel(false);
    }
  });
  $("chips").addEventListener("click", (e) => {
    const b = e.target.closest("[data-line]");
    if (!b) return;
    selectNode(D.lines[b.dataset.line].root, {at: null, scrollPage: true});
    // (the line names stand under the page, where the arrow keys turn it: the reader chose a
    // line, so the next arrow steps through its moves, until the pointer comes back to the page)
    overPage = false;
  });
  $("tree").addEventListener("click", (e) => {
    const t = e.target.closest(".mv");
    if (t && t.dataset.node && PEN.connect) { finishConnect(t.dataset.node); return; }
    // (the move a box in no line follows, while the thread asks for its move)
    if (t && t.dataset.node && threadTree(t.dataset.node)) return;
    if (t && t.dataset.node && hidden(t.dataset.node)) { hiddenClick(t.dataset.node); return; }
    if (t && t.dataset.node) {
      selectNode(t.dataset.node, {scrollTree: false, scrollPage: true});
      openIfFailed(t.dataset.node);
    }
  });
  $("bstart").addEventListener("click", () => toEnd(-1));
  $("bback").addEventListener("click", () => step(-1));
  $("bfwd").addEventListener("click", () => step(1));
  $("bend").addEventListener("click", () => toEnd(1));
  $("bflip").addEventListener("click", () => { S.flip = !S.flip; renderBoard(); viewChanged(); });
  $("mboard").addEventListener("click", () => {
    S.mini = !(S.mini === null ? !!(S.node || S.diagram) : S.mini); renderMini(); viewChanged();
  });
  $("mmoves").addEventListener("click", toMoves);
  // A horizontal swipe on the page turns it: the page follows the finger, and turns when let go
  // past a quarter of its width (or flicked), or else goes back to its place. The first movement
  // decides: up or down, the window scrolls as usual. An enlarged page that can still scroll that
  // way scrolls first, and turns only at its edge.
  (function(){
    const box = $("pagescroll");
    let t0 = null;
    const canScroll = (dx, left) => {
      const room = box.scrollWidth - box.clientWidth;
      return room > 1 && ((dx < 0 && left < room - 1) || (dx > 0 && left > 1));
    };
    const drop = () => { if (t0 && t0.kind === "turn") springBack(t0.dx); t0 = null; };
    box.addEventListener("touchstart", (e) => {
      if (e.touches.length !== 1 || leaving) { drop(); return; }
      // (a page that springs back is let go at once; a slide that turns the page runs on, and a
      // swipe meanwhile turns on from where it stands)
      if (turning && !turning.stage) endTurn();
      const t = e.touches[0];
      t0 = {x: t.clientX, y: t.clientY, at: Date.now(), left: box.scrollLeft, kind: null, dx: 0, track: []};
    }, {passive: true});
    box.addEventListener("touchmove", (e) => {
      if (!t0) return;
      if (e.touches.length !== 1) { drop(); return; }
      const t = e.touches[0], dx = t.clientX - t0.x, dy = t.clientY - t0.y;
      if (!t0.kind) {
        if (Math.abs(dx) < 8 && Math.abs(dy) < 8) return;
        t0.kind = Math.abs(dx) > Math.abs(dy) && !canScroll(dx, t0.left) && e.cancelable ? "turn" : "other";
      }
      if (t0.kind !== "turn") return;
      if (e.cancelable) e.preventDefault();
      // with no page that way the page gives a little, and goes back; with less motion it stays
      const p = S.page + (dx < 0 ? 1 : -1);
      t0.dx = REDUCED.matches ? 0 : p >= 1 && p <= D.pageCount ? dx : dx / 3;
      $("pagebox").style.transform = t0.dx ? "translateX(" + t0.dx + "px)" : "";
      const now = performance.now();
      t0.track.push([t.clientX, now]);
      while (t0.track.length > 1 && now - t0.track[0][1] > 100) t0.track.shift();
    }, {passive: false});
    box.addEventListener("touchend", (e) => {
      if (!t0 || e.changedTouches.length !== 1) { drop(); return; }
      const t = e.changedTouches[0], dx = t.clientX - t0.x, dy = t.clientY - t0.y;
      const start = t0; t0 = null;
      if (start.kind === "turn") {
        // the speed over the last tenth of a second (none when the finger rested): a quick flick
        // turns the page however short, and a flick back keeps it
        const now = performance.now(), a = start.track.find((q) => now - q[1] <= 100);
        const v = a && now > a[1] ? (t.clientX - a[0]) / (now - a[1]) : 0;
        const dir = dx < 0 ? 1 : -1, w = box.clientWidth;
        const far = Math.abs(dx) > Math.min(120, Math.max(60, w / 4));
        const flick = Math.abs(v) > 0.35 && Math.abs(dx) > 20;
        const there = S.page + dir >= 1 && S.page + dir <= D.pageCount;
        if (there && (flick ? (v < 0) === (dx < 0) : far)) turnPage(dir, start.dx);
        else springBack(start.dx);
        return;
      }
      // a swipe whose way the browser did not send (its start and its end only)
      if (start.kind || Math.abs(dx) < 60 || Math.abs(dx) < 2 * Math.abs(dy) || Date.now() - start.at > 700) return;
      if (!canScroll(dx, start.left)) turnPage(dx < 0 ? 1 : -1);
    }, {passive: true});
    box.addEventListener("touchcancel", drop, {passive: true});
    // a landing is done again while the window settles, until the reader scrolls it
    window.addEventListener("touchstart", () => { landed = null; }, {passive: true, capture: true});
    window.addEventListener("wheel", () => { landed = null; }, {passive: true});
  })();
  $("prevpage").addEventListener("click", () => turnPage(-1));
  $("nextpage").addEventListener("click", () => turnPage(1));
  $("edgeprev").addEventListener("click", () => turnPage(-1));
  $("edgenext").addEventListener("click", () => turnPage(1));
  // with the pointer over the page, the left and right arrows turn it
  const col = document.querySelector(".pagecol");
  col.addEventListener("pointerenter", () => { overPage = true; });
  col.addEventListener("pointerleave", () => { overPage = false; });
  $("pageimg").addEventListener("load", fitPage);
  fitPage();
  $("pagenum").addEventListener("keydown", (e) => { if (e.key === "Enter") { typedPage(); e.preventDefault(); } });
  $("pagenum").addEventListener("change", typedPage);
  $("pagenum").addEventListener("focus", () => $("pagenum").select());
  // (the bar at the foot of a phone's window holds it too: the row under the board follows the page
  // there, out of view until a move is chosen)
  for (const b of [$("bhide"), $("mhide")]) b.addEventListener("click", () => setHide(!HM.on));
  for (const b of [$("showread"), $("mread")]) b.addEventListener("click", () => {
    const on = !reading();
    setReading(on);
    // the pencil is the tool reading mode starts with
    if (on && !PEN.on) setPencil(true, true);
    renderInfo(); layoutPanel(false);
  });
  $("zoom").addEventListener("click", () => { setZoom(!$("pagescroll").classList.contains("zoom")); viewChanged(); });
  $("mzoom").addEventListener("click", () => { setZoom(!$("pagescroll").classList.contains("zoom")); viewChanged(); });
  window.addEventListener("scroll", viewChanged, {passive: true});
  for (const id of ["pagescroll", "panel", "tree"]) $(id).addEventListener("scroll", viewChanged, {passive: true});
  $("usepage").addEventListener("change", (e) => {
    SEL.setPages(S.page, S.page, e.target.checked); pageState();
    if (S.diagram) diagramState(S.diagram);
    selNote();
  });
  $("bmbtn").addEventListener("click", toggleBookmark);
  $("mbm").addEventListener("click", toggleBookmark);
  $("ribbon").addEventListener("click", removeBookmark);
  $("invbtn").addEventListener("click", () => setInverted(!document.body.classList.contains("inverted")));
  { let inv = false;
    try { inv = localStorage.getItem("chessbook-invert") === "1"; } catch (e) { inv = false; }
    setInverted(inv); }
  // a bookmark set or removed in another page of this book (the contents page, another tab)
  window.addEventListener("storage", (e) => { if (e.key === MARKS.key) { MARKS.reload(); if (S.page) bookmarkState(); } });
  const pgn = $("pgnbtn");
  if (!D.pgn) pgn.disabled = true;
  pgn.addEventListener("click", () => {
    if (!D.pgn) return;
    const blob = new Blob([D.pgn], {type: "application/x-chess-pgn"});
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = D.pgnName;
    document.body.appendChild(a); a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 500);
  });
  document.addEventListener("keydown", (e) => {
    const tag = (e.target.tagName || "").toLowerCase();
    if (tag === "input" || tag === "textarea" || tag === "select" || e.altKey || e.ctrlKey || e.metaKey) return;
    if (overPage && (e.key === "ArrowRight" || e.key === "ArrowLeft")) {
      turnPage(e.key === "ArrowRight" ? 1 : -1); e.preventDefault(); }
    else if (e.key === "ArrowRight") { step(1); e.preventDefault(); }
    else if (e.key === "ArrowLeft") { step(-1); e.preventDefault(); }
    else if (e.key === "ArrowDown") { sideStep(1); e.preventDefault(); }
    else if (e.key === "ArrowUp") { sideStep(-1); e.preventDefault(); }
    else if (e.key === "Home") { toEnd(-1); e.preventDefault(); }
    else if (e.key === "End") { toEnd(1); e.preventDefault(); }
    else if (e.key === "PageDown") { turnPage(1); e.preventDefault(); }
    else if (e.key === "PageUp") { turnPage(-1); e.preventDefault(); }
    else if (e.key === "h") { setHide(!HM.on); e.preventDefault(); }
  });
  window.addEventListener("hashchange", fromHash);
  let resizing = 0;
  window.addEventListener("resize", () => {
    cancelAnimationFrame(resizing);
    resizing = requestAnimationFrame(() => {
      // (an open sheet sits above the bar, which a turned tablet may have changed)
      sizeCoords(document); layoutPanel(false); barHeight(); placeSheet(); fitPage();
      // the window grew or shrank just after a turn (the app's top bar went away as the page
      // scrolled to its place): the page lands again in the space it has now
      if (landed && performance.now() < landed.until) land(landed.dir, landed.zoom, landed.y);
    });
  });
  SMALL.addEventListener && SMALL.addEventListener("change", () => { placeBoard(); renderBoard(); layoutPanel(false); });
  TABLET.addEventListener && TABLET.addEventListener("change", () => { placeBoard(); renderBoard(); layoutPanel(false); });
  // the browser may restore the state of the boxes when the reader comes back to this page: the
  // stored selection wins; a page left by a turn into another chapter shows again
  window.addEventListener("pageshow", (e) => {
    if (e.persisted) stayHere();
    if (S.page) pageState();
    if (S.diagram) diagramState(S.diagram);
  });
  let rd = false;
  try { rd = localStorage.getItem("chessbook-reading") === "1"; } catch (e) { rd = false; }
  setReading(rd);
  { let hd = false, side = "first";
    try { hd = localStorage.getItem("chessbook-hide") === "1"; side = localStorage.getItem("chessbook-hide-side") || side; }
    catch (e) { hd = false; }
    HM.side = ["first", "w", "b", "both"].includes(side) ? side : "first";
    setHide(hd, true); }
  // puzzle mode, as the reader left it, before the page shows its covers
  initPuzzles();
  // (the pencil is the tool reading mode starts with, as when the reader turns it on)
  if (rd && !PEN.on) setPencil(true, true);
  // the moves of the sections read on the pages that the book does not hold yet (the reader opened
  // from a file), before the address is read, so that it may name one of them
  localRegions();
  // (and the reader's own lines from diagrams that the book does not hold yet)
  ownSync();
  indexBoxes();
  let start = D.chapter.start;
  while (!(start in D.pages) && start <= D.chapter.end) start++;
  showPage(start);
  // a link to a page (from the contents page, or the page arrows at the end of a chapter) shows
  // the first line on that page, as an opening without a link does
  if (!fromHash() || (!S.node && !S.diagram)) defaultView();
  // (the puzzle the reader had open in this tab, on the page shown)
  puzzleResume();
  if (arrived) {
    // this reader opened from a turn in the chapter before or after: the page shows where that
    // reader left its place, enlarged if that page was, and its picture fades in over the place
    const a = arrived;
    arrived = null;
    if (a.zoom) setZoom(true);
    fadeNext = true;
    land(a.dir, a.zoom, a.y);
    window.addEventListener("load", () => land(a.dir, a.zoom, a.y), {once: true});
  }
  if (pendingView) {
    // the screen as it stood when the app was closed: again once the fonts and pictures have settled
    const v = pendingView;
    pendingView = null;
    applyView(v);
    window.addEventListener("load", () => applyView(v), {once: true});
    // in the app the picture of the page comes after the page has loaded: once more then
    if (window.CHESSBOOK_APP && !picSrc(S.page)) lateView = v;
  }
  selNote();
  initReview();
  initEngine();
}
init();
})();
""".replace("init();\n})();", REVIEW_JS.replace("__EYE__", EYE_SVG) + REGION_JS + ENGINE_JS + PUZZLE_JS +
                                     "\ninit();\n})();")

CHAPTER_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>__STYLE____CHAPTER_CSS__</style>
</head>
<body>
<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>__PIECES__</defs></svg>
<header class="bar">
<div class="where"><span class="book">__BOOK__</span><h1__H1CLASS__>__H1__</h1></div>
<nav class="tools" aria-label="Pages">
<span class="pnav"><button class="ib" id="prevpage" aria-label="Previous page" title="Previous page (Page Up)">__ICON_BACK__</button>
<input id="pagenum" type="text" inputmode="numeric" autocomplete="off" spellcheck="false" aria-label="Page number"><span class="ptotal small muted" id="pagetotal"></span>
<button class="ib" id="nextpage" aria-label="Next page" title="Next page (Page Down)">__ICON_FWD__</button></span>
<span class="rtools" role="group" aria-label="Correct the reading"><button class="ib rtool" id="penbtn" aria-pressed="false" aria-label="Pencil: correct what the program read" title="Pencil: a tap on a move, a diagram or a sequence corrects it">__ICON_PENCIL__</button>
<button class="ib rtool" id="regionbtn" aria-pressed="false" aria-label="Read a section of the page that the program missed" title="Read a section: drag across moves that the program missed">__ICON_SECTION__</button>
<button class="tb rtool" id="reviewbtn" aria-pressed="false">Review</button></span>
<a class="nav ib" href="index.html" aria-label="Contents" title="Contents: the chapters and their pages">__ICON_CONTENTS__</a>
<button class="ib" id="bmbtn" aria-pressed="false" aria-label="Bookmark this page" title="Bookmark: a tap marks this page and the chosen move.">__ICON_BOOKMARK__</button>
<button class="ib" id="invbtn" aria-pressed="false" aria-label="Invert the page: white text on black" title="Invert the page: white text on black.">__ICON_INVERT__</button>
<button class="tb" id="pzbtn" aria-pressed="false" hidden>My answers</button>
__PGNBTN__
</nav>
</header>
<div class="notes small"><p id="pagemsg" role="status"></p><p class="muted" id="selnote" role="status"></p><p class="pzask" id="pzask"></p></div>
<main class="reader">
<section class="pagecol" aria-label="Book page">
<p class="offpage small" id="offpage"></p>
<p class="diagnote small muted" id="diagnote"></p>
<p class="provnote small muted" id="provnote">The program is still reading the book. The moves of this chapter are a first reading, made with what the program had learnt when it reached them. When it has read the whole book, the final reading replaces them here, and the page and the chosen move stay where they are.</p>
<div class="pagewrap">
<button class="edgeturn" id="edgeprev" type="button" aria-label="Previous page" title="Previous page (← over the page)">__ICON_BACK__</button>
<button class="edgeturn" id="edgenext" type="button" aria-label="Next page" title="Next page (→ over the page)">__ICON_FWD__</button>
<div class="pagescroll" id="pagescroll">
<div class="pagebox" id="pagebox"><img class="scan" id="pageimg" alt=""><div class="ov" id="ov"></div>
<button class="ribbon" id="ribbon" type="button" hidden aria-label="Bookmark on this page: a tap removes it" title="This page holds a bookmark. A tap removes it."><svg viewBox="0 0 20 64" aria-hidden="true"><polygon points="0,0 20,0 20,64 10,54 0,64"/></svg></button>
<p class="bmnote small" id="bmnote" role="status"></p>
<ul class="symmenu small" id="symmenu" role="menu" hidden></ul></div>
</div>
</div>
<div class="key small muted">
<div class="help"><p class="mouse">A click on a move or a diagram shows it in the panel. The left and right arrow keys step through the moves, the up and down arrow keys switch between the moves the book gives at a branch, and Page Up and Page Down turn the pages.</p>
<p class="touch">A tap on a move or a diagram shows it on the board. A swipe across the page turns it.</p>
<p>A piece moved on the board, by dragging it or by tapping it and then its new square, goes on with the line. A move that the line does not hold corrects the line or adds a variation, as you choose.</p>
<p>On a diagram that no line starts from, the moves you make on its board, or type under it, form a line of your own, kept with the book. A board the program could not read, or read wrongly, is set up first, with Set up the position.</p>
<p>The H key (or the eye under the board) hides the next moves: a move on the board is then checked against the book's, which shows once you play it or ask for it.</p></div>
<div class="legend" aria-label="What the outlines and marks mean">
<span class="coverkey"><i class="k cover"></i>A move hidden until you play it (Hide next moves, the H key) or check your answer (Puzzles)</span>
<span class="ls">A move with no outline is read without doubt.</span>
<span><i class="k doubt"></i>Chosen from several readings</span>
<span><i class="k fail"></i><i class="dot st-failed"></i>Not read</span>
<span><i class="k wait"></i><i class="u"></i>Waits for board reading (Stage 3)</span>
<span><i class="k unatt"></i>Placed in no line</span>
<span><i class="k fixed"></i>Corrected by you</span>
<span><i class="k auto"></i>Joined by the program</span>
<span><i class="dot st-added"></i>Added by you on the board</span>
<span><i class="eyek">__EYE__</i>Piece symbol the text recognition could not name</span>
<span><i class="k off"></i>Diagram left out</span>
</div>
</div>
<div class="pagefoot small">
<div class="onpage" aria-label="Lines on this page"><span class="lab">On this page</span><span class="onlines" id="chips"></span></div>
<div class="row"><label class="use"><input type="checkbox" id="usepage" autocomplete="off"> Use this page</label>
<button class="tb" id="zoom">Enlarge page</button></div>
<nav class="chnav" aria-label="Chapters">__CHNAV__</nav>
</div>
</section>
<aside class="panel" id="panel" aria-label="Board and moves">
<div class="boardblock" id="boardblock" role="group" aria-label="Board">
<div class="boardarea" id="boardarea">
<div class="boardrow"><div class="evalbar" id="evalbar" aria-label="Evaluation" hidden><div class="ebar"><i></i></div><span class="enum num"></span></div>
<div class="boardwrap" id="board"></div></div>
<p class="boardnote small muted" id="boardnote"></p>
<div class="dpanel" id="dpanel" hidden></div>
</div>
<div class="controls" role="group" aria-label="Moves">
<button class="ib" id="bstart" title="Start of the line (Home)" aria-label="Start of the line">__ICON_START__</button>
<button class="ib" id="bback" title="Previous move (left arrow)" aria-label="Previous move">__ICON_BACK__</button>
<button class="ib" id="bfwd" title="Next move (right arrow)" aria-label="Next move">__ICON_FWD__</button>
<button class="ib" id="bend" title="End of the line (End)" aria-label="End of the line">__ICON_END__</button>
<span class="gap"></span>
<button class="ib" id="showread" aria-pressed="false" aria-label="Show reading" title="Show reading">__ICON_READING__</button>
<button class="ib" id="bhide" aria-pressed="false" aria-label="Hide next moves" title="Hide next moves (H)">__ICON_HIDE__</button>
<button class="ib" id="bpuzzle" aria-pressed="false" aria-label="Puzzles" title="Puzzles" hidden>__ICON_PUZZLE__</button>
<span class="gap"></span>
<button class="ib" id="bflip" title="Turn the board round" aria-label="Turn the board round">__ICON_FLIP__</button>
<button class="ib" id="bcpu" aria-pressed="false" title="Analysis with Stockfish" aria-label="Analysis with Stockfish">__ICON_CPU__</button>
<button class="ib" id="bgear" aria-pressed="false" title="Settings" aria-label="Settings">__ICON_GEAR__</button>
</div>
</div>
<section class="sec" id="evalsec" aria-label="Analysis" hidden>
<div class="evhead"><p class="small muted evstatus" id="evstatus" role="status"></p><button class="tb small" id="evdeeper" hidden>Deeper</button></div>
<ol class="evlines" id="evlines"></ol>
</section>
<section class="sec" id="evset" aria-label="Settings" hidden></section>
<section class="sec" id="fix" aria-label="Correction" hidden></section>
<section class="sec" id="pzsec" aria-label="My answers" hidden></section>
<section class="sec" id="review" aria-label="Review" hidden>
<div class="revhead"><h2 class="ltitle">Review</h2></div>
<p class="small muted" id="revsum"></p>
<ul class="revlist" id="revlist"></ul>
</section>
<section class="sec lsec generic" id="lsec">
<h2 class="ltitle" id="linetitle">No line chosen</h2>
<p class="small muted" id="linemeta"></p>
</section>
<section class="sec treesec"><div class="tree" id="tree" aria-label="Moves of the line"></div></section>
<section class="sec" id="infosec" hidden><div class="info" id="info"></div></section>
</aside>
</main>
<div class="mbar" id="mbar" aria-label="Current move">
<div class="mini" id="mini" aria-label="Small board"><div id="minibox"></div></div>
<div class="mside"><span class="mtxt" id="mtxt"></span><span class="meval small" id="mevalnum"></span>
<span class="mbtns"><button class="ib" id="mread" aria-pressed="false" aria-label="Show reading" title="Show reading">__ICON_READING__</button>
<button class="ib" id="mhide" aria-pressed="false" aria-label="Hide next moves" title="Hide next moves (H)">__ICON_HIDE__</button>
<button class="ib" id="mpuzzle" aria-pressed="false" aria-label="Puzzles" title="Puzzles" hidden>__ICON_PUZZLE__</button>
<button class="ib rtool" id="mpen" aria-pressed="false" aria-label="Pencil: correct what the program read">__ICON_PENCIL__</button>
<button class="ib rtool" id="mregion" aria-pressed="false" aria-label="Read a section of the page that the program missed">__ICON_SECTION__</button>
<button class="ib" id="mcpu" aria-pressed="false" aria-label="Analysis with Stockfish">__ICON_CPU__</button>
<button class="ib" id="mbm" aria-pressed="false" aria-label="Bookmark this page">__ICON_BOOKMARK__</button>
<button class="ib" id="mzoom" aria-pressed="false" aria-label="Enlarge the page">__ICON_ZOOM__</button>
<button class="tb" id="mboard" aria-pressed="false">Board</button>
<button class="tb" id="mmoves">Moves</button></span></div>
</div>
<script type="application/json" id="data">__DATA__</script>
<script type="application/json" id="images">__IMAGES__</script>
<script>__SELJS__</script>
<script>__BMJS__</script>
<script>__CORRJS__</script>
<script>__CHESSJS__</script>
<script>__JS__</script>
</body>
</html>
"""


def _json_script(obj):
    """JSON safe inside a <script> element."""
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def _pieces_defs():
    return "".join(chess.svg.PIECES[k] for k in "PNBRQKpnbrqk")


def chapter_data(book, ch, pgn_text, engine=False):
    idx = ch["index"]
    pages = {}
    for pg in book["pages"]:
        if ch["start"] <= pg["page"] <= ch["end"]:
            pages[pg["page"]] = {
                "w": pg["width"], "h": pg["height"], "selected": pg["selected"],
                "folio": pg.get("folio"),
                "diagrams": pg["diagrams"],
                "marks": [{k: m[k] for k in ("bbox", "node", "status", "raw", "line", "reason",
                                             "key", "seq", "symbol", "known", "corrected", "auto", "ref")
                           if k in m} for m in pg["marks"]]}
    lines = {}
    order = []
    for L in book["lines"]:
        # the chapter's own lines, and lines of other chapters that run onto its pages
        # (a line the reader joined to one of another chapter)
        if L["chapter"] == idx or (L["page"] <= ch["end"] and L["end_page"] >= ch["start"]):
            lines[L["id"]] = {k: L[k] for k in ("id", "title", "kind", "page", "end_page",
                                                "start_fen", "root", "status", "diagram",
                                                "section", "result", "moves")}
            lines[L["id"]]["event"] = (L.get("header") or {}).get("event")
            lines[L["id"]]["header"] = bool(L.get("header"))
            lines[L["id"]]["start_note"] = L.get("start_note") or ""
            lines[L["id"]]["chapter"] = L["chapter"]
            if L.get("own"):
                # the reader's own line from a diagram (corrections.py "own")
                lines[L["id"]]["own"] = True
            order.append(L["id"])
    nodes = {}
    for nid, n in book["nodes"].items():
        if n["line"] in lines:
            nn = {k: n.get(k) for k in ("san", "fen", "parent", "children", "number", "black",
                                         "page", "bbox", "status", "raw", "comment", "main",
                                         "assumed", "uci", "line")}
            if n.get("alternatives"):
                nn["alternatives"] = n["alternatives"]
            if n.get("reason"):
                nn["reason"] = n["reason"]
            for k in ("key", "corrected", "auto", "gap", "added", "added_before", "added_stale", "region"):
                if n.get(k):
                    nn[k] = n[k]
            if n.get("gap") and not n.get("san"):
                # a gap in the text: the moves the reader gave for it so far
                nn["fill"] = list(n.get("fill") or [])
                nn["missing"] = n.get("missing") or 1
            if n.get("raw") and n.get("parent") is not None:
                sym = junk_prefix(n["raw"], book.get("letters"))
                if sym:
                    nn["symbol"] = sym
            nn["id"] = nid
            nodes[nid] = nn
    # the legal moves of the position before each move that needs a check, so that the
    # reader's correction is checked in the browser
    for nid, nn in nodes.items():
        if nn["status"] in REVIEW_STATUSES or nn.get("corrected") == "move":
            par = book["nodes"].get(nn["parent"]) if nn["parent"] is not None else None
            if par and par.get("fen"):
                nn["legal"] = legal_moves(par["fen"])
                nn["before"] = par["fen"]
    chapters = [{"index": c["index"], "title": c["title"], "start": c["start"], "end": c["end"],
                 "file": c["file"], "empty": c["end"] < c["start"]} for c in book["chapters"]]
    sel = book.get("selection") or {}
    puzzles, puzzle_book, sol_nodes, sol_marks = puzzle_data(book, ch, lines, nodes)
    return {
        "book": {"title": book["title"], "pdf": book["pdf"]},
        "chapter": {"index": idx, "title": ch["title"], "start": ch["start"], "end": ch["end"],
                    "file": ch["file"]},
        "chapters": chapters, "pageCount": book["page_count"], "folios": _folios(book),
        "pages": pages, "lines": lines,
        "lineOrder": order, "nodes": nodes, "pgn": pgn_text, "pgnName": ch["pgn"],
        "words": STATUS_WORDS, "kindWords": KIND_WORDS,
        "notPosition": list(NOT_A_POSITION), "excludedKinds": list(EXCLUDED_KINDS),
        "selection": {"pages": sel.get("pages", {"exclude": []}),
                      "diagrams": sel.get("diagrams", {"exclude": [], "include": []})},
        "selBase": _selection_base(book),
        "unattached": [u for u in book.get("unattached", []) if u.get("chapter") == idx and u.get("key")],
        "dismissed": [u for u in book.get("dismissed", []) if u.get("chapter") == idx],
        "symbols": book.get("symbols", {}),
        "corrections": book.get("corrections") or corrections.empty(),
        "letters": LETTER_SETS.get(book.get("letters") or "English", LETTER_SETS["English"]),
        "pieceWords": PIECE_WORDS,
        # while the browser app reads the book: "pages" or "first" (progressive.py)
        "reading": book.get("reading"),
        # a reader built from the command line: the engine files stand beside it (engine/)
        "engine": bool(engine),
        # bookmarks the build was given; the browser's own come first
        "bookmarks": bookmarks_of(book),
        # the puzzles (assemble.puzzle_index): those printed on the chapter's pages, with their
        # solutions wherever they stand, and those whose solution lines are in the chapter ("here"
        # false); whether the book is likely a book of puzzles; the moves of the solution lines
        # in the chapter, each with its puzzle's diagram
        "puzzles": puzzles, "puzzleBook": puzzle_book, "solNodes": sol_nodes, "solMarks": sol_marks,
    }


def puzzle_data(book, ch, lines, nodes):
    """(puzzles, puzzleBook, solNodes, solMarks) of chapter_data: see there.
    solMarks: the key of each mark in no line, on the chapter's pages, that
    is the solution in words of a puzzle, with the puzzle's diagram."""
    pz = book.get("puzzles") or {}
    items = pz.get("items") or []
    out, sol_marks = [], {}
    for it in items:
        sol = it.get("solution") or {}
        mine = ch["start"] <= it["page"] <= ch["end"]
        noted_here = bool(sol.get("note")) and ch["start"] <= (sol.get("page") or 0) <= ch["end"]
        if mine or sol.get("line") in lines or noted_here:
            out.append(dict(it, here=mine))
        if noted_here and sol.get("key"):
            sol_marks[sol["key"]] = it["diagram"]
    by_line = {(it.get("solution") or {}).get("line"): it["diagram"] for it in out
               if (it.get("solution") or {}).get("line") in lines}
    sol_nodes = {nid: by_line[n["line"]] for nid, n in nodes.items()
                 if n["line"] in by_line and n.get("parent") is not None}
    book_info = {"likely": bool(pz.get("likely")), "score": pz.get("score", 0),
                 "reasons": pz.get("reasons") or {}, "count": len(items)}
    return out, book_info, sol_nodes, sol_marks


def legal_moves(fen):
    """[[SAN, UCI], ...] of every legal move in a position, in SAN order."""
    b = chess.Board(fen)
    return sorted(([b.san(m), m.uci()] for m in b.legal_moves), key=lambda x: x[0])


def chapter_heading(ch):
    """'Chapter 7, How to Begin a Game' (no colon between the parts)."""
    sub = (ch.get("subtitle") or "").strip()
    label = ch.get("label") or ch["title"]
    return f"{label}, {sub}" if sub and label != sub else (label or ch["title"])


def pgn_button(games, waiting):
    """The download icon at the right of the top bar; what the file holds is
    its tooltip."""
    if not games:
        tip = "Download PGN: no line of this chapter is decoded yet"
        return (f'<button class="ib" id="pgnbtn" disabled aria-label="{tip}" title="{tip}">'
                f'{style.icon("download")}</button>')
    tip = f"Download PGN: the {_plural(games, 'decoded line')} of this chapter"
    if waiting:
        tip += (f", without the {_plural(waiting, 'line')} that "
                f"{'waits' if waiting == 1 else 'wait'} for board reading")
    return (f'<button class="ib" id="pgnbtn" aria-label="{html.escape(tip)}" '
            f'title="{html.escape(tip)}">{style.icon("download")}</button>')


def pgn_block(games, waiting):
    """The PGN link under the book page, with one sentence about it."""
    if not games:
        return ('<button class="tb" id="pgnbtn" disabled>Download PGN</button>'
                '<span class="muted">No line of this chapter is decoded yet, so there is no '
                'PGN file.</span>')
    note = f"The file holds the {_plural(games, 'decoded line')} of this chapter"
    if waiting:
        note += (f" and leaves out the {_plural(waiting, 'line')} that "
                 f"{'waits' if waiting == 1 else 'wait'} for board reading")
    return (f'<button class="tb" id="pgnbtn">Download PGN</button>'
            f'<span class="muted">{html.escape(note)}.</span>')


def chapter_html(book, ch, images, pgn_text, pgn_info, engine=False):
    data = chapter_data(book, ch, pgn_text, engine=engine)
    chs = [c for c in book["chapters"] if c["end"] >= c["start"]]
    pos = next(i for i, c in enumerate(chs) if c["index"] == ch["index"])
    nav = []
    if pos > 0:
        nav.append(f'<a class="nav" href="{chs[pos - 1]["file"]}">Previous chapter</a>')
    if pos + 1 < len(chs):
        nav.append(f'<a class="nav" href="{chs[pos + 1]["file"]}">Next chapter</a>')
    games, waiting = pgn_info
    rep = {
        "__TITLE__": html.escape(f"{ch['label']} Reader"),
        "__BOOK__": html.escape(book["title"]),
        "__H1__": html.escape(chapter_heading(ch)),
        # "Whole book" names no chapter of the book: shown only in reading mode
        "__H1CLASS__": ' class="generic"' if ch.get("title") == "Whole book" else "",
        "__CHNAV__": "".join(nav),
        "__PGNBTN__": pgn_button(games, waiting),
        "__STYLE__": style.page_css(),
        "__CHAPTER_CSS__": CHAPTER_CSS,
        "__ICON_START__": style.icon("start"),
        "__ICON_BACK__": style.icon("back"),
        "__ICON_FWD__": style.icon("forward"),
        "__ICON_ZOOM__": style.icon("zoom"),
        "__ICON_END__": style.icon("end"),
        "__ICON_FLIP__": style.icon("flip"),
        "__ICON_PENCIL__": style.icon("pencil"),
        "__ICON_READING__": style.icon("reading"),
        "__ICON_CONTENTS__": style.icon("contents"),
        "__ICON_SECTION__": style.icon("section"),
        "__ICON_CPU__": style.icon("cpu"),
        "__ICON_GEAR__": style.icon("gear"),
        "__ICON_BOOKMARK__": style.icon("bookmark"),
        "__ICON_INVERT__": style.icon("invert"),
        "__ICON_HIDE__": style.icon("hide"),
        "__ICON_PUZZLE__": style.icon("puzzle"),
        "__PIECES__": _pieces_defs(),
        "__EYE__": EYE_SVG,
        "__SELJS__": SELECTION_JS,
        "__BMJS__": BOOKMARKS_JS,
        "__CORRJS__": CORRECTIONS_JS,
        "__CHESSJS__": CHESS_JS,
        "__JS__": CHAPTER_JS,
        # the data last, so that no placeholder inside the book's text is replaced
        "__DATA__": _json_script(data),
        "__IMAGES__": _json_script(images),
    }
    out = CHAPTER_HTML
    for k, v in rep.items():
        out = out.replace(k, v)
    return out


# ---------------------------------------------------------------- contents page

INDEX_CSS = r"""
.wrap{max-width:1080px;margin:0 auto;padding:48px 32px 64px}
.head,.summary{max-width:64ch}
.lede{margin-top:8px}
.how{margin-top:8px;color:var(--muted)}
.actions{position:sticky;top:0;z-index:5;background:var(--bg);display:flex;flex-wrap:wrap;
align-items:center;gap:8px 16px;margin-top:32px;padding:12px 0;border-top:1px solid var(--line);
border-bottom:1px solid var(--line)}
.acts{display:flex;flex-wrap:wrap;row-gap:8px}
.acts .tb{padding:0 16px;border-left:1px solid var(--line)}
.acts .tb:first-child{padding-left:0;border-left:0}
.actions .msg{flex:1 1 280px;text-align:right}
.actions .msg:empty{display:none}
.summary{margin:24px 0 0}
#pztoggle[aria-pressed="true"]{color:var(--accent)}
.pzline[hidden]{display:none}
.cols,.chapter summary{display:grid;grid-template-columns:24px minmax(0,1fr) repeat(5,72px);align-items:baseline}
.cols{margin:24px 0 0;padding:0 64px 8px 30px}
.cols span{text-align:right}
.chapters{list-style:none;margin:0;padding:0;border-bottom:1px solid var(--line)}
.cols + .chapters{margin-top:0}
.summary + .chapters{margin-top:24px}
.chapter{position:relative;border-top:1px solid var(--line);scroll-margin-top:64px}
.chapter .ccb{position:absolute;left:0;top:21px}
.chapter .read{position:absolute;right:0;top:16px}
.chapter .noread{position:absolute;right:0;top:18px}
.chapter summary{list-style:none;cursor:pointer;padding:16px 64px 16px 30px}
.chapter summary::-webkit-details-marker{display:none}
.chapter summary::marker{content:""}
.chev{width:14px;height:14px;fill:none;stroke:var(--muted);stroke-width:1.25;stroke-linecap:round;
stroke-linejoin:round;transition:transform .15s;align-self:start;margin-top:4.5px;grid-row:1}
details[open] > summary .chev{transform:rotate(90deg)}
.ctitle{grid-column:2;display:flex;flex-wrap:wrap;align-items:baseline;gap:2px 16px}
.ctitle h2{font-size:17px}
.cn{text-align:right}
.ccount{grid-column:2;grid-row:2;margin-top:2px;position:absolute;width:1px;height:1px;overflow:hidden;
clip:rect(0 0 0 0);white-space:nowrap}
.chapter summary:hover h2{color:var(--accent)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(112px,1fr));gap:24px 16px;
padding:8px 0 32px 30px}
.pg{min-width:0}
.thumb{position:relative;width:100%;outline:1px solid var(--line)}
.thumb img{display:block;width:100%;height:auto}
.pg.off .thumb img{opacity:.3}
.thumb .d{position:absolute;padding:0;margin:0;border:1px solid color-mix(in srgb,var(--fg) 40%,transparent);
border-radius:0;background:none;cursor:pointer;min-width:0}
.thumb .d::before{content:"";position:absolute;left:50%;top:50%;width:max(100%,24px);height:max(100%,24px);
transform:translate(-50%,-50%)}
.thumb .d.off{border:1px dashed var(--muted)}
.thumb .d:hover,.thumb .d.off:hover{border:1px solid var(--accent)}
.cap{display:flex;align-items:center;gap:8px;margin-top:8px;font-size:13px}
.pg.off .cap a{color:var(--muted)}
.pgnote{margin-top:2px}
.pgnote:empty{display:none}
@media (max-width:859px){
.cols,.cn{display:none}
.chapter summary{grid-template-columns:24px minmax(0,1fr)}
.ccount{position:static;width:auto;height:auto;overflow:visible;clip:auto;white-space:normal}}
@media (max-width:700px){
.wrap{padding:32px 16px 48px}
.actions{position:static}
.actions .msg{flex-basis:100%;text-align:left}
.acts{column-gap:24px}
.acts .tb{padding:0;border-left:0}
.chapter summary{padding-right:48px}
.grid{grid-template-columns:repeat(auto-fill,minmax(96px,1fr));gap:16px 12px;padding-left:0}}
"""

INDEX_JS = r"""
(function(){
"use strict";
const D = JSON.parse(document.getElementById("data").textContent);
const MARKS = makeBookmarks(D.bookmarks, {pdf: D.pdf, pageCount: D.pageCount});
const kinds = {}, info = {};
for (const p of D.pages) for (const d of p.diagrams) {
  kinds[d.id] = d.kind; info[d.id] = Object.assign({page: p.page, folio: p.folio}, d);
}
const SEL = makeSelection(D.selection, {pdf: D.pdf, pageCount: D.pageCount, base: D.selBase,
  kinds: kinds, excludedKinds: D.excludedKinds, title: D.title});
const $ = (id) => document.getElementById(id);
const NUMBER_WORDS = ["No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten"];
function pageName(p, folio){ return folio != null ? "page " + folio : (D.hasFolios ? "PDF page " : "page ") + p; }
function diagName(id){
  const d = info[id];
  return d.label ? "Diagram " + d.label : "The unnumbered diagram on " + pageName(d.page, d.folio);
}
function offNote(ids){
  // which diagrams of a page are left out, in one sentence
  if (!ids.length) return "";
  const named = ids.every(id => info[id].label);
  if (ids.length === 1) return (named ? "Diagram " + info[ids[0]].label : "One diagram") + " is left out.";
  if (named) {
    const labs = ids.map(id => info[id].label);
    return "Diagrams " + labs.slice(0, -1).join(", ") + " and " + labs[labs.length - 1] + " are left out.";
  }
  return (ids.length < NUMBER_WORDS.length ? NUMBER_WORDS[ids.length] : ids.length) + " diagrams are left out.";
}
function defaultMsg(){
  return SEL.stored() ? "You have changed the selection. This browser keeps the change until you copy it." :
    "The selection is the one the program used for this run.";
}
function refresh(){
  if (window.CHESSBOOK_APP && SEL.stored()) parent.postMessage({selectionChanged: true}, "*");
  for (const el of document.querySelectorAll(".pg")) {
    const p = parseInt(el.dataset.page, 10), on = SEL.pageOn(p);
    el.classList.toggle("off", !on);
    el.querySelector(".pcb").checked = on;
    const off = [];
    for (const b of el.querySelectorAll(".thumb .d")) {
      const id = b.dataset.id, dOn = SEL.diagOn(id);
      b.classList.toggle("off", !dOn);
      b.setAttribute("aria-pressed", String(dOn));
      b.title = diagName(id) + (dOn ? " is used. A click leaves it out." : " is left out. A click uses it.");
      b.setAttribute("aria-label", diagName(id));
      if (!dOn) off.push(id);
    }
    const note = el.querySelector(".pgnote");
    note.textContent = on ? offNote(off) : "The page is left out.";
  }
  for (const el of document.querySelectorAll(".ccb")) {
    const a = parseInt(el.dataset.start, 10), b = parseInt(el.dataset.end, 10);
    let on = 0, n = 0;
    for (let p = a; p <= b; p++) { n++; if (SEL.pageOn(p)) on++; }
    el.checked = on === n && n > 0; el.indeterminate = on > 0 && on < n;
  }
}
function say(text){ $("msg").textContent = text || defaultMsg(); }
// "Bookmarks: page 31, page 57.", each a link that opens the chapter at that page and move
function chapterFileOf(p){
  for (const c of D.chapters) if (p >= c.start && p <= c.end && c.file && !c.empty) return c.file;
  return null;
}
function bookmarkList(){
  const el = $("bmlist"), list = MARKS.all();
  el.innerHTML = "";
  if (!list.length) return;
  el.append("Bookmarks: ");
  list.forEach((b, i) => {
    const file = chapterFileOf(b.page) || b.chapter;
    const name = pageName(b.page, D.folios[b.page - 1]);
    if (file) {
      const a = document.createElement("a");
      a.href = file + "#at=" + b.page + ":" + (b.node || "") + (b.key ? ":" + encodeURIComponent(b.key) : "");
      a.textContent = name;
      el.appendChild(a);
    } else el.append(name);
    el.append(i < list.length - 1 ? ", " : ".");
  });
}
document.addEventListener("change", (e) => {
  const t = e.target;
  if (t.classList.contains("pcb")) { const p = parseInt(t.dataset.page, 10); SEL.setPages(p, p, t.checked); }
  else if (t.classList.contains("ccb")) SEL.setPages(parseInt(t.dataset.start, 10), parseInt(t.dataset.end, 10), t.checked);
  else return;
  refresh(); say();
});
document.addEventListener("click", (e) => {
  const b = e.target.closest(".thumb .d");
  if (!b) return;
  const id = b.dataset.id, p = info[id].page, on = !SEL.diagOn(id);
  if (on && !SEL.pageOn(p)) SEL.setPages(p, p, true);
  SEL.setDiag(id, on);
  refresh();
  say(diagName(id) + (info[id].label ? " on " + pageName(p, info[id].folio) : "") +
    (on ? " is now used." : " is now left out."));
});
$("copybtn").addEventListener("click", async () => {
  const t = SEL.text();
  let ok = false;
  try { await navigator.clipboard.writeText(t); ok = true; } catch (err) { ok = false; }
  if (!ok) {
    const ta = document.createElement("textarea");
    ta.value = t; document.body.appendChild(ta); ta.select();
    try { ok = document.execCommand("copy"); } catch (err) { ok = false; }
    ta.remove();
  }
  say(ok ? "The selection is on the clipboard, ready to paste into the chat." :
    "The browser refused to copy, so you need to download selection.json and paste its text into the chat.");
});
$("dlbtn").addEventListener("click", () => {
  const blob = new Blob([SEL.text() + "\n"], {type: "application/json"});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob); a.download = "selection.json";
  document.body.appendChild(a); a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 500);
  say("The browser saves the selection as selection.json.");
});
$("resetbtn").addEventListener("click", () => {
  SEL.reset(); refresh(); say("The selection is again the one the program used for this run.");
});
window.selectionText = SEL.text;
const FIX = makeCorrections(D.corrections, {pdf: D.pdf, pageCount: D.pageCount, title: D.title});
window.correctionsText = FIX.text;
function fixNote(){
  const n = FIX.count();
  if (D.loading) {
    $("fixnote").textContent = n ? "The program applies your corrections as it reads the book." : "";
    return;
  }
  $("fixnote").textContent = !n ? "You have made no corrections. The Review button of a chapter lists " +
    "what the program could not read with certainty, and lets you correct it." :
    (FIX.anyPending() ? "You have corrections that this run did not use yet. " + (D.app ?
      "Opening a chapter applies them." :
      "Copy corrections puts them on the clipboard, to paste into the chat for the next run.") :
      "This run used all your corrections.");
}
$("copyfix").addEventListener("click", async () => {
  const t = FIX.text();
  let ok = false;
  try { await navigator.clipboard.writeText(t); ok = true; } catch (err) { ok = false; }
  if (!ok) {
    const ta = document.createElement("textarea");
    ta.value = t; document.body.appendChild(ta); ta.select();
    try { ok = document.execCommand("copy"); } catch (err) { ok = false; }
    ta.remove();
  }
  say(ok ? "The corrections are on the clipboard, ready to paste into the chat." :
    "The browser refused to copy the corrections.");
});
fixNote();
bookmarkList();
refresh(); say();
// the browser may restore the ticks of the boxes when the reader comes back to this page: the
// stored selection wins, and the bookmarks are read again
window.addEventListener("pageshow", () => { refresh(); MARKS.reload(); bookmarkList(); });
window.addEventListener("storage", (e) => { if (e.key === MARKS.key) { MARKS.reload(); bookmarkList(); } });
// the browser app sends the page thumbnails as it draws them, while it reads the book
window.addEventListener("message", (e) => {
  const t = e.data && e.data.thumbs;
  if (!t || e.source !== window.parent) return;
  for (const p in t) {
    const img = document.querySelector(".pg[data-page='" + p + "'] img.scan");
    if (img && !img.getAttribute("src")) img.src = "data:image/jpeg;base64," + t[p];
  }
});
})();
"""

INDEX_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>__STYLE____INDEX_CSS__</style>
</head>
<body>
<main class="wrap">
<header class="head">
<h1>__H1__</h1>
<p class="lede">__LEDE__</p>
<p class="how">__HOW__</p>
</header>
<div class="actions" role="group" aria-label="Selection">
<div class="acts"><button class="tb" id="copybtn">Copy selection</button><button class="tb" id="dlbtn">Download selection.json</button><button class="tb" id="resetbtn">Undo changes</button><button class="tb" id="copyfix">Copy corrections</button></div>
<span class="msg small muted" id="msg" role="status"></span>
</div>
<p class="summary">__SUMMARY__</p>
<p class="summary small muted" id="fixnote"></p>
<p class="summary small" id="bmlist">__BOOKMARKS__</p>
<p class="summary small pzline" id="pzline" hidden></p>
__COLS__
<ol class="chapters">
__CHAPTERS__
</ol>
</main>
<script type="application/json" id="data">__DATA__</script>
<script>__SELJS__</script>
<script>__BMJS__</script>
<script>__CORRJS__</script>
<script>__CHESSJS__</script>
<script>__JS__</script>
<script>__PZJS__</script>
</body>
</html>
"""


def bookmarks_of(book):
    """The bookmarks a build was given, one per page at most, in page order:
    [{page, node, key, chapter, at}, ...] (key: the box of the move)."""
    out, seen = [], set()
    for b in book.get("bookmarks") or []:
        p = b.get("page") if isinstance(b, dict) else None
        if not isinstance(p, int) or p < 1 or p > book["page_count"] or p in seen:
            continue
        seen.add(p)
        out.append({"page": p, "node": b.get("node"), "key": b.get("key"), "chapter": b.get("chapter"),
                    "at": b.get("at") or 0})
    return sorted(out, key=lambda b: b["page"])


def bookmarks_line(book, folios):
    """'Bookmarks: page 31, page 57.' for the contents page, each page a link
    that opens its chapter at that page and move ('' without bookmarks)."""
    marks = bookmarks_of(book)
    if not marks:
        return ""
    parts = []
    for b in marks:
        lab = page_label(folios, b["page"])
        name = f"PDF page {b['page']}" if lab.startswith("PDF") else f"page {lab}"
        ch = next((c for c in book["chapters"] if c["start"] <= b["page"] <= c["end"]), None)
        if ch and ch.get("file"):
            href = f'{ch["file"]}#at={b["page"]}:{b.get("node") or ""}'
            if b.get("key"):
                href += ":" + urllib.parse.quote(b["key"], safe="")
            parts.append(f'<a href="{html.escape(href)}">{html.escape(name)}</a>')
        else:
            parts.append(html.escape(name))
    return "Bookmarks: " + ", ".join(parts) + "."


def _n(k):
    """A figure in tabular numerals, with thousands separated."""
    return f'<span class="num">{k:,}</span>'


COUNT_COLUMNS = ("Lines", "Read", "Chosen", "Not read", "Waiting")


def _counts(c):
    """A chapter's counts: [(figure, words), ...] in the order of COUNT_COLUMNS."""
    m = c["moves"]
    doubt = m.get("guessed", 0) + m.get("ambiguous", 0) + m.get("inserted", 0)
    return [(c["lines"], "line" if c["lines"] == 1 else "lines"),
            (m.get("ok", 0), "move read" if m.get("ok", 0) == 1 else "moves read"),
            (doubt, "chosen from several readings"),
            (m.get("failed", 0), "not read"),
            (m.get("waiting", 0), "waiting for board reading")]


def _counts_line(c):
    """One muted line of a chapter's counts, leaving out every figure that is 0
    (on narrow screens, and for screen readers on wide ones)."""
    return " · ".join(f"{_n(k)} {html.escape(w)}" for k, w in _counts(c) if k)


def _count_cells(c):
    """The same counts as five right-aligned columns of figures (wide screens)."""
    return "".join(f'<span class="cn small num" aria-hidden="true" title="{k:,} {html.escape(w)}">{k:,}</span>'
                   for k, w in _counts(c))


def _corrected_sentence(c):
    """' You corrected 3 moves and 1 diagram.' from the counts of corrections the
    build applied ('' when there are none)."""
    parts = []
    for key, one, many in (("moves", "move", "moves"), ("diagrams", "diagram", "diagrams"),
                           ("sequences", "sequence placed in no line", "sequences placed in no line"),
                           ("symbols", "piece symbol", "piece symbols"),
                           ("connections", "line joined to another", "lines joined to others"),
                           ("splits", "line started anew", "lines started anew"),
                           ("gap_moves", "move the text lacks", "moves the text lacks"),
                           ("added_moves", "move you added", "moves you added")):
        k = c.get(key, 0)
        if k:
            parts.append(f"{_n(k)} {one if k == 1 else many}")
    if not parts:
        return ""
    text = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]
    out = f" The run used your corrections of {text}."
    k = c.get("symbol_moves", 0)
    if k:
        out += (f" The piece symbols you named decode {_n(k)} "
                f"{'move' if k == 1 else 'moves'}.")
    return out


def index_html(book, thumbs, sizes, app=False, loading=False):
    e = html.escape
    sel = book["selection"]
    total = book["stats"]
    folios = _folios(book)
    m = total["moves"]
    doubt = m.get("guessed", 0) + m.get("ambiguous", 0) + m.get("inserted", 0)
    lines = total["lines"]
    summary = f"The program assembled {_n(lines)} {'line' if lines == 1 else 'lines'}"
    if total["games"] + total["fragments"] == lines and lines:
        summary += (f", of which {_n(total['games'])} {'is a game' if total['games'] == 1 else 'are games'} "
                    f"and {_n(total['fragments'])} "
                    f"{'is a fragment' if total['fragments'] == 1 else 'are fragments'}")
    summary += (f". Of their moves, {_n(m.get('ok', 0))} {'is' if m.get('ok', 0) == 1 else 'are'} read "
                f"without doubt, {_n(doubt)} {'is' if doubt == 1 else 'are'} chosen from several "
                f"readings, {_n(m.get('failed', 0))} {'is' if m.get('failed', 0) == 1 else 'are'} not "
                f"read and {_n(m.get('waiting', 0))} {'waits' if m.get('waiting', 0) == 1 else 'wait'} "
                f"for board reading (Stage 3).")
    summary += _corrected_sentence(total.get("corrected") or {})
    if loading:
        # the browser app shows the contents while it reads the book (progressive.py)
        summary = ("The program is reading the book. Every chapter opens now as pages, and its "
                   "moves appear as the program reads them. The counts of lines and moves appear "
                   "here when it has read the whole book.")
    parts = []
    by_page = {p["page"]: p for p in book["pages"]}
    for ch in book["chapters"]:
        if ch["end"] < ch["start"]:
            continue
        size = sizes.get(ch["index"])
        heading = chapter_heading(ch)
        link = (f'<a class="read nav" href="{e(ch["file"])}">Open</a>' if size or app else
                '<span class="noread small muted">No reader yet</span>')
        cards = []
        for p in range(ch["start"], ch["end"] + 1):
            pg = by_page[p]
            ds = []
            for d in pg["diagrams"]:
                r = d["rect"]
                pos = (f"left:{100 * r[0] / pg['width']:.2f}%;top:{100 * r[1] / pg['height']:.2f}%;"
                       f"width:{100 * (r[2] - r[0]) / pg['width']:.2f}%;"
                       f"height:{100 * (r[3] - r[1]) / pg['height']:.2f}%")
                ds.append(f'<button class="d" data-id="{d["id"]}" style="{pos}"></button>')
            lab = page_label(folios, p)
            name = f"PDF page {p}" if lab.startswith("PDF") else f"page {lab}"
            num = (f'<a class="num nav" href="{e(ch["file"])}#page={p}" title="Read {e(name)}">{e(lab)}</a>'
                   if size else f'<span class="num">{e(lab)}</span>')
            cards.append(
                f'<div class="pg" data-page="{p}"><div class="thumb" '
                f'style="aspect-ratio:{pg["width"]}/{pg["height"]}">'
                f'<img class="scan" loading="lazy" alt="{e(name.capitalize())}"'
                + (f' src="data:image/jpeg;base64,{thumbs[p]}"' if p in thumbs else "")
                + f'>{"".join(ds)}</div>'
                f'<div class="cap"><input type="checkbox" class="pcb" data-page="{p}" autocomplete="off" '
                f'aria-label="Use {e(name)}">{num}</div><p class="pgnote small muted"></p></div>')
        has_lines = ch["counts"]["lines"] > 0
        counts = (f'<span class="ccount small muted">{_counts_line(ch["counts"])}</span>'
                  f'{_count_cells(ch["counts"])}' if has_lines else "")
        parts.append(
            f'<li class="chapter" id="ch{ch["index"]:02d}">'
            f'<input type="checkbox" class="ccb" data-start="{ch["start"]}" data-end="{ch["end"]}" '
            f'autocomplete="off" aria-label="Use every page of {e(heading)}">'
            f'<details><summary>{_chevron()}'
            f'<span class="ctitle"><h2>{e(heading)}</h2>'
            f'<span class="small muted num">{e(page_range(folios, ch["start"], ch["end"]))}</span></span>'
            f'{counts}</summary>'
            f'<div class="grid">{"".join(cards)}</div></details>{link}</li>')
    data = {
        "title": book["title"], "pdf": book["pdf"], "pageCount": book["page_count"],
        "hasFolios": any(f is not None for f in folios),
        "excludedKinds": list(EXCLUDED_KINDS),
        "selection": {"pages": sel.get("pages", {"exclude": []}),
                      "diagrams": sel.get("diagrams", {"exclude": [], "include": []})},
        "selBase": _selection_base(book),
        "corrections": book.get("corrections") or corrections.empty(),
        "app": app,
        "loading": loading,
        "chapters": [{"index": c["index"], "start": c["start"], "end": c["end"], "file": c["file"],
                      "empty": c["end"] < c["start"]} for c in book["chapters"]],
        "folios": folios,
        "bookmarks": bookmarks_of(book),
        "pages": [{"page": p["page"], "folio": p.get("folio"),
                   "diagrams": [{"id": d["id"], "kind": d["kind"], "label": d.get("label")}
                                for d in p["diagrams"]]}
                  for p in book["pages"] if p["diagrams"]],
        # every puzzle of the book, for the tally of the reader's answers (chapter_data "puzzles")
        "puzzles": [{k: it.get(k) for k in ("diagram", "label", "page", "chapter", "solution")}
                    for it in (book.get("puzzles") or {}).get("items") or []],
        "puzzleBook": puzzle_data(book, {"start": 0, "end": -1}, {}, {})[1],
    }
    rep = {
        "__TITLE__": e(f"{book['title']} Contents"),
        "__H1__": e(book["title"]),
        "__LEDE__": ("This page lists the chapters, pages and diagrams of the book and shows "
                     "which of them the program reads."),
        "__HOW__": (("A tick includes a chapter or a page, and a click on an outlined diagram "
                     "includes it or leaves it out. Your choices take effect when you press "
                     "Read again at the top of the page.") if app else
                    ("A tick includes a chapter or a page, and a click on an outlined diagram "
                     "includes it or leaves it out. When you have finished, you copy the "
                     "selection and paste it into the chat. The program uses it on its next run.")),
        "__SUMMARY__": summary,
        "__COLS__": "" if loading else (
            '<div class="cols small muted" aria-hidden="true"><span></span><span></span>'
            + "".join(f"<span>{w}</span>" for w in COUNT_COLUMNS) + "</div>"),
        "__CHAPTERS__": "\n".join(parts),
        "__BOOKMARKS__": bookmarks_line(book, folios),
        "__STYLE__": style.page_css(),
        "__INDEX_CSS__": INDEX_CSS,
        "__SELJS__": SELECTION_JS,
        "__BMJS__": BOOKMARKS_JS,
        "__CORRJS__": CORRECTIONS_JS,
        "__CHESSJS__": CHESS_JS,
        "__JS__": INDEX_JS,
        "__PZJS__": INDEX_PUZZLE_JS,
        "__DATA__": _json_script(data),
    }
    out = INDEX_HTML
    for k, v in rep.items():
        out = out.replace(k, v)
    return out


def _chevron():
    return f"<svg class='chev' viewBox='0 0 20 20' aria-hidden='true'>{style.ICONS['chevron']}</svg>"


# ---------------------------------------------------------------- build

def build_reader(book, pdf_path, out_dir, chapters=None, progress=None, with_index=True,
                 app=False, thumbs=None, loading=False, engine=False, images=True):
    """Write index.html and chNN.html into out_dir. chapters limits the chapter
    readers to those indices (the contents page always covers the whole book).
    thumbs, when given, holds the page thumbnails drawn already ({page: base64
    JPEG}); the contents page then leaves the others blank (the browser app
    draws them while it reads the book). loading marks the contents page of a
    book the app is still reading. engine says that the engine files stand
    in out_dir/engine (make_reader.py --engine), so that the chapter readers
    offer analysis. images=False leaves the page pictures out of the chapter
    readers: the browser app sends them, ten pages at a time.
    Returns {"files": {name: bytes}, "pgn": pgnout report (of the chapters
    built), "sizes": {index: bytes}}."""
    say = progress or (lambda *_: None)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open(pdf_path)
    pgn_dir = out_dir.parent / "pgn"
    # the PGN files of the chapters built now only: the browser app builds one chapter at a time,
    # and writing (and checking) every chapter's PGN took most of the time of opening one
    pgn_report = pgnout.write_pgn(book, pgn_dir, chapters=chapters)
    sizes = {}
    files = {}
    for ch in book["chapters"]:
        if ch["end"] < ch["start"]:
            continue
        if chapters is not None and ch["index"] not in chapters:
            old = out_dir / ch["file"]
            if old.exists():
                sizes[ch["index"]] = old.stat().st_size
            continue
        pgn_text = (pgn_dir / ch["pgn"]).read_text(encoding="utf-8")
        info = pgn_report.get(ch["index"], {})
        quality, dpi = PAGE_QUALITY, PAGE_DPI
        while True:
            pics = {p: _b64(page_jpeg(doc, p, dpi, quality))
                    for p in range(ch["start"], ch["end"] + 1)} if images else {}
            text = chapter_html(book, ch, pics, pgn_text,
                                (info.get("games", 0), info.get("waiting", 0)), engine=engine)
            data = text.encode("utf-8")
            if len(data) <= TARGET_BYTES or quality <= 30 or not images:
                break
            quality -= 10
            if quality <= 40:
                dpi = 100
        path = out_dir / ch["file"]
        path.write_bytes(data)
        sizes[ch["index"]] = len(data)
        files[ch["file"]] = len(data)
        say(f"{ch['file']}: {len(data) / 1048576:.1f} MB" +
            (f" (JPEG quality {quality}, {dpi} dpi)" if images else ""))
    if not with_index:
        return {"files": files, "pgn": pgn_report, "sizes": sizes}
    if thumbs is None:
        thumbs = {p: thumb(doc, p) for p in range(1, doc.page_count + 1)}
    text = index_html(book, thumbs, sizes, app=app, loading=loading)
    data = text.encode("utf-8")
    (out_dir / "index.html").write_bytes(data)
    files["index.html"] = len(data)
    say(f"index.html: {len(data) / 1048576:.1f} MB")
    return {"files": files, "pgn": pgn_report, "sizes": sizes}
