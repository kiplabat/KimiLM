---
name: scheduling
description: Use when the user wants something to happen automatically or regularly ("every morning", "each week", "remind me", "keep checking"), or a scheduled task misbehaves.
---

# Setting up a scheduled task

A scheduled task runs a prompt at set times in a chat of its own while the app is running (it can start with the computer and stay in the tray). Nobody is there to answer questions, so everything it needs is in the prompt.

## Is a schedule the right thing?
- At set times → a **scheduled task** (`create_schedule`).
- When something happens (a file arrives, a message comes) → a **trigger**, on the Triggers page.
- Once, but it takes hours → a **long-running task**.
- Just a reminder → a scheduled task whose prompt is the reminder.

## Steps
1. **Agree on three things:** what should happen, how often, and where the result goes. Ask only for what you cannot sensibly choose. Say what you chose.
2. **Do it once by hand first**, in the chat, when it reads websites, services or files. A task that fails now will fail every morning.
3. **Write the prompt** with these parts:
   - goal, in one sentence
   - sources: exact paths, addresses, services
   - what to produce, its name with the date in it, and its folder
   - what counts as new: "since the last run; the last run's list is in seen.json"
   - what to do when something fails or nothing is new: "if there is nothing new, say so in one line and stop"
4. **Choose the time in plain words:** "every day at 08:30", "weekdays at 9", "every 3 hours", "every monday at 10:00". Check the time zone if the user travels. Not more often than the source changes.
5. **Create it**, then tell the user the next run, where results appear, and that runs which change files ask first unless "approve automatically" is on for that task.

## Example prompt
> Look at https://example.org/tenders. Compare the titles with seen.json in this task's folder. Write the new ones, with their deadline and link, to new-tenders-YYYY-MM-DD.md, soonest deadline first, then add them to seen.json. If the page cannot be read, try once more, then report the error in one line and change nothing. If nothing is new, say "Nothing new" and stop.

## Rules
- The run must be safe to do twice. Add to a list only what is not in it.
- Never put a password or key in the prompt: use a connector.
- A task that sends, pays or deletes needs the user's clear yes for exactly that.

## When it misbehaves
Read its last run first. *It did nothing*: was the app running? *It repeats old news*: it does not remember what it has seen (step 3). *It asks a question and waits*: put the answer in the prompt. *It takes longer than its interval*: run it less often or give it less.
