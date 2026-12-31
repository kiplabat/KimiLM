# Measurements and inference

## Quantities and calibration

Use Lp=20 log10(p_rms/p_ref). State the reference, usually 20 µPa in air or 1 µPa underwater. Power level uses 10 log10(W/1 pW). Intensity level for positive active flux uses 10 log10(I/10⁻¹² W m⁻²). Report direction separately. Do not compare media by shifting the reference alone. Distinguish peak, peak-to-peak, RMS and exposure. A sinusoid has peak √2 times RMS. For each level give frequency weighting, bandwidth and averaging time.

For independent common-reference contributions sum 10^(L_i/10) and take ten times the log. For consecutive intervals weight the linear ratios by duration and divide by total duration for Leq. For coherent tones sum complex RMS pressures before squaring. At equal level two independent sources add 3.01 dB, two aligned identical tones add 6.02 dB and exact opposition cancels locally. For partial coherence include twice the real cross spectrum. Subtract stationary independent background in mean square. When the difference approaches measurement uncertainty, report an upper bound or indeterminate result.

Document microphone type, incidence correction, position, windscreen, gain, ADC range, sample rate, anti-alias filter and pre/post calibration drift. With identical gain and a known calibrator pressure, multiply samples by p_cal/RMS_cal after removing DC. Check frequency response separately. Disable automatic gain, denoising and compression when possible. Without calibration give relative levels or dBFS with an explicit full-scale convention. Reject clipping and detect clock drift before phase analysis. Keep raw data unchanged.

## Spectra and arrays

Choose duration by the closest lines to resolve. Bin spacing is fs/N for N acquired samples before padding. Window main-lobe width controls practical separation. For an unnormalised DFT X of a real windowed record, estimate a bin-centred isolated tone peak by 2|X|/Σw and a one-sided PSD by 2|X|²/(fs Σw²) in Pa²/Hz. Omit doubling at DC and an included Nyquist bin. Integrate PSD × bin width and compare with time-domain mean square using consistent detrending and window weighting. Average powers across Welch segments. Report window, length, overlap, effective averages and spectral leakage. For transients balance time localisation against resolution using a spectrogram. Sum band energies before logging. Verify filter tolerances for standardised fractional-octave results.

With S_yx=E[Y X*], H1=S_yx/S_xx assumes output noise uncorrelated with input. Estimate coherence |S_yx|²/(S_xx S_yy) using multiple independent averages. Low coherence can indicate noise, nonlinearity, changing paths or other sources. A single unsmoothed record gives misleading unity. For arrays calibrate interchannel phase and geometry. In a uniform far-field line array use spacing below half the shortest wavelength for full angular coverage. Inspect aperture resolution, sidelobes, front/back ambiguity and reverberation. Constrain pairwise delays to |τ|≤spacing/c.

## Impulse response

1. Use repeated broadband sweeps or a measured excitation with a synchronised reference. Check linearity by changing level. Deconvolve with regularisation where excitation is weak. Preserve direct arrival timing and record the tail into the floor.
2. Filter by band, assess filter delay and ringing, estimate the late noise floor and choose a justified truncation or noise correction. Backward integrate squared response from each time to the usable end. Normalise by total usable energy and take 10 log10. Test sensitivity to truncation.
3. Fit dB versus seconds over 0 to −10 dB for EDT, −5 to −25 for T20 or −5 to −35 for T30. Extrapolate −60/slope for a negative slope. Require sufficient noise margin throughout. Show fit residuals and curvature. Flag double slopes and insufficient range. A 20 dB drop over 0.4 s predicts 1.2 s under linear decay.
4. From direct arrival calculate Cτ=10 log10(early energy/late energy), commonly τ=50 ms for speech and 80 ms for music. D50 is early energy fraction. Check D50=1/(1+10^(−C50/10)). Report variation across source and receiver pairs. STI requires modulation transfer, band noise and the applicable method. RT alone cannot determine it.

## Perception and control

Separate physical level, loudness, pitch and annoyance. Consider auditory filtering, masking, temporal integration, binaural timing and level cues. For comparisons randomise order, match level where appropriate, counterbalance and analyse listeners as sampling units. For exposure, hearing or clinical questions verify current authoritative guidance before advising.

For active cancellation draw reference, disturbance, controller, loudspeaker-to-error path and monitor points. Measure the secondary transfer including converters and buffering. Compare acoustic preview with total delay before attempting broadband feedforward. Predictable tones may permit phase tracking with little preview. For an ideal equal-amplitude antitone with timing error Δt the residual pressure ratio is 2|sin(πfΔt)|. At 100 Hz and 1 ms this leaves about 0.618 of the pressure, only 4.18 dB reduction. For adaptive filtered-x LMS filter the reference through the estimated secondary path for the gradient, define error polarity, limit gain and check drift, clipping and stability in simulation. Compare control on/off at independent locations and report amplification as well as reduction. Never infer room-wide quiet from one error microphone.
