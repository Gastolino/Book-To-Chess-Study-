"""Read a book's pages with a vision model (chessbook/vision.py) and keep the answers.

    python3.13 tools/audit/vision_read.py planning
    python3.13 tools/audit/vision_read.py planning --pages 20-40 --model claude-haiku-5-5
    python3.13 tools/audit/vision_read.py planning --dry      # no API call: sizes and estimate

Each page's answer goes to output/vision/<book>/<model>-<version>/pNNNN.json; a
page already there is not asked again. The run prints the tokens used and their
cost at the model's price. The key comes from ANTHROPIC_API_KEY.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import books  # noqa: E402
from chessbook import vision  # noqa: E402


def page_range(spec: str | None, count: int) -> list[int]:
    if not spec:
        return list(range(count))
    out = []
    for part in spec.split(","):
        a, _, b = part.partition("-")
        lo, hi = int(a), int(b or a)
        out.extend(range(lo - 1, min(hi, count)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("book")
    ap.add_argument("--model", default="claude-haiku-5-5")
    ap.add_argument("--effort", default="medium")
    ap.add_argument("--pages", default=None, help="1-based, e.g. 20-40,55")
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()

    import pymupdf
    path = books.laid_out(a.book)
    pdf = pymupdf.open(path)
    pages = page_range(a.pages, len(pdf))
    folder = vision.cache_dir(books.MAIN, a.book, a.model)
    price_in, price_out = vision.PRICES.get(a.model, (0.0, 0.0))

    if a.dry:
        r = pdf[pages[len(pages) // 2]].rect
        z = vision.render_zoom(r.width, r.height)
        w, h = math.ceil(r.width * z), math.ceil(r.height * z)
        patches = math.ceil(w / vision.PATCH) * math.ceil(h / vision.PATCH)
        png = vision.page_png(pdf, pages[len(pages) // 2])
        print(f"{a.book}: {len(pages)} pages, rendered {w}x{h} px, {patches} image tokens a page, "
              f"PNG {len(png) // 1024} KB; image input ${len(pages) * patches * price_in / 1e6:.2f} "
              f"at {a.model}'s price")
        return

    import anthropic
    import os
    # the key: ANTHROPIC_API_KEY, or VISION_API_KEY as the owner's environment names it
    key = os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("VISION_API_KEY")
    client = anthropic.Anthropic(api_key=key, max_retries=4) if key else anthropic.Anthropic(max_retries=4)
    done = [0]

    def one(i):
        try:
            return vision.read_page(client, pdf if a.jobs == 1 else pymupdf.open(path), i,
                                    a.model, folder, a.effort)
        except Exception as e:  # report and go on; the page is asked again next run
            return {"page": i + 1, "failed": f"{type(e).__name__}: {e}"}

    results = []
    with cf.ThreadPoolExecutor(max_workers=a.jobs) as ex:
        for res in ex.map(one, pages):
            results.append(res)
            done[0] += 1
            if done[0] % 25 == 0:
                print(f"  {done[0]}/{len(pages)} pages", flush=True)

    tin = sum(r.get("usage", {}).get("input", 0) for r in results)
    tout = sum(r.get("usage", {}).get("output", 0) for r in results)
    failed = [r for r in results if r.get("failed")]
    off = [r for r in results if r.get("stop_reason") not in (None, "end_turn")]
    runs = sum(len(r.get("runs", [])) for r in results)
    moves = sum(len(vision.run_moves(x["moves"])) for r in results for x in r.get("runs", []))
    print(f"{a.book} with {a.model} ({a.effort}): {len(results)} pages, {runs} runs, {moves} moves; "
          f"{tin} input and {tout} output tokens (cached pages count as asked when they were), "
          f"${(tin * price_in + tout * price_out) / 1e6:.2f}")
    for r in failed[:10]:
        print(f"  page {r['page']} failed: {r['failed'][:200]}")
    for r in off[:10]:
        print(f"  page {r['page']} stopped: {r.get('stop_reason')} {r.get('error', '')[:120]}")
    print(f"answers in {folder}")


if __name__ == "__main__":
    main()
