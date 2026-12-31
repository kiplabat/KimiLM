# From a user need to a design

## Discover the actual job

Observe the current journey, including handoffs and workarounds. Name the actor, desired decision, source of truth, data owner and consequence of error. Separate functional rules, quality targets and externally imposed constraints. Confirm which jurisdiction, organisation or contract actually governs the project. Record unresolved conflicts with the decision owner.

Use this compact format for major work. Keep it inline for small changes.

| Need | Given, when, then | Responsible boundary | Evidence |
|---|---|---|---|
| Prevent duplicate imports | Given a committed batch whose response was lost, when the same tenant retries the same key and payload, return the original receipt once | Import service and unique storage constraint | Concurrent retry test and duplicate count |
| Protect integrity | Given the same key with different bytes, reject the request and preserve the original | Request fingerprint and transaction | Conflict test and unchanged row count |

Specify quality as stimulus, workload, environment, response and measure. For example, require 95% of searches to finish within 400 ms at 30 requests per second against one million rows on the target hardware. Treat illustrative numbers as hypotheses until agreed. Include accessibility, portability, recovery, operating cost and ease of change when material.

## Select the structure

Draw only views that settle a decision. Show actors and trust boundaries for context, components and ownership for change, a sequence for timeouts and retries, deployment nodes for capacity and failure, and data lineage for audit. Walk one failure through the views to check consistency.

Compare viable choices against the same scenarios. Reject options that violate hard constraints before applying weights. Vary uncertain weights and prototype the assumption most likely to reverse the choice.

| Candidate | Choose when | Cost to investigate |
|---|---|---|
| Module within one process | A single deployment and transaction fit the work | Coupling through shared data or imports |
| Layered application with ports and adapters | Domain rules must outlive storage, UI or model providers | Extra mapping and indirection |
| Streaming pipeline | Stages transform independent records | Ordering, backpressure and replay |
| Queue and worker | Work outlives a request or traffic arrives in bursts | Stale state, retries and poison messages |
| Independently deployed service | Ownership, isolation or scaling justifies a network boundary | Partial failure, tracing and distributed consistency |
| Local or edge execution | Offline operation, latency or privacy dominates | Resource ceilings, upgrades and device variability |

Keep related rules together and hide volatile choices behind narrow interfaces. Split a module when different callers need independent change. Introduce a pattern only after naming the recurring problem. Test a proposed boundary by replacing one adapter.

For a lasting decision record the context, alternatives, evidence, selected option, adverse consequences, owner and trigger for review. Include an exit path for vendor-specific dependencies.

## Plan and evolve

Use a throwaway prototype for uncertain usability or feasibility. Use short increments for evolving requirements. Add formal review and traceable evidence where a contract or consequence requires it. Sequence work by dependencies and risk. Identify integration points, external lead times, owners and completion criteria. Estimate ranges using comparable completed work. Include review, migration, support and recovery effort.

For legacy systems, characterise real behaviour and distinguish intended rules from bugs. Introduce a compatible seam, route a small cohort, compare results without duplicating writes, reconcile mismatches and switch ownership once. Remove the old path after consumers migrate and the rollback window closes. Reassess priorities using user outcomes, lead time, rework, escaped defects and recovery time. Avoid using generated line counts as productivity evidence.
