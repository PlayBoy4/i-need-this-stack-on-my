# Fusion Accessibility and Responsive Skill

## Purpose

Treat accessibility and responsive behavior as product architecture requirements from the first concept, not remediation after implementation.

## When It Is Invoked

Invoke during product architecture, interaction design, component specification, visual design, implementation review, and every visual approval.

## Required Inputs

- Workflow and component specifications
- Real content including long paths, failures, and approvals
- Token contrast and touch values
- Target viewport list
- AccessibilityVerifier and BrowserRuntime evidence

## Questions It Must Answer

1. Can the workflow be completed with a keyboard?
2. Are controls and state changes understandable to screen readers?
3. Is focus visible and predictable?
4. Does reduced motion preserve meaning?
5. Is status understandable without color?
6. Are touch targets at least 44px?
7. Does the primary command remain usable at 200% zoom?
8. Does mobile preserve command-first hierarchy?
9. Does tablet layer context without crowding primary work?

## Required Outputs

- Keyboard and focus specification
- Accessible names, descriptions, roles, and live-region behavior
- Reduced-motion behavior
- Contrast and touch-target requirements
- Desktop, laptop, tablet, phone, and 200% zoom layouts
- Mobile command-first and tablet contextual-layering rules
- Known limitations and required human tests

## Deterministic Checks

- One main landmark and one canonical command form exist.
- All controls have accessible names.
- Tab order follows task order.
- Focus indicators remain visible.
- Status and approval use text plus semantic roles.
- Touch targets meet the tokenized 44px minimum.
- No horizontal document overflow occurs.
- Primary content remains present at 200% zoom.
- Reduced-motion mode stops continuous nonessential motion.
- Declared contrast pairs pass.

## Common Failure Patterns

- Desktop layout merely squeezed onto mobile
- Hover-only disclosure
- Focus theft by status updates
- Color-only states
- Small icon controls
- Motion required to perceive progress
- Fixed widths that clip paths or model IDs
- Accessibility labels added after visual approval

## Forbidden Shortcuts

- Do not mark a required check passed without rendered evidence.
- Do not replace mobile hierarchy with indiscriminate stacking.
- Do not remove information solely to pass zoom.
- Do not use `aria-live` on rapidly changing decorative content.
- Do not rely on automated checks as the only human usability review.

## Evidence Required Before Approval

- AccessibilityVerifier results
- BrowserRuntime screenshots and DOM/AX evidence
- Desktop, laptop, tablet, phone, zoom, and reduced-motion captures
- Keyboard walkthrough
- Contrast and touch-target proof
- Zero untested required automated checks

## Relationship to DESIGN.md

This skill operationalizes the Accessibility, Responsive Rules, Presence, and Voice-Ready sections. `DESIGN.md` remains authoritative.

## Relationship to Existing Design QA Systems

AccessibilityVerifier is the deterministic gate. BrowserRuntime supplies rendered DOM, AX, zoom, motion, and screenshot evidence. DesignQualityReview rejects required failures regardless of advisory review.
