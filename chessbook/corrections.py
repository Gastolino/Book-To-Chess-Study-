"""The reader's own corrections of a book's readings.

A book's corrections live in books/<pdf stem>/corrections.json, beside its
selection (selection.py), and in the browser under
"chessbook-corrections:<file name>:<page count>":

    {"version": 1,
     "diagrams":   {"p201-1": {"fen": "6k1/5pp1/7p/8/8/8/5PPP/3R2K1 w - - 0 1"}},
     "moves":      {"201:118,342:tLlxf6t": {"san": "Nxf6+"}},
     "unattached": {"201:96,410:Qh5": {"attach_to": "201:118,342:tLlxf6t"},
                    "202:40,88:Rd1": {"attach_to": "dismiss"}},
     "glyphs":     {"tLl": "N"},
     "connect":    {"203:52,120:e4": {"after": "202:310,96:Nf3"},
                    "12:103,214:c4": {"after": "11:272,579:'it'et", "before": ["f5"]},
                    "14:52,96:'ife3!": {"after": "13:272,441:d6!", "before": ["Qc2"],
                                        "auto": true, "at": "<pieces> b"}},
     "disconnect": {"204:80,300:Qh5": {"start": "here"},
                    "204:90,410:Rd1": {"start": "p204-1"},
                    "205:60,90:Kf2":  {"remove": true}},
     "gaps":       {"7:28,664:e5": {"san": ["Bd7"]},
                    "9:40,120:Nf3": {"san": ["Nc6"], "auto": true, "at": "<pieces> b"}},
     "declined":   {"16:96,212:Rd1": {"part": "connect"}},
     "added":      {"201:118,342:Nf3": [{"san": ["Nc6", "Bb5"]},
                                        {"san": ["d6"], "note": "Quieter."}],
                    "201:80,300:e4":   [{"san": ["d4", "d5"], "before": true}],
                    "202:40,610:Rd1":  [{"san": ["Qe4", "Kd7"], "page": 202,
                                         "rect": [310.2, 66.5, 352.8, 79.8],
                                         "text": "Qe4 Kd7", "main": true}]},
     "own":        {"p37-2": {"turn": "b", "lines": [["Kf8", "Rd8+", "Ke7"], ["Kh7"]]}},
     "note": "Corrections made in the book reader."}

diagrams     a diagram id (selection.py) and the position it shows; it wins
             over Stage 3's reading of the picture.
moves        a move token and the move it stands for, in SAN. The token key
             is "page:x,y:raw": the PDF page, the left and top edge of the
             token on the page in points (rounded) and the text as the text
             layer reads it. The key does not depend on the program's
             numbering of nodes, so it survives a rebuild.
unattached   the key of the first move of a sequence that the program placed
             in no line, and the key of the main-line move it is a variation
             of ("attach_to"), or "dismiss" when it is no variation at all.
glyphs       a piece symbol that the text recognition garbled (the junk
             prefix of a move token, as movetext.junk_prefix gives it) and the
             piece it stands for, one of K Q R B N P. It applies to every move
             of the book printed with that symbol; a correction of a single
             move overrides it.
connect      the key of the first move of a run (or of any move of a line:
             the moves from it on) and the key of the move after which the
             run continues ("after"). The run continues the main line there
             when that move ends it, and forms a variation from it otherwise,
             provided its first move is legal there. That move may be one
             that another correction placed (a run joined or tied to a line
             before), so that joins follow one another. "before" lists the
             moves, in SAN and in order, that the book's text lacks between
             that move and the run (unprinted or unreadable): they are played
             first. When the run continues the main line, its printed move
             number must follow the move chosen (counting the moves given
             "before"): a run printed as "6.c4" after 5.Qc1 is refused, with
             the reason naming Black's fifth move as missing. The keys stand
             in the order "after", "before", "auto", as the browser writes
             them, and an empty "before" is left out.
             {"auto": true} marks a join that the program made by itself
             when it read on after a correction (assemble._Builder.read_on),
             not the reader: the moves of its "before" are then the
             program's assumptions (nodes "corrected": "assumed", status
             "guessed", shown as doubtful), and its first joined move is
             "connected" with "auto": true. Such entries apply like the
             reader's, so that a fresh build gives the same lines; the reader
             may remove them as their own (see "declined"). Without "auto"
             (and in earlier corrections) a join is the reader's.
             "at" (after "auto") holds the position the program joined the
             run from (after "before"): the pieces and the side to move of a
             FEN. When a correction of a move before it changes that
             position, the entry no longer applies, and the program drops it
             (live.apply, live.read_on) and reads on again from the move
             corrected, so that its joins are checked again. An entry
             of the program's without "at" (made by an earlier version) is
             dropped so too, and read again.
disconnect   the key of a move of a line. {"start": "here"} starts a new line
             with that move, from the position before it; {"start": <diagram
             id>} starts the new line from that diagram instead; {"remove":
             true} takes the moves from it to the end of the line out of the
             line, so that they stand in no line.
gaps         the key of the first printed move after a gap in the text (moves
             that the book's text lacks, assemble._Builder.gap) and the moves
             the reader gave for the gap, in SAN and in order ("san", a list:
             the reader may give them one at a time). The moves are played
             from the line's last position before the gap when they are
             legal there; when they fill the whole gap the line reads on from
             them, else a smaller gap follows them. The program supplies
             such moves itself only when it reads on after a correction and
             the moves printed after the gap decide them: those entries
             carry {"auto": true} (after "san"), and "at", the line's
             position before the gap, as "connect" does.
declined     the key of a printed move where the reader removed a correction
             the program had made by itself ("connect" or "gaps" with
             "auto"), and which part it was ({"part": "connect"}): the
             program never joins or fills there by itself again (read_on
             stops there and leaves it to the reader), also after the book
             is read again. decline() removes the program's entry and stores
             this.
added        the key of a move of a line and the variations the reader added
             after it (by moving pieces on the board): a list, each entry a
             list of moves in SAN played from the position after that move
             ("san"), with an optional "note". {"before": true} plays them
             from the position before the move instead, as alternatives to
             it: the reader's variations at the start of a line (where no
             move stands before them) or after a move the reader gave for a
             gap are stored so. The key is that of a printed move, so the
             variations survive a rebuild like the other corrections.
             Variations that begin with the same moves share them in the
             move list, so a variation that branches inside another one is
             stored whole (the shared moves and its own). The moves are
             played while they are legal; the rest of a variation is left
             out, with the reason.
             An entry with "page" and "rect" holds moves that the book
             prints in a section of a page where the program found none
             (the reader's "Read a section"): "rect" is the section,
             [x0, y0, x1, y1] in PDF points on that page (the coordinates
             of the page's marks), "text" what the program read there (the
             browser app reads it; the reader may type the moves instead)
             and {"main": true} continues the main line when the move the
             key names ends it (the moves form a variation otherwise, and
             always with "before"). "first" counts the moves at the start
             of "san" that come before the section (moves the reader added
             earlier, which the section goes on from), when there are any.
             Each move read from the section has a box on the page: the
             box of its printed word when the section prints as many moves
             as it gives, else one box, the section's, for its first move.

own          a diagram id and the reader's own line from its position: moves
             played on the board from a diagram that no line of the book
             starts from (a picture the program placed on no sequence, left
             out, or could not read until the reader set the position up).
             "turn" is the side to move the reader played with ("w" or
             "b"); without it the diagram's reading gives it (its caption, a
             marker beside the board, or the position the reader gave), else
             the only side that can be to move. A side to move that could
             take the other side's king is never played: the only side that
             can be to move plays instead, and where the side the book prints
             cannot be, or neither can, no line starts from the diagram.
             "lines" holds the reader's variations from that position, each a
             list of moves in SAN; the first is the line's main line, and
             variations that begin alike share their first moves, as in
             "added". An entry with "turn" alone keeps the side the reader
             chose before the first move. The program plays the moves while
             they are legal from the diagram's position (the position the
             reader gave wins over the reading); the rest of a variation is
             left out, with the reason. The line is the reader's, not the
             book's: it counts as moves the reader added, never as a line or
             move of the book.

The corrections are applied after the book is assembled, by replaying the
lines they touch (assemble._Builder.apply_fix), so that the browser app can
apply each one at once and a fresh build gives the same result.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import chess

from .selection import BOOKS_DIR, ID_RE, _FENCE_RE, _objects

VERSION = 1
PARTS = ("diagrams", "moves", "unattached", "glyphs", "connect", "disconnect", "gaps", "added",
         "declined", "own")
PIECES = "KQRBNP"
KEY_RE = re.compile(r"^(\d+):(-?\d+),(-?\d+):(.*)$", re.S)
TOLERANCE = 2.5             # points a token may move between builds and keep its key


def corrections_path(pdf_path, books_dir=None):
    """books/<pdf stem>/corrections.json (books_dir defaults to <project>/books)."""
    return Path(books_dir or BOOKS_DIR) / Path(pdf_path).stem / "corrections.json"


def token_key(page, bbox, raw):
    """The stable key of a move token: "page:x,y:raw"."""
    return f"{int(page)}:{round(bbox[0])},{round(bbox[1])}:{raw}"


def parse_key(key):
    """(page, x, y, raw) of a token key; raises ValueError for another text."""
    m = KEY_RE.match(key or "")
    if not m:
        raise ValueError(f"{key!r} is not a move key such as '201:118,342:Nf3'.")
    return int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4)


def legal_position(fen):
    """True when a FEN holds a position with one king of each colour and no pawn
    on the first or last rank."""
    try:
        b = chess.Board(fen)
    except ValueError:
        return False
    if len(b.pieces(chess.KING, chess.WHITE)) != 1 or len(b.pieces(chess.KING, chess.BLACK)) != 1:
        return False
    return not (b.pieces(chess.PAWN, chess.WHITE) | b.pieces(chess.PAWN, chess.BLACK)) & \
        (chess.BB_RANK_1 | chess.BB_RANK_8)


def normalise(data):
    """Check a corrections dict and return it in canonical form. Entries that
    cannot be right (a FEN without one king a side, a move key in another
    form, a piece other than K Q R B N P) raise ValueError."""
    if not isinstance(data, dict):
        raise ValueError("Corrections must be a JSON object.")
    out = {"version": VERSION, "diagrams": {}, "moves": {}, "unattached": {}, "glyphs": {},
           "connect": {}, "disconnect": {}, "gaps": {}, "added": {}, "declined": {}, "own": {}}
    for did, v in (data.get("diagrams") or {}).items():
        if not ID_RE.match(str(did)):
            raise ValueError(f"{did!r} is not a diagram id such as 'p201-1'.")
        fen = (v or {}).get("fen") if isinstance(v, dict) else v
        if not isinstance(fen, str) or not legal_position(fen):
            raise ValueError(f"The position given for {did} does not hold one king of each "
                             "side, or has a pawn on the first or last rank.")
        out["diagrams"][str(did)] = {"fen": chess.Board(fen).fen()}
    for key, v in (data.get("moves") or {}).items():
        parse_key(key)
        san = (v or {}).get("san") if isinstance(v, dict) else v
        if not isinstance(san, str) or not san.strip():
            raise ValueError(f"The correction of {key!r} gives no move.")
        out["moves"][key] = {"san": san.strip()}
    for key, v in (data.get("unattached") or {}).items():
        parse_key(key)
        to = (v or {}).get("attach_to") if isinstance(v, dict) else v
        if to != "dismiss":
            parse_key(to)
        out["unattached"][key] = {"attach_to": to}
    for prefix, piece in (data.get("glyphs") or {}).items():
        p = str(piece or "").strip().upper()[:1]
        if not prefix or p not in PIECES:
            raise ValueError(f"{piece!r} is not one of the pieces K, Q, R, B, N and P.")
        out["glyphs"][str(prefix)] = p
    for key, v in (data.get("connect") or {}).items():
        parse_key(key)
        after = (v or {}).get("after") if isinstance(v, dict) else v
        parse_key(after)
        if after == key:
            raise ValueError(f"The correction of {key!r} joins a move to itself.")
        out["connect"][key] = {"after": after}
        before = (v or {}).get("before") if isinstance(v, dict) else None
        if isinstance(before, str):
            before = before.split()
        if before:
            if not isinstance(before, list) or \
                    not all(isinstance(x, str) and x.strip() for x in before):
                raise ValueError(f"The moves given before {key!r} are not a list of moves.")
            out["connect"][key]["before"] = [x.strip() for x in before]
        if isinstance(v, dict) and v.get("auto"):
            out["connect"][key]["auto"] = True
            if v.get("at"):
                out["connect"][key]["at"] = _at(key, v["at"])
    for key, v in (data.get("disconnect") or {}).items():
        parse_key(key)
        v = v if isinstance(v, dict) else {}
        if v.get("remove"):
            out["disconnect"][key] = {"remove": True}
        else:
            start = v.get("start") or "here"
            if start != "here" and not ID_RE.match(str(start)):
                raise ValueError(f"{start!r} is not a diagram id such as 'p201-1'.")
            out["disconnect"][key] = {"start": str(start)}
    for key, v in (data.get("gaps") or {}).items():
        parse_key(key)
        sans = (v or {}).get("san") if isinstance(v, dict) else v
        if isinstance(sans, str):
            sans = [sans]
        if not isinstance(sans, list) or not sans or \
                not all(isinstance(x, str) and x.strip() for x in sans):
            raise ValueError(f"The moves given for the gap at {key!r} are not a list of moves.")
        out["gaps"][key] = {"san": [x.strip() for x in sans]}
        if isinstance(v, dict) and v.get("auto"):
            out["gaps"][key]["auto"] = True
            if v.get("at"):
                out["gaps"][key]["at"] = _at(key, v["at"])
    for key, v in (data.get("declined") or {}).items():
        parse_key(key)
        part = (v.get("part") if isinstance(v, dict) else None) or "connect"
        if part not in ("connect", "gaps"):
            raise ValueError(f"{part!r} is not a part the program corrects by itself "
                             "(connect or gaps).")
        out["declined"][key] = {"part": part}
    for key, v in (data.get("added") or {}).items():
        parse_key(key)
        entries = v if isinstance(v, list) else [v]
        kept = []
        for e in entries:
            sans = e.get("san") if isinstance(e, dict) else e
            if isinstance(sans, str):
                sans = sans.split()
            if not isinstance(sans, list) or not sans or \
                    not all(isinstance(x, str) and x.strip() for x in sans):
                raise ValueError(f"A variation added at {key!r} is not a list of moves.")
            entry = {"san": [x.strip() for x in sans]}
            if isinstance(e, dict) and e.get("before"):
                entry["before"] = True
            if isinstance(e, dict) and e.get("note"):
                entry["note"] = str(e["note"])
            if isinstance(e, dict) and (e.get("page") is not None or e.get("rect") is not None):
                entry.update(_section(key, e, len(entry["san"]), entry.get("before")))
            if entry not in kept:
                kept.append(entry)
        if kept:
            out["added"][key] = kept
    for did, v in (data.get("own") or {}).items():
        entry = _own(str(did), v)
        if entry:
            out["own"][str(did)] = entry
    if data.get("note"):
        out["note"] = str(data["note"])
    return out


def _own(did, v):
    """An "own" entry in canonical form: {"turn"?, "lines"?}, in the order
    the browser writes them; None when it holds neither."""
    if not ID_RE.match(did):
        raise ValueError(f"{did!r} is not a diagram id such as 'p201-1'.")
    if isinstance(v, list):
        v = {"lines": v}
    if not isinstance(v, dict):
        raise ValueError(f"The line you played from {did} is not a side and a list of moves.")
    turn = v.get("turn")
    if turn not in (None, "", "w", "b"):
        raise ValueError(f"{turn!r} is not a side to move (w or b) for {did}.")
    kept = []
    for sans in v.get("lines") or []:
        if isinstance(sans, dict):
            sans = sans.get("san")
        if isinstance(sans, str):
            sans = sans.split()
        if not isinstance(sans, list) or not sans or \
                not all(isinstance(x, str) and x.strip() for x in sans):
            raise ValueError(f"A line you played from {did} is not a list of moves.")
        sans = [x.strip() for x in sans]
        if sans not in kept:
            kept.append(sans)
    out = {}
    if turn:
        out["turn"] = turn
    if kept:
        out["lines"] = kept
    return out or None


def _section(key, e, moves, before):
    """The section of a page that an "added" entry was read from, in
    canonical form: {"page", "rect", "text"?, "first"?, "main"?}, its keys in
    the order in which the browser writes them. The rectangle keeps a tenth
    of a point, as the browser stores it."""
    try:
        page = int(e.get("page"))
        rect = [round(float(v), 1) for v in e.get("rect")]
    except (TypeError, ValueError):
        page, rect = 0, []
    if isinstance(e.get("page"), bool) or page < 1 or len(rect) != 4 or \
            rect[2] <= rect[0] or rect[3] <= rect[1]:
        raise ValueError(f"The section of a page given at {key!r} is not a page number and a "
                         "rectangle [x0, y0, x1, y1] with x1 > x0 and y1 > y0.")
    out = {"page": page, "rect": rect}
    if e.get("text"):
        out["text"] = str(e["text"])
    first = e.get("first") or 0
    if not isinstance(first, int) or isinstance(first, bool) or not 0 <= first < moves:
        raise ValueError(f"The section read at {key!r} gives no move of its own.")
    if first:
        out["first"] = first
    if e.get("main") and not before:
        out["main"] = True
    return out


def _at(key, at):
    """The position of an "at" entry (the pieces and the side to move of a
    FEN), checked."""
    parts = str(at).split()
    try:
        chess.Board(" ".join(parts[:2]) + " - - 0 1")
    except ValueError:
        parts = []
    if len(parts) < 2 or parts[1] not in ("w", "b"):
        raise ValueError(f"The position the program joined {key!r} from is not a position.")
    return " ".join(parts[:2])


def empty():
    return normalise({})


def decline(data, key, part=None):
    """The corrections data with the reader's removal of the program's own
    correction at key (of part, "connect" or "gaps"; None: both): its
    entries with "auto" there go, and "declined" keeps the key, so that the
    program does not make them again."""
    out = normalise(data or {})
    gone = []
    for p in ((part,) if part else ("connect", "gaps")):
        v = out[p].get(key)
        if v is not None and v.get("auto"):
            del out[p][key]
            gone.append(p)
    out["declined"][key] = {"part": part or (gone[0] if gone else "connect")}
    return out


def auto_part(data):
    """The corrections in data that the program made by itself (entries
    with "auto": true): {"connect": {...}, "gaps": {...}}, parts with none
    left out."""
    data = data or {}
    out = {}
    for part in ("connect", "gaps"):
        got = {k: v for k, v in (data.get(part) or {}).items() if isinstance(v, dict) and v.get("auto")}
        if got:
            out[part] = got
    return out


def count(data):
    """The number of corrections of each kind."""
    data = data or {}
    return {k: len(data.get(k) or {}) for k in PARTS}


def load(pdf_path, books_dir=None):
    """The book's saved corrections (empty when there is no file)."""
    path = corrections_path(pdf_path, books_dir)
    if not path.exists():
        return empty()
    return normalise(json.loads(path.read_text(encoding="utf-8")))


def save(data, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(normalise(data), indent=1, ensure_ascii=False) + "\n",
                    encoding="utf-8")
    return path


def parse_corrections_text(text):
    """Read corrections pasted from the reader's "Copy corrections" button,
    even inside a chat message with prose or a ```json fence around them."""
    chunks = [m.group(1) for m in _FENCE_RE.finditer(text)] + [text]
    for chunk in chunks:
        for obj in _objects(chunk):
            if isinstance(obj, dict) and set(PARTS) & obj.keys():
                return normalise(obj)
    raise ValueError("The text holds no corrections: no JSON object with \"diagrams\", "
                     "\"moves\", \"unattached\", \"glyphs\", \"connect\", \"disconnect\", "
                     "\"gaps\", \"added\" or \"own\" was found.")


class TokenIndex:
    """Finds the entry of a token key for a token on the page, allowing the
    token to move by a fraction of a point between builds."""

    def __init__(self, entries):
        self.by_page = {}
        for key, value in (entries or {}).items():
            page, x, y, raw = parse_key(key)
            self.by_page.setdefault(page, []).append((x, y, raw, key, value))
        self.used = set()

    def __bool__(self):
        return bool(self.by_page)

    def pages(self):
        return set(self.by_page)

    def find(self, page, bbox, raw):
        """(key, value) of the entry for a token, or (None, None)."""
        best = None
        for x, y, r, key, value in self.by_page.get(page, ()):
            d = max(abs(x - bbox[0]), abs(y - bbox[1]))
            if d > TOLERANCE:
                continue
            rank = (r != raw, d)
            if r != raw and r.replace(" ", "") != raw.replace(" ", "") and d > 0.75:
                continue
            if best is None or rank < best[0]:
                best = (rank, key, value)
        if best is None:
            return None, None
        self.used.add(best[1])
        return best[1], best[2]
