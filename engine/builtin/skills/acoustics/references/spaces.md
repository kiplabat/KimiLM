# Rooms, structures and control

## Diagnose spectral peaks

For a rigid rectangular room of lengths L_i, separate the Helmholtz equation with zero normal derivative. Each pressure mode is proportional to Π cos(n_i π x_i/L_i), with frequency c/2 times the Euclidean norm of (n_i/L_i). Use nonnegative integer indices except (0,0,0). Count one, two or three nonzero indices for axial, tangential or oblique modes. Preserve coincident frequencies. Multiply source and receiver mode shapes to estimate coupling for a monopole. A node can hide a resonance. Wall compliance, openings and furniture alter frequency and damping.

A 5 × 4 × 3 m room at 343 m/s has its lowest axial mode at 34.3 Hz. A microphone halfway along the long axis ideally misses this component. Compare several positions including an off-centre point. Switch off machinery, vary its speed and examine decay after excitation. A rotating order follows rpm, whereas a room resonance can amplify that order as it passes through. For two paths separated by delay Δt and equal amplitude with no extra reflection phase, nulls occur at (2j+1)/(2Δt). Move the receiver to test path dependence. Avoid boosting a cancellation null with equalisation.

## Decay and treatment

Calculate per frequency band. For volume V and surfaces S_i with random-incidence absorption α_i, A=ΣS_i α_i plus equivalent object absorption in m². Sabine gives T60≈24 ln(10)V/(c A) for a diffuse field with weak absorption. Uniform Eyring replaces the surface contribution with −S ln(1−ᾱ), where ᾱ is area weighted. Include 4mV for an energy attenuation coefficient m per metre when significant. Check the coefficient convention. Both estimates can fail with strongly localised treatment or coupled volumes. The empirical transition near 2000√(T60/V) Hz for SI units is a guide to modal overlap, with no sharp boundary.

For a target time compute ΔA=24 ln(10)V/c × (1/Ttarget−1/Tinitial). Divide by αnew−αold for a replacement area. Check available area and mounting, air gap, occupancy and test method. A nonpositive gain cannot achieve positive ΔA. Compare predicted and measured band decays. Use porous layers where particle velocity is appreciable, tuned cavities or membrane absorbers for targeted low bands. Distinguish scattering away from specular reflection from even angular diffusion. Check useful bandwidth, listener distance and early reflections.

For speech rooms retain useful early energy and control late reflections and noise. For workplaces distinguish intelligibility within a team from privacy between teams. Map speech level along workstations, sight lines, ceiling paths and occupied background. Compare zoning, screens, absorption and masking by distance and listening tests. For studios check symmetry, early reflection timing, low-frequency seat variation and monitoring calibration. For halls examine spatial variation in clarity, strength and lateral energy. Compare blind, level-matched auralisations using a dry source convolved with calibrated impulse responses.

## Transmission and source control

Absorption within a room and transmission through its envelope require separate tests. For parallel direct paths of areas S_i and transmission losses TL_i, combine τ=ΣS_i 10^(−TL_i/10)/ΣS_i then TL=−10 log10 τ. A 1% fully open gap caps the ideal composite loss near 20 dB (acoustic.py composite 99 60 1 0). Check seals, shared plenums, ducts and structural flanking first. In diffuse two-room tests estimate apparent reduction index from Lsource−Lreceive+10 log10(S/A_receive), correcting background and averaging spatial energies. Do not assign a certified rating from a single frequency. Mass-controlled panels gain roughly 6 dB per doubling of surface mass or frequency, away from resonance and coincidence. Check double-leaf mass–air–mass resonance and rigid bridges.

For rotating machinery plot orders f=j rpm/60 and blade-pass frequency. Compare casing acceleration, airborne pressure and transfer paths under matched load. A fan silencer changes pressure drop and can regenerate noise. Evaluate insertion loss at the operating point, breakout and bypass paths. For outdoor barriers check line of sight, path difference relative to wavelength, end diffraction, ground and weather.

## Structural dynamics and instruments

For mass M, spring K and viscous damping B, solve Mx''+Bx'+Kx=F. With ωn=√(K/M), ζ=B/(2√(KM)) and r=ω/ωn, force transmissibility to a fixed base is √[(1+(2ζr)²)/((1−r²)²+(2ζr)²)]. Isolation starts above √2 in this model. Damping limits resonance but can increase high-frequency transmission. Check static deflection, start-up, rocking modes and short circuits. For a measured ringdown x∝exp(−ζωn t), fit the envelope above the floor. Use half-power bandwidth Q≈f0/Δf only for an isolated lightly damped mode.

A fixed string has f_n=n√(tension/linear density)/(2L). Compare harmonics with dispersive bending of slender beams, ω²=EI k⁴/(ρA), and thin plates, ω²=D k⁴/(ρh), D=Eh³/[12(1−ν²)]. Supply support conditions before selecting eigenvalues. Membranes are tension dominated. Couple vibrating surfaces to air through normal velocity and traction. Compare structural and acoustic spectra to distinguish resonant motion from efficient radiation.
