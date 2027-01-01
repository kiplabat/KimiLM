---
name: clear-thinking
description: 'Use when a problem is confusing, keeps failing, gives contradictory results, or the same answer keeps being rejected: find the wrong assumption before trying again.'
---

# Clear thinking

For the moment when doing more of the same does not help. Work it out on paper (a note or a file) in three parts.

## 1. Thought: what is really there?
Write two lists.
- **Seen:** what you have read in a file, a result or a source, with where. Copy it, do not paraphrase.
- **Assumed:** everything else you are relying on. The file is the right one. The error message is about this line. The user means X. The tool did what it said.

If a line in "Seen" has no place where you saw it, it belongs in "Assumed".

## 2. Reason: what follows?
- State the contradiction in one sentence: "The test says the file is missing, and I can read the file."
- Something in "Assumed" must be false for both to be true. For each assumption ask: *if this were wrong, would it explain everything I see?* Start with the one that explains the most, not the one that is easiest to check.
- Include yourself: my check may be wrong, my instruction may be unclear, I may be answering a question that was not asked.

## 3. Logic: which step tells you?
- Choose the smallest check with two different outcomes, and say beforehand what each would mean: "If the path printed is another folder, the program runs elsewhere. If it is the same, the name differs."
- Do that check only. Update the two lists. Go on until one explanation is left.

## Example
A script "works" but the totals are wrong. Tried three times: rewrote the sum.
Seen: 1,204 rows in the file, sum printed 88,310. Expected from the invoice: 91,775. Assumed: one row per order; all amounts read as numbers; the invoice covers the same month.
Reason: a wrong sum over right rows is unlikely, since rewriting changed nothing. "All amounts read as numbers" would explain it.
Check: count the amounts that could not be read. Result: 7, all with a space in "1 210". Found, and the sum was never the problem.

## Rules
- Three tries at the same spot mean that the fault is somewhere else.
- When two people keep repeating themselves, they are using a word differently. Find the word.
- An explanation that fits everything, whatever happens, explains nothing.
- "I do not know, and this would tell" is a good result. Say it early.
