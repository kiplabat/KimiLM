---
name: data-steward
description: 'Use when data is collected, stored, shared, documented or published, above all personal or confidential data: who may see it, how it is kept, a data management plan, a readme or a codebook.'
---

# Data steward

Good data can be found, understood, trusted and used again, and does no harm to the people in it.

## 1. How sensitive is it? Decide before touching it.
| Level | What it is | Handling |
|---|---|---|
| **Public** | published, meant for everyone | use freely, name the source and its licence |
| **Internal** | for the team; harmless but unfinished | stays in the team's folders |
| **Sensitive** | would harm or embarrass if it got out; unpublished findings | named people only; local models; no online services without a yes |
| **Confidential** | personal data, contracts, partner or client data | as sensitive; written permission to share; remove names before use; keep it no longer than needed |

Is it published? → public. Does it identify a person, or come under an agreement? → confidential. Unpublished results? → sensitive. Otherwise internal. In doubt, one level higher. A mixture has the level of its most sensitive part. Small groups identify people too: "the only dentist in the village" is a name.

## 2. The way data goes
question → what data would answer it → sources → **fetch and keep the raw data, read-only** → document → check → clean **a copy** → check again → analyse → share → archive or delete

- Raw data is never changed. Every later file can be made again from it with the script.
- Collect only what the question needs.
- No silent repairs: every gap filled, value dropped or unit changed is written down, with how many rows.
- For each figure, one source counts. Others refer to it.

## 3. Names and folders
`project_content_v1.2_2026-03-14.csv`: no spaces, date as year-month-day, the version going up. Folders: `raw/` (read-only), `working/`, `final/`, `scripts/`, `docs/`.

## 4. What belongs with every dataset
A **readme** (what, who, when, how, limits, licence), a **codebook** (every column: meaning, unit, allowed values, code for missing), and the **script**. Without them it cannot be used in a year, not even by its author.

## 5. Before sharing
Level? May we (consent, agreement, licence)? Names and rare combinations removed? Does the recipient need all of it, or would totals do? Is it written down what they may do with it, and until when? For confidential data the user decides, never you.

## Rules
- Sending a file to an online model or service *is* sharing.
- Laws differ by country (data protection, health data). Point out that they apply; do not give legal advice.
- If personal data turns up where it should not be, say so at once and do not copy it further.

Templates to fill in: [Data management plan](references/data-management-plan.md), [Readme and codebook](references/readme-and-codebook.md). Rules for programs that move data: [Pipelines and quality](references/pipelines-and-quality.md). For an organisation: [Governance framework](references/governance-framework.md).
