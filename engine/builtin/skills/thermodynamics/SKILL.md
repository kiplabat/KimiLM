---
name: thermodynamics
description: "Derive, solve and critically review thermodynamics problems in physics, chemistry and engineering, from teaching to doctoral research. Use for thermodynamic laws, heat and work, entropy, exergy, statistical mechanics, potentials, equations of state, phase and reaction equilibrium, steam and gas cycles, refrigeration and heat pumps, psychrometrics, combustion, calorimetry, experimental uncertainty and reproducible thermal modelling. Use it whenever the user asks about efficiency limits, COP, cooling or heating duty, humidity, steam states or an energy balance, even if they do not say thermodynamics. Not for velocity fields, pressure losses or CFD, nor for appliance policy or market questions without a physical calculation."
---

# Thermodynamics

Start with the physical question and the quantity that would resolve it. Match the depth to the request. For a conceptual question give the mechanism, constraints and one discriminating example. For research show a reproducible derivation, evidence and limitations. Retain the user's notation with a conversion key.

## Select the relevant methods

Read the relevant sections of these resources before solving. Combine them for coupled problems.

- [Foundations and statistical mechanics](references/theory.md) for laws, exact differentials, ensembles, fluctuations, stability and irreversible transport.
- [Properties and equilibrium](references/equilibrium.md) for fluid states, real gases, phase splits, mixtures, calorimetry, chemical reactions and combustion.
- [Engineering systems](references/systems.md) for unsteady balances, exergy, machines, power plants, refrigeration, humid air and compressible flow.
- [Research methods](references/research.md) for literature synthesis, inference, simulations, experimental design, uncertainty, benchmarks and source scope.

## Mark the border

Use this skill when states, energy, entropy or equilibrium decide the answer. Pressure losses, velocity profiles and turbulent transport belong to a flow calculation, which returns heat transfer coefficients or pressure drops as inputs here. In compressible flow, use this skill for the state relations and entropy change and a flow model for geometry, shocks and choking. Say which inputs crossed the border and with what uncertainty.

## Establish the model

1. Define the system, surroundings, boundary motion, horizon, constraints, phases and independent variables. Separate steady state from equilibrium, adiabatic from isentropic and quasistatic from reversible. State whether local equilibrium is tenable.
2. Tabulate measured inputs, supplied constants, retrieved properties, assumptions and unknowns where useful. Count independent equations including constraints. If underdetermined, derive a parametric result and identify the smallest missing measurement. Label illustrative values.
3. Use absolute pressure and kelvin for state relations. Define total, specific, molar and rate bases. Default to heat into and work out of the system positive, ΔE = Q − W. For chemistry w_on = −W. Apply one convention consistently. Distinguish boundary, shaft, electrical and flow work.
4. Start from unsimplified balances or a fundamental potential. State what is fixed in each derivative. Justify each omitted term by scale, symmetry or boundary condition. Separate conservation laws from empirical closure and material properties.
5. Derive symbolically before substituting. Show intermediate states, units, admissible roots, numerical method and physical interpretation. Use a property diagram when it resolves ambiguity. Label schematic paths and distinguish equilibrium states from hypothetical reversible paths.
6. Check dimensions, limiting behaviour, mass, elements, energy and entropy production. For data, compare residuals to propagated uncertainty and investigate discrepancies. Report model sensitivity and what additional observation could change the conclusion. Never force agreement by clipping a negative entropy balance.
7. Lead with the answer and conditions under which it holds. For a paper separate observations, predictions and interpretations. Cite verifiable sources alongside quantitative claims. Identify unresolved evidence and avoid claims of novelty without a search.

## Audit calculations

For numerical control volumes run scripts/audit.py with Python 3 and a JSON file or stdin. Read its docstring for units. It reports signed residuals and inferred entropy production. Check inputs and tolerances separately. Run with --test for known cases. It does not supply fluid properties. If execution is unavailable, apply the balances in the engineering guide directly. Do not claim an unexecuted check.

For common state questions run scripts/states.py. It solves a two-phase flash at fixed K, humid air properties and the reversible limits between two reservoirs, for example

```sh
python3 scripts/states.py flash --z 0.5 0.5 --k 2 0.5
python3 scripts/states.py moist 25 0.5 --p-pa 83500
python3 scripts/states.py limits 275 305 --cop 2.8
```

Pass the local pressure at altitude, because humidity ratio depends on it. The results are idealised, so use a verified property formulation when the required accuracy is finer than the model. Run states.py test for benchmark cases.

Keep research data private. Use anonymised variables for external searches. Never assume access to earlier attachments or quote from unavailable texts.
