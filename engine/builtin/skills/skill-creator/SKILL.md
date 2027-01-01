---
name: skill-creator
description: Use when the user asks to create, write, improve or turn something into a skill (reusable instructions the agent follows for a kind of task).
---

# Creating a skill

A skill is a short set of instructions the agent loads when a task matches its description. Only the description is always visible, so it decides whether the skill is ever used.

## Is it a skill?
Write one for a method that comes back and that a good general model would not follow by itself: house rules, an order of steps, traps somebody fell into. A single fact belongs in memory. A role with its own tools is a harness.

## Steps
1. **Collect the material.** What kind of task, what a good result looks like, what went wrong before. If the user has just corrected you several times, those corrections are the core of the skill: use their words.
2. **Name it:** lowercase words with dashes, by the task: `monthly-report`, not `helper`.
3. **Write the description** as one sentence starting with "Use when…". Name the situations and the words a user would really type, and what it is not for if another skill is close. Put the key words in the first 100 characters: the list shows no more than that.
4. **Write the instructions:**
   - the purpose in one line
   - numbered steps in the order they are done, each with how to tell that it is done
   - rules, each with its reason: a model follows "round to one decimal, because the table is read aloud" better than "round to one decimal"
   - one worked example, good beside bad when the difference is subtle
   - what to do when it goes wrong
5. **Cut.** Remove everything the model does anyway. Under about 70 lines: small local models follow short instructions better. Long tables, code and special cases go into `references/…` files, each linked from the text with a word on when to read it: `[Rates by country](references/rates.md)`.
6. **Try it** on two real requests, one ordinary and one awkward. Compare with what happens without it. If there is no difference, the skill is not needed yet.
7. Show the draft, then save it with `save_skill`. The app asks the user to approve.

`save_skill` writes the instructions only. A skill with more files is a folder with `SKILL.md`, `references/` and `scripts/`: write it with write_file, and the user brings it in with Skills → Import → From a folder.

## Improving one
Load it with `load_skill`. Find the line that caused the bad result, or the line that is missing; change only that. A rule that is ignored needs a reason or an example, not capital letters. Save under the same name: earlier versions are kept.

A complete good skill to copy from, and a list of common faults, are in [A worked skill](references/worked-skill.md).
