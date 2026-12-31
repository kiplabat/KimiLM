# Evaluate a change before promoting it

1. Freeze a baseline, candidate and comparable workload. Record model, code, prompt, data, index, tool fixtures, decoding settings, hardware, concurrency and cache conditions. Separate tuning examples from locked evaluation cases. Include common tasks, rare consequential errors, ambiguous requests, unsupported facts, interruptions, permissions and realistic language variants.
2. Define observable success per case in advance. Check schemas, expected state, evidence IDs and forbidden effects deterministically where possible. For open responses use a rubric with examples of unacceptable, partial and complete outcomes. Blind reviewers to variant, calibrate automated judges against human ratings, adjudicate disagreements and report their frequency.
3. Run both variants on the same cases with reset state. Interleave runs to limit timing bias. Repeat stochastic cases with recorded trial IDs. Include failed attempts, retries, fallback, tool time and charges. Compare consistently defined end-to-end latency and cost per successful task. Count timeouts explicitly.
4. Break results down by task, severity, language and environment. Report denominators, paired gains and losses, and uncertainty. For repeated trials resample independent cases with all their trials together for a paired bootstrap interval. Avoid treating correlated trials as independent. For small samples show actual discordant cases and collect more evidence before a broad claim.
5. Investigate regressions even when average quality improves. Block unresolved critical effects. Apply agreed absolute quality targets, latency and cost budgets. Check failure modes manually, stage rollout, monitor drift and retain a known working version. Convert confirmed production failures to sanitised regression fixtures.

## Quick paired comparison

Run the bundled script locally with Python 3.9 or newer. Supply two JSONL files with one independently scored observation per line. Use the same unique opaque case and trial ID in each file. Mark critical true for a prohibited effect even if the functional goal was reached. Use a common cost unit and milliseconds. Exclude raw prompts and personal identifiers.

Example baseline and candidate rows, respectively, in separate files

```json
{"id":"retry-01/1","passed":false,"critical":false,"ms":600,"cost":0.003}
{"id":"retry-01/1","passed":true,"critical":false,"ms":450,"cost":0.002}
```

```sh
python3 scripts/compare.py base.jsonl new.jsonl --max-p95-ms 800 --max-total-cost 1.50 --trial-sep /
```

Replace illustrative limits with agreed budgets or omit them. Run from the skill directory or resolve the script relative to this skill. For a cloud-only copy, read the bundled script into a temporary working location before execution.

Interpret exit 2 as invalid input, 1 as a review flag and 0 as no detected regression, candidate critical event or supplied budget breach. Check failed_both and absolute pass rate separately. Even two equally failing versions can return 0. The checker uses nearest-rank p95, counts each row equally in the headline rates and divides total cost by successful observations, returning null for no successes. The paired block gives the change in pass rate with a 95% bootstrap interval. Supply --trial-sep when ids carry a trial number, so that all trials of a case are resampled together. Without it every row is treated as an independent case and the interval will be too narrow for repeated trials. An interval that spans zero means the evidence does not settle the direction, and one of zero width usually means no case changed. The script cannot judge responses or approve a release. Repeat by slice for subgroup results.
