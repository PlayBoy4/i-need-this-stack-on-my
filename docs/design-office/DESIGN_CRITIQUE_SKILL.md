# Fusion Design Critique Skill

## Purpose

Critique design directions against Fusion's product identity, operational usefulness, and evidence rather than rewarding technical validity or visual polish alone.

## When It Is Invoked

Invoke after alternatives are produced, before human selection, after a bounded implementation, and before any visual baseline approval.

## Required Inputs

- Product brief and success criteria
- Alternatives or implemented screenshots
- Real workflow and data examples
- `DESIGN.md`
- Accessibility, token, component, and visual evidence
- Stated constraints and unresolved decisions

## Questions It Must Answer

1. Is this distinctly Fusion?
2. Is it calm, premium, spatial, intelligent, and focused?
3. Is every state truthful?
4. Is the hierarchy coherent?
5. Is it emotionally compelling without spectacle?
6. Is it operationally usable for repeated work?
7. What should be rejected, revised, or preserved?

## Required Outputs

- Score from 0 to 10 for each criterion
- Evidence for every score
- Deterministic failures
- Strongest and weakest aspects
- Rejection or revision decision
- Specific next action
- Comparison against alternatives

## Scoring Criteria

- distinctly Fusion
- calm
- premium
- spatial
- intelligent
- truthful
- focused
- coherent
- emotionally compelling
- operationally usable

## Deterministic Checks

- A generic design fails even if technically valid.
- Any score without cited evidence is invalid.
- `distinctly Fusion`, `truthful`, `focused`, `coherent`, and `operationally usable` must each score at least 8.
- No criterion may score below 6 for approval.
- Accessibility, component-contract, token, or visual-regression failures force rejection.
- Fable or another Judge cannot override deterministic failures.

## Common Failure Patterns

- Politeness replacing criticism
- Averaging away a critical failure
- Praising visual polish without workflow proof
- Calling copied conventions "familiarity"
- Treating generic SaaS composition as premium
- Scoring from a single viewport

## Forbidden Shortcuts

- Do not approve because implementation effort was high.
- Do not conceal weak directions instead of rejecting them.
- Do not use brand color as proof of distinctiveness.
- Do not let model preference override evidence.
- Do not critique only aesthetics.

## Evidence Required Before Approval

- Completed scorecard
- Screenshot and workflow references
- Deterministic QA results
- Rejected-alternative record
- Human selection or approval
- Remaining risk statement

## Relationship to DESIGN.md

The critique criteria interpret `DESIGN.md` as a product constitution. Where subjective judgment conflicts with an explicit rule, the explicit rule wins.

## Relationship to Existing Design QA Systems

`DesignQualityReview` supplies deterministic gates and evidence references. Fable design review is advisory after those gates pass. VisualBaselineManager and AccessibilityVerifier provide the rendered proof used in scoring.
