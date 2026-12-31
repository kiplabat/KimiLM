# Waves, shocks and stability

## Propagation

Linearise about an equilibrium that satisfies the equations and boundary conditions. Use exp[i(k·x−ωt)], intrinsic frequency ω̂=ω−k·U for uniform advection and growth Im ω for real k. Eliminate amplitudes and require a singular coefficient matrix. Distinguish phase speed ω/k along propagation from group velocity ∇kω for real branches. Check dimensions, long and short wavelength limits and the sign of energy propagation.

- For small adiabatic pressure disturbances p'=c²ρ', c²=(∂p/∂ρ)_s. Combine continuity and momentum for ω̂²=c²k² with k the wavenumber magnitude. Check wavelength against mean free path.
- For a liquid of uniform depth h below negligible gas density, solve Laplace's equation with zero bottom flux. The vertical mode cosh k(z+h) gives φ_z/φ=k tanh(kh) at z=0. Combine η_t=φ_z and φ_t+gη−(σ/ρ)∇²_horizontal η=0 in the rest frame. Obtain ω²=(gk+σk³/ρ)tanh(kh). Require small slope and small displacement relative to depth in shallow water. For gravity alone recover √(gh) in shallow water and half the phase speed for deep-water group speed. Compare amplitude/depth with (depth/wavelength)² before invoking weakly nonlinear solitary-wave theory.
- For shallow rectangular channels Fr=V/√(gh). For a short horizontal hydraulic jump conserve discharge and specific force h²/2+q²/(gh) per width with q=Vh. Choose the deeper downstream branch for supercritical inflow and verify energy loss.

## Compressible flow

Use absolute quantities. For steady adiabatic flow without shaft work neglecting gravity, h₀=h+U²/2. For a calorically perfect gas T₀/T=1+(γ−1)M²/2 and p₀/p=(T₀/T)^(γ/(γ−1)) for isentropic deceleration. In a smooth quasi-1D isentropic nozzle dA/A=(M²−1)dU/U. Locate the sonic throat for choked flow, check back pressure and select the physical subsonic or supersonic branch. For an ideal converging nozzle choking begins at p_back/p₀≤(2/(γ+1))^(γ/(γ−1)).

In the shock frame conserve ρu_n, p+ρu_n² and h+|u|²/2 across a stationary adiabatic discontinuity. For a normal shock with upstream M>1, set m=M², r=(γ+1)m/[2+(γ−1)m], P=1+2γ(m−1)/(γ+1). Then ρ₂/ρ₁=r, p₂/p₁=P, T₂/T₁=P/r and M₂=M/√(Pr). Check entropy rise, stagnation pressure loss and the weak-shock limit. For oblique shocks apply normal relations to the normal component, preserve tangential speed and reconstruct the downstream Mach number.

## Stability analysis

1. Verify the base flow, forcing and scales. Insert base plus ε times a disturbance, subtract the base equations and keep first-order terms including perturbed boundary conditions.
2. For incompressible parallel shear U(y) take exp[i(αx+βz−ωt)] with k²=α²+β² and L=d²/dy²−k². Solve the nondimensional Orr–Sommerfeld equation
   [ (−iω+iαU)L − iαU'' ]v = L²v/Re.
   Impose v=v'=0 at fixed no-slip walls and decay in unbounded fluid. Include wall-normal vorticity via the Squire equation for 3D evolution. In the inviscid outer limit reduce the boundary conditions with the order. An inflection point is necessary for classical inviscid parallel shear instability under Rayleigh's hypotheses, insufficient to establish it.
3. For spatial growth fix real ω and use −Im α for growth along +x. For slowly varying flows quantify scale separation before using local or parabolised stability equations. For strong nonparallelism solve the global linearised system with physical inflow, outflow and lateral conditions. Check sensitivity to domain and resolution.
4. Trace neutral curves by continuing eigenbranches and checking eigenfunction residuals. For non-normal operators compute maximal finite-time energy gain from the squared largest singular value of the propagator in an energy-weighted norm. Distinguish transient amplification, modal onset and nonlinear saturation.
