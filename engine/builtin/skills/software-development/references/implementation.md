# Implement a vertical slice

## Core behaviour

Trace the input domain, representation, transformation, output and failure semantics. Choose types for nullability, precision, ranges, units and time zones. Use explicit state transitions for workflows. Verify illegal transitions fail without partial writes. Keep domain calculations independent of storage and transport. Prefer composition when variants change independently. Use inheritance only when a subtype preserves its caller's contract.

Choose algorithms by input size, distribution, update frequency, ordering and memory. State time and space bounds for the important operation. Check empty, singleton, duplicate, skewed and maximum inputs. Compare an optimised version with a simple reference over small generated cases. Profile representative data before introducing caching, parallelism or native code.

## Interfaces and persistence

- Specify request, success, partial failure, status, validation, compatibility and pagination. Define stable ordering with a unique tie breaker. Check access per object and operation on the server. Validate at trust boundaries, use parameterised queries and encode output for its destination.
- Model real entities and cardinalities first. Map to keys, relationships, constraints and transaction boundaries. Choose indexes from observed query plans and write costs. Keep one authoritative owner per fact. Document any deliberate duplication and reconciliation rule.
- Protect concurrent writes with a constraint, atomic conditional update or suitable isolation. For retries, scope keys by caller and operation, bind to a payload fingerprint and store the result atomically. Handle in-flight requests explicitly. Use a durable outbox for events coupled to a commit and deduplicate consumers.
- Propagate deadlines and cancellation. Retry transient, safe operations with bounded backoff and jitter. Limit queue depth and concurrency. Define overload behaviour and surface permanently failed jobs for controlled replay.
- Evolve persisted schemas in stages. Add compatible fields, deploy tolerant readers, backfill resumably, reconcile counts and values, switch readers, then retire old fields after the compatibility window. Rehearse recovery on disposable data.

## Adapt to the runtime

| Surface | Implementation and test focus |
|---|---|
| Web, mobile and desktop | Walk a complete user task. Include loading, empty, denied, offline, error, retry and success states. Check keyboard navigation, focus, screen reader labels, contrast, scaling, touch targets and persistence after interruption. Verify on available devices or state the emulation limits. |
| Command line and libraries | Separate machine output from diagnostics. Specify exit codes, stable public signatures and examples. Make destructive bulk operations previewable. Exercise a clean install and a downstream caller. |
| Devices and embedded systems | Probe supported capabilities and driver versions. Isolate hardware behind an adapter. Bound timing, memory and power. Exercise disconnect, stale input, cancellation, restart and safe fallback in simulation before authorised hardware trials. Read back actual device state. |
| Scientific software | Define units, coordinate conventions, precision and valid ranges. Check analytic limits, conservation, convergence and independent reference values. Justify absolute and relative tolerances near zero and at scale. Preserve seeds, data versions and hardware details. Separate numerical verification from empirical validation. |

For example, in a sensor pipeline retain raw value, unit, timestamp, calibration revision, device ID and quality flag. Treat missing readings separately from zero. Replay out-of-order and duplicate readings, apply calibration once, and trace an aggregate back to the original observations.
