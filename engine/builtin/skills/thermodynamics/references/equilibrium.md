# Properties and equilibrium

## Resolve the state before computing changes

1. For a simple pure fluid in a single phase choose two independent intensive properties. Check saturation, triple and critical conditions. On the liquid–vapour coexistence curve p and T are dependent. Require another property. For y in {v,u,h,s}, use mass quality x = (y−yf)/(yg−yf). Reject out-of-range x and ill-conditioned estimates near the critical point. Never interpolate density linearly in x.
2. For water and steam use a verified formulation such as IAPWS-IF97 within its regions or IAPWS-95 where appropriate. Record backend, version, input pair, units, phase, reference zeros and interpolation. Bracket within one phase. Verify inverse queries by recovering inputs. If tables are missing, leave explicit property calls or solve parametrically.
3. For dilute gases assess Z = pv/(RT) against the required precision. Check caloric departures separately. Integrate cp(T) for Δh and cp(T)/T for the thermal part of Δs, then subtract R ln(p₂/p₁) for fixed-composition ideal gas. Use consistent mass or molar R. Test constant cp against the integrated result.
4. For nonideal fluids choose a virial expansion at low density, a calibrated cubic EOS for suitable mixtures or a validated multiparameter formulation. For a cubic check admissible volumes, mechanical stability and Gibbs energy among roots. Include residual enthalpy and entropy consistently. Check mixing parameters against independent data.
5. Derive coexistence slope dp_sat/dT = Δh/(TΔv) by equating dμ across phases. Use ln(p₂/p₁) ≈ −Δh_vap/R (1/T₂−1/T₁) only with negligible liquid volume, ideal vapour and nearly constant latent heat.

## Multicomponent systems

Use independent component count C and phase count P in F = C−P+2 for ordinary bulk equilibrium before fixing T or p. Account for independent reactions once. Convert mass and mole fractions using molar masses. For ideal gases use pᵢ = yᵢp and ΔS_mix = −RΣnᵢ ln yᵢ for distinct initially pure species at equal T,p.

Set each transferable component's fugacity equal across phases. Define standard states before using μᵢ = μᵢ° + RT ln aᵢ. For vapour use fᵢ = yᵢφᵢp. For liquid use activity coefficients with a consistent reference fugacity or a validated EOS. Check pressure corrections and dilute-solute conventions.

For a two-phase flash at fixed T,p, start with positive Kᵢ = yᵢ/xᵢ. Solve Σzᵢ(Kᵢ−1)/[1+b(Kᵢ−1)] = 0 for vapour mole fraction b in [0,1]. Check endpoint signs, handle all Kᵢ≈1 as degenerate, update composition-dependent K and verify phase stability. Recover xᵢ = zᵢ/[1+b(Kᵢ−1)] and yᵢ = Kᵢxᵢ. Check both sums, each component balance and fugacity residual. For adiabatic flash add an enthalpy balance and iterate temperature.

## Reaction, calorimetry and combustion

- Balance elements and charge. Use products positive, n = n₀ + νξ with nonnegative amounts. For multiple reactions check matrix rank and solve independent affinities or minimise total G at fixed T,p under conservation constraints. Check boundary minima when a species disappears.
- Use ΔrG = Σνᵢμᵢ = ΔrG° + RT ln Q, Q = Πaᵢ^νᵢ and ln K = −ΔrG°/(RT). Determine local forward direction from ΔrG. Distinguish feasibility from kinetics. Integrate d ln K/dT = ΔrH°/(RT²) with heat capacity corrections for wide intervals.
- Apply Hess's law using formation enthalpies with explicit phases. Integrate ΔCp and include phase changes. For ideal gases at a common T with negligible condensed pV, ΔrH ≈ ΔrU + Δν_g RT. Calibrate vessel heat capacity, correct heat loss and blanks, and reverse the sign of heat gained by the calorimeter. Identify conditions for qV = ΔU or qp = ΔH.
- For combustion specify fuel basis, excess air, moisture and water product phase for HHV/LHV. Balance formation plus sensible enthalpies for steady adiabatic constant-pressure combustion with negligible work and kinetic changes. Bracket flame temperature and iterate composition for dissociation. Compare frozen and equilibrium predictions.
