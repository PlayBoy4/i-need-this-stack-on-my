# Fusion Flint Experience Skill

## Purpose

Make verified memory understandable through relationships, provenance, conflict, decisions, and history while keeping Flint as the canonical memory system.

## When It Is Invoked

Invoke for memory search, recall, linked records, evidence trails, decisions, conflicts, history, filtered views, clusters, or spatial memory inspection.

## Required Inputs

- Real Flint records and retrieval results
- Relevance scores and explanations
- Trust, verification, provenance, and conflict metadata
- Mission, source, decision, and evidence identifiers
- Approved product and information architecture

## Questions It Must Answer

1. Why was this memory retrieved?
2. What evidence supports it?
3. What does it link to?
4. Is it trusted, untrusted, stale, or conflicting?
5. What decision used it?
6. What changed over time?
7. Which filtered or spatial view helps the current task?

## Required Outputs

- Memory object and relationship model
- Backlink and evidence-trail behavior
- Conflict and decision presentation
- Provenance and history views
- Filter definitions
- Cluster or spatial-inspection proposal where justified
- Empty, untrusted, stale, and conflicting states

## Deterministic Checks

- Every displayed memory has a Flint record ID.
- Retrieval results show relevance score and explanation.
- Trusted state requires verification evidence.
- Conflicts preserve both original records.
- Backlinks resolve to existing records or show a broken-reference state.
- Spatial position never changes truth, ranking, or trust.
- Filters do not silently discard conflicting evidence.

## Common Failure Patterns

- Copying Obsidian's UI
- Treating every record as a note
- Graphs without a user question
- Hiding provenance to reduce visual complexity
- Merging conflicts into one summary
- Presenting model text as trusted semantic memory
- Using spatial layout as decoration

## Forbidden Shortcuts

- Do not create a second memory store.
- Do not write trust decisions from the UI.
- Do not fabricate backlinks or clusters.
- Do not equate recency with relevance.
- Do not make a graph the default when a filtered list answers the task better.

## Evidence Required Before Approval

- Real Flint fixture records
- Provenance and trust examples
- Conflict-preservation example
- Retrieval score and explanation
- Backlink integrity check
- Browser evidence for list, inspector, filtered, and spatial modes

## Relationship to DESIGN.md

This skill implements the Memory / Flint office guidance: memory visibility must reflect real saved and recalled records and must not imply external synchronization that does not exist.

## Relationship to Existing Design QA Systems

`FlintRetrieval` remains the ranking and trust authority. Component contracts govern memory items. Accessibility and visual QA verify presentation; they never determine memory truth.
