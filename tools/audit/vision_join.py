"""Place the runs the program left in no line, by the second reader's numbered moves.

    python3.13 tools/audit/vision_join.py planning 619b19ac89e2
    python3.13 tools/audit/vision_join.py planning 619b19ac89e2 --build   # read again with the joins

A run the program could not place keeps its printed tokens on the page as
"unattached". Where the vision model read the same run (aligned by the
printed squares, vision.align_runs), its moves carry their numbers and SAN:
the move the run must follow has the number and side before the run's first
move. Among the line moves of the chapter with that number and side, the
parent is one from which the model's first three moves of the run are legal
in turn; the model's own "after" (the move it says the run branches from)
chooses among several, and else the nearest one printed before the run.
Each join is a "connect" correction (chessbook/corrections.py), the same a
reader makes by hand; --build reads the book again with them and keeps the
reading under output/audit/<code>-join/, to score against the reading
without them. Threats, plans and passing mentions are not joined.
"""
from __future__ import annotations

import argparse
import json
import pickle
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import chess  # noqa: E402

import books  # noqa: E402
from chessbook import vision  # noqa: E402

PLAYED_ROLES = ("game", "variation")


def legal_run(fen: str, moves: list) -> int:
    """How many of moves play legally in turn from fen."""
    b = chess.Board(fen)
    n = 0
    for _, _, san in moves:
        if san == "?":
            break
        try:
            b.push(b.parse_san(san))
        except ValueError:
            break
        n += 1
    return n


def where(bbox, page, width):
    """A sort key for a printed place: page, column, height."""
    x, y = (bbox or [0, 0])[:2]
    return (page, x > width / 2, y)


def joins(name: str, code: str, model: str = "claude-haiku-5-5", report=None, forced=None) -> dict:
    reading = json.loads((books.cache_dir(code) / f"{name}.json").read_text())
    folder = vision.cache_dir(books.MAIN, name, model)
    nodes = reading["nodes"]
    lines = {L["id"]: L for L in reading["lines"]}
    widths = {pg["page"]: pg.get("width") or 600 for pg in reading["pages"]}
    chapter_of = {pg["page"]: pg.get("chapter") for pg in reading["pages"]}
    by_ply = {}
    for nid, n in nodes.items():
        if n.get("san") and n.get("fen") and n.get("number"):
            ch = lines.get(n.get("line"), {}).get("chapter")
            by_ply.setdefault((ch, n["number"], bool(n["black"])), []).append(nid)
    out, why = {}, {}
    for pg in reading["pages"]:
        p = pg["page"]
        f = Path(folder) / f"p{p:04d}.json"
        if not f.exists():
            continue
        answer = json.loads(f.read_text())
        runs, meta = [], []
        for r in answer.get("runs") or []:
            mv = vision.run_moves(r.get("moves") or "")
            if mv:
                runs.append(mv)
                meta.append(r)
        marks = pg["marks"]
        if not runs or not marks:
            continue

        def weight(r, j, i):
            san = runs[r][j][2]
            return 1 if san != "?" and vision.square_agrees(marks[i].get("raw") or "", san) else 0

        pairs = vision.align_runs(len(marks), runs, weight)
        at = {i: rj for rj, i in pairs.items()}
        done = set()
        for i, m in enumerate(marks):
            seq = m.get("seq")
            if m.get("status") != "unattached" or not seq or seq in done or i not in at:
                continue
            done.add(seq)
            r, j = at[i]
            if meta[r].get("role") not in PLAYED_ROLES:
                why["not played"] = why.get("not played", 0) + 1
                continue
            ahead = runs[r][j:j + 3]
            number, black, _ = ahead[0]
            pnum, pblack = (number, False) if black else (number - 1, True)
            cands = []
            for nid in by_ply.get((chapter_of.get(p), pnum, pblack), []):
                n = nodes[nid]
                k = legal_run(n["fen"], ahead)
                if k == len(ahead) and (k >= 2 or len(runs[r]) == 1):
                    cands.append(nid)
            if not cands:
                why["no parent"] = why.get("no parent", 0) + 1
                continue
            after = vision.run_moves(meta[r].get("after") or "")
            if after:
                an, ab, asan = after[-1]
                named = [nid for nid in cands if nodes[nid]["number"] == an and
                         bool(nodes[nid]["black"]) == ab and
                         vision.move_key(nodes[nid]["san"]) == vision.move_key(asan)]
                if named:
                    cands = named
            here = where(m.get("bbox"), p, widths.get(p, 600))
            before = [nid for nid in cands
                      if where(nodes[nid].get("bbox"), nodes[nid].get("page") or 0,
                               widths.get(nodes[nid].get("page"), 600)) < here]
            if not before:
                why["no parent before"] = why.get("no parent before", 0) + 1
                continue
            best = max(before, key=lambda nid: where(nodes[nid].get("bbox"), nodes[nid].get("page") or 0,
                                                     widths.get(nodes[nid].get("page"), 600)))
            out[seq] = {"after": nodes[best]["key"]}
            why["joined"] = why.get("joined", 0) + 1
            if forced is not None:
                # the run's tokens read as the model's moves (the "moves"
                # correction), where the printed square agrees
                for k, m2 in enumerate(marks):
                    if m2.get("seq") == seq and k in at and at[k][0] == r and \
                            m2.get("status") != "ok" and runs[r][at[k][1]][2] != "?":
                        forced[m2["key"]] = {"san": runs[r][at[k][1]][2]}
    if report is not None:
        report.update(why)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("book")
    ap.add_argument("code")
    ap.add_argument("--model", default="claude-haiku-5-5")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--force", action="store_true",
                    help="also read the joined runs' tokens as the model's moves")
    ap.add_argument("--rounds", type=int, default=3,
                    help="read again and join again, while new joins are found")
    a = ap.parse_args()
    from chessbook import assemble
    connect, moves, code = {}, {}, a.code
    for rnd in range(a.rounds if a.build else 1):
        why = {}
        forced = {} if a.force else None
        new = {k: v for k, v in joins(a.book, code, a.model, why, forced).items() if k not in connect}
        if forced:
            moves.update({k: v for k, v in forced.items() if k not in moves})
        print(f"{a.book}, round {rnd + 1}: {why}; {len(new)} new")
        if not a.build or not new:
            break
        connect.update(new)
        code = a.code + ("-force" if a.force else "-join")
        d = books.cache_dir(code)
        empty = d / "books_empty"
        empty.mkdir(parents=True, exist_ok=True)
        state = {}
        t0 = time.perf_counter()
        book = assemble.build_book(books.pdf_path(a.book), output_dir=d / "out", books_dir=empty,
                                   state=state, write=False, corrections={"connect": connect, "moves": moves},
                                   seen=books.seen(a.book))
        state["builder"].doc = None
        keep = {k: v for k, v in state.items() if k != "doc"}
        with open(d / f"{a.book}.pkl", "wb") as f:
            pickle.dump((book, keep), f, protocol=pickle.HIGHEST_PROTOCOL)
        (d / f"{a.book}.json").write_text(json.dumps(book, ensure_ascii=False))
        (d / f"{a.book}.connect.json").write_text(json.dumps(connect, indent=1))
        print(f"  read again in {time.perf_counter() - t0:.0f} s: {book['stats']['moves']}, "
              f"unattached {book['stats'].get('unattached')}")


if __name__ == "__main__":
    main()
