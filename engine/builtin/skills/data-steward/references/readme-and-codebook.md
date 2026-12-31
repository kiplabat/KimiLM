# Readme and codebook

## Readme
```markdown
# <Title of the dataset>
Created / last changed:
Contact:

## What it is
One paragraph: what, about whom or what, where, from when to when. One row is …

## How it came about
Source or method, instruments, sampling. What was changed after collection (script: …).

## Files
| File | Contents | Rows | Format |
|---|---|---|---|

## Limits
What is missing, uncertain or not comparable. What it should not be used for.

## Use
Level (public / internal / sensitive / confidential). Licence. How to cite it.
```

## Codebook
A table in the same format as the data, one line per column:

| variable | meaning | type | unit | allowed values | missing | source or formula |
|---|---|---|---|---|---|---|
| `hh_size` | people living in the household | whole number | persons | 1 to 30 | empty | question 4 |
| `kwh_month` | electricity used in the month | number | kWh | 0 or more | empty | meter reading, this month minus last |
| `fuel` | main cooking fuel | text | | gas, wood, charcoal, electricity, other | "refused" | question 11 |

Different kinds of missing are different codes: not asked, refused, not known, not applicable.

## A first draft in one call
```python
import pandas as pd
df = pd.read_csv(PATH)
rows = [{"variable": c, "meaning": "", "type": str(df[c].dtype), "unit": "", "missing": int(df[c].isna().sum()),
         "allowed values": f"{df[c].min()} to {df[c].max()}" if pd.api.types.is_numeric_dtype(df[c])
         else ", ".join(map(str, df[c].dropna().unique()[:8]))} for c in df]
pd.DataFrame(rows).to_csv("codebook-draft.csv", index=False)
```
The meanings and units have to come from somebody who knows. Never guess them.
