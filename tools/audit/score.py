"""The audit's success rate: how much of each book the program reads as printed.

Usage:
    python3 tools/audit/score.py [CODE ...] [--books a,b] [--json OUT]

For each printed move token of a book (every box the program draws, less
the boxes placed in no line that hold no square and no castling: words
such as "ANSWER:" that are not moves), the token counts as READ when

  - the program shows it green (ok), in a line, and
  - its move agrees with the print: the same last square, and the same
    piece where the print names a piece by a letter, and
  - every move before it in its line agrees with the print in the same way
    (a move that only looks right in a line gone wrong does not count).

OCR's slips of shape that change no move ("cs" for c5, "Khl" for Kh1,
"£4" for f4, "o-o" for castling, a space inside a square: "Ng4-e 3+", and
ClearScan's signs for f3 and f1 after a figurine: "tLlo", "tLlfJ", "tLln")
read as the square they show, and so does "C4" for c4 (the gpa and KIA
text layers), Silman's ClearScan sign "B" for f3 after a piece ("NB" for Nf3)
and its "8" alone for a pawn's f3. In the scanned books (Planning, KIA, the
Primer, Brunthaler, Tal), a letter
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
reads, with the rank after it, as that piece's move to that square. In a
book that prints a pawn's capture by its two files (FILES_BOOKS: "2 ef gf 3
g4" in Dvoretsky's Endgame Manual), such a word is the capture of the pawn
of the first file onto the second. The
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
# Silman's ClearScan sets f3 as "B" after a piece letter ("NB" prints Nf3 on
# pp. 195, 476, 488, 512, 643, 650, "BB" Bf3 p612, "KB" Kf3 pp. 131, 285,
# "QxB" Qxf3 p322, "QB" Qf3 p551, "gxB." gxf3 p373).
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
        # ClearScan's "8" alone for a pawn's f3 (Silman pp. 359, 483, 549,
        # 553, 577 print "f3"); a lone "B" is no such sign (Dvoretsky p288
        # prints the rook's figurine before "xh2" as "B")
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


# The books that print a pawn's capture by its two files, as books in the
# Russian tradition do: Dvoretsky's Endgame Manual ("2 ef gf 3 g4!" p71, "8
# ba" and "4 ef gf." p116, "3 cb" and "4 cd cd" p40, "4 ab ab" p222). Only
# there is such a word a move; elsewhere it is prose ("de" of a name) or a
# figurine's junk and a file ("3.ab 3xd5" for Bb3xd5).
FILES_BOOKS = {"dvoretsky"}
FILES_CAPTURE = re.compile(r"ab|ba|bc|cb|cd|dc|de|ed|ef|fe|fg|gf|gh|hg")


def files_agrees(raw, san):
    """Whether san is the pawn's capture that raw prints by its two files
    ("dc" for dxc5, "fet" for fxe5 with OCR's "t" for the "!"), or None
    where raw is no such print."""
    core = re.sub(r"[!?+#†‡t.,;:)]+$", "", _joined(_norm(raw)))
    if not FILES_CAPTURE.fullmatch(core):
        return None
    return bool(re.match(core[0] + "x" + core[1] + "[1-8]", _norm(san)))


# The scanned books, whose text layer is OCR's: only there may a letter be
# another letter's twin.
# Tal's Life and Games is ClearScan's too ("rs" prints f5, ":rs" Rf8, "lt:Jxfl"
# Nxf7: pp. 129, 178, 229, 267, 275, 302, 350, 401). Dvoretsky's Endgame Manual
# is not counted among them: its twins let wrong moves pass (p333 reads the
# queen of "a1Q" as Kf1, p359 the printed "Rf1+" as Rf7+); nor is Silman, where
# they let a word pass (p466 "White's" read as Re8).
TWIN_BOOKS = {"planning", "kia", "primer", "brunthaler", "tal"}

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


POSSESSIVE = re.compile(r"[A-Za-z]{2,}['’]s[:.,;!?]*")


def borne_out(raw, san):
    """The print bears the move san out a second time: it shows a check sign
    and san gives check."""
    return shows_check(raw) and san[-1:] in "+#"


def agrees_here(raw, san, fen, glyphs=None):
    """The move san agrees with raw, read literally or, where the literal
    reading is no legal move in the position fen, read with a twin slip that
    leaves san the one legal move it shows (of the piece the book's glyph
    table gives the figurine's junk, where it gives one, and giving check
    where the print shows a check sign). The twin file letters b and h
    count only for a move that the print bears out a second time (borne_out),
    and that is the one such move. A possessive word ("White's") is prose,
    which no twin makes a move of (Silman p466 prints "16.Bf6 White's now a
    piece up": its "es" is no e8)."""
    if POSSESSIVE.fullmatch(_norm(raw).strip()):
        return False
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


def score(book, twins=False, counts=None, files=False):
    nodes = book["nodes"]
    good = {}
    glyphs = glyph_pieces(book, counts) if twins else {}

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

    tokens = read = wrong = 0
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
            if fits(m["node"], raw):
                if path_ok(m["node"]):
                    read += 1
            else:
                wrong += 1
    return {"tokens": tokens, "read": read, "wrong": wrong,
            "rate": round(100.0 * read / tokens, 1) if tokens else 100.0}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("codes", nargs="*")
    ap.add_argument("--books", default=None)
    ap.add_argument("--json", type=Path, default=None)
    a = ap.parse_args()
    codes = a.codes or [books.code_digest()]
    names = a.books.split(",") if a.books else list(books.BOOKS)
    out = {}
    print(f"{'book':<11}" + "".join(f"{c:>26}" for c in codes))
    tot = {c: [0, 0, 0] for c in codes}
    for name in names:
        row = f"{name:<11}"
        for c in codes:
            if not (books.cache_dir(c) / f"{name}.json").exists():
                row += f"{'-':>26}"
                continue
            twins = name in TWIN_BOOKS
            s = score(books.load(name, code=c), twins=twins,
                      counts=glyph_counts(name, c) if twins else None, files=name in FILES_BOOKS)
            out.setdefault(c, {})[name] = s
            tot[c][0] += s["tokens"]; tot[c][1] += s["read"]; tot[c][2] += s["wrong"]
            row += f"{s['rate']:>9}% ({s['read']}/{s['tokens']}, {s['wrong']} wrong)".rjust(26)
        print(row)
    row = f"{'ALL':<11}"
    for c in codes:
        t, r, w = tot[c]
        row += (f"{round(100.0 * r / t, 1) if t else 0:>9}% ({r}/{t}, {w} wrong)").rjust(26)
        out.setdefault(c, {})["ALL"] = {"tokens": t, "read": r, "wrong": w,
                                        "rate": round(100.0 * r / t, 1) if t else 0}
    print(row)
    if a.json:
        a.json.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
