// End-to-end test of playing from a diagram that no line starts from or reaches, in Chromium
// (Playwright).
//
// Usage: NODE_PATH=/opt/node22/lib/node_modules node tests/freeplay_e2e.js READ_HTML UNREAD_HTML PATCHES_JSON SCREENS_DIR
//
// READ_HTML is a chapter reader of the generated test book with a lone diagram on page 9 (no line
// starts from it or reaches it, and its caption gives no side to move) whose position board reading
// read; UNREAD_HTML is the same chapter where board reading read that diagram without a white king,
// so that no position is known. PATCHES_JSON holds the patch the app's worker (chessbook/live.py)
// makes for the reader's line of three moves from it (corrections.py "own"). The test checks, on a
// desktop with the mouse: a tap on the diagram opens its panel, whose board asks once who is to move
// and takes no move until the reader chooses; the side can be changed before the first move; a drag
// on the panel's board starts the reader's own line, shown in the move list with the "Added by you"
// dot, and the board goes on from it; the arrow keys step through it; a move from an earlier position
// makes a variation without a question; Hide next moves does not judge the reader's own moves; the
// patch of the app keeps the line and the place; a reload finds the line (the store keeps it), and a
// tap on the diagram opens it; the line is removed from a move on, then whole, and the panel's board
// takes a move again; "Correct the position" is offered for every diagram in reading mode, a picture
// taken for a drawing and a part of a board included. On the unread board: the panel offers to set
// the position up, the corrector starts from the squares board reading read, and once the reader
// saves a position with both kings the panel's board takes moves, which start a line. On an
// iPhone 14 (touch): taps choose the side and play three moves. Screenshots, light and dark, on both:
// the side-to-move question, the panel before a move, the line after three moves of the reader's own,
// and the corrector on the unread board. Prints one JSON object; the exit code is 1 when a check fails.
const { chromium, devices } = require("playwright");
const path = require("path");
const fs = require("fs");

const [fileRead, fileUnread, patchFile, screens] = process.argv.slice(2);
const out = { ok: false, checks: [], errors: [], screenshots: [] };
function check(name, cond, detail) {
  out.checks.push({ name, ok: !!cond, detail: detail === undefined ? null : detail });
  if (!cond) throw new Error("check failed: " + name + (detail ? " (" + JSON.stringify(detail) + ")" : ""));
}

(async () => {
  const browser = await chromium.launch();
  const urlRead = "file://" + path.resolve(fileRead), urlUnread = "file://" + path.resolve(fileUnread);
  const patches = JSON.parse(fs.readFileSync(patchFile, "utf-8"));
  fs.mkdirSync(screens, { recursive: true });
  const watch = (page) => {
    page.on("console", (m) => { if (m.type() === "error") out.errors.push(m.text()); });
    page.on("pageerror", (e) => out.errors.push(String(e)));
  };
  const shot = async (page, name) => {
    const p = path.join(screens, name);
    await page.screenshot({ path: p });
    out.screenshots.push(p);
  };
  const both = async (page, name) => {
    // (a tap's highlight fades first)
    await page.waitForTimeout(400);
    await shot(page, name + "_light.png");
    await page.emulateMedia({ colorScheme: "dark" });
    await shot(page, name + "_dark.png");
    await page.emulateMedia({ colorScheme: "light" });
  };
  // the middle of a square of the board in sel, on the screen
  const at = (page, sel, sq) => page.evaluate(([sel, sq]) => {
    const svg = document.querySelector(sel);
    const r = svg.getBoundingClientRect(), flip = svg.dataset.flip === "1";
    const f = "abcdefgh".indexOf(sq[0]), row = 8 - parseInt(sq[1], 10);
    const c = flip ? 7 - f : f, rr = flip ? 7 - row : row;
    const k = r.width / 375;
    return [r.left + (14 + (c + 0.5) * 45) * k, r.top + (1 + (rr + 0.5) * 45) * k];
  }, [sel, sq]);
  const drag = async (page, sel, from, to) => {
    let [x, y] = await at(page, sel, from);
    await page.mouse.move(x, y);
    await page.mouse.down();
    [x, y] = await at(page, sel, to);
    await page.mouse.move(x, y, { steps: 6 });
    await page.mouse.up();
  };
  const click = async (page, sel, sq) => { const [x, y] = await at(page, sel, sq); await page.mouse.click(x, y); };
  const tap = async (page, sel, sq) => { const [x, y] = await at(page, sel, sq); await page.touchscreen.tap(x, y); };
  const state = (page) => page.evaluate(() => {
    const n = READER.nodes[window.readerState.nodeId];
    const panel = document.getElementById("dpanel");
    return { id: window.readerState.nodeId, san: n ? n.san : null, corrected: n ? n.corrected || null : null,
      main: n ? n.main : null, line: n ? n.line : null, diagram: window.readerState.diagram || null,
      fix: JSON.parse(window.correctionsText()), open: !document.getElementById("fix").hidden,
      fixText: document.getElementById("fix").innerText, panel: panel.hidden ? null : panel.innerText,
      movable: !!document.querySelector("#dpanel:not([hidden]) .boardwrap svg.board.movable"),
      tree: document.getElementById("tree").innerText, msg: document.getElementById("pagemsg").textContent };
  });
  const own = (page) => page.evaluate(() => {
    const L = READER.lines["own-p9-1"];
    if (!L) return null;
    const moves = Object.values(READER.nodes).filter(n => n.line === L.id && n.parent != null)
      .map(n => [n.san, n.main, n.corrected, n.added]);
    return { title: L.title, root: L.root, moves, lines: READER.pages[9].diagrams.find(d => d.id === "p9-1").lines };
  });
  const openPanel = async (page, tapIt) => {
    if (tapIt) await page.tap(".diag[data-diagram='p9-1']"); else await page.click(".diag[data-diagram='p9-1']");
    await page.waitForSelector("#dpanel:not([hidden])");
  };
  const P = "#dpanel .boardwrap svg.board", B = "#board svg.board";
  try {
    // ---------------------------------------------------------------- desktop, with the mouse
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
    const page = await ctx.newPage();
    watch(page);
    await page.goto(urlRead);
    await page.waitForFunction(() => window.READER && window.readerState);
    await page.evaluate(() => { localStorage.clear(); localStorage.setItem("chessbook-reading", "0"); });
    await page.goto(urlRead + "#page=9");
    await page.reload();
    await page.waitForFunction(() => window.readerState.page === 9);
    let d = await page.evaluate(() => READER.pages[9].diagrams.find(x => x.id === "p9-1"));
    check("the lone diagram is read, and no line starts from it or reaches it", d && d.fen && !d.lines.length &&
      !d.after_node && !d.side, d);

    // the panel asks who is to move, and its board takes no move until the reader says
    await openPanel(page);
    let s = await state(page);
    check("a tap on the diagram opens its panel with its position", s.diagram === "p9-1" && !s.id &&
      await page.evaluate(() => !!document.querySelector("#dpanel .boardwrap svg.board use[data-at='a1']")), s);
    check("the panel asks who is to move, in plain words", /The book does not say who is to move here/.test(s.panel) &&
      /White to move/.test(s.panel) && /Black to move/.test(s.panel), s.panel);
    check("no side is chosen yet", await page.evaluate(() =>
      [...document.querySelectorAll("#dpanel [data-turn]")].every(b => b.getAttribute("aria-pressed") === "false")));
    check("the board takes no move before the side is chosen", !s.movable, s);
    await drag(page, P, "h2", "h3");
    s = await state(page);
    check("a drag before the side is chosen plays nothing", !s.id && !Object.keys(s.fix.own).length && s.diagram === "p9-1", s);
    await both(page, "freeplay_question_1280");

    // the reader chooses a side, and may change it before the first move
    await page.click("#dpanel [data-turn='b']");
    s = await state(page);
    check("choosing a side keeps it with the book", JSON.stringify(s.fix.own) === JSON.stringify({ "p9-1": { turn: "b" } }), s.fix);
    check("then the panel says what to do, and the board takes moves", /Make a move on the board to play from this position/.test(s.panel) &&
      s.movable && !/does not say/.test(s.panel), s);
    check("the side chosen is pressed", await page.evaluate(() =>
      document.querySelector("#dpanel [data-turn='b']").getAttribute("aria-pressed") === "true"));
    await page.click("#dpanel [data-turn='w']");
    s = await state(page);
    check("the side can be changed before the first move", s.fix.own["p9-1"].turn === "w" && s.movable &&
      await page.evaluate(() => document.querySelector("#dpanel [data-turn='w']").getAttribute("aria-pressed") === "true"), s.fix);
    // a tap on a piece of the side to move marks it
    await click(page, P, "a1");
    check("a tap on a piece marks it and its squares on the panel's board", await page.evaluate(() =>
      document.querySelectorAll("#dpanel .bmx.pk").length === 1 && document.querySelectorAll("#dpanel .bmx.tg").length >= 7));
    await click(page, P, "a1");
    await both(page, "freeplay_before_1280");

    // the first move starts the reader's own line
    await drag(page, P, "h2", "h3");
    s = await state(page);
    check("a drag on the panel's board starts the reader's own line", s.san === "h3" && s.corrected === "added" &&
      s.main && s.line === "own-p9-1" && !s.diagram && !s.open, s);
    check("the line is stored with the book's corrections", JSON.stringify(s.fix.own) ===
      JSON.stringify({ "p9-1": { turn: "w", lines: [["h3"]] } }), s.fix.own);
    check("the page says so", /Your line from Diagram 3 starts with 1\.h3/.test(s.msg), s.msg);
    let view = await page.evaluate(() => ({ dot: document.querySelectorAll("#tree .dot.st-added").length,
      title: document.getElementById("linetitle").textContent, info: document.getElementById("info").innerText,
      chips: document.getElementById("chips").innerText }));
    check("the move list shows the move with the dot of a move added by you", /1\.h3/.test(s.tree) && view.dot === 1, view);
    check("the line is named for the diagram", view.title === "Your line from Diagram 3" && /Your line from Diagram 3/.test(view.chips), view);
    check("the move says it is the reader's own", /Added by you/.test(view.info) &&
      /You played this move on the board, in your own line from Diagram 3/.test(view.info) && /Change your line/.test(view.info), view.info);

    // the board goes on from it, with no question
    await drag(page, B, "h7", "h6");
    s = await state(page);
    check("a move at the end of the line makes it longer", s.san === "h6" && s.main && !s.open &&
      JSON.stringify(s.fix.own["p9-1"].lines) === JSON.stringify([["h3", "h6"]]), s);
    check("the page says the line goes on", /Your line goes on with 1…h6/.test(s.msg), s.msg);
    await drag(page, B, "a1", "a8");
    s = await state(page);
    check("a third move makes it longer again", s.san === "Ra8+" && s.main &&
      JSON.stringify(s.fix.own["p9-1"].lines) === JSON.stringify([["h3", "h6", "Ra8+"]]), s);
    check("the move list holds the three moves", /1\.h3 h6\s*2\.Ra8\+/.test(s.tree), s.tree);
    await both(page, "freeplay_three_1280");

    // the arrow keys and the move list step through it
    await page.mouse.move(1200, 880);
    await page.keyboard.press("ArrowLeft");
    await page.keyboard.press("ArrowLeft");
    s = await state(page);
    check("the left arrow steps back through the reader's line", s.san === "h3", s);
    await page.keyboard.press("ArrowRight");
    s = await state(page);
    check("the right arrow steps forward", s.san === "h6", s);
    await page.keyboard.press("Home");
    s = await state(page);
    check("Home goes to the diagram's position", s.id === "own-p9-1.1" && s.san === null, s);
    await page.keyboard.press("End");
    s = await state(page);
    check("End goes to the end of the line", s.san === "Ra8+", s);
    const h3 = await page.evaluate(() => Object.keys(READER.nodes).find(k => READER.nodes[k].line === "own-p9-1" &&
      READER.nodes[k].san === "h3"));
    await page.click("#tree .mv[data-node='" + h3 + "']");
    s = await state(page);
    check("a click in the move list chooses its move", s.san === "h3", s);

    // a move from an earlier position makes a variation, at once
    await drag(page, B, "g7", "g6");
    s = await state(page);
    check("a move from an earlier position makes a variation without a question", s.san === "g6" && !s.main && !s.open &&
      JSON.stringify(s.fix.own["p9-1"].lines) === JSON.stringify([["h3", "h6", "Ra8+"], ["h3", "g6"]]), s);
    check("the page says it is a variation", /You added 1…g6 as a variation of your line/.test(s.msg), s.msg);
    check("the move list shows the variation", /\(?1…g6/.test(s.tree), s.tree);

    // Hide next moves judges the book's moves, never the reader's own
    await page.click("#tree .mv[data-node='" + h3 + "']");
    await page.keyboard.press("h");
    await drag(page, B, "f7", "f6");
    s = await state(page);
    check("with Hide next moves on, a move in the reader's line is added, not judged", s.san === "f6" && !s.open &&
      !/The book plays/.test(s.fixText), s);
    await page.keyboard.press("h");
    // (back to the three moves and the variation)
    const f6 = s.id;
    await page.click("#fixadded").catch(() => {});
    await page.evaluate((id) => { window.location.hash = "#node=" + id; }, f6);
    await page.waitForFunction((id) => window.readerState.nodeId === id, f6);
    await page.click("#fixadded");
    await page.waitForSelector("#ownrmhere");
    await page.click("#ownrmhere");
    s = await state(page);
    check("Remove from a move on takes that move away", JSON.stringify(s.fix.own["p9-1"].lines) ===
      JSON.stringify([["h3", "h6", "Ra8+"], ["h3", "g6"]]) && s.san === "h3", s);
    check("and says so", /Your line is removed from 1…f6 on/.test(s.msg), s.msg);

    // the app's worker answers with the line the book now holds: the line and the place stay
    await page.click("#tree .mv[data-node='" + await page.evaluate(() => Object.keys(READER.nodes).find(k =>
      READER.nodes[k].line === "own-p9-1" && READER.nodes[k].san === "Ra8+")) + "']");
    await page.evaluate(() => {
      // (the worker applied the line of three moves; the variation came later, so it stays built here)
    });
    await page.evaluate((p) => window.applyPatch(p), patches[0]);
    s = await state(page);
    check("the worker's patch keeps the reader on the move", s.san === "Ra8+" && s.line === "own-p9-1" && s.main, s);
    let o = await own(page);
    check("the line still holds the variation the worker has not applied yet", o && o.moves.length === 4 &&
      o.moves.some(m => m[0] === "g6" && !m[1]), o);
    check("the patch carries the line into the PGN", await page.evaluate(() => /Added by the reader\./.test(READER.pgn) &&
      /own-p9-1/.test(READER.pgn)));

    // a reload finds the line, and a tap on the diagram opens it
    await page.reload();
    await page.waitForFunction(() => window.READER && window.readerState);
    o = await own(page);
    check("after a reload the line is there, from the store", o && o.title === "Your line from Diagram 3" &&
      JSON.stringify(o.moves.map(m => m[0]).sort()) === JSON.stringify(["Ra8+", "g6", "h3", "h6"]) &&
      o.moves.every(m => m[2] === "added" && m[3] === "p9-1") && o.lines[0] === "own-p9-1", o);
    await page.goto(urlRead + "#page=9");
    await page.waitForFunction(() => window.readerState.page === 9);
    await page.click(".diag[data-diagram='p9-1']");
    s = await state(page);
    check("a tap on the diagram opens the reader's line at its start", s.id === "own-p9-1.1" && s.line === "own-p9-1" &&
      !s.diagram && /1\.h3/.test(s.tree), s);
    await drag(page, B, "a1", "a7");
    s = await state(page);
    check("a move from the start makes a variation there", s.san === "Ra7" && !s.main &&
      s.fix.own["p9-1"].lines.length === 3, s);

    // the Review list (in reading mode) names the reader's line, and its item opens the line's sheet
    await page.click("#showread");
    await page.click("#reviewbtn");
    const rev = await page.evaluate(() => document.getElementById("revlist").innerText);
    check("the Review list names the reader's line", /Your line from Diagram 3/.test(rev) && /Played by you/.test(rev), rev);
    await page.click("#revlist button[data-kind='own']");
    await page.waitForSelector("#ownrm");
    s = await state(page);
    check("its item opens the line's sheet", /You played 1\.h3 h6 2\.Ra8\+ from Diagram 3/.test(s.fixText) &&
      /Remove your line/.test(s.fixText) && s.san === "h3", s.fixText);
    await page.click("#reviewbtn");
    await page.click("#showread");

    // the whole line is removed: the panel's board takes a move again, with the side kept
    await page.click("#fixadded");
    await page.waitForSelector("#ownrm");
    await page.click("#ownrm");
    s = await state(page);
    check("Remove your line takes it away and keeps the side", JSON.stringify(s.fix.own) ===
      JSON.stringify({ "p9-1": { turn: "w" } }) && !(await own(page)), s);
    check("the panel shows the diagram again, ready to play", s.diagram === "p9-1" && s.movable &&
      /Make a move on the board/.test(s.panel), s);

    // reading mode: Correct the position is offered for every diagram
    await page.click("#showread");
    await page.click("#penbtn").catch(() => {});
    if (await page.evaluate(() => document.body.classList.contains("pencil"))) await page.click("#penbtn");
    await page.click(".diag[data-diagram='p9-1']");
    await page.waitForSelector("#dpanel:not([hidden])");
    check("in reading mode the panel offers Correct the position", await page.isVisible("#dfix"));
    check("and plays from the position there too", (await state(page)).movable);
    for (const [k, v] of [["kind", "illustration"], ["status", "partial"]]) {
      await page.evaluate(([k, v]) => { READER.pages[9].diagrams.find(x => x.id === "p9-1")[k] = v; }, [k, v]);
      await page.click("#dclose");
      await page.click(".diag[data-diagram='p9-1']");
      await page.waitForSelector("#dpanel:not([hidden])");
      check("Correct the position is offered for a picture whose " + k + " is " + v, await page.isVisible("#dfix"));
    }
    await ctx.close();

    // ---------------------------------------------------------------- the unread board
    const ctx2 = await browser.newContext({ viewport: { width: 1280, height: 900 } });
    const p2 = await ctx2.newPage();
    watch(p2);
    await p2.goto(urlUnread);
    await p2.waitForFunction(() => window.READER && window.readerState);
    await p2.evaluate(() => { localStorage.clear(); });
    await p2.goto(urlUnread + "#page=9");
    await p2.reload();
    await p2.waitForFunction(() => window.readerState.page === 9);
    d = await p2.evaluate(() => READER.pages[9].diagrams.find(x => x.id === "p9-1"));
    check("board reading read the diagram without a white king", d && !d.fen && d.reading && d.reading.fen, d);
    await openPanel(p2);
    s = await state(p2);
    check("the panel of an unread board offers to set the position up", /The program does not know this position/.test(s.panel) &&
      await p2.isVisible("#dsetup") && !(await p2.$(P)), s.panel);
    await p2.click("#dsetup");
    await p2.waitForSelector("#fixboard svg");
    const ed = await p2.evaluate(() => ({ rook: !!document.querySelector("#fixboard use[data-at='a1']"),
      king: !!document.querySelector("#fixboard use[data-at='g8']"), white: !!document.querySelector("#fixboard use[data-at='g1']"),
      save: document.getElementById("fixsave").disabled, msg: document.getElementById("fixmsg").textContent }));
    check("the corrector starts from the squares board reading read", ed.rook && ed.king && !ed.white && ed.save &&
      /one king of each colour/.test(ed.msg), ed);
    await both(p2, "freeplay_corrector_1280");
    await p2.click("#fixboard [data-sq='g1']");
    await p2.click("#fixpieces button[data-put='K']");
    await p2.click("#fixsave");
    s = await state(p2);
    check("once saved with both kings, the panel's board takes moves", s.diagram === "p9-1" && s.movable &&
      /Make a move on the board to play from this position/.test(s.panel) && s.fix.diagrams["p9-1"], s);
    await drag(p2, P, "h2", "h4");
    s = await state(p2);
    check("a move then starts the reader's line from the position set up", s.san === "h4" && s.line === "own-p9-1" &&
      s.fix.own["p9-1"].lines[0][0] === "h4", s);
    await ctx2.close();

    // ---------------------------------------------------------------- iPhone 14, by touch
    const phone = await browser.newContext({ ...devices["iPhone 14"] });
    const pp = await phone.newPage();
    watch(pp);
    await pp.goto(urlRead);
    await pp.waitForFunction(() => window.READER && window.readerState);
    await pp.evaluate(() => { localStorage.clear(); localStorage.setItem("chessbook-reading", "0"); });
    await pp.goto(urlRead + "#page=9");
    await pp.reload();
    await pp.waitForFunction(() => window.readerState.page === 9);
    await openPanel(pp, true);
    await pp.evaluate(() => document.getElementById("dpanel").scrollIntoView({ block: "end" }));
    s = await state(pp);
    check("on a phone the panel asks who is to move", /The book does not say who is to move here/.test(s.panel), s.panel);
    await both(pp, "freeplay_question_390");
    await pp.tap("#dpanel [data-turn='w']");
    await pp.evaluate(() => document.getElementById("dpanel").scrollIntoView({ block: "end" }));
    await both(pp, "freeplay_before_390");
    await tap(pp, P, "h2");
    await tap(pp, P, "h3");
    s = await state(pp);
    check("on a phone taps on the panel's board start the line", s.san === "h3" && s.line === "own-p9-1", s);
    await tap(pp, B, "h7");
    await tap(pp, B, "h6");
    await tap(pp, B, "a1");
    await tap(pp, B, "a8");
    s = await state(pp);
    check("on a phone taps make it longer", s.san === "Ra8+" && JSON.stringify(s.fix.own["p9-1"].lines) ===
      JSON.stringify([["h3", "h6", "Ra8+"]]), s);
    // (the end of the page: the board lets go of the window's foot, with the move list under it)
    await pp.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
    check("on a phone the move list shows the line", /1\.h3 h6\s*2\.Ra8\+/.test((await state(pp)).tree));
    await both(pp, "freeplay_three_390");
    await phone.close();

    const phone2 = await browser.newContext({ ...devices["iPhone 14"] });
    const pu = await phone2.newPage();
    watch(pu);
    await pu.goto(urlUnread);
    await pu.waitForFunction(() => window.READER && window.readerState);
    await pu.evaluate(() => { localStorage.clear(); });
    await pu.goto(urlUnread + "#page=9");
    await pu.reload();
    await pu.waitForFunction(() => window.readerState.page === 9);
    await openPanel(pu, true);
    await pu.tap("#dsetup");
    await pu.waitForSelector("#fixboard svg");
    await both(pu, "freeplay_corrector_390");
    await phone2.close();

    out.ok = true;
  } catch (e) {
    out.failure = String(e && e.stack || e);
  }
  await browser.close();
  console.log(JSON.stringify(out));
  process.exit(out.ok ? 0 : 1);
})();
