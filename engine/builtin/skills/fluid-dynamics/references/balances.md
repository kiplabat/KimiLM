# Balances and fields

## Pick scales first

Compare mean free path to the smallest local gradient length (Kn). Check slip or kinetic effects if scale separation is poor. Compare density changes from pressure, temperature and composition separately. Low Mach number alone cannot eliminate thermal expansion.

With length L, speed U, time T and density ρ, scale momentum by ρU²/L. The unsteady coefficient is L/(UT), viscous 1/Re with Re=UL/ν, gravity 1/Fr² with Fr=U/√(gL), and capillary pressure relative to inertia 1/We with We=ρU²L/σ. Use viscous pressure μU/L for creeping flow. Check Bond number ΔρgL²/σ for gravity versus capillarity. To construct similarity groups, take the null space of the dimensions matrix, count variables minus rank and identify which ratios an experiment can actually match.

## Static and moving fields

For z upward, integrate dp/dz=−ρg layer by layer. Use an equation of state for stratified gas. Integrate pressure traction −p n and its moment over a surface using a consistent normal. Locate the centre of pressure from the moment, accounting for pressure on both sides. Buoyancy equals displaced fluid weight in hydrostatic equilibrium. For rigid rotation integrate dp=ρ(Ω²r dr−g dz) at constant density. A constant-pressure surface rises by Ω²r²/(2g) from the axis.

Compute material acceleration ∂t u+(u·∇)u including basis derivatives in curvilinear coordinates. Pure circular motion contributes −uθ²/r radially. Integrate dx/dt=u(x,t) for paths, freeze time for streamlines and vary injection time for streaklines. Split ∇u into symmetric strain D and antisymmetric rotation. The local angular velocity is half curl u. A steady field can accelerate particles. For u=(ax,−ay), divergence and curl vanish while acceleration is a²(x,y).

## Integral to local

For a volume moving at boundary velocity w, transport any specific property b with
d/dt ∫V ρb dV + ∮ ρb (u−w)·n dA = net supply.
Use b=1 for mass, u for momentum and r×u for angular momentum about a fixed inertial origin. Include pressure, shear, weight and support forces on the correct body. For a bend, compute the wall force on the fluid first and reverse it for the load on the bend. Retain profile integrals when mean speeds cannot represent momentum or energy flux.

Local mass gives Dρ/Dt=−ρ∇·u. Momentum gives ρDu/Dt=∇·S+ρb_f with body acceleration b_f and stress S=−pI+τ. For isotropic Newtonian flow use τ=2μD+λ(∇·u)I. Reduce ∇·τ to μ∇²u only under constant viscosity and zero divergence. For a power-law fluid use apparent viscosity K(2D:D)^((n−1)/2), inspect the zero-shear limit and distinguish yield stress from shear thinning.

Close internal energy with ρDe/Dt=−p∇·u+τ:D−∇·q+ρs, q=−k∇T, heat source s per mass, h=e+p/ρ. For a simple compressible substance T ds_entropy=de+p d(1/ρ). For a calorically perfect gas p=ρRT, cp−cv=R and γ=cp/cv. Use total energy for shocks. For a conservative body potential include its work or potential energy once.

## Conditions

At an impermeable moving wall impose (u−w)·n=0. Add tangential adherence for viscous no-slip flow. Supply thermal flux or temperature. For a material interface DF/Dt=0 on F=0. With outward normal from inside and curvature positive for a sphere, static p_in−p_out=σκ, κ=2/R for one spherical interface. Include tangential surface tension gradients for Marangoni flow. Check initial compatibility, symmetry, axis regularity, far-field behaviour and a pressure reference when only gradients matter.
