# Coupled systems and numerical verification

## Thermal and fluid systems

1. Define control surfaces, storage, mass streams, work and heat signs. Close mass and energy balances before selecting correlations. Use absolute pressure and temperature for property relations. Record property source, phase and evaluation state. Check entropy generation and achievable efficiency.
2. For pipe networks solve continuity and pressure balance with elevation, velocity, distributed and minor losses. Use a consistent Darcy or Fanning convention. Check Reynolds number, roughness, compressibility and transients. Intersect pump and system curves. Evaluate suction conditions against vapour pressure and supplier NPSH requirements across the duty envelope.
3. For heat transfer construct a resistance network including contact, fouling, fins and radiation where relevant. Check correlation geometry, range and boundary conditions. For transients justify lumping by internal versus external resistance or resolve gradients. For exchangers close both stream duties and check temperature approach before using corrected log mean difference or effectiveness–NTU.
4. Couple losses to temperature, expansion, clearances and material properties. Iterate until interface heat flows and temperatures agree within specified tolerance. For appliances compare energy per service delivered under equivalent ambient, load and cycling conditions.

## Mechanisms, vibration and drives

- Count independent freedoms, close kinematic loops and identify singular configurations. Differentiate constraints for velocity and acceleration. For robotics map joint rates through the Jacobian and loads through its transpose. Check workspace, inertia, collision, torque and duty.
- Assemble Mq̈+Cq̇+Kq=f(t) about a stated equilibrium. Distinguish rigid modes, damped free frequencies and forced peaks. Compare mode shapes, participation and excitation orders over run-up and coast-down. For rotors include support stiffness, imbalance and gyroscopic effects where significant. Distinguish source, transmission path and receiver before recommending isolation.
- For electric machines build the load torque–speed envelope including inertia, friction, startup and regenerative limits. Map copper, core, mechanical and drive losses to thermal paths. Check air gap under eccentricity, expansion and rotor deformation. Compare torque ripple harmonics with structural modes and verify losses across the duty cycle. Include winding and magnet temperature constraints when applicable.
- Identify states, inputs, outputs, disturbances and delays. Check observability, controllability, saturation and stability under uncertainty. Compare controllers using settling, overshoot, tracking error, disturbance rejection and effort. Include sampling, quantization, anti-windup and sensor failure. Progress from simulation to controlled bench validation with independent protective limits.
- Specify sensor range, bandwidth, mounting, calibration, anti-alias filtering, clock alignment and record duration. Resolve spectral spacing 1/T from duration T. Check leakage, window amplitude scaling and order tracking for changing speed. Validate identified dynamics on a separate excitation record.

## Simulation protocol

| Stage | Required checks |
|---|---|
| Definition | Specify quantity of interest, target accuracy, baseline, domain reduction, symmetry and measured boundary data. |
| FEA | Select beam, shell or solid by load path and through-thickness gradients. Verify element order, locking, contact, preload, rigid modes, reaction balance and energy. Assess large motion, plasticity and imperfections. Do not interpret a divergent point stress as a converged failure load. |
| CFD | Select regime, turbulence and wall treatment with compatible near-wall resolution. Check inlet development, outlet influence, mass and energy imbalance, monitored quantities and time averaging. |
| Coupling | Match interface units, frames and signs. Check transferred force, work or heat conservation. Compare one-way and iterated coupling if feedback could change the decision. |
| Refinement | Refine mesh and time separately, preferably across three systematic levels. Compare the same physical quantity at matched locations. Report trends and relative or absolute change near zero. Use extrapolation only with credible asymptotic behaviour. |
| Validation | Compare to independent measurements with uncertainty at matched conditions. Plot residuals against load, speed or temperature. Keep calibration cases separate. Bound the supported operating range. |

For unavailable solvers give executable setup where possible, input checks, predicted trends and acceptance tests. Label unrun analyses.
