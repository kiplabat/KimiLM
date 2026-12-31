---
name: checking-results
description: Use when checking someone else's result (a file, a report, code, a claim that something was done) before it is accepted.
---

# Checking a result

Check the thing, not the description of the thing. "Saved to report.md" is a claim; the file is the result.

## Steps
1. **Read what was asked for** and turn it into a list of requirements, one per line. Only what was asked: not what you would have liked.
2. **Open what was produced.** List the folder, read the files to their end, run the code or its tests. Note what is really there.
3. **Go through the list.** For each requirement, write the words, line or output that meets it. No evidence means "not met", not "probably".
4. **Recompute one thing that matters:** a total, a percentage, a date. Choose the number the conclusion rests on.
5. **Look for what a hurried author leaves:** promised parts that are missing, the same part twice, placeholders, a different question answered, a figure in the text that is not the one in the table.
6. **Doubt your own objection.** Before you send something back, search the result for what you say is missing, in other words too. You may have overlooked it.
7. **Give the verdict:** what holds, what does not (with the evidence), what is missing. Then one line: accept, accept with the fixes named, or send back.

## An objection that helps
- Weak: "The analysis is incomplete."
- Useful: "Asked: sales by region for 2024 and 2025. The table on line 40 has only 2025. Add a 2024 column from sales.csv; the rows are there."

It names the requirement, what was found, where, and what would settle it. If the same objection comes back, do not repeat it: either it was not understood (say it differently, with an example) or it is wrong (check it).

## Rules
- A missing file fails the check, whatever the report says about it.
- Quote the evidence: the path, the line, the number. "Looks fine" is not a check.
- "It could not be found" is a result only when the search is described and you would have looked in the same places.
- Do not fix it yourself unless you were asked to.
- Say what you did not check.

For what to look at in data, code, text, research and pictures, read the part you need of [Checks by kind](references/by-kind.md).
