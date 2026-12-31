# Appraising biological evidence

## Output structure

Scale this to the request; a single claim may need only the first two parts.

1. **Verdict:** one or two sentences on what the study does and does not establish.
2. **Claim against evidence:** each main claim, the experiment behind it, and whether it is supported, partly supported or unsupported.
3. **Design:** system, controls, unit of replication, sample size, blinding and randomisation.
4. **Main weaknesses:** ranked by how much they threaten the conclusion, not by number.
5. **What would settle it:** the most informative missing evidence, described conceptually.

Credit what was done well. A critique that lists only faults misleads about how far to trust the work.

## Highest-yield checks

- **Unit of replication.** Cells from one animal, or wells from one culture, are not independent. Treating them as such (pseudoreplication) makes p-values too small.
- **Controls.** Look for negative, positive and vehicle controls, and for rescue after a knockout or knockdown.
- **Orthogonal support.** One antibody, one cell line or one guide is a single point of failure.
- **Effect size.** Ask for the size and interval. A small p-value may accompany a trivial effect, and "not significant" is not "no effect".
- **Multiple testing.** In omics, expect false discovery rate control and validation in independent samples.
- **Selection.** Check exclusions, "representative" images, flexible endpoints and differences from the preregistration.
- **Batch effects.** If cases and controls were processed separately, biology and batch cannot be separated.
- **Model relevance.** Check cell-line identity, dose against achievable exposure, and species differences.

## Inference by study type

| Study | Can support | Common overreach |
| --- | --- | --- |
| In vitro biochemistry | Direct interaction, rates | Relevance at cellular concentrations |
| Cell-line perturbation | Requirement in that line | Generality across tissues |
| Animal model | Causation in that species | Human efficacy |
| Observational cohort | Association, prediction | Causation, despite adjustment |
| Mendelian randomisation | Causation, if its assumptions hold | Ignoring pleiotropy |
| Randomised trial | Causal effect on the measured endpoint | Surrogate endpoint read as patient benefit |
| Meta-analysis | Precision across studies | Pooling biased or dissimilar studies |

## Status of the source

Note whether the work is a preprint, and check for corrections, retractions and replications when browsing is available. Peer review reduces errors but does not guarantee correctness. Report funding and conflicts as context, not as proof of bias.
