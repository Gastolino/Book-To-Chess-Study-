# The audit plan: cycles to 85%

The audit hunts the program's errors on the eight books and fixes them, in
cycles, until the owner says "thanks". Each cycle ends with the measures
below taken again, so that every cycle shows what it gained.

## The targets

| measure | how it is taken | start | now | target |
|---|---|---|---|---|
| Success rate, all books | `tools/audit/score.py`: printed moves shown green and read as printed, with the whole line before them | 62.5% | 82.6% | **85%** |
| Success rate, each book | the same, book by book | see below | see below | **85% each** |
| Problems solved | confirmed findings whose causes are fixed and merged | 0 of 140 | 10 of 140 | **119 of 140 (85%)** |
| Silent errors | green moves that the print contradicts (`score.py`, "wrong") | 1,001 | 74 | **under 100** |
| App failures | confirmed app findings still open | 7 | 0 | **0** |
| Tests | the fast suite and the browser tests | pass | pass, but for four tests that fail on f9cfaa4 already | **pass, every cycle** |

The success rate of each book, and the milestone each book must reach:

| book | start | now | after cycle 3 | after cycle 5 | end |
|---|---|---|---|---|---|
| Ivanchuk (the control) | 100.0% | 100.0% | 100% | 100% | 100% |
| Alekhine | 86.9% | 93.7% | 88% | 90% | 90% |
| Tangborn | 75.3% | 92.7% | 82% | 85% | 85% |
| Grand Prix | 67.6% | 89.7% | 75% | 82% | 85% |
| Primer | 61.0% | 79.7% | 68% | 78% | 85% |
| KIA | 44.7% | 72.8% | 62% | 75% | 85% |
| Planning | 29.6% | 49.9% | 45% | 65% | 85% |
| Brunthaler | 0.0% | 78.1% | 30% | 60% | 85% |
| **All books** | 62.5% | 82.6% | **70%** | **78%** | **85%** |

A fix that lowers any book's rate is sent back, unless the pages show
that the moves it loses were wrong.

## The cycle

Each cycle has seven steps, in this order.

1. **Measure.** `score.py` gives every book's rate on the merged code, and
   `scan.py` gives the candidates of each book.
2. **Choose.** Up to fifteen causes, taken from the diagnosis
   (`output/audit/runs/solve.json`) and from the latest hunt. The causes
   that cost the most moves in the books furthest below their milestone go
   first, and every fix sent back by a reviewer goes again with the
   reviewer's notes.
3. **Fix.** The workflow's "fix" mode, in three parallel runs of up to five
   causes each. Each fixer works in a separate copy of the repository with
   the books linked, writes a test that fails before the fix, makes the
   fix, reads all eight books and runs `compare.py` and `score.py`.
4. **Review.** A reviewer checks every fix: the test fails before the fix
   and passes after it, the tests that read the real books pass, the gains
   are true on the page, and no book's rate falls without a reason.
5. **Merge.** The approved fixes go on `claude/audit-fixes`. The fast suite
   runs, the books are read again, and `score.py` and `compare.py` compare
   the cycle's end with its start.
6. **Check on the page.** Twenty moves of each book that changed status are
   looked at on the page, so that the measure stays honest.
7. **Report.** The table above, filled in; what was fixed; what was sent
   back and why.

Every second cycle, and whenever the list of causes runs short, the cycle
begins with a **hunt**: the workflow's "find" mode on the three books
furthest below their milestone, and on the app, so that new errors come in
as old ones go out.

## The cycles

| cycle | contents | state |
|---|---|---|
| 1 | Hunt on all books (140 findings confirmed, 12 refuted), diagnosis into 89 causes, eight fixes; four merged: typeset books read as printed, capital C as the c-file, "!" read as "1", notes kept with their game | done: 63.8% |
| 2 | Five fixes merged: Tangborn's running heads, the b/h and c/e twins decided by a diagram, taps after a gap, the eye on the phone, saving the reading. The other causes of the cycle stopped at the usage limit and move to cycle 3. From here on, one fixer works at a time and scripts check each fix | done: 66.5% |
| 3 | Seven causes fixed, one fixer at a time, checked by scripts: Brunthaler's captions, split squares and moves font (0% to 53%); KIA's glued moves and moves at a line's end (53% to 56%); printed move numbers anchor the line; Planning's numbers beside a board, ClearScan's signs for f3 and f1, and wide boards (36% to 44%); Undo at a missing move and the silent board. The score learnt OCR's split squares and ClearScan's square signs | done: 70.7% |
| 4 | Brunthaler and Tangborn: the white queen on a dark square read as a black piece, the side-to-move marker. KIA and Grand Prix: a diagram that contradicts its line corrects it. Primer: move numbers in OCR forms, capture marks swallowed by the figurine. The score learnt "C4" for c4 and, in the scanned books, OCR's twin letters where the print is no legal move (70.9% to 73.9% on the same readings). Then: notes after a diagram hang from the line that starts there; the game goes on from the diagram before its next move, across notes or an Exercise box; "13 .. .f6" is a pawn's move; an old reading of the decoder returns only if it read its own token nearly as well. The score learnt the Primer's lost f-file letter and a figurine's junk, and dropped the b/h and c/e twins, which hid wrong moves (KIA pp. 95, 144). KIA: Black's moves in the body font and glued numbers; a confident diagram overrules a doubtful line. Brunthaler: boards read with ClearScan's glyphs drawn over them (221 to 312 boards), long notation read by both its squares. Alekhine: Black's numberless move after a heading or an answer (674 moves, no loss). Primer: Black's move number whose dots OCR set apart. A move read through a slip of its square or capture mark turns amber where the line went wrong (silent errors 418 to 294; ten sampled on the page, all wrong as read). The score learnt the Primer's "ffi" for f8. Tried and left out: placing a run around one unreadable move (two runs placed, no gain). KIA: a game goes on from a diagram among its unplaced moves; OCR's letters for a move number read by the numbering around them; a line goes on from a sure diagram whose next moves read from it. Checked on the page and left as they are: amber twin guesses (8 of the 15 costliest are right, so the score's rate is a lower bound) and the fill of a failed move (already chosen with the moves after it). Numbered threats shown as variations; a note run goes on from a deeper variation printed before it; prose moves after a colon or an if-clause, intended moves and a plan noun's moves read as lines, long square brackets stay open; typeset games read past a misprinted move number and a number in its own font (Tangborn 89.5% to 92.7%); a piece letter read as another piece is guessed, not green. Alekhine: a game named in a note across a line break is no header (92.2% to 93.7%). KIA: a move beside a question's shaded box is no coordinate; a note's first move read through a slip is guessed (silent errors 264 to 225). Not merged: Planning's moves under a board (lost rate), runs with one unreadable move (no gain). | paused at the owner's request: 81.2% |
| 5 | Three lanes, merged on `claude/cycle5`. Decode: a move read through a slip of its square, with a printed square left over, or through a promotion's print that promotes nothing is guessed, not green, unless a check sign, a capture mark or the square the piece leaves bears it out; OCR's "Yz-Yz" is the half-point result; a font's glyph that draws another rank than its text layer names reads as the rank the moves show; junk for a piece and its file together, with a rank after it, is that piece's move (silent errors 154 to 74). Place: moves that end in a sentence after a line of moves are read as moves; a line naming the players after their colour boxes is the game's header (Brunthaler +17, Grand Prix +11). EPUB: the Kasparov EPUB reads (77.9% to 96.6%, measured apart from the eight books): boards saved with white space round them, one board per place of a picture, Cyrillic letters drawn like Latin ones, quotation marks split off a move, a bracketed note in the body font is a variation, a move number and castling above a board are the game's move (Primer +12, Planning +4). The score learnt, apart from the reading: the whole glyph table, promotions, long notation, the f-file's "fl" and the b/h twins only where a check sign bears them out, never c for e (81.2% to 82.1% on the same readings, silent errors counted 225 to 154). Not merged by the review: guessed first moves in KIA (+41 read, 4 fewer wrong) and the Primer (+43, 10 fewer wrong), failed moves after a gap (+69, one more wrong, right on the page), unnumbered first moves (+71, one more wrong, right on the page), illegal moves where numbered (+681, one fewer wrong, its first three commits not proven one by one); guessed first moves in Planning (diagnosed, mostly the text layer's own letters: no fix), threats and the shapes retry (nothing passed the gate) | done: 82.6% |
| 6 and after | Fixes by cost, a hunt every second cycle, until every target is met and the owner says "thanks" | |

## Where things stand

- `claude/cycle5` holds every merged fix: the decode, place and EPUB lanes
  of cycle 5 on top of cycle 4 (f9cfaa4). All eight books were read on its
  code (fe861637a9ec): all books 82.6% (52,809 of 63,899), 74 silent
  errors, against 82.1% (52,441) and 154 on cycle 4's code with the same
  score. Each merge was read and scored on its own: decode +324 read and
  80 fewer wrong, place +28, EPUB +16, none with more wrong. Nothing was
  reverted.
- The score changed in this cycle, so the rates are not comparable with
  cycle 4's 81.2%: on cycle 4's reading the new score gives 82.1% and 154
  wrong (the old one 81.2% and 225).
- Every test file was run on the head. Four tests fail, all of them on
  f9cfaa4 as well: `test_figshapes.py::test_build_reads_the_figurines` and
  `::test_corpus_figurine_truth[brunthaler]` (the book has no figurine
  shapes), `test_reader.py::test_primer_reader_in_chromium` (ArrowRight
  after choosing the line L414 on page 251 does not move) and
  `::test_puzzles_in_chromium` ("solution in words covered"). The EPUB
  lane repaired the three puzzle and EPUB tests that failed under PyMuPDF
  1.28.2.
- The 85% target is not reached. Below it: Planning 49.9%, KIA 72.8%,
  Brunthaler 78.1%, the Primer 79.7%.
- Open, measured, not merged: KIA's "!" read as 1, l or I
  (`audit/c5-kia-guess`, +41), the Primer's guessed first moves
  (`audit/c5-primer-guess`, +43), failed moves after a gap (+69, one more
  wrong that the page shows right), unnumbered first moves
  (`audit/c5-unnumbered-first`, +71, the same), illegal moves where
  numbered (+681 on its own base). Planning's guessed first moves are
  mostly the text layer's own letters ("b4" printed h4, "83" for a3), which
  neither the reading nor the score can confirm; Planning moves that
  ClearScan kept as pictures still need OCR of the pictures.
- `tools/audit/why.py CODE BOOK` groups each book's unread moves by cause.

## Books the reader was not tuned on

Four books of the owner's that no cycle has read, kept apart from the
eight to measure what the reader does on a book nobody tuned it for
(`tools/audit/books.py` EXTRA; `tools/audit/link_books.sh` links them).
Read on 2026-12-11 with the code of cycle 5's head (digest fe861637a9ec,
branch `claude/cycle6`), before any fix, and scored with cycle 5's
`score.py`; "misplaced" is the path check under review on
`audit/c6-path-check` (89c9ee8).

| book | what it is | pages | rate | read / tokens | wrong | misplaced |
|---|---|---|---|---|---|---|
| `dvoretsky` | *Dvoretsky's Endgame Manual*, ClearScan; figurines as control characters or OCR junk | 408 | 15.7% | 6,589 / 41,958 | 145 | 1,641 |
| `silman` | Silman, *How to Reassess Your Chess*, ClearScan, letters | 670 | 75.0% | 22,411 / 29,880 | 111 | 608 |
| `tal` | *The Life and Games of Mikhail Tal*, ClearScan, figurine junk | 499 | 34.9% | 7,350 / 21,083 | 105 | 1,446 |
| `supergm` | *Think Like a Super-GM*, calibre, a figurine font | 700 | the reading fails: `ValueError` in `pdftext._page_number` ("²") | - | - | - |
| **the three read** | | | 39.1% | 36,350 / 92,921 | 361 | 3,695 |

These figures are not yet checked against the print: the score compares
squares and piece letters with the text layer, and these text layers
have slips the score was not taught (Silman's ClearScan sets f3 as "B" or
"8": "NB" prints Nf3).

**The score on these books, checked on the page.** Silman's ClearScan
sets f3 as "B" after a piece letter ("NB" prints Nf3, pp. 195, 476, 488,
512, 643, 650) and as "8" alone for a pawn (pp. 359, 483, 549, 553, 577),
and Tal's text layer is OCR's, whose twins ("rs" for f5, pp. 129, 178,
229, 267, 275, 302, 350, 401) show the printed move: the score learnt
both and counts Silman and Tal among the scanned books. Dvoretsky prints
a pawn's capture by its two files ("2 ef gf 3 g4!", p71), which the score
now reads as that capture. Dvoretsky stays out of the scanned books: its
twins let wrong moves pass (p333, p359). Super-GM's figurine font reads as
piece letters and needs nothing; its puzzle tables are pictures (p120),
whose moves have no box and are not counted. With this score the base
reading gives Dvoretsky 15.9%, Silman 85.1%, Tal 37.1% (the first column
below).

**After the fixes of cycle 6** (branch `audit/c6-unseen-books`, read on
2026-12-12, digest 143d0d049e36), scored with the branch's `score.py`;
misplaced by the path check of `audit/c6-path-check` with the same
allowances (`audit/c6-unseen-score-wip`):

| book | cycle 5 (fe861637a9ec) | after (143d0d049e36) | wrong | misplaced |
|---|---|---|---|---|
| `dvoretsky` | 15.9% (6,658 / 41,959) | 27.0% (11,504 / 42,640) | 144 to 127 | 1,485 to 1,291 |
| `silman` | 85.1% (25,416 / 29,882) | 87.5% (26,155 / 29,885) | 8 to 8 | 387 to 379 |
| `tal` | 37.1% (7,821 / 21,083) | 44.1% (9,302 / 21,095) | 57 to 57 | 332 to 238 |
| `supergm` | the reading fails | 75.8% (11,800 / 15,561) | 1 | 798 |
| the eight books | 82.6% (52,809 / 63,899) | 82.7% (52,840 / 63,902) | 73 to 72 | 1,114 to 1,116 |

By cause, each read on its own step:

| cause | where | gain |
|---|---|---|
| a superscript digit ("²") at the margin taken for a page number: `ValueError` | `pdftext._page_number` | Super-GM 0 to 11,788 read |
| a pawn's capture printed by its two files ("dc") | `movetext` | Dvoretsky +1,254, Tangborn +4, Brunthaler +1 |
| a small square picture of a whole board taken for part of one; a clear outline outvoted by the games' squares; both queens of a book in one group of drawings | `selection`, `stage1_inspect`, `boards` | Dvoretsky +3,504, Tal +1,481, Silman +739, KIA +25, Super-GM +12 |
| an endgame manual's boards turned round by the games' squares; the rest of a long move after a figurine's junk and a file | `boards`, `movetext` | Dvoretsky +88, Brunthaler +1 |

Losses looked at on the page: KIA p52 (the book prints "7...Nc6" twice;
the doubtful move of that line moved from move 7 to move 6 when the book's
glyph counts grew, so 6...Nc6 and 7.Bd3 are no longer read and the path
check counts two more misplaced moves); Tal pp. 358-359 (the board now
read right meets "13...Re8", which the text layer lacks, and 33 moves of
p359 are left unplaced).

What is left, by `why.py` on the head (with the allowances above):
- Dvoretsky (31,804 unread): lines that start after a heading or other
  moves (6,916), failed moves (3,456), moves not legal where the numbering
  puts them (3,318), a diagram's line that does not reach the move's number
  (4,701); its figurines are control characters per font ("\x03b7" for
  Kb7), read through the glyph table.
- Tal (11,896): moves not legal where the numbering puts them (1,767),
  failed moves (1,765), lines from a diagram the selection leaves out (785),
  after a heading (1,265).
- Super-GM (4,472): moves not legal where the numbering puts them (1,329),
  after a heading (991), misplaced after a doubtful move (367) or on a board
  the next diagram contradicts (266). Its main line is printed at the margin
  and its notes indented; a margin move after a note ("3.Nb4!" after
  "2...Nxd4", p157) is hung from the note's move, not from the main line's.
- Silman (3,927): moves not legal where the numbering puts them (933),
  lines from a diagram the selection leaves out (279), a first move
  without a number (264).

## Where things are

- The auditor: `tools/audit/`, `.claude/workflows/book-audit.js`,
  `.claude/agents/book-auditor.md`.
- The merged fixes: branch `claude/audit-fixes`.
- Each fix on its own branch, `audit/<cause>`, approved or not.
- The findings, the causes and the reports: `output/audit/runs/` and
  `output/audit/reports/` in the working copy (not in git).
