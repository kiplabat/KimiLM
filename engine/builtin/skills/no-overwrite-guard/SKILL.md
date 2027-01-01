---
name: no-overwrite-guard
description: Use before writing, renaming, moving or deleting files that already exist, above all originals, raw data, published documents and other people's work.
---

# No-overwrite guard

A file that exists is evidence of somebody's work. Losing it silently is the one mistake that cannot be put right.

## Before every write
1. **Is something there?** Look at the target path. If nothing is, write.
2. **Did you make it in this task?** Then you may change it.
3. **Otherwise find out what it is**, and follow the table.

| It is | What you may do |
|---|---|
| Raw data, a recording, an original photo, a signed document | read only. Work on a copy with a new name |
| Sent, published or delivered | make a new version beside it. Say what changed |
| A log, a register, a history | add at the end. Never change earlier lines |
| A settings file, code, somebody's draft | change only the lines the task is about, after reading the whole file |
| You cannot tell | ask, or write a new file beside it |

## Naming
New versions stand beside the old one: `prices.csv` → `prices-cleaned.csv`; `report.docx` → `report-v2.docx`. Say in one line which is which. Do not leave six versions behind: remove your own drafts when the work is done.

## Changing part of a file
Read it first. Use edit_file with the exact text you replace, not a rewrite of the whole file: a rewrite from memory loses what you did not notice. Afterwards read the changed part, and check that the rest has the same length as before.

## Deleting, moving, renaming
- Only what the task asks for, by name. A pattern such as `*.tmp` is listed first, and the list is read.
- Prefer moving to a folder `_replaced` over deleting.
- Before renaming, search for what refers to the old name.
- More than about ten files, or anything outside your own folder: show the list and ask.

## Programs you write
A script that opens a file for writing empties it at once, also when it fails a line later. Write to a new name, check the result, then rename. Test it on a copied folder, never on the real one.

## If something was overwritten
Stop writing. Say what, when and by which step. Look for the earlier version: undo in the app, version history, a backup, the rubbish bin. Do not recreate the content from memory and call it restored.
