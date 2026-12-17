# The cycle 7 plan

> **Since this plan was written (14 December 2026).** Cycle 6 is deployed (pull request #33) and stopped; `docs/cycle6-stop.md` says where each rejected attempt waits. A test of a vision model as a second reader, which reads each page from its picture, has begun on branch `claude/vision-haiku`: on Planning, the low-cost model under test gave a move for 2,535 of the 2,876 tokens the program does not read. Its results decide how much of the decode lane below remains to be done by rules.

This plan rests on a survey of every unread move of the seven books below
100% on cycle 5's head (code fe861637a9ec). One surveyor per book traced
each unread move to its first bad move or run and looked at the pages; an
independent verifier then checked the claims on the page and recounted the
largest causes. Where the verifier corrected a count or an owner, this plan
uses the verifier's figure.

How to read the numbers:

- "Moves" are the score's tokens (`tools/audit/score.py`). Page numbers are
  PDF pages.
- A count was counted by the surveyor or the verifier. A gain is the
  survey's estimate, corrected where the verifier corrected it; a gain that
  was measured says so. The verifier for Planning cut the book's decode
  gains as a whole (+300 to +200), so Planning's three decode parts are
  scaled by the same two thirds, and say so.
- The surveys' scripts and pictures are under `/tmp/survey-<book>/` on the
  audit machine, not in git. Every page named here can be seen again with
  `page.py`.

## Where the books stand

The rates of fe861637a9ec, what a careful reader would count today, the
most the book can reach with every cause within reach fixed, and what the
causes below would give at their estimates.

| book | score now | careful count | ceiling | after the causes below | 85% |
|---|---|---|---|---|---|
| Ivanchuk | 100.0% (152) | 100% | 100% | | met |
| Alekhine | 93.7% (14,278 of 15,239) | 92.3% (14,068) | 97.1% (14,794) | 96.0-96.6% | met |
| Tangborn | 92.7% (7,667 of 8,271) | 92.3% (7,562 of 8,195) | 97.1% (8,033) | about 96.6% | met |
| Grand Prix | 89.7% (8,746 of 9,749) | 89.1% (8,688) | 98.6% (9,612) | 96-97% | met |
| Primer | 79.7% (9,967 of 12,498) | 83.6% (10,443), less under 0.6 point | about 97% | 86.5-88% | reachable, with the score and the reading |
| Brunthaler | 78.1% (2,147 of 2,748) | at most 77.6% (2,132) | about 98.5% | 86-88% | reachable |
| KIA | 72.8% (7,144 of 9,810) | lower, by up to 342 | about 95% (9,360) | about 87% (8,560) | reachable only with place and structure |
| Planning | 49.9% (2,708 of 5,432) | about 54.6% (2,966), less 43 | 95-96% | 78-80% | not with the causes known |
| **All books** | 82.6% (52,809 of 63,899) | | about 97% | about 91% | needs +1,506 |

**Planning.** Ceiling 95-96%: 5,180-5,230 of 5,420 once the 12 index
tokens leave the count. Every cause below, at the verifier's estimates,
gives 78-80%: from 2,708, the score +258, pictures +200, text in and under
boards +130, boards +200, one line across boards +250, decode +200, amber
+60, placing +120, game starts +80, threats +40. 85% (4,607) needs the
score fix and about 70% of every other unread move. The survey's 83%
rested on +420 from pictures; the verifier found the picture moves to be
270-310, not 527. The careful count adds the 20 roots that the score
refuses (2,966) less the 43 of them that stand in a wrong line on p223; a
further 258 read moves lie behind failed moves and are unchecked.

**KIA.** About 450 moves are out of reach, so the ceiling is about 95%.
The causes below give about 87% (8,560) if every estimate holds, 205 of it
from the score. The one estimate that was measured, the "!" read as 1
(`audit/c5-kia-guess`), came in at +41 against +125. The base may be too
high: 342 counted moves sit behind 18 failed fills, at least 53 of them on
a wrong board. Of the score's 8 wrong, 5 are right on the page.

**Primer.** Counting the 41 moves the score refuses although they are right
on the page gives 83.6% (10,443). The reading fixes the verifier supports
add 370-575, for 86.5-88%. The reading alone reaches 82.7-84.3%, so 85%
needs both. Out of reach for good: about 120 prose moves, and 131 threats
unless threats are shown after a null move.

**Brunthaler.** At least 15 counted moves are wrong on the page (p148 5,
p126 5, p123 3, p157 1, p113 1), so the careful count is at most 77.6%.
The tokenizer (cause 5, about 110), the labels (cause 7, about 60) and the
move numbers (cause 14, about 89) give about 2,390 of about 2,728, 86-88%.

**Grand Prix.** Met. Corrected for the moves the score passes wrongly and
the non-moves it counts, 89.1%. Its causes matter where the same fix helps
Planning and KIA: note parents and OCR numbers.

**Alekhine.** Met. Counting a failed move as a break of its line, as the
score's own definition says, gives 92.3%: 210 green moves after failed
moves count read, 117 of them on pp. 79-80 after "18.Be2N". Almost all
that is left is the reply printed without its number (cause 10): 398 moves,
42% of the unread.

**Tangborn.** Met. The careful count leaves out 76 tokens of calibre's junk
and does not count 74 green moves in a wrong position nor 31 junk greens.
73 moves of its largest cause, and 35 of two smaller ones, are read already
by cycle 6's `audit/c6-place-salvage`.

**All books.** 85% is 54,315 read, 1,506 more than today on today's
measure. The cause sums below run above the verifiers' per-book
projections, because the verifiers did not credit the smaller causes they
did not check.

## What cycle 6 carries already

The surveys measured cycle 5's head. Cycle 6's branches, not merged when
this plan was written, already change the code of several causes below.
Cycle 7 begins on cycle 6's merged head, so these causes are measured again
first.

| branch | what it does | causes below |
|---|---|---|
| `audit/c6-place-salvage` | a reply printed without its number before a note run, where it alone is legal and the run reads on (528696a); a number glued behind a whole move, "h5.23...Qb8", read with all its digits (10cbb08, the same patch as cycle 5's 61572c4, whose reading the Tangborn verifier measured); a move the line's text lacks, supplied where the moves after it decide it (ee8c533, the same patch as cycle 5's 61bae55 on `audit/c5-failed`); a number glued to the word before it, "If26" (dc8a589); a note run goes where every move reads as printed (da9c210, d093363, 830b108, bf14b1e); a bracket closes at a full stop or colon (f61d922); moves numbered on go on with the line, not from a diagram between (3f7dc72) | 2, 3, 5 (Tangborn's 73), 10, 14, 18 |
| `audit/c6-threats-rest` | moves after "with" or "after" that meet or carry out a plan or a threat are play; a capture mark binds the move | 17 (Alekhine) |
| `audit/c6-planning-letters` | a ClearScan glyph read by the letter its picture draws ("b4" printed h4, "83" printed a3) | 1 (Planning), 8 |
| `audit/c6-decode-salvage` | "A" or "I" in the move font is a word; a figurine whose picture names another piece is a guess | 3 (Planning p218, p182), 6 |
| `audit/c6-shapes-shared`, `audit/c6-long-junk`, `audit/c6-base-tests` | a figurine read by its picture across shared junk; long notation's junk read by shape; a promotion's five-character junk; players named in a list of games are no move | 6, score faults 7 |
| `audit/c6-path-check` | the score counts green moves whose path the print contradicts as misplaced, and replays through failed moves | score faults 1-5 |

## The causes, ranked by the moves a fix would gain

| # | cause | owner | gain | books |
|---|---|---|---|---|
| 1 | The score refuses moves the program reads right | score | about 980 (the measure only) | Primer 476, Planning 258, KIA 205, Brunthaler 39, Grand Prix 1 |
| 2 | Note runs placed on the wrong parent, or on none | place | about 800 | KIA 390, Grand Prix 100-165, Planning 120, Primer 110, Tangborn 26, Brunthaler 24, Alekhine 5 |
| 3 | A move the text lacks: fill it, or read its picture | place, decode | about 400 | Planning 200-250, Primer 90, Tangborn 80 |
| 4 | A game not kept as one line across its boards and breaks | structure | about 390 | Planning 250, KIA 120, Tangborn 21 |
| 5 | Printed moves the tokenizer drops, splits or glues | decode | about 390 | Grand Prix 165, Brunthaler 110, Primer 50, Tangborn 45 (73 more in cycle 6), Alekhine 16 |
| 6 | Figurine junk read as another piece | decode | about 350 | Primer 160, Planning 100, KIA 60, Brunthaler 27 |
| 7 | Game, chapter and puzzle starts | structure | about 340 | Grand Prix 85, Planning 80, Brunthaler 60, KIA 60, Alekhine 43, Tangborn 8 |
| 8 | OCR slips of a rank, a file or a capture mark | decode | about 330 | Grand Prix 160-215, Brunthaler 60, KIA 50, Planning 43 |
| 9 | Boards read or tied wrongly | structure | about 320 | Planning 200, KIA 65, Primer 45, Brunthaler 9, Tangborn 2 |
| 10 | A reply printed without its number before a run | place | about 300 | Alekhine 250-340, Tangborn 2 |
| 11 | Board pictures not read, and the text in them not taken | structure | about 270 | Planning 130, Primer 110, Brunthaler 27 |
| 12 | Right moves left amber | decode | about 210 | KIA 100, Planning 60, Primer 40, Brunthaler 13 |
| 13 | Boxes and lists that close the game line | structure | about 160 | KIA 150, Alekhine 9, Grand Prix 2 |
| 14 | Move numbers misread or misprinted | decode, place | about 135 | Brunthaler 89, Tangborn 45 |
| 15 | Signs and punctuation glued to a move | decode | about 115 | Grand Prix 70, KIA 41 (measured), Tangborn 4, Alekhine 1 |
| 16 | Solutions and analysis after the result not tied to their exercise or game | structure, place | about 110 | Primer 107 |
| 17 | Threats and plans that can be placed | place | about 95 | Planning 45, Alekhine 25, KIA 20, Primer 3 |
| 18 | Main moves read as notes because of their font or line | structure | about 70 | Tangborn 36, Brunthaler 18, Grand Prix 15 |
| 19 | Prose read as moves | decode | about 60 | Planning 57, Grand Prix 4 |

The reading causes (2 to 19) sum to about 4,830; the score cause adds
about 980 to the measure without changing the reading. Left out of the
families: KIA's 409 moves in 140 runs whose reason is "could not read its
move" (+125; the verifier's three instances show them owned by place and
decode together), KIA's plans with a gap (+13) and waiting moves (+9), and the
unaccounted moves (Planning 66, KIA 53, Primer 4).

### 1. The score refuses moves the program reads right

Owner: score (`score.py` agrees, agrees_here, twin_agrees). The measure
only: no move is read differently.

- Primer: 41 moves seen right on the page; counting them gives +476
  (79.7% to 83.6%). The forms: "fl" for f2 or f7 where f1 is legal, junk
  missing from the glyph table, "F" for f, ":5", "t'7", "leS", "M" for d,
  "8" for f3, "6" for f5, b/h with no check sign, "?" for 7.
- Planning: 20 roots, +301 measured, about +258 true, since 43 of them
  stand in a wrong line on p223; and p78 20...Ne7 (+2), which the survey
  missed. The forms: b/h, c/e, "N" for the bishop figurine all over p66,
  "83" for a3, "15", "lS", "U8" and "tIS" for the f-file, a lost file
  letter.
- KIA: 14 roots, +205. The forms: c/e, "1" for 7, junk without its file
  letter used fewer than 3 times, b/h with no check sign, a colon inside a
  square, a disambiguated move split into two boxes ("N1d2").
- Brunthaler +39: 26 behind amber long moves whose next move names the
  square, 13 from "H" for a rank and a check, and cut tokens.
- Grand Prix +1: p170 "9 f5", text "ts".

Pages: Primer p345 (21...Rff7, text "gfF7", 63 behind it); Planning p221
("22 h4!", text "b4!", board p221-2 shows the pawn on h4); KIA p84 ("28 Qxc5
Rxc5", text ":xes", 61 behind it).

Rule: accept an OCR form only from a table of the slips the book itself
shows on sure moves, and only where a witness picks the program's move and
no other legal reading. A witness is the next move's printed from-square in
long notation, a recapture on the square just captured (KIA p84's c/e), a
printed check sign, or the next printed moves read literally after this
move and after no other candidate. For ClearScan, read the glyph's picture
as the reader does on `audit/c6-planning-letters`. "?" for 7 keeps its
file letter; a bare digit at the expected move number is the number; a
split disambiguated move is one token.

Risk of silent errors: high if written generically. The KIA verifier found
5 of 5 c/e and b/h refusals outside the survey's list to be wrong moves,
and two of them (p217 33...e5 read c5, p10 4...c5 read e5) pass a two-move
witness. The Primer verifier found that the witness as the survey worded it
passes 8 of 24 wrong units, about 130 moves (p315 Ra3, p342 Kf7, p281 Kf5,
p368 Rf8, p273 Bf2, p287 Rd3, p300 Ra3, p204 Rf1). Junk such as "ga" has no
other candidate, so "no other candidate reads" cannot stop it. An "H" rule
alone would pass Brunthaler p120's wrong green 3.Kg1.

### 2. Note runs placed on the wrong parent, or on none

Owner: place (`assemble.py` candidates, place, why_not, other_reading).

- KIA about 390:
  - a run joined where its clean print is illegal, then bent to a twin or
    another piece (234 moves, +200);
  - continuations with no candidate parent (470 at stake; only 26 of 95
    runs read two moves from any position the reading holds, +100);
  - a plan read as moves, "the reply 7 b3 and 8 Bb2" (35, +35);
  - single numbered alternatives (157, about 70 placeable, +55).
- Grand Prix about 224 (+100-165): lettered sub-notes, brackets and prose
  mentions made branch points.
- Planning 224 (+120): sub-variations tried at the main line instead of at
  the note's own variation, a note hung at the wrong move.
- Primer about 110:
  - runs after "if X, then" (218 at stake; 1 of the 3 the verifier sampled
    was of this kind, +40);
  - "instead of" and "in place of", and lettered sub-lines (45, +30);
  - runs whose first move reads nowhere (137, mixed, +40).
- Tangborn 26: misnumbered note runs (19), sub-variations (6), a
  continuation taken for a threat (5).
- Brunthaler 24: a main move after "]" put inside the bracket (17), smaller
  slips (9).
- Alekhine 5.

Pages: KIA p25 (prints "12...Nf8 13 Nf1 Ne6 14 dxc5"; 13 Nf1 fails and
13...Ne6 is read Nxe5, 38 lost); Grand Prix p93 (c31 "8...cxd4 9 Ne5" and
c32 joined to the main 8 d4 instead of c3's 8 d4, 80); Primer p287
("6...Kh8? (in place of 6...Kf8!) ... 7.Rd7 ... 8.Rd8+", read Rd3, 18).

Rule: choose the parent from the text's structure before trying moves.

- A lettered sub-note hangs from the end of its parent note (c3 to c31).
- After a bracket closes, the line before the bracket goes on. A numbered
  move after "]" continues the bracket's parent, and its printed check sign
  must hold there.
- "Instead of X" and "in place of X" attach to X.
- A prose mention ("transposes to", "the X line", "than the normal", "see
  Game N") is no branch point. One side's moves joined by "and" are a plan.
- After the note's own variations, try every open variation and cited game
  whose next ply is the run's ply, nearest first, before the main line.
- Never take a twin or another piece for a move the print shows cleanly in
  order to fit a parent: try the other parents, else leave the run
  unplaced.

Risk: medium. A wrong parent where the moves are legal stays green and
silent (Grand Prix p55 "15 a4 Bg4"). The roots of the "no candidate" runs
are mostly upstream: a misjoin (KIA p246), an unread number (p126 "1S"), a
fragment start (p276), a note move in the main line (p295). Cycle 6's
place-salvage branch already changes this code; measure on its merge first.

### 3. A move the text lacks: fill it from the moves after it, or read its picture

Owner: place for the fill (`assemble.py` fill_gap and the gap path), decode
for the pictures (`figshapes.py`).

- Planning: 270-310 unread moves behind printed moves that are pictures. 57
  small bitmaps in the text columns hold a move with no text (the survey
  said 60), and 7 of 87 board images have a caption move with no text (the
  survey said about 37); +200-250.
- Tangborn: 87 moves behind text the conversion lost, where the next
  diagram fixes the missing plies (p145, p160, p126) or the print itself
  does (p74 "32.Q ... d5" is Qd5); +80, estimated, not measured. The
  verifier moved them from "out of reach" to place. 3 on pp. 93-94 stay out
  of reach.
- Primer: about 70 behind replies the print leaves out (solutions printing
  only White's moves, "after repeating moves") and about 36 behind printed
  moves the text layer lost (p107 "2.Na5 Ba8", p247 Qxf3, p50 "7.Nb5!"),
  +60-100; picture-only rows, +10.

Pages: Tangborn p145 ("5.O-O falls apart."; the one fill e6 Nbd2 Be7
reaches diagram p146-1, 22 lost); Planning p132 ("32 ... Kf8" is a picture,
the 8 moves after it are unplaced); Primer p107 ("2.Na5 Ba8" is missing
from the text layer, and 3.Rxc8 to 14.Nf7 fail, 22).

Rule: where a line has a gap of one to three plies, search the fills that
let every following printed move read and that reach the next diagram's
position. One fill, or fills that transpose to the same position, fill the
gap as a guess (amber), and the moves after it read green. A solution that
prints one side's moves gets the reply when it is forced, or when every
reply lets the next printed move stand, kept amber. Planning's bitmaps:
read the images 6-16 pt high in a text column, and the caption strips in
board images, against the book's own vector glyphs, as figshapes does for
figurines.

Risk: a fill that is not unique turning green (Tangborn p74 has two fills,
Qd5 and Qxd4, and only the diagram decides). The cycle 5 gap fill, now in
`audit/c6-place-salvage`, reads none of Tangborn's lost-text moves; the new
part is the search up to the next diagram. Planning's verifier advises the
board and line work (causes 4, 9, 11) before reading the bitmaps.

### 4. A game not kept as one line across its boards and breaks

Owner: structure (`assemble.py` from_diagram, side_fragment,
diagram_between, diagram_resync, no_start_reason).

- Planning 527: notes and main moves printed after a game line stopped at
  a picture, a gap or a failed move, or after the game was split into
  fragments at a board; +250. By the verifier's recount: a heading or other
  moves between 217, beyond a failed or gap move 127, beyond the end of an
  unbroken line 105 (post-game threats among them), before the fragment's
  start 69, line not found 67, line stops early 7. The 180 that follow a
  picture are under cause 3.
- KIA: notes that branch before a diagram fragment's start (97, +90), and
  moves after a game line that stopped at a failed move just before a
  diagram (36, +30).
- Tangborn: 21 on pp. 121-122, where line L62 starts from diagram p121-1 as
  if 26.Bxb7 Bxb7 had been played.

Pages: Planning p190 ("20 Bb2: 20 Bb2 Nb4 ...", but game L122 starts at
move 23); KIA p201 ("5 b3 (instead of 5 d3) 5...e6 ... 15 Rad1", 22
unplaced); Planning p117 ("29...Kf8 30 Qg6 ... 29...Kh8 30 Qh4+" after L67
broke at 27 Nh5+).

Rule: a diagram's fragment continues the game line that reaches its
position exactly, with that line's history and numbering, so that a note
printed after the board may branch from the game's moves before it. After
a break the next run goes on in the same line from the next board or fill,
not unanchored. A one-ply gap before a diagram that reads is filled as a
doubtful move.

Risk: notes placed into a game whose position was already wrong; a diagram
matched to the wrong game. Match the position exactly.

### 5. Printed moves the tokenizer drops, splits or glues

Owner: decode (`movetext.py` tokenize, `_pieces`, `_glue_cut`, `_scan_number`,
split_rank, split_from_rank).

- Grand Prix 187 (+165). "7 d3 b5 8 Bb3 Nxb3" has the text "bS .s Bb3
  Nxb3" and all four tokens are "other", so the 8...Nc6!? notes on pp.
  150-151 are lost (99). Also "Raft", "Rall", "Kell", "N a3", "NM", "es ds
  1S".
- Brunthaler 132 (+110). ClearScan sets a space as wide as a word gap
  inside a long move ("f" + " I+", "J:te" + "1xe3", "h 3-gl", "e 3 xh 3+").
  The survey's causes A and D are this one mechanism; puzzle #260 moves
  from E to D.
- Tangborn 147: numbers glued to the word before them ("Chess Life23...Bb5",
  "isma44.Rxc3", "hand.1.d4", "e5.>26...Bxb7"). 73 of them, on pp. 77-78,
  are read by commit 10cbb08 on `audit/c6-place-salvage`; about 46 are
  left (+45); the 21 on p121 also need cause 4.
- Primer 98 (+40-60): "1." set as "L", "U", "Ll" or "I.." and glued to the
  figurine, a figurine set apart from its square, "gn t" for Rf1+; and
  about 47 more behind gaps the tokenizer made (p314 31, p401 7).
- Alekhine 17 (+16): "1e4", "with...Qa3+".

Pages: Grand Prix p150; Brunthaler p131 (#276 prints "1.Rf1-e1 d7-d6", the
text cuts it into "Rf" and "1-e1 d7-d6", both red); Tangborn p24 ("Chess
Life23...Bb5"; 24.b3 to 33...Rc4 red).

Rule:

- Join to the move before it a piece that holds only rank glyphs and signs,
  or "-" or "x" and a square, when that move lacks its rank or its second
  square. Choose the rank by legality and confirm it by the next move of
  the same piece, whose from-square is printed.
- Read an OCR number (".s", "s", "1S", "so", "L", "U") in the slot where the
  numbering expects that number.
- Cut a glued number before its whole digit run when the part before it is
  no move.
- Join a lone piece letter, or figurine junk and a space, to the square
  after it. Split a word glued to "..." and a move.

Risk: low to moderate. English "so" and "as", and words that begin with L
or U: require the expected number and a legal move. New boxes enlarge the
score's denominator: Brunthaler has at least 134 printed moves with no
box, Grand Prix at least 22.

### 6. Figurine junk read as another piece

Owner: decode (`movetext.py` `_enumerate_parses` and the glyph model,
`figshapes.py`).

- Primer about 160:
  - junk read as another move: 15 first bad moves with 215-273 unread
    behind them (the survey said 299), +80-130 ("ga" for Rf3, "JU'l" for
    Rf2, the junk for Rf7 read as Kf7, "ffi" for Kf8 shown Kf7 green);
  - single failed moves on junk: "/" for 7, "m" for f8, "q8" for Bf3, the
    king's junk, "K~" (110, +35);
  - small units (+20).
- Planning: the figurine fault itself is 130-180 moves; 177 of the 252
  "could not read" moves are victims of a wrong position, not of a misread
  figurine (+100: the survey's +150 scaled).
- KIA 65 (+60): a king's junk read as the queen, junk read as the wrong
  file, a move number boxed as a move.
- Brunthaler 35 (+27): two origins in one move, 18 moves ("Ra4/c4xb4",
  "Re1(f8)xe8#"), and smaller slips, 17.

Pages: Primer p315 (43...Rf3 as "ga", guessed Ra3, 59 lost); Primer p344
(16.Rf2 as "JU'l", read Re1, 45); Planning p26 ("'ifxdJ" for Qxd1, ".i.gT!"
for Bg7).

Rule: where the junk's usual piece has no legal move to the square, try the
other pieces (the king for the queen). A reading must agree with the
printed check sign and capture mark: a move that gives no check where the
print has "+" is never green. `C_CHECK_FALSE` costs only 0.8 today, and
the Primer has 29 such green moves, 24 of them counted read. Parse "X/Y"
and "X(Y)" as one move with alternatives.

Risk: medium (the twin choice). Cycle 5 made slip readings amber to cut
silent errors from 154 to 74; keep that.

### 7. Game, chapter and puzzle starts

Owner: structure (`assemble.py` no_start_reason, start_from_initial,
initial_accept, firm_header, choose_start, exercise_diagram).

- Grand Prix 130 (+85): runs at moves 2-10 under chapter titles, in the
  contents and in conclusions (95), and the Index of Variations, where each
  chapter heading restarts at 1 e4 (35).
- Planning 93 (+80): Game 36 never starts because OCR set the first move's
  1 as "t" (p241, 41); a game score cut at its first line break (p198, 36);
  a column that begins with another game's run (p36); a bold line inside a
  paragraph (p22).
- Brunthaler 69 (+60): 13 puzzles whose label or header is not read
  ("DayS", "Day8 '", "lO", "lOS", "s o", a header not in the header font,
  "Day 100" on p81, which is the print's 300 read with a 3 as 1), and a
  picture that holds two boards.
- KIA 65 (+60): the opening trees at chapter heads ("1 Nf3 d5 2 g3 / 2
  b3 – 190").
- Alekhine 53 (+43): the introduction's game, Spassky-Fischer, read as
  variations of a six-move fragment (32); chapter introductions and
  summaries (21).
- Tangborn 8 (+8): "1.Nf3 Nf6 2.g3." under a chapter heading.

Pages: Planning p241 ("t e4 c5 2 ltJo"); Brunthaler p104 (#5, "DayS",
unplaced); KIA p349 ("1 Nf3 d5 2 g3 Nf6 / 2...Bg4 3 Bg2 / 3...c6 ... –
251").

Rule:

- Brunthaler's layout is fixed: days 4k+1 to 4k+4 are on diagram page k+7,
  in the order of the labels read; day n's solution is on page 100 + (n-1)
  mod 61, slot (n-1) div 61. The survey's formulas were one off. Infer a
  missing label from its neighbours; split a picture that holds two boards.
- A stray "t", "l" or "I" before a first move right after a "White:/Black:"
  header is 1. A game's score is one run across its line breaks.
- A run numbered from 2 to 10 starts from the chapter title's moves, or
  from the opening the book states, where it reads legally there. An index
  chapter heading starts a new line from move 1. A chapter-head tree is
  read as separate lines, each indented line branching from the line above
  at its number.
- A header "N: White-Black, event year" in the front matter starts a game.
  A short clean run from move 1 right under a chapter heading is accepted.

Risk: low to moderate; prose summaries mix lines. Whether contents and
chapter-title moves count at all is for the score lane to decide.

### 8. OCR slips of a rank, a file or a capture mark

Owner: decode (`movetext.py` rank_costs, RANK_READ, `_enumerate_parses`).

- Grand Prix:
  - "S" for 8 read as 5 (124, +120): the book's learnt habit prices S at 5,
    and "Rc" may be figurine junk (the bishop's) in a book set in letters.
    115 of these moves sit behind one Rcd8 on p56.
  - the bold "2" set as "l" (94): +41 safe for Be2, up to +94 with a
    diagram as witness for Rc2. The whole count rests on two tokens.
- Brunthaler 70 (+60): the capture mark read with the next letter ("Ib" or
  "m" for xh, "ill"; 41), and destination glyphs (`e\+` for e1+, "fll" and
  "ffi" for f8, "xp" for xf7, "eS" for e5 or e8; 29).
- KIA 56 (+50): "a" for 8, "z" for 2, "1>" for b.
- Planning 112 (+43: the survey's +65 scaled): "1" for the f-file ("17 15!"
  for 17 f5!), "8" for a, "cst?" for c5!?, a lone "0" for the f3 sign, a
  lost file letter.

Pages: Grand Prix p56 ("23...Rcd8!", text "RcdS!", read Bd5); Grand Prix
p100 ("17 Rc2", text "Rcl", read Rc7, 53 behind; "5 Be2!?", text "Bel!?",
fails, 41 behind); KIA p206 ("13...Re8", text ".:tea", read Ra7, 50 behind).

Rule: in a book set in letters, a piece letter followed by a file letter is
that piece with a disambiguation, never junk, and the learnt S-for-5 habit
must not price S-for-8 above a wrong piece. "l" may be 2 at a high cost
where no rank-1 or rank-7 reading is legal, or where a later diagram
contradicts it. "a" for 8 and "z" for 2 only in the rank's place, after a
file letter, where the literal is illegal. In long notation, junk between a
printed from-square and a rank is a capture. Confirm each slip by the next
move's from-square, a check sign or the next moves, and keep it amber
otherwise.

Risk: moderate; "a" is also a file.

### 9. Boards read or tied wrongly

Owner: structure (`assemble.py` diagram_fen, reads_from_diagram,
diagram_overrules, referenced_diagram; `boards.py`).

- Planning about 326 (+200): a board printed after a move line taken as
  the position before it; the side to move set wrongly; a sure later board
  that does not correct a line contradicting it; boards the selection
  leaves out (26 runs, 69 moves); a board missing a piece. Five events the
  survey filed under pictures belong here: p143 15, p157 27, p110 19, p93
  22, p137 15.
- KIA 67 (+65): a line started from a diagram as if it showed the position
  after the White move printed after it.
- Primer 110 (+45): exercise markers read as pieces (p155), a line tied to
  the nearest diagram although the text names "Position 257".
- Brunthaler 9 (+9): the line starts at a run numbered 2 or a prose threat.
  Tangborn 2.

Pages: Planning p214-215 (board p215-1, read at 0.95, shows Qc8 after
39...Bxa7; 40...Qc7 is read Qe7 and 70 moves are lost); KIA p154 (a diagram,
then "38 Rd7?"; the line starts with Black to move, 48); Primer p143 ("Let
us return to Position 257", tied to Diagram 239a, 19).

Rule: a board printed below a move line shows the position after it, the
side to move given by the next printed number ("N ..." is Black). A board
read with high confidence that disagrees with its line restarts the line
from the board. A board the selection drops comes back when a run's
numbering starts from it. A text naming "Position N" or "Diagram N" ties
to that diagram. Exercise markers (X, circled numbers, dots) are no pieces.

Risk: a misread board overruling a right line. Only boards read with high
confidence overrule.

### 10. A reply printed without its number before a run

Owner: place (`assemble.py` bare_move_before, bare_lead).

- Alekhine 398 by the verifier's recount (the survey said 400): 384
  unplaced in 81 runs, and 14 failed or ambiguous. +250-340: 219 of them
  have machine evidence of one missing bare ply and its cascade.
- Tangborn 2: p153 "continued Be7 6. e4", which also corrects 14 green
  moves in a wrong position.
- KIA: 15 of its prose moves are not in the body font; the verifier looked
  at 4 (p47, p177, p219, p305), all bold game moves whose number the text
  layer lost. They are of the same kind.

Pages: Alekhine p98 ("the game might continue with b5 .", 32 violet); p19
("Bf6! Black sets up...g5. 36.Kf2 g5"); p147 ("b6! ...Ba6 is coming. 11.a4
Ba6").

Rule: take as the reply the last word shaped like a move between the
variation's last move and the next numbered run, skipping "..." idea words,
even across comment sentences, a closed bracket, a list label or "is met
with", when the run's number is one ply after the variation's end, the
word is legal there, the run reads cleanly after it, and no threat cue
governs the word. Give the word a box.

Risk: a pawn square named in prose ("the e5 isolani") read as the move
where it happens to be legal and the run reads after it. Commit 528696a on
`audit/c6-place-salvage` takes such a reply where it alone is legal and the
run reads on; measure what it leaves before starting.

### 11. Board pictures not read, and the text in them not taken

Owner: structure (`boards.py`, the diagram selection; `assemble.py`
move_number_label, usable_diagram).

- Planning 120-160 (+130): text inside or under a board that the program
  never marks (19 board images), and moves swallowed as a board's label
  (p129 "23 exf5" read as the label 23, 35; p147 34; p125 31; p124 21).
- Primer 170 (+110): partial boards left out by the selection (107; corners
  on pp. 51-53, halves on p64), and boards without one king left unread
  (63; p140-2, p116-2, p156-1).
- Brunthaler 38 (+27): clean diagrams read badly (p53-1, the white king on
  a dark square read as a queen; p74-4; p30-1), and a black rook read as a
  white queen (p17-3).

Pages: Planning p129; Primer p57 (the answers to the corner diagrams of
pp. 51-53, 40 unplaced); Brunthaler p101 (#185, 17 waiting).

Rule: text inside a board's rectangle that is no coordinate is a caption
and is read; a move number over a board that a move follows is no label.
Keep partial boards and place them by the frame edges drawn, confirmed by
the solution's first move (legal, and mate where the text says mate). Read
a board with one king and let its lines play, amber until a king appears.
Complete a doubtful board from the from-squares that long notation prints.

Risk: a corner placed at the wrong offset; illegal play from a board
without a king.

### 12. Right moves left amber

Owner: decode.

- KIA 118 (+100): amber where the reading is right, and runs dropped for
  one unreadable move.
- Planning 102 (+60): twins with no witness.
- Primer 91 (+40).
- Brunthaler 39 (+13 in the reading; +26 more under cause 1).

Pages: Brunthaler p103 (#248 "1...Qf2-f3+" amber, with 6 right green moves
after it); Primer p345 (18...Rxf6 "gxf6", 23.f3 "6", 25...Rf6 "g{6", all
guessed and right); Planning p131 (30 Re7! amber).

Rule: turn a guess green where the glyph table gives the piece nine times
in ten and a witness picks the move alone: in long notation the next move's
printed from-square, else three printed moves that read literally after it
and after no other candidate.

Risk: as for cause 1: two-move witnesses pass wrong moves (KIA p217 and
p10, 8 Primer units). Cycle 5 made slips amber on purpose. Last in its
lane.

### 13. Boxes and lists that close the game line

Owner: structure (`assemble.py` build_stream, no_start_reason,
exercise_diagram).

- KIA 162 (+150): game moves after a Question, Exercise or Answer box
  start a new line with no start, and the moves an Exercise proposes become
  the game's.
- Alekhine 9 (+9): a numbered list inside an ANSWER.
- Grand Prix 4 (+2): the moves of a WARNING box read as the next main move.

Pages: KIA p238-240 (the Exercise's "18 b4 and Rab1" made the game's move,
and the game's 18...Rh7! to 35 Rf6 Re4 unplaced, 46); KIA p334-335 (after
"Question: Should Black play 13...Rb8 or 13...Bxc3 now?", 65 unplaced);
Alekhine p16 ("1. 10...h6 isn't a developing move ... 11.d5!").

Rule: a Question, Exercise, Answer or WARNING box does not close the game
line. Its moves are hypothetical and never the game's. A bold numbered move
after the box continues the game at its number. A list number followed by
prose is a label, not a move number and not an exercise.

Risk: a box that sets out a real line, which should become a variation.

### 14. Move numbers misread or misprinted

Owner: decode for the reading (`movetext.py` `_scan_number`, after_number,
`_NUM_DOTS_RE`), place for the misprinted numbers.

- Brunthaler 102 (+89): the figurine's junk runs into the number's dots, so
  "1." reads "1.." and the move goes to Black (63); the bold "3." set as
  "1." in rare glyph ids, which restarts the line inside a solution (39,
  with 5 green wrong moves).
- Tangborn 45: a misprinted main number, "37." for 27 (28); a junk number
  "415." that takes the next move as its own (17, of which 15 are read on
  `audit/c6-place-salvage`).

Pages: Brunthaler p157 (#302 "1.Re5xe7+", text "1..c:eSxe7", 15);
Brunthaler p148 (#49 "3.Bg2-f1", text "1.Kg2-£1"); Tangborn p162 ("26.Bh6+
Rxh6 37.Rxh6 Kxh6 28.Qd2+").

Rule: in long notation the side that moves is the side whose piece stands
on the from-square; count only the dots before the junk. Inside one
solution, a number that falls back to 1 after 2 is the expected 3 when its
moves read on from the line. In a typeset book, a run whose number differs
by one digit from the open line's next ply, right after its last move,
continues the line when its moves read there. A word that begins with its
own number and dots leads with that number.

Risk: low; the from-square test is strong.

### 15. Signs and punctuation glued to a move

Owner: decode (`movetext.py` `_strip_suffix`, `_enumerate_parses`).

- Grand Prix 72 (+70): the ellipsis' dot glued to a pawn move and read as
  figurine junk (".ts?!" read Qf5, 34); "o-o-o!" kept as rank 1 (31, the
  whole of p125 from move 24); "O·O", "?1", "2L." (7).
- KIA 129: "!" set as 1, l or I ("C41" for c4!, "exdsl" for exd5!, which
  gets no box). Measured +41 on `audit/c5-kia-guess`, against the survey's
  +125.
- Tangborn 4: calibre's '">' remnants, "O-" at a line's end.
- Alekhine 1: "18.Be2N", the novelty sign, fails; under a score that
  breaks the line at a failed move it costs 118.

Pages: Grand Prix p125; Grand Prix p86 ("15...f5?!" as ".ts?!", 30 lost);
KIA p156 ("6 exd5!" as "exdsl", and the page's 53 moves unplaced).

Rule: strip annotations from a castling-shaped core before the rule that
reads "!" as a rank. In a book set in letters, drop leading dots and
commas. A trailing 1, l or I after a whole square with no legal rank
reading is "!". Strip a trailing "N" after a whole legal move, and
calibre's '">'. Join "O-" with "O" across a line break. "·" separates
castling.

Risk: low; a real move to rank 1 ("Rf1") where the rank-1 reading is legal.

### 16. Solutions and analysis after the result not tied to their exercise or game

Owner: structure for the exercises (`assemble.py` exercise_diagram), place
for the analysis.

- Primer 174 (+107): analysis after the game's result that branches from a
  move of the game (87, +60-75); exercise and solution numbers read as move
  numbers, solutions not linked to their diagram, the side to move taken
  wrongly from an unnumbered diagram (87, +40).

Pages: Primer p308 ("Afterwards Tarrasch voiced the opinion ... 50...a5
51.Kf4 Kf7", 31); Primer p57 ("18. 1.Bb1! ...", which starts at White's
move 18, 11); Primer p361 ("20...Ng4! 21.Bd4 f2+!" after an unnumbered
diagram read with White to move, 24).

Rule: a numbered run after a game's result, whose numbers fall inside the
game, branches from the game at that move. "N. 1." and "N. No! 1..." at the
start of a solution's paragraph is exercise N, tied to diagram N. An
unnumbered diagram after a move shows the other side to move.

Risk: low; the game's numbers anchor the run.

### 17. Threats and plans that can be placed

Owner: place (`assemble.py` is_threat, do_threat, `_THREAT_RE`,
`_BARE_CUE_RE`).

- Planning: of 134 threat moves, 40-50 are legal for the side to move at
  the nearest placed move (the verifier's noisy test; +45).
- Alekhine 31 (+25): the cue fires on a clause that gives a real variation
  ("the normal plan 11...Bg4 doesn't work ... For example, 12.0-0", "evades
  all threats after 22.Nf6+"). `audit/c6-threats-rest` carries this.
- KIA about 20 of 108 (+20): "the plan of 6 h3 Bh5 7 g4".
- Primer 3: p114 "Intending, after 33.dxe5, to continue".

Pages: Planning p26 ("The immediate threat is 13 Bxb7!"); Alekhine p78
("the normal plan 11...Bg4 doesn't work ...", 12 unplaced); KIA p295 ("the
plan of 6 h3 Bh5 7 g4").

Rule: a threat whose first move is legal for the side to move is placed as
a variation. A cue counts only when it governs the move ("Threat:",
"intending", "threatens" right before it), not where "plan" is the subject
of a sentence about an alternative. "Plan of", "aiming" and "doesn't want
to play" give a line when the moves alternate sides with consecutive
numbers.

Risk: genuine threats placed as played moves; Alekhine's 94 threats must
stay unplaced.

### 18. Main moves read as notes because of their font or line

Owner: structure (`assemble.py` build_stream); Tangborn's part needs the
gap path of place.

- Tangborn 38 (+36; 20 read on `audit/c6-place-salvage`): main moves set
  in the body font ("15.h4" on p130, "40...c5 ... 43.Bc6 Be6" on p69), so
  the main line lacks them and fails after them.
- Brunthaler 20 (+18): a text line that holds prose goes to the note
  stream although it begins by continuing the run above.
- Grand Prix 15 (+15): "10 Bxc6!" alone on a bold line gets no token.

Pages: Tangborn p130 ("15.h4" in the body font; 15...Qb6 to 23...Ne8
fail); Brunthaler p108 (#314 "4...Qb4-d2+" in the note stream); Grand Prix
p95 ("10 Bxc6!" with no box; 10...bxc6 to 15 Bd4! red).

Rule: when a main line has a gap of k plies, a note run printed just before
it resumes, starting at the next ply and ending at the ply before, fills
the gap. A text line that starts with a move, right after a run that ended
at the end of the line above, continues that run whichever stream it went
to. A main-line number with one move stays in the stream.

Risk: low; the main line is broken without it.

### 19. Prose read as moves

Owner: decode (`movetext.py` tokenize).

- Planning 95 (+57: the survey's +85 scaled): square names in sentences
  ("f2-f4", "on f2:" and "f2." on p69, after which 86 moves are lost), "41"
  read as g4 (p214), "1950s" read as 1.Nf5 (p202).
- Grand Prix 16 words in runs ("as", "has", "was", "hits f7"); +4, since 8
  of them are words that can never read.
- KIA: the word "as" (p312, p134).

Pages: Planning p69; Planning p214; Grand Prix p93 ("8 Bxc6+ as
8...Nxc6??").

Rule: a square inside a sentence, with no figurine and no number and
followed by "-square", ":" or a full stop, is no main-line move where the
numbering expects another. A word that is no legal move, where the
numbering expects none, ends the run instead of failing it.

Risk: low.

## The moves out of reach

Moves no reader can place in a line: threats and plans after a null move
(the other side's move is skipped), moves named in prose with no number and
no position, the book's misprints, and text the book lost. The last column
counts tokens that are no moves at all.

| book | threats | prose ideas, references | plans with a move skipped | misprints, ambiguous prints | in all | share | no moves |
|---|---|---|---|---|---|---|---|
| Planning | 85-95 | | | up to 66 unaccounted | 190-240 | 3.5-4.4% | about 35 |
| KIA | about 88 | about 240, and 86 single references | about 37 | 21 roots (survey) | about 450 | 4.6% | about 10 |
| Primer | 131 | about 120 for good | about 48, and 41 positions in prose | 8 | 250-350 | 2.0-2.8% | 2 |
| Brunthaler | 25 | 8 | | 8 | 41 | 1.5% | about 31 |
| Grand Prix | 55 | 58 | | 6 | 119 | 1.2% | 22 |
| Alekhine | 94 | 340 | | 5 | 439 | 2.9% | 6 |
| Tangborn | 79 | 55 | 41 | 12, and 3 lost | 190 | 2.3% | 76 |
| **All** | about 560 | about 900 | about 170 | about 125 | about 1,700-1,850 | about 2.8% | about 180 |

- Planning: the total is the verifier's (5,180-5,230 of 5,420 reachable);
  it holds the threats, the 66 unaccounted moves if they are misprints, and
  post-game hypotheticals such as p16's "23 Qg5+ or 23 Qh4+".
- KIA: the verifier's 450 (the survey's labels gave 568). The survey's 21
  roots partly overlap its threats.
- Primer: 175 prose moves are counted; about 3 in 10 are legal one-move
  variations from the position, so about 120 are out of reach for good.
  The 8 misprints are p185's dxe4 (3) and 5 moves on pictures that are no
  position (p16-2, p33-2).
- Tangborn: the verifier moved 87 moves of lost text into reach (cause 3);
  3 on pp. 93-94 stay. Prose holds 48 ideas and 7 schemes and forward
  mentions.
- Alekhine: 2 misprints, 2 ambiguous prints, 1 move in descriptive
  notation.

So the 85% target is fair for every book: what is out of reach is under 5%
of each book's moves. A target above about 95% is not, while the score
counts these moves.

One choice is the owner's: threats could be shown as variations after a
null move. The Primer's verifier played 4 of 4 sampled threats legally that
way, and about 100 of the Primer's 131 could be read so; most threats in
the other books skip one move of the other side too. That would bring up to
about 560 moves into reach.

## The score's faults

1. **A failed move does not break its line.** `path_ok` checks only nodes
   with a san; a failed node has none, so the moves after it count read
   with the program's own fill.
   - Alekhine: 210 after failed moves and 6 after an ambiguous one; 117 on
     pp. 79-80 after "18.Be2N". By the score's own definition the rate is
     92.3%.
   - Tangborn: 480 green moves below a node that is not ok; 74 of them
     stand in a wrong position (p121-122 38, p153 14, p46 13, p48 5, p45 2,
     p71 1, p98 1).
   - KIA: 342 behind 18 failed moves (p157 10 behind 9.Bh3, filled for 9
     Bg2!; p177 43 behind 78.Kh3, filled for 78 Kxh5).
   - Primer: 279; of 6 fills sampled, 5 are the printed move (p365's
     33.Kg3 was filled Rf1).
   - Brunthaler 42, 7 of them wrong (p126 #149). Grand Prix: the moves
     after 13 failed tokens whose fill is not the print (pp. 38, 55, 92, 93,
     136). Planning: 258 read moves in 27 lines behind a failed move (p100:
     35...Rab7 read Rb1).
   - `audit/c6-path-check` replays through failed moves and counts such
     moves as misplaced.
2. **A pawn's print agrees with a piece move** whenever the print begins
   with no piece letter. Grand Prix 12 green and counted read (p9 dxe6 read
   Qxe6+, p49 35...f4 read Nf4, p93 dxc3 read Nxc3, p136 d3 read Qd3, p169
   d4 read Nxd4, the note label "b2)" on p35 read Bb2). KIA 4 (p26 d6 for
   Nd6, p95, p224, p243).
3. **The check sign, the capture mark and a disambiguation are not
   checked.** Primer: 24 green moves counted read carry a check sign they
   do not give (p113 33...bxa2+ read Rxa2, p91 2.Bxe5+). Alekhine: 8
   checks, 4 captures, 1 pawn's file and 2 disambiguations, all in
   misplaced or failed lines (p10 "Rc3+!" read Rxc3, p26 "9.fxe5??" read
   dxe5, p61 "N6e7" read Ne7, p66 "Rae8" read Re8). Brunthaler p109: 2.Qe4
   placed under 1...fxe6, where it gives no check.
4. **The score compares with the text layer, not the print.** Where the
   text layer is wrong, the score passes a wrong move and refuses a right
   one. Primer p306 ("tiJf3t", printed Nf5+, shown Nf3 green) and p273, so
   the Primer's 37 wrong is too low. Planning p66 ("N" for the bishop) and
   p221 ("b4" printed h4). Tangborn p45 (the junk "Life2" green as 26...Ne2).
5. **Green moves in a wrong position agree square for square.** Alekhine
   about 160 (20 runs after a missed reply hold 88: p134 17, p26 14, p44
   11, p47 8, p66 8, p135 7). Tangborn 74 (item 1). Grand Prix p55 "15 a4
   Bg4", p93 "9 Ne5", p96 4, p37. Planning p36 "c6" read as 32...c6 of the
   game before, p223 43. KIA p177 43, p157 10.
6. **Right moves counted unread or wrong.** Cause 1, about 980 moves. Of
   the moves counted wrong, KIA's are right in 5 of 8 (p34, p84, p117, p224,
   p313), Brunthaler's in 5 of 8 (p107 Kf1, p108 Qxb2+, p120 Qd3+, p139
   Kf5, p151 Kxh8), Grand Prix's in 1 of 2 (p170 "ts"). A misprint read
   right counts against the program: Primer p185 (prints the illegal dxe4,
   dxc4 read), Tangborn p58 ("Nbd4"; the fill Ndb4 is right but counted
   failed). "O·O" is not taken as castling (Grand Prix p12).
7. **Tokens that are no moves are counted.**
   - Planning: 12 index names on p246, the prose squares on p69, the words
     "A" (p22, p152, p182), "I" (p218) and "Black's" (p164), "41" (p214),
     "1950s" (p202), "1940s" (p241).
   - Grand Prix: 18 unread (player names on p20, p98, p106, p162; "lines";
     "½-½" on p62; "WARNING:" on p112; "has" p89, "was" p136, "as" pp. 93
     and 144, "hits f7" p138, "ideas" pp. 64 and 151) and 4 counted read
     (p80 "as" read a5, "mates" on p80 and p166, p35 "b2)").
   - Alekhine: 6 list items ("1. The e5 isolani" on p19, p65, p82, p135),
     "P-K4" on p5.
   - Tangborn: 76 tokens of calibre's junk, 45 unread and 31 green (pp. 28,
     53 and 58 repeat p133's line; the header junk on p114; p121).
   - Brunthaler about 31: the promotion's queen glyph read as a move (p119,
     p137, p150), "/h1" (p121), "e.g." (p124), "yes" (p123), about 25
     halves of cut moves.
   - KIA about 10 ("2600-player" p44, "as" p312, numbers on p115 and p124).
     Primer: "Best" (p306), "-which" (p342).
8. **Moves no reader can place are in the denominator**: about 1,700-1,850
   (the table above). The score counts only those the tokenizer happens to
   box (in the Primer, 19 of 20 move-like words sampled have no box), so
   the measure depends on the tokenizer.
9. **Printed moves with no box are never counted.** Brunthaler: at least
   134 of them. Grand Prix: at least 22 (p8 "3 e5?!", p37 "10 Na3", p95
   "10 Bxc6!", p150, p153). Primer: at least 97 in 29 rows that are
   pictures (p64, p107, eight rows on p125, game moves 8-14 on p371), and 11
   glued "1." forms. Alekhine: at least 56 replies without a number (p98
   b5, p29 Bxf2+!, p34 Nxb4!). Planning: 57 bitmaps and 7 captions. KIA: 81
   move-like words after a number (a heuristic that includes prose).
   Tangborn: 4 (p153 Be7, p46 "hand.1.d4", p142 "hg fg"). Each fix that
   boxes them raises the denominator.

## The fixers of cycle 7

**First, before any fixer:** merge what cycle 6's review approves, read the
eight books on that head, run `score.py` and `why.py`, and measure again
the causes that cycle 6 touches (2, 3, 5, 10, 14, 17, 18). A cause that
cycle 6 closes leaves the list; one it shrinks keeps its new count.

Four lanes, each with code that no other lane edits. Lanes place and
structure both work in `assemble.py`, on different functions; a fix that
needs another lane's function goes to that lane.

| lane | the code it owns | families, in order |
|---|---|---|
| S, score | `tools/audit/score.py`, `why.py`, `compare.py` | S1 a failed or ambiguous move breaks its line (with `audit/c6-path-check`); S2 a pawn's print, a check sign, a capture mark and a disambiguation must agree; S3 cause 1, by a table of each book's slips and witnesses; S4 tokens that are no moves leave the count (index pages, words, list items, junk, halves of cut moves); S5 a second rate without the moves out of reach, for the owner to choose |
| D, decode | `chessbook/movetext.py` (tokenize, `_pieces`, `_glue_cut`, `_scan_number`, after_number, split_rank, split_from_rank, `_strip_suffix`, `_enumerate_parses`, rank_costs, `C_CHECK_FALSE`), `chessbook/figshapes.py` | causes 5, 14 (the reading), 15, 8, 19, 6; then 12; Planning's bitmaps (cause 3) last |
| P, place | `chessbook/assemble.py`: candidates, place, why_not, other_reading, bare_move_before, bare_lead, is_threat, do_threat, `_THREAT_RE`, `_BARE_CUE_RE`, fill_gap, add_waiting | causes 2, 10 (what cycle 6 leaves), 3 (the gap search), 16 (the analysis after the result), 14 (the misprinted numbers), 17 |
| B, structure | `chessbook/boards.py`; `chessbook/assemble.py`: build_stream, move_number_label, exercise_diagram, usable_diagram, diagram_across, last_diagram, referenced_diagram, no_start_reason, start_line, from_diagram, reads_from_diagram, firm_header, choose_start, diagram_fen, diagram_resync, diagram_reads_better, diagram_cut, diagram_between, start_from_initial, initial_accept, side_fragment, diagram_overrules | causes 9, 4, 13, 7, 11, 16 (the exercises), 18 |

The order:

1. **Lane S alone, one round.** Every reader fix is judged by the score,
   so the score goes first. Each change is measured on fe861637a9ec and on
   cycle 6's head, and 20 changed moves per book are checked on the page.
   S3 changes the measure, not the reading, and is reported apart. S1, S2
   and S4 lower the rates (Alekhine to about 92.3%, Tangborn about 92.3%,
   Grand Prix 89.1%, Brunthaler 77.6%); S3 raises them (Primer about
   +476, Planning +258, KIA +205).
2. **Lanes D, P and B together**, in the order above. Within each lane the
   order puts first what the books furthest below 85% need: Planning
   (structure: 9, 4, 11), KIA (place: 2; structure: 13, 4), Brunthaler
   (decode: 5, 14; structure: 7), the Primer (structure: 11, 16; place:
   3).
3. P's gap search reads diagrams as they are tied. Measure it again after
   B's cause 9 merges, since that changes the ties.

Each fix keeps the gate of `docs/audit-plan.md`: a test that fails before
it, all eight books read, `compare.py` and `score.py` against the lane's
base, no book lower without its losses shown wrong on the page, and silent
errors (the score's wrong, and the misplaced count of S1) not up.

## Aims for cycle 7

If the named causes land at their estimates:

| book | how | aim |
|---|---|---|
| Brunthaler | from 2,132: causes 5 (+110), 7 (+60), 14 (+89) | about 2,390, 87% |
| Primer | from 10,443 with S3: the analysis after the result in cause 16 (+67), causes 11 (+110) and 3 (+80) | about 10,700, 85.6% |
| KIA | from 7,144: S3 (+205), cause 2 (+390), cause 13 (+150) | about 7,890, 80% |
| Planning | from 2,708: S3 (+258), cause 9 (+200), cause 4 (+250) | about 3,416, 63% |

The reading parts of these aims add about 1,500 moves. Over all books, 85%
needs 1,506 more than today on today's measure; S1 and S2 take some of the
score back (at least 389 in Alekhine, Tangborn, Grand Prix and
Brunthaler, unmeasured in KIA, the Primer and Planning), and S3 gives
about 980. Planning stays the book furthest from 85%, and needs the
pictures (cause 3) and most of its other causes in the cycles after.

## Critic's notes

A completeness check of this plan against the cached reading of
fe861637a9ec: `why.py` on all seven books with every label listed (the
tool prints only the top 14), each unread move traced to its first bad move
or run, `audit/c6-path-check` (be5e113) scored on the same readings, and the
lane table checked against `chessbook/`. Pages looked at: Primer p150 and
p306, Alekhine p13, KIA p274 and p347, Grand Prix p172 (the listing). The
scripts are under `/tmp/survey-critic/` on the audit machine.

### 1. S1 moves the target, by more than the plan says

- Scored by `audit/c6-path-check` (be5e113), the same readings give all
  books 81.5% (52,079 of 63,899; 74 wrong, 1,114 misplaced), 730 read
  fewer: Grand Prix 88.9% (8,667, -79), Planning 48.0% (2,607, -101),
  Alekhine 92.4% (14,076, -202), KIA 71.1% (6,979, -165), Primer 79.3%
  (9,908, -59), Brunthaler 77.8% (2,139, -8), Tangborn 91.3% (7,551, -116).
  KIA, the Primer and Planning, "unmeasured" in the aims, are measured
  here. Tangborn and Grand Prix fall below the careful counts of the first
  table (92.3%, 89.1%).
- On that measure 85% needs 2,236 more read moves, not 1,506.
- S1 says "a failed or ambiguous move breaks its line"; the branch it names
  replays through a failed move and takes the moves after it only where the
  print shows another move. The two differ by much. Moves counted read
  today with a failed move on their path: Alekhine 210, Tangborn 267, Grand
  Prix 142, Brunthaler 42, KIA 342, Primer 280, Planning 258 (1,541); with
  only an ambiguous move on their path, 248 more (KIA 139, Primer 44,
  Planning 37, Tangborn 15, Grand Prix 7, Alekhine 6). Taken literally, S1
  removes up to 1,789 read moves and 85% needs up to 3,295 more. The careful
  counts of the first table mix the two: Alekhine's 92.3% takes away all
  210, Tangborn's and Brunthaler's only the moves seen wrong on the page,
  and KIA's, the Primer's and Planning's none.
- The branch's 202 for Alekhine are not the plan's 210. Its `why.py` gives
  55 "after a doubtful move whose print shows another move", 142 hung from a
  wrong parent (78 inside brackets that close before them, 64 from a move
  the print does not put before them) and 5 captures the print does not
  show. So the branch also takes score fault 5 (green moves in a wrong
  position), which no S family names.
- Before lane S starts: choose break or replay, write it into S1, add fault 5
  to a family, and restate the first table, the aims and "needs 1,506" on
  the chosen measure.

### 2. Code that no lane owns

The lanes split `assemble.py` by function, but the functions where the
rules of several causes would go are in neither list:

| function | what it does | causes whose rule needs it |
|---|---|---|
| on_main | a main-font run: goes on past a held diagram, renumbers a misnumbered run (misnumbered, `_renumbered`), resumes a suspended line | 4, 13, 14 (the misprinted numbers), 18 |
| do_note, attach_note | place a note run, or say why it has no place | 2 |
| extend | appends a run to the main line, with the reply printed without its number between the run's moves | 10 |
| bare_tail, bare_parent | the numberless move that ends a variation; the bracket depth at it | 10, and 2's bracket rule |
| suspend, resumable | a heading interrupts the line; a run continues an earlier line | 4, 13 |
| chapter_steps | the chapter's loop (9 of its lines handle headings) | 13 |
| word_classes | main line or notes for each word, by its font | 18 |
| add_decoded | the nodes of a decoded move | 2 ("never take a twin to fit a parent") |

Both P and B will need on_main and chapter_steps. Files no lane owns, all
in the code digest: `pdftext.py` (word gaps, font roles, pictures: cause 5's
wide spaces in Brunthaler, 18, and 3's bitmaps; `audit/c6-planning-letters`,
which S3 follows for ClearScan, edits its `square_glyphs` and adds
`letterglyphs.py`), `selection.py` (the default selection, which leaves out
the picture kinds in `EXCLUDED_KINDS`, "partial" among them: cause 11's
partial boards, 107 Primer moves, and cause 9's boards the selection leaves
out, 26 Planning runs), `figurines.py`, `textdiagram.py`.

Causes across two lanes with no split stated:

- 18 is B's, but "Tangborn's part needs the gap path of place" (fill_gap is
  P's).
- 4 is B's, but its rule "a one-ply gap before a diagram that reads is filled
  as a doubtful move" is fill_gap, P's.
- 10 and 17 are P's, but "give the word a box" is the tokenizer, in D's file.
  Cycle 6 shows the pattern: `audit/c6-place-salvage` edits movetext's
  `_pieces`, `_glue_cut` and `_decode`, and `audit/c6-threats-rest` edits
  `_decode` and `_BANG_RE`.
- 12 (D) and S3 apply one witness to the same amber moves. A guess D turns
  green whose print S3's table refuses becomes "green wrong" and raises the
  silent errors, so cause 12 should use S3's table, not a copy of it.

### 3. Counts that do not add up

- Cause 4, Planning: the count is 527, but its six parts (217, 127, 105, 69,
  67, 7) sum to 592. The verifier's script
  (`/tmp/survey-planning/sceptic/lnr.py`), run again, prints these six and
  180 more after a picture, so 592 is the recount without pictures and 527
  the survey's older figure.
- Causes 4 and 7 in Planning: on the four pages cause 7 names, the recount
  behind cause 4 holds 56 moves (p241 23, p198 17, p36 9, p22 7). If they
  are the moves cause 7 means, Planning's 78-80% counts them twice (+250,
  +80).
- `why.py`'s label "the program could not read its move" (on the two pages
  looked at: no reading of the run's first move is legal where its number
  puts it): Primer 242 moves in
  101 runs, Brunthaler 153 in 66, Planning 252 in 94, KIA 409 in 140, Grand
  Prix 32, Alekhine 6. The plan places Planning's (177 of 252 behind a wrong
  position) and leaves KIA's out with no lane; the Primer's 242 are in no
  cause. The label reads like a decode fault, but on the page it need not
  be one. Primer p150 (16 moves) prints "If the white king moves along the
  g- and h-files ... For example: 2.Kg4 Ke4 3.Kh4 Kd4 4.Kh5 Kd5 ..." after
  Diagram 253, skipping White's first move and Black's reply; the same
  glyph "'tt>" reads K on that page (L225's 2.Kf4). Played out with
  python-chess, the run reads after 1.Kg3 or 1.a5, each with 1...Kd5 or
  1...Kd4: Black's replies transpose, White's two moves do not, so cause 3's
  gap search as written leaves it, and only the prose picks 1.Kg3. It is a
  plan with moves skipped, out of reach, not a misread glyph. On p306 the
  run "39.Kb5 Kd7 40.c4
  Kc8 41.Kc6 Kd8 42.c5 dxc5 43.Kxc5 Kd7" is violet while "i>d3" on the same
  page reads 30.Kd3: the glyph is read, the place is not. The Primer's 242
  need sorting into the causes before its aim of 85.6% is relied on, and
  KIA's 409 (+125) need a lane.

### 4. Out of reach that a page contradicts

- The Primer's count keeps in reach the prose moves that are legal one-move
  variations from the position (about 3 in 10). Alekhine's 340, Tangborn's 55
  and Grand Prix's 58 prose moves are counted out of reach whole. A rough
  test, each word parsed at the last move placed before it on its page: of
  Alekhine's 330 unplaced words with no move number, 105 are legal for the
  side to move there, 124 only for the other side, 80 for neither, and 21
  have no placed move before them on the page; Tangborn 14 of 48 legal for
  the side to move, Grand Prix 17 of 47. The test is crude: the last move
  placed on the page is not always the position the prose means.
- On the page, Alekhine p13: after 5.Nxe5 the ANSWER prints "1. Black may
  play ...g6, ...Bg7 and then later undermine the e5-knight with ...c5. 2.
  Black may play ...Nd7, intending ...Nxe5". ...g6 and ...Nd7 are legal
  one-move variations after 5.Nxe5, in reach by the Primer's rule; ...Bg7 and
  ...c5 skip White's moves, ...Nxe5 is a threat. That is one page, 2 of its 4
  numberless words, so how far Alekhine's 340 is too high is not measured;
  its ceiling (97.1%) is low by the same amount. One rule for all books.
- KIA's prose could not be tested this way (its junk does not parse); its
  240 prose moves are unchecked here.

### 5. Labels in no cause

Counted by `why.py`, named by no cause:

- KIA: "the unnumbered diagram ... shows the position after ..., and the text
  lacks the moves between", 89 moves. Cause 15 names p156's 53; the other 36
  (p274 13, p37 6, p38 6, p200 5, p66 2, p248 2, p213 1, p238 1) are in no
  cause. On p274 the game's own bold moves "10 e4 b5 11 Qe1 Ne8 12 h3" are
  violet, their run tied to the board on p272 "after 9.a3". A guess, not
  checked on p272: cause 9's KIA kind, a board taken one ply off.
- Brunthaler p118: 6 moves from a diagram the selection leaves out. Primer
  p199: 6 moves after a diagram whose move the text lacks.
- Threats: the out-of-reach table counts more threats than `why.py`'s threat
  label in Tangborn (79 against 48), Grand Prix (55 against 34) and
  Brunthaler (25 against 13), and in Alekhine 94 out of reach plus 31
  placeable under cause 17, against 103. The rest carry other reasons, so
  cause 17's rule, which works through is_threat, does not reach them as it
  stands.
