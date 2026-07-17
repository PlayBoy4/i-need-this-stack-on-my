# Fusion Visual Evidence Review Skill

## Purpose

Review the implemented interface through actual rendered evidence instead of source-code inspection or a single screenshot.

## When It Is Invoked

Invoke after each bounded workflow implementation, before baseline approval, after responsive changes, and when diagnosing visual or accessibility regressions.

## Required Inputs

- Approved blueprint and component specification
- Running FusionDesk interface
- BrowserRuntime access
- Approved visual baselines
- AccessibilityVerifier output
- Design token, component, and design-quality results

## Questions It Must Answer

1. Does the implementation match the approved hierarchy?
2. Are real states visually distinct and truthful?
3. Is important content clipped, overlapped, or hidden?
4. Does the interface remain coherent across viewport classes?
5. Does 200% zoom preserve the workflow?
6. Does reduced motion preserve meaning?
7. Are changed pixels expected and approved?

## Required Outputs

- Desktop, laptop, tablet, phone, 200% zoom, and reduced-motion captures
- Per-viewport findings
- Layout, overflow, clipping, overlap, and density findings
- Accessibility summary
- Exact pixel-diff result against approved baselines
- Changed-region explanation
- Pass, revise, or reject decision

## Deterministic Checks

- All six required review modes have current evidence.
- Screenshots come from BrowserRuntime, not manually substituted images.
- Required accessibility checks have no `FAILED` or `NOT_TESTED` state.
- Horizontal overflow, key overlap, and clipped primary content are zero.
- Reduced motion reports no continuous nonessential animation.
- Baseline changes require explicit approval and approval history.
- Design-quality deterministic failures are empty.

## Common Failure Patterns

- Reviewing only a wide desktop
- Treating a clean screenshot as interaction proof
- Ignoring long real content
- Approving a baseline automatically
- Masking unstable regions without justification
- Using source inspection instead of rendered AX and layout evidence

## Forbidden Shortcuts

- Do not update approved baselines to make a failing comparison pass.
- Do not omit phone, zoom, or reduced-motion evidence.
- Do not use synthetic UI states that runtime contracts cannot produce.
- Do not accept unexplained changed pixels.
- Do not let advisory Judge output override deterministic evidence.

## Evidence Required Before Approval

- BrowserRuntime screenshot paths and hashes
- Visual baseline records and diff states
- AccessibilityVerifier summaries
- Token and component validation
- DesignQualityReview result
- Human approval for intentional baseline changes

## Relationship to DESIGN.md

This skill proves that implementation satisfies the hierarchy, visual rules, Presence truth, accessibility requirements, and forbidden patterns in `DESIGN.md`.

## Relationship to Existing Design QA Systems

BrowserRuntime is the rendering and evidence mechanism. AccessibilityVerifier, VisualBaselineManager, DesignTokenValidator, component contracts, and DesignQualityReview remain the canonical deterministic proof chain.
