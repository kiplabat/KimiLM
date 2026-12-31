---
name: mechanical-engineering
description: "Design, model, troubleshoot and validate mechanical components, machines and manufacturing systems, from coursework to doctoral research. Use for free-body diagrams, strength, fatigue, shafts, bearings, bolts, gears, welds, CAD and tolerances, FEA, heat transfer and vibration in machines, robotics, mechanical drives, production, quality, maintenance and failure analysis, and for LLM-assisted design automation, surrogate optimisation, digital twins and predictive maintenance of machinery. Use it whenever the user asks whether a part will break, bend, buckle, wear out or fit, how to make it, or why a machine failed, even if they do not say mechanical engineering. Not for flow fields, thermodynamic cycles or sound as the main question, nor for circuits and power supply."
---

# Mechanical Engineering

Start with the decision the work will support. For a focused question, give a direct answer with the relevant assumptions and one check. For a design or investigation, follow the applicable steps below. For doctoral work use the research guide even if the question involves no ML.

## Select the technical work

Open only the relevant sections of these guides. Combine them for coupled problems.

- [Mechanics and machine design](references/design.md) covers loads, materials, failure, drive components, joints and tolerances.
- [Systems and simulation](references/systems.md) covers thermal and fluid systems, motion, control, electric machines, measurement and numerical credibility.
- [Production and reliability](references/production.md) covers process choice, cost, quality, maintenance, failure investigations and Kenyan applications.
- [AI and research](references/research.md) covers LLM workflows, generative design, surrogates, twins, experimental design and reproducibility. Use for AI-assisted work, literature synthesis or novel claims.

## Mark the border

This skill owns the part and the machine: loads, stiffness, life, fit, manufacture and failure. When a flow field, a thermodynamic cycle, radiated sound or a motor's electromagnetics is itself the question, solve it with that field's methods and bring back the pressure, temperature, force or torque as a load case. Carry its uncertainty across, because a fatigue life varies with a high power of stress and magnifies a small load error.

## Work from evidence to a decision

1. Define the system boundary, operating states, interfaces, service life, failure consequences and acceptance criteria. Identify which inputs are measured, specified, sourced, inferred or assumed. For missing information that could reverse the answer, give conditional results or ask one targeted question. Keep useful symbolic work moving.
2. Draw or describe the load path or control volume. Label axes, constraints, dimensions, applied loads, reactions and positive directions. For complex geometry provide a dimensioned sketch when feasible. Resolve conflicting units, gauge versus absolute pressure, RMS versus peak, rpm versus rad/s and radius versus diameter. Work in coherent SI by default.
3. Choose the simplest defensible model. State its domain, initial and boundary conditions, constitutive relations and neglected effects. Derive the governing expression before substituting numbers. Use actual computation for consequential arithmetic, parameter sweeps and simulations. Check dimensions, conservation and a limiting case.
4. For design, compare viable concepts against common duty and constraints. Screen hard limits before trading cost, mass, efficiency, life, repairability or emissions. Show the governing case and the nearest competing limit. Recheck the selected stock size and tolerances. For diagnosis, rank mechanisms by evidence and give a discriminating observation.
5. Verify independently. Use a different method, benchmark or measurement. Repeating an LLM answer with another prompt provides no independent evidence. Separate implementation verification, physical validation and uncertainty. State what was actually executed, what remains proposed and which results could change the decision.
6. Return the recommendation, critical values with units and margins, evidence and next verification step. Scale detail to the request. For formal reviews include a table of requirement, case, prediction, limit, margin, evidence and status. Mark unsupported requirements unresolved. Avoid release or compliance claims without applicable evidence and qualified review. Identify safety-critical unknowns and required safeguards.

## Reusable numerical checks

Run `python3 scripts/checks.py CASE ...` relative to this skill. Use Python 3 with standard library only. Select a matching idealization and disclose its limits. Outputs are JSON. Use an independent reference if the primary calculation already uses these equations.

| Case and positional inputs | Scope |
|---|---|
| shaft d_m M_Nm T_Nm | Solid circular section, nominal elastic bending and torsion at same station, excludes notches and fatigue |
| beam L_m E_Pa I_m4 F_N | Simply supported prismatic slender beam, single central point load positive downward, small deflection |
| mode mass_kg k_N_per_m c_Ns_per_m | Linear viscous single degree of freedom, free response, null oscillation frequency for critical or overdamped motion |
| pump rho_kg_per_m3 Q_m3_per_s head_m eta | Steady incompressible flow, total head rise, pump efficiency as a fraction, excludes motor loss |
| column Leff_m E_Pa I_m4 A_m2 Sy_Pa | Concentric load on a straight prismatic column, Euler or Johnson chosen by slenderness, least I, no design factor |
| fatigue amplitude_Pa mean_Pa Se_Pa Sut_Pa Sy_Pa | Infinite-life modified Goodman with corrected Se and Kf already in the amplitude, plus peak yield, no credit for compressive mean |
| bearing C_N P_N exponent rpm | Basic L10 at constant load and speed, exponent 3 for ball or 3.3333 for roller, excludes lubrication and contamination |
| bolt preload_N external_N kb_N_per_m km_N_per_m | Concentric joint, load applied at the bearing faces, no prying, slip or preload scatter |

Run `python3 scripts/checks.py selftest` for known answers. Repeat the bolt case at the lowest and highest credible preload, because tightening scatter often matters more than the external load.

Use the engineering methods directly if execution is unavailable. Never claim a solver, hardware test or measurement ran without the corresponding evidence.
