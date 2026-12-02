"""Why the moves of a book are not read: unplaced (by reason), not ok, green but
wrong, misplaced (green, but where the print does not put it, by reason; see
score.path_check), or broken earlier in their line (by the status of the
first bad move).

Usage: python3 tools/audit/why.py CODE BOOK [BOOK ...] [--no-path]
"""
import collections
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import books  # noqa: E402
import score as s  # noqa: E402


def causes(name, code, path=True):
    """Counter of the causes of the book's unread moves."""
    b = books.load(name, code=code)
    N = b["nodes"]
    tw = name in s.TWIN_BOOKS
    det = {}
    s.score(b, twins=tw, counts=s.glyph_counts(name, code) if tw else None, path=path,
            brackets=s.book_brackets(name) if path else None, detail=det)
    c = collections.Counter()
    for pg in b["pages"]:
        for m in pg["marks"]:
            raw = m.get("raw") or ""
            if m["status"] == "unattached" and not (s.squares(s._joined(raw)) or s.CASTLE.search(raw)
                                                    or s.whole_square(raw)):
                continue
            n = N.get(m.get("node")) if m.get("node") else None
            if m["status"] == "unattached" or not n:
                r = (m.get("reason") or n and n.get("reason") or "?")
                r = re.sub(r"\d+", "N", str(r))[:60]
                c["unplaced: " + r] += 1
                continue
            if m["status"] != "ok":
                c["not ok: " + m["status"]] += 1
                continue
            cls = det.get(m["key"], ("read",))
            if cls[0] == "wrong":
                c["green wrong"] += 1
            elif cls[0] == "misplaced":
                c["misplaced: " + s.REASONS[cls[1]]] += 1
            elif cls[0] in ("broken", "doubtful"):
                c["broken earlier at " + N[cls[1]]["status"]] += 1
    return c


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    path = "--no-path" not in sys.argv
    code = args[0]
    for name in args[1:]:
        c = causes(name, code, path)
        print("==", name, sum(c.values()))
        for k, v in c.most_common(16):
            print(f"{v:6} {k}")


if __name__ == "__main__":
    main()
