#!/bin/sh
# Keep the vision model's answers (output/vision) on the branch "vision" of the
# owner's private books repository, so that a page read once is never paid for
# again. The answers transcribe the books, so they stay out of this public
# repository. The branch holds nothing but the answers, laid out as
# output/vision is: <book>/<model>-<prompt version>/pNNNN.json.
#
#   sh tools/audit/vision_store.sh fetch [STORE]   clone or update the store, link output/vision to it
#   sh tools/audit/vision_store.sh save  [STORE]   commit the new answers and push them
#
# Run fetch before vision_read.py, so that the pages already read are found in
# the cache, and save after it. STORE defaults to /home/user/vision-store.
set -e
CMD=${1:?fetch or save}
STORE=${2:-/home/user/vision-store}
DST=$(git rev-parse --show-toplevel)
URL=${VISION_STORE_URL:-https://github.com/Gastolino/training-books}
BRANCH=vision

case $CMD in
fetch)
  if [ ! -d "$STORE/.git" ]; then
    if git ls-remote --exit-code --heads "$URL" "$BRANCH" >/dev/null 2>&1; then
      git clone -q --depth 1 -b "$BRANCH" "$URL" "$STORE"
    else
      git init -q -b "$BRANCH" "$STORE"
      git -C "$STORE" remote add origin "$URL"
    fi
  elif git -C "$STORE" rev-parse -q --verify HEAD >/dev/null; then
    git -C "$STORE" pull -q --ff-only origin "$BRANCH"
  fi
  mkdir -p "$DST/output"
  if [ -d "$DST/output/vision" ] && [ ! -L "$DST/output/vision" ]; then
    # answers read before the store was linked: move them in, keeping the
    # store's copy of any page it already has
    (cd "$DST/output/vision" && find . -type f) | while read -r f; do
      if [ ! -e "$STORE/$f" ]; then
        mkdir -p "$(dirname "$STORE/$f")"
        cp "$DST/output/vision/$f" "$STORE/$f"
      fi
    done
    rm -rf "$DST/output/vision"
  fi
  ln -sfn "$STORE" "$DST/output/vision"
  echo "output/vision -> $STORE ($(find "$STORE" -name 'p*.json' | wc -l) pages stored)"
  ;;
save)
  git -C "$STORE" add -A
  if git -C "$STORE" diff --cached --quiet; then
    echo "nothing new to store"
    exit 0
  fi
  WHAT=$(git -C "$STORE" diff --cached --name-only | cut -d/ -f1-2 | sort | uniq -c \
         | awk '{printf "%s%s (%d pages)", sep, $2, $1; sep=", "}')
  git -C "$STORE" commit -q -m "Vision answers: $WHAT"
  git -C "$STORE" -c push.negotiate=true push -q -u origin "$BRANCH"
  echo "stored: $WHAT"
  ;;
*)
  echo "usage: vision_store.sh fetch|save [STORE]" >&2
  exit 2
  ;;
esac
