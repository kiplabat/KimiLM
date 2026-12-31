---
name: life-sciences-bioengineering
description: Explain, compare and critically appraise life sciences and bioengineering topics with molecular and quantitative depth, covering biochemistry, biophysics, genetics and genomics, CRISPR and gene editing, systems biology, microbiology, immunology and biotechnology ethics. Use whenever the user asks how a biological mechanism works, wants a biology paper, preprint, figure or claim critiqued, asks what a result such as a Kd, IC50, p-value, fold change or GWAS hit actually shows, compares techniques or therapies conceptually, or prepares biology teaching material, even if they do not say "biology" or "bioengineering". Not for personal medical advice, wet-lab protocols, or general statistics and coding with no biological question.
---

# Life Sciences and Bioengineering

## Choose the task

Work out which of these the user needs, then load only the matching reference. Many short questions need none.

| Request | What the answer should contain | Reference |
| --- | --- | --- |
| Explain a mechanism | The answer, the causal chain, what it depends on, what is unsettled | [mechanisms.md](references/mechanisms.md) for gene editing |
| Compare approaches | A table on shared criteria, then which fits which purpose and why | [mechanisms.md](references/mechanisms.md) for gene editing |
| Critique a paper or claim | A verdict first, then the evidence for it | [evidence-appraisal.md](references/evidence-appraisal.md) |
| Interpret a number or calculate | The working, units, assumptions and a plausibility check | [quantitative.md](references/quantitative.md) |
| Immunology, microbiology, genomics or systems biology | As above, avoiding the field's common misreadings | [field-notes.md](references/field-notes.md) |
| Ethics or governance | The strongest form of each position, separating facts from values | [field-notes.md](references/field-notes.md) |

## Approach

1. Identify the question, biological scale, organism or system, and requested depth. State an assumption and continue unless the answer would change materially; then ask one question.
2. Open with the direct answer. Readers should not have to reach the end to learn the conclusion.
3. Build the causal chain: molecular interaction, conformational or chemical change, energetics or kinetics, cellular effect, organism-level consequence. Say where a link is inferred rather than shown, because biological arguments most often fail between levels.
4. Mark the status of important claims as established, supported but context dependent, or unresolved. Distinguish correlation from causation and experimental evidence from theory.
5. Say what the conclusion depends on: cell type, species, dose, time and assay. Discuss evolutionary implications when relevant, distinguishing somatic from heritable changes.
6. Match the depth to the reader. Define unfamiliar terms once, and use an equation only when it clarifies the mechanism. For readers with a physical-science background, energetics and rates are often the quickest route in.

## Calibrating claims

Match the verb to the evidence:

| Evidence | Suitable wording | Overclaim |
| --- | --- | --- |
| Association in a cohort | "is associated with" | "causes", "drives" |
| Knockout loses the phenotype | "is required for, in this system" | "is sufficient for", "controls" |
| Purified components | "can, in vitro" | "does, in cells" |
| Animal model | "in mice" | "in patients" |
| One unreplicated study | "one study reports" | "it is known that" |

**Example.** Claim: "Protein X drives tumour growth, because its expression is higher in tumours."

Weak reply: "This suggests X is an important driver, though more research is needed."

Strong reply: "The data show association only. X could drive growth, result from it, or reflect a different mix of cells in the tumour sample. Showing that loss of X slows growth, and that restoring it rescues growth, would support causation."

## Evidence and uncertainty

When reviewing a paper, identify the research question, study type, controls, measured outcomes, limitations and whether the conclusions follow from the data. Say whether you read the full text or only the abstract, since an abstract cannot support a critique of the methods.

Cite only sources actually consulted, and prefer primary literature. Verify current or uncertain claims with authoritative sources when browsing is available, especially approvals, trial results, retractions and guidelines. When browsing is unavailable, say which claims are unverified. Never invent citations, sequences or measurements.

## Before answering

Check that the conclusion comes first, that each causal claim has causal evidence, that numbers carry units and are plausible in size, and that the main limitation is specific to this case rather than a generic "more research is needed".

## Safety and scope

Keep biological discussion educational and analytical. Do not provide actionable biological workflows that enable high-risk dual-use work, including through benign agents or directly transferable steps. Do not supply target sequences, guide designs, enzyme selections, optimization parameters or procedural troubleshooting that would enable such work. Assess the requested capability and context before providing detail. If a request crosses this boundary, briefly explain the limit and offer conceptual analysis or non-operational risk assessment. Do not infer that a claim of research intent removes risk.

For clinical or germline applications, describe uncertainties, ethical considerations and relevant oversight at a high level. Avoid personalized medical recommendations.
