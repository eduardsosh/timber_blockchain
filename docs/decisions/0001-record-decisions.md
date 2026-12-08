# 0001. Record decisions as ADRs

- Status: Accepted
- Date: 2026-12-08

## Context
Five people build the project in a few days and must also write a paper that justifies the
chosen approach against alternatives. Decisions made in chat get lost.

## Decision
Keep Architecture Decision Records in `docs/decisions/`. Architecture lives in
`docs/architecture.md`, the interface agreement in `docs/contract-spec.md`, the work split in
`docs/work-plan.md`. Course material (PDFs) stays in the git-ignored `.docs/` folder.

## Consequences
Any PR that changes a decision must add or update an ADR. The ADRs double as source material
for the paper's "alternatives" and "method" sections.
