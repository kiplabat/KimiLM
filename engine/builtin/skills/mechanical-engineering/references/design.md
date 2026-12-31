# Mechanics and machine design

## Establish loads and critical sections

- Isolate each body and solve equilibrium in all relevant planes. Check support freedoms and static determinacy. Add compatibility and stiffness for redundant reactions. For motion use momentum and angular momentum about a valid reference. Check power by work per cycle.
- Build a case matrix for assembly preload, dead and live loads, acceleration, rated duty, stall, braking, impact, thermal restraint and foreseeable faults. Preserve simultaneous load combinations and phase. Use time histories when peak response depends on pulse duration.
- Plot shear, bending, torque and axial force versus station. Combine orthogonal bending components at the same station. Include shoulders, grooves, holes, fits and load introduction points. Resolve local principal and shear stresses when needed.
- Check stiffness and alignment as separate limits. Integrate curvature M/EI and twist T/GJ with actual support conditions. Include shear deformation for short beams and support compliance when significant. For compression compare yield, local buckling and global instability. Use Euler π²EI/(KL)² only for slender elastic members with justified effective length. Below the transition slenderness use Johnson or a design-code curve, since Euler then overestimates capacity. The column case in checks.py selects between them.

## Select material and failure criterion

Screen grade, product form, heat treatment, orientation, temperature, environment, wear, corrosion, creep, joining, availability and inspection. Verify property values for the actual condition. Distinguish typical, minimum and design allowable. Avoid counting an embedded factor twice.

- For isotropic ductile yielding compare equivalent stress with yield strength. For brittle materials account for tension/compression asymmetry. For composites transform to material axes and assess ply and interface failures. For crack-like flaws check geometry, fracture toughness validity, crack growth and inspection interval.
- For cyclic loading follow a material point. A rotating shaft under fixed transverse force experiences reversed bending even under steady torque. Derive mean and amplitude from extrema. Separate elastic concentration Kt for local peak checks and fatigue concentration Kf for alternating stress. Document mean-stress treatment. Avoid applying factors twice to resolved local stresses.
- For proportional loading with suitable data, screen tensile mean stress with modified Goodman utilization σa/Se + σm/Sut using corrected endurance strength or strength at target life. Check peak yield separately. For nonproportional paths consider critical planes. For local plasticity use strain-life data. For spectra count cycles, apply appropriate mean correction and sum nᵢ/Nᵢ as a screening estimate with sequence limitations. Use joint-specific curves for welds.
- Define margin convention. For linear scalar demand D and capacity C report C/D and required factor separately. Recalculate nonlinear failure loads rather than scaling a stress ratio.

## Follow power through the assembly

- Use P=Tω at the same shaft. Apply gearing, efficiency and reflected inertia in the correct power direction. Derive gear tangential force 2T/d_pitch and radial/axial loads from geometry. For belts distinguish tension difference from resultant bearing load. Check gear root bending, flank contact, alignment, lubrication and backlash.
- For shafts check keys, splines, hub fit, runout, bearing slope, torsion and critical speeds. For rolling bearings use catalog equivalent load and rating conditions. Basic L10 in millions of revolutions is (C/P)^p with p=3 for balls or 10/3 for rollers. Weight variable loads by revolutions. Check static rating, contamination, minimum load, speed and thermal expansion independently.
- For bolts estimate preload scatter and joint stiffness. Before separation, the bolt takes fraction kb/(kb+km) of external tensile load in a simple concentric joint. Check clamp loss, slip, prying, stripping, proof and fatigue. For weld groups resolve direct and eccentric loads on effective throat. For springs check corrected shear, solid height, fatigue and surge. For brakes and clutches check energy per stop, repetition and heat rejection.
- Build tolerances from functional datums. For a clearance subtract largest shaft from smallest bore for the lower bound. Include differential expansion, coatings and assembly errors. Use statistical stacking only with credible distributions and dependencies. Specify inspection and mating features with any CAD or drawing.
