# Engineering with models

## Prepare a bounded task

Give the model a compact brief covering the user outcome, observed baseline, relevant interfaces, allowed changes, preserved invariants, validation commands and stop conditions. Retrieve the nearest working example, callers and tests. Prefer exact definitions over a broad dump. Remove secrets and identifying records. Use synthetic fixtures for confidential projects. Keep unpublished research, prompts and traces out of external services unless authorised.

For example, ask a coding assistant to fix a retry that creates duplicate orders. Supply the transaction boundary, current retry policy and receipt contract. Require one committed order per tenant and key, a conflict on a changed payload and a test where the acknowledgement disappears. Leave implementation choices open.

## Use the model where uncertainty lies

1. Ask for two plausible failure mechanisms and the cheapest observation that separates them. Collect that evidence before editing.
2. Derive expected outcomes from requirements, an independent implementation, a hand calculation or an invariant. Keep some examples outside the generation context. A test that copies the implementation can reproduce its error.
3. Request a focused patch. Apply it in isolation. Check invented dependencies, signatures, licences, feature flags, hidden network calls, suppressed exceptions and behaviour removed to satisfy tests. Verify dependencies against the actual environment before installation.
4. Review the diff from a caller's perspective. Try an omitted input, an interrupted operation and a user with fewer privileges. Revert or narrow ineffective changes. If repeated attempts fail, reduce to a minimal reproduction and change the hypothesis.
5. Run real checks and capture results. Treat generated claims of successful execution as unverified. Preserve a concise record of technical decisions and remaining uncertainty.

## Manage long work

Use one integrated loop for coupled edits. Where delegation is available and authorised, divide independent work by file ownership and interface contracts. Give each worker only necessary context and bounded access. Assign integration to one owner. Run the combined checks after merging. Do not use agent agreement as a correctness metric.

At checkpoints retain the goal, current revision, completed cases, failing command, open decision and next experiment. Refresh changed files after resuming. Cap time, tokens, tool calls and retries to the task. Stop runaway loops on repeated identical failures or exhausted budgets. Save progress without persisting private inputs.

For recurring work, measure accepted changes, review time, defect escapes and total cost against a comparable baseline. Move stable repeated transformations into scripts, linters or tests. Retain judgement tasks for models or people, and rerun representative tasks when switching models.
