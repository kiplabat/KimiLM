# Verify, ship and maintain

## Diagnose

Capture expected and actual behaviour, revision, environment, minimal input, frequency and last known good state. Redact secrets. Reproduce on a disposable fixture. Trace identifiers across boundaries to the first divergent state. Rank hypotheses and change one variable per experiment. For intermittent faults control clocks, random seeds, schedules and network failures. For performance record workload, warmup, sample size, percentiles, resource saturation and correctness before and after.

## Build evidence

| Risk | Strong check |
|---|---|
| Wrong rule | Table of examples, boundaries and invalid inputs, plus an invariant or independent oracle |
| Incorrect integration | Contract test with a real serializer and isolated database or representative service |
| Race or partial write | Force overlapping transactions, interrupt after commit, replay and verify final state |
| Broken journey | Exercise a representative user flow including recovery and accessibility |
| Regression in a rewrite | Run old and new against the same fixtures, classify intentional differences |
| Privacy or privilege failure | Test denied identities, cross-tenant isolation, revocation and redacted errors with synthetic records |
| Fragile suite | Demonstrate a failing case before the fix or temporarily perturb the rule in isolation and show the test catches it |

Use branch coverage to find missing scenarios. Check whether the assertions would detect wrong effects. Keep deterministic checks separate from statistical evaluations. Run relevant formatting, static analysis, type checks, unit, integration and build commands from project configuration. Inspect test discovery, skipped checks, warnings and exit codes. Report environmental blockers precisely.

## Release responsibly

Map assets, actors, trust boundaries and failure impact. Minimise collected data and retention. Use established security libraries, scoped credentials, pinned dependencies and a supported update path. Review package origin, licence and generated build scripts. Keep untrusted builds separate from deployment credentials.

Build once in a clean environment, identify the artifact and promote the tested version. Include database, configuration, model, index and tool compatibility. Verify a rollback or forward repair handles existing data. Restore a backup into isolation where recovery matters. Never assume reverting application code reverses writes or external effects.

Define service indicators, observation window, abort condition, owner and recovery action before an authorised rollout. Compare a small cohort with a baseline. Track user success, latency, errors, saturation, queue age and cost per completed task. For AI add unsupported claims, denied actions, fallback rate and distribution shifts. Alert on actionable user impact. Avoid sensitive or unbounded identifiers in metric labels.

During an incident record times, impact, known facts and interventions. Confirm recovery using the user journey and reconcile delayed or duplicate work. Turn the cause into a regression case and assign corrective actions. At retirement inventory consumers, communicate compatibility deadlines, verify export or migration, revoke access, stop jobs and apply agreed retention and disposal rules.
