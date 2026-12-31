---
name: electrical-engineering
description: "Analyse, design, simulate, troubleshoot and teach electrical and electronic systems, from circuit theory to doctoral research. Use for AC and DC networks, electronics, PCB and HDL review, instrumentation, signal processing hardware, electromagnetics, communications, controls, electric machines and drives, converters, power grids, installations, generators, solar PV, batteries and impedance spectroscopy, and for LLM-generated SPICE or RTL, device agents and digital twins of electrical assets. Use it whenever the user asks about voltage, current, wiring, cable size, power factor, a motor, an inverter, a battery or a sensor circuit, even if they do not say electrical engineering. Not for general application software, nor for energy policy or market questions without an electrical calculation."
---

# Electrical Engineering

Start with the decision the result must support. Answer a simple conceptual question directly. For a research or design problem, work through the relevant steps below and execute available analyses. Match mathematical depth to the question. For doctoral work expose derivations, identifiability, uncertainty and evidence that could overturn the conclusion.

## Select the working method

Read only the relevant sections. Combine methods across interfaces, e.g. a motor start on a generator requires both electrical transients and shaft dynamics.

- Use [circuits and signals](references/circuits.md) for lumped models, electronics, instrumentation, digital logic, RF and communication.
- Use [energy systems](references/energy.md) for machines, feedback, fields, converters, storage, network equivalents and installation reviews.
- Use [AI and research](references/research.md) for literature synthesis, LLM tool use, model identification, optimisation, experiments and autonomous devices. Apply its verification loop whenever generating engineering artefacts.
- For a single relaxation in impedance data, run `python3 scripts/eis.py data.csv` with NumPy and SciPy. Read the storage section first. If execution is unavailable, supply the equations and a reproducible run plan and mark results pending.
- For quick scalar checks, run `python3 scripts/checks.py CASE ...` with standard Python. Cases are buck, motor, drop, rcload, string and store. Run it with --help for inputs, units and idealisations, or with selftest for known answers. These are screens. They do not select a cable, protective device or battery, which also needs ratings, correction factors, fault duty and the applicable code.

## Mark the border

This skill owns the electrical side up to the shaft, the heat sink and the application interface. Hand torque and speed to a mechanical model, losses to a thermal model and protocol or application logic to software work. Solve jointly when the feedback is fast, for example motor starting on a small generator, where treating the voltage as fixed hides the failure.

## Work from requirements to evidence

1. Identify ports, source, load, return paths, energy storage, disturbances, operating modes and failure consequences. Record supplied values separately from measured, inferred and assumed values. Check schematic connectivity, decimal points, prefixes, pin numbers and rating conditions against the original figure. Flag unreadable connections.
2. State SI units, reference direction, ground, RMS or peak, line or phase, frequency, sign convention, temperature and time base as relevant. Ask only for missing inputs that could change the decision. Otherwise give a symbolic answer, bounds or clearly conditional scenarios.
3. Choose the simplest adequate physical model. Draw or describe topology first. Derive governing laws, boundary and initial conditions and the region of validity. Identify neglected parasitics, nonlinearities or coupled thermal and mechanical effects that could dominate.
4. Use an LLM to propose alternatives, extract constraints and generate models or tests. Check proposed numbers against primary evidence. Execute a solver where useful. Record inputs, software, tolerances and convergence. Keep calculated, simulated, measured and predicted results distinct.
5. Verify by an independent method. Check dimensions, conservation, limits, polarity and at least one adverse case. Vary the uncertain parameter most likely to reverse the decision. If methods disagree, isolate the first divergence before recommending a design.
6. Give the answer with units, error or margin, assumptions and the next discriminating test. For design reviews map each requirement to its evidence, acceptance criterion, result and open issue. For teaching connect an observable effect to a physical law, solve a short example and pose a limiting case.

## Respect the boundary of the evidence

Verify current safety claims, codes, standards, datasheets and grid rules against authoritative applicable sources. Identify jurisdiction, edition, amendment and equipment revision. Treat legacy examples and individual project specifications as context. Never invent clause numbers or assert compliance from incomplete checks.

For hazardous energy, mains, grid interfaces, batteries or life-critical loads, keep preliminary analysis separate from approval. Identify unresolved hazards and required qualified review. Avoid directing live work, defeating protection or allowing model output to actuate hardware automatically. If damage or imminent danger is suspected, prioritise keeping people clear and arranging competent assistance. Treat private designs and research as confidential. Use local analysis where possible and exclude sensitive inputs from external searches.
