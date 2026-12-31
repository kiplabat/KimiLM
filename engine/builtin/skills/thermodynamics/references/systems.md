# Engineering systems

## Balance the selected boundary

Use SI. Let e = u + c²/2 + gz and θ = h + c²/2 + gz with speed c. Sum all ports with inlet positive and outlet negative. For a fixed control volume use rates:

- dM/dt = Σ signed ṁ
- dE/dt = ΣQ̇ − Ẇ + Σ signed ṁθ
- dS/dt = Σ(Q̇ⱼ/Tb,j) + Σ signed ṁs + Ṡgen

Use boundary temperatures for heat exchange. For finite gradients integrate over boundary and time. Include flow work only through h. For a closed system use ΔE = Q − W with work against external pressure ∫p_ext dV plus other modes. For filling or blowdown integrate time-dependent streams and retain internal energy in storage. Check an initially evacuated rigid adiabatic tank with constant inlet enthalpy and negligible kinetic effects gives u_final = h_in.

Define environment T₀,p₀,composition. For unchanged composition use physical flow exergy ψ = h−h₀−T₀(s−s₀)+c²/2+gz relative to rest at zero height. For a closed mass replace h−h₀ by u−u₀+p₀(v−v₀). Include chemical exergy when composition differs. Credit heat by (1−T₀/Tb)Q and subtract displacement work from total work for useful closed-system work. Reconcile exergy destruction T₀Sgen with the independent exergy balance. Distinguish exergy exported in waste from destruction inside. Define product and fuel before quoting second-law efficiency.

## Components and coupled systems

Construct a state table with port, fluid, flow, p,T,h,s, phase, quality if defined and property source. Solve split fractions by conservation. Use actual inlet states to calculate isentropic outlets at specified exit pressure. Neglect kinetic changes only when justified.

- Turbine η = (h₁−h₂)/(h₁−h₂s). Compressor or pump η = (h₂s−h₁)/(h₂−h₁). For nearly incompressible liquid approximate isentropic pump rise by vΔp.
- Adiabatic throttling without shaft work gives h₂≈h₁. Determine phase again. A nozzle converts enthalpy into kinetic energy. Use h_total = h+c²/2. For an isentropic constant-γ ideal gas sonic throat p*/p_total = [2/(γ+1)]^(γ/(γ−1)). Check geometry, back pressure and shocks. Across an adiabatic normal shock conserve mass, momentum and total enthalpy and require entropy increase.
- For an insulated exchanger include both streams, then resolve each duty. Check local approach temperatures, pressure losses and phase changes. Use corrected log-mean temperature difference for known terminal states or effectiveness–NTU with the right arrangement. Segment variable properties. Compute entropy production for the complete boundary.
- For thermal transients compare Bi = h_conv(V/A)/k with 0.1 as a screening test for lumped temperature. Otherwise solve the heat equation with explicit initial and boundary conditions. Include radiation with absolute temperatures and justified view factors. Check time-step and mesh convergence.

## Cycle construction

Close every return state and verify Q_net = W_net over a period including auxiliaries. Draw T–s or p–v paths with stated basis. Interpret ∫T ds as heat only for internally reversible paths.

- Rankine: condenser exit → pump → boiler → turbine → condenser. Compute net work over heat added. Include reheat heat input, extraction flows, drain paths and moisture limits. For a nuclear secondary loop distinguish reactor thermal power, steam generator duty and net electrical output.
- Brayton: compressor → heater → turbine → cooler. Benchmark ideal constant-γ efficiency 1−r_p^((1−γ)/γ). Check exhaust is hotter than compressor discharge before recuperation. Include intercooling, reheat, pressure losses and bottoming-cycle heat recovery without double counting.
- For Otto use constant-volume heat addition, Diesel constant-pressure and dual both. Derive each state from compression ratio and specified heat or cutoff. Distinguish air-standard efficiency from measured brake efficiency. Include regenerator effectiveness for Stirling or Ericsson models.
- Vapour compression: evaporator exit 1 → compressor 2 → condenser 3 → valve 4. COP_R = (h₁−h₄)/(h₂−h₁), COP_HP = COP_R + 1 for the same simple boundary. Include superheat, subcooling and parasitics. Compare a measured COP with the reversible limit at the actual cabinet or room and ambient temperatures. The ratio is the second-law efficiency, which allows units tested at different temperatures to be compared more fairly than COP alone. Distinguish steady COP from daily energy use, which also contains cycling, door openings, warm load and controls. For absorption include generator heat, pump work and solution species balances.
- For two reservoirs require η ≤ 1−Tc/Th and COP_R ≤ Tc/(Th−Tc). Use external reservoir temperatures to bound the whole installation. For several heat sources apply entropy and exergy balances directly.
- For ideal moist air use local barometric pressure, pv = RH·psat(T) with fractional RH and humidity ratio 0.622pv/(p−pv). Work per kg dry air. Obtain dew point from psat(Tdp)=pv. Account for condensate mass and enthalpy when cooling below dew point. Distinguish wet-bulb from dew-point temperature.
