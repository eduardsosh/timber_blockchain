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

## 3. Results (fill in)

| Metric | Value | Date / commit |
|---|---|---|
| M1 | | |
| M2 | | |
| M3 | | |
| M4 | | |
| M5 | | |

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
