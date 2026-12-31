# Research design and reproducibility

## From mechanism to evidence

Define the estimand with medium, frequency, spatial region and operating condition. Specify a practical effect size and a failure criterion before fitting. For each hypothesis record the mechanism, predicted dependence, competing mechanism, independent intervention and measured outcome. Separate exploratory findings from confirmatory tests.

Example question — does a controller suppress a 100 Hz fan tone across a seated listening region? Fix fan speed, log a tachometer reference, randomise control state in paired blocks and sample independent head positions. Hold out positions from controller tuning. Define positive reduction as 10 log10(Σw_i p_off,i²/Σw_i p_on,i²) for the same band and spatial weights. Report worst-position amplification, sidebands, broadband change and drift. A reference microphone near the source tests whether the fan itself changed. A local null that moves with the error sensor undermines a claim of global suppression.

Identify the experimental unit. Repeat across independent runs, rooms, devices or listeners as appropriate. Overlapping FFT frames from one recording are dependent. Use pilot variance and a target detectable change to plan replication. Account for repeated measures with paired inference, hierarchical models or cluster resampling. Specify exclusions, multiple comparisons and missingness. Preserve null results.

## Model selection and validation

| Question | Starting model | Failure check |
|---|---|---|
| Isolated cavity resonance | Analytic modes or modal expansion | Compare shapes as well as frequencies, extend modal cutoff |
| Irregular cavity or elastic coupling | FEM with explicit boundary impedance | Refine mesh near gradients and interfaces, inspect eigenpair residuals |
| Exterior radiation | Outgoing Green function or BEM | Test range, singular quadrature and spurious interior resonances |
| Transient diffraction | FDTD or time-domain FEM | Check dispersion, boundary return times and time-step convergence |
| High-frequency reflections | Image sources or ray tracing | Test scattering, ray count and diffraction sensitivity |
| Many overlapping structural modes | Statistical energy analysis | Verify modal overlap, subsystem coupling and power balance |

For a homogeneous Helmholtz problem −∇²P−k²P=s, test against conjugate v and integrate by parts. The volume terms are ∫∇v*·∇P−k²∫v*P. The boundary term is −∫v*∂nP. Substitute the impedance condition before discretising. For a rigid closed cavity solve Kφ=k²Mφ and identify the constant zero mode. For dissipative boundaries inspect complex eigenvalues under the chosen time convention.

Resolve the shortest wavelength in every material, including shear or flexural waves. For low-order elements start with roughly ten cells per wavelength and refine until the reported observable stabilises. For a standard second-order rectangular explicit wave stencil enforce c_max Δt √(Σ1/Δx_i²)≤1 with margin. Derive the proper bound for other schemes. Run at least three resolutions when estimating order. For a constant refinement factor r and successive scalar results q1,q2,q3, estimate order ln| (q1−q2)/(q2−q3) |/ln r only under consistent asymptotic convergence. Vary domain extent and absorbing layer separately. Compare a simple analytical solution, then independent measurements. Do not confuse solver convergence with physical agreement.

## Inverse problems and uncertainty

Fit y=H(θ)+ε in the measured domain. Choose complex response when phase is reliable. Weight residuals by inverse error covariance. Inspect sensitivity columns, parameter correlations, singular values and profile likelihoods. A single diffuse decay constrains total absorption and cannot uniquely identify every surface. Add independent geometries or impedance measurements. State bounds and regularisation and show their influence. Hold out complete conditions. For machine learning split by room, subject, device or session before segmentation, fit scaling on training data only and compare with a physical baseline.

For y=g(x) propagate u²(y)≈JΣJᵀ with J the local gradient. Keep common calibration terms correlated. For f=c/(2L), independent relative standard uncertainties combine in quadrature. At c=343±1 m/s and L=5.00±0.02 m, interpreted as standard uncertainties, f=34.30±0.17 Hz before boundary-model error. For near cancellation, censored observations or nonlinear transformations sample joint inputs within physical bounds, record seed and sample count, and check quantile stability. Report interval type, coverage assumptions, systematic effects and model discrepancy separately.

## Research record and reading guide

Save input provenance, instrument settings, geometry, environmental conditions, calibration, preprocessing order, software versions, random seeds, units, residuals and acceptance tests with authorised research outputs. For a review specify question, search terms, databases, dates, inclusion criteria and reasons for exclusion. Extract medium, scale, boundary conditions, instrumentation, uncertainty and limitations for each paper. Reconcile definitions before comparing estimates. Label a research gap provisional until the search supports it.

Use these bibliographic leads for deeper work. Verify any specific quotation, equation number or page against an accessible edition. Apply current evidence for standards and product claims.

- Acoustics I: fundamentals, lecture slides. Trace the route from basic field equations to wave types, moving sources, diffraction and signals. Confirm authorship before formal citation.
- Jacobsen, Poulsen, Rindel, Gade and Ohlrich, Fundamentals of Acoustics and Noise Control, DTU Note 31200 (2011). Chapters 2–6 connect hearing and rooms with absorption, insulation and structure-borne sound.
- F. P. Mechel, ed., Formulas of Acoustics, second edition. Consult A–F for conventions and fields, G–M for treatments and guided sound, N–R for flow, computation, solids and ultrasound.
- D. R. Raichel, The Science and Applications of Acoustics, second edition. Follow vibration and instrumentation through underwater sound, ultrasonics, musical instruments and nonlinear propagation.
- F. Alton Everest and Ken C. Pohlmann, Master Handbook of Acoustics, fifth edition. Chapters 10–17 cover interference, decay, modes, diffusers and noise control. Chapters 18–26 address rooms, measurement and auralisation.
- BAUX, The Book of Acoustics. Use the sections on measurement, placement and workplaces for design questions. Verify performance with independent measurements under the intended mounting conditions.
