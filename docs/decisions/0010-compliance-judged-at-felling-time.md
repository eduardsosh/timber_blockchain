# 0010. Plot compliance does not require the permit to be still valid

- Status: Accepted
- Date: 2026-12-08

## Context
The one-pager: a batch is "EUDR-ready" only if all its origin plots have geolocation, **a valid
permit** and a passed deforestation check. Felling permits expire after 2–3 years (MK 935 p.84),
while timber (and products made from it) can stay in stock and move along the chain much longer.

## Decision
"Valid permit" is checked **when the wood is felled** — `mintFromPermit` requires the permit to be
valid at that moment. `isPlotCompliant` (and thus `isEudrReady`) only requires that a permit was
recorded for the plot, plus geolocation and a passed deforestation check.

## Alternatives considered
- **Require the permit to be valid at readiness time** — literal reading of the one-pager, but
  legally harvested wood would become "non-compliant" when the permit expires, which is wrong:
  EUDR legality (Art. 2(40), Art. 3(b)) concerns the conditions of production.

## Consequences
A permit revoked for cause is not modelled in v1 (no revocation flag). Future work: a
`revokePermit` by the oracle that makes its plots non-compliant. A deforestation check recorded
later as failed *does* make dependent batches non-ready (tested), because deforestation status is
about the land, not the paperwork.
