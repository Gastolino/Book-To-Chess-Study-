// End-to-end test of an EPUB book's reader, in Chromium (Playwright).
//
// Usage: NODE_PATH=/opt/node22/lib/node_modules node tests/epub_e2e.js CHAPTER_HTML EXPECTED_JSON SCREENS_DIR
//
// Opens the reader of a chapter of the generated EPUB (tests/test_reader.py,
// tests/epub_fixture.py), laid out into a PDF and read like a PDF book. EXPECTED_JSON is a list of
// the chapter's lines as the reading has them: {id, sans: the main line's moves, nodes: their node
// ids, fen: the position after the last}. For each line the move list shows exactly those moves in
// that order, and a click on the last of them turns to its page, which outlines it, and shows the
// position the reading reaches there. A screenshot on a desktop. Prints one JSON object; the exit
// code is 1 when a check fails.
const { chromium } = require("playwright");
const path = require("path");
const fs = require("fs");

const [file, expectedFile, screens] = process.argv.slice(2);
const EXPECTED = JSON.parse(fs.readFileSync(expectedFile, "utf-8"));
const out = { ok: false, checks: [], errors: [], screenshots: [] };
function check(name, cond, detail) {
  out.checks.push({ name, ok: !!cond, detail: detail === undefined ? null : detail });
  if (!cond) throw new Error("check failed: " + name + (detail ? " (" + JSON.stringify(detail) + ")" : ""));
}

(async () => {
  const browser = await chromium.launch();
  const url = "file://" + path.resolve(file);
  fs.mkdirSync(screens, { recursive: true });
  try {
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
    const page = await ctx.newPage();
    page.on("console", (m) => { if (m.type() === "error") out.errors.push(m.text()); });
    page.on("pageerror", (e) => out.errors.push(String(e)));
    await page.goto(url);
    await page.waitForFunction(() => window.READER && window.readerState);
    await page.evaluate(() => localStorage.clear());
    check("lines", EXPECTED.length > 0, EXPECTED.length);
    for (const L of EXPECTED) {
      await page.goto(url + "#line=" + L.id);
      await page.reload();
      await page.waitForFunction((id) => window.READER && window.readerState &&
                                 document.querySelector("#tree .mv[data-node]") &&
                                 (window.READER.nodes[window.readerState.nodeId] || {}).line === id, L.id);
      // the main line's moves in the move list, in their order
      const shown = await page.evaluate((nodes) => nodes.map((id) => {
        const el = document.querySelector("#tree .mv[data-node='" + id + "'] .san");
        return el ? el.textContent.trim() : null;
      }), L.nodes);
      check("move list of " + L.id, JSON.stringify(shown) === JSON.stringify(L.sans), { shown, want: L.sans });
      const order = await page.evaluate((nodes) => {
        const all = [...document.querySelectorAll("#tree .mv[data-node]")].map((el) => el.dataset.node);
        return nodes.map((id) => all.indexOf(id));
      }, L.nodes);
      check("order of " + L.id, order.every((k, i) => k >= 0 && (i === 0 || k > order[i - 1])), order);
      // a click on the last move: its page outlines it, and the board shows its position
      const last = L.nodes[L.nodes.length - 1];
      await page.click("#tree .mv[data-node='" + last + "']");
      await page.waitForFunction((id) => window.readerState.nodeId === id, last);
      await page.waitForFunction((id) => document.querySelector("#ov .mark[data-node='" + id + "']"), last,
                                 { timeout: 10000 }).catch(() => null);
      const marked = await page.evaluate((id) => !!document.querySelector("#ov .mark[data-node='" + id + "']"), last);
      const fen = await page.evaluate(() => window.readerState.fen);
      check("mark of " + L.id, marked, { last });
      check("board of " + L.id, fen.split(" ")[0] === L.fen.split(" ")[0], { fen, want: L.fen });
    }
    const p = path.join(screens, "epub_1280_light.png");
    await page.screenshot({ path: p });
    out.screenshots.push(p);
    out.ok = true;
  } catch (e) {
    out.failure = String(e && e.stack || e);
  } finally {
    await browser.close();
    console.log(JSON.stringify(out));
    process.exit(out.ok ? 0 : 1);
  }
})();
