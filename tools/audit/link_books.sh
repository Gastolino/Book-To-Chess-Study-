#!/bin/sh
# Link the audit's books from a clone of the owner's private books repository
# into the folder layout tools/audit/books.py expects. The books stay out of
# git (.gitignore); a fresh container needs only the clone and this script.
#   sh tools/audit/link_books.sh /home/user/training-books [CHECKOUT]
set -e
SRC=${1:?the folder of the books repository}
DST=${2:-$(git rev-parse --show-toplevel)}
mkdir -p "$DST/corpus/archive3"
link() { if [ -f "$SRC/$1" ]; then ln -sfn "$SRC/$1" "$DST/$2"; else echo "missing: $1 (for $2)"; fi; }
link "starting-out-sicilian-grand-prix-attack-1_compress.pdf" corpus/gpa.pdf
link "the-art-of-planning-in-chess-move-by-move_compress.pdf" corpus/planning.pdf
link "lakdawala_cyrus_the_alekhine_defence_move_by_move.pdf" corpus/alekhine.pdf
link "McDonald, Neil - The Kings Indian Attack Move by Move .pdf" corpus/kia.pdf
link "Brunthaler, Heinz - My daily exercise 365 tactical tests.pdf" corpus/archive3/brunthaler.pdf
link "tangborn_eric_a_chess_opening_for_white_the_kings_indian_att.pdf" corpus/archive3/tangborn.pdf
link "dokumen.pub_garry-kasparov-on-my-great-predecessors-part-1-9781857447439.epub" corpus/kasparov.epub
link "The Soviet Chess Primer ( PDFDrive ).pdf" primer.pdf
link "ivanchuk-kasparov-linares-1991.pdf" corpus/ivanchuk.pdf
# Books the audit has not tuned on, kept to measure how the reader does on a new book.
link "Dvoretsky-s-endgame-manual-3rd-edition.pdf" corpus/dvoretsky.pdf
link "Jeremy-Silman-How-to-Reassess-Your-Chess-Fourth.pdf" corpus/silman.pdf
link "Life and Games of Mikhail Tal.pdf" corpus/tal.pdf
link "_OceanofPDF.com_Think_Like_a_Super-GM_-_Michael_Adams_Philip_Hurtado.pdf" corpus/supergm.pdf
