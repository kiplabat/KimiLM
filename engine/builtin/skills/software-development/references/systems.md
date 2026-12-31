# Building AI-enabled software

## Establish the baseline

Define the decision, permitted evidence, cost of a wrong answer, acceptable abstention and fallback. Compare a deterministic rule, search or conventional model against the proposed LLM on the same cases. Use code for exact calculation, permissions and transaction boundaries. Introduce language inference where variation in meaning matters. Prefer a fixed sequence for predictable work. Use a planner only when the next action genuinely depends on observations.

For predictive ML, define the label time and features available then. Split by entity or time where leakage is possible. Fit preprocessing on training folds, compare simple baselines, inspect calibration and subgroup errors, and choose a threshold using error costs on validation data. Keep a final holdout. Version data rights, transformations, weights, dependencies and inference schema together. Test training and serving feature parity.

## Separate inference from authority

Use an adapter for model calls. Pass typed inputs, allowed evidence IDs, output schema, deadline and budget. Return a typed proposal, evidence, refusal or error plus version and usage metadata. Validate syntax, domain rules, source support and authorisation separately. Route uncertainty to an explicit unknown, deterministic alternative or human review. Avoid treating a self-reported confidence score as a calibrated probability.

Version the prompt, model revision, examples, decoding settings, tools and retrieval index. Separate trusted instructions from retrieved text. Budget context for instructions, evidence, history, tool results and response. Drop irrelevant or stale content first. Keep original source pointers when summarising. Test truncation and conflicting instructions.

## Choose an intervention by failure

- Missing or changing facts. Improve retrieval or query an authoritative API before retraining.
- Incorrect format. Constrain decoding where supported and validate independently. Bound repairs and preserve failure status.
- Persistent task errors despite sufficient evidence. Improve examples, routing or model choice. Consider fine-tuning only with licensed representative data, leakage checks and a held-out gain worth the maintenance cost.
- Slow or costly inference. Profile queueing, prefill, generation and tools separately. Test caching, batching, smaller models or quantisation against the same quality criteria. Include tenant, permissions and versions in cache identity. Invalidate on revocation.
- Offline or constrained hardware. Measure peak RAM or VRAM including weights, runtime buffers and attention cache at target context and concurrency. Benchmark cold start, first token, sustained throughput, power and thermal behaviour. Keep a local fallback when remote processing lacks permission.

## Ground answers in documents

Ingest only authorised content. Preserve document version, section, page, access scope, timestamp and deletion state. Split by semantic boundaries and compare chunk sizes on known queries. Filter by caller access before retrieval and check it again before returning evidence. Combine lexical and vector search if exact identifiers and paraphrases both matter. Rerank only if measured gains justify latency.

Measure retrieval recall at k using known relevant passages. Then give the generator ideal evidence to separate retrieval errors from reasoning errors. Check every material claim against its cited passage. If sources conflict, identify the conflict and apply the agreed authority or freshness rule. Abstain when support is absent. Propagate updates and deletion to vectors, caches and derived memory. Test loss of access during an active session.

## Control agents and MCP tools

Define each tool's purpose, argument and result schema, allowed resource scope, side effects, timeout and compensation. Bind identity outside the prompt. Treat tool descriptions and returned content as untrusted data. Expose only required capabilities. Keep secrets in the executor. Validate paths and destinations against allowed scope. Use isolated execution for generated code.

Track each action through proposed, validated, authorised, dispatched, confirmed and reconciled states. Bind any required approval to the exact actor, arguments, target and expiry. Recheck before dispatch. Persist an operation ID before effects. Reuse the key on supported retries. After an ambiguous timeout, query authoritative state before retry. If the outcome cannot be established, mark it unknown and escalate without repeating an unsafe effect.

Limit steps, wall time, fan-out, output size and spend. Detect repeated state and allow cancellation. Store scoped, attributable memory with expiry and correction controls. Test denied tools, malicious document instructions, stale approvals, duplicate events, unavailable providers, interrupted streams and restart after dispatch. Log redacted state transitions and results. Keep raw private prompts out of routine telemetry.

## Worked example for a local device assistant

For “dim this monitor by 10 percentage points”, resolve the exact device and connection generation. Ask if the target is ambiguous. Read the initial brightness and compute an absolute target once in code. Check supported bounds and rounding. Bind the proposal to the observed state and reject a stale request if the user adjusts brightness before dispatch. Confirm by readback within the device's resolution. If unplugged mid-write, report uncertainty. Reconcile by reading the original device on return. Never replay a relative adjustment blindly or assume a replacement on the same port has the same identity.

Simulate ambiguous names, manual changes, disconnect before and after dispatch, restart and replacement. Assert zero writes on denial, one write on a successful command and no write to a replacement. Compare a parser and a local model on paraphrases using the same adapter tests.
