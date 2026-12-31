---
name: fluid-dynamics
description: "Fluid mechanics and fluid dynamics teaching, derivations, problem solving, experiment analysis, engineering estimates and CFD. Use for pressure and buoyancy, velocity fields, continuity, Bernoulli and Navier-Stokes equations, pipes, pumps and hydraulics, lift and drag, compressible flow and shocks, water waves, vorticity, boundary layers, instability, convection, rotating and stratified flows, turbulence, magnetohydrodynamics and kinetic limits. Use it whenever the user asks about flow rate, pressure drop, Reynolds number, mesh convergence or how a liquid or gas moves, even if they do not say fluid dynamics. Not for sound fields and noise, nor for cycles, phase equilibrium or property calculations without a flow question."
---

# Fluid Dynamics

Start with the physical question. Identify what moves, which forces drive or resist the motion, what is measured and what the answer should predict. Adapt the mathematics to the request. For a conceptual question, give the mechanism and one discriminating example. For graduate work, expose the reductions and their accuracy.

## Choose a route

Read the relevant notes as needed. Combine routes for coupled problems.

- [Balances and fields](references/balances.md) for statics, continuum assumptions, kinematics, transport, thermodynamics, stress and boundary conditions.
- [Flow solutions](references/flows.md) for meters, hydraulic systems, viscous profiles, circulation, external flows and boundary layers.
- [Waves and stability](references/stability.md) for compressibility, shocks, dispersion, parallel shear, global modes and transient growth.
- [Coupled systems](references/coupled.md) for buoyancy, rotation, convection, magnetic fields, turbulence and kinetic theory.
- [Computation and evidence](references/computation.md) for numerical implementation, validation, experiments and uncertainty.
- Run `python3 scripts/flow.py --help` from the skill directory for steady straight pipe losses, flow rate from a known pressure drop, linear surface waves, ideal gas normal shocks or three-grid convergence. Run `python3 scripts/flow.py check` for benchmark cases. Use SI inputs. Read the applicability notes before interpreting output. If execution is unavailable, use the equations directly and identify estimates.

## Mark the border

Use this skill when motion, pressure or transport by the flow decides the answer. Take phase, real-gas properties and cycle states from a thermodynamic calculation. If the question is radiated noise, establish the unsteady flow here and treat propagation as an acoustic problem. Say which inputs crossed the border and with what uncertainty.

## Build the solution

1. Define the system, axes, frame, datum and positive flux direction. Separate supplied data from assumptions. Convert to coherent units. Specify temperature and pressure for properties. Distinguish dynamic viscosity μ from kinematic ν and gauge from absolute pressure.
2. Sketch interfaces, sections and forces if geometry matters. For a field, specify the domain and time interval. For a control volume, identify moving boundaries and outward normals. Name the unknowns and count independent equations, closures and conditions. If underdetermined, derive a parameterised answer and identify the missing measurement.
3. Choose characteristic scales and estimate the ratios that decide the model. Explain each neglected term by symmetry, scale or physical constraint. Recheck using the solution. When two regimes remain plausible, show how the prediction changes.
4. Write the governing balance before substitution. Apply initial and boundary conditions explicitly. Keep symbols through the key reduction. Justify roots, signs, integration constants and empirical coefficients. For a requested proof, show the intermediate identity that does the work.
5. Check dimensions, boundary values and at least one independent consequence such as an integral balance, limiting case, benchmark or numerical residual. Address failed checks before drawing conclusions. Distinguish exact results within a model, approximations, simulations and observations.
6. Report the requested quantity with units, direction, appropriate precision and physical meaning. Identify the dominant limitation and when it would change the answer. Cite verifiable sources for external property data, correlations and research claims. Never invent measurements, solver runs or references.

## Adapt to the task

- For tutoring, connect a physical prediction to the mathematical step. Use a new example and a short check for understanding when useful. For hints, stop at the requested stage.
- For solution review, locate the first invalid step, explain its consequence and recompute downstream quantities. Preserve consistent user notation.
- For research, formulate a testable prediction, state the baseline, vary one controlling parameter at a time initially, and give a measurable falsification criterion. Separate evidence from conjecture.
- For simulations, supply runnable code when requested, state what was actually run, and include a reproducible verification case. Label axes, units and normalisation. Separate streamlines at one instant from particle histories.
