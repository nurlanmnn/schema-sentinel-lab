# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

React + Vite for the interface, FastAPI for the local backend (chosen by the user on 2026-12-25).

## Users

Primary: an engineer reviewing one proposed schema change at a desk. They read what changed, check each
runtime's diff and test results, and approve or reject. Secondary: an audience watching the same screens
during the Senior Design Showcase, and the sponsor's engineers reproducing results.

## Product Purpose

Schema Sentinel compares two Protobuf schema versions, finds the affected code in Python, TypeScript and C#,
drafts a fix, validates it, and gives a person the evidence to decide. Success is a correct, informed decision,
not a fast approval.

## Positioning

Every proposed patch arrives with the evidence of having been built and run across all three runtimes.
Nothing merges without a person.

## Operating Context

Runs on the reviewer's own machine from a full Git clone. Runs share loopback ports 8000-8002, so only one
validation can run at a time. Evidence is a folder of JSON, logs and patches written by the pipeline.

## Capabilities and Constraints

- Each runtime (Python, TypeScript, C#) is approved or rejected separately. A change counts as approved only
  when all three are approved. One rejection rejects the change.
- A patch that failed validation can only be rejected.
- The dashboard never applies or merges a patch.
- Reviewer identity is self-reported, not authenticated.
- Review time is recorded because the sponsor asked for it.
- Compatibility labels: breaking, renaming, safe-additive, semantic-only, unknown.
- A flagged comment change means a person must check units or meaning. The tool does not infer them.
- Model confidence is the model's own uncalibrated guess and must be labelled that way.

## Brand Commitments

The name "Schema Sentinel". No logo or fixed identity.

## Evidence on Hand

20 authored benchmark cases with full evidence under `patchgen/evidence/` (local, not in Git), and saved
Inkling 2 Mini runs. No held-out result, human review time, users or testimonials exist. Do not invent them.

## Product Principles

1. Show the evidence before the verdict.
2. Never make approving easier than understanding.
3. Say what is unknown, unmeasured or failed as plainly as what passed.
4. Fixed recipes and model output must never be confused with each other.

## Accessibility & Inclusion

Status is never shown by color alone. Everything works from the keyboard.
