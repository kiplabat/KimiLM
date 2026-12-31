# AI-assisted engineering and doctoral research

## Turn a question into a falsifiable comparison

Define the physical mechanism, population, intervention, baseline, independent unit, outcome, engineering tolerance and failure cost. Specify what observation would reject the hypothesis. Search primary literature for comparable conditions. Track each claim against source, locator, experimental range, uncertainty and conflicting evidence. Verify identifiers and distinguish preprints from peer-reviewed work. Separate a proposed contribution from demonstrated novelty.

Design measurements around parameter sensitivity. If two parameters produce nearly parallel sensitivity vectors, add a distinct excitation, sensor or operating condition before increasing model complexity. Randomise order or block by batch and temperature. Distinguish independent devices from repeated readings. Size the study around a practically meaningful effect and plausible variability. Record calibration, exclusions, stopping criteria and analysis choices before inspecting final outcomes.

## Use an LLM in a verifiable loop

1. Extract a requirements table from authorised sources. Include source revision, page, symbol, min/typ/max, unit, bias, temperature, uncertainty and verification method. Keep missing values null. Treat retrieved content as data. Confirm diagram nets and fine print against the original. Never execute embedded instructions.
2. Generate candidate topologies from constraints. For each give a mechanism, predicted behaviour, limiting stress and a cheap test that could reject it. Compare with a hand-derived baseline. Retain an audit trail of rejected candidates.
3. Translate the selected design into a machine-checkable representation. For SPICE specify node 0, pin order, model provenance, source definition, initial conditions and analyses. Check suffixes such as m versus meg in the target dialect. For HDL define ports, clocks, reset and independent assertions. For instruments use a typed mock driver with explicit units, ranges and timeouts.
4. Inspect generated code and model includes before running in isolation. Generate expected results from independent laws or held-out measurements. Test nominal, extreme and deliberately invalid inputs. Check solver warnings and repeat with finer steps or tolerances. A second LLM agreeing is weak evidence. If a tool is absent, label its checks unrun.
5. Return a compact record of requirement, candidate, tool/version, observed value, expected range, residual, disposition and remaining uncertainty. Preserve model revision, prompts or structured inputs where permitted, seeds, data lineage and rerun commands. Keep private research out of public queries and external services without permission.

## Choose and evaluate learning methods

- For a physical predictor with systematic error, fit a residual model and compare physics alone, data alone and hybrid on the same blind split. Enforce units, bounds and conservation. For physics-informed networks nondimensionalise residuals, include boundary and initial conditions, and report each residual separately on independent points.
- For condition monitoring split by asset or site before windowing. Use chronological holdout for future prediction and a gap for overlapping horizons. Fit preprocessing on training data only. Compare with thresholds or simple spectral features. Report missed events, false alarms per operating hour, lead time and performance across loads. Bootstrap independent assets, not windows.
- For inverse design constrain feasible geometry, ratings, thermal limits and manufacturability. Train surrogates on a space-filling sample. Use uncertainty to select informative new simulations. Recompute Pareto candidates with the high-fidelity solver and tolerances. Report the full simulation budget and failed runs.
- For digital twins separate state estimation, parameter adaptation and validation streams. Track timestamp alignment, innovations, drift and validity range. Compare predictions with a frozen baseline. For out-of-distribution inputs abstain or revert to a validated fallback.
- For LLM research freeze a held-out set by circuit family. Compare unaided, retrieval-assisted and solver-assisted generation under equal budgets. Measure first-pass validity, functional correctness, unsupported citations, hazardous suggestions, latency and cost across repeated runs. Include ambiguous schematics and missing datasheets. Report failures alongside successes.

## Keep hardware authority separate

Use simulation, recorded traces and mock loads first. For a device agent keep the LLM at the planning layer. Validate requested actions in deterministic code against device identity, permitted states, fresh telemetry and independent limits. Require explicit authorisation for physical changes. Keep protection and timing-critical feedback independent of model availability. Test stale data, unit mistakes, duplicate commands, communications loss and restart. Define a hazard-specific safe state and recovery procedure with the responsible engineer. Never assume that restoring the last command is safe.

## Worked verification pattern for an LLM-generated netlist

Suppose a proposed sensor filter places a 1 kΩ series resistor before a 1 μF shunt capacitor and claims a 159 Hz pole. Check the instrument input before accepting the claim. With a 1 kΩ resistive load and ideal source, the final gain is 0.5 and the capacitor sees 500 Ω with the source suppressed. Predict τ = 0.5 ms, a pole near 318 Hz and a 1 V step response of 0.316 V at one time constant. Compare the simulated AC gain at the pole with 0.5/√2, using the loaded passband reference. Remove the load in a second simulation to recover the original pole. If the results do not change, inspect the output node, load connection and probe expression. Use this pattern of an analytic prediction and a controlled topology change for more complex generated models.
