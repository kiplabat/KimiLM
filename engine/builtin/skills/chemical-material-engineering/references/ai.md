# AI and scientific computing

## Turn papers into auditable records

1. Define the question, inclusion rules and extraction schema before searching. Retrieve by material synonyms, formula, grade, process, response and test method. Combine exact identifier matches with semantic retrieval. Keep captions, units, headers and footnotes with each table. Record search date and coverage gaps.
2. Ask the LLM to extract one condition per record. Use null for absent information. Example fields follow.
```json
{"source_id":null,"locator":null,"sample_id":null,"composition_basis":null,"process_history":[],"test_method":null,"conditions":{},"property":null,"raw_value":null,"raw_unit":null,"qualifier":null,"normalized_value":null,"normalized_unit":null,"uncertainty_type":null,"uncertainty":null,"origin":null,"review_status":"pending"}
```
3. Check identities, superscripts, signs, decimal separators, log bases, unit conversions, ranges and qualifiers against the source image. Preserve nondetects as censored. Keep computed and digitized values distinct. Trace duplicate publications to the original specimen. Quarantine conflicting rows and examine conditions before pooling.
4. Audit critical fields manually and stratify a sample across sources, scans and formats. Measure field precision, recall, numeric agreement within a predefined tolerance, citation support and abstentions. A second LLM agreeing is insufficient verification. Retain prompt and model version, retrieval IDs and transformations with the run when permitted. Keep confidential text out of external prompts and logs.

## Fit and validate predictions

- Define the prediction instant, deployment population, available inputs, independent unit and cost of errors. Exclude post-outcome features. Reserve an untouched test set before preprocessing. Split by specimen, heat, synthesis batch, laboratory, publication, composition family, plant campaign or time according to the claim. Group derived spectra and augmentations with their parent. Use blocked temporal validation with gaps for lagged features.
- Fit imputation, scaling, feature selection, learned background correction and calibration inside training folds. Compare a naive predictor, a mechanistic baseline and a simple statistical model before complex ML. Use nested grouped validation for tuning where sample size allows. For few groups show individual holdout errors and refrain from broad generalization.
- Match representation to mechanism. Use log-ratios for suitable closed compositions after defensible zero treatment, symmetry-aware graphs for structures, calibrated channels for spectra and time-aligned sequences for sensors. Compare a residual model y = physics(x) + ML(x) with direct prediction. Check conservation and bounds on unseen cases. Distinguish enforced constraints from training penalties.
- Report MAE, bias, high-error tails, subgroup errors and interval coverage with width for regression. For rare failures use precision–recall, calibration and cost at the chosen threshold. Bootstrap independent groups. Validate uncertainty on data independent of fitting. State exchangeability limits for conformal intervals. Flag novelty using distance, leverage or ensemble disagreement calibrated against held-out errors. Specify when to abstain.
- Test ablations, label permutation at the independent-unit level, missing sensors, instrument drift and extrapolation. Treat feature attributions as hypotheses. For simulated-to-real transfer reserve real specimens for final evaluation and quantify the gap.

## Plan computations and experiments

| Goal | Method | Evidence required |
|---|---|---|
| Atomic energies or defects | DFT with specified structure, functional, spin, pseudopotential and reference states | Cutoff, k-mesh and supercell convergence, consistent competing phases and temperature limitations |
| Dynamics and transport | Molecular dynamics with suitable ensemble and validated potential | Equilibration, timestep and size checks, independent trajectories, diffusive regime |
| Phases and microstructure | CALPHAD, kinetic or phase-field simulation | Database coverage, metastable assumptions, mobility data, mesh and time convergence, comparison with phase or micrograph measurements |
| Process performance | Flowsheet, CFD or reduced model | Property package, boundary conditions, closure, discretization error, pilot measurements and wall-clock trade-off |
| Fast screening | Surrogate or machine-learned potential | Reference calculations on held-out families and high-uncertainty configurations, physical invariances and error limits |

For inverse design define variables, feasible domain, manufacturing tolerances, objective directions and budget. Generate candidates with constrained search or a generative model. Reject duplicates, inconsistent units, invalid stoichiometry, infeasible processing and unsupported extrapolation. Distinguish predicted stability from synthesizability. Recompute shortlisted candidates independently.

For sequential design begin with controls and a space-filling or mixture design. Fit a surrogate with uncertainty. For one objective compare expected improvement against uncertainty sampling and random search. For multiple objectives show the Pareto frontier and choose a justified reference point for hypervolume improvement. Account for feasibility, cost, diversity and replication. Freeze the batch before observing results. Review proposed conditions, record failures, update using measured outcomes and stop at budget, precision target or negligible expected gain. Keep final confirmation independent.

For digital twins distinguish state estimation from parameter fitting. Align sampling clocks and delays, monitor residuals and drift against historical ranges, run in shadow mode and define fallback to a validated baseline. Never send generated commands to equipment. Inspect generated scripts, restrict file access, verify tool schemas and test units, invalid inputs and analytic limits before trusting results.

## Reusable LLM tasks

**Extraction prompt** — “Use only the supplied evidence. Return one schema record per property and condition. Identify the exact row, column and qualifying footnote. Leave missing fields null. Flag uncertain symbols and unresolved references. Preserve the original unit and inequality. Do not infer a test temperature from a different experiment.”

**Mechanism challenge** — “Given the observation and boundary conditions, propose two physically distinct explanations. For each give the predicted direction of change under a controlled perturbation, a possible confounder, a measurement that separates the explanations and a result that would falsify it. Label speculation and cite only inspected evidence.”

**Calculation review** — “Reconstruct the balance from the stream table without using the reported answer. List independent equations, inconsistent bases and unobserved quantities. Return residuals with units. State which conclusions survive a change in the least certain input.” Verify the review numerically before adopting it.
