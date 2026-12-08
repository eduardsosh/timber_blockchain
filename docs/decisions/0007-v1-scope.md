# 0007. v1 scope (submission 2026-12-11)

- Status: Accepted
- Date: 2026-12-08

## In scope
1. Register participants (seeded at deploy), plots (GeoJSON upload → hash), permits (mock State
   Forest Service import), deforestation checks (mock satellite oracle).
2. Mint log batches from a permit within the permitted volume.
3. Two-step custody transfer (offer → accept, cancel).
4. Transform at the sawmill: merge, saw and split with volume conservation and origin-plot inheritance.
5. Trace view (batch → parents → origin plots) and EUDR-ready status.
6. DDS data view for the exporter (HTML + JSON download); read-only auditor view.
7. Document upload + on-chain hash + verification.
8. Scripted demo scenario (plots A–D → E-1/E-2) and contract tests for every rule.

## Out of scope (mention as future work in the paper)
Real satellite data (e.g. Global Forest Watch), real State Forest Service integration, PDF export,
submission to the EU TRACES information system, browser wallets, multi-node Besu deployment,
authentication, hosting.
