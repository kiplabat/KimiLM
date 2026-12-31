# Flow solutions

## Energy and discharge

Project steady inviscid momentum along a streamline. For barotropic fluid and conservative gravity, integrate dp/ρ+U dU+g dz=0. Across streamlines require a common Bernoulli constant or establish irrotationality in a connected domain. For unsteady potential flow add ∂tφ with u=∇φ and allow a time-dependent constant. A pressure gradient supplies acceleration, so comparing speeds alone cannot establish pressures at unrelated points.

For uniform density use H=p/(ρg)+αV²/(2g)+z and H₁+h_pump=H₂+h_turbine+h_loss. Compute α=∫u³dA/(AV³) for axial profiles. For ideal horizontal contraction Q=A₂√[2(p₁−p₂)/(ρ(1−(A₂/A₁)²))]. Correct for elevation and real discharge coefficient where justified. Check throat absolute pressure against vapour pressure. For a draining tank solve A(h) dh/dt=−Q(h) and check whether quasi-steady efflux and negligible reservoir speed hold.

Use Darcy loss h_loss=Σ(f L/D+ΣK)V²/(2g) grouping fittings by local reference velocity. Darcy f equals four times Fanning f. For a fully developed round Newtonian pipe use 64/Re in laminar flow. For turbulent flow solve 1/√f=−2 log10(ε/(3.7D)+2.51/(Re√f)). Treat Re around 2300–4000 as uncertain. For unknown Q bracket the energy residual, update f and check regime on each branch. Enforce continuity at junctions and equal head drop on parallel branches. Use pump power ρgQh_pump/η. In saturated porous media use Darcy flux q=−K∇H with conductivity tensor K and hydraulic head H, then pore speed q/effective porosity for uniform saturated transport.

## Exact viscous profiles

For steady fully developed axial flow let G=−dp/dx+ρb_x. Between plates at y=0,h moving at 0,U, integrate μu''=−G twice to obtain u=Uy/h+Gy(h−y)/(2μ), flux per width Uh/2+Gh³/(12μ). Use μu' and wall normals for signed traction. Check U=0 and G=0 separately.

For a circular pipe integrate (ru')'=−Gr/μ. Exclude the logarithmic mode by regularity at r=0 and impose u(R)=0. Then u=G(R²−r²)/(4μ), Q=πGR⁴/(8μ), u_max=2V, |τ_w|=|G|R/2 and α=2. Recheck entrance length and Reynolds number. Halving diameter at fixed Q multiplies laminar pressure drop by 16 if assumptions survive.

## Vorticity and potential flow

For constant ν and divergence-free homogeneous flow under conservative forcing, Dω/Dt=(ω·∇)u+ν∇²ω. In compressible inviscid flow include −ω∇·u and ∇ρ×∇p/ρ². Explain vortex stretching, baroclinic production and wall generation separately. Apply Kelvin circulation conservation to material loops in smooth inviscid barotropic flow with conservative forces. A free vortex uθ=Γ/(2πr) has zero curl away from its core and finite circulation around it. Integrate dp/dr=ρuθ²/r for radial pressure.

In planar incompressible flow set (u,v)=(ψ_y,−ψ_x), ∇²ψ=−ω_z. For potential flow solve Laplace's equation with normal velocities. Check flux compatibility and circulation in multiply connected domains. For a cylinder of radius a use φ=U(r+a²/r)cosθ without circulation, verify radial velocity vanishes at a, and integrate surface pressure. Zero ideal drag omits wake losses. For lift per span use magnitude ρU|Γ| and establish sign from circulation orientation.

## External viscous flow

At Re≪1 balance pressure and viscosity. For an isolated rigid no-slip sphere of radius a in an unbounded steady creeping flow use drag 6πμaU and verify Re using diameter. At high Re compare streamwise advection U²/x to νU/δ². For an attached laminar flat plate with zero pressure gradient, δ₉₉≈5x/√Re_x and local skin friction 0.664/√Re_x. Match edge pressure to the outer solution. Evaluate displacement ∫(1−u/U_e)dy and momentum thickness ∫(u/U_e)(1−u/U_e)dy. Inspect vanishing and reversing wall shear under adverse pressure gradients. Integrate pressure and shear separately for lift and drag, stating reference area and dynamic pressure.
