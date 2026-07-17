# Fusion Visual System Skill

## Purpose

Create a calm, premium, spatial, intelligent visual system that expresses hierarchy and state while keeping the user's work central.

## When It Is Invoked

Invoke for typography, color, spacing, surfaces, depth, density, glow, motion, state emphasis, or any new visual primitive.

## Required Inputs

- Approved product and information architecture
- `DESIGN.md`
- `dashboard/static/design-tokens.json`
- Existing token validation and contrast results
- Representative content at all target viewports
- Approved visual baselines

## Questions It Must Answer

1. What is the visual hierarchy?
2. Which content must be quiet, active, waiting, verified, or failed?
3. What density supports repeated executive use?
4. Where is depth functional?
5. Is glow communicating state or merely decorating?
6. Does typography support scanning and sustained reading?
7. Does the system remain coherent without motion?

## Required Outputs

- Hierarchy specification
- Typography scale and usage
- Spacing and density rules
- Surface and depth model
- Semantic state treatment
- Motion and reduced-motion behavior
- Token additions or changes with rationale
- Examples across desktop, tablet, phone, zoom, and reduced motion

## Deterministic Checks

- All governed values resolve through the machine-readable token source.
- Raw required color or spacing values produce zero warnings.
- Semantic colors always include text or structural meaning.
- Large type is reserved for true primary moments.
- Nested cards and decorative panels are absent.
- Glow has a named state purpose.
- Reduced-motion mode removes nonessential animation.
- Contrast pairs meet their declared minimums.

## Common Failure Patterns

- One-note cyan or dark-blue theming
- Excessive glow and glass effects
- Decorative gradients replacing hierarchy
- Oversized headings inside operational panels
- Arbitrary spacing and radii
- Dense dashboard metrics
- Motion used to imply activity

## Forbidden Shortcuts

- Do not edit generated token CSS by hand.
- Do not bypass tokens to match a screenshot quickly.
- Do not use color alone for status.
- Do not add ornamental motion without a real state.
- Do not imitate another product's visual language.

## Evidence Required Before Approval

- Token diff and generated CSS validation
- Contrast results
- Representative screenshots
- Reduced-motion evidence
- Density and hierarchy rationale
- Visual comparison against approved baselines

## Relationship to DESIGN.md

`DESIGN.md` defines the canonical visual direction and constraints. This skill applies its Visual System rules through the current machine-readable token implementation.

## Relationship to Existing Design QA Systems

`DesignTokenValidator` and `generate_design_tokens.py` are authoritative for token proof. AccessibilityVerifier checks contrast and motion. VisualBaselineManager and DesignQualityReview gate rendered changes.
