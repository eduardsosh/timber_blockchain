# How tracing and DDS compilation work (WP4)

## Evidence model
The chain holds **hashes**; the documents live off-chain in a content-addressed store
(`backend/app/documents.py`, files named by SHA-256, re-hashed on every read).

| Document | Created by | Hash recorded in |
|---|---|---|
| Plot GeoJSON | forest owner | `registerPlot(geoHash)` |
| Satellite evidence report (JSON) | satellite oracle (mock) | `recordCheck(evidenceHash)` |
| Permit document | State Forest Service oracle (mock) | `recordPermit(docHash)` |
| Delivery note / sawing report | harvester / sawmill | `mintFromPermit` / `transform` `docHash` |

*Verify a document*: `/documents/verify` hashes an uploaded file and lists every on-chain record
carrying that hash — an altered permit matches nothing.

## Trace (`services/trace.py`, `/trace/{id}`)
`trace_batch` walks `parents` recursively to the log batches and loads, for each origin plot, the
geometry, check report, latest permit and their verification status. Not-ready **reasons** (no
geolocation, no/failed check, no permit, batch retired) mirror `isEudrReady`; off-chain gaps are
**warnings**. Because origin plots are inherited on-chain, the trace result for plots equals
`batch.origin_plots`; the walk adds the *path* and custody events.

## DDS (`services/dds.py`, `/dds/{id}`, `/dds/{id}.json`)
One call compiles every Art. 9(1) item of `requirements.md` §3 from the trace; derivation rules
(species mix, mass, period, supplier/customer) are in ADR-0013. The exporter and auditor roles may
open it; the auditor also gets `/audit` (search any batch → trace + DDS), read-only.
The JSON contains `generated_in_ms` — the measurement for metric M5.

## Running it
`python dev.py --fake` (or `python dev.py`) loads the story via `app/demo_scenario.py`:
batches 1–2 = L-17/L-22, 3 = S-45, 4–5 = E-1/E-2 (ready), 7 = S-60 (not ready: plot G failed a
later check). `python scripts/demo_scenario.py` runs it headless.

## Limitations
Oracles are mocks; mass uses a density table; production period is proxied by mint time; customer
data is outside the ledger; no submission to the EU information system.
