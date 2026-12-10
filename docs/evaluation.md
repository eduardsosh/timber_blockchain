# Evaluation plan

The course asks for results measured — or estimated — before and after the solution
(guidelines: "problem" = inefficiency or ineffectiveness). This file defines what we measure, how,
and which course concepts the project demonstrates. Numbers go into §3 as work packages
deliver them.

## 1. Problem framing

- **Ineffectiveness (primary):** without plot-level evidence a shipment cannot be placed on or
  exported from the EU market after 30 Dec 2026. Small owners and sawmills risk losing buyers
  (OP). Goal: every batch either has complete, verifiable DDS evidence or the system shows exactly
  what is missing.
- **Inefficiency (secondary):** evidence is collected manually, backwards along the chain.
  Goal: evidence created once at the source, available downstream without requests.

## 2. Metrics

| # | Metric | How measured | Owner |
|---|---|---|---|
| M1 | Rule enforcement: share of fraud/error scenarios rejected | shared ledger suite + contract tests — each scenario is a test (over-attribution to a plot, minting without/with expired permit, unilateral transfer, volume added at the sawmill, non-compliant plot, retired batch reuse). Target 100 %. | WP1, WP2 |
| M2 | Evidence completeness for the demo scenario | DDS generated for E-1/E-2 contains all Art. 9(1) items available in the prototype (see requirements §3); negative scenario correctly *not* EUDR-ready, with reason | WP4 |
| M3 | Ledger cost per shipment | number of transactions and gas per business step and for the whole A–D → E-1/E-2 scenario (`contracts/scripts/gas-report.ts`, `npm run gas-report` in `contracts/`). On a permissioned network there is no fee; gas is a proxy for compute/storage. | WP2 |
| M4 | Manual steps and documents exchanged to compile one DDS, as-is vs to-be | count from the process models ([process-models.md](process-models.md)) for the A–D scenario: requests and replies along the chain vs zero requests in to-be | paper |
| M5 | Time to compile DDS data | to-be: measured response time of the DDS page; as-is: **estimate** (state the assumption, e.g. per-request turnaround of days) | WP4 + paper |
| M6 | Adoption threshold | qualitative: which participants must join for a batch to be EUDR-ready (all upstream of it) → network-effect argument, pilot with one sawmill (OP) | paper |

## 3. Results

Measured on `main` at `9734736` (11 Dec 2026), local Hardhat node, solc 0.8.28 (optimizer 200
runs, viaIR). Test counts: 82 Hardhat tests, 122 backend tests on the fake ledger, and the shared
ledger suite (48 tests) plus the UI, web and evidence tests also pass against the real chain.

| Metric | Value | Date / commit |
|---|---|---|
| M1 | **6 of 6** fraud/error scenario classes rejected (100 %), on both `FakeLedger` and the chain — table below | 11.12, `9734736` |
| M2 | DDS for E-1 and E-2 contains every Art. 9(1) item the prototype covers (requirements §3, all ✅ except upstream DDS references); S-60 is correctly *not* EUDR-ready and names the reason ("plot #6 (Plot G): deforestation check FAILED") | 11.12, `9734736` |
| M3 | **32 transactions, 4,315,326 gas** for the whole A–D → E-1/E-2 scenario; per-step table below | 11.12, `9734736` |
| M4 | As-is ≈ **6 messages** (3 requests + 3 replies up the chain) and ≈ **13 documents** gathered by hand; to-be **0 requests** — estimate, see below | 11.12 |
| M5 | To-be: DDS data for E-1 compiled in **0.4 s median** (max 0.85 s, 20 runs) on the chain, 0.5 ms on the fake; as-is: **days** (estimate: one round trip per supply-chain hop) | 11.12, `9734736` |
| M6 | Qualitative, argued in the paper (§1 above, network effects in §4) | — |

**M1 — scenarios and the rule that stops them**

| Scenario | Rejected with | Tests (shared suite; Hardhat) |
|---|---|---|
| Over-attribution: more volume from a plot than its planned volume | `PermitVolumeExceeded` | `test_mint_within_planned_volume_per_plot`, `test_failed_mint_consumes_nothing`; `TimberRegistry.ts` consumePermitVolume |
| Minting without the permit, on someone else's permit, after expiry or for a plot outside it | `NotPermitHolder`, `PermitInvalid`, `PlotNotInPermit`, `AccessControlUnauthorizedAccount` | `test_only_harvester_mints`, `test_only_permit_holder_mints`, `test_mint_with_expired_permit`, `test_mint_plot_not_in_permit` |
| Unilateral transfer (pushing or grabbing a batch) | `NotOfferRecipient`, `NoOffer`, `NotHolder`, `DirectTransferDisabled` | `test_only_recipient_accepts`, `test_accept_without_offer`, `test_only_holder_offers`; `BatchToken.ts` direct transfers |
| Volume added at the sawmill | `VolumeNotConserved` | `test_transform_conserves_volume` |
| Timber from a non-compliant plot | `PlotNotCompliant` | `test_mint_requires_compliant_plot`, demo scenario plot F |
| Reuse of a retired (consumed) batch | `BatchRetired` | `test_retired_batch_cannot_be_offered`, `test_transform_retired_input` |

**M3 — gas per business step** (`npm run gas-report`)

| Business step | Tx | Gas per tx (avg) | Gas total |
|---|---:|---:|---:|
| registerParticipant (admin, one-off) | 6 | 97,728 | 586,368 |
| registerPlot (forest owner) | 4 | 103,995 | 415,980 |
| recordCheck (satellite oracle) | 4 | 72,683 | 290,732 |
| recordPermit, 2 plots (SFS oracle) | 2 | 322,057 | 644,114 |
| mintFromPermit, 2 plots (harvester) | 2 | 346,355 | 692,710 |
| offer (sender) | 6 | 62,107 | 372,642 |
| accept (receiver) | 6 | 55,035 | 330,210 |
| transform 2→1: saw L-17 + L-22 into S-45 (sawmill) | 1 | 393,957 | 393,957 |
| transform 1→2: split S-45 into E-1 + E-2 (sawmill) | 1 | 588,613 | 588,613 |
| **Whole scenario** | **32** | | **4,315,326** |

Without the one-off participant registrations a shipment costs 26 transactions. On a permissioned
network there is no fee; the numbers show that one shipment is a few dozen small transactions,
not a heavy workload.

**M4 — how the estimate is built.** As-is ([process-models.md §1](process-models.md)): the
exporter asks the sawmill, the sawmill asks the harvester, the harvester asks the forest owner —
3 requests and 3 replies. Documents to collect for A–D: 2 permits, 4 plot geolocations, 4
deforestation-check results, 2 waybills and 1 sawing report = 13. To-be: all of it is created once
at the source and read from the ledger, so the exporter sends no request. The as-is numbers are an
assumption about typical practice, not observed data.

**M5 — what the time is made of.** On the chain almost all of the 0.4 s is reading events: the
prototype re-reads the event log from block 0 for every batch in the tree (batch-token.md,
"Event reads are not indexed"). An indexer would bring this close to the fake's sub-millisecond
time. The as-is figure assumes each hop answers in one to a few working days.

## 4. Course concepts → where the project shows them

| Concept (course literature) | In this project |
|---|---|
| Process type and stakeholders (Dumas et al. 2018) | Inter-organisational supply-chain process; case = a batch of wood. Stakeholders: forest owners, harvesters, hauliers, sawmills, exporters, auditors / competent authorities, State Forest Service, EU buyers. Incentives differ — the sawmill has the strongest (OP), small owners need it free. |
| Degree of automation (Weske 2019, p.19) | As-is manual; to-be: checks automated (rule evaluation, tracing, DDS data), physical tasks and acceptance remain human. |
| Degree of structuring (Weske 2019, p.20) | Highly structured: fixed steps, known actors, explicit rules (permit, volume, signatures) → suitable for IT support and smart contracts. |
| Programmed vs non-programmed decisions (Simon; lecture 2) | Programmed: permit validity, per-plot volume, two-sided handover, volume balance, EUDR-ready — in smart contracts. Non-programmed: risk assessment beyond the data, disputes, correcting wrong inventory estimates. |
| IT-induced business transformation (Venkatraman 1994) | Beyond automation and internal integration: the information flow of the whole business network is redesigned (shared record across firms) — "business network redesign"; argue the level in the paper. |
| Four organisational flows (Magal & Word 2012) | See [process-models.md §4](process-models.md#4-information-flows-magal--word-lecture-24): data and information flows synchronised with the physical flow; financial flow out of scope. |
| Rules, rule-carrying artifacts, practices (de Vaujany et al. 2018) | Rules: EUDR, MK 935. Artifacts: smart contracts, permits, DDS. Practices: counter-signed handovers; possible non-compliant practice (mislabelling at the sawmill) constrained by volume rules. |
| Limits of smart contracts (Lumineau et al. 2020; Mik 2017) | Oracle problem (chain cannot verify reality → official data sources, counter-signing); rigidity (strict per-plot cap vs imprecise estimates, ADR-0009); code is not the legal contract (cutting-rights contract stays off-chain, ADR-0011). |
| Regulatory configuration of IT (de Vaujany et al. 2018; Eley & Lyytinen 2024) | EUDR shapes the system's rules and data model directly (requirements §3). |
| Blockchain trilemma, L1/L2 (lecture 3) | Permissioned EVM trades decentralisation for privacy, speed and no fees; no L2 needed at this scale ([stack.md](stack.md)). |
| Network effects, switching costs (lecture 3) | A batch is only EUDR-ready if every upstream party participates → adoption risk (PR "Main risk"); start with one sawmill and its suppliers, free for small owners (two-sided market). |

## 5. Scope and limitations

The prototype was built to prove the core mechanism: every rule that matters for an EUDR
statement is enforced by the contracts and backed by a test. The points below are where it
deliberately stops short of production, and what would close each gap. Details are in the
component docs ([timber-registry.md](timber-registry.md), [batch-token.md](batch-token.md),
[tracing-and-dds.md](tracing-and-dds.md), [ui.md](ui.md)).

**Trust and data sources (the oracle problem)**
- *The chain proves the record, not the forest.* Contracts guarantee that data was not changed
  afterwards and that every rule was applied; whether a permit or satellite result is true depends
  on its source. We narrowed that trust to one place — only the oracle account can record permits
  and checks, so no market participant vouches for itself (ADR-0011). In the prototype the oracle
  is a mock of the State Forest Service and the satellite service; in production each would sign
  its own records.
- *Declared volumes are not physically measured.* The contracts make sure volumes add up — per-plot
  planned volume, Σ out ≤ Σ in at the sawmill — which bounds what a dishonest party can claim.
  Matching declared volume to the actual load would need measurement data (log scaling, sensors)
  coming in through further oracles.
- *Plot geometry is checked by hash, not by shape.* Each plot's GeoJSON is fixed by its hash, so it
  cannot be swapped later; detecting overlapping or duplicate plots is left to the authority's own
  spatial checks before it issues a permit.

**Network and identity**
- *Permissioned by contract, local by network.* Roles are enforced on-chain with OpenZeppelin
  `AccessControl`; the demo runs on one local Hardhat node. The same contracts are meant for a
  Hyperledger Besu network with one node per company (ADR-0002).
- *Demo login and custodial keys.* The backend signs for the chosen company with Hardhat's public
  dev keys, and login is "choose who you are" (ADR-0004). This keeps the demo to one click;
  production would give each company its own wallet or HSM.

**Lifecycle and corrections**
- *Records are append-only.* There is no on-chain void, permit revocation or company
  deregistration yet; a wrong permit simply stays until it expires. A real deployment would add
  admin correction flows with their own audit trail.
- *Compliance reflects the latest evidence.* A later failed deforestation check makes existing
  batches from that plot not EUDR-ready — a cautious default; the full history stays in the events.
  Permit expiry is deliberately ignored, because legality is judged at felling time (ADR-0010).

**Data and scale**
- *What the DDS still needs from outside.* Customer details, the HS code mapping, the mass (from a
  density table) and the production period (approximated by the mint time of the log batches)
  are filled in by the backend; submission to the EU information system and
  upstream DDS reference numbers are out of scope.
- *Plot-level, not percentage-level provenance.* Outputs inherit every origin plot — exactly what an
  EUDR DDS asks for — but not the share from each, which mass-balance accounting would need.
- *Sized for a pilot.* Reads are not indexed or paginated and origin-plot lists are copied on every
  transform. That is comfortable for a sawmill and its suppliers (the pilot the paper proposes); a
  national roll-out would add an indexer and compact plot sets (e.g. Merkle roots).
