# Process calculation and design

## Establish closure

- Label streams and choose a time or batch basis. Tabulate component rates, phase, T, P and enthalpy reference. Convert composition via molecular weights. Distinguish conversion per pass from overall conversion and define the denominator for yield, selectivity and recovery.
- For each species use dN_i/dt = in − out + Σν_ij ξdot_j with products positive. Check the stoichiometric matrix against element and charge balances. Count independent equations, excluding redundant totals. Conserve mass even when total moles change. For recycle, close the exterior boundary first, track inert buildup and purge, then iterate tear streams with scaled residuals and feasible initial guesses.
- With heat inward and shaft work outward, use dE/dt = Qdot − Wdot + Σin ṁ(h+v²/2+gz) − Σout ṁ(h+v²/2+gz). Include phase changes. Use formation enthalpies consistently or a separate reaction term with sensible contributions, avoiding double counting. Compare duty with available utility temperature levels and minimum approach.

## Select models by mechanism

| Question | Route and diagnostic |
|---|---|
| Fluid equilibrium | Enforce equal component fugacities. Start with ideal behavior only if justified. Test cubic equations of state for hydrocarbon mixtures, activity models with fitted interactions for nonideal liquids, and electrolyte models with speciation and charge balance for salts. Verify parameter range, phase stability, azeotropes and critical proximity. |
| Flash | For fixed positive K_i solve Σ z_i(K_i−1)/(1+β(K_i−1)) = 0 on [0,1]. Check endpoint signs and degeneracy before solving. Recover x_i and y_i, check sums and recombination. Iterate K with state for nonideal systems and include energy for adiabatic flashes. |
| Reaction | Derive equilibrium from dimensionless activities and consistent standard states. For rates specify catalyst mass or reactor volume basis. Fit competing mechanisms to raw responses with uncertainty. Check heat and mass transfer limits, deactivation, equilibrium approach and parameter correlation. |
| Reactor | For positive disappearance rate r and single reaction, use V=F_A0 X/r_exit for ideal steady CSTR or integrate F_A0 dX/r for plug flow. Couple energy and pressure drop where needed. Compare residence-time distribution, bypass, thermal multiplicity and stability. |
| Transport | Start from flux law and geometry. Compare convection, diffusion, reaction and storage times. Select Re, Pr, Sc, Nu, Sh, Bi, Pe or Da with explicit length and velocity. Verify geometry, flow regime, wall condition and correlation range. Distinguish Darcy from Fanning friction. |
| Heat exchange | Close both sides, check terminal approaches and phase zones. Use A=Q/(U F ΔT_lm) on consistent area basis, using the equal-difference limit (`checks.py lmtd` handles it and rejects a terminal temperature cross). Include film, wall and fouling resistances. Use effectiveness–NTU for unknown outlets and check pressure penalties. |
| Separation | Determine equilibrium or rate limit before sizing. For distillation test volatility, pinch, reflux and stage efficiency. For absorption, extraction and leaching reconcile solvent basis and stages. For membranes track driving force, selectivity and polarization. For adsorption distinguish capacity from breakthrough. |
| Particles | Specify distribution weighting and moisture basis. For crystallization connect solubility, supersaturation, nucleation and growth to population balance moments. Include mother liquor, hydrates and losses. For filtration separate cake and medium resistance. For drying check equilibrium moisture and falling-rate behavior. |

## Translate to equipment and operation

1. Compare plausible flowsheets at equal production and quality. Check hydraulics, pump head and cavitation margin, equipment turndown, materials compatibility, cleaning, emissions, waste and utility integration. Identify which dimensionless groups cannot be preserved on scale-up and quantify consequences.
2. For dynamics specify states, manipulated inputs, disturbances, sensor lag, constraints and control direction. Test startup, shutdown, feed variability, fouling and loss of utilities in simulation. Check closed-loop stability and actuator limits before proposing changes.
3. Screen deviations by node, cause, consequence, existing independent safeguard and unresolved action. Examine accumulation, incompatibility, containment, runaway and relief needs. Do not infer safe limits from nominal steady state.
4. Compare installed capital, variable costs, maintenance, availability and discounted cash flows with explicit currency year, lifetime and price scenarios. Compare life-cycle burdens per functional unit with consistent boundaries, allocation and uncertainty. Separate inventory from impact factors.
