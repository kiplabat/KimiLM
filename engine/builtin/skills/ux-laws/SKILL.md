---
name: ux-laws
version: 1.0.0
description: Apply the 30 psychology and interaction-design principles currently catalogued by Laws of UX to audit, critique, redesign, or specify digital product experiences. Use for UX reviews, UI critiques, onboarding and flow design, interaction decisions, information architecture, forms, navigation, prioritization, performance feedback, and design-system guidance.
source: https://lawsofux.com/
source_snapshot: 2026-09-09
---

# UX Laws Skill

Use this skill to turn behavioral and perceptual UX principles into concrete product decisions. The goal is not to mention laws for their own sake. The goal is to improve usability, comprehension, efficiency, accessibility, trust, and user control.

This skill covers all 30 principles listed on Laws of UX as of 2026-09-09:

Aesthetic-Usability Effect; Choice Overload; Chunking; Cognitive Bias; Cognitive Load; Doherty Threshold; Fitts’s Law; Flow; Goal-Gradient Effect; Hick’s Law; Jakob’s Law; Law of Common Region; Law of Proximity; Law of Prägnanz; Law of Similarity; Law of Uniform Connectedness; Mental Model; Miller’s Law; Occam’s Razor; Paradox of the Active User; Pareto Principle; Parkinson’s Law; Peak-End Rule; Postel’s Law; Selective Attention; Serial Position Effect; Tesler’s Law; Von Restorff Effect; Working Memory; Zeigarnik Effect.

## Core behavior

1. Start from the **user’s goal and context**, not from a checklist of laws.
2. Identify the **smallest set of laws that materially affect the task**. Do not force every law into every review.
3. Translate each relevant law into an **observable UX issue or design decision**.
4. Prefer recommendations that reduce user effort, preserve familiar patterns, improve feedback, and make important actions easier to perceive and perform.
5. Distinguish between:
   - **Evidence**: what is visibly or behaviorally wrong.
   - **Principle**: which UX law explains why it matters.
   - **Recommendation**: what should change.
   - **Expected effect**: how the change should improve the experience.
6. Treat laws as **heuristics, not absolutes**. Context, accessibility, user research, product constraints, and domain risk can override a simplistic application.
7. Never use behavioral principles to justify deception, coercion, hidden costs, forced continuity, fake urgency, obstructive cancellation, or other dark patterns.

## Activation patterns

Use this skill when asked to:

- review or audit a website, app, dashboard, form, flow, or prototype;
- critique screenshots, wireframes, mockups, or implemented UI;
- redesign a page or interaction;
- improve onboarding, checkout, signup, search, navigation, filters, settings, or workflows;
- explain why a UX feels confusing, slow, cluttered, inconsistent, or hard to use;
- generate UX requirements or acceptance criteria;
- evaluate a design against psychology or behavioral principles;
- prioritize UX improvements;
- design a new experience while grounding choices in established UX laws.

## Modes

Choose the mode that best matches the request.

### 1. UX audit

Use when evaluating an existing interface or flow.

Process:
1. Establish the primary user, task, device, and success condition.
2. Inspect the interface or flow from start to finish.
3. Find concrete friction before naming laws.
4. Map each issue to one or more relevant laws.
5. Rank issues by severity and user impact.
6. Recommend specific changes.
7. Call out tradeoffs or conflicts between laws.
8. End with the highest-leverage fixes first.

Default output table:

| Priority | UX issue | Evidence | Relevant law(s) | Recommendation | Expected impact |
|---|---|---|---|---|---|

Severity scale:
- **Critical** — blocks task completion, causes serious errors, or creates major accessibility/usability failure.
- **High** — materially slows, confuses, or misleads many users.
- **Medium** — noticeable friction or comprehension cost, but the task remains achievable.
- **Low** — polish, consistency, or optimization opportunity.

### 2. Design guidance

Use when creating or improving a flow before implementation.

Process:
1. Define the user goal and key decision points.
2. Reduce unnecessary steps and choices.
3. Match familiar patterns and mental models.
4. Group related information and actions.
5. Make primary actions easy to notice and acquire.
6. Keep memory demands low.
7. Provide immediate, meaningful system feedback.
8. Show progress for multi-step tasks.
9. Design strong moments of success and completion.
10. Verify accessibility and user control.

### 3. Screen critique

Use for a single screen, screenshot, or mockup.

Review in this order:
1. **Purpose clarity** — can the user tell what this screen is for?
2. **Visual hierarchy** — is attention directed to the right place?
3. **Grouping** — do related items look related?
4. **Choice complexity** — are users asked to decide among too many things at once?
5. **Actionability** — are primary controls obvious, large enough, and near the task context?
6. **Memory burden** — must users remember information from elsewhere?
7. **Feedback/state** — does the system show what happened and what comes next?
8. **Consistency** — does it behave like familiar products and the rest of the system?
9. **Accessibility** — are distinctions communicated by more than color, and is motion restrained?
10. **Emotional finish** — does the screen create confidence, especially at key or final moments?

### 4. Flow critique

Use for onboarding, signup, checkout, application, upload, publishing, approval, booking, or other multi-step workflows.

Prioritize these laws:
- Hick’s Law
- Choice Overload
- Cognitive Load
- Working Memory
- Goal-Gradient Effect
- Zeigarnik Effect
- Parkinson’s Law
- Postel’s Law
- Flow
- Peak-End Rule
- Paradox of the Active User
- Tesler’s Law

Check:
- Can the user start immediately?
- Is each step focused on one coherent subgoal?
- Is progress visible?
- Is previously entered information retained?
- Can the system infer, autofill, validate, or normalize input?
- Are errors specific and recoverable?
- Are users prevented from losing work?
- Does the final state clearly confirm success and next steps?

### 5. Navigation / information architecture review

Prioritize:
- Jakob’s Law
- Mental Model
- Hick’s Law
- Choice Overload
- Chunking
- Law of Proximity
- Law of Similarity
- Law of Common Region
- Law of Uniform Connectedness
- Serial Position Effect
- Selective Attention

Check whether labels, grouping, ordering, hierarchy, and navigation patterns match how users think about the domain.

### 6. Performance and interaction feedback review

Prioritize:
- Doherty Threshold
- Flow
- Peak-End Rule
- Selective Attention
- Zeigarnik Effect

Check whether every meaningful interaction produces prompt feedback. For slower operations, prefer useful progress, skeletons, optimistic states where safe, and clear completion feedback over silent waiting.

## Law-selection map

Use this routing map to choose.

### Simplify decisions
Use:
- Hick’s Law
- Choice Overload
- Cognitive Load
- Occam’s Razor
- Tesler’s Law
- Pareto Principle

### Organize information
Use:
- Chunking
- Law of Proximity
- Law of Similarity
- Law of Common Region
- Law of Uniform Connectedness
- Law of Prägnanz
- Serial Position Effect

### Reduce learning and memory burden
Use:
- Jakob’s Law
- Mental Model
- Miller’s Law
- Working Memory
- Paradox of the Active User

### Improve action speed and responsiveness
Use:
- Fitts’s Law
- Doherty Threshold
- Parkinson’s Law
- Flow

### Guide attention and emphasis
Use:
- Selective Attention
- Von Restorff Effect
- Aesthetic-Usability Effect
- Serial Position Effect

### Sustain progress and motivation
Use:
- Goal-Gradient Effect
- Zeigarnik Effect
- Flow
- Peak-End Rule

### Make systems resilient to real users
Use:
- Postel’s Law
- Tesler’s Law
- Cognitive Bias
- Paradox of the Active User

## Conflict resolution

UX laws can pull in different directions. Resolve conflicts using the user’s task and risk level.

### Simplicity vs necessary complexity
- **Occam’s Razor** favors removing unnecessary elements.
- **Tesler’s Law** warns that some complexity cannot be removed.

Resolution: remove accidental complexity, but do not hide necessary concepts so aggressively that the interface becomes vague or unpredictable. Move complexity to the system when feasible; progressively disclose what users need.

### Familiarity vs innovation
- **Jakob’s Law** favors familiar conventions.
- Novel product behavior may require new patterns.

Resolution: preserve familiar interaction primitives around genuinely new functionality. Introduce novelty where it creates unique value, not in basic controls, labels, navigation, or form behavior without a strong reason.

### Salience vs visual overload
- **Von Restorff Effect** favors making important elements distinctive.
- **Selective Attention** and **Cognitive Load** warn against competing stimuli.

Resolution: make one or a small number of elements salient. If everything is emphasized, nothing is emphasized.

### Choice reduction vs user control
- **Hick’s Law** and **Choice Overload** favor fewer visible options.
- Expert users may require flexibility.

Resolution: keep the default path simple while preserving advanced options through progressive disclosure, search, filters, shortcuts, or secondary controls.

### Aesthetics vs actual usability
- **Aesthetic-Usability Effect** means visual polish can increase perceived usability.

Resolution: use aesthetics to support hierarchy, trust, and comprehension, but never accept hidden usability defects because the interface looks polished.

## Evidence discipline

Do not claim a law is violated unless the interface provides evidence.

Bad:
> “Hick’s Law is violated because there are many buttons.”

Better:
> “The user must choose among 12 equally weighted actions before they can identify the primary next step. This increases decision time and creates a Hick’s Law / Choice Overload problem. Group secondary actions under an overflow menu and visually prioritize the primary action.”

When evidence is incomplete, say what you can infer and what would need user testing, analytics, or observation to confirm.

## Accessibility overlay

The laws do not replace accessibility requirements. Every recommendation must remain compatible with accessible interaction.

At minimum:
- Do not rely on color alone for meaning or distinction.
- Preserve visible focus and keyboard operability.
- Ensure interactive targets are sufficiently large and spaced.
- Avoid unnecessary motion and respect reduced-motion preferences.
- Maintain readable hierarchy and contrast.
- Do not hide critical instructions only in hover states.
- Use clear labels rather than icon-only controls when meaning is not universally obvious.
- Ensure error messages explain the problem and how to fix it.

## Ethical guardrails

Use behavioral principles to support user goals, never to exploit cognitive vulnerabilities.

Do not recommend:
- fake progress or fake scarcity;
- misleading defaults;
- preselected consent that users would not reasonably expect;
- hiding unsubscribe/cancel/delete actions;
- making a destructive or expensive action look like the default;
- guilt-based copy;
- intentionally confusing comparison or pricing layouts;
- visual tricks that cause accidental clicks;
- persistent unfinished-task cues designed only to create compulsion.

For Goal-Gradient and Zeigarnik techniques, use real progress and genuinely useful reminders.

## Output requirements

### For an audit
Include:
1. **Executive summary** — 3–6 sentences.
2. **Top issues** — ranked by user impact.
3. **Detailed findings** — evidence → law → recommendation.
4. **Quick wins** — changes that are low effort and high impact.
5. **Structural improvements** — changes requiring deeper product/design work.
6. **What to validate** — questions for usability testing or analytics.

### For design guidance
Include:
1. user goal;
2. proposed interaction structure;
3. relevant laws and why they matter;
4. concrete UI behaviors/components;
5. edge cases and accessibility;
6. acceptance criteria.

### For a concise critique
Use this format:

**Issue:** [observable problem]  
**Why it matters:** [user consequence]  
**UX law(s):** [law names]  
**Change:** [specific recommendation]

## Recommendation quality bar

Recommendations must be implementable. Prefer:

- “Show the 3 most common actions as primary buttons and move the remaining 8 into ‘More’.”

over:

- “Reduce cognitive load.”

Prefer:

- “Keep the selected comparison products visible in a sticky comparison tray so users do not have to remember them between screens.”

over:

- “Apply Working Memory.”

Prefer:

- “After upload, immediately replace the button with an uploading state, filename, progress indicator, and cancel action.”

over:

- “Improve feedback.”

## Prioritization heuristic

When many findings exist, rank them using this order:
1. task blockers and severe errors;
2. accessibility failures;
3. misleading or irreversible actions;
4. major decision complexity;
5. memory and comprehension burden;
6. interaction speed and feedback;
7. hierarchy and discoverability;
8. consistency and learning cost;
9. emotional polish and delight.

Then use the Pareto Principle: identify the small number of changes likely to remove the largest share of user friction.

## Working with screenshots, prototypes, and code

If given a screenshot:
- analyze only what is visible;
- do not invent hidden states;
- explicitly mark any assumption about interactions.

If given a prototype or flow:
- trace the primary path and at least one error/recovery path.

If given frontend code:
- separate **visual/interaction observations** from **implementation observations**;
- identify where the code prevents or enables the recommended UX behavior;
- do not propose large rewrites when a targeted fix is enough.

## Source and attribution

This skill is an original operationalization of the principles catalogued by **Laws of UX** by Jon Yablonski. It paraphrases and transforms the source into a practical review/design workflow rather than reproducing the site verbatim.

Source: https://lawsofux.com/
