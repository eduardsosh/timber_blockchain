# Work plan (v1, submission Friday 2026-12-11)

Team (Group 11): Eduards Ošs, Kristiāns Rasiņš, Alija Vasijeva, Matīss Aizgalis, Raimonds Eisaks.

## How we avoid blocking each other

1. **The interface is agreed before anyone writes code.** [`contract-spec.md`](contract-spec.md)
   defines every contract function, rule, error and event; WP0 turns it into Solidity interface
   files and the Python `LedgerService` interface.
2. **WP0 delivers a working fake.** `FakeLedger` implements the whole spec in Python, so the UI
   and the trace/DDS work run (`python dev.py --fake`) from day 1 without any contract.
3. **Contracts are tested against mocks.** `BatchToken` tests use a `MockTimberRegistry` until the
   real registry is merged.
4. **One shared test suite** (`backend/tests/test_ledger_contract.py`) runs against both
   `FakeLedger` and `ChainLedger`; on Thursday it proves the real chain behaves like the fake the UI
   was built on.
5. **Vertical ownership.** Each contract owner also writes its Python `ChainLedger` adapter, so
   nobody waits for a "glue" person.

```mermaid
flowchart LR
    WP0[WP0 Foundation<br/>Tue] --> WP1[WP1 Registry contract<br/>Wed]
    WP0 --> WP2[WP2 BatchToken contract<br/>Wed]
    WP0 --> WP3[WP3 Supply-chain UI<br/>Wed–Thu]
    WP0 --> WP4[WP4 Evidence: trace, DDS, docs, oracles<br/>Wed–Thu]
    WP1 --> C1[WP1 ChainLedger: registry part<br/>Thu]
    WP2 --> C2[WP2 ChainLedger: batch part + gas report<br/>Thu]
    C1 --> INT[Integration on real chain<br/>Thu evening]
    C2 --> INT
    WP3 --> INT
    WP4 --> INT
    INT --> REL[v1.0 tag + submit<br/>Fri]
```

## Work packages

Each package (WP1–WP4) is a GitHub issue — **assign yourself to one**. Skill hints are given.
How to start on yours: [development.md](development.md#where-your-work-plugs-in).

### WP0 — Foundation & integration · owner: **Eduards** · Tue evening (+ integration Thu/Fri)
Skills: everything a bit. Must be merged **Tuesday night** — everyone else starts from it.
Status: done in PR `feature/wp0-foundation`; integration done 11.12 (`python dev.py` runs node → deploy → demo scenario → web app, `v1.0` tagged).
- Repo skeleton (`contracts/`, `backend/`, `scripts/`), Hardhat project initialised and compiling.
- `contracts/contracts/interfaces/ITimberRegistry.sol`, `IBatchToken.sol` — errors, events, signatures from the spec.
- `backend/`: FastAPI app, config, `ledger/base.py` (interface + dataclasses + `LedgerError`),
  **complete `ledger/fake.py`**, demo accounts, oracle stubs, login ("who am I") page, base layout with role-based navigation, one example page.
- Shared ledger test suite (`backend/tests/test_ledger_contract.py`) passing on the fake.
- `dev.py` launcher (`--fake` mode working), `requirements.txt`, `.env.example`, CI workflow (contract tests + backend tests on Linux and Windows).
- Thu–Fri: wire `dev.py` full mode (node → deploy → seed → server), run end-to-end, review/merge PRs, final README, tag `v1.0`.

### WP1 — `TimberRegistry` contract · owner: **Raimonds** · Wed → Thu
Skills: willing to learn Solidity; TypeScript tests.
Status: done in PR #13 ([timber-registry.md](timber-registry.md)); the shared suite passes on chain.
- `TimberRegistry.sol`: roles, participants, plots, permits, checks, `isPlotCompliant`, `latestPermitOf`, `remainingVolume`, `consumePermitVolume` (per plot, callable only by BatchToken; ADR-0009).
- Tests for every rule and revert in the spec (Hardhat, ethers v6).
- `scripts/deploy.ts`: deploy both contracts, link them, register demo accounts 1–7 (0 is the deployer/admin), write `contracts/deployments/localhost.json`.
- **Thu:** `ChainLedger` registry methods (web3.py) + make the shared suite's registry tests pass on chain.

### WP2 — `BatchToken` contract · owner: **Matīss** · Wed → Thu
Skills: willing to learn Solidity; the most logic-heavy package.
Status: done in PR #10 ([batch-token.md](batch-token.md)), unit-tested against `MockTimberRegistry`;
with WP1 merged (PR #13) the shared suite also passes on chain.
- `BatchToken.sol`: ERC-721, `mintFromPermit` (volume per plot), `offer`/`cancelOffer`/`accept`, `transform`, `isEudrReady`, disabled direct transfers.
- `MockTimberRegistry.sol` for tests; tests for every rule (volume conservation, origin-plot union, retired inputs, offer rules).
- **Thu:** `ChainLedger` batch methods + `events()` (read logs); `contracts/scripts/gas-report.ts` — gas per business step for the paper's results section (metric M3 in `evaluation.md`).

### WP3 — Supply-chain UI · owner: **Kristiāns** · Wed → Thu
Skills: HTML/CSS, a bit of Python (Jinja templates, FastAPI routes). Works on `--fake` until Thu.
Status: done on the fake ledger in `feature/wp3-supply-chain-ui` ([ui.md](ui.md),
[ADR-0012](decisions/0012-wp3-ui-conventions.md)); runs on `LEDGER=chain` (checked 11.12). Screenshots for the paper: by hand.
- Dashboard per role: my batches, incoming offers, pending outgoing offers.
- Forest owner: register plot (GeoJSON upload) and list plots with check status.
- Harvester: list my permits (remaining planned volume per plot), mint log batch (choose plots, **volume per plot**, species, delivery note).
- Offer / accept / cancel flows (holder → recipient), haulier and sawmill views.
- Sawmill: transform form (select inputs, add N outputs, live volume balance check), split shortcut.
- Error display for `LedgerError` codes in human words; consistent styling.
- **Thu:** switch to `LEDGER=chain`, fix what breaks; take screenshots for the paper appendix.

### WP4 — Evidence: trace, DDS, documents, oracles · owner: **Alija** · Wed → Thu
Skills: Python. Works on `--fake` until Thu.
Status: done on the fake ledger in PR #9 ([tracing-and-dds.md](tracing-and-dds.md),
[ADR-0013](decisions/0013-evidence-derivations.md)); runs on `LEDGER=chain` (checked 11.12).
- `oracles/permit_registry.py` (mock State Forest Service: fixtures for permits P-0815, P-0932, …; "import permit" action),
  `oracles/satellite.py` (mock 2020 check: deterministic result from the geometry, plus one plot that fails for the demo).
- `documents.py`: store upload by SHA-256, download, verify-against-hash page.
- `services/trace.py`: provenance tree (batch → parents → … → plots); trace page with EUDR-ready badge and why-not reasons.
- `services/dds.py`: DDS data for a batch covering EUDR Art. 9(1) — see `requirements.md` §3 (HS code, species incl. scientific names, quantity, country, every plot's geolocation, production time range, supplier/customer, check evidence, permit + document hashes); HTML view + JSON download; read-only auditor view.
- `scripts/demo_scenario.py` (can build on WP0's `backend/app/dev_seed.py`): the plots A–D → E-1/E-2 story via `LedgerService` (switch `dev.py` to call it instead of `dev_seed` when done); also a negative case (plot failing the satellite check → batch never EUDR-ready).

## Timeline and milestones

| When | Milestone | Done when |
|---|---|---|
| Tue 08.12 night | **M0 Foundation** | WP0 merged; everyone can clone, `python dev.py --fake`, log in, see a page; CI green. |
| Wed 09.12 evening | **M1 Parts work in isolation** | WP1 + WP2 contracts merged with tests; WP3 core flows and WP4 trace/DDS work on the fake. |
| Thu 10.12 18:00 | **M2 Real chain** | `ChainLedger` complete, shared suite green on chain, demo scenario runs on chain, UI works on chain. |
| Thu 10.12 night | **Feature freeze** | Only bug fixes and docs after this. |
| Fri 11.12 | **M3 Submit** | Each member does a fresh clone + setup on their own machine (Linux and Windows covered), README verified, `v1.0` tagged, repo submitted. |

Status 11.12: M0–M2 reached; M3 — `v1.0` tagged, fresh clone and setup checked on Linux, Windows
covered by CI; each member's own fresh-clone check is still worth doing before submission.

Daily: short sync message in the group chat — what I merged, what I'm blocked on.

## Rules of engagement

- Branch per task (`feature/wp2-transform`), small PRs, **rebase merges**. See [`../CONTRIBUTING.md`](../CONTRIBUTING.md).
- Each PR gets one review: WP1 ↔ WP2 review each other, WP3 ↔ WP4 review each other, Eduards reviews integration-touching PRs.
- Need to change the interface? PR that updates `contract-spec.md`, the Solidity interface, `base.py` and `fake.py` together, and ping everyone.
- Every owner adds a short section about their part to the docs (how it works, known limitations) — this also feeds the paper.
