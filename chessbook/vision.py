"""A second reader of the book: a vision model reads each page from its picture.

The program's own reader works from the PDF's text layer, which a scanned book
garbles ("12 ... .i.gT!" for 12...Bg7?). This module sends the page's picture
to a Claude model and asks it to write down what the page prints: every run of
moves in standard notation, what role the text gives the run (the game, a
variation, a threat, a plan, a passing mention), the move it branches from, and
each diagram's position. The model never sees the text layer, so the two
readings are independent, and the reader can show a move green where both
agree.

Each page's answer is kept under output/vision/<book>/<model>-<version>/, which
git ignores: the answers hold the book's text, and the books never enter the
public repository. A page is asked for once; a second run reads the file.

The API key comes from the environment (ANTHROPIC_API_KEY), never from here.
"""
from __future__ import annotations

import base64
import json
import math
import re
from pathlib import Path
from typing import Optional

PROMPT_VERSION = "v1"

# The model resizes a picture to at most 2576 px on its long edge and 4784
# patches of 28 x 28 px; the page is rendered at that size, so the figurines
# keep every pixel the model will see and no upload is wasted.
MAX_EDGE = 2576
MAX_PATCHES = 4784
PATCH = 28

# US dollars per million tokens (input, output), for the cost the tools print.
PRICES = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
    "claude-fable-5-2": (8.00, 40.00),
}

SYSTEM = """You read one page of a chess book from its picture and write down the chess it prints.

Moves
- Write every move the page prints, in English standard algebraic notation (SAN): K Q R B N for the pieces, nothing for a pawn, x for a capture, O-O and O-O-O for castling, =Q for a promotion.
- The book may print pieces as figurines (small piece drawings) or as letters of another language; write them as K Q R B N.
- Keep the move numbers as printed: "12.Re1" for White's 12th move, "12...f5" for Black's 12th move printed on its own. A Black move that follows its White move in the same run needs no number of its own ("12.Re1 f5").
- Keep the marks printed after a move: !, ?, !!, ??, !?, ?!, +, #.
- Write a move in long notation (Ng1-f3) as the book prints it.
- Write only what is printed. Do not correct a move, complete a line, or add a move the page does not print. If you cannot read a move, write ? in its place, with its number.
- Leave out page numbers, headings that are not moves, and the coordinates printed around a diagram.

Runs
- A run is a sequence of moves printed together, with no prose between them. Prose, or a bracket that opens or closes, ends a run. Give the runs in reading order (each column from top to bottom, left column first).
- role: "game" for moves of the main game (often bold or on a line of their own), "variation" for an alternative line given in the notes, "threat" for moves the text says threaten or would follow, "plan" for moves named as an intention ("intending ...", "with the idea of ..."), "mention" for a single move named in passing.
- after: the move this run branches from, as printed ("11...gxf6"), when the text or the numbering shows it; otherwise null.
- context: the last words printed right before the run (at most eight), so the run can be found on the page.

Diagrams
- For each chess diagram, the piece placement in FEN (white pieces upper case, rank 8 first), the side to move if the page prints it ("white", "black"), else "unknown", and the move it follows if the text says so ("after 11 Bxf6"), else null.
"""

SCHEMA = {
    "type": "object",
    "properties": {
        "runs": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "role": {"type": "string",
                             "enum": ["game", "variation", "threat", "plan", "mention"]},
                    "after": {"type": ["string", "null"]},
                    "context": {"type": "string"},
                    "moves": {"type": "string"},
                },
                "required": ["role", "after", "context", "moves"],
                "additionalProperties": False,
            },
        },
        "diagrams": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "placement": {"type": "string"},
                    "to_move": {"type": "string", "enum": ["white", "black", "unknown"]},
                    "after": {"type": ["string", "null"]},
                },
                "required": ["placement", "to_move", "after"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["runs", "diagrams"],
    "additionalProperties": False,
}


def render_zoom(width_pt: float, height_pt: float) -> float:
    """The zoom that renders a page of this size as large as the model takes
    it whole: within MAX_EDGE and MAX_PATCHES."""
    z = min(MAX_EDGE / max(width_pt, height_pt),
            math.sqrt(MAX_PATCHES * PATCH * PATCH / (width_pt * height_pt)))
    while math.ceil(width_pt * z / PATCH) * math.ceil(height_pt * z / PATCH) > MAX_PATCHES:
        z *= 0.995
    return z


def page_png(pdf, index: int) -> bytes:
    """Page index (0-based) of an open PyMuPDF document as a grey PNG."""
    import pymupdf
    page = pdf[index]
    z = render_zoom(page.rect.width, page.rect.height)
    pix = page.get_pixmap(matrix=pymupdf.Matrix(z, z), colorspace=pymupdf.csGRAY)
    return pix.tobytes("png")


def request(png: bytes, model: str, effort: str = "medium") -> dict:
    """The Messages API request for one page."""
    return {
        "model": model,
        "max_tokens": 16000,
        "system": SYSTEM,
        "output_config": {"effort": effort,
                          "format": {"type": "json_schema", "schema": SCHEMA}},
        "messages": [{
            "role": "user",
            "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                             "data": base64.standard_b64encode(png).decode()}},
                {"type": "text", "text": "Read this page."},
            ],
        }],
    }


# --- the app's way: the library's server asks the model (server/app.js) --------

APP_MODEL = "claude-haiku-5-5"


def answer_from_reply(page: int, model: str, effort: str, reply: dict) -> dict:
    """A page's answer, as read_page keeps it, from the server's reply
    {stop_reason, text, usage: {input, output}}."""
    out = {"page": page, "model": model, "prompt": PROMPT_VERSION, "effort": effort,
           "stop_reason": reply.get("stop_reason"),
           "usage": {"input": int((reply.get("usage") or {}).get("input") or 0),
                     "output": int((reply.get("usage") or {}).get("output") or 0)}}
    text = reply.get("text") or ""
    if out["stop_reason"] == "end_turn" and text:
        try:
            got = json.loads(text)
            out.update(runs=list(got.get("runs") or []), diagrams=list(got.get("diagrams") or []))
            return out
        except (ValueError, AttributeError):
            pass
    out.update(runs=[], diagrams=[], error=text[:500])
    return out


def answers_from_store(store: dict) -> dict[int, list[list[tuple[int, bool, str]]]]:
    """The moves of the answers the library keeps for a book ({page: answer},
    pages as strings or numbers), as answers() gives those of a folder.
    Answers of another prompt or cut short are left out."""
    out = {}
    for key, v in (store or {}).items():
        if not isinstance(v, dict) or v.get("prompt") != PROMPT_VERSION \
                or v.get("stop_reason") not in (None, "end_turn"):
            continue
        runs = [mv for mv in (seen_run(r) for r in v.get("runs") or [] if isinstance(r, dict)) if mv]
        if runs:
            out[int(v.get("page") or key)] = runs
    return out


def wants_reading(doc) -> bool:
    """Whether the book's moves need the second reader: its text layer is
    OCR's (pdftext.scanned). A typeset book's text is exact already."""
    from . import pdftext
    try:
        return bool(pdftext.scanned(doc))
    except Exception:
        return False


def cache_dir(root: Path, book: str, model: str) -> Path:
    return Path(root) / "output" / "vision" / book / f"{model}-{PROMPT_VERSION}"


def read_page(client, pdf, index: int, model: str, folder: Path,
              effort: str = "medium") -> dict:
    """The model's reading of page index (0-based), from the cache when it is
    there. The file holds the page's runs and diagrams, the stop reason and
    the token counts."""
    path = Path(folder) / f"p{index + 1:04d}.json"
    if path.exists():
        kept = json.loads(path.read_text())
        # an answer cut off or refused holds no reading: the page is asked again
        if kept.get("stop_reason") in (None, "end_turn"):
            return kept
    png = page_png(pdf, index)
    resp = client.messages.create(**request(png, model, effort))
    if resp.stop_reason == "max_tokens":
        # the model's thinking used the whole answer (Primer p198): ask once
        # more with less thinking and room for four times the answer,
        # streamed, since so long an answer may outlast a plain request
        req = request(png, model, "low")
        req["max_tokens"] = 64000
        with client.messages.stream(**req) as stream:
            resp = stream.get_final_message()
    text = next((b.text for b in resp.content if b.type == "text"), "")
    out = {"page": index + 1, "model": model, "prompt": PROMPT_VERSION, "effort": effort,
           "stop_reason": resp.stop_reason,
           "usage": {"input": resp.usage.input_tokens, "output": resp.usage.output_tokens}}
    if resp.stop_reason == "end_turn" and text:
        out.update(json.loads(text))
    else:
        out.update({"runs": [], "diagrams": [], "error": text[:500]})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    return out


# --- the moves of a run --------------------------------------------------------

_NUM = re.compile(r"^(\d+)(\.\.\.|\.|…)?$")
_GLUED = re.compile(r"^(\d+)(\.\.\.|\.|…)(.+)$")
_SAN = re.compile(r"^(O-O-O|O-O|[KQRBN]?[a-h]?[1-8]?[x:-]?[a-h][1-8](=?[QRBN])?|\?)[+#]*[!?]*$")


def run_moves(moves: str) -> list[tuple[int, bool, str]]:
    """The moves of a run as (number, black, san), in order. A number with
    three dots gives Black's move; a move after White's move of the same
    number is Black's. Marks (!, ?, +, #) are dropped; "?" alone, a move the
    model could not read, is kept as "?". An "l" in a move is the digit 1."""
    out = []
    number, black = None, False
    for tok in moves.replace("…", "...").split():
        m = _NUM.match(tok)
        if m:
            number, black = int(m.group(1)), m.group(2) == "..."
            continue
        g = _GLUED.match(tok)
        if g:
            number, black = int(g.group(1)), g.group(2) == "..."
            tok = g.group(3)
        core = re.sub(r"[+#!?]+$", "", tok) or "?"
        core = core.replace("0-0-0", "O-O-O").replace("0-0", "O-O")
        # the model, reading the print, sets an "l" for the digit 1 now and
        # then ("Rlxc5" for R1xc5, "Rxcl" for Rxc1); no SAN holds the letter
        core = core.replace("l", "1")
        if not _SAN.match(core if core != "?" else "?"):
            continue
        if number is None:
            continue
        out.append((number, black, core))
        if black:
            number, black = number + 1, False
        else:
            black = True
    return out


class SeenRun(list):
    """A run's moves as run_moves gives them, with the role the model gave the
    run ("game", "variation", "threat", "plan", "mention") and the move it said
    the run branches from (as printed, or None)."""

    def __init__(self, moves=(), role=None, after=None):
        super().__init__(moves)
        self.role = role
        self.after = after

    def __reduce__(self):
        return (SeenRun, (list(self), self.role, self.after))


def seen_run(r: dict) -> "SeenRun":
    """The SeenRun of one run of a page's answer."""
    return SeenRun(run_moves(r.get("moves") or ""), r.get("role"), r.get("after"))


def answers(folder: Path) -> dict[int, list[list[tuple[int, bool, str]]]]:
    """The model's answers kept in folder: page (1-based) -> its runs, each
    the run's moves as run_moves gives them, in the order the model gave
    them (runs with no move left out). An empty dict where there are none."""
    out = {}
    folder = Path(folder)
    if not folder.is_dir():
        return out
    for f in sorted(folder.glob("p*.json")):
        v = json.loads(f.read_text())
        runs = [mv for mv in (seen_run(r) for r in v.get("runs") or [] if isinstance(r, dict)) if mv]
        if runs:
            out[int(v["page"])] = runs
    return out


def answers_digest(folder: Path) -> str:
    """A digest of the answers kept in folder ("" where there are none), so
    that a reading made with them is told from one made without them."""
    import hashlib
    folder = Path(folder)
    files = sorted(folder.glob("p*.json")) if folder.is_dir() else []
    if not files:
        return ""
    h = hashlib.sha1()
    for f in files:
        h.update(f.name.encode())
        h.update(f.read_bytes())
    return h.hexdigest()[:12]


# --- aligning the model's runs with the printed tokens --------------------------

def _align_one(n: int, free: set, k: int, weight) -> tuple[int, list[tuple[int, int]]]:
    """The best in-order pairing of one run's k moves with the free tokens
    among n (dynamic programming over weight(i, j) > 0); (total, pairs)."""
    idx = sorted(free)
    w = [[weight(i, j) for j in range(k)] for i in idx]
    m = len(idx)
    best = [[0] * (k + 1) for _ in range(m + 1)]
    for a in range(m - 1, -1, -1):
        for j in range(k - 1, -1, -1):
            take = best[a + 1][j + 1] + w[a][j] if w[a][j] else 0
            best[a][j] = max(best[a + 1][j], best[a][j + 1], take)
    pairs, a, j = [], 0, 0
    while a < m and j < k:
        if w[a][j] and best[a][j] == best[a + 1][j + 1] + w[a][j]:
            pairs.append((idx[a], j))
            a, j = a + 1, j + 1
        elif best[a + 1][j] >= best[a][j + 1]:
            a += 1
        else:
            j += 1
    return best[0][0] if m and k else 0, pairs


def align_runs(n: int, runs: list[list], weight) -> dict[tuple[int, int], int]:
    """Pair the moves of the model's runs with n printed tokens taken in
    reading order: (run, move) -> token. Each run is aligned on its own, in
    the order of its moves, since the model does not always give the runs in
    the order the page prints them (a plan's moves after the game's, a note
    before the move it comments on). weight(run, move, token) > 0 where the
    move may be the token's (more where it fits better). The run that pairs
    best takes its tokens first; a run whose pairing used a token taken
    since is aligned again with the tokens left."""
    free = set(range(n))
    found = {}
    for r, run in enumerate(runs):
        found[r] = _align_one(n, free, len(run), lambda i, j, r=r: weight(r, j, i))
    out = {}
    left = set(found)
    while left:
        r = max(left, key=lambda q: (found[q][0], -q))
        total, pairs = found[r]
        if any(i not in free for i, _ in pairs):
            found[r] = _align_one(n, free, len(runs[r]), lambda i, j, r=r: weight(r, j, i))
            if found[r][1] != pairs:
                continue
        left.discard(r)
        for i, j in found[r][1]:
            out[(r, j)] = i
            free.discard(i)
    return out


# --- the model's move against the printed token -----------------------------------

_SQ_RE = re.compile(r"[a-h][1-8]")
# OCR's slips of shape that change no square: the character OCR prints for a
# file or a rank character ("cs" for c5, "Khl" for Kh1, "£4" for f4)
_FILE_SHAPE = {"£": "f", "C": "c"}
_RANK_SHAPE = {"l": "1", "I": "1", "i": "1", "!": "1", "|": "1", "s": "58", "S": "58",
               "B": "8", "Z": "2", "z": "2", "G": "6", "?": "7"}
# ClearScan's signs for a whole square after a figurine's junk ("tLlo" for Nf3)
_WHOLE_SQUARE = (("fJ", "f3"), ("o", "f3"), ("O", "f3"), ("n", "f1"))


def move_key(san: str) -> tuple:
    """The piece, destination and promotion of a move ("Ng1-f3" and "Nf3"
    are the same move)."""
    if not san or san == "?":
        return ("?",)
    if san.startswith("O-O"):
        return ("O-O-O",) if san.startswith("O-O-O") else ("O-O",)
    piece = san[0] if san[0] in "KQRBN" else "P"
    san = re.sub(r"[+#!?]+$", "", san)
    head, _, promo = san.partition("=")
    if not promo and piece == "P" and re.search(r"[18][QRBN]$", head):
        head, promo = head[:-1], head[-1]          # "d2-d1Q", a promotion without "="
    sq = _SQ_RE.findall(head)
    return (piece, sq[-1] if sq else "?", promo[:1])


def printed_squares(raw: str) -> set[str]:
    """The squares the last square of a printed token may show, OCR's slips
    of shape read (the part after a promotion's "=" names a piece)."""
    raw = (raw or "").replace(" ", "").split("=")[0]
    last = set()
    for i in range(len(raw) - 1):
        f = _FILE_SHAPE.get(raw[i], raw[i])
        if f not in "abcdefgh":
            continue
        r = raw[i + 1]
        ranks = r if r in "12345678" else _RANK_SHAPE.get(r, "")
        found = {f + x for x in ranks if x in "12345678"}
        if found:
            last = found
    if not last:
        core = raw.rstrip("!?+#t")
        for sign, sq in _WHOLE_SQUARE:
            if core.endswith(sign) and 1 <= len(core) - len(sign) <= 4:
                return {sq}
    return last


_CASTLE_RAW = re.compile(r"[0Oo]-?[0Oo]")


def square_agrees(raw: str, san: str) -> bool:
    """The model's move goes to the square the token prints (castling: the
    token prints a castling, of the same side)."""
    if not san or san == "?":
        return False
    if san.startswith("O-O"):
        if not _CASTLE_RAW.search(raw or ""):
            return False
        long_ = bool(re.search(r"[0Oo]-?[0Oo]-?[0Oo]", raw))
        return long_ == san.startswith("O-O-O")
    key = move_key(san)
    return key[1] in printed_squares(raw)


def printed_piece(raw: str, glyphs=None, letters=None, fixed=None) -> Optional[str]:
    """The piece the token's own print names, as the book's figurine table
    reads it: a piece letter of the notation, figurine junk that the glyph
    model knows well as one piece (GlyphModel.strong) or that the reader
    named (fixed), "P" for a move printed with a file letter first, "O" for
    a castling, None where the print does not say (junk the table does not
    know, a token that lost its symbol)."""
    from .movetext import _resolve_letters, junk_prefix
    raw = (raw or "").strip()
    if not raw:
        return None
    if _CASTLE_RAW.match(raw):
        return "O"
    junk = junk_prefix(raw, letters)
    if junk:
        if fixed and fixed.get(junk) in tuple("KQRBN"):
            return fixed[junk]
        if glyphs is None or not glyphs.strong(junk):
            return None
        pri = glyphs.prior(junk)
        return max(pri, key=pri.get)
    import chess
    known = _resolve_letters(letters)
    for k in sorted(known, key=len, reverse=True):
        if raw.startswith(k):
            return chess.piece_symbol(known[k]).upper()
    if raw[0] in "abcdefgh£C":
        return "P"
    return None


def move_piece(san: str) -> str:
    """The piece of a move: K Q R B N, P for a pawn, O for castling."""
    if san.startswith("O-O"):
        return "O"
    return san[0] if san[:1] in ("K", "Q", "R", "B", "N") else "P"


def piece_agrees(raw: str, san: str, glyphs=None, letters=None, fixed=None) -> bool:
    """The model's move is of the piece the token prints, as printed_piece
    reads it; False where the print does not say."""
    if not san or san == "?":
        return False
    want = "O" if san.startswith("O-O") else (san[0] if san[0] in "KQRBN" else "P")
    return printed_piece(raw, glyphs, letters, fixed) == want
