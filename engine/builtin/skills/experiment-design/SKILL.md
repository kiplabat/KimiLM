---
name: experiment-design
description: 'Use when a claim, an idea or a change should be tested instead of argued about: one change, one measure, a pass mark, then the numbers.'
---

# Designing a small experiment

Write the test down before you run anything. It fits in seven lines:

- **Claim:** what is said to be true, in one sentence.
- **If it is false:** what you would see instead. If you would see the same, it is not a test.
- **Change:** the one thing you alter. Everything else stays as it is.
- **Measure:** the number you read, and exactly how (the command, the script, the count).
- **Baseline:** the same number before the change, measured the same way.
- **Pass mark:** the result that would make the claim hold, fixed before the run.
- **Cost:** how long one run takes and what it needs.

## Steps
1. **Measure the baseline several times.** Three runs, more if they differ. Their spread is the noise: a change smaller than that shows nothing. If the baseline cannot be measured, the test is not ready.
2. **Set the pass mark** above the noise, at a size that would matter to someone.
3. **Make the one change.** Measure again, as many times, the same way. Take turns (old, new, old, new) when the machine warms up, the hour matters or people learn.
4. **Compare with the pass mark.** Report all the runs, not the best one.
5. **Say what it does not show:** one machine, one hour, a small sample.

## Example
- Claim: caching makes the page load faster. If false: the same times.
- Change: the cache switched on. Measure: median of 20 loads, `load.py`, same page.
- Baseline: 840 ms (runs 810 to 905). Pass mark: under 700 ms.
- Result: 655 ms (runs 640 to 700). **Pass.** Not shown: many users at once.

## Rules
- One change at a time, or you will not know what caused the difference.
- Never move the pass mark after the run. If it was badly chosen, say so and run a new test.
- A test that failed to run is "not run": never "failed", never "passed".
- The best first test is the smallest one that could prove you wrong.
- A surprise is checked before it is believed: run it again, then look for what else changed.

When people, groups or time are involved, or the numbers scatter, read [Fair comparisons](references/fair-comparisons.md).
