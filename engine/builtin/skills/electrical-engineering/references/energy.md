# Energy conversion, control and supply

## Machines and coupled fields

Start with geometry, material laws, excitation, symmetry and boundary conditions. Estimate flux from magnetic reluctance, then resolve saturation, leakage, fringing and eddy losses as needed. For FEM refine the gap and high-gradient regions, vary mesh and time step independently, and compare torque from co-energy at fixed current with a stress integral. Validate against no-load and loaded measurements. Report mesh sensitivity alongside design gains.

Refer transformer parameters to a stated side using squared turns ratio. Separate magnetising and leakage branches. Check regulation, inrush and losses. For induction machines use synchronous rpm = 120 f / poles and slip = (synchronous − rotor rpm)/synchronous. Check air-gap power partition and starting torque. For synchronous drives define pole pairs, electrical angle and dq scaling before using torque equations. For amplitude-invariant peak dq variables and sinusoidal PMSM flux, T = 1.5 p [ψm iq + (Ld − Lq) id iq], with p pole pairs. Check saliency and field-weakening limits.

Couple electrical torque to J dω/dt = Te − Tload − Bω. Compare mechanical output Tshaft ω with input less losses and change in stored energy. Evaluate a duty cycle across torque and speed, including temperature, demagnetisation margin, torque ripple, vibration and manufacturing tolerances.

## Converters and feedback

Derive state equations for each conduction interval. At periodic equilibrium require zero net inductor volt-seconds and capacitor charge change. For an ideal continuous buck, Vo = D Vin and peak-to-peak current ripple = (Vin − Vo) D/(L fs). Check minimum current before applying continuous conduction assumptions. Compare averaged and switching models at startup, load steps and limiting duty. Include dead time, control delay, capacitor ESR and losses.

Find the equilibrium before linearising. Form A and B from dynamics Jacobians, C and D from outputs. Check controllability and observability with scaling and conditioning. Test continuous poles in the left half-plane or discrete poles inside the unit circle for asymptotic stability of the linear model. Include sample-and-hold, computation delay and sensor filters. Test gain and phase margins where meaningful, saturation, integrator windup, load rejection, noise and parameter drift in the nonlinear model. Distinguish local evidence from global guarantees.

## Grids and equivalents

Use common three-phase power and line-line voltage bases. Zbase = VLL²/Sbase. For balanced sinusoidal load Iline = Pinput/(√3 VLL PF). Convert shaft power through efficiency once. Sum P and signed Q before computing total kVA. For imbalance solve phase and neutral paths explicitly.

Define slack, PV and PQ buses, reactive limits, taps and topology. Check mismatch residuals, losses and limits. For fixed linear nodal equations I = YV with boundary b and interior i, solve Yii X = Yib and Yii y = Ii. Then Ib = (Ybb − Ybi X)Vb + Ybi y. Retain mutual boundary terms and injection offset. Check islanding and conditioning. For nonlinear equivalents fit across operating points with physical constraints. Validate unseen dispatches and outages using port currents, P, Q and voltage errors. Do not infer transient fidelity from a static fit.

For fault studies identify grounding and sequence networks, source impedance range, converter current limits and machine contributions over time. Compare maximum duty and minimum detectable fault against device data. Check selectivity across overlapping operating bands and alternate sources.

## Installations, backup and renewables

Build a load schedule with demand coincidence, phase allocation, harmonics, start sequence, autonomy and essential loads. Draw each normal, islanded, transfer and maintenance state. Trace neutral, earth, bonding, source interlocks and possible backfeed. Review conductor rating after correction factors, steady and starting voltage drop (checks.py drop for the steady case, with resistance at operating temperature), fault withstand, switching capacity, disconnection and discrimination separately. Flag unknowns that prevent selection.

For generators compare real and apparent demand with site-derated ratings and manufacturer step-load curves. Include motor starting kVA, voltage and frequency recovery, nonlinear UPS input, fuel endurance, ventilation, exhaust, fire separation, noise and access. Provide a commissioning evidence matrix covering drawings, inspection, protection records, transfer behaviour, load test, alarms and handover. Assign qualified responsibility and source each acceptance limit.

For PV check cold open-circuit string voltage at the site's record low (checks.py string), hot operating voltage, input current, shading and inverter clipping. For storage integrate the chronological power deficit, enforcing charge/discharge efficiencies, usable energy, reserve, temperature, ageing and power limits. Report unmet load, curtailment and sensitivity to weather and outage duration.

## Storage and impedance spectroscopy

Record cell identity, chemistry, state of charge, temperature, rest history, perturbation, frequency order and instrument compensation. Check linearity, stationarity, repeatability and Kramers–Kronig consistency where possible. Confirm whether the ordinate is Im(Z) or −Im(Z).

Use scripts/eis.py for a first estimate of Z = Rs + Rp/(1 + j2πfτ), τ = Rp C. Supply CSV columns f_hz,re_ohm,im_ohm with signed imaginary values and one condition per file. Fit positive parameters to real and imaginary components with equal absolute weighting by default. Use --weight modulus when the instrument error is roughly a fixed percentage of |Z|, and report which was used, because the choice shifts the fit. Relative standard errors come from the local curvature and assume independent residuals and a correct model, so treat them as a lower bound. With 20 or more frequencies the script warns when residuals keep one sign over long stretches, which is typical of a depressed arc or a second process. Compare the high-frequency intercept with Rs and the low-frequency intercept with Rs + Rp. Require coverage around the arc peak. Review residuals by frequency, replicate uncertainty and conditioning before interpreting parameters. A bracketed peak alone does not demonstrate identifiability.

Compare additional RC branches, constant-phase or diffusion terms only if residual structure and independent spectra support them. Check parameter correlations and distinguish physical hypotheses from equivalent fits. Validate time-domain predictions on separate pulses before inferring state of health.
