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


def cache_dir(root: Path, book: str, model: str) -> Path:
    return Path(root) / "output" / "vision" / book / f"{model}-{PROMPT_VERSION}"


def read_page(client, pdf, index: int, model: str, folder: Path,
              effort: str = "medium") -> dict:
    """The model's reading of page index (0-based), from the cache when it is
    there. The file holds the page's runs and diagrams, the stop reason and
    the token counts."""
    path = Path(folder) / f"p{index + 1:04d}.json"
    if path.exists():
        return json.loads(path.read_text())
    resp = client.messages.create(**request(page_png(pdf, index), model, effort))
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
    model could not read, is kept as "?"."""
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
