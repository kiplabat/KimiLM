---
name: acoustics
description: "Research, teaching and engineering in acoustics, sound and vibration. Use to derive wave equations, model radiation and propagation, diagnose room modes, design acoustic treatment and sound insulation, analyse impulse responses, FFTs, noise, speech, hearing, transducers and ducts, and work on vibration isolation, underwater sound, ultrasound and active noise control. Covers experiment design, simulation, model validation, uncertainty and critical review of acoustic evidence. Use it whenever the user asks about decibels, echo, reverberation, a noisy machine or room, or resonance in air or structures, even if they do not say acoustics. Not for music composition, audio editing or speech transcription, nor for bulk flow without a sound question."
---

# Acoustics

Start from the observable. A pressure minimum at a microphone, a reduction in radiated power and an improvement in speech privacy are three different results. Match the conclusion to what was measured.

## Choose the working notes

Read the relevant sections before technical work. Combine them for coupled problems.

- [Fields and sources](references/fields.md) covers linearisation, boundaries, radiation, scattering, moving sources, waveguides, resonators, underwater propagation, ultrasound and nonlinear limits.
- [Spaces and structures](references/spaces.md) covers room response, building isolation, workplaces, listening rooms, musical sources, vibration, machinery and noise control.
- [Measurements and inference](references/measurement.md) covers levels, calibration, spectral analysis, hearing, impulse responses, arrays and active control.
- [Research design](references/research.md) covers hypotheses, numerical methods, inversion, uncertainty, reproducibility and a reading guide to six foundational works.

For calculations use Python 3 in the skill directory. Run python3 scripts/acoustic.py --help for commands or import the functions. It covers level sums, SPL, room modes, decay times, interfaces, Helmholtz resonance, vibration isolation, composite transmission loss and antitone cancellation. Run python3 scripts/acoustic.py check for benchmark cases. The calculator uses SI units, ideal boundaries and no external packages. Explain the assumptions that matter for the result. Reproduce equations manually if execution is unavailable.

## Mark the border

Use this skill when the observable is sound or vibration. If a mean flow creates the sound, solve or measure the flow first, then pass its sources here. If temperature or humidity gradients set the propagation speed, take the state from a thermodynamic calculation. Keep one phase and sign convention across the hand-over, because mixed conventions silently flip absorption into gain.

## Work through the question

1. Identify source, path, receiver, medium, geometry, frequency band, time scale and decision. Retrieve available metadata first. Ask only for missing information that changes the choice of model or conclusion. Otherwise give a symbolic solution or labelled scenarios.
2. Record quantities, units, reference levels, amplitude convention, coordinate directions and boundary conditions. Distinguish measured inputs, fitted parameters and assumed values. Use local temperature and pressure when relevant. A nominal air speed of 343 m/s is an illustrative value near 20 °C.
3. Estimate wavelength and compare with the source, spacing, boundaries and propagation distance. Choose a model and state where it breaks down. For derivations show governing laws, approximations, boundary or initial conditions, solution and interpretation. Keep routine answers short.
4. Check dimensions and a limiting case. For substantial calculations add an independent check such as power balance, benchmark data or convergence. Investigate discrepancies before rounding. Identify the most influential uncertain input.
5. For research give a falsifiable prediction, strongest alternative explanation, discriminating measurement and evidence that would change the conclusion. Distinguish simulated results from observations. Provide executable analysis when requested, with input schema, units, versions, settings and validation.
6. Lead with the result and its usable range. State what remains unresolved. For a manuscript separate methods, findings and interpretation. Label axes, bands, weighting, references and uncertainty intervals. Avoid unsupported precision.

For literature work verify primary sources and exact editions before attaching claims to them. Check the applicable jurisdiction and current standard for compliance or exposure questions. Never infer safety from an uncalibrated recording. Treat unpublished data as private. Use the smallest sufficient local extract and omit identifiers from examples. The skill is self-contained. Its reading guide conveys provenance and does not imply access to any original page.
