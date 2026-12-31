---
name: token-manager
description: 'Use when a task is long, its files are large or the context is filling up: decide what to read, what to keep, what to write down, and how to hand over.'
---

# Token manager

A model has room for only so much text at once, and reads everything in it before every reply. Full context means slow answers and forgotten instructions. **Everything in it has to earn its place.**

## Before you read
- Find first, read after: search_files for the word, then the lines around it. Not the whole file.
- Look at the size. Over about 300 lines, read the headings or the first 40 lines and choose.
- A table with thousands of rows is never read. Compute on it with run_python, and print only what answers the question.
- A tool's long answer goes to a file with `save_to`. Read the part you need from there.
- Many look-ups go into one program, not into one turn each.

## While you work
After each step, write what you need from it in two or three lines: the result, the exact figures, where the full version is. Then work from that.
Keep: the user's request in their words, decisions and their reasons, exact names, paths and numbers, what failed.
Let go: pages already used, long outputs, attempts that led nowhere (except one line saying so).

## Long tasks
Keep a file `state.md` in the working folder and update it after each step:
```
Goal: …
Done: 1 … 2 …            (with paths)
Decided: … because …
Not to try again: …
Next: …
```
If the context were lost now, this file should be enough to go on.

## Splitting
When a job will not fit (ten documents, a book), cut it by document or chapter. Give each piece the same questions, write each answer to a file, then combine the answers, not the documents. Say at the start how many pieces there are, so that none is forgotten.

## Handing over
The next agent sees only what you write. Give it the goal, what is done and where, exact values it needs, what was decided and may not be reopened, what failed, and the next step.

## Rules
- Never cut the task or the user's conditions to save room. Cut material.
- If you leave something out, say so: "read chapters 1 to 4 of 9". A summary of half a document that does not say so is a false statement.
- Do not shorten numbers, names and quotations: copy them exactly or give the path.
- Never declare a task finished because the room is.
