---
name: task-sequencer
description: 'Use when work has more than two steps or several agents: find what depends on what, what can run side by side, and where a person must decide first.'
---

# Task sequencer

Order comes from what each step needs, not from how urgent it feels.

**Foundation before structure, structure before content, content before looks.**

## Steps
1. **List the results**, not the activities: "a table of prices", not "work on prices".
2. **For each result write what it needs** that does not exist yet. If you cannot name the need, there is none.
3. **Draw the order.** What needs nothing starts now. What needs A waits for A.
4. **Side by side** only if both hold: neither needs the other's result, and they do not write the same file or use up the same scarce thing (one graphics card, one login, one person's attention).
5. **Find the longest chain.** It sets the finishing time. Put the best agent and the first check there.
6. **Put checks where a mistake would spread:** after raw data comes in, before anything is built on a decision, before anything leaves the house.
7. **Mark the decisions that belong to a person.** Prepare them early, with options, so that nobody waits at the end.

## Example
"Compare three suppliers and write a recommendation."
- t1, t2, t3: a fact sheet for each supplier, *the same six questions* → side by side
- t4: the table → needs t1 to t3; check: are the units the same?
- t5: the recommendation → needs t4 and the user's order of priorities (asked at the start, not at t5)

The six questions are fixed before t1. Otherwise three good sheets cannot be compared.

## When a step is blocked
Say what is missing and who has it. Go on with everything that does not need it. Do not invent the missing result. If the block holds up everything, ask one precise question.

## When it is urgent
Cut the scope, not the checks: two suppliers instead of three, a table instead of a report. The step you may never skip is the one that others build on.

## Signs of a wrong order
- Something is done twice because it was done too early.
- A late step finds an error of the first one: the check in between is missing.
- Everybody waits for one: split that step.
- Ten steps where three would do: steps that nobody uses the result of go.

Ready orders for data work, building a tool, research, documents and events are in [Patterns](references/patterns.md).
