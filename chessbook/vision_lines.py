"""The second reader's lines: runs the text left unplaced, read from the page's picture.

The text-first reader (assemble.py) places a run where its printed moves read
from some position. In a scanned book a run whose first move is OCR junk it
cannot read finds no position at all, and stays "unattached", although the
vision model (vision.py) read the same run from the picture, with its move
numbers and in plain SAN. This module places such runs by the model's moves,
with the print as their witness:

- the run's parent is a move of the chapter's lines with the number and side
  before the run's first move, from which the model's first moves (up to
  three) are legal in turn; the move the model says the run branches from
  chooses among several, else the nearest one printed before the run;
- the model's moves are played from there, each bound to the printed token it
  was aligned with (vision.align_runs); a move is green ("ok") only where the
  print bears it out: the square it prints, and the piece its figurine junk
  names (the glyph model, the reader's symbols, the model's own table of the
  book's junk), or, where the print names no piece, the one legal move to that
  square; amber ("guessed") where the print says less, and the run stops where
  the print names another square or piece than the model's move;
- placed runs are parents for the runs after them, in reading order.

Threats, plans and passing mentions are not placed (they are no line's moves).
The score (tools/audit/score.py) never reads the model's answers: it judges
these moves by their print, as all others.
"""
from __future__ import annotations

import re
from collections import defaultdict
from typing import Optional

import chess

from . import vision

PLAYED_ROLES = ("game", "variation")
AHEAD = 3           # the model's moves that must be legal in turn from a parent
# A run's parent is printed at most this many pages before it: a note speaks
# of the game in hand. (Planning p206 opens a game the text did not start,
# 1 e4 c5 ... 6 g3 e5, whose position after 5...a6 is that of another game
# on p154; p191's 24...Nd7 would else hang from another game's 24.Kb3, p164.)
MAX_PAGES_BACK = 2


def _san_move(board: chess.Board, san: str) -> Optional[chess.Move]:
    if not san or san == "?":
        return None
    try:
        return board.parse_san(san)
    except ValueError:
        return None


def legal_run(fen: str, moves: list) -> int:
    """How many of moves ((number, black, san), ...) play legally in turn from fen."""
    b = chess.Board(fen)
    n = 0
    for _, _, san in moves:
        m = _san_move(b, san)
        if m is None:
            break
        b.push(m)
        n += 1
    return n


def witness(raw: str, san: str, board: chess.Board, move: chess.Move, dec) -> str:
    """What the printed token raw says of the model's move san, played as move
    on board: "bears" (square and piece, or square and the one legal move to
    it), "silent" (no token, or a token whose piece the tables do not know
    and whose square more than one move reaches), "denies" (another square,
    or another piece named)."""
    if not raw:
        return "silent"
    if not vision.square_agrees(raw, san):
        return "denies"
    flat = raw.replace(" ", "")
    if board.is_capture(move) != bool(_CAPTURE.search(flat)) and _CAPTURE.search(flat):
        return "denies"                 # the print takes a piece the board lacks there
    pawn = _PAWN_TAKES.match(flat)
    if pawn and (board.piece_type_at(move.from_square) != chess.PAWN or
                 chess.square_file(move.from_square) != "abcdefgh".index(pawn.group(1))):
        return "denies"                 # "gxh6": a pawn of the g-file takes
    names = dec.piece_names() if dec is not None else None
    glyphs = dec.glyphs if dec is not None else None
    letters = dec.letters if dec is not None else None
    printed = vision.printed_piece(raw, glyphs, letters, names)
    if printed is not None:
        return "bears" if printed == vision.move_piece(san) else "denies"
    froms = {x.from_square for x in board.legal_moves if x.to_square == move.to_square}
    return "bears" if froms == {move.from_square} else "silent"


# a capture mark: any "x" of the token (ClearScan prints a square as a sign:
# Planning p60 "gxO" is 15.gxf3), and a pawn's file before it ("gxh6")
_CAPTURE = re.compile(r"[x×]")
_PAWN_TAKES = re.compile(r"^([a-h])[x×]")


def borne(fen: str, run, j: int, raws: dict, dec) -> int:
    """How many of the run's moves from j on, played from fen, the print bears
    out before it denies one (raws: k -> the raw of the token move k was
    aligned with); -1 where it denies the first."""
    board = chess.Board(fen)
    n = 0
    for k in range(j, len(run)):
        move = _san_move(board, run[k][2])
        if move is None:
            break
        say = witness(raws.get(k, ""), run[k][2], board, move, dec)
        if say == "denies":
            return n if n else -1
        n += say == "bears"
        board.push(move)
    return n


def _place_key(bbox, page: int, widths: dict) -> tuple:
    """A sort key for a printed place: page, column, height."""
    x, y = (bbox or (0, 0))[:2]
    return (page or 0, x > (widths.get(page) or 600) / 2, y)


def place_seen_runs(b, widths: Optional[dict] = None) -> dict:
    """Place the unattached runs of builder b that the second reader read
    (b.seen), as described above. Changes b's nodes, marks and unattached
    list in place. Returns counts of what happened, for the book's stats."""
    seen = getattr(b, "seen", None) or {}
    if not seen:
        return {}
    widths = widths or {}
    dec = getattr(b, "dec", None)
    chapter_of_line = {L.id: L.chapter for L in b.lines}
    by_chapter = defaultdict(list)      # chapter -> its lines, in the order they start
    for L in b.lines:
        by_chapter[L.chapter].append(L)
    for ls in by_chapter.values():
        ls.sort(key=lambda L: L.first_offset)

    def in_hand(chapter, offset) -> set:
        """The lines a run at offset may speak of: the last line started before
        it, and those whose moves go on past it. (Primer p164: exercise 13's
        2.b3 is no move after exercise 12's 1...fxe6.)"""
        ls = [L for L in by_chapter.get(chapter, ()) if L.first_offset <= offset]
        out = {L.id for L in ls if L.end_offset is None or L.end_offset >= offset}
        if ls:
            out.add(ls[-1].id)
        return out
    by_ply = defaultdict(list)          # (chapter, number, black) -> node ids

    def index(nid):
        n = b.nodes[nid]
        if n.get("san") and n.get("fen") and n.get("number"):
            by_ply[(chapter_of_line.get(n.get("line")), n["number"], bool(n["black"]))].append(nid)

    for nid in list(b.nodes):
        index(nid)
    entries = {u.get("key"): u for u in b.unattached if u.get("key")}
    counts = defaultdict(int)
    placed_seqs = set()
    for page in sorted(b.marks):
        vruns = seen.get(page)
        marks = sorted(b.marks[page], key=lambda m: m["_o"])
        if not vruns or not marks:
            continue

        def weight(r, j, i):
            san = vruns[r][j][2]
            return 1 if san != "?" and vision.square_agrees(marks[i].get("raw") or "", san) else 0

        at = {i: rj for rj, i in vision.align_runs(len(marks), vruns, weight).items()}
        done = set()
        for i, m in enumerate(marks):
            seq = m.get("seq")
            if m.get("status") != "unattached" or not seq or seq in done or i not in at:
                continue
            done.add(seq)
            entry = entries.get(seq)
            if entry is None:
                continue
            r, j = at[i]
            run = vruns[r]
            role = getattr(run, "role", None)
            if role is not None and role not in PLAYED_ROLES:
                counts["not played"] += 1
                continue
            ahead = run[j:j + AHEAD]
            number, black, _ = ahead[0]
            pnum, pblack = (number, False) if black else (number - 1, True)
            chapter = entry.get("chapter")
            lines = in_hand(chapter, m["_o"])
            # the game's own moves go on from the main line, never from a note
            # (Planning p170: the game's 13 Qc2 is no move after a note's 12...Bg4)
            game = role == "game"
            cands = [nid for nid in by_ply.get((chapter, pnum, pblack), [])
                     if b.nodes[nid].get("line") in lines
                     and (not game or b.nodes[nid].get("main"))
                     and legal_run(b.nodes[nid]["fen"], ahead) == len(ahead)
                     and (len(ahead) >= 2 or len(run) == 1)]
            if not cands:
                counts["no parent"] += 1
                continue
            after = getattr(run, "after", None)
            if after:
                named = vision.run_moves(after)
                if named:
                    an, ab, asan = named[-1]
                    hit = [nid for nid in cands if b.nodes[nid]["number"] == an and
                           bool(b.nodes[nid]["black"]) == ab and
                           vision.move_key(b.nodes[nid]["san"]) == vision.move_key(asan)]
                    if not hit:
                        # the model names a parent the reader has not placed
                        # (Primer p201: "or 18...Rf7" branches from 18.Qc4+, a
                        # move the text left unread): no other move stands in
                        counts["named parent not read"] += 1
                        continue
                    cands = hit
            here = _place_key(m.get("bbox"), page, widths)
            before = [nid for nid in cands
                      if _place_key(b.nodes[nid].get("bbox"), b.nodes[nid].get("page"), widths) < here
                      and page - (b.nodes[nid].get("page") or 0) <= MAX_PAGES_BACK]
            if not before:
                counts["no parent before"] += 1
                continue
            # the parent from which the print bears out the most of the run's
            # moves (a parent on another board soon meets a capture of a piece
            # that is not there), and among those the nearest before the run
            raws = {k: marks[i].get("raw") or "" for i, (rr, k) in at.items() if rr == r}
            scored = [(borne(b.nodes[nid]["fen"], run, j, raws, dec), nid) for nid in before]
            top = max(sc for sc, _ in scored)
            if top < 0:
                counts["first move denied"] += 1
                continue
            parent = max((nid for sc, nid in scored if sc == top),
                         key=lambda nid: _place_key(b.nodes[nid].get("bbox"),
                                                    b.nodes[nid].get("page"), widths))
            got = play(b, page, parent, run, j, marks, at, r, seq, dec, index)
            if got:
                placed_seqs.add(seq)
                counts["runs placed"] += 1
                counts["moves green"] += got["green"]
                counts["moves amber"] += got["amber"]
            else:
                counts["first move denied"] += 1
    if placed_seqs:
        b.unattached = [u for u in b.unattached if u.get("key") not in placed_seqs]
    return dict(counts)


def play(b, page: int, parent: str, run, j: int, marks: list, at: dict, r: int, seq: str, dec,
         index) -> dict:
    """Play the model's run from move j on, from node parent, binding each
    move to the unattached mark of the same run it was aligned with. Returns
    {"green", "amber"}, or {} where not even the first move was played."""
    mark_of = {rj: marks[i] for i, rj in at.items()}
    pn = b.nodes[parent]
    line = next((L for L in b.lines if L.id == pn["line"]), None)
    if line is None:
        return {}
    board = chess.Board(pn["fen"])
    cur = parent
    green = amber = 0
    for k in range(j, len(run)):
        number, black, san = run[k]
        m = mark_of.get((r, k))
        if m is not None and (m.get("status") != "unattached" or m.get("seq") != seq):
            break                       # the model's run goes on into moves placed otherwise
        move = _san_move(board, san)
        if move is None:
            break
        say = witness(m.get("raw") if m is not None else "", san, board, move, dec)
        if say == "denies":
            break
        status = "ok" if say == "bears" else "guessed"
        real_san = board.san(move)
        board.push(move)
        kw = {"san": real_san, "fen": board.fen(), "parent": cur, "uci": move.uci(),
              "number": number, "black": bool(black), "status": status, "main": False,
              "vision": "line"}
        if m is not None:
            kw.update(page=page, bbox=m.get("bbox"), raw=m.get("raw") or "", key=m.get("key"))
        else:
            kw.update(page=pn.get("page"), bbox=None, raw="")
        nid = b.new_node(line, nid=f"{line.id}.v{len(b.nodes) + 1}", **kw)
        index(nid)
        if m is not None:
            m.update(node=nid, status=status, line=line.id)
            m.pop("reason", None)
            b.node_by_key.setdefault(m["key"], nid)
        if status == "ok":
            green += 1
        else:
            amber += 1
        cur = nid
    if cur == parent:
        return {}
    return {"green": green, "amber": amber}

