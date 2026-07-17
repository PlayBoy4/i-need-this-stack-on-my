# Fusion Information Architecture Skill

## Purpose

Organize Fusion's information by user need, lifetime, ownership, and evidence source before deciding how it appears.

## When It Is Invoked

Invoke when creating or changing offices, navigation, mission detail, evidence views, Flint views, approvals, diagnostics, filtering, history, or cross-office relationships.

## Required Inputs

- Product architecture brief
- `ExecutiveView` fields and API payload examples
- Mission, verification, approval, capability, and Flint record shapes
- Current navigation and component contracts
- User tasks and frequency assumptions

## Questions It Must Answer

1. Is each item permanent, contextual, transient, inspector-only, diagnostic, or historical?
2. Who owns the information?
3. What evidence creates it?
4. When does it enter and leave attention?
5. What other records does it link to?
6. What is the smallest useful default view?
7. What must be hidden until requested?

## Required Outputs

- Information inventory with one lifecycle class per item
- Canonical object model and ownership map
- Navigation and disclosure model
- Relationship map covering Executive, Missions, Research, Capability Acquisition, Engineering, Flint, Evidence, Approvals, and Diagnostics
- Default, filtered, inspector, and historical views
- Naming and labeling decisions
- Orphaned or duplicated information report

## Deterministic Checks

- Every information item has one lifecycle class and one authoritative source.
- Permanent information has a repeated cross-mission use.
- Transient status is backed by a real event and expires with that state.
- Inspector-only and diagnostic data are hidden from the default workspace.
- Mission, evidence, approval, and memory references remain traceable by ID.
- No information is repeated without a different user purpose.
- Navigation labels describe user contexts, not internal modules.

## Common Failure Patterns

- Mirroring backend modules directly into navigation
- Treating historical records as live status
- Mixing evidence with recommendations
- Duplicating the same mission summary across panels
- Losing provenance when information moves between offices
- Using an expandable card as the answer to every disclosure problem

## Forbidden Shortcuts

- Do not invent an office to hold unclassified information.
- Do not use "Overview" as a substitute for hierarchy.
- Do not expose raw payloads as the default representation.
- Do not merge conflicting evidence into one convenient record.
- Do not hide approval or verification state behind hover interactions.

## Evidence Required Before Approval

- Field-level source map
- Lifecycle classification table
- Relationship diagram with IDs and backlinks
- Examples for default, empty, blocked, and historical states
- Duplicate and orphan audit
- Human approval of navigation and disclosure model

## Relationship to DESIGN.md

This skill applies the Interface Hierarchy and Executive Offices sections. `DESIGN.md` decides what is primary, secondary, peripheral, and hidden; this skill makes those decisions explicit at the information level.

## Relationship to Existing Design QA Systems

Component contracts verify required data and forbidden fake states. Executive View remains the read-only projection for UI truth. Visual QA checks presentation after the information model has been approved.
