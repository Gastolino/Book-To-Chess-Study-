# Where cycle 6 stopped, and how to pick it up

The owner stopped the work on 14 December 2026 at about 08:05 UTC ("Finish now what you can
and put a stop that can be picked up later"). I stopped the last running workflow, disabled
the hourly check-in, deployed every reviewed fix, and saved every unreviewed attempt on a
branch. Nothing is lost, and nothing runs until someone starts it again.

## What is on main

This deploy (branch `claude/deploy-2`) merges three reviewed branches into main:

- `claude/cycle6-tests` (cc89568): the tests lane.
- `claude/cycle6-place` (021c253): two approved fixes, illegal-where-numbered (70c4786) and
  reach-and-start (021c253).
- `claude/cycle6-side-merged` (dfe9be1): small-leftovers, the one approved side-lane fix.

One merge conflict came up, in `chessbook/assemble.py`: the place lane added
`diagram_right_before`, `last_move_before` and `detach_after_diagram`, while the side lane gave
`diagram_fen` a third argument. I kept both. The score of this head against cycle 5's head
(fe861637a9ec) is in the pull request.

## What was rejected, and where it waits

Each of these fixes passed the score but failed its reviewer's check on the page. Each review
names what to change in `notes_for_retry`, kept in the workflow journals
(`wf_694b9dcc-48e` for the main lanes, `wf_d9dd5d7b-dba` for the side lanes).

| lane | branch and head | why it was rejected |
|---|---|---|
| path check (score) | `audit/c6-path-check` be5e113 | it trusts the reading's own glyph table and statuses, so a reading can certify itself |
| place salvage | `audit/c6-place-salvage` 69dafb9 | gains green on boards the page does not give |
| decode salvage | `audit/c6-decode-salvage` 22f350f (first try on `audit/c6-decode-salvage-first`) | a green move that is not printed, and green moves on a wrong board |
| planning letters | `audit/c6-planning-letters` 5ec6549 | most gains are wrong on the page |
| KIA/Primer guess | `audit/c6-kia-primer-guess` 62f1d6f (WIP of the second try, not measured) | four sampled gains wrong, one silent |
| threats rest | `audit/c6-threats-rest` 8feb079 | +20 read, and one disputed "wrong" (Planning p26 12...Bg7?) |
| unseen books | `audit/c6-unseen-books` 4abd1f7 | green moves in lines the page does not give |
| Kasparov 2 | `audit/c6-kasparov-2` 37d8765 | green moves on a board the page does not give |
| planning rest | `audit/c6-planning-rest` | nothing passed the gate |

The KIA/Primer second try was mid-edit when I stopped it. Its uncommitted change to
`chessbook/assemble.py` is committed as WIP on its branch and has not been read or scored.

## How to pick it up

1. Start cycle 7 from `docs/cycle7-plan.md` on `claude/cycle7-plan` (64b9ed3). Re-measure its
   causes on main first, since main now holds the cycle 6 fixes above.
2. Run the score lane first and alone. It includes the path check's retry with its reviewer's
   four changes.
3. Then run the decode, place and structure lanes. Give each rejected branch above to the lane
   that owns its code, with its `notes_for_retry`.
4. Measure with `tools/audit/score.py` against the previous head. The gate is that no book is
   lower and "wrong" is not higher, and a reviewer checks the gains on the page.

The workflow scripts and the check-in procedure were in the session's scratchpad
(`cycle6b.js`, `cycle6side.js`, `AUTORESUME.md`, `autoresume.py`). The scheduled check-in
`trig_01WDhQYX3vZ8obUbpqkLBr6b` is disabled, not deleted, so turning it back on resumes the
hourly restarts after a usage limit.
