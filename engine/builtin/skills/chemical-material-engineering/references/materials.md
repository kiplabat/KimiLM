# Structure, processing and performance

## Trace a mechanism across scales

- Record grade, composition basis, impurity limits, processing sequence, local thermal and deformation history, orientation, environment, aging and specimen geometry. Separate nominal from measured composition. Express the proposed mechanism as a causal sequence and identify a competing explanation.
- Relate bonding and energy minima to stiffness, expansion and transport. Determine lattice, basis, symmetry, sites and defects. For a fully occupied elemental cell check density as nM/(N_A V_cell). Distinguish directions from planes and apply the appropriate metric for noncubic cells. Consider texture when averaging anisotropic properties.
- Minimize Gibbs energy under composition constraints for fixed T,P. Read phases and tie-line endpoints at the specified temperature. For binary α+β use fβ=(C0−Cα)/(Cβ−Cα), fα=1−fβ on the same basis. Check reconstruction. Distinguish phase fractions from microconstituents. Reject coincident endpoints and out-of-field extrapolation.
- Separate equilibrium from kinetics. For a dilute species with constant diffusivity use Fickian transport with stated geometry and boundary conditions. For D=D0 exp(−Q/RT) match molar units and Kelvin. Use ∫D(T(t))dt as a time transformation only for spatially uniform, time-only D and compatible boundaries. Test interface control, grain-boundary paths, segregation or trapping.
- For solidification compare equilibrium and limited back diffusion, cooling rate and gradients. For steels distinguish stable and metastable diagrams, isothermal transformation and continuous cooling. For strengthening separate dislocation motion, solute, grain size, precipitate spacing, recovery and recrystallization. Check toughness and ductility penalties.

## Adapt to the material

| Family | Investigate | Confounder to control |
|---|---|---|
| Metals and coatings | Slip, precipitation, weld zones, residual stress, passivation, galvanic contacts | Surface finish, local chemistry and area ratio |
| Ceramics and glass | Sintering, pore connectivity, flaw populations, thermal shock, transition and crystallization | Specimen volume, finish and cooling schedule |
| Polymers | Molecular mass distribution, chain architecture, crosslinking, crystallinity, glass transition, viscoelasticity | Humidity, test rate and temperature relative to transitions |
| Composites | Interface transfer, fiber orientation, delamination, directional mixture bounds | Void content, volume fractions and layup |
| Electronic, magnetic and optical solids | Carrier concentration and mobility, band structure, domains, dielectric response, absorption and scattering | Contacts, field history, wavelength and temperature |
| Porous and electrochemical materials | Accessible area, tortuosity, ionic and electronic conduction, interfacial kinetics and cycling | Loading, reference electrode, current basis and conditioning |

## Select measurements that distinguish causes

- Use XRF for elemental composition. Check representative sampling, thickness, matrix absorption and enhancement, overlap, blanks, reference materials, drift and detection limits. Preserve counts and live time. For a peak region with a separately measured background, `checks.py counts` returns the net signal, its counting uncertainty, the decision threshold and the detection limit. A net signal above the threshold supports presence. Only the detection limit describes what the method can reliably find. Counting statistics are a lower bound on uncertainty, since overlap, matrix and calibration errors come on top. Distinguish elemental from oxide reporting and document any closure normalization. Convert with `checks.py oxide`, for example La2O3 to La by 0.8527, and confirm the oxidation state assumed by the report. Do not assign crystal phases from composition alone.
- Use XRD for crystalline phases. For nλ=2d sinθ halve reported 2θ first. Verify wavelength, calibration, systematic absences and several reflections. Account for preferred orientation, amorphous content and instrumental broadening. Separate coherent domain size from grain size and strain.
- Combine microscopy and local chemistry with randomized fields, scale calibration, segmentation sensitivity and independent specimens. For DSC/TGA state atmosphere, ramp, mass and baseline. Cross-check assignments against another modality.
- For mechanical tests distinguish engineering and true quantities, compliance, gauge length, rate and loading direction. For crack assessment check geometry factor, mode and small-scale yielding before applying K=Yσ√(πa). Distinguish fatigue initiation, propagation, overload, creep and environmental attack. Preserve fracture evidence and trace back to processing.
- For selection screen hard constraints first. Derive any performance index from load, geometry and free variables. Rank feasible grades by lifetime performance, availability, fabrication, repair, cost and environmental impact. Test rank stability against property scatter and service extremes.
