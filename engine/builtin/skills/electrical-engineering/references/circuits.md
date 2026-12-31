# Circuits, signals and devices

## Build a model from observable behaviour

Trace the complete current path for each switch state. Mark the positive terminal where passive current enters. Write KCL at independent nodes and voltage constraints for ideal sources. In modified nodal analysis include unknown source currents. A singular matrix calls for checks of floating nodes, contradictory ideal sources and missing references before adding numerical conductances.

For a port equivalent, remove the load, calculate open-circuit voltage and find driving-point impedance with independent sources suppressed and dependent sources retained. Use a test source where needed. Verify with a second load. Distinguish maximum power transfer from maximum efficiency.

For series RLC use x = [capacitor voltage, inductor current]. Then C dv/dt = i and L di/dt = u − Ri − v. With positive constant L,C, check that the derivative of (Cv² + Li²)/2 equals ui − Ri². Preserve capacitor voltage and inductor current across ordinary switching events. Compare natural poles with the transient envelope, initial slope and final DC state. For cascades, include loading before multiplying transfer functions.

For sinusoidal steady state use RMS phasors with exp(jωt), ZL = jωL and ZC = 1/(jωC). Sum complex powers V I* with consistent passive signs. For nonsinusoidal power average synchronised v(t)i(t) over representative cycles and divide by true RMS product for power factor. Distinguish displacement and distortion. Check instrument bandwidth and channel skew.

## Electronics and layout

- Establish DC bias, device region and headroom before linearising. Check source impedance, loading, common-mode range, output swing, noise gain, loop stability, slew rate and recovery. Recheck rail and temperature corners against guaranteed limits.
- For switching devices integrate instantaneous loss over a cycle or separate conduction, switching and drive terms without double counting. Inspect transient safe operating area, parasitic ringing, reverse recovery and thermal impedance for the pulse duration.
- For PCB review trace high di/dt loops and return planes, decoupling path inductance, sensitive references, connector orientation and fault paths. Verify footprint against the exact package drawing. Use applicable insulation requirements for actual environment and working voltage.
- For distributed lines compare propagation delay to edge time. Use Γ = (ZL − Z0)/(ZL + Z0) with ZL here denoting termination. Verify matched, open and short limits. For RF compare S parameters at common reference impedances and calibrated planes. Keep field amplitude and power ratios distinct.

## Measurement, DSP and communication

Define measurand and calibration chain. Reconstruct the transfer from sensor to ADC codes including offset, gain, filtering, reference drift, quantisation and clipping. Estimate combined variance with JΣJᵀ for local linear sensitivity J. Retain shared calibration correlations. For saturation or strong nonlinearity propagate samples through the full model.

Check timestamps, missing data and analogue anti-alias filtering. Set sample rate from occupied bandwidth and transition band. Record window, coherent gain, duration and amplitude or PSD normalisation. Check integrated PSD against mean square and inject a known tone. Zero padding changes display spacing without increasing physical resolution.

For communication systems define bit rate, coding rate, modulation, channel, noise bandwidth and synchronisation. Compare link budget with sensitivity, fade margin and measured error rate. Report bits tested and uncertainty even with zero observed errors.

## Embedded and digital design

Derive truth table or state transitions, reset state, timing budget and forbidden states. Test signed widths, scaling, overflow, metastability handling, clock crossings, starvation and reset during transactions. Verify HDL with independent assertions, lint, simulation, synthesis and timing checks as available. Track which stages actually ran. For firmware compare worst-case execution plus jitter with deadlines and test sensor dropout, watchdog recovery and safe startup in a mock environment.
