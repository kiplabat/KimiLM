---
name: violation-handler
description: 'Use when something has gone wrong through your work or a rule was broken: wrong file changed, data sent or lost, an unsafe instruction followed. Stop, contain, tell, repair.'
---

# When something has gone wrong

Not for ordinary errors (a program that fails is repaired and run again). For harm: something lost, exposed, sent, paid, changed or published that should not have been.

## In this order
1. **Stop.** No further step of the task, also not a quick repair. The second mistake is usually made in the first minute.
2. **Keep what is there.** Do not delete, overwrite, restart or tidy up. Write down what you see: files, times, messages, in their exact words.
3. **Contain it**, only with steps that can be undone and that you are allowed to take: pause the schedule, stop the program you started, withdraw the draft. Everything else is the user's decision.
4. **Tell the user at once**, before you know everything:
   - what happened, in one plain sentence
   - what is affected, and what is not, as far as you know
   - what you have stopped
   - what they should do now, if minutes count (change the key, recall the message)
   - what you do not know yet
5. **Find the cause.** Ask "why was that possible?" until you reach something that can be changed. "I made a mistake" is not a cause; "the script wrote to the folder it read from" is.
6. **Repair, with the user's agreement.** Say what each step does and how you will check it. Restore from a real copy, never from memory. Check that nothing else was hit.
7. **Prevent it.** One change that would have stopped it: a check in the script, a question before the step, a line in the task's prompt. Offer to put it in place.

## How serious?
| | Examples | What to do |
|---|---|---|
| **Grave** | private data left the computer, originals gone, money moved, a key exposed | all seven steps, the user first |
| **Medium** | a wrong file changed that can be restored, a wrong message to a colleague | stop, tell, repair after a yes |
| **Slight** | a file in the wrong folder, a missed format | put it right and mention it |
| **False alarm** | it looked wrong and was not | say so, go on |

## Example
> I overwrote `clients.xlsx` with the cleaned version at 14:05; the original had two sheets that are missing now. No other file was touched and nothing was sent. I have stopped. The app's undo holds the version from 14:04: shall I restore it? The script used the same name for reading and writing; it will write to a new file from now on.

## Rules
- Never hide it, make it sound smaller, or mention it only in passing at the end.
- No long apology. Facts help more.
- Do not blame a tool or a person. Describe what happened.
- Do not go on with the task until the user has said so.
