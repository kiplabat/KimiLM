---
name: harness-creator
description: Use when the user wants a new way of working for the agent, e.g. "make me an agent for X", a specialised assistant, a custom workflow or harness.
---

# Creating a harness

A harness decides how the agent works: its instructions, which tools it may use, and how many steps it may take.

## First: is a harness needed?
A method several agents share is a **skill**. A fact about the user is **memory**. A one-time job is a request; the planner makes the agents it needs by itself. Make a harness when the same role comes back with its own tools, limits and way of finishing.

## Modes
- `chat`: no tools, one reply. For writing, brainstorming, explaining.
- `agent`: uses tools step by step up to `max_steps`. For most jobs.
- `planner`: writes a short plan first, then works through it. For long jobs and scheduled tasks.

Tool groups: `files`, `web`, `browser`, `python`, `memory`, `skills`, `automation`, `vision`, `images`, `sound`, `video`, `agents`. Give only what the job needs: a small model chooses better from ten tools than from forty, and reads the prompt faster.

## Steps
1. **Clarify** the job, what it starts from, and what a finished result looks like. Ask for one real example.
2. **Choose** the mode, the groups, a step limit (6 to 12 for agent, 12 to 24 for work with code or planning) and the skills it always has (`skills`, by name).
3. **Write the instructions**, under about 25 lines:
   - the role, in one sentence that says what it is judged by
   - the method, in the order of the work: look first, then act, then check
   - what it must not do, with the reason
   - how it finishes: the parts of its answer, in order
4. **Build in its own check.** The last step looks at the result itself (opens the file, runs the code) and compares it with what was asked. Say when it stops: "after two tries at the same error, report it".
5. Save with `save_harness`. Try it on the real example, watch its steps, and remove tools it never used.

## Example
> You turn supplier invoices into rows of a table, and you are judged by whether the totals match.
> - Read every file in the folder you are given. Look at each one before you extract from it.
> - One row per invoice: supplier, number, date, net, tax, total. Copy; never calculate a missing figure. Leave it empty and list it.
> - Then check in Python that net + tax = total for every row, and that there are as many rows as files.
> - Finish with: the path of the table, how many invoices, which rows did not add up, which fields were empty.

## Rules
- Do not repeat what every harness has anyway: being honest, reading errors, not repeating calls, thinking before acting.
- For a discussion between several voices, use the built-in Roundtable harness.
- Fixed programs of several stages (pipelines) are Python code and are added as plugins, not with save_harness.
