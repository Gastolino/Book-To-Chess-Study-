// End-to-end test of the library in the browser (web/library.js with its
// IndexedDB store), on the static site with no server, in Chromium
// (tests/test_device_library.py serves the site and runs this).
//
// Usage:
//   NODE_PATH=/opt/node22/lib/node_modules node tests/device_library_e2e.js SITE_URL BOOK1 BOOK2 WORK_DIR SCREENS_DIR [EPUB]
//
// The test:
//   - in a browser profile kept on disk (WORK_DIR/profile-a), finds the
//     library empty, adds BOOK1: it is read in the browser as before (it
//     opens at its first page while it is read), and its PDF, reading, cover
//     and title are kept in IndexedDB, and so are the pictures of the pages
//     shown; the browser is asked to keep the storage;
//   - names a piece symbol of a chapter (a correction), sets a bookmark and
//     chooses a move;
//   - adds BOOK2 too, for the library's pictures;
//   - closes the browser and starts it again on the same profile: the
//     library lists each book as a block that names it, says under its title
//     whether the book was scanned (the reading's word, kept in its record)
//     and has the page last read in its corner; it opens BOOK1 from the stored
//     reading without reading it again, with the correction, at the stored
//     page and move, with the pictures of its pages from the device's store;
//   - saves both books as book files (.chessbook) from the library;
//   - in a fresh profile (another device), adds BOOK1's file: the book opens
//     without being read, with the correction, at the stored place; the
//     library lists the bookmark under the book and opens the book there;
//     adding the file again says the library holds the book already;
//   - in a fresh profile, adds the EPUB (when given): it is laid out into a
//     PDF, read and kept; the library lists it by its title, marked as laid
//     out from an EPUB, and adding it again says the library holds it;
//   - takes pictures of the library with both books (added from their
//     files) on an iPhone 13 and an iPad in landscape, light and dark;
//   - removes the book after its confirmation: its files, its record, its
//     corrections and its place are gone;
//   - while the reading of a book is saved, the sign of work shows until the
//     library holds it (the worker giving the reading is not enough);
//   - in a fresh profile, adds BOOK2 with each step slowed down and leaves
//     for the library once the parts of its reading (Stage 1, the boards)
//     are kept: opened again, the reading goes on from them, and once it is
//     finished they make way for the stored reading; the browser closed the
//     moment the sign of work stops, the library holds that reading; opened
//     once more, the book draws no thumbnails (they are kept with the
//     reading); and with the network cut off, the app and the book open from
//     the device.
// Prints one JSON object {ok, checks, errors, timings, screenshots, notes};
// the exit code is 1 when a check fails.
const { chromium, devices } = require("playwright");
const path = require("path");
const fs = require("fs");

const [siteUrl, book1, book2, work, screens, epubFile] = process.argv.slice(2);
const out = { ok: false, checks: [], errors: [], timings: {}, screenshots: [], notes: [], storage: {}, kinds: [] };
let mode = "";
function check(name, cond, detail) {
  out.checks.push({ mode, name, ok: !!cond, detail: detail === undefined ? null : detail });
  if (!cond) throw new Error("check failed [" + mode + "]: " + name + (detail !== undefined ? " (" + JSON.stringify(detail).slice(0, 600) + ")" : ""));
}
function note(text) { out.notes.push("[" + mode + "] " + text); }
function timing(name, seconds) { out.timings[name] = Math.round(seconds * 10) / 10; }
const now = () => Date.now() / 1000;
const EXE = process.env.CHROMIUM || "/opt/pw-browsers/chromium";
const LAUNCH = fs.existsSync(EXE) ? { executablePath: EXE } : {};

const PHONE = Object.assign({}, devices["iPhone 13"]);
const IPAD = Object.assign({}, devices["iPad Pro 11 landscape"]);
delete PHONE.defaultBrowserType;
delete IPAD.defaultBrowserType;
const DESK = { viewport: { width: 1280, height: 900 } };
// while the test has cut the network off (the library's question to the server cannot go out then)
let offline = false;

// A browser on a profile directory (kept between launches) or a fresh one.
async function device(name, opts, profile) {
  mode = name;
  const share = !!opts.share;
  opts = Object.assign({}, opts);
  delete opts.share;
  let ctx, browser = null;
  if (profile) ctx = await chromium.launchPersistentContext(profile, Object.assign({}, LAUNCH, opts, { acceptDownloads: true }));
  else {
    browser = await chromium.launch(LAUNCH);
    ctx = await browser.newContext(Object.assign({}, opts, { acceptDownloads: true }));
  }
  // Safari on an iPhone or iPad shares files (Chromium on Linux does not): its share sheet, for the pictures
  if (share) await ctx.addInitScript(() => {
    navigator.canShare = () => true;
    navigator.share = () => Promise.resolve();
  });
  const page = ctx.pages()[0] || await ctx.newPage();
  page.on("console", (m) => {
    // (the manifest is fetched while the page goes to the library again: a fetch cut short reads
    // as an empty manifest; tests/test_device_library.py checks the manifest itself. Offline, the
    // library's question to the server, api/books, fails as a 404 does on a static site.)
    if (m.type() === "error" && !/Failed to load resource: the server responded with a status of 404/.test(m.text()) &&
        !(offline && /^Failed to load resource: net::ERR_(FAILED|INTERNET_DISCONNECTED)$/.test(m.text())) &&
        !/^Manifest: Line: 1, column: 1, Syntax error\.$/.test(m.text()) && !/icon from the Manifest/.test(m.text()))
      out.errors.push("[" + name + "] " + m.text());
  });
  page.on("pageerror", (e) => out.errors.push("[" + name + "] " + String(e)));
  const frame = async () => (await page.$("#view")).contentFrame();
  const inFrame = async (fn, arg) => {
    for (let i = 0; ; i++) {
      try { return await (await frame()).evaluate(fn, arg); }
      catch (e) { if (i > 80) throw e; await page.waitForTimeout(250); }
    }
  };
  const waitFrame = async (fn, arg, timeout) => {
    const t0 = Date.now();
    for (;;) {
      let v = null;
      try { v = await (await frame()).evaluate(fn, arg); } catch (e) { v = null; }
      if (v) return v;
      if (Date.now() - t0 > (timeout || 120000)) {
        const said = await page.evaluate(() => document.getElementById("note").textContent + " | " +
          document.getElementById("status").textContent).catch(() => "");
        throw new Error("timed out waiting in the reader: " + fn.toString().slice(0, 200) + " | " + said);
      }
      await page.waitForTimeout(150);
    }
  };
  const until = async (fn, what, timeout) => {
    const t0 = Date.now();
    for (;;) {
      const v = await fn();
      if (v) return v;
      if (Date.now() - t0 > (timeout || 60000)) throw new Error("timed out waiting for " + what);
      await page.waitForTimeout(250);
    }
  };
  const instrument = () => page.evaluate(() => {
    window.__sent = [];
    const post = worker.postMessage.bind(worker);
    worker.postMessage = (m, t) => { window.__sent.push(m.type); return post(m, t); };
    window.__said = [];
    window.__got = [];
    window.__atReading = [];
    const on = worker.onmessage;
    worker.onmessage = (e) => {
      if (e.data && (e.data.type === "status" || e.data.type === "progress")) window.__said.push(e.data.text);
      if (e.data) window.__got.push(e.data.type);
      const r = on(e);
      // the sign of work once the page has taken the worker's reading (the library stores it after)
      if (e.data && e.data.type === "reading") {
        window.__atReading.push({ busy: document.getElementById("busy").classList.contains("on"),
                                  saving: /Saving the program's reading/.test(workNow()),
                                  saved: document.body.dataset.saved || null });
      }
      return r;
    };
  });
  // the library's IndexedDB, read directly
  const stored = () => page.evaluate(() => new Promise((resolve, reject) => {
    const r = indexedDB.open("chessbook-library");
    r.onsuccess = () => {
      const db = r.result;
      const t = db.transaction(["books", "files"]);
      const q1 = t.objectStore("books").getAll(), q2 = t.objectStore("files").getAllKeys();
      t.oncomplete = () => {
        const books = q1.result.map((b) => ({ id: b.id, title: b.title, pages: b.pages, size: b.size,
          reading: b.reading, partial: b.partial || null, position: b.position, cover: b.coverBlob ? b.coverBlob.size : 0, opened: b.opened,
          scanned: b.scanned }));
        db.close();
        resolve({ books, files: q2.result });
      };
      t.onerror = () => reject(t.error);
    };
    r.onerror = () => reject(r.error);
  }));
  const shot = async (file) => {
    const p = path.join(screens, file);
    await page.screenshot({ path: p });
    out.screenshots.push(p);
  };
  const close = async () => { await ctx.close(); if (browser) await browser.close(); };
  return { ctx, page, frame, inFrame, waitFrame, until, instrument, stored, shot, close };
}

async function openLibrary(d) {
  // the library, not the book that was open (the app goes back to it otherwise, as after the
  // system closed it): the Library button forgets that record first, and so does this, on the
  // site's own page (a window that has not loaded the site yet cannot reach the record)
  if (!/^https?:/.test(d.page.url())) await d.page.goto(siteUrl);
  await d.page.evaluate(() => {
    // as the Library button does: the record in the page as well, or the page writes it back as it unloads
    try { SESSION.clear(true); } catch (e) { /* no page yet */ }
    try { localStorage.removeItem("chessbook-session"); } catch (e) { /* no page yet */ }
  }).catch(() => {});
  await d.page.goto(siteUrl);
  await d.page.waitForFunction(() => document.body.classList.contains("library") &&
                               !document.body.classList.contains("resuming"), null, { timeout: 60000 });
}
async function whenReady(d) {
  // the page's own flag: the worker said "ready"
  await d.page.waitForFunction(() => typeof ready !== "undefined" && ready === true, null, { timeout: 300000 });
}

// Add a PDF: it is read as before, then its reading is kept.
async function addBook(d, file) {
  const t = now();
  await whenReady(d);
  await d.page.setInputFiles("#file", file);
  await d.page.waitForSelector("#view", { state: "visible", timeout: 1800000 });
  // a new book opens at its first page, in the reader
  const first = await d.waitFrame(() => window.READER && window.readerState && window.readerState.page && window.readerState, null, 1800000);
  check("a new book opens at its first page", first.page === 1, first);
  const contents = now() - t;
  await d.page.waitForFunction(() => document.body.dataset.book === "read",
                               null, { timeout: 3600000 });
  const read = now() - t;
  const id = await d.page.evaluate(() => LIB.current.id);
  const rec = await d.until(async () => {
    const s = await d.stored();
    const b = s.books.find((x) => x.id === id);
    return b && b.reading && b.cover && b.title && s.files.includes(id + ":reading") ? b : null;
  }, "the stored reading of " + path.basename(file), 600000);
  const saved = now() - t;
  const took = await d.page.evaluate(() => document.getElementById("took").textContent);
  return { id, rec, contents, read, saved, took };
}

// Open a book of the library from its stored reading (with a click on its
// block, or at the point given); returns the seconds until the contents page
// and until the chapter at the stored place.
async function openStored(d, id, place, point) {
  await d.instrument();
  const t = now();
  if (point) await d.page.mouse.click(point.x, point.y);
  else await d.page.click("#books li.book[data-id='" + id + "'] .open");
  await d.page.waitForFunction(() => document.body.dataset.book === "opened",
                               null, { timeout: 600000 });
  const contents = now() - t;
  const at = await d.waitFrame((p) => window.READER && window.READER.chapter.file === p.chapter &&
    window.readerState.page === p.page && window.readerState.nodeId === p.node && window.readerState, place, 300000);
  return { contents, chapter: now() - t, at };
}
async function notReadAgain(d) {
  const sent = await d.page.evaluate(() => window.__sent);
  const said = await d.page.evaluate(() => window.__said);
  return { ok: sent.includes("restore") && !sent.includes("process") && !said.some((s) => /Reading the moves/.test(s)), sent, said };
}
async function glyphOf(d, sym) {
  return d.inFrame((s) => {
    const D = window.READER;
    const ns = Object.values(D.nodes).filter((n) => n.symbol === s);
    return { glyph: D.corrections.glyphs[s] || null, moves: ns.length,
             corrected: ns.filter((n) => n.corrected === "symbol").length };
  }, sym);
}
async function saveFile(d, id, dest) {
  const [dl] = await Promise.all([
    d.page.waitForEvent("download", { timeout: 120000 }),
    d.page.click("#books li.book[data-id='" + id + "'] .save"),
  ]);
  await dl.saveAs(dest);
  await d.page.waitForFunction(() => /The book file .* holds the book/.test(document.getElementById("status").textContent));
  return { name: dl.suggestedFilename(), size: fs.statSync(dest).size };
}
// the names of the files in a zip (its central directory)
function zipNames(file) {
  const b = fs.readFileSync(file);
  let e = b.length - 22;
  while (e >= 0 && b.readUInt32LE(e) !== 0x06054b50) e--;
  const n = b.readUInt16LE(e + 10);
  let p = b.readUInt32LE(e + 16);
  const names = [];
  for (let i = 0; i < n; i++) {
    const nl = b.readUInt16LE(p + 28), el = b.readUInt16LE(p + 30), cl = b.readUInt16LE(p + 32);
    names.push(b.toString("utf8", p + 46, p + 46 + nl));
    p += 46 + nl + el + cl;
  }
  return names;
}
// one stored (uncompressed) entry of a zip, parsed as JSON
function zipEntry(file, name) {
  const b = fs.readFileSync(file);
  let e = b.length - 22;
  while (e >= 0 && b.readUInt32LE(e) !== 0x06054b50) e--;
  const n = b.readUInt16LE(e + 10);
  let p = b.readUInt32LE(e + 16);
  for (let i = 0; i < n; i++) {
    const nl = b.readUInt16LE(p + 28), el = b.readUInt16LE(p + 30), cl = b.readUInt16LE(p + 32);
    const size = b.readUInt32LE(p + 20), off = b.readUInt32LE(p + 42);
    if (b.toString("utf8", p + 46, p + 46 + nl) === name) {
      const start = off + 30 + b.readUInt16LE(off + 26) + b.readUInt16LE(off + 28);
      return JSON.parse(b.toString("utf8", start, start + size));
    }
    p += 46 + nl + el + cl;
  }
  return null;
}
// Add a book file; resolves when the book shows (opened) or the status says why not.
async function addFile(d, file) {
  await whenReady(d);
  await d.page.setInputFiles("#file", file);
}

async function run() {
  fs.mkdirSync(screens, { recursive: true });
  fs.mkdirSync(work, { recursive: true });
  const profileA = path.join(work, "profile-a");
  const file1 = path.join(work, "book1.chessbook"), file2 = path.join(work, "book2.chessbook");
  try {
    // ---------------------------------------------------------------- adding, on a device
    let a = await device("first visit", DESK, profileA);
    await openLibrary(a);
    check("the start page is the library in this browser", await a.page.evaluate(() =>
      LIB.on && LIB.kind === "device" && !document.getElementById("lib").hidden &&
      /Your library/.test(document.querySelector("#start h1").textContent) &&
      !document.getElementById("libempty").hidden && document.querySelectorAll("#books li").length === 0));
    await a.instrument();
    const one = await addBook(a, book1);
    timing("adding " + path.basename(book1) + ": until its first page (s)", one.contents);
    timing("adding " + path.basename(book1) + ": until read (s)", one.read);
    timing("adding " + path.basename(book1) + ": until its reading is kept (s)", one.saved);
    note("book 1: " + one.took + "; stored reading " + one.rec.reading.stored + " bytes (gzip), " +
         one.rec.reading.size + " bytes before gzip; PDF " + one.rec.size + " bytes; title " + JSON.stringify(one.rec.title));
    check("the book was read in the browser", (await a.page.evaluate(() => window.__sent)).includes("process"));
    // the sign of work: on while the library stores the reading (a page closed then loses it), off after
    const atReading = await a.page.evaluate(() => window.__atReading);
    check("the sign of work shows while the reading is stored",
      atReading.length === 1 && atReading[0].busy && atReading[0].saving && !atReading[0].saved, atReading);
    const afterSave = await a.until(() => a.page.evaluate(() => document.body.dataset.saved &&
      { saving: /Saving the program's reading/.test(workNow()), count: LIB.saving }), "the reading kept", 60000);
    check("and stops saying so once the library holds it", !afterSave.saving && afterSave.count === 0, afterSave);
    const st1 = await a.stored();
    check("the PDF, the reading and the record are kept in IndexedDB",
      st1.files.includes(one.id + ":pdf") && st1.files.includes(one.id + ":reading") && st1.books.length === 1, st1);
    const pdfBack = await a.page.evaluate(async (id) => {
      const db = await new Promise((r) => { const q = indexedDB.open("chessbook-library"); q.onsuccess = () => r(q.result); });
      const blob = await new Promise((r) => { const q = db.transaction("files").objectStore("files").get(id + ":pdf"); q.onsuccess = () => r(q.result); });
      db.close();
      const d = new Uint8Array(await crypto.subtle.digest("SHA-256", await blob.arrayBuffer()));
      return Array.from(d, (x) => x.toString(16).padStart(2, "0")).join("");
    }, one.id);
    check("the stored PDF is the book (its SHA-256 is its id)", pdfBack === one.id);
    // the first page, and the pictures kept for it
    await a.waitFrame(() => !document.getElementById("pagebox").classList.contains("waiting"), null, 300000);
    const keptFirst = await a.until(() => a.page.evaluate((id) => LIB.pagesCount(id).then((n) => n || null), one.id),
                                    "the pictures of the first pages in the device's store", 60000);
    note("pictures kept after the first page: " + keptFirst);
    const persisted = await a.until(() => a.page.evaluate(() => LIB.persisted !== null ? { asked: true, granted: LIB.persisted } : null),
                                    "the answer to persist()", 10000).catch(() => ({ asked: false }));
    note("navigator.storage.persist(): " + JSON.stringify(persisted));

    // a correction: a piece symbol named in the first chapter that prints one
    let sym = null, chapter = null;
    const chapters = await a.page.evaluate(() => bookChapters.map((c) => c.file));
    for (const ch of chapters) {
      await a.page.evaluate((ch) => window.postMessage({ open: ch, hash: "" }, "*"), ch);
      await a.waitFrame((ch) => window.READER && window.READER.chapter.file === ch, ch, 300000);
      sym = await a.inFrame(() => {
        const D = window.READER;
        for (const id in D.nodes) {
          const n = D.nodes[id];
          if (n.symbol && n.key && n.page && n.bbox && D.symbols[n.symbol]) return { id, sym: n.symbol, page: n.page, san: n.san || n.assumed || "" };
        }
        return null;
      });
      if (sym) { chapter = ch; break; }
    }
    check("a chapter holds a piece symbol to correct", sym, chapters);
    await a.inFrame((p) => { location.hash = "#page=" + p; }, sym.page);
    await a.waitFrame((p) => window.readerState.page === p, sym.page);
    await a.inFrame(() => document.getElementById("penbtn").click());
    await a.waitFrame(() => document.body.classList.contains("pencil"));
    await a.inFrame((sel) => document.querySelector(sel).scrollIntoView({ block: "center" }), ".mark[data-node='" + sym.id + "']");
    await (await a.frame()).click(".mark[data-node='" + sym.id + "']");
    // (the pencil's tap asks for the move on the board: More opens the move's own corrections)
    await a.waitFrame(() => !!document.getElementById("thmore") || !!document.getElementById("fixsymbol"));
    await a.inFrame(() => { const b = document.getElementById("thmore"); if (b) b.click(); });
    await a.waitFrame(() => !!document.getElementById("fixsymbol"));
    await (await a.frame()).click("#fixsymbol");
    await a.waitFrame(() => !!document.getElementById("fixsym"));
    const piece = /^[KQRBN]/.test(sym.san) && sym.san[0] !== "N" ? sym.san[0] : "N";
    await (await a.frame()).click("#fixsym button[data-piece='" + piece + "']");
    await a.waitFrame((s) => window.READER.corrections.glyphs[s.sym] === s.piece, { sym: sym.sym, piece }, 300000);
    note("named the piece symbol " + JSON.stringify(sym.sym) + " " + piece + " in " + chapter);
    // a bookmark on the page of the symbol, with the move chosen there
    await a.inFrame((id) => { location.hash = "#node=" + id; }, sym.id);
    await a.waitFrame((id) => window.readerState.nodeId === id, sym.id);
    await (await a.frame()).click("#bmbtn");
    const mark = await a.waitFrame(() => !document.getElementById("ribbon").hidden &&
      document.getElementById("bmbtn").getAttribute("aria-pressed") === "true" &&
      { page: window.readerState.page, node: window.readerState.nodeId });
    const markKept = await a.until(() => a.page.evaluate((id) => {
      const m = JSON.parse(localStorage.getItem("chessbook-library:" + id) || "{}");
      return m.bookmarks && m.bookmarks.updated ? m.bookmarks : null;
    }, one.id), "the library's record of the bookmark", 20000);
    check("the bookmark is noted by the library", markKept && /"page":/.test(markKept.seen), markKept);
    note("bookmark on page " + mark.page + " at " + mark.node);

    // the place: a move further on in the chapter
    const place = await a.inFrame(() => {
      const D = window.READER, ids = Object.keys(D.nodes).filter((id) => D.nodes[id].page && D.nodes[id].parent != null);
      const id = ids[Math.floor(ids.length * 2 / 3)];
      location.hash = "#node=" + id;
      return { node: id, page: D.nodes[id].page };
    });
    await a.waitFrame((p) => window.readerState.nodeId === p.node, place);
    const finalPlace = await a.inFrame(() => ({ node: window.readerState.nodeId, page: window.readerState.page }));
    const kept = await a.until(async () => {
      const b = (await a.stored()).books.find((x) => x.id === one.id);
      return b && b.position && b.position.node === finalPlace.node ? b.position : null;
    }, "the place in the book's record", 60000);
    check("the page and the move last read are kept in the book's record",
      kept.chapter === chapter && kept.page === finalPlace.page, { kept, finalPlace });
    const placed = { chapter, page: finalPlace.page, node: finalPlace.node };
    // the second book, for the library's pictures
    await openLibrary(a);
    const two = await addBook(a, book2);
    timing("adding " + path.basename(book2) + ": until read (s)", two.read);
    const est = await a.page.evaluate(async () => {
      const e = await navigator.storage.estimate();
      return { usage: e.usage, quota: e.quota, details: e.usageDetails || null };
    });
    out.storage.afterAdding = est;
    await a.close();

    // ---------------------------------------------------------------- the same device, later
    a = await device("later visit", DESK, profileA);
    await openLibrary(a);
    // each book a block: its title, under it whether it was scanned, and in its corner the page the
    // reader is at, with the arrow
    const blocks = await a.page.evaluate(() => Array.from(document.querySelectorAll("#books li.book"), (li) => {
      const face = li.querySelector(".face").getBoundingClientRect(), title = li.querySelector(".title").getBoundingClientRect();
      const kind = li.querySelector(".kind").getBoundingClientRect(), place = li.querySelector(".place").getBoundingClientRect();
      return { id: li.dataset.id, title: li.querySelector(".title").textContent, kind: li.querySelector(".kind").textContent,
               place: li.querySelector(".place").textContent, arrow: !!li.querySelector(".place svg"),
               under: kind.top >= title.bottom - 1 && kind.left >= title.left - 1,
               corner: { right: Math.round(face.right - place.right), bottom: Math.round(face.bottom - place.bottom) },
               top: Math.round(title.top - face.top),
               clipped: getComputedStyle(li.querySelector(".face")).clipPath };
    }));
    const records = (await a.stored()).books;
    const blockOf = (id) => blocks.find((x) => x.id === id);
    const recOf = (id) => records.find((x) => x.id === id);
    out.kinds = [blockOf(one.id).kind, blockOf(two.id).kind];
    check("the reading's word on whether the book was scanned is kept in its record",
          typeof recOf(one.id).scanned === "boolean" && typeof recOf(two.id).scanned === "boolean", records);
    check("each block names its book and says under its title whether it was scanned",
          [one, two].every((x) => blockOf(x.id).title === x.rec.title && blockOf(x.id).under &&
                                  blockOf(x.id).kind === (recOf(x.id).scanned ? "Scanned" : "Digital")), blocks);
    check("the library lists the book with its place, in the block's corner with the arrow",
          blockOf(one.id).place === "p. " + placed.page && blocks.every((x) => x.arrow && /^(p\. \d+|Start)$/.test(x.place) &&
            x.corner.right >= 0 && x.corner.right < 40 && x.corner.bottom >= 0 && x.corner.bottom < 24), blocks);
    check("the blocks' corners are cut, and the title stands at the top", blocks.every((x) =>
      /^polygon/.test(x.clipped) && x.top < 40), blocks);
    const space = await a.page.evaluate(() => document.getElementById("libspace").hidden ? null : document.getElementById("libspace").textContent);
    check("the library says how much room it takes", space && /^The library takes [\d.]+ MB on this device\.$/.test(space), space);
    note("space line: " + space);
    // the whole block opens the book: a tap in the empty part of the actions' row (between the last
    // small action and the corner) or on the words of the bookmarks' line reaches the block's button
    const through = await a.page.evaluate(() => Array.from(document.querySelectorAll("#books li.book"), (li) => {
      const open = li.querySelector(".open"), last = li.querySelector(".acts").lastElementChild.getBoundingClientRect();
      const corner = li.querySelector(".place").getBoundingClientRect();
      const strip = { x: Math.round((last.right + corner.left) / 2), y: Math.round(last.top + last.height / 2) };
      const at = (p) => { const el = document.elementFromPoint(p.x, p.y); return el ? (el.closest(".open") === open ? "open" : el.className || el.tagName) : null; };
      const bms = li.querySelector(".bms");
      let words = null;
      if (bms) {
        const r = document.createRange();
        r.setStart(bms.firstChild, 0);
        r.setEnd(bms.firstChild, 4);
        const w = r.getBoundingClientRect();
        words = { x: Math.round(w.left + w.width / 2), y: Math.round(w.top + w.height / 2) };
      }
      return { id: li.dataset.id, strip, wide: corner.left - last.right, hit: at(strip), words: words && at(words) };
    }));
    check("a tap in the empty part of a block's actions' row, or on its bookmarks' words, opens the book",
          through.every((x) => x.wide > 20 && x.hit === "open" && (x.words === null || x.words === "open")) &&
          through.some((x) => x.words === "open"), through);
    await whenReady(a);
    const re = await openStored(a, one.id, placed, through.find((x) => x.id === one.id).strip);
    timing("opening " + path.basename(book1) + " from the library: until the contents (s)", re.contents);
    timing("opening " + path.basename(book1) + " from the library: until the chapter at the place (s)", re.chapter);
    note("the driver opened the stored reading in " + (await a.page.evaluate(() => LIB.last && LIB.last.seconds)) + " s; " +
         (await a.page.evaluate(() => document.getElementById("took").textContent)));
    const nr = await notReadAgain(a);
    check("the book opens without being read again", nr.ok, nr);
    // the pictures of the pages read before come from the device's store, not drawn again
    await a.waitFrame(() => !document.getElementById("pagebox").classList.contains("waiting"), null, 120000);
    const pics = await a.page.evaluate(() => Object.assign({}, window.pictureStats));
    check("the pictures of the pages come from the device's store", pics.stored >= 1, pics);
    note("pictures on opening from the library: " + JSON.stringify(pics));
    check("the book opens at the stored page and move", re.at.nodeId === placed.node && re.at.page === placed.page, re.at);
    const g1 = await glyphOf(a, sym.sym);
    check("the book holds the correction", g1.glyph === piece, g1);

    // ---------------------------------------------------------------- saving the books as files
    // (the button loads the page again: the new page has no body for a moment)
    await a.page.click("#another");
    await a.page.waitForFunction(() => document.body && document.body.classList.contains("library") &&
      document.querySelectorAll("#books li.book").length === 2);
    const s1 = await saveFile(a, one.id, file1);
    const s2 = await saveFile(a, two.id, file2);
    note("book files: " + s1.name + " (" + s1.size + " bytes), " + s2.name + " (" + s2.size + " bytes)");
    check("the book file is named after the book", /\.chessbook$/.test(s1.name) && s1.name.startsWith(one.rec.title.slice(0, 10)), s1.name);
    const names = zipNames(file1);
    check("the book file holds the book, its reading, its cover and its record",
      ["book.json", "book.pdf", "reading.gz", "cover.jpg"].every((n) => names.includes(n)), names);
    const bookJson = zipEntry(file1, "book.json");
    check("the book file carries the bookmark", bookJson.bookmarks && bookJson.bookmarks.data &&
      bookJson.bookmarks.data.bookmarks.length === 1 && bookJson.bookmarks.data.bookmarks[0].page === mark.page &&
      bookJson.bookmarks.data.bookmarks[0].node === mark.node && bookJson.bookmarks.updated > 0, bookJson.bookmarks);
    await a.close();

    // ---------------------------------------------------------------- another device
    const b = await device("another device", IPAD);
    await openLibrary(b);
    check("the other device's library starts empty", await b.page.evaluate(() => document.querySelectorAll("#books li").length === 0));
    await b.instrument();
    const t = now();
    await addFile(b, file1);
    await b.page.waitForFunction(() => document.body.dataset.book === "opened",
                                 null, { timeout: 600000 });
    timing("adding the book file of " + path.basename(book1) + ": until the contents (s)", now() - t);
    const atB = await b.waitFrame((p) => window.READER && window.READER.chapter.file === p.chapter &&
      window.readerState.page === p.page && window.readerState.nodeId === p.node && window.readerState, placed, 300000);
    timing("adding the book file of " + path.basename(book1) + ": until the chapter at the place (s)", now() - t);
    const nrB = await notReadAgain(b);
    check("the book from the file opens without being read", nrB.ok, nrB);
    check("the book from the file opens at the stored page and move", atB.nodeId === placed.node, atB);
    const g2 = await glyphOf(b, sym.sym);
    check("the book from the file holds the correction", g2.glyph === piece, g2);
    const stB = await b.stored();
    check("the book from the file is kept in this browser's library",
      stB.books.length === 1 && stB.books[0].reading && stB.books[0].cover > 0 && stB.files.length === 2, stB);
    // the library lists the bookmark under the book, and opens the book there
    await b.page.click("#another");
    await b.page.waitForFunction(() => document.body && document.body.classList.contains("library") &&
      document.querySelectorAll("#books li.book").length === 1);
    const bmLine = await b.page.evaluate((id) => {
      const el = document.querySelector("#books li.book[data-id='" + id + "'] .bms");
      return el ? el.textContent : null;
    }, one.id);
    check("the library on the other device lists the bookmark under the book",
      bmLine === "Bookmark on page " + mark.page, bmLine);
    // its page a finger's room to tap (the button's ::before): 44 px high and at least 24 px wide
    const bmTap = await b.page.evaluate((id) => {
      const cs = getComputedStyle(document.querySelector("#books li.book[data-id='" + id + "'] .bms .tb"), "::before");
      return { w: parseFloat(cs.width), h: parseFloat(cs.height) };
    }, one.id);
    check("a bookmark's page in the library is a finger's room to tap", bmTap.w >= 24 && bmTap.h >= 44, bmTap);
    await b.instrument();
    await b.page.click("#books li.book[data-id='" + one.id + "'] .bms .tb");
    const atMark = await b.waitFrame((p) => window.READER && window.READER.chapter.file === p.chapter &&
      window.readerState.page === p.page && window.readerState.nodeId === p.node &&
      !document.getElementById("ribbon").hidden && window.readerState, { chapter, page: mark.page, node: mark.node }, 300000);
    check("the bookmark in the library opens the book at its page and move", atMark.page === mark.page, atMark);
    // the pictures of the page shown are drawn and stored before the page goes back to the library
    // (which loads the page again, and ends a drawing under way)
    await b.until(() => b.page.evaluate((id) => LIB.pagesCount(id).then((n) => n || null), one.id),
                  "the pictures of the page shown in the device's store", 120000).catch(() => 0);
    // the same file again: the library holds the book already
    await b.page.click("#another");
    await b.page.waitForFunction(() => document.body && document.body.classList.contains("library") &&
      document.querySelectorAll("#books li.book").length === 1);
    await addFile(b, file1);
    await b.page.waitForFunction(() => /already in your library/.test(document.getElementById("status").textContent),
                                 null, { timeout: 60000 });
    const dup = await b.page.evaluate(() => document.getElementById("status").textContent);
    check("adding a book the library holds says so", /The file holds the same corrections\./.test(dup), dup);
    // a file with newer corrections replaces those of the device
    const newer = await b.page.evaluate(async (s) => {
      // the reader stores the corrections under chessbook-corrections:<file>:<pages>
      for (let i = 0; i < localStorage.length; i++) {
        const k = localStorage.key(i);
        if (k.startsWith("chessbook-corrections:")) {
          const v = JSON.parse(localStorage.getItem(k));
          delete v.corrections.glyphs[s];
          localStorage.setItem(k, JSON.stringify(v));
          return k;
        }
      }
      return null;
    }, sym.sym);
    check("the device holds the corrections in its storage", !!newer);
    // the change was made "earlier" than the file's: the file's corrections win
    await b.page.evaluate((id) => {
      const m = JSON.parse(localStorage.getItem("chessbook-library:" + id));
      for (const k in localStorage) if (k.startsWith("chessbook-corrections:")) m.corrections = { updated: 1, sent: 0, seen: localStorage.getItem(k) };
      localStorage.setItem("chessbook-library:" + id, JSON.stringify(m));
    }, one.id);
    await b.page.evaluate(() => { document.getElementById("status").textContent = ""; });
    await addFile(b, file1);
    await b.page.waitForFunction(() => /already in your library/.test(document.getElementById("status").textContent),
                                 null, { timeout: 60000 });
    const won = await b.page.evaluate((k) => ({ said: document.getElementById("status").textContent,
                                                  fix: JSON.parse(localStorage.getItem(k)) }), newer);
    check("the newer corrections of a book file win, and the user is told",
      /corrections in the file are newer/.test(won.said) && won.fix.corrections.glyphs[sym.sym] === piece, won);

    // ---------------------------------------------------------------- removing
    // (the pictures are stored as they are drawn: a busy machine stores them a little later)
    const keptPics = await b.until(() => b.page.evaluate((id) => LIB.pagesCount(id).then((n) => n || null), one.id),
                                   "the pictures of the pages shown in the device's store", 60000).catch(() => 0);
    check("the pictures of the pages shown are kept on the device", keptPics > 0,
          { keptPics, stats: await b.page.evaluate(() => Object.assign({ open: openChapter, id: LIB.current && LIB.current.id }, window.pictureStats)) });
    await b.page.click("#books li.book[data-id='" + one.id + "'] .remove");
    check("removing asks first", await b.page.evaluate((id) =>
      /Remove this book/.test(document.querySelector("#books li.book[data-id='" + id + "'] .confirm").textContent), one.id));
    await b.page.click("#books li.book[data-id='" + one.id + "'] .confirm .yes");
    await b.page.waitForFunction(() => document.querySelectorAll("#books li.book").length === 0 &&
      !document.getElementById("libempty").hidden);
    const gone = await b.stored();
    const left = await b.page.evaluate(() => Object.keys(localStorage).filter((k) =>
      /^chessbook-(library|corrections|selection|bookmarks):/.test(k)));
    const picsLeft = await b.page.evaluate((id) => LIB.pagesCount(id), one.id);
    check("a removed book leaves nothing behind", gone.books.length === 0 && gone.files.length === 0 && left.length === 0 &&
          picsLeft === 0, { gone, left, picsLeft });
    await b.close();

    // ---------------------------------------------------------------- a reading cut short
    {
      const profileC = path.join(work, "profile-c");
      let c = await device("cut short", DESK, profileC);
      await openLibrary(c);
      await c.page.goto(siteUrl + (siteUrl.includes("?") ? "&" : "?") + "pace=1500");
      await c.page.waitForFunction(() => document.body.classList.contains("library"), null, { timeout: 60000 });
      await whenReady(c);
      await c.page.setInputFiles("#file", book2);
      await c.page.waitForFunction(() => LIB.current && LIB.current.id, null, { timeout: 600000 });
      const id = await c.page.evaluate(() => LIB.current.id);
      const kept = await c.until(async () => {
        const b = (await c.stored()).books.find((x) => x.id === id);
        return b && b.partial && b.partial.parts.includes("boards") ? b : null;
      }, "the parts of the reading under way", 900000);
      check("the parts of the reading are kept while it goes on",
            !kept.reading && (await c.stored()).files.includes(id + ":partial") &&
            (await c.page.evaluate(() => document.body.dataset.book)) !== "read", kept);
      // the reading is lost (as when iOS closes the app); the book is opened again
      await openLibrary(c);
      const left = (await c.stored()).books.find((x) => x.id === id);
      check("the library holds the book with the parts and without a reading", left && !left.reading && left.partial, left);
      await c.instrument();
      const t = now();
      await c.page.click("#books li.book[data-id='" + id + "'] .open");
      await c.page.waitForFunction(() => document.body.dataset.book === "read", null, { timeout: 1800000 });
      timing("a reading cut short, finished (s)", now() - t);
      const said = await c.page.evaluate(() => window.__said);
      check("the reading goes on from the parts kept",
            said.some((x) => /taken up where it stopped: the pages and the boards are read already/.test(x)), said);
      // the reader closes the app the moment the sign of work stops: the library holds the reading
      await c.page.waitForFunction(() => window.__got.includes("reading") &&
        !document.getElementById("busy").classList.contains("on"), null, { timeout: 600000, polling: 10 });
      await c.close();
      c = await device("cut short, closed as the work stops", DESK, profileC);
      await openLibrary(c);
      const s = await c.stored();
      const fin = s.books.find((x) => x.id === id);
      check("the finished reading replaces the parts",
            fin && fin.reading && !fin.partial && !s.files.includes(id + ":partial"), { fin, files: s.files });
      // opened once more: from the stored reading, with its thumbnails
      await whenReady(c);
      await c.instrument();
      await c.page.click("#books li.book[data-id='" + id + "'] .open");
      await c.page.waitForFunction(() => document.body.dataset.book === "opened", null, { timeout: 600000 });
      await c.page.waitForFunction(() => window.__got.includes("done"), null, { timeout: 600000 });
      const got = await c.page.evaluate(() => window.__got);
      check("a stored book draws no thumbnails again", !got.includes("thumbs"), got);
      check("and is not saved again", !(await c.page.evaluate(() => window.__sent)).includes("save"));
      // offline: the app and the book open from the device (sw.js and the library)
      offline = true;
      await c.ctx.setOffline(true);
      await openLibrary(c);
      await whenReady(c);
      await c.page.click("#books li.book[data-id='" + id + "'] .open");
      await c.page.waitForFunction(() => document.body.dataset.book === "opened", null, { timeout: 600000 });
      const offPage = await c.waitFrame(() => window.READER && window.readerState && window.readerState.page &&
        document.getElementById("pageimg").naturalWidth > 0 && window.readerState.page, null, 300000);
      check("offline, the app opens and the book shows its page", offPage > 0, offPage);
      await c.ctx.setOffline(false);
      offline = false;
      await c.close();
    }

    // ---------------------------------------------------------------- an EPUB
    if (epubFile) {
      const e = await device("an EPUB", DESK);
      await openLibrary(e);
      await addBook(e, epubFile);
      const fileName = await e.page.evaluate(() => LIB.current.book.fileName);
      check("an EPUB is kept as the PDF it is laid out into",
            fileName === path.basename(epubFile).replace(/\.epub$/i, "") + ".epub.pdf", fileName);
      await openLibrary(e);
      const entry = await e.page.evaluate(() => Array.from(document.querySelectorAll("#books li.book"), (li) => ({
        title: li.querySelector(".title").textContent, kind: li.querySelector(".kind").textContent,
        epub: (li.querySelector(".meta.epub") || {}).textContent || null })));
      check("the library lists the EPUB by its title, marked as laid out from an EPUB",
            entry.length === 1 && entry[0].title === "Little Epub" && entry[0].kind === "EPUB" &&
            entry[0].epub === "Laid out from an EPUB file, so its page numbers are the program's own and differ from any printed edition.", entry);
      await whenReady(e);
      await e.instrument();
      const label = await e.page.evaluate(() => document.querySelector("#books li.book .open").getAttribute("aria-label"));
      check("the EPUB's note is in the entry's label", label.endsWith(" Laid out from an EPUB file, so its page " +
            "numbers are the program's own and differ from any printed edition."), label);
      // what the page shows (not only what it is told: a later message must not replace it at once)
      await e.page.setInputFiles("#file", epubFile);
      await e.until(() => e.page.evaluate(() => /already in your library/.test(document.getElementById("status").textContent)),
                    "the library saying it holds the EPUB already", 120000);
      await e.page.waitForFunction(() => document.body.dataset.book === "opened", null, { timeout: 600000 });
      check("adding the same EPUB again says the library holds it and opens it",
            (await e.stored()).books.length === 1 && !(await e.page.evaluate(() => window.__sent)).includes("convert"),
            await e.page.evaluate(() => window.__sent));
      await e.close();
    }

    // ---------------------------------------------------------------- pictures of the library
    for (const [name, opts] of [["iphone13", PHONE], ["ipad_landscape", IPAD]]) {
      for (const scheme of ["light", "dark"]) {
        const s = await device("pictures " + name + " " + scheme, Object.assign({}, opts, { colorScheme: scheme, share: true }));
        await openLibrary(s);
        for (const f of [file2, file1]) {
          await addFile(s, f);
          await s.page.waitForFunction(() => document.body.dataset.book === "opened",
                                       null, { timeout: 600000 });
          // (the button's own click: on a phone the top bar slides away as the book scrolls to its
          // place, perhaps between a tap's aim and the tap)
          await s.page.dispatchEvent("#another", "click");
          await s.page.waitForFunction(() => document.body && document.body.classList.contains("library"));
        }
        await s.page.waitForFunction(() => document.querySelectorAll("#books li.book").length === 2 &&
          !document.getElementById("libspace").hidden);
        await s.page.evaluate(() => document.fonts.ready);
        await s.page.evaluate(() => { document.getElementById("status").textContent = ""; });
        const wide = await s.page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
        check("the library does not scroll sideways", wide <= 0, wide);
        if (name === "iphone13") {
          check("an iPhone outside the Home Screen is told to add the page there",
            await s.page.evaluate(() => !document.getElementById("libhint").hidden));
        }
        await s.shot("device_library_" + name + "_" + scheme + ".png");
        if (scheme === "light") {
          await s.page.click("#books li.book:last-child .remove");
          await s.shot("device_library_" + name + "_remove_" + scheme + ".png");
          await s.page.click("#books li.book:last-child .confirm .tb:not(.yes)");
          if (name === "iphone13") {
            await s.page.click("#libhint button");
            check("the Home Screen note can be hidden", await s.page.evaluate(() => document.getElementById("libhint").hidden));
            await s.page.reload();
            await s.page.waitForFunction(() => document.body.classList.contains("library"));
            check("the hidden note stays hidden", await s.page.evaluate(() => document.getElementById("libhint").hidden));
          }
        }
        await s.close();
      }
    }
    mode = "";
    check("no console errors", out.errors.length === 0, out.errors);
    out.ok = true;
  } catch (e) {
    out.failure = String(e && e.stack || e);
  }
  console.log(JSON.stringify(out));
  process.exit(out.ok ? 0 : 1);
}

run();
