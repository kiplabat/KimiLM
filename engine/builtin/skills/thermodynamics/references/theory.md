# Foundations and statistical mechanics

## From constraints to predictions

Use the zeroth law to define comparable equilibrium temperatures. Identify which contacts allow energy, volume and particle exchange. Maximise total entropy at fixed isolated totals. For weakly coupled subsystems, variations give equality of 1/T, p/T and −μᵢ/T across the corresponding unconstrained contacts. Include imposed fields and surface work when relevant.

For a simple compressible equilibrium system use dU = T dS − p dV + Σμᵢ dnᵢ. Treat heat and work as path dependent. For a closed system calculate ΔS by integrating δQ_rev/T along any reversible connecting path. For the actual cycle ∮δQ/T_boundary ≤ 0. Check the third-law reference before integrating Cp/T from low temperature. Include latent entropy ΔH_tr/T_tr and residual degeneracy where applicable.

Choose the potential by the controlled variables. At fixed composition and only pressure-volume work, minimise A at fixed T,V and G at fixed T,p. For exchange with reservoirs include their constraints explicitly.

| Potential | Differential at fixed composition | Mixed derivative check |
| --- | --- | --- |
| U | T dS − p dV | (∂T/∂V)S = −(∂p/∂S)V |
| H = U+pV | T dS + V dp | (∂T/∂p)S = (∂V/∂S)p |
| A = U−TS | −S dT − p dV | (∂S/∂V)T = (∂p/∂T)V |
| G = H−TS | −S dT + V dp | (∂S/∂p)T = −(∂V/∂T)p |

Derive each identity by equating mixed derivatives on a smooth branch. For extensive homogeneous systems differentiate Euler's relation U = TS − pV + Σμᵢnᵢ to obtain Σnᵢ dμᵢ = −S dT + V dp. Check composition fits against this constraint.

Set α = (∂V/∂T)p/V and κT = −(∂V/∂p)T/V. Substitute dS = Cp dT/T − Vα dp to derive:
- Cp − Cv = TVα²/κT. Check the ideal gas limit nR.
- dH = Cp dT + V(1 − Tα) dp. For throttling, (∂T/∂p)H = V(Tα − 1)/Cp.
- dU = Cv dT + [T(∂p/∂T)V − p] dV. An EOS alone needs caloric reference data.

Require positive Cv and κT for ordinary stable single phases. Test the constrained curvature of free energy and compare global minima. Distinguish metastability from loss of local stability. Avoid differentiating across a discontinuity.

## Microscopic interpretation

Specify microstates, degeneracies, interactions, conserved quantities and thermodynamic limit. Use β = 1/(k_B T) with energies per particle.
- Fixed E,V,N: count accessible states Ω in a stated energy window. Use S = k_B ln Ω for equiprobable states and −k_B Σpᵢ ln pᵢ otherwise.
- Fixed T,V,N: compute Z = Σgᵢ exp(−βEᵢ) with a log-sum-exp shift. For temperature-independent levels obtain A = −k_B T ln Z, U = −∂β ln Z, Cv = Var(E)/(k_B T²), p = −(∂A/∂V)T,N. Include indistinguishability and phase-space normalisation in classical counting.
- Fixed T,V,μ: sum exp(βμN) Z_N over N to form Ξ. Recover mean N by differentiating ln Ξ with respect to βμ at fixed T,V. Check fluctuations and finite-size effects before assuming ensemble equivalence.

Benchmark a nondegenerate two-level particle with energies 0, ε. For x = βε use q = exp(−x)/(1+exp(−x)), U = εq, Cv/k_B = x²q(1−q). Verify Cv vanishes at both temperature extremes and S approaches k_B ln 2 at high T.

## Beyond equilibrium

Write the local entropy balance and identify conjugate fluxes and forces. For Fourier conduction σ = q·∇(1/T) = k|∇T|²/T². For coupled near-equilibrium transport require the symmetric part of the linear response matrix to be positive semidefinite. Establish microscopic reversibility and time-reversal parity before invoking reciprocity. Compare relaxation and driving times, mean free path and gradient length. If scale separation fails, state which kinetic description or additional measurements are needed.
