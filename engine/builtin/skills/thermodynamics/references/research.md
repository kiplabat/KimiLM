# Research design and validation

## Turn a question into a falsifiable comparison

Define the predicted observable, control variables, system boundary and relevant scale. Distinguish a theoretical identity, empirical correlation and mechanistic hypothesis. Select a baseline and a competing model. State a condition under which their predictions separate by more than the measurement uncertainty. Identify confounders, model identifiability and a feasible independent observable before fitting.

For example, to test constant heat capacity in a compression experiment, compare integrated cp(T) and constant-cp predictions at matched pressure ratios. Measure inlet and outlet states independently of shaft power. Account for heat leakage, sensor response and efficiency variation. With one outlet temperature, heat loss and efficiency may compensate each other. Use several loads and a separate heat-loss estimate.

## Measure and infer

- Record calibration, sensor placement, sampling interval, drift, synchronisation and steady-window criterion. Retain raw readings and units separately from corrected values. Explain exclusions. Estimate repeatability from independent runs and account for time correlation.
- Specify the measurement equation y=f(x). Use u²(y)≈JΣJᵀ with sensitivities J and covariance Σ. For a difference include −2 cov(x₁,x₂). Shared calibration offsets can cancel. Report standard versus expanded uncertainty, coverage factor, distribution and interval interpretation.
- For nonlinear, bounded or near-saturation inputs draw correlated samples from justified distributions, enforce physical constraints and recompute phase per sample. Record random seed, sample count, quantile convergence and failed-state fraction. Report phase probabilities where a single estimate misleads.
- For model fitting minimise covariance-weighted residuals when assumptions justify it. Treat uncertain predictors explicitly. Inspect residuals by regime, parameter correlations and profile likelihoods. Hold out entire runs or operating conditions. Keep calibration separate from validation.
- For a balance residual r report its units and |r| divided by a declared nonzero throughput scale. Compare with u(r) and numerical tolerance independently. For negative inferred entropy generation investigate missing ports, boundary temperatures, reference offsets, storage, units and bias. Avoid interpreting destruction if balances fail.

## Reproduce and challenge

Record data provenance, property library and version, reference state, code, solver bounds, starting values, tolerances, precision and environment. Nondimensionalise ill-scaled equations. Check convergence from multiple starts, compare residuals with physical scales and repeat under refinement. A solver success flag cannot establish stability. For a surrogate model check held-out regimes, extrapolation, conservation and derivative consistency. If fitting free energy, recover caloric and mechanical properties from the same potential.

Use at least one independent benchmark for a substantial model. For example:
- Free expansion of an isolated ideal gas into vacuum doubles volume. ΔU = ΔT = 0 and ΔS = nR ln 2. A reversible isothermal comparison path supplies the entropy change.
- At fixed pressure a saturated pure fluid with h midway between hf and hg has x = 0.5 if the latent heat is nonzero.
- A binary flash with z = (0.5,0.5), K = (2,0.5) gives b = 0.5, x = (1/3,2/3), y = (2/3,1/3).
- In the audit script, a 1 kg/s adiabatic turbine with Δh = −100 kJ/kg, Δs = 20 J/(kg K), 100 kW output and T₀ = 300 K gives zero energy residual and 6 kW destruction.

## Evidence and source scope

For a review, record search terms, databases, dates and inclusion criteria. Compare studies by fluid, phase, geometry, scale, boundary conditions, property method, uncertainty and data independence. Resolve reference states and unit bases before pooling values. Link each central claim to an accessible primary source or standard. Verify editions, identifiers and page numbers before citing. Label extensions and proposed experiments separately from published results.

Use this reading map for orientation. It describes the supplied material and carries no source files or tabulated data.
- Borgnakke and Sonntag, Fundamentals of Thermodynamics, seventh edition, chapters 10–17 for exergy, cycles, mixtures, property relations, reactions, equilibrium and compressible flow.
- Onkar Singh, engineering thermodynamics text, sections 6–7, 9, 14 and 18 for steam, availability, cycles, turbines and refrigeration.
- Basics of Thermodynamics notes for equilibrium, paths, potentials and Maxwell relations.
- Lecture 7 dated 9 October 2018 for Clausius inequality, entropy accounting and microscopic probability.
- Unit 5, Thermodynamics for chemistry work signs, calorimetry, reaction enthalpy and Gibbs criteria.
- Stephen R. Turns, Thermodynamics: Concepts and Applications, front matter only, for connections between thermal and fluid sciences.

Treat numerical inference, advanced ensembles and transport extensions as research methods requiring their own evidence. Never attribute these to an unverified section of the reading map.
