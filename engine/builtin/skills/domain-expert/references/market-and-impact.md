# Market sizing and impact

## Sizing a market
Go down a funnel and give each step a source and a range:

1. **Everyone who could use it:** households, farms, clinics
2. **who have what it needs:** electricity of the right tier, water, a road
3. **who gain from it:** crop, climate, income from it
4. **who can pay:** the monthly payment under a share of income that people really spend, not the price against yearly income
5. **who will buy in the period:** adoption over time

units per year at saturation ≈ stock ÷ lifetime (replacement) + growth of the stock

Do it from below too (what a shop sells × number of shops). If the two differ by more than about three times, find out why before you publish either.

## Adoption over time
An S-curve: N(t) = M ÷ (1 + e^(−k(t − t0))). M is the ceiling, k the speed, t0 the year of fastest growth. With few years of data, M cannot be read from the curve: set it from the funnel and show two or three cases.

## What difference does it make?
savings = units in use × (use without the measure − use with it) × share really used

- *Without the measure* is not "the worst product": it is what people would have bought. This assumption usually decides the result.
- Rebound: some of the saving becomes more comfort. Say what you assumed.
- Units in use, not sold: those sold in past years that still work.
- Emissions = energy saved × grid factor. Marginal and average factors differ; name the one you use and its year. Off the grid, count the kerosene or diesel replaced.

## Money
Levelised cost: (yearly payment for the investment + upkeep + energy) ÷ service in the year. Yearly payment = I × r ÷ (1 − (1 + r)^−n). For poor households r is the rate they really pay for credit, often far above the bank rate. Always show a second r.

## Uncertainty
Give low, middle and high for each input, then change one at a time: the two or three that move the result most deserve better data. For the range as a whole, run a Monte Carlo simulation:
```python
import numpy as np
rng = np.random.default_rng(1); n = 100_000
tri = lambda lo, mid, hi: rng.triangular(lo, mid, hi, n)
units = tri(2e6, 3e6, 5e6) * tri(.3, .45, .6) * tri(.05, .12, .25)
print(np.percentile(units, [10, 50, 90]).round(-3))
```
Inputs that rise and fall together must be drawn together, or the range comes out too narrow.

## Evaluating a programme
Needed: a chain from money to change (inputs → activities → outputs → outcomes → impact), and a comparison with those who did not take part. Best, a lottery for places. Next, those just above and below a limit, or the change in both groups over time. Before and after alone shows only that time has passed. Count people who left. Decide on the main outcome before you see data.
