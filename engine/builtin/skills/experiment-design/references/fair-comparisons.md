# Fair comparisons

## What else could explain the difference?
| Threat | What it looks like | What to do |
|---|---|---|
| Order | the second run is faster because things are cached or people have practised | alternate, or start half with each |
| Time | the change came on the same day as something else | measure an untouched group over the same days |
| Choice | those who chose the new way are different people | assign by a coin toss |
| Expectation | you or they know which is which | hide it; let someone else count |
| Return to normal | you intervened when things were at their worst | compare with a group that was as bad and left alone |
| Drop-outs | only the satisfied stayed to answer | count everybody who began |

## How many runs or people?
For two averages, about `16 × (spread / difference)²` in each group finds a real difference four times out of five. "Spread" is the standard deviation, "difference" the smallest one worth finding. If the spread equals the difference, 16 each. If the difference is half the spread, 64 each.
For yes-or-no results, 10 cases show only very large effects: 7 of 10 fits true rates from about 35 % to 93 %.

## Reading the result
- Give the difference with a range, not only "significant". A bootstrap needs six lines:
```python
import numpy as np
rng = np.random.default_rng(0)
d = [rng.choice(new, len(new)).mean() - rng.choice(old, len(old)).mean() for _ in range(10000)]
print(np.mean(new) - np.mean(old), np.percentile(d, [2.5, 97.5]))
```
- A range that includes zero means "not shown", which is not the same as "no difference".
- If you measured ten things, one will look good by chance. Say how many you measured.
