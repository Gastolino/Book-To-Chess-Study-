"""The audit's success rate: how much of each book the program reads as printed.

Usage:
    python3 tools/audit/score.py [CODE ...] [--books a,b] [--json OUT] [--no-path]

For each printed move token of a book (every box the program draws, less
the boxes placed in no line that hold no square and no castling: words
such as "ANSWER:" that are not moves), the token counts as READ when

  - the program shows it green (ok), in a line, and
  - its move agrees with the print: the same last square, and the same
    piece where the print names a piece by a letter, and
  - every move before it in its line agrees with the print in the same way
    (a move that only looks right in a line gone wrong does not count), and
  - the print puts it, and every move before it, where the line has it (the
    path check, below).

MISPLACED counts the moves shown green whose print agrees, but whose path
the print contradicts; they are not READ, and they are counted apart from
WRONG. The path check reads the print only (path_check):
  - order: a move hangs from a move that the book prints after it (a mark of
    the parent printed right before it witnesses the parent, and so does a
    second print of a line's move in prose that follows a move of the same
    line: "the moves 10 Nc4 and 11 Ne3"; a move printed in one phrase right
    after the move before its parent: "16...Nxg2 and 17...Nxe4"; the board
    of the move's parent reached by a move printed before it on the page or
    the one before: "3 d4" after an earlier "1 e4 c5 2 Nf3 e6"; and a
    diagram right above the move that shows its board, the move being its
    caption: "Position after 6 exd5");
  - bracket: a move hangs from a move printed inside brackets that close
    before it, on the same page (the text layer's "(", ")", "[", "]"; a ")"
    after a label at a line's head, "b1)", and one inside a move's print
    before its square, "lt)b4", are none; one after it, "Wff6#).", closes;
    a move stands on the text line whose middle is nearest its own, as a
    line's box may reach over the next line), and the board it is made on
    is no board the print
    gives before the brackets ("50.Kb4 Kc6 (or the other way round, 49...Kc6
    50.Kb4 b5) 51.Ka5");
  - capture: in a typeset book, a capture whose print shows no capture mark;
  - piece: in a typeset book, a piece's move whose print is a pawn's ("f6"
    read Qf6); in a scanned one, a move of another piece than a figurine's
    junk that the book prints 50 times or more, never for that piece ("E:"
    is the Primer's rook);
  - board: after a doubtful move (amber, or failed with a move assumed) whose
    legible print shows one other legal move, the moves whose board differs
    from the one that move makes, until the boards meet again; in a typeset
    book, all moves after a doubtful one whose legible print is no legal move
    there (a failed move that the program passed over is no such move);
  - diagram: a diagram printed right after a move (in its column) whose
    clearly read squares contradict the move's board, with the same men,
    at most six squares apart, not a move or two on, not one move on from
    the move's parent (another answer to it, the game's own), not followed
    by moves the print numbers from before the next move (another study's
    board), and matching no move printed from the page before to two pages
    on: that move, its run back to where its line joins it, and all after
    it.
Each reason holds for the move and every move after it in its line (board:
the move alone; the replay decides the moves after it). With --no-path the
counts are those of the score without the path check.

OCR's slips of shape that change no move ("cs" for c5, "Khl" for Kh1,
"£4" for f4, "o-o" for castling, a space inside a square: "Ng4-e 3+", and
ClearScan's signs for f3 and f1 after a figurine: "tLlo", "tLlfJ", "tLln")
read as the square they show, and so does "C4" for c4 (the gpa and KIA
text layers). In the scanned books (Planning, KIA, the Primer, Brunthaler), a letter
that OCR prints for a file but that is no file ("t", "H" or "U" for f, "k"
for c) reads as that file only where the print, read literally, is no legal move in the position
and the twin leaves the program's move as the one legal move it shows; a
rank printed with no file before it (the Primer's OCR loses the f-file
letter: "\\x185" for Nf5, "5" for f5, "\\x186" for Nf3) reads so as the f-file
square, and the figurine's junk before a square counts as the piece the
book's glyph table gives it, where it gives one piece (the whole table,
from the reading's state: three uses or more, nine in ten of them that
piece; the junk may begin with a letter of the notation, "B:" for the
Primer's rook, or be a file letter before a capture mark, "gxf'7" for Rxf7).
Where such a print ends in a check sign, only the moves that give check are
moves it may show. The twin letters "h" and "b", both files, count only for
a move that the print bears out a second time, by a check sign on a move
that gives check ("i.h6t" for Bb6+; "Nb3" stays Nb3, and a capture mark
bears nothing out: Planning p93 prints "38 Rxh6", read Rxb6). "c" and "e"
are never twins (KIA p35 prints "18...Nxc5", read Nxe5; the Primer p66
"2.Qe5+", read Qc5+). An "l" for a rank is the first rank, and the second
or the seventh only after the f-file's letter, where OCR sets "fl" for the
square (Planning p104 prints "12 Qd1", read Qd7). In long
notation the square the piece leaves is printed, so the move is one from
that square: the "fl" set for an f-file square is then f1, f2, f3 or f7,
and the "H" set for a rank and its "+" any rank with check ("Qc5-fl" for
Qc5-f2, "Bd6-hH" for Bd6-h2+). What follows a promotion's "=" is the new
piece and holds no square ("c8=Wft" for c8=Q+). Junk that the reading's
table holds as a piece and the file of its square together (KIA's one
glyph for the king and the f, "\\x9e8" for Kf8; the Primer's "JU4" for Rf4)
reads, with the rank after it, as that piece's move to that square. The
success rate of a book is READ / TOKENS. It also prints the moves shown
green against the print (WRONG), the measure of the silent errors. The
check compares squares and piece letters with the text layer, so in a
scanned book an OCR slip outside those listed can count a right move as
wrong; the rate is checked against page pictures each round
(tools/audit/page.py).
With several codes, the books are compared column by column.
"""
import argparse
import json
import pickle
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import books  # noqa: E402

SQ = re.compile(r"[a-h][1-8]")
CASTLE = re.compile(r"[0Oo]-?[0Oo]")
# OCR's slips of shape, which change no move (gpa's bold font sets "G" for 6,
# p63 "NbG" for Nb6): the letter or sign OCR prints
# for a file or a rank character. A move whose printed square reads so is
# the same move; any other difference of square or piece is a misreading.
FILE_SLIP = {"£": "f", "C": "c"}
RANK_SLIP = {"l": "1", "I": "1", "i": "1", "!": "1", "|": "1", "t": "1",
             "s": "58", "S": "58", "B": "8", "Z": "2", "z": "2", "O": "0", "G": "6"}


def _norm(s):
    return (s or "").replace("–", "-")


def _joined(raw):
    """raw without the spaces OCR set inside a move ("Ng4-e 3+", "Kf2-e l")."""
    return (raw or "").replace(" ", "")


def squares(raw):
    """Every square the printed token raw may show, OCR's slips of shape read."""
    out = []
    for i in range(len(raw) - 1):
        f = FILE_SLIP.get(raw[i], raw[i])
        if f not in "abcdefgh":
            continue
        r = raw[i + 1]
        ranks = r if r in "12345678" else RANK_SLIP.get(r, "")
        found = {f + x for x in ranks if x in "12345678"}
        if found:
            out.append((i, found))
    return out


# ClearScan's signs for a whole square, after a figurine's junk: "tLlo",
# "'bO", "tLlfJ" for f3 and "tLln" for f1. They count only after a short
# prefix (the figurine) and where the token shows no other square.
WHOLE_SQUARE = (("fJ", "f3"), ("o", "f3"), ("O", "f3"), ("n", "f1"), ("B", "f3"))


def whole_square(raw):
    core = raw.rstrip("!?+#t .,")
    for sign, sq in WHOLE_SQUARE:
        if core.endswith(sign) and 1 <= len(core) - len(sign) <= 4:
            return sq
    return None


def before_promotion(raw, san, glyphs=None):
    """The print of a promotion up to its "=": what follows it is the new
    piece ("c8=Wft", "a8='et", the queen's figurine and a check), and holds
    no square. None where the print names another piece than san promotes to
    (by a letter, or by junk that the glyph table gives one piece), and
    where the print shows a pawn's promotion and san promotes nothing (the
    Primer p211 prints "3.b8=Q" for "b8='i'", read as Bb8)."""
    if "=" in raw and "=" not in san and re.match(r"(?:[a-h]x)?[a-h][18]=\S", raw):
        return None
    if "=" not in san or "=" not in raw:
        return raw
    head, tail = raw.split("=", 1)
    new = san.split("=")[1][:1]
    tail = re.sub(r"[t+#†!?]+$", "", tail)
    if len(tail) == 1 and tail in "QRBN" and tail != new:
        return None
    named = (glyphs or {}).get(tail)
    if named and named != new:
        return None
    return head


def junk_piece(raw, glyphs):
    """The piece of the junk that raw begins with, where the junk itself
    begins with a piece's letter and the glyph table gives it one piece
    (the Primer's "B:" is the rook's figurine: "B:cl" prints Rc1)."""
    for k in range(min(len(raw), 6), 1, -1):
        p = (glyphs or {}).get(raw[:k])
        if p:
            return p
    return None


def agrees(raw, san, glyphs=None):
    """The move san agrees with the printed token raw."""
    raw, san = _joined(_norm(raw)), _norm(san)
    if not san:
        return False
    if re.fullmatch(r"8[.,]?", raw):
        return re.sub(r"[+#]$", "", san) == "f3"
    if san.startswith("O-O"):
        m = CASTLE.search(raw)
        long_ = bool(re.search(r"[0Oo]-?[0Oo]-?[0Oo]", raw))
        return bool(m) and long_ == san.startswith("O-O-O")
    raw = before_promotion(raw, san, glyphs)
    if raw is None:
        return False
    ss = SQ.findall(san.split("=")[0])
    sq = squares(raw)
    if not sq and whole_square(raw):
        sq = [(len(raw), {whole_square(raw)})]
    if not ss or not sq or ss[-1] not in sq[-1][1]:
        return False
    if raw[:1] in "KQRBN" and san[:1] in "KQRBN" and raw[:1] != san[:1] \
            and junk_piece(raw, glyphs) != san[:1]:
        return False
    # a capture mark printed before the square ("Rxe7+", "tDxf6") makes a capture
    pos = sq[-1][0]
    if "x" in raw[max(0, pos - 2):pos] and "x" not in san:
        return False
    if raw[:1] in "KQRBN" and san[:1].islower():
        return False
    return True


# The scanned books, whose text layer is OCR's: only there may a letter be
# another letter's twin.
TWIN_BOOKS = {"planning", "kia", "primer", "brunthaler", "tal"}
FILES_BOOKS = {"dvoretsky"}
FILES_CAPTURE = re.compile(r"ab|ba|bc|cb|cd|dc|de|ed|ef|fe|fg|gf|gh|hg")


def files_agrees(raw, san):
    core = re.sub(r"[!?+#†‡t.,;:)]+$", "", _joined(_norm(raw)))
    if not FILES_CAPTURE.fullmatch(core):
        return None
    return bool(re.match(core[0] + "x" + core[1] + "[1-8]", _norm(san)))


POSSESSIVE = re.compile(r"[A-Za-z]{2,}['’]s[:.,;!?]*")

# OCR's slips that change a square's letter into another square's letter
# (b/h and c/e in ClearScan, "t" for f, "C" for c, "fl" for f1, f2 or f7): such a
# print may show either square, so it counts as the program's move only where
# the print read literally is no legal move in the position and the slip
# leaves the program's move as the one legal move it can show.
# (b/h and c/e are left out: both are files, so where the print shows
# "c3" and the line's position is wrong, e3 would pass for a slip; KIA p95
# prints "19 Nc3" and p144 "9...Qe5", which the program read Ne3 and Qc8.)
FILE_TWIN = {"C": "c", "t": "f", "H": "f", "U": "f", "k": "c", "r": "f", "£": "f"}
RANK_TWIN = {"l": "127", "i": "17", "I": "17", "t": "17", "!": "1", "|": "1",
             "s": "58", "S": "58", "B": "8", "Z": "2", "z": "2"}


# The twins among the file letters themselves (ClearScan and the Primer's OCR
# set "h" for b, and ClearScan "b" for h). Both letters are files, so such a
# print may show its twin only where the print bears the move out a second
# time (agrees_here: a check sign on a move that gives check). A capture
# mark is no such witness, and "c" and "e" are no such twins: on the page,
# 6 of the 16 moves that c/e with a check or a capture let pass were wrong
# (KIA pp. 35, 275, 276, Planning p39, the Primer pp. 66, 185), and so was
# the one b/h move that a capture mark alone bore out (Planning p93).
WIDE_TWIN = {"b": "bh", "h": "hb"}


def twin_squares(raw, wide=False):
    out = []
    for i in range(len(raw) - 1):
        files = FILE_TWIN.get(raw[i], raw[i] if raw[i] in "abcdefgh" else "")
        if wide:
            files = WIDE_TWIN.get(raw[i], files)
        r = raw[i + 1]
        ranks = r if r in "12345678" else RANK_TWIN.get(r, "")
        if r == "l" and "f" not in files:
            # "fl" is OCR's sign for an f-file square; after another file
            # letter an "l" is the first rank
            ranks = "1"
        found = {f + x for f in files for x in ranks}
        if found:
            out.append((i, found))
    # The Primer's OCR loses the f-file letter ("N5" for Nf5, "\x185", "ex5")
    # and prints f3 as "6" ("\x186" for Nf3): a rank with no file before it
    # may show the f-file square of that rank (f3 as well, for a "6").
    have = {i for i, _ in out} | {i + 1 for i, _ in out}
    for i, r in enumerate(raw):
        if r not in "12345678" or i in have:
            continue
        if i and (raw[i - 1] in "abcdefgh" or raw[i - 1] in FILE_TWIN):
            continue
        out.append((i, {"f" + r} | ({"f3"} if r == "6" else set())))
    out.sort(key=lambda t: t[0])
    return out


def glyph_counts(name, code=None):
    """The whole glyph table of a reading, junk -> {piece: count}, from the
    builder's state kept beside it (book.json lists the thirty commonest
    junks only, each under its likeliest piece). None where no state is kept."""
    p = books.cache_dir(code) / f"{name}.pkl"
    if not p.exists():
        return None
    try:
        with open(p, "rb") as f:
            _, keep = pickle.load(f)
        return with_ligatures({j: dict(c) for j, c in keep["glyphs"].counts.items()},
                              keep["glyphs"])
    except Exception:
        return None


LIGATURE = "piece and file"


def with_ligatures(counts, model):
    """counts with the junk that the reading's table holds as a piece and
    the file of its square together, under the key (LIGATURE, junk) and as
    (piece, file letter): junk that the book prints before a rank alone, at
    least three times and nearly always for that piece on that file, and
    hardly ever before a file letter (movetext.GlyphModel.ligature). KIA's
    font draws the king and the f as one glyph, which the text layer holds
    as one character ("\\x9e8" prints Kf8 on pp. 142, 211, 224, 252, 270,
    "\\x9e3" Kf3 on p58, "\\x9e7" Kf7 on p159); the Primer's OCR sets "JU"
    and "\\xdfU" for the rook and the f ("JU4" prints Rf4 on pp. 297, 329,
    347, "\\xdfU6" Rf6 on pp. 85, 187, 329) and "J\\x1dM" for the rook and
    the d ("J\\x1dM1t" prints Rd1+ on p77, pp. 196, 397 likewise)."""
    for junk in list(getattr(model, "lig_counts", None) or {}):
        hit = model.ligature(junk)
        if hit:
            counts[(LIGATURE, junk)] = (hit[0], "abcdefgh"[hit[1]])
    return counts


def ligature_move(raw, glyphs):
    """(piece, square) where the print raw is junk that the table holds as
    a piece and its file (with_ligatures), a rank, and nothing but a check
    sign or a mark after it; None otherwise."""
    text = _joined(_norm(raw))
    for key, hit in (glyphs or {}).items():
        if isinstance(key, tuple) and key[0] == LIGATURE:
            m = re.fullmatch(re.escape(key[1]) + r"([1-8])[t+#†‡!?]*", text)
            if m:
                return hit[0], hit[1] + m.group(1)
    return None


def glyph_pieces(book, counts=None):
    """The piece each figurine's junk stands for, where the book's glyph table
    (learnt from the tokens only one reading fitted) gives it one piece: three
    uses or more, nine in ten of them that piece. counts is the whole table
    (glyph_counts); without it the table is book.json's short list."""
    by = {}
    if counts is not None:
        by = counts
    else:
        for g in book.get("glyphs") or []:
            c = by.setdefault(g["junk"], {})
            c[g["piece"]] = c.get(g["piece"], 0) + g["count"]
    out = {}
    for junk, c in by.items():
        if isinstance(junk, tuple):
            out[junk] = c           # junk for a piece and its file (with_ligatures)
            continue
        top = max(c, key=c.get)
        if c[top] >= 3 and c[top] >= 0.9 * sum(c.values()):
            out[junk] = top
    return out


def printed_junk(raw, n):
    """The junk a print begins with, as it stands: its first n characters
    that are no apostrophe, with the apostrophes among them and right after
    them ("'ii'" of "'ii'h1"). The print is compared with its apostrophes
    dropped, but a junk is looked up as the book prints it: "'W" is another
    junk than "W"."""
    out, k = [], 0
    for ch in raw:
        if ch != "'":
            if k == n:
                break
            k += 1
        out.append(ch)
    return "".join(out) if n else ""


LONG = re.compile(r"([a-h£][1-8lISsB])[-–—x:×]([a-h£])(.)")


def long_move(raw):
    """Long notation ("Qc5-f2"): the squares the print's last move leaves and
    reaches, each as the set of squares its characters may show, and whether
    the print shows a check by the "H" that ClearScan sets for a rank and its
    "+" ("Bd6-hH" prints Bd6-h2+). The "fl" that OCR sets for an f-file
    square is f1, f2, f3 or f7 here (Brunthaler p136 prints "f4-f3+" for
    "f4-fl+"), since the square the move leaves tells which. None where raw
    is no long notation."""
    m = None
    for m in LONG.finditer(raw):
        pass
    if not m:
        return None
    org = squares(m.group(1))
    f, r = FILE_SLIP.get(m.group(2), m.group(2)), m.group(3)
    if r in "12345678":
        ranks = r
    elif r == "H":
        ranks = "12345678"
    elif f == "f" and r == "l":
        ranks = "1237"
    else:
        ranks = "1" if r == "l" else RANK_TWIN.get(r, "")
    if not org or not ranks:
        return None
    return org[-1][1], {f + x for x in ranks}, r == "H"


def shows_check(raw):
    """The print ends in a check sign ("+", "#", OCR's "t") after a square,
    or in long notation's "H" (a rank and its "+")."""
    bare = re.sub(r"[!?]+$", "", raw)
    m = re.search(r"[t+#†‡]+$", bare)
    if m and twin_squares(bare[:m.start()], wide=True):
        return True
    lm = long_move(bare)
    return bool(lm and lm[2])


def twin_agrees(raw, san, glyphs=None, frm=None, wide=False):
    # the Primer's OCR sets the ligature "ffi" for f8 (p314 prints Kf8 for
    # "'it>ffi"); "fi" for f7 is RANK_TWIN's "i" (p165 Kf7 for "@fi")
    raw = before_promotion(_joined(_norm(raw)), _norm(san), glyphs)
    if raw is None:
        return False
    raw0, raw = raw, raw.replace("'", "").replace("ffi", "f8")
    # a check's "t" and the marks after it ("i.xflt!") are no square, where
    # the print shows a square before them
    bare = re.sub(r"[t!?+#]+$", "", raw)
    if bare != raw and twin_squares(bare):
        raw = bare
    ss = SQ.findall(_norm(san).split("=")[0])
    piece = san[:1] if san[:1] in "KQRBN" else "P"
    lm = long_move(raw)
    if lm and frm:
        # long notation names the square the piece leaves: the move is one
        # from that square to a square the print may show
        org, dest, _ = lm
        if not ss or frm not in org or ss[-1] not in dest:
            return False
        m = list(LONG.finditer(raw))[-1]
        want = (glyphs or {}).get(printed_junk(raw0, m.start()))
        if want and want != piece:
            return False
        return not (raw[m.start() + 2] in "x×" and "x" not in san)
    sq = twin_squares(raw, wide)
    if not ss or not sq or ss[-1] not in sq[-1][1]:
        return False
    # a pawn's print ("h4", "cs", "exf6") stays a pawn's move, unless its
    # first letter is the junk of san's piece in the glyph table and a
    # capture mark follows it (the Primer's "g" is the rook's figurine:
    # p339 prints Rxf7 for "gxf'7")
    lead = (glyphs or {}).get(raw[:1]) if raw[:1] in "abcdefgh" and raw0[1:2] == "x" else None
    if re.match(r"[a-h][1-8xsSlIiBZz]", raw) and not san[:1].islower() and lead != piece:
        return False
    if re.match(r"[KQRBN][a-hx]", raw) and raw[:1] != (san[:1] if san[:1] in "KQRBN" else ""):
        # Brunthaler's text layer sets "K" for the bishop's figurine (p154
        # prints "3.Bd2-f4#" where it reads "Kd2-f4#"): a bishop's move,
        # where the print names the square the bishop comes from (frm)
        if not (raw[0] == "K" and san[:1] == "B" and frm and raw[1:4] in (frm + "-", frm + "x")):
            return False
    core = raw.rstrip("!?+#t ")
    if not squares(core) and re.search(r"[1-8]$", core):
        # a lost f-file letter: a bare rank ("5", "ex5") is a pawn's move,
        # a rank after a figurine's junk a piece's
        pawn = bool(re.fullmatch(r"([a-h]x)?[tHU]?[1-8]", core)) and not (lead and lead == piece)
        if pawn != (piece == "P"):
            return False
    pos = sq[-1][0]
    # the figurine's junk before the square names its piece
    pre = raw[:pos].rstrip("x")
    want = (glyphs or {}).get(printed_junk(raw0, len(pre)))
    if want and not (pre in "abcdefgh" and san[:2] == pre + "x") and want != piece:
        return False
    return not ("x" in raw[max(0, pos - 2):pos] and "x" not in san)


def borne_out(raw, san):
    """The print bears the move san out a second time: it shows a check sign
    and san gives check."""
    return shows_check(raw) and san[-1:] in "+#"


def agrees_here(raw, san, fen, glyphs=None):
    if POSSESSIVE.fullmatch(_norm(raw or "").strip()):
        return False
    return _agrees_here(raw, san, fen, glyphs)


def _agrees_here(raw, san, fen, glyphs=None):
    """The move san agrees with raw, read literally or, where the literal
    reading is no legal move in the position fen, read with a twin slip that
    leaves san the one legal move it shows (of the piece the book's glyph
    table gives the figurine's junk, where it gives one, and giving check
    where the print shows a check sign). The twin file letters b and h
    count only for a move that the print bears out a second time (borne_out),
    and that is the one such move."""
    lig = ligature_move(raw, glyphs)
    if lig is not None:
        # junk for a piece and its file, and a rank: that piece's move to
        # that square, taking nothing (a capture's mark would stand between)
        return bool(san) and "x" not in san and SQ.findall(san.split("=")[0])[-1:] == [lig[1]] \
            and (san[:1] if san[:1] in "KQRBN" else "P") == lig[0]
    if agrees(raw, san, glyphs):
        return True
    if not fen or not san or san.startswith("O-O"):
        return False
    import chess
    try:
        board = chess.Board(fen if len(fen.split()) > 4 else fen + " - 0 1")
        moves = list(board.legal_moves)
        legal = [board.san(m) for m in moves]
    except ValueError:
        return False
    frm = {m: chess.square_name(mv.from_square) for m, mv in zip(legal, moves)}
    # a move the print shows literally blocks the twin readings, unless the
    # figurine's junk names another piece ("i.h6t", a bishop's, is no pawn's h6)
    text = _joined(_norm(raw)).replace("'", "")
    sq = squares(text)
    want = (glyphs or {}).get(printed_junk(_joined(_norm(raw)), len(text[:sq[-1][0]].rstrip("x")))) \
        if sq else None
    # (in long notation, a move the print shows is one from the square it names)
    lm = long_move(text)
    if any(agrees(raw, m, glyphs) and (not lm or frm[m] in lm[0])
           and (not want or (m[:1] if m[:1] in "KQRBN" else "P") == want) for m in legal):
        return False
    cands = [m for m in legal if twin_agrees(raw, m, glyphs, frm[m])]
    if shows_check(text):
        cands = [m for m in cands if m[-1:] in "+#"]
    if cands == [san]:
        return True
    return [m for m in legal if twin_agrees(raw, m, glyphs, frm[m], wide=True)
            and borne_out(text, m)] == [san]


# ---------------------------------------------------------------------------
# The path the print gives a move (MISPLACED)
#
# A move whose own print agrees can still stand where the book does not put
# it: hung from a move of another note, after a move printed later, on a
# board that the print contradicts. Such a move is MISPLACED: it is shown
# green, it is not READ, and it is no move against its own print (WRONG).
# The check reads the print only: the order of the printed moves, the
# brackets around them, their capture marks and figurines, the moves the
# prints of doubtful moves show, and the diagrams' squares that the board
# reader saw clearly. Each reason below holds for the move and every move
# after it in its line.

REASONS = {
    "order": "hung from a move the print does not put before it",
    "bracket": "hung from a move inside brackets that close before it",
    "capture": "shown as a capture where the print shows none",
    "piece": "shown as another piece than the print's figurine",
    "board": "after a doubtful move whose print shows another move",
    "diagram": "on a board that the diagram printed after it contradicts",
}


def piece_of(san):
    return san[:1] if san and san[:1] in "KQRBN" else "P"


def printed_figurine(raw):
    """The figurine's junk before the print's last square, as the book prints
    it; None where the print shows no square or a file letter stands there (a
    file letter may be a pawn's capture as well: "hxc4" prints bxc4)."""
    if not raw:
        return None
    joined = _joined(_norm(raw))
    text = joined.replace("'", "")
    sq = squares(text)
    if not sq:
        return None
    pre = text[:sq[-1][0]].rstrip("x")
    if not pre or pre in tuple("abcdefgh"):
        return None
    return printed_junk(joined, len(pre))


SURE_JUNK = 50     # uses of a junk, none of them for the piece read, that make it sure


def named_piece(raw, san, glyphs):
    """The piece that the figurine's junk before the print's square names in
    the book's glyph table, where san is no pawn's capture from a file letter
    that is that junk; None where the table names none."""
    if not glyphs or not raw:
        return None
    joined = _joined(_norm(raw))
    text = joined.replace("'", "")
    sq = squares(text)
    if not sq:
        return None
    pre = text[:sq[-1][0]].rstrip("x")
    if pre in tuple("abcdefgh"):
        # a file letter may be a pawn's capture as well ("hxc4" prints bxc4)
        return None
    return glyphs.get(printed_junk(joined, len(pre))) if pre else None


PAWN_FORM = re.compile(r"[a-h](?:[x:][a-h])?[1-8]")


def print_moves(raw, fen, glyphs=None, twins=False):
    """The legal moves in the position fen that the print raw may show: read
    literally (a pawn's form, "b4" or "exd5", shows a pawn's move; a piece
    letter or a junk the glyph table names, that piece's) and, in a scanned
    book, read with OCR's twin slips as agrees_here reads them."""
    import chess
    if not raw or not fen:
        return []
    try:
        board = chess.Board(fen if len(fen.split()) > 4 else fen + " - 0 1")
        moves = list(board.legal_moves)
        legal = [board.san(m) for m in moves]
    except ValueError:
        return []
    frm = {m: chess.square_name(mv.from_square) for m, mv in zip(legal, moves)}
    lig = ligature_move(raw, glyphs)
    if lig is not None:
        return [m for m in legal if "x" not in m and piece_of(m) == lig[0]
                and SQ.findall(m.split("=")[0])[-1:] == [lig[1]]]
    core = re.sub(r"[!?+#t†‡ ]+$", "", _joined(_norm(raw)))
    lit = [m for m in legal if agrees(raw, m, glyphs)]
    if PAWN_FORM.fullmatch(core):
        lit = [m for m in lit if piece_of(m) == "P"]
    lit = [m for m in lit if named_piece(raw, m, glyphs) in (None, piece_of(m))]
    text = _joined(_norm(raw)).replace("'", "")
    lm = long_move(text)
    if lm:
        lit = [m for m in lit if frm[m] in lm[0]]
    if not twins:
        # a typeset print shows its capture mark and the file or rank that
        # tells two pieces apart
        if not re.search(r"[x:×]", core) and not FILES_CAPTURE.fullmatch(core):
            lit = [m for m in lit if "x" not in m]
        dis = re.fullmatch(r"[KQRBN]([a-h1-8])[x:]?[a-h][1-8].*", core)
        if dis:
            lit = [m for m in lit if dis.group(1) in frm[m]]
        return lit
    # in a scanned book, the moves that OCR's slips may show as well
    cands = [m for m in legal if twin_agrees(raw, m, glyphs, frm[m])]
    if shows_check(text):
        cands = [m for m in cands if m[-1:] in "+#"]
    if not cands:
        cands = [m for m in legal if twin_agrees(raw, m, glyphs, frm[m], wide=True)
                 and borne_out(text, m)]
    return lit + [m for m in cands if m not in lit]


LEGIBLE = re.compile(r"(?:[KQRBN][a-h1-8]?|[a-h])?[x:]?[a-h][1-8](?:=?[QRBN])?|[0O]-[0O](?:-[0O])?")
# OCR's print of a move: a figurine's junk (no number in it), a capture
# mark, and a clean square at its end
OCR_MOVE = re.compile(r"[^0-9]{0,5}?[x:]?[a-h][1-8]")


def legible(raw, typeset=True):
    """The print shows its move plainly: in a typeset book, a piece letter, a
    square and nothing else but the signs after a move; in a scanned one,
    junk for a figurine and a square that ends it, OCR's slips of a square
    ("cs", "fl") and long notation left out."""
    core = re.sub(r"[!?+#†‡ ]+$", "", _joined(_norm(raw)))
    if typeset:
        return bool(LEGIBLE.fullmatch(core))
    core = re.sub(r"t$", "", core)
    return bool(OCR_MOVE.fullmatch(core)) and not long_move(core)


def _placement(fen):
    return (fen or "").split(" ")[0]


LABEL = re.compile(r"[A-Za-z]?\d{0,3}")


def page_brackets(doc_page):
    """The lines of a page's text layer (their boxes, in the text's order) and
    its brackets: (line, x, char). A ")" after nothing but a label at the
    head of its line ("b1)", "c31)", "a)", "B)") is a label's, no bracket."""
    lines, marks = [], []
    d = doc_page.get_text("rawdict")
    for bl in d["blocks"]:
        for ln in bl.get("lines", []):
            chars = [c for sp in ln["spans"] for c in sp["chars"]]
            if not chars:
                continue
            i = len(lines)
            lines.append([round(v, 1) for v in ln["bbox"]])
            text = "".join(c["c"] for c in chars)
            for j, c in enumerate(chars):
                if c["c"] in "()[]":
                    if c["c"] in ")]" and LABEL.fullmatch(text[:j].strip()) and text[:j].strip():
                        continue
                    x = (c["bbox"][0] + c["bbox"][2]) / 2
                    marks.append((i, round(x, 1), c["c"]))
    return {"lines": lines, "brackets": marks}


def book_brackets(name):
    """page_brackets of every page of the book, kept beside the readings
    (output/audit/layout/<book>.json): the print does not change with the
    code."""
    import os
    base = Path(os.environ.get("AUDIT_CACHE", books.MAIN / "output" / "audit")) / "layout"
    base.mkdir(parents=True, exist_ok=True)
    p = base / f"{name}.json"
    src = books.laid_out(name)
    stamp = f"{src.stat().st_size}:{int(src.stat().st_mtime)}"
    if p.exists():
        try:
            d = json.loads(p.read_text())
            if d.get("stamp") == stamp:
                return {int(k): v for k, v in d["pages"].items()}
        except Exception:
            pass
    import pymupdf
    doc = pymupdf.open(src)
    pages = {i + 1: page_brackets(pg) for i, pg in enumerate(doc)}
    p.write_text(json.dumps({"stamp": stamp, "pages": pages}))
    return pages


def text_bracket(raw, ch):
    """The bracket ch that the print raw holds is the text's own: a closing
    one after the print's last square, where the print opens no bracket of
    its kind ("Wff6#).", not "d2(d3)!!")."""
    if ch not in ")]":
        return False
    sq = list(SQ.finditer(raw))
    opening = "(" if ch == ")" else "["
    return bool(sq) and ch in raw[sq[-1].end():] and opening not in raw


def bracket_depths(book, brackets):
    """{mark key: the brackets open around it on its page}, each bracket as
    (page, its number on the page). A page's brackets are counted from its
    head: a bracket open across a page break is not seen."""
    out = {}
    for pg in book["pages"]:
        lay = (brackets or {}).get(pg["page"])
        if not lay:
            continue
        lines = lay["lines"]
        events = []
        inside = {}
        for m in pg["marks"]:
            x0, y0, x1, y1 = m["bbox"]
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            # the line whose middle is nearest the mark's: a text line's box
            # may reach over the next line (a tall glyph in it)
            near = [(abs((b + d) / 2 - cy), d - b, i) for i, (a, b, c, d) in enumerate(lines)
                    if b - 1 <= cy <= d + 1 and a - 2 <= cx <= c + 2]
            li = min(near)[2] if near else None
            if li is not None:
                events.append(((li, cx), 1, m["key"]))
                inside.setdefault(li, []).append((x0, x1, m.get("raw") or ""))
        for li, x, ch in lay["brackets"]:
            # a bracket inside a move's print is OCR's junk for a figurine
            # ("lt)b4"), but for one that closes after the print's square, the
            # text's own ("12.Wff6#)." ends a note)
            if not any(a - 0.5 <= x <= b + 0.5 and not text_bracket(raw, ch)
                       for a, b, raw in inside.get(li, ())):
                events.append(((li, x), 0, ch))
        events.sort(key=lambda e: e[0])
        stack, n = [], 0
        for _, kind, what in events:
            if kind == 1:
                out[what] = tuple(b for b, _ in stack)
            elif what in "([":
                n += 1
                stack.append(((pg["page"], n), what))
            else:
                # a closing bracket closes the last one of its kind, and any
                # left open inside it; one with none of its kind open is no bracket
                want = "(" if what == ")" else "["
                if any(ch == want for _, ch in stack):
                    while stack and stack.pop()[1] != want:
                        pass
    return out


def path_check(book, fits_san, glyphs=None, twins=False, typeset=False, brackets=None, counts=None):
    """The marks whose path the print contradicts: {mark key: (reason,
    node where it begins)}. fits_san(node id, san) tells whether the print
    of the node shows the move san (the score's own reading of a print)."""
    import chess
    nodes = book["nodes"]
    pos, of_node, box = {}, {}, {}
    for pg in book["pages"]:
        for i, m in enumerate(pg["marks"]):
            pos[m["key"]] = (pg["page"], i)
            box[m["key"]] = m["bbox"]
            if m.get("node") in nodes:
                of_node.setdefault(m["node"], []).append(m["key"])
    depth = bracket_depths(book, brackets) if brackets else {}
    captions = caption_diagrams(book)
    # the marks of each board (placement and side to move), for a move whose
    # parent the print gives before it by another line that reaches its board
    on_board = {}
    for nid, keys in of_node.items():
        b = board_key(nodes[nid].get("fen"))
        if b:
            on_board.setdefault(b, []).extend(keys)

    def printed_parent(nid):
        p = nodes[nid].get("parent")
        while p in nodes and not of_node.get(p):
            p = nodes[p].get("parent")
        return p if p in nodes else None

    mark_why = {}

    def board_printed_before(key, nid, here):
        """the board the move nid is made on is the board after a move that
        the print gives on this page or the page before, before the move and
        in its place, in no bracket closed before the move ("1 e4 c5 2 Nf3 e6
        3 d3 ... after 3 d4", where the game's own 1 e4 c5 2 Nf3 e6 comes
        later; "49...b5 50.Kb4 Kc6 (or the other way round, 49...Kc6 50.Kb4
        b5) 51.Ka5", read after the bracket's 50...b5)"""
        p = nodes[nid].get("parent")
        b = board_key(nodes[p].get("fen")) if p in nodes else None
        return bool(b) and any(here[0] - 1 <= pos[k][0] and pos[k] < here and node_of[k] != p
                               and mark_why.get(k) is None
                               and set(depth.get(k, ())) <= set(depth.get(key, ()))
                               for k in on_board.get(b, ()))

    def mark_edge(key, nid):
        """why the mark key of node nid stands where the print does not put
        it, or None. Only a mark of the parent that stands where the print
        puts it witnesses the parent's place."""
        p = printed_parent(nid)
        if p is None or key not in pos:
            return None
        here = pos[key]
        if key in captions and shows_board(captions[key], nodes[nid].get("fen")):
            # the caption of a diagram that shows the move's board ("Position
            # after 6 exd5" under the board after the game's 6 exd5)
            return None
        # (a mark of the parent printed right before the move witnesses it,
        # though that mark comes before the parent's own parent: "b) 10 Qe2
        # Qe7" printed before the game's own "9 e3 Bd6 10 Qe2")
        before = [k for k in of_node[p] if pos[k] < here
                  and (mark_why.get(k) is None
                       or (mark_why.get(k) == "order" and pos[k] == (here[0], here[1] - 1)))]
        if not before:
            return None if board_printed_before(key, nid, here) else "order"
        if any(pos[k][0] < here[0] for k in before):
            return None
        if key not in depth:
            return None
        known = [k for k in before if k in depth]
        if not known or any(set(depth[k]) <= set(depth[key]) for k in known):
            return None
        return None if board_printed_before(key, nid, here) else "bracket"

    node_of = {k: nid for nid, keys in of_node.items() for k in keys}
    order = sorted(node_of, key=pos.get)
    for key in order:
        mark_why[key] = mark_edge(key, node_of[key])
    # a second print of a move that its line prints in its place as well,
    # straight after a move of the same line that it follows by a move or
    # two (prose that names one side's moves: "the moves 10 Nc4 and 11 Ne3");
    # and a move printed straight after a move of its line that it follows by
    # two, the move between left out ("so that 16...Nxg2 and 17...Nxe4 no
    # longer wins a pawn", the game's 17 Kxg2 printed after it)
    by_place = {pos[k]: k for k in order}
    for key in order:
        nid = node_of[key]
        if not mark_why[key]:
            continue
        prev = by_place.get((pos[key][0], pos[key][1] - 1))
        p = nodes[nid].get("parent")
        gp = nodes[p].get("parent") if p in nodes else None
        if any(mark_why[k] is None for k in of_node[nid] if k != key):
            if prev and node_of.get(prev) in {p, gp} - {None}:
                mark_why[key] = None
        elif mark_why[key] == "order" and prev and gp is not None and node_of.get(prev) == gp \
                and mark_why.get(prev) is None and same_phrase(box[prev], box[key]) \
                and depth.get(prev) == depth.get(key):
            mark_why[key] = None

    def node_edge(nid):
        n = nodes[nid]
        keys = of_node.get(nid)
        if not keys:
            return None
        whys = [mark_why[k] for k in keys]
        why = None if any(w is None for w in whys) else whys[0]
        if why is None and n.get("san") and n.get("raw"):
            raw, san = n["raw"], n["san"]
            core = re.sub(r"[!?+#t†‡ ]+$", "", _joined(_norm(raw)))
            if typeset and "x" in san and not re.search(r"[x:×]", raw) \
                    and not FILES_CAPTURE.fullmatch(re.sub(r"[!?+#†‡t.,;:)]+$", "", _joined(_norm(raw)))):
                why = "capture"
            elif typeset and PAWN_FORM.fullmatch(core) and piece_of(san) != "P":
                why = "piece"
            elif twins and counts and fits_san(nid, san):
                # a junk that the book prints for one piece only, many times
                # over and never for this one (a junk may stand for several
                # pieces in several fonts: Planning's "lb" prints a knight
                # and, in bold, a rook)
                c = counts.get(printed_figurine(raw)) or {}
                if sum(c.values()) >= SURE_JUNK and not c.get(piece_of(san)):
                    why = "piece"
        return why

    bad = {}        # node -> (reason, node where it begins), for the node alone

    # moves after a doubtful move whose legible print shows another legal
    # move: they stand on another board than the book's, until the boards
    # meet again. A failed move that the program passed over (no move made)
    # leaves the board as it was, and may be no move of the line at all.
    for nid, n in nodes.items():
        st = n.get("status")
        if st not in ("guessed", "ambiguous", "failed") or not n.get("raw") or not n.get("children"):
            continue
        made = n.get("san") if st != "failed" else n.get("assumed")
        if not made or fits_san(nid, made) or not legible(n["raw"], typeset):
            continue
        if twins and twin_agrees(n["raw"], made, glyphs, wide=True):
            # a slip of OCR may show the program's move ("b4" prints h4)
            continue
        p = n.get("parent")
        fen = nodes[p].get("fen") if p in nodes else None
        if not fen:
            continue
        shown = print_moves(n["raw"], fen, glyphs, twins)
        if not shown and typeset:
            # the book's move cannot be made on the program's board
            for g in n.get("children", []):
                _mark_all(nodes, g, ("board", nid), bad)
            continue
        if len(shown) != 1 or shown[0] == made:
            continue
        board = chess.Board(fen if len(fen.split()) > 4 else fen + " - 0 1")
        board.push_san(shown[0])
        todo = [(c, board) for c in n.get("children", [])]
        while todo:
            c, b0 = todo.pop()
            cn = nodes.get(c)
            if not cn:
                continue
            # the move the program made there (a failed move: the one it
            # assumed, or none where it passed over the print)
            made_here = cn.get("san") or cn.get("assumed")
            b1 = b0.copy()
            if made_here:
                try:
                    b1.push_san(made_here)
                except ValueError:
                    b1 = None
            if b1 is not None and b1.board_fen() == _placement(cn.get("fen")):
                continue
            bad.setdefault(c, ("board", nid))
            for g in cn.get("children", []):
                if b1 is None:
                    _mark_all(nodes, g, ("board", nid), bad)
                else:
                    todo.append((g, b1))

    # a diagram printed right after a move shows the board after it: where
    # the squares the board reader saw clearly contradict the move's board,
    # and no move printed on the page or the one before has the diagram's
    # board, the move stands on another board than the book's, and so do the
    # moves of its run (back to where the line joins it) and all after it
    for nid, why in diagram_contradictions(book, of_node, pos).items():
        for x in why[1]:
            bad.setdefault(x, ("diagram", nid))
        for g in nodes[nid].get("children", []):
            _mark_all(nodes, g, ("diagram", nid), bad)

    memo = {}

    def node_state(nid):
        """(reason, node) where the path to nid leaves the print, or None"""
        if nid in memo:
            return memo[nid]
        chain, cur = [], nid
        while cur is not None and cur in nodes and cur not in memo:
            chain.append(cur)
            cur = nodes[cur].get("parent")
        st = memo.get(cur)
        for x in reversed(chain):
            if st is None:
                e = node_edge(x)
                if e:
                    st = (e, x)
            memo[x] = st
        return memo.get(nid)

    out = {}
    for pg in book["pages"]:
        for m in pg["marks"]:
            nid = m.get("node")
            if m["status"] != "ok" or nid not in nodes:
                continue
            st = node_state(nid) or bad.get(nid)
            if st is None and mark_why.get(m["key"]):
                st = (mark_why[m["key"]], nid)
            if st:
                out[m["key"]] = st
    return out


DIAGRAM_NEAR = 6       # at most this many clear squares apart: the same game's board
CAPTION_GAP = 50       # a caption's move stands at most this far under its diagram (points)
CAPTION_CLEAR = 48     # and the diagram shows at least this many squares clearly


PHRASE_GAP = 80      # two moves named in one phrase ("16...Nxg2 and 17...Nxe4") stand this close


def same_phrase(a, b):
    """The boxes a and b stand on one text line, b after a and close to it."""
    return abs(a[1] - b[1]) < 3 and 0 <= b[0] - a[2] <= PHRASE_GAP


def board_key(fen):
    """The board of a FEN and the side to move: the same board reached by
    other moves."""
    parts = (fen or "").split(" ")
    return (parts[0], parts[1]) if len(parts) > 1 else None


def caption_diagrams(book):
    """{mark key: the clear squares of the diagram right above it}: the moves
    of a diagram's caption ("Diagram 4 (B) / Position after 6 exd5"), printed
    under the board, inside its width."""
    out = {}
    for pg in book["pages"]:
        for d in pg.get("diagrams") or []:
            if d.get("kind") != "board" or not d.get("fen") or not d.get("selected", True):
                continue
            clear = clear_squares(d)
            if not clear or len(clear) < CAPTION_CLEAR:
                continue
            x0, y0, x1, y1 = d["rect"]
            for m in pg["marks"]:
                cx = (m["bbox"][0] + m["bbox"][2]) / 2
                if x0 <= cx <= x1 and y1 <= m["bbox"][1] <= y1 + CAPTION_GAP:
                    out[m["key"]] = clear
    return out


def shows_board(clear, fen):
    """Every square the diagram shows clearly holds what the board fen holds."""
    sq = board_squares(fen)
    return sq is not None and all(sq[s] == p for s, p in clear.items())


def clear_squares(d):
    """{square: piece letter or ''} of the squares that the board reader of
    the diagram d saw clearly."""
    import chess
    try:
        board = chess.Board(d["fen"])
    except (ValueError, TypeError, KeyError):
        return None
    doubt = set((d.get("reading") or {}).get("doubtful") or [])
    out = {}
    for sq in chess.SQUARES:
        name = chess.square_name(sq)
        if name in doubt:
            continue
        p = board.piece_at(sq)
        out[name] = p.symbol() if p else ""
    return out


def board_squares(fen):
    import chess
    try:
        board = chess.Board(fen)
    except (ValueError, TypeError):
        return None
    return {chess.square_name(sq): (board.piece_at(sq).symbol() if board.piece_at(sq) else "")
            for sq in chess.SQUARES}


def same_men(fen1, fen2):
    """The two boards hold the same men: a diagram of the same game a move
    on; another problem's diagram holds other men."""
    def men(fen):
        return sorted(c for c in (fen or "").split(" ")[0] if c.isalpha())
    return men(fen1) == men(fen2)


def reached(fen, apart, plies=2):
    """A board that some legal moves from fen (up to plies of them) make has
    no square apart from the diagram's (a diagram may show the position a
    move or two on, after moves the text gives in words or the program
    did not mark)."""
    import chess
    try:
        start = chess.Board(fen)
    except (ValueError, TypeError):
        return False
    level = [start]
    for _ in range(plies):
        nxt = []
        for b in level:
            for mv in b.legal_moves:
                b2 = b.copy(stack=False)
                b2.push(mv)
                if apart(b2.fen()) == 0:
                    return True
                nxt.append(b2)
        level = nxt
    return False


def diagram_contradictions(book, of_node, pos):
    """{node: (the diagram, the nodes of its run)} for the moves printed right
    before a diagram whose clear squares contradict their board (see
    path_check)."""
    nodes = book["nodes"]
    out = {}
    by_page = {pg["page"]: pg for pg in book["pages"]}
    for pg in book["pages"]:
        for d in pg.get("diagrams") or []:
            if d.get("kind") != "board" or not d.get("fen") or not d.get("selected", True):
                continue
            clear = clear_squares(d)
            if not clear:
                continue
            x0, y0, x1, y1 = d["rect"]
            above = [m for m in pg["marks"] if m["bbox"][3] <= y0 + 2]
            # a diagram in one half of the page stands in a column: the move
            # must stand in that half
            half = (pg.get("width") or 0) / 2
            if half and (x1 < half or x0 > half):
                left = x1 < half
                above = [m for m in above if ((m["bbox"][0] + m["bbox"][2]) / 2 < half) == left]
            if not above:
                continue
            m = above[-1]
            nid = m.get("node")
            n = nodes.get(nid)
            if m["status"] != "ok" or not n or not n.get("fen") or "#" in (n.get("san") or ""):
                # (after a mate, a diagram shows another position)
                continue

            def apart(fen):
                sq = board_squares(fen)
                return None if sq is None else sum(1 for s, p in clear.items() if sq[s] != p)

            diff = apart(n["fen"])
            if diff is None or diff == 0 or diff > DIAGRAM_NEAR or not same_men(n["fen"], d["fen"]) \
                    or reached(n["fen"], apart):
                continue
            # (a diagram after which the print numbers its moves from before
            # the move that follows the one above it is another position's,
            # a problem's: "8...Ra6+" above the board of the next study, whose
            # moves begin "1...Ra8+")
            column = half and (x1 < half or x0 > half)
            below = [m2 for m2 in pg["marks"] if m2["bbox"][1] >= y1 - 2
                     and (not column or ((m2["bbox"][0] + m2["bbox"][2]) / 2 < half) == (x1 < half))]
            nxt = nodes.get(below[0].get("node")) if below else None
            if n.get("number") and nxt and nxt.get("number") and \
                    (nxt["number"], bool(nxt.get("black"))) < ((n["number"] + 1, False) if n.get("black")
                                                              else (n["number"], True)):
                continue
            # (a diagram after a note's move may show the board after another
            # answer to the move before it: the game's own move, printed or
            # not, "18 Rd1 Nd5 ... the only alternative is 18...Qb8" above the
            # board after 18...Nd5)
            par = nodes.get(n.get("parent"))
            if par and par.get("fen") and reached(par["fen"], apart, plies=1):
                continue
            # (a diagram may show a position some moves on, as the next page gives it)
            near = {pg["page"] + k for k in (-1, 0, 1, 2)}
            others = {x for p in near if p in by_page for mm in by_page[p]["marks"]
                      if (x := mm.get("node")) in nodes and x != nid}
            if any(apart(nodes[x].get("fen")) == 0 for x in others):
                continue
            # the run: back to where the line joins it, every move green
            run, cur = [nid], nid
            while True:
                p = nodes[cur].get("parent")
                keys, pkeys = of_node.get(cur, []), of_node.get(p, []) if p in nodes else []
                if not pkeys or not keys:
                    break
                here = pos[keys[0]]
                if not any(pos[k][0] == here[0] and pos[k][1] == here[1] - 1 for k in pkeys):
                    break
                run.append(p)
                cur = p
            if all(nodes[x].get("status") == "ok" for x in run):
                out[nid] = (d["id"], run)
    return out


def _mark_all(nodes, nid, why, bad):
    todo = [nid]
    while todo:
        x = todo.pop()
        if x in nodes:
            bad.setdefault(x, why)
            todo.extend(nodes[x].get("children", []))


def score(book, twins=False, counts=None, path=True, brackets=None, typeset=None, detail=None,
          files=False):
    """The counts of a book's reading: TOKENS, READ, WRONG and, with the
    path check (path=True), MISPLACED. brackets are the print's brackets
    (book_brackets); typeset says that the text layer is the book's own, not
    OCR's (its capture marks are legible), by default for the books that are
    no scanned ones. detail, a dict, receives each mark's class: read, wrong,
    misplaced (with its reason and the node where it begins), broken (a move
    before it in its line is green against its print) or doubtful (a move
    before it is doubtful and against its print)."""
    nodes = book["nodes"]
    good = {}
    glyphs = glyph_pieces(book, counts) if twins else {}
    if typeset is None:
        typeset = not twins

    def fen_before(nid):
        p = nodes[nid].get("parent")
        return nodes[p].get("fen") if p in nodes else None

    def fits(nid, raw):
        n = nodes[nid]
        f = files_agrees(raw, n.get("san")) if files else None
        if f is not None:
            return f
        if not twins:
            return agrees(raw, n.get("san"))
        return agrees_here(raw, n.get("san"), fen_before(nid), glyphs)

    def fits_san(nid, san):
        raw = nodes[nid].get("raw")
        f = files_agrees(raw, san) if files and raw else None
        if f is not None:
            return f
        if not twins:
            return agrees(raw, san)
        return agrees_here(raw, san, fen_before(nid), glyphs)

    def path_ok(nid):
        if nid in good:
            return good[nid]
        chain, cur = [], nid
        while cur is not None and cur not in good:
            chain.append(cur)
            cur = nodes[cur].get("parent")
        ok = good.get(cur, True)
        for x in reversed(chain):
            n = nodes[x]
            if n.get("san") and n.get("raw"):
                ok = ok and fits(x, n["raw"])
            good[x] = ok
        return good[nid]

    def first_bad(nid):
        cur, bad = nid, None
        while cur is not None and cur in nodes:
            n = nodes[cur]
            if n.get("san") and n.get("raw") and not fits(cur, n["raw"]):
                bad = cur
            cur = n.get("parent")
        return bad

    placed = path_check(book, fits_san, glyphs, twins, typeset, brackets, counts) if path else {}
    tokens = read = wrong = misplaced = 0
    for pg in book["pages"]:
        for m in pg["marks"]:
            raw = m.get("raw") or ""
            if m["status"] == "unattached" and not (squares(_joined(raw)) or CASTLE.search(raw)
                                                    or whole_square(raw)):
                continue
            tokens += 1
            n = nodes.get(m.get("node")) if m.get("node") else None
            if m["status"] != "ok" or not n:
                continue
            if not fits(m["node"], raw):
                wrong += 1
                cls = ("wrong",)
            elif m["key"] in placed:
                misplaced += 1
                cls = ("misplaced",) + placed[m["key"]]
            elif path_ok(m["node"]):
                read += 1
                cls = ("read",)
            else:
                fb = first_bad(m["node"])
                cls = ("broken" if nodes[fb].get("status") == "ok" else "doubtful", fb)
            if detail is not None:
                detail[m["key"]] = cls
    out = {"tokens": tokens, "read": read, "wrong": wrong,
           "rate": round(100.0 * read / tokens, 1) if tokens else 100.0}
    if path:
        out["misplaced"] = misplaced
    return out


def score_book(name, code, path=True):
    """score() of the cached reading of the book by the code."""
    twins = name in TWIN_BOOKS
    return score(books.load(name, code=code), twins=twins,
                 counts=glyph_counts(name, code) if twins else None,
                 path=path, brackets=book_brackets(name) if path else None,
                 files=name in FILES_BOOKS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("codes", nargs="*")
    ap.add_argument("--books", default=None)
    ap.add_argument("--json", type=Path, default=None)
    ap.add_argument("--no-path", action="store_true",
                    help="the counts without the path check (no MISPLACED), as before it")
    a = ap.parse_args()
    path = not a.no_path
    codes = a.codes or [books.code_digest()]
    names = a.books.split(",") if a.books else list(books.BOOKS)
    out = {}
    w = 48 if path else 26
    print(f"{'book':<11}" + "".join(f"{c:>{w}}" for c in codes))
    tot = {c: [0, 0, 0, 0] for c in codes}

    def cell(rate, r, t, wr, mis):
        s = f"{rate:>9}% ({r}/{t}, {wr} wrong"
        s += f", {mis} misplaced)" if path else ")"
        return s.rjust(w)

    for name in names:
        row = f"{name:<11}"
        for c in codes:
            if not (books.cache_dir(c) / f"{name}.json").exists():
                row += f"{'-':>{w}}"
                continue
            s = score_book(name, c, path)
            out.setdefault(c, {})[name] = s
            tot[c][0] += s["tokens"]; tot[c][1] += s["read"]; tot[c][2] += s["wrong"]
            tot[c][3] += s.get("misplaced", 0)
            row += cell(s["rate"], s["read"], s["tokens"], s["wrong"], s.get("misplaced"))
        print(row)
    row = f"{'ALL':<11}"
    for c in codes:
        t, r, wr, mis = tot[c]
        rate = round(100.0 * r / t, 1) if t else 0
        row += cell(rate, r, t, wr, mis)
        out.setdefault(c, {})["ALL"] = {"tokens": t, "read": r, "wrong": wr, "rate": rate}
        if path:
            out[c]["ALL"]["misplaced"] = mis
    print(row)
    if a.json:
        a.json.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
