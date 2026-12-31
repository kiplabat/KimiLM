# Coupled systems

## Heat and stratification

Use thermal diffusivity κ=k_thermal/(ρcp), Pr=ν/κ, Pe=UL/κ. Under Boussinesq conditions keep small density variation in buoyancy, subtract the reference hydrostatic pressure and use ∇·u=0. For z upward and expansion coefficient α, the remaining thermal acceleration is +gα(T−T_ref) e_z. Evolve DT/Dt=κ∇²T with any heat sources. For appreciable background stratification evaluate sound filtering and ∇·(ρ₀u)=0 under anelastic assumptions or retain compressibility.

For Rayleigh–Bénard convection derive the conductive profile and perturb it. With bottom hotter by ΔT and layer depth H use Ra=gαΔT H³/(νκ). The classical onset near 1708 assumes a horizontally unbounded layer with two rigid fixed-temperature boundaries. For stress-free isothermal boundaries minimise (π²+a²)³/a² over horizontal wavenumber a to get 27π⁴/4. Recompute for fixed flux, rotation or confinement. Compare total vertical heat flux against conductive flux through Nu. Check time-averaged top and bottom fluxes for source-free steady statistics.

## Rotating flows

In a uniformly rotating frame keep +2Ω×u on the acceleration side and include centrifugal acceleration in effective gravity. Compare Rossby U/(|f|L) and Ekman ν/(|f|H²) numbers, f=2Ω sin(latitude). For small Rossby number away from the equator check f e_z×u_g=−∇_h p/ρ₀. Differentiate vertically using hydrostatic pressure to obtain thermal wind. Estimate the constant-viscosity Ekman thickness √(2ν/|f|). Retain curvature for intense vortices and compare centrifugal, pressure and Coriolis terms with consistent signs.

For stable Boussinesq density stratification N²=−(g/ρ₀)dρ_background/dz>0. In uniform rotation with vertical Coriolis component f and uniform N, internal waves satisfy ω̂²=(N²k_h²+f²k_z²)/(k_h²+k_z²). Recover inertial waves at N=0. For inviscid shallow water follow (ζ+f)/h materially in the absence of sources.

## Turbulence

Specify ensemble, time or spatial averaging and justify stationarity or homogeneity. Decompose u=U+u' and retain Reynolds stress −ρ〈u'_i u'_j〉 in mean momentum. Check production −〈u'_i u'_j〉∂j U_i and dissipation ε per mass. For variable density consider Favre averages. Use wall units uτ=√(|τw|/ρ), y⁺=yuτ/ν. Match wall treatment to the model and mesh.

For 3D locally isotropic turbulence estimate η=(ν³/ε)^(1/4) and τη=√(ν/ε). Test E(k) proportional to ε^(2/3)k^(−5/3) only over a resolved inertial range. Specify Fourier convention, binning and energy integral. Inspect compensated spectra, sampling length and intermittency. Separate 2D inverse energy transfer from the direct enstrophy cascade. Choose RANS for modelled means, LES for resolved large eddies or DNS when all relevant scales can be resolved. State closure assumptions and restrict claims to observables the method resolves.

## Conducting fluids and microscopic limits

For single-fluid resistive MHD with constant permeability μ_m and magnetic diffusivity η_m=1/(μ_m σ_e), retain J×B in momentum, J=∇×B/μ_m and ∂t B=∇×(u×B)+η_m∇²B. Enforce ∇·B=0 and magnetic interface conditions. Include Joule heating J²/σ_e where relevant. Compare Rm=UL/η_m and Alfvén speed |B|/√(μ_mρ). Small Rm permits weak induced fields even with substantial Lorentz forces. For ideal shear Alfvén waves check ω̂²=(k·B)²/(μ_mρ). Assess dynamo growth using magnetic energy budgets and convergence.

For dilute gases with poor continuum separation, specify the distribution function, collision model and wall scattering. Take velocity moments for density, momentum and energy. Identify the unclosed stress and heat flux moments. Compare relaxation and observation times before using local equilibrium, slip corrections or kinetic transport.
