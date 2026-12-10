# Requirements and traceability

Every requirement the prototype claims to meet, where it comes from, where it is implemented and
how it is verified. **Before changing behaviour, check this table**; if a change breaks a row,
update the row and add an ADR.

Sources:
- **OP** — project one-pager "Tracing Timber on the Blockchain: A Solution for EUDR" (local `.docs/`)
- **PR** — project idea presentation (local `.docs/`)
- **EUDR** — Regulation (EU) 2023/1115, as amended by Regulation (EU) 2025/2650 (application for
  large operators from 30 Dec 2026; micro/small operators 30 Jun 2027, except products already
  covered by the EU Timber Regulation)
- **MK935** — Latvian Cabinet Regulation No. 935 "Noteikumi par koku ciršanu mežā" (felling permits)
- **CG** — course guidelines DatZM029 (local `.docs/`)

Status: ✅ done · 🔨 work package in progress · ⏳ future work (stated in the paper)

Hardhat tests are named by file and `describe`/`it` text. `BatchToken.ts` runs against
`MockTimberRegistry`; the registry's own rules are tested in `TimberRegistry.ts`.

## 1. Business process (OP "Business process", PR "Solution")

| ID | Requirement | Source | Implemented by | Verified by | WP | Status |
|---|---|---|---|---|---|---|
| BP1 | Forest owner registers a plot (felling site) with geolocation | OP 1, ADR-0011 | `registerPlot` (geo hash on-chain, GeoJSON off-chain) | `test_register_plot`, `test_plot_requires_geolocation`; UI: `test_register_plot_*`; Hardhat `TimberRegistry.ts`: registerPlot / getPlot / plotCount (all) | WP1, WP3 | ✅ |
| BP2 | Felling permit from the State Forest Service is recorded, listing plots and planned volume per plot | OP 1, MK935 p.74/76.4, ADR-0009/0011 | `recordPermit` via mock VMD oracle | `test_record_permit`, `test_permit_volume_per_plot_required`; Hardhat `TimberRegistry.ts`: recordPermit / getPermit / permitCount (all) | WP1, WP4 | ✅ |
| BP3 | Plot is checked against the 31 Dec 2020 deforestation cut-off using satellite data | OP 1, EUDR Art. 2(13), 3(a) | `recordCheck` via mock satellite oracle | `test_oracle_records_check`, `test_failed_check_is_not_compliant`; Hardhat `TimberRegistry.ts`: recordCheck (all) | WP1, WP4 | ✅ |
| BP4 | Each truckload is registered as a batch (species, volume, origin plots) | OP 2 | `mintFromPermit` → ERC-721 token | `test_mint_log_batch`; Hardhat `BatchToken.ts`: "mints a log batch…"; UI: `test_mint_*` | WP2, WP3 | ✅ |
| BP5 | Every handover is signed by both sides | OP 2, PR | `offer` + `accept`; direct ERC-721 transfers revert | `test_offer_and_accept`, `test_only_recipient_accepts`, `test_cancel_offer`; Hardhat `BatchToken.ts`: custody: offer / cancelOffer / accept (all), "…revert DirectTransferDisabled"; UI: `test_offer_*`, `test_cancel_offer`, `test_wrong_recipient_*` | WP2, WP3 | ✅ |
| BP6 | Sawmill outputs inherit the origin plots of their inputs | OP 3 | `transform` (union of origin plots, parents recorded) | `test_transform_merges_and_inherits_origin`, `test_transform_split`; Hardhat `BatchToken.ts`: "merges/saws L-17 + L-22 into S-45…", "splits S-45 into E-1 + E-2…", "deduplicates origin plots…"; UI: `test_full_example_scenario_through_the_ui` | WP2, WP3 | ✅ |
| BP7 | Volumes balance at the sawmill — wood of unknown origin cannot be added silently | OP 3 | `transform`: Σ out ≤ Σ in | `test_transform_conserves_volume`; Hardhat `BatchToken.ts`: "allows output < input… reverts VolumeNotConserved…" | WP2 | ✅ |
| BP8 | Exporter sees the full history of a batch | OP 4 | trace service (parents → plots) + `events()` | `test_full_example_scenario` (+ WP4 tests) | WP4 | ✅ |
| BP9 | Application compiles the data needed for the DDS | OP 4 | DDS service, see §3 | `test_dds_*` | WP4 | ✅ |
| BP10 | Auditors can be given read access | OP 4 | AUDITOR role, `/audit` read-only view | `test_auditor_audit_view` | WP4 | ✅ |

## 2. Smart-contract rules (OP "Suggested solution")

| ID | Rule | Source | Implemented by | Verified by | Status |
|---|---|---|---|---|---|
| SC1 | Only a harvester with a valid permit can create log batches | OP | `mintFromPermit` role, holder and validity checks | `test_only_harvester_mints`, `test_only_permit_holder_mints`, `test_mint_with_expired_permit`; Hardhat `BatchToken.ts`: mintFromPermit "reverts AccessControlUnauthorizedAccount…", "…NotPermitHolder…", "…PermitInvalid…" | ✅ |
| SC2 | …up to the permitted volume — **per plot** (planned volume from the permit application) | OP, PR, MK935 p.76.4, ADR-0009 | `consumePermitVolume` | `test_mint_within_planned_volume_per_plot`, `test_failed_mint_consumes_nothing`, `test_plot_cannot_have_two_valid_permits`; Hardhat `BatchToken.ts`: "uses up the planned volume per plot…", "reverts PermitVolumeExceeded…"; `TimberRegistry.ts`: consumePermitVolume (all), "reverts PlotAlreadyPermitted…", "mintFromPermit consumes registry volume…" | ✅ |
| SC3 | Plots used for minting must be compliant | OP, PR | `mintFromPermit` → `isPlotCompliant` | `test_mint_requires_compliant_plot`; Hardhat `BatchToken.ts`: "reverts PlotNotCompliant…" | ✅ |
| SC4 | A batch moves only when the holder sends and the receiver accepts | OP | `offer`/`accept` | §1 BP5 tests, `test_new_offer_replaces_old`; Hardhat `BatchToken.ts`: "a new offer replaces the old one" | ✅ |
| SC5 | Splits and merges conserve volume; consumed batches are retired | OP | `transform` | `test_transform_*`, `test_retired_batch_cannot_be_offered`; Hardhat `BatchToken.ts`: transform (all), "retired batches cannot be transformed again or offered" | ✅ |
| SC6 | "EUDR-ready" only if every origin plot has geolocation, a permit and a passed deforestation check | OP, ADR-0010 | `isEudrReady` / `isPlotCompliant` | `test_full_example_scenario`, `test_eudr_ready_reflects_later_failed_check`, `test_compliance_survives_permit_expiry`; Hardhat `BatchToken.ts`: isEudrReady (all); `TimberRegistry.ts`: isPlotCompliant (all) | ✅ |

## 3. EUDR due-diligence data (EUDR Art. 9(1), Annex II) → where it comes from

Summarised from Art. 9(1); verify the wording against EUR-Lex before quoting it in the paper.

| Art. 9(1) | Information | Source in our system | Status |
|---|---|---|---|
| (a) | Product description, trade name and type; for wood: common **and scientific** species names | product type → HS code (4403 roundwood, 4407 sawn wood); species of all ancestor log batches (trace), mapped to scientific names (spruce *Picea abies*, pine *Pinus sylvestris*, birch *Betula pendula*) | ✅ WP4 |
| (b) | Quantity (net mass, and volume where applicable) | batch volume on-chain; mass derived with a documented density factor per species | ✅ WP4 |
| (c) | Country of production | LV (plot registry; constant in the prototype) | ✅ WP4 |
| (d) | Geolocation of **all** plots and the date or time range of production | off-chain GeoJSON per origin plot, verified against on-chain `geoHash`; time range from `BatchMinted` timestamps of ancestor log batches | ✅ WP4 |
| (e), (f) | Supplier and customer (name, address, e-mail) | participant registry (name on-chain; contact details off-chain) and the custody events | ✅ WP4 |
| (g) | Verifiable information that the products are deforestation-free | satellite check result + evidence report hash per plot | ✅ WP4 |
| (h) | Verifiable information that production was legal, incl. the right to use the area | permit + cutting-rights document hash (ADR-0011) | ✅ WP4 |
| Annex II | Reference numbers of upstream DDSs | not needed inside one shared ledger; noted for interoperability with the EU information system | ⏳ |

## 4. Architecture / non-functional

| ID | Requirement | Source | Implemented by | Status |
|---|---|---|---|---|
| NF1 | Permissioned ledger run by the participating companies | OP | role-based permissioning in contracts; Besu argued for production (ADR-0002) | ✅ design / ⏳ network |
| NF2 | Commercial data stays private; only hashes on-chain | OP | ADR-0005 | ✅ design |
| NF3 | Records tied to official sources and counter-signed (oracle problem) | OP, PR | only the `ORACLE` account records permits and checks (ADR-0011; tests `test_only_oracle_records_check`, `TimberRegistry.ts` recordPermit/recordCheck role reverts); two-sided handovers (§1 BP5); limits in [evaluation.md §5](evaluation.md#5-scope-and-limitations) | ✅ design / ⏳ real VMD and satellite integration |
| NF4 | Easy to run on Linux and Windows | team | `dev.py`, CI on Ubuntu + Windows | ✅ |
| NF5 | Measurable results for the paper | CG | [evaluation.md §3](evaluation.md#3-results): M1–M5 measured or estimated, M6 argued in the paper | ✅ |
| NF6 | Process and use-case diagrams | CG | [process-models.md](process-models.md) | ✅ |

## 5. Deviations from the one-pager / presentation

| Topic | One-pager / presentation | Prototype | Why |
|---|---|---|---|
| Volume cap | "up to the permitted volume" / per-plot allowances on the slide | Planned volume **per plot**, as a plausibility check — legally the permit is bounded by area, not volume | ADR-0009 |
| "Valid permit" in EUDR-ready | valid permit for every origin plot | permit validity checked **at felling** (mint), not at readiness | ADR-0010 |
| Who registers the felling | "forest owner or harvester registers a felling" | owner registers the plot; the State Forest Service oracle records the permit naming the cutting-rights holder | ADR-0011 |
| Web interface | React (tentative) | FastAPI + HTMX | ADR-0003 |
| Nodes run by companies | each company runs a node | single local Hardhat node; Besu argued for production | ADR-0002 |
| Signatures | each company signs | backend signs with each company's own demo key (custodial) | ADR-0004 |
| Satellite check, permits | real data sources | deterministic mocks | ADR-0007 |
