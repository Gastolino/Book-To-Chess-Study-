"""Compare a vision model's reading of a book with the program's reading.

    python3.13 tools/audit/vision_compare.py planning bce75e50360d
    python3.13 tools/audit/vision_compare.py planning bce75e50360d --list filled --pages 26

On each page, the move tokens of the program's reading (the marks that
score.py counts) and the moves the model wrote are aligned in reading order:
a pair may align where score.agrees() finds the model's move in the printed
token, so the model's move shows the token's square. Then:

- a token score.py counts as read either AGREES with the model's move (the
  same piece and square), DISAGREES (another piece or square), or is MISSED
  (the model wrote no move there);
- a token the program did not read is FILLED where the model wrote a move
  there, which the reader could take as a candidate, and EMPTY otherwise;
- a token score.py counts as wrong is listed with the model's move, to see
  whether the model makes the same mistake;
- the model's moves that align with no token are EXTRA: moves the text layer
  lost, or moves the page does not print.

The model's moves are never compared with a truth of their own: the tool
measures agreement with the reading that the reviewers check on the page.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import books  # noqa: E402
import score  # noqa: E402
from chessbook import vision  # noqa: E402

_SQ = re.compile(r"[a-h][1-8]")


def key(san: str) -> tuple:
    """The piece, destination and promotion of a move ("Ng1-f3" and "Nf3"
    are the same move)."""
    if not san or san == "?":
        return ("?",)
    if san.startswith("O-O"):
        return ("O-O-O",) if san.startswith("O-O-O") else ("O-O",)
    piece = san[0] if san[0] in "KQRBN" else "P"
    head, _, promo = san.partition("=")
    sq = _SQ.findall(head)
    return (piece, sq[-1] if sq else "?", promo[:1])


def verdicts(book: dict) -> list[dict]:
    """Every mark score.py counts, in page order, with its verdict: read,
    wrong or unread (as score.score() decides)."""
    nodes = book["nodes"]
    good = {}

    def path_ok(nid):
        chain, cur = [], nid
        while cur is not None and cur not in good:
            chain.append(cur)
            cur = nodes[cur].get("parent")
        ok = good.get(cur, True)
        for x in reversed(chain):
            n = nodes[x]
            if n.get("san") and n.get("raw"):
                ok = ok and score.agrees(n["raw"], n.get("san"))
            good[x] = ok
        return good[nid]

    out = []
    for pg in book["pages"]:
        for m in pg["marks"]:
            raw = m.get("raw") or ""
            if m["status"] == "unattached" and not (score.squares(score._joined(raw))
                                                    or score.CASTLE.search(raw)
                                                    or score.whole_square(raw)):
                continue
            n = nodes.get(m.get("node")) if m.get("node") else None
            verdict = "unread"
            if m["status"] == "ok" and n:
                if score.agrees(raw, n.get("san")):
                    verdict = "read" if path_ok(m["node"]) else "unread"
                else:
                    verdict = "wrong"
            out.append({"page": pg["page"], "raw": raw, "key": m.get("key"),
                        "status": m["status"], "san": n.get("san") if n else None,
                        "verdict": verdict})
    return out


def junk_piece(raw: str, junk: dict) -> str | None:
    """The piece the book's figurine junk at the start of raw stands for."""
    for n in range(min(len(raw), 5), 0, -1):
        if raw[:n] in junk:
            return junk[raw[:n]]
    return raw[:1] if raw[:1] in "KQRBN" else None


def align(marks: list[dict], moves: list[tuple], junk: dict) -> list[tuple]:
    """The best in-order pairing of marks and model moves where the model's
    move agrees with the printed token (dynamic programming). A pair counts
    1, and 2 where the token's figurine junk names the model's piece, so
    "Raxd1" goes with ":axdl" and not with the "Qxd1" before it."""
    n, k = len(marks), len(moves)

    def weight(i, j):
        san = moves[j][2]
        if san == "?" or not score.agrees(marks[i]["raw"], san):
            return 0
        p = junk_piece(score._joined(marks[i]["raw"]), junk)
        return 2 if p and p == (san[0] if san[0] in "KQRBN" else None) else 1

    w = [[weight(i, j) for j in range(k)] for i in range(n)]
    best = [[0] * (k + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(k - 1, -1, -1):
            best[i][j] = max(best[i + 1][j], best[i][j + 1],
                             best[i + 1][j + 1] + w[i][j] if w[i][j] else 0)
    pairs, i, j = [], 0, 0
    while i < n and j < k:
        if w[i][j] and best[i][j] == best[i + 1][j + 1] + w[i][j]:
            pairs.append((i, j))
            i, j = i + 1, j + 1
        elif best[i + 1][j] >= best[i][j + 1]:
            i += 1
        else:
            j += 1
    return pairs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("book")
    ap.add_argument("code", help="the reading's code digest under output/audit/")
    ap.add_argument("--model", default="claude-haiku-5-5")
    ap.add_argument("--pages", default=None, help="1-based, e.g. 20-40")
    ap.add_argument("--list", default=None,
                    help="print the tokens of one kind: agrees, disagrees, missed, filled, "
                         "empty, wrong, extra")
    a = ap.parse_args()

    reading = json.loads((books.MAIN / "output" / "audit" / a.code / f"{a.book}.json").read_text())
    folder = vision.cache_dir(books.MAIN, a.book, a.model)
    want = None
    if a.pages:
        want = set()
        for part in a.pages.split(","):
            lo, _, hi = part.partition("-")
            want.update(range(int(lo), int(hi or lo) + 1))

    junk = {g["junk"]: g["piece"] for g in reading.get("glyphs", []) if g.get("piece")}
    by_page = {}
    for m in verdicts(reading):
        by_page.setdefault(m["page"], []).append(m)

    counts = Counter()
    listed = []
    pages_seen = 0
    tin = tout = 0
    for f in sorted(folder.glob("p*.json")):
        v = json.loads(f.read_text())
        p = v["page"]
        if want and p not in want:
            continue
        pages_seen += 1
        tin += v.get("usage", {}).get("input", 0)
        tout += v.get("usage", {}).get("output", 0)
        moves = [mv for r in v.get("runs", []) for mv in vision.run_moves(r["moves"])]
        marks = by_page.get(p, [])
        pairs = align(marks, moves, junk)
        got = {i: j for i, j in pairs}
        used = {j for _, j in pairs}
        for i, m in enumerate(marks):
            mv = moves[got[i]] if i in got else None
            if m["verdict"] == "read":
                kind = "missed" if mv is None else (
                    "agrees" if key(mv[2]) == key(m["san"]) else "disagrees")
            elif m["verdict"] == "wrong":
                kind = "wrong"
            else:
                kind = "empty" if mv is None else "filled"
            counts[kind] += 1
            if a.list == kind:
                listed.append(f"p{p} {m['raw']!r:14} program {m['san'] or '-':8} "
                              f"({m['status']}) model "
                              f"{(str(mv[0]) + ('...' if mv[1] else '.') + mv[2]) if mv else '-'}")
        for j, mv in enumerate(moves):
            if j not in used:
                counts["extra"] += 1
                if a.list == "extra":
                    listed.append(f"p{p} model {mv[0]}{'...' if mv[1] else '.'}{mv[2]}")

    read = counts["agrees"] + counts["disagrees"] + counts["missed"]
    unread = counts["filled"] + counts["empty"]
    price_in, price_out = vision.PRICES.get(a.model, (0.0, 0.0))
    print(f"{a.book}, {pages_seen} pages read by {a.model}, against reading {a.code}")
    if read:
        print(f"  tokens the program reads right ({read}): model agrees {counts['agrees']} "
              f"({100 * counts['agrees'] / read:.1f}%), disagrees {counts['disagrees']} "
              f"({100 * counts['disagrees'] / read:.1f}%), missed {counts['missed']}")
    if unread:
        print(f"  tokens the program does not read ({unread}): model gives a move for "
              f"{counts['filled']} ({100 * counts['filled'] / unread:.1f}%), none for {counts['empty']}")
    print(f"  tokens counted wrong: {counts['wrong']}; model moves on no token: {counts['extra']}")
    print(f"  tokens: {tin} in, {tout} out; ${(tin * price_in + tout * price_out) / 1e6:.2f}")
    for line in listed:
        print("   ", line)


if __name__ == "__main__":
    main()
