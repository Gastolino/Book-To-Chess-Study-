# The second reader

A vision model reads each page of a scanned book from its picture, beside the
program's own reader of the text layer. This note records how it is built in,
what it measured on the audit books, and the build it calls for next.

## What is built

- `chessbook/vision.py` renders a page at the largest size the model takes
  whole, asks the model for the page's runs of moves (each with its role: the
  game, a variation, a threat, a plan, a passing mention), the move each run
  branches from, and each diagram's position, and keeps the answer.
- The answers of the audit books are kept on the branch `vision` of the
  owner's private books repository (`tools/audit/vision_store.sh`), never in
  this public repository: they transcribe the books. A page is asked once.
- `tools/audit/vision_read.py` reads a book; `vision_compare.py` lines the
  model's moves up with the printed tokens the score counts;
  `vision_join.py` places runs the reader left in no line by the model's
  numbered moves, as "connect" corrections, and reads the book again.
- The reader (`chessbook/assemble.py`, `movetext.py`) aligns the model's moves
  with the printed tokens of each page. Where the text leaves a token unread,
  the decoder reads it as the model's move when the printed square agrees and
  the piece is the one the book's figurine junk names (the glyph model, or a
  table learnt from the model's moves over the whole book, `seen_table`), and
  the move is legal in its line. A green move where the model read another
  legal move there turns amber.
- The app: the library's server (`server/app.js`) sends one page's request
  to the model with the key kept as the Cloudflare secret
  `ANTHROPIC_API_KEY`, and keeps a book's answers as one file. The app asks
  only for a scanned book of the Cloudflare library, only when the server
  holds the key, and only for the pages it holds no answer for. The GitHub
  Pages copy, and a library without the key, read as before.

## What it measured

The model read Planning, KIA, the Primer and Brunthaler (1,168 pages) for
$3.72. On Planning it gave a move for 2,535 of the 2,876
tokens the program does not read; every sampled fill was right on the page,
and 6 of 12 sampled disagreements were the program's errors.

The reader gains far less than that. With the second reader built in as
above (code 5b4a81db2230 against main's bce75e50360d), the eight books read
83.4% (53,336 of 63,947, 66 wrong) against 83.3% (53,260, 67 wrong): KIA
+72, Planning +5, the Primer -1, the rest unchanged. Of the Primer's four new
amber moves, two are the program's errors that the score counted as read
(p288 prints 1...Qb7, read Qf6+; p293 prints 4...Ra5, read Ra8), and two are
the alignment's swaps of two moves to one square (p80 39...Rxb7 and
39...Bxb7; p174 1...Rxd6 and 1...cxd6). A move turns amber only where the
model's move is legal there and the print does not name the text's piece: a
first rule without those two checks turned 207 right moves amber.
Joining Planning's unplaced runs by the model's moves (`vision_join.py`)
raises Planning from 49.7% to 52.1%; it runs in the audit only.

The reason lies in the reader's design, not in the model:

- 848 of Planning's unread tokens belong to runs the reader never places.
  The decoder tries such a run from candidate positions; where the run's first
  token is junk it cannot read, no position works, and a fill never comes into
  play. Joining by the model's numbers places 177 of them; about 200 more have
  no parent in any line, because the move before them is itself unread.
- About 280 runs are threats, plans and passing mentions, which the reader
  does not play as lines.
- A fill steers the decoder's later choices in its line: on Planning p90 a
  right fill (21.Nxb5) changed the moves chosen further on, and the book read
  27 moves fewer. Such fills (`FILL_SOLE`) are off.

## The model's lines, first step (`chessbook/vision_lines.py`)

After the text reader has done, the runs it left unplaced that the model read
are placed by the model's moves, with the print as witness: a move is green
only where the print bears it out (its square, a capture where it prints
one, a pawn capture's file, and the piece its junk names or the one legal
move to the square), and the run stops where the print denies a move. The
parent is a move with the number and side before the run's first move, from
which the print bears out the most of the run's moves; it must be printed at
most two pages before the run, in the line in hand there (the last line
started before it, or one whose moves go on past it), on the main line for
the game's own moves, and the very move the model names as the run's parent
where it names one. Each rule came from a run placed wrong and checked on
the page: Planning p206 and p191 (another game far back), Primer p164
(another exercise), Planning p170 (a note's move for the game's), Primer
p201 (the nearest move for the one the model named, which the text left
unread).

With these rules the eight books read 83.5% (53,394, 66 wrong) against
83.3% (53,260, 67 wrong) on main, no book lower. Most runs still find no
parent the rules allow (Planning 394): their parent is itself a move the
text did not read, most often of a game whose line the text never started.
The step does not run in the app's replay of a corrected chapter yet.

## The build it calls for: the model's lines, the text as witness

The text-first reader can use the model only where its own reading nearly
works. The next build turns the order round for a scanned book:

1. The model's runs are the lines' moves: numbered SAN, with the move each
   run branches from. They are played from the game's moves and the diagrams
   the reader already places, with legality deciding every move.
2. Each move is shown green only where the printed token agrees (its square,
   and its piece where the junk names one); amber where the print disagrees or
   says nothing; red where the move is illegal.
3. Threats and plans become lines after a null move, so that the reader
   shows them; the owner decides whether they are to be counted.
4. The score stays the text's: it never reads the model's answers.

That is a change to the reader's structure (`assemble.py`'s placement and
line building), to be built and reviewed as cycle 7's first lane, with the
model's answers already kept for the four scanned books.
