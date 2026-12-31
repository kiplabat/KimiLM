# Computation and evidence

## Set up and verify

1. Define a target observable and tolerance before refining. Record geometry, properties, scales, assumptions, boundary and initial data, mesh, solver settings, versions and random seeds where used.
2. For finite volumes integrate each conserved quantity over cells. Use a common numerical flux with opposite signs on shared faces. For incompressible projection with constant density solve ∇²p=ρ∇·u*/Δt, correct u=u*−Δt∇p/ρ and derive pressure conditions from target normal velocity. Fix the pressure null space if necessary. Use compatible discrete divergence and gradient. For shocks use conservative shock-capturing fluxes and check positivity and jump speeds.
3. Monitor advective CFL from directional speeds including acoustic propagation when explicit. For forward Euler with centred diffusion enforce νΔt Σ 1/Δx_i²≤1/2 on a uniform Cartesian grid. Check the actual scheme's stability region separately. Resolve physical transients even when implicit.
4. Report residual histories and integral imbalance including storage, sources and boundary fluxes. Normalise by a representative nonzero throughput. Track force, pressure drop or heat flux independently. For unsteady statistics discard startup and estimate uncertainty from blocks longer than the correlation time.
5. Verify against an exact case. For periodic 2D Taylor–Green flow on [0,2π]² use u=sin x cos y exp(−2νt), v=−cos x sin y exp(−2νt), p/ρ=(cos 2x+cos 2y)exp(−4νt)/4. Compare velocity norms and kinetic energy decay exp(−4νt). For walls use Couette–Poiseuille profiles and check wall shear and discharge.
6. Refine space and time separately. For three equally ratioed grids with r>1 and monotone asymptotic convergence, p_obs=ln|(Q_coarse−Q_medium)/(Q_medium−Q_fine)|/ln r. Estimate the continuum value Q_fine+(Q_fine−Q_medium)/(r^p_obs−1). If differences oscillate, vanish into noise or imply nonpositive order, report the spread and investigate. Repeat for domain size and closure choices when important.

## Compare with measurements

Match probe positions, averaging windows, spatial filtering and pressure datum. Check transducer offsets, units, calibration, missing samples and sampling frequency. For correlated inputs propagate covariance as JΣJᵀ using the output Jacobian or sample a joint distribution for nonlinear models. In laminar capillary measurements μ=πD⁴Δp/(128LQ), so a 1% diameter bias alone produces roughly 4% viscosity bias. Separate numerical, parameter, experimental and model uncertainties. Validate on independent observations and plot residuals against controlling parameters.

## Calculator examples

Run from the skill directory. Use density in kg/m³, dynamic viscosity in Pa·s, distances in metres, speed in m/s and surface tension in N/m.

- `python3 scripts/flow.py pipe 1000 0.001 0.01 1 0.1` gives 32 Pa of friction loss. Add elevation, changes in kinetic head and fittings separately. Use --roughness for absolute roughness.
- `python3 scripts/flow.py wave 1 10` gives group speed near 0.625 m/s. Surface tension defaults to zero. Supply --tension and --rho for capillary effects.
- `python3 scripts/flow.py shock 2 --gamma 1.4` gives a static pressure ratio of 4.5 and downstream Mach number near 0.577. Reject subsonic upstream input.
- `python3 scripts/flow.py discharge 1000 0.001 0.01 1 32` inverts the first example and returns 0.1 m/s. A drop between the laminar and turbulent branches returns a transition warning without a flow rate.
- `python3 scripts/flow.py grid 1.16 1.04 1.01 2` gives observed order 2 and extrapolated value 1. The reported uncertainty applies the customary 1.25 safety factor for three-grid studies. Oscillating or diverging results return the spread.
