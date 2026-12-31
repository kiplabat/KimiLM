# Fields and sources

## Governing model

Use acoustic perturbations p, ρ′ and particle velocity u about uniform stationary density ρ₀. For small disturbances in an inviscid adiabatic fluid, mass conservation gives ∂tρ′=−ρ₀∇·u, momentum gives ρ₀∂tu=−∇p, and p=c²ρ′ with c²=(∂p/∂ρ)_s. Differentiate continuity and substitute momentum to obtain ∇²p−c⁻²∂tt p=0 away from sources. For an ideal gas c=√(γR_specific T) with absolute temperature. For a liquid use the isentropic bulk modulus divided by density under the square root. Check gradients, mean flow, wall losses and acoustic Mach number |u|/c before simplifying.

Use RMS phasors with exp(iωt), k=ω/c, wavelength c/f. Then ∇²P+k²P=0 and U=−∇P/(iωρ₀). Outgoing waves vary as exp(−ikr). A rigid boundary imposes zero normal derivative, a pressure release imposes P=0. For outward velocity into a termination, P=Zs U_n gives ∂nP=−iωρ₀P/Zs. At a fluid interface match pressure and normal velocity along a common axis. For open boundaries impose radiation or test an absorbing layer.

Active intensity is Re(P U*) and power is its outward flux integral. With peak phasors include 1/2. Specific impedance P/U_n has units Pa s/m, acoustic impedance P/Q uses volume flow Q, and mechanical impedance F/v uses force. For a uniform piston of area S, Q=Sv and F=PS, so Zmechanical=S² Zacoustic. A progressive plane wave has Z₀=ρ₀c and I=p_rms²/Z₀. A standing wave can have high pressure and zero mean flux.

## Reflection, transmission and propagation

For real lossless fluids at normal incidence r=(Z₂−Z₁)/(Z₂+Z₁), t=1+r, R=|r|² and T=|t|² Z₁/Z₂. Verify R+T=1. At oblique incidence conserve tangential wavenumber, sinθ₁/c₁=sinθ₂/c₂ for angles from normal, and use normal impedances Z/cosθ. For evanescence choose decay away from the interface and evaluate flux directly. With a passive opaque termination absorption is 1−R. With transmission, dissipated fraction is 1−R−T.

An outgoing point monopole of volume velocity Q has P=iωρ₀Q exp(−ikr)/(4πr). Far-field free spherical spreading loses 6.02 dB per distance doubling. Ideal cylindrical spreading loses 3.01 dB. Add 8.686αΔr dB loss for pressure attenuation exp(−αr). Compare kr and aperture scale a²/λ to range. Sum complex direct and reflected pressures with their respective path lengths and reflection phases. Compare ka with unity to select compact, partial-wave or ray models. For a baffled circular piston in the far field use directivity 2J₁(ka sinθ)/(ka sinθ) with axial limit one. Dipoles have opposite polarity across a nodal plane. Evaluate a scattering approximation against symmetry and energy conservation.

For collinear subsonic motion in a stationary medium f_receive=f_source(c+v_receiver)/(c−v_source), both speeds positive toward the other. Use retarded emission geometry for flybys. A steady supersonic source has Mach half-angle asin(1/M). For uniform mean flow replace ∂t by ∂t+U₀·∇ in the homogeneous wave operator. Distinguish convected turbulence from propagating pressure using phase speed or spatial coherence. For aeroacoustics separate volume displacement, fluctuating forces and turbulent stress sources. Check low-Mach and compactness assumptions before applying radiation scaling.

## Ducts, networks and absorbers

For a rectangular rigid duct a by b, transverse squared wavenumber is (mπ/a)²+(nπ/b)². Subtract from k² to obtain axial wavenumber squared. Below the first nonzero cutoff only the plane mode propagates, but junctions generate evanescent fields. Open pipes approximate pressure nodes with end correction. Two like ends give f_n=nc/(2L_eff), one closed end gives odd multiples of c/(4L_eff).

For a lossless plane-wave section of length L and area S, map downstream [P,Q] to upstream with diagonal cos(kL) and off-diagonals iZc sin(kL), i sin(kL)/Zc where Zc=ρ₀c/S. Multiply in physical order using consistent positive axial flow. Terminate in the actual load. Verify the identity at L=0 and unit determinant for reciprocal sections. Separate transmission loss under matched test conditions from insertion loss in the installed system.

A short neck gives inertance ρ₀L_eff/S and compact cavity compliance V/(ρ₀c²). Their resonance is c/(2π)√(S/(VL_eff)). Include both end corrections according to mounting, viscous resistance and leakage. Check dimensions against wavelength. For a rigidly backed homogeneous equivalent fluid use Zs=−iZ_layer cot(k_layer d) with complex material parameters consistent with the phase convention. Use measured flow resistivity and a validated frequency range. Include frame motion when the rigid-frame approximation fails.

## Underwater sound, solids and ultrasound

State underwater levels re 1 µPa and source-level range convention. Account for depth-dependent speed, surface reflection, bottom loss and multipath. For an active monostatic echo budget start with source level minus two one-way propagation losses plus target strength. Compare against band-integrated receiver noise and reverberation with consistent references. For passive reception use a single path. Check independent range or arrival data.

In homogeneous isotropic solids cP=√[(K+4G/3)/ρ] and cS=√(G/ρ) for bulk and shear moduli K,G. Match traction and displacement as appropriate. At a fluid boundary enforce zero tangential traction and continuity of normal velocity and normal traction. Check mode conversion. For normal pulse echo depth is cΔt/2 after subtracting instrument delay. Distinguish axial resolution roughly half the spatial pulse length from lateral beam width. Fit attenuation after correcting diffraction, interface losses and two-way distance. Compare reference blocks, temperature and coupling.

For finite amplitude track harmonic growth versus distance, bandwidth, absorption and drive. A lossless sinusoidal plane wave steepens over a characteristic distance ρ₀c³/(βωp_peak) for nonlinearity coefficient β. Compare this with range, diffraction and attenuation lengths before choosing linear propagation, Burgers or a directional nonlinear beam model. Rule out instrument harmonics with independent receivers and drive sweeps.
