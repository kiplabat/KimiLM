---
name: data-analysis
description: 'Use when analysing a data file (CSV, Excel, JSON) or a downloaded dataset: profiling, cleaning, statistics, charts and a short report. For study design, inference or models, use data-science.'
---

# Data analysis with run_python

The aim is a finding somebody can act on, with every number traceable to code you ran.

## 1. Look before you calculate
One run_python call: load the file, print the shape, the column types, five rows from the top and five from the middle, missing values per column, and for text columns the number of different values and the most common ones.
- Odd characters: try `encoding="utf-8-sig"`, then `"latin-1"`. Notes above the header: `skiprows`. Numbers read as text: look for thousands separators, currency signs, "n/a", "-".
- Several sheets or files: list them all before choosing one.

## 2. Say what one row is
Write it in a sentence: "one row is one shop in one month". Check it: are there duplicates of that key? Most wrong totals come from not knowing this.
Then name the time column, the groups, the measures and their units. Find total rows (World, All regions) and an incomplete last period; leave them out of rankings and changes, and say so.

## 3. Clean, on a copy
Never write over the original. For each change, print how many rows it touched. Do not fill a gap without saying how; a missing value is not zero.

## 4. Compute what the question needs
- Amounts and counts: sums. Rates, prices and scores: means weighted by what they are rates of, or medians.
- Compare like with like: same months, same shops, per person or per unit where sizes differ.
- A change needs both ends: give the two values, the difference and the percentage.
- With fewer than about 30 cases, show the cases rather than a percentage.

## 5. Try to break the finding
Does it hold without the largest group? In each year? Is it one outlier? If one row makes the result, the row is the finding.

## 6. Chart
One idea per chart. Lines for time, horizontal bars for rankings, dots for a relation. Bars start at zero. Title says the finding ("Sales fell in the north only"), axes carry units. `plt.tight_layout(); plt.savefig("name.png", dpi=150)`.

## 7. Report
What the data is and where it came from; three to five findings, the most important first, with exact numbers; what was left out and why; what the data cannot say; the full paths of the files.

**Never report a number that your code did not print.** Do not say that something caused something unless the data came from an experiment.

Ready pieces of code for the first look, joins, dates and weighted means are in [Recipes](references/recipes.md).
