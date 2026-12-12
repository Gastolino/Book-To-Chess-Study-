# Design guide

Every HTML page this project produces (the reader, the contents and selection
page, and the stage reports) follows this guide. The owner of the project set
the direction: a simple, minimal interface in a modern style, with elegant
use of type, fine lines as dividers, and a clear distinction between text and
chess notation. The app's start page, the library, follows a look of its own
that the owner chose later; "The library page" below sets it, and the rest of
the guide holds there wherever that section says nothing.

## Type

- **DM Sans** sets all interface text and all of the book's prose (notes,
  comments, headings, explanations). Use the variable font at weights 400 and
  500 only. Headings differ from body text by size and weight 500, never by
  bold 700.
- **Geist Mono** sets all chess notation: moves, move numbers, FENs, square
  names in running text. Main-line moves use Geist Mono 500; variation moves
  use Geist Mono 400 in the secondary text colour. (DM Mono was the first
  choice, but its lowercase f descends below the line, so "Nf3" reads as
  "Nƒ3".)
- The fonts live in `chessbook/assets/fonts/` with their SIL Open Font
  Licence files and are embedded in each page as base64 `@font-face` rules,
  so pages work offline. Declare system fallbacks after them.
- Sentence case everywhere. No all-caps text, no small caps, and no added
  letter spacing. Headings may tighten slightly (`letter-spacing: -0.01em`).
- A restrained scale: 15px body, 13px secondary text, 17px, 20px and 26px
  for headings. Line height 1.5 for prose and 1.7 for move lists.
- Use tabular figures for numbers that align in columns.

## Lines, space and surfaces

- Separate regions with 1px hairlines in the line colour. Use whitespace,
  not boxes, to group things.
- No cards, no shadows, no gradients, no rounded "pill" shapes, no badges
  with filled backgrounds. Corners are square or at most 2px.
- Buttons are plain text or a single-line icon with no background; hover
  shows an underline or a change of colour, and keyboard focus shows a 1px
  outline.
- Status (decoded, chosen between readings, failed, waiting) appears as a
  thin coloured outline or a small coloured dot beside the item, with the
  meaning written out in words once on the page. Colour never carries the
  meaning alone.
- The reader shows the book in two ways. By default the page picture is the
  book alone: the boxes over it draw nothing, and the current move is
  underlined 2px in the warm yellow at the foot of its box. Reading mode,
  turned on by the Show reading icon (two filled squares of one size, the
  second up and to the right of the first, overlapping by a quarter, with the
  square they share cut out), outlines each scanned item by its status, gives
  the current move the accent outline, and shows the tools that correct the
  reading (the pencil, Read a section, Review); outside reading mode those
  tools are hidden.
- While Hide next moves is on, a plain box in the paper colour with a 1px
  dotted outline covers each printed move the reader has not reached. It is
  the one filled shape over the page, and it carries no text.
- Puzzle mode (the Puzzles icon, a piece of a jigsaw puzzle) covers the moves
  of a puzzle's solution with the same box until the reader checks an answer
  to that puzzle. A solution in words (a sentence of the page) is covered
  the same way. The status of an answer (matches, partly matches, side line, differs, noted,
  not tried) is a small ring in the ok, doubt or fail colour beside its word,
  and never a fill.

## Colour

Define every colour as a custom property on `:root`, redefine them under
`@media (prefers-color-scheme: dark)` guarded by
`:root:not([data-theme="light"])`, and again under `:root[data-theme="dark"]`.
Give `body` an explicit background.

| Token | Light | Dark | Use |
|---|---|---|---|
| `--bg` | `#fbfbfa` | `#141414` | page background |
| `--fg` | `#1b1b1b` | `#e8e8e6` | text |
| `--muted` | `#6f6f6c` | `#9a9a96` | secondary text, variations |
| `--line` | `#e3e3e0` | `#2c2c2b` | hairlines |
| `--accent` | `#2f55c8` | `#8aa6ff` | current move, links, focus |
| `--ok` | `#3d8a5a` | `#6fbf8c` | decoded |
| `--doubt` | `#b8860b` | `#d9ab3c` | chosen between readings |
| `--fail` | `#b4413a` | `#e0756d` | failed |
| `--board-light` | `#ecebe6` | `#b9b8b2` | light squares |
| `--board-dark` | `#bdbab2` | `#8f8d87` | dark squares |
| `--bookmark` | `#f2b705` | `#f2b705` | the bookmark icon when set, the ribbon, and the current move on the page outside reading mode |
| `--page` | `#fff` | `#d6d6d6` | the paper of the page picture (dimmed in dark mode as the picture is), for the cover of a hidden move |

The warm yellow marks the bookmark (the icon when set and the ribbon) and the
current move on the page outside reading mode, and nothing else. It keeps the
same value in dark mode, since it is meant to stand out from everything else
on the page.

In dark mode, pictures of the book (page images, thumbnails, diagram crops)
are dimmed slightly and never inverted.

## The board

Flat squares in the two board colours (kept light enough in dark mode that
black pieces stay visible), a 1px outline in the line colour,
coordinates in DM Sans at 10px in the secondary colour, and the piece
drawings from python-chess. No shadows or textures.
The eval bar of the analysis stands along the board's side as a strip in
the two board colours with a 1px outline in the line colour, White's share
from the bottom, and its figure in Geist Mono at 10px at its foot; the
engine's lines are rows of notation, the suggested move at weight 500.

## The sign of work

A revolving book, after the drawing the reader chose: six flat pages about
the spine. Across the top, a page cut on the diagonal (a right triangle) left
of the spine and a quarter disc right of it; across the middle, a wide band
of two pages that the spine parts, the left one hollowed by a quarter circle
and the right one cut on the diagonal; under them, a page each side of the
spine, the left one bounded by two quarter circles, the right one a
parallelogram. Each page's face is a chequer (squares a third of the quarter
disc's radius, on one grid for the whole book); thin gaps in the page
background part the pages. On the light page the chequer is the darker
board colour and the secondary text colour, so that the pages stand out
from the white; in the dark scheme it is the two board colours
(`chessbook/style.py`, `book_svg`, `--book-light` and `--book-dark`). While
the app works, the pages turn in one after the other, 0.2 s apart and in
their order clockwise round the spine: each swings in a quarter turn
clockwise about the middle of the spine as it fades in, rests, then swings on
another quarter turn clockwise as it fades out, so that the book swirls
(a transform and the opacity only, 2.4 s a round). With reduced motion it
stands still, whole, and while it is hidden its pages rest. On the start page it stands 80 px wide, with room for
a turning page above a 2px bar in the accent colour on a hairline track (the
part done, where the app knows it, else a sliding segment), with the words
of the work under it in the secondary colour; in the reader it stands 24 px
wide in the top bar, just left of Library, over the same line along the
bar's foot, and takes its room whether it shows or not. Still, on the page
background, it is the app's icon.

## Layout

In the app, a top bar of one line stands over the reader: the book's name on
the left in the secondary colour, cut short with an ellipsis, then the small
book and Library in the right-hand corner, over a hairline. Notes and the way
back from the contents take a line under it only when they are there, and the
reader's own bar under it names the chapter alone. On narrow screens the top
bar slides away while the page scrolls down and comes back at the page's top.

The book page sits on the left and the board panel on the right, divided by a
hairline. The panel holds, from top to bottom: the board, the line's title,
the move list, and the comment on the current move, each separated by a
hairline. On narrow screens the board and its controls follow the page
picture and stay at the foot of the window, just above the bar of the current
move, while the page scrolls by; at the end of the page picture they scroll up
with the line's title and the move list, and the page's foot (the lines on
the page, the chapters) comes last. Pages must work at
390px width with a 16px side margin and no horizontal scroll.

## Turning the page

A swipe across the page moves it with the finger; let go past a quarter of
its width (or flicked), it slides out the way it was swiped while the next
page slides in from the other edge, the two as one strip with a 24 px gap,
in about 300 ms on an easing curve, and below that it springs back. The page
arrows and Page Up and Page Down turn with the same slide. Only transforms
move. A page whose picture has not come slides in as its light sheet, and
the picture fades in over it. On an enlarged page the reading goes on at the
next page's top left after a turn forward and at the previous page's bottom
right after a turn back, above the board and the bar at the foot of the
window. With reduced motion nothing slides or fades: the page changes at
once.

## The library page

The owner asked for the look of a picture of a phone page for the library (the
app's start page, `tools/build_web.py` and `web/library.js`): a small bold
wordmark over a hairline, a large serif heading, then a stack of blocks of
colour, one for each item, with two corners cut on the diagonal, a line icon
and a serif title at the top, empty colour below, and an arrow in the bottom
right corner. On this page alone, and in place of the rules above that forbid
them, there are filled blocks, a serif, a wordmark in capitals and weights
other than 400 and 500. The reader in its frame keeps the rest of the guide.

- **The head.** The wordmark "Chess Books" with the small still book before
  it, in DM Sans 15px at weight 800, in capitals with 0.04em of letter
  spacing, over a 1px hairline in the secondary text colour. Under it the
  heading "Your library" in Source Serif 4 at weight 400, 46px on a phone and
  64px from 720px wide.
- **Source Serif 4** (variable in weight and optical size, so that large
  sizes take its display cut) sets the heading, the books' titles and "Add a
  book". It is embedded in the start page only (`style.library_css()`), with
  its licence in `chessbook/assets/fonts/`; the reader's pages do not carry it.
- **The blocks.** Each book is a block the width of the page on a phone, in two
  columns from 720px wide, 10px apart (16px in two columns). The colours go in
  turn: terracotta orange, sage green, warm stone and a mid blue; the blue is
  lighter than the picture's (`#4b61ad`, 3.0:1 with the text) in the same hue
  and saturation (HSL 227°, 40%), so that the text on it keeps 4.5:1.
  In the dark scheme the blocks are four greys in the same order, under the
  light text colour, stone the lightest, then orange, sage and blue, each at
  least 1.2:1 from the next so that two neighbours read as two blocks.

  | Token | Light | Dark |
  |---|---|---|
  | `--block-1` | `#df6c40` orange | `#515150` |
  | `--block-2` | `#8a8c74` sage | `#434342` |
  | `--block-3` | `#c6baae` stone | `#636360` |
  | `--block-4` | `#7788c5` blue | `#353534` |

  Every word on a block is in the text colour (`--fg`). Its contrast with the
  block, light: orange 5.2:1, sage 5.0:1, stone 9.1:1, blue 5.0:1; dark:
  6.5:1, 8.1:1, 4.9:1 and 10.0:1, so the small type meets 4.5:1 everywhere,
  and the 25px title (3:1 would do for it) more than that.
- **The cut corners.** A block's top right and bottom left corners are cut on
  the diagonal by a clip-path, as in the picture: 8.5% of a book's block wide
  along each side, about a twelfth, which is 30px on a phone 390px wide and
  41px in the two columns of a window 1280px wide (from 24px to 44px). The
  place to add a book has the same cut as the books.
- **On a block.** Top left, a line icon of the book's kind (a book set in type,
  the corners of a viewfinder round a page for a scan, a reader's tablet for
  an EPUB) and the title in Source Serif 4 at 25px (28px wide), on up to three
  lines. Under the title, in 14px at weight 500, whether the book was scanned:
  "Scanned" (its text is OCR's, or its pages are pictures), "Digital" (set in
  type into the PDF) or "EPUB"; a book kept before its reading said shows its
  format ("PDF"). The note of an EPUB and "Not read yet" follow in 13px. In the
  bottom right corner, where the picture has its arrow, the page the reader is
  at ("p. 57"), or "Start" for a book with no place yet, then a thin arrow,
  on the line of the small actions. Under a pointer that hovers (not on a
  touch screen, where the hover would stay after the tap) the arrow moves 4px
  right (with reduced motion it stays) and the title is underlined. The whole
  block opens the book: a tap anywhere on it but on a small action's button
  or on the question of Remove, the empty part of the actions' row and the
  words of the bookmarks' line included. The button's name for a screen
  reader is the block's words in their order, the title first.
- **The small actions** (the bookmarks with their pages, Save a copy, Remove)
  stand in 13px in the block's lower left, clear of the corner, each a
  finger's height (44px); a bookmark's page is as wide to tap as the number
  with 3.5px to either side and at least 24px (WCAG 2.5.8), for which the
  pages stand 6.5px further apart after their commas, and 3px of room either
  side of the number keeps its ring off the comma. No two of them overlap.
  Their underline shows under a pointer that hovers only. The question of
  Remove shows in the block, above them, with "Remove the book" underlined;
  Keep it gives the focus back to Remove, and after a removal it goes to the
  next book.
- **Focus.** A clip-path cuts an outline off with the corners, so keyboard
  focus on a block shows as a 2px ring in the text colour 3px outside the
  block, following its cut corners. A small action in focus has a 2px ring
  round its words, 5px to either side, not round the whole finger's height,
  which the cut corner would clip; a bookmark's page has its ring close round
  the number, clear of the words and the comma beside it. With forced colours
  the blocks lose their colour, so each is drawn in a 1px hairline of the
  system's text colour along its cut shape, and the block in focus in the 2px
  ring 3px outside it.
- **Adding a book.** After the books, a block of the same shape, unfilled and
  drawn in a 1px hairline in the secondary text colour (2px in the accent
  colour while a file is dragged over it), holds a plus, "Add a book" in the
  serif and the words of the library in 13px. Under it, the room the library
  takes on the device and, in Safari on an iPhone or iPad, the note on the
  Home Screen, so that the books follow the heading at once.

## Writing on the pages

Formal written English addressed to a reader who does not program. Every
sentence has a subject and a finite verb; no em-dashes; no hedging words; no
figures that the code did not count.
