---
name: claims-ledger
description: 'Use when keeping notes on a long discussion, investigation or task: what is settled, what is open and what must not be said or tried again.'
---

# Keeping a ledger of claims

A ledger is the memory of long work in a few lines. The next person, or the next call, carries on from it without reading everything again.

## Three lists
- **Settled:** points that were shown, measured or agreed. A full sentence that stands on its own, with the number and how it is known in brackets: (measured, 3 runs), (agreed by both), (source: manual p. 12).
- **Open:** questions still in dispute or unanswered, each as one question, with what would settle it.
- **Avoid:** claims already made more than once, and ways that were tried and failed, with the reason: "asking the API for all rows at once: it cuts off at 1,000".

## Updating it
1. Read the old ledger. For each new result ask: does it settle an open question, contradict a settled point, or open a new one?
2. **Move** a line rather than copy it. Nothing stands in two lists.
3. When a settled point falls, take it out, and add one line saying what overturned it. Then look for other lines that rested on it.
4. Keep at most six lines per list. When a list is full, merge the two weakest, or drop what no longer matters for the goal.

## Example
Settled
- The import fails only for files over 2 GB (tested with 1.9 and 2.1 GB, twice each).
- Disk space is not the cause (40 GB were free).

Open
- Is the limit in the library or in our code? A 10-line script with only the library would tell.

Avoid
- Raising the time limit: tried 5 and 30 minutes, same error at the same byte.

## Rules
- A point is settled only if a result shows it, or nobody still contests it. "Several people said it" is not settled. Neither is "it seems".
- Keep a guess marked as a guess. A guess that loses its mark becomes a fact two updates later.
- Write facts, not a story: no "then they discussed".
- Names, numbers, paths and dates are copied exactly.
- Someone who reads only the ledger must be able to give the next instruction. If not, something is missing.
