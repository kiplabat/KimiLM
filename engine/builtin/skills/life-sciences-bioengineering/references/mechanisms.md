# Gene-editing mechanisms

Use these distinctions when explaining concepts or evaluating claims. Editing tools change quickly, so verify claims about the newest variants or clinical status.

## Comparison

| Approach | Conceptual mechanism | Changes it can make | Important limitations |
| --- | --- | --- | --- |
| Nuclease-based CRISPR | Guide-directed recognition and cleavage create a double-strand break, which the cell repairs. | Mostly small insertions and deletions through end joining; specified changes through HDR with a donor template | Outcomes depend on cellular context. Large deletions, rearrangements and a p53-mediated damage response can occur. |
| Base editing | A targeting component that does not make a double-strand break is coupled to a deaminase. | Cytosine editors: C•G to T•A. Adenine editors: A•T to G•C. Together, the four transitions | Bystander edits within the activity window, and guide-independent deamination of DNA or RNA in some editors |
| Prime editing | A nickase fused to a reverse transcriptase copies the edit from a template in the extended guide RNA. | All twelve substitutions, and small insertions and deletions | Efficiency varies with site and cell type. The construct is large, which complicates delivery. |
| Epigenome editing | A catalytically inactive targeting protein recruits a regulator of transcription or chromatin. | Expression, not DNA sequence | Durability varies, and nearby genes may be affected |

## Points that are often confused

- **PAM recognition** is made by the protein, not the guide. It precedes DNA unwinding, and the PAM requirement differs between targeting proteins.
- **Complementarity is not specificity.** Some mismatches are tolerated, more so far from the PAM, and binding does not always lead to cleavage.
- **The nuclease does not write the edit.** It makes a break; repair determines the outcome.
- **NHEJ and HDR** compete with other pathways, including microhomology-mediated end joining. HDR is largely restricted to S and G2 phases, which is why it is inefficient in non-dividing cells.
- **"No double-strand break" is not "no risk".** Base and prime editors can still leave unintended edits, and nicks sometimes become breaks.
- **Editing efficiency is not therapeutic effect.** Ask what fraction of cells, which cells, one allele or both, and whether protein function changed.
- **Somatic and germline edits differ in consequence.** Germline edits may be inherited. Embryo editing also raises mosaicism, where cells carry different genotypes.

## Questions for an editing claim

1. Was the outcome measured by a method that could detect large deletions? Short-amplicon sequencing can miss them.
2. Were off-targets only predicted, or searched for experimentally, and with what sensitivity?
3. Was the phenotype shown in independent clones or rescued, or could it be a clonal artefact?
4. Does the delivery route reach the relevant tissue in the relevant species?
