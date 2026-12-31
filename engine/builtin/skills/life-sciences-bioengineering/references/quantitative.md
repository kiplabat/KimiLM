# Quantitative biophysics and biochemistry

Show the working, carry units, and state the temperature. Use code for anything beyond simple arithmetic.

## Scales for plausibility checks

| Quantity | Approximate value |
| --- | --- |
| kT at 298 K | 4.11 pN·nm; 0.592 kcal/mol; 2.48 kJ/mol |
| Tenfold change in Kd at 298 K | 1.36 kcal/mol; 5.71 kJ/mol |
| Debye length at 150 mM monovalent salt | 0.8 nm |
| Diffusion-limited association | 10^8 to 10^9 M^-1 s^-1 |
| 1 molecule in 1 fL (about one *E. coli*) | 1.7 nM |
| Nernst slope at 37 °C, monovalent ion | 61.5 mV per tenfold ratio |

## Binding

- Kd = koff / kon, and ΔG° = RT ln(Kd / 1 M).
- Fraction bound = [L] / (Kd + [L]), where [L] is **free** ligand. If the receptor concentration is near or above Kd, ligand depletion makes the apparent Kd wrong; use the quadratic binding equation.
- Affinity does not give rates. Two ligands with equal Kd can differ greatly in residence time, 1 / koff.
- Affinity is one binding site; avidity is the combined effect of several.
- A Hill coefficient above 1 indicates cooperativity. It is not the number of sites.

## Enzymes

- v = Vmax[S] / (Km + [S]), assuming steady state, initial rates and substrate in excess of enzyme.
- Km = (koff + kcat) / kon. It approximates Kd only when kcat is much smaller than koff.
- Compare substrates by kcat / Km, not by kcat or Km alone.
- IC50 depends on assay conditions. For a competitive inhibitor, IC50 = Ki(1 + [S] / Km), so IC50 values from different assays are not directly comparable.
- Enzymes speed the approach to equilibrium; they do not shift it. Coupling to another reaction, such as ATP hydrolysis, does.

## Energetics and transport

- ΔG = ΔG°′ + RT ln Q. Cellular direction follows ΔG, not ΔG°′.
- Similar ΔG values can hide large opposing changes in ΔH and TΔS.
- Diffusion time in three dimensions is about x² / 6D, so doubling the distance takes four times as long.

## Common errors

- Confusing total with free concentration
- Comparing constants measured at different temperature, pH or salt
- Reading a log2 fold change as a fold change: log2 = 2 means fourfold
- Reporting more significant figures than the assay supports
