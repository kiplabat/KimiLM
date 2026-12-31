# Doctoral research workflow

Frame a bounded question with a comparator, a response, a minimum meaningful difference and a plausible competing mechanism. Separate exploratory analysis from confirmatory tests. Use a claim matrix with one row per claim and columns for source locator, method, conditions, sample size, uncertainty, contradictory evidence and inference. Distinguish a gap in retrieved evidence from demonstrated novelty.

## Design and uncertainty

- Choose the independent experimental unit before counting replicates. Randomize within blocks, balance nuisance factors and blind scoring where possible. Use factorial designs for interactions, response surfaces for curvature, mixture designs for constrained fractions and split plots for hard-to-change factors. Keep center points and independent repeats for pure error and lack of fit.
- Size the experiment using effect size, variance at the independent-unit level, power, significance and planned comparisons. Simulate hierarchical designs if needed. If variance is unknown, design a pilot and a rule for resizing. Predefine exclusions, missing values, censoring, stopping and multiplicity.
- Separate calibration, repeatability, between-batch variation and model discrepancy. For smooth y=f(x) use variance approximately JΣJᵀ with covariance in consistent units. For thresholds or nonlinear systems sample physically admissible correlated inputs, record seed, check quantile convergence and report probability of meeting constraints. Avoid double counting shared calibration errors.
- Archive data dictionary, raw-to-clean mapping, executable analysis, environment versions, seeds, convergence logs and figure provenance as appropriate. Report failed runs and null findings. In a thesis draft tie each conclusion to a figure, calculation or inspected citation, and separate implications from evidence.

## Worked patterns with illustrative data

### Crystallizer and product quality

Feed 100 kg/h solution at 30 wt% solute. Assume steady state, pure anhydrous crystals, no evaporation or entrainment and mother liquor at 20 wt%. Solve 30=C+0.20(100−C) to obtain 12.5 kg/h crystals and 87.5 kg/h liquor. Verify 70 kg/h solvent and 41.7% solute recovery. This balance leaves size distribution undetermined. Compare cooling profiles at matched final temperature and residence time. Block by feed lot, hold seeding and mixing constant, measure size quantiles and filtrate composition. Test whether changes in fines explain filtration time at equal solids loading. Revisit equilibrium if filtrate remains supersaturated.

### Annealing and mechanical response

If grain size doubles, a Hall–Petch term k/√d falls to 0.707 of its initial value for fixed k. The total yield stress need not follow that ratio. Compare specimens from independent heats, measure texture, precipitates and hardness, and test whether the slope persists after accounting for recovery. Validate a fitted relation on a withheld heat. Avoid extrapolation beyond the measured grain-size regime.

### Rare-earth XRF calibration

For repeated scans of ore pellets, use independent reference assays, blanks and matrix-matched controls. Group by parent ore, hold out a deposit for transfer claims and check concentration coverage. Compare calibrated peak regression with full-spectrum and physics-residual models. Inspect overlap and matrix-specific bias, especially near quantification limits. Report errors in concentration units and separate below-limit decisions. If only one deposit exists, limit the claim to within-deposit performance and propose an external panel.

## Source orientation

Use Perry’s Chemical Engineers’ Handbook (8th edition) for process property and equipment topics, the Handbook of Chemical Engineering Calculations for worked calculation patterns, and the available scope of Albright’s handbook preview for dimensions and transport mathematics. Use Gottstein for physical mechanisms, Callister and Rethwisch (10th edition) for processing and performance, Kakani for functional properties and tests, and the materials lecture and Malla Reddy course notes for bonding, lattice geometry and alloy fundamentals. These are bibliographic leads. Verify exact data independently. Treat modern AI procedures as a separate methodological layer.
