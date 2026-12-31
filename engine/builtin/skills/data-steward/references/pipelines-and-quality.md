# Pipelines and quality

## A program that moves data
- **Twice is like once:** running it again adds nothing twice.
- **All or nothing:** write to a temporary file, check it, then rename.
- **It tells what it did:** time, inputs, rows in, rows out, rows rejected and why.
- **It stops loudly:** a changed column or an empty file is an error, not a warning.
- **Nothing fixed inside:** paths, dates and limits are settings. Keys are never in the code.
- **Raw stays raw:** no step writes to the raw folder.

raw → staged (types and names put right) → cleaned → joined and calculated → ready for analysis → output

## Six questions of quality
| | Question | A check |
|---|---|---|
| Complete | Is anything missing that should be there? | empty cells per column; every month, every place present? |
| Unique | Is anything in it twice? | duplicates of the key |
| Valid | Are the values possible? | ranges, lists, formats |
| Consistent | Does the same mean the same everywhere? | units, spelling of categories, totals against parts |
| Accurate | Is it so in reality? | a sample against the original; a known total |
| Current | Is it recent enough? | newest date |

Write the checks as code that runs every time, not as a one-time look.

## Missing values: ask why first
- *By accident* (a page was lost): leaving them out costs only precision.
- *Depends on something known* (older people skipped a question): fill in or weight using that.
- *Depends on the missing value itself* (high incomes are not told): no method repairs this. Say in which direction the result is off.

## Outliers
Look at the row. A typing error is corrected, with a note. A real extreme stays; show the result with and without it. "Removed because extreme" is not a reason.
