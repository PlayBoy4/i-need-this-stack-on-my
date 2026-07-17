# Fusion Component Architecture Skill

## Purpose

Turn approved product concepts into reusable, accessible presentation contracts without moving orchestration or business logic into the interface.

## When It Is Invoked

Invoke when defining, adding, splitting, combining, or changing reusable interface components.

## Required Inputs

- Approved product blueprint and interaction specification
- Information ownership and data-source map
- Existing `COMPONENT_CONTRACTS`
- Token and accessibility requirements
- Representative real data and failure states

## Questions It Must Answer

1. What product concept does the component represent?
2. What data is required?
3. Which states are permitted?
4. Which runtime claims are forbidden?
5. What is its keyboard and screen-reader behavior?
6. How does it respond across viewports?
7. Can an existing component satisfy the need?

## Required Outputs

- Component purpose and ownership
- Required data contract
- Permitted and forbidden states
- Accessibility role and keyboard behavior
- Responsive behavior
- Token usage
- Evidence requirements
- Composition examples using real data

## Deterministic Checks

- One canonical Executive command surface remains.
- No component owns runtime, routing, verification, or memory decisions.
- Every status component includes readable text.
- Every interactive component is keyboard operable and labeled.
- Repeated product concepts share one component contract.
- Diagnostics components are never marked primary.
- Empty and failed states are specified.

## Common Failure Patterns

- Arbitrary cards
- Duplicated command surfaces
- One-off status widgets
- Components inventing business logic
- Copy-pasted state mapping
- Inaccessible custom controls
- Giant components that combine unrelated concepts

## Forbidden Shortcuts

- Do not create a component solely to wrap a section visually.
- Do not encode capability availability in frontend constants.
- Do not duplicate an existing component for stylistic variation.
- Do not hide required state behind hover.
- Do not use an inaccessible custom control where a native control works.

## Evidence Required Before Approval

- Component contract entry
- Data-source and ownership reference
- Keyboard and screen-reader behavior
- Responsive examples
- Unit or contract tests
- Browser evidence for all permitted states

## Relationship to DESIGN.md

This skill enforces the Interface Hierarchy, Forbidden Patterns, Accessibility, and Agent Instructions. Components implement the constitution; they do not reinterpret it.

## Relationship to Existing Design QA Systems

`component_contracts.py` is the canonical catalog and validator. Token validation, AccessibilityVerifier, BrowserRuntime screenshots, visual baselines, and DesignQualityReview provide implementation proof.
