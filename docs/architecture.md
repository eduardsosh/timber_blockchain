# Architecture

Status: **agreed for v1** (2026-12-08). Changes go through a new ADR in [`decisions/`](decisions/).

## 1. Overview

TimberTrace is a single-server web app on top of a local EVM blockchain. Smart contracts hold the
shared, tamper-evident record and enforce the business rules. A Python backend serves the UI,
keeps documents off-chain, plays the external authorities (mocked oracles) and signs transactions
on behalf of the logged-in demo company (custodial keys, see [ADR-0004](decisions/0004-custodial-demo-keys.md)).

```mermaid
flowchart LR
    subgraph Browser
        UI[HTML pages + HTMX]
    end
    subgraph Backend["backend/ (Python, FastAPI)"]
        R[routes + Jinja templates]
        S[services: trace, DDS, documents]
        O[mock oracles: permit registry, satellite check]
        L{{LedgerService interface}}
        F[FakeLedger<br/>in-memory]
        C[ChainLedger<br/>web3.py]
        K[(demo keys)]
        D[(backend/data/<br/>uploaded docs)]
    end
    subgraph Chain["contracts/ (Hardhat node, chainId 31337)"]
        TR[TimberRegistry.sol]
        BT[BatchToken.sol ERC-721]
    end
    UI -->|HTTP| R --> S --> L
    R --> O --> L
    S --> D
    L -.->|LEDGER=fake| F
    L -.->|LEDGER=chain| C
    C --> K
    C -->|JSON-RPC| TR
    C -->|JSON-RPC| BT
    BT -->|reads compliance| TR
```

## 2. Components

| Component | Path | Responsibility |
|---|---|---|
| `TimberRegistry` | `contracts/contracts/TimberRegistry.sol` | Participants and roles, plots, felling permits, deforestation-check results, plot compliance. |
| `BatchToken` | `contracts/contracts/BatchToken.sol` | One ERC-721 token per batch; minting from a permit, two-step custody transfer, transform/split/merge with volume conservation, origin-plot inheritance, EUDR-ready check. |
| Deploy script | `contracts/scripts/deploy.ts` | Deploys both contracts, grants demo roles, writes `contracts/deployments/localhost.json` (addresses + ABIs) for the backend. |
| `LedgerService` | `backend/app/ledger/base.py` | Python interface mirroring the contract functions. Everything above it is ledger-agnostic. |
| `FakeLedger` | `backend/app/ledger/fake.py` | In-memory implementation enforcing the same rules in Python. Lets UI/service work proceed without a chain; also the executable spec. |
| `ChainLedger` | `backend/app/ledger/chain.py` | web3.py implementation: sends transactions signed with the actor's demo key, reads views and events. |
| Mock oracles | `backend/app/oracles/` | `permit_registry.py` (State Forest Service) and `satellite.py` (2020 cut-off check). Deterministic fake data. Write results on-chain through the oracle account. |
| Documents | `backend/app/documents.py` | Content-addressed store: files under `backend/data/documents/<sha256>.bin` (re-hashed on read), returns the hash that goes on-chain, download, verifies a file against the on-chain hashes (`/documents/verify`). |
| Trace / DDS | `backend/app/services/trace.py`, `dds.py` | Walks parents to origin plots, builds the provenance tree and the DDS data (JSON + printable HTML). |
| Web UI | `backend/app/routes/`, `backend/app/templates/` | Server-rendered pages, HTMX for partial updates. No JS build step. |
| Dev launcher | `dev.py` | One command: start Hardhat node, deploy, seed, start the web server. `--fake` skips the chain. |
| Demo scenario | `scripts/demo_scenario.py` | Runs the plots A–D → E-1/E-2 story through `LedgerService` (works on fake and chain). |

## 3. Data model

Units: **volume in litres (dm³), integers** — 1 m³ = 1000. Timestamps are Unix seconds. Hashes are
SHA-256 as `bytes32`. Full function/event list: [contract-spec.md](contract-spec.md).

```mermaid
erDiagram
    PARTICIPANT ||--o{ PLOT : owns
    PERMIT }o--|{ PLOT : covers
    PARTICIPANT ||--o{ PERMIT : "harvester of"
    PLOT ||--o| CHECK : "deforestation check"
    PERMIT ||--o{ BATCH : "mints (log batches)"
    BATCH }o--o{ BATCH : "parents"
    BATCH }o--|{ PLOT : "origin plots"
    PARTICIPANT ||--o{ BATCH : holds
    BATCH ||--o| OFFER : "pending transfer"
```

- **Participant** — address, display name, role (`FOREST_OWNER`, `HARVESTER`, `HAULIER`, `SAWMILL`, `EXPORTER`, `AUDITOR`, `ORACLE`, admin).
- **Plot** — a felling site (*cirsma*): id, owner, `geoHash` (hash of the GeoJSON polygon stored off-chain), label (e.g. cadastral number / compartment).
- **Permit** — id, harvester (holder of the cutting rights), plot ids, planned volume per plot, used volume per plot, valid until, document hash. Mirrors a State Forest Service felling permit ([ADR-0009](decisions/0009-per-plot-planned-volume.md)).
- **Check** — per plot: passed (bool), checked at, evidence hash.
- **Batch** — token id, species, volume, holder, parents, origin plots, status (`Active`/`Retired`), document hash.
- **Offer** — token id → recipient (at most one pending per batch).

## 4. Main flows

```mermaid
sequenceDiagram
    actor FO as Forest owner
    actor H as Harvester
    actor HL as Haulier
    actor SM as Sawmill
    actor EX as Exporter
    participant BE as Backend (+ mock oracles)
    participant CH as Contracts
    FO->>BE: register plot (GeoJSON)
    BE->>CH: registerPlot(geoHash, label)
    BE->>CH: oracle: recordCheck(plot, passed) [satellite mock]
    H->>BE: import felling permit P-0815
    BE->>CH: oracle: recordPermit(...) [State Forest Service mock]
    H->>BE: register truckload
    BE->>CH: mintFromPermit(permit, plots, volumes per plot, species, docHash)
    H->>BE: hand over to haulier
    BE->>CH: offer(token, haulier)
    HL->>BE: accept
    BE->>CH: accept(token)
    Note over HL,SM: haulier offers → sawmill accepts
    SM->>BE: saw L-17 + L-22 into boards
    BE->>CH: transform([L-17, L-22], [(boards, 33000)], docHash)
    SM->>BE: split S-45
    BE->>CH: transform([S-45], [(boards, 20000), (boards, 13000)], docHash)
    Note over SM,EX: offer → accept
    EX->>BE: open DDS for E-1
    BE->>CH: getBatch / originPlots / isEudrReady
    BE-->>EX: provenance tree + DDS data
```

## 5. Security and trust model (prototype)

- **Permissioning** is enforced in the contracts with OpenZeppelin `AccessControl` roles; only
  registered participants can act. The local Hardhat chain itself is open — in production the same
  contracts would run on a permissioned EVM network (Hyperledger Besu) with one node per company
  ([ADR-0002](decisions/0002-evm-solidity-hardhat.md)).
- **Custodial keys**: the backend holds the Hardhat dev key of every demo company and signs for
  the logged-in user. Login is a "choose who you are" page — no passwords. Acceptable for a demo,
  stated as a limitation in the paper ([ADR-0004](decisions/0004-custodial-demo-keys.md)).
- **Oracle problem**: permits and satellite checks come from mocked services that write through a
  dedicated `ORACLE` account. The chain only guarantees that recorded data was not altered later
  and that the rules were applied — not that the input was true.
- **Privacy**: only hashes of documents and geometry go on-chain; files stay in `backend/data/`.

## 6. Configuration

Environment variables (see `backend/.env.example`):

| Variable | Default | Meaning |
|---|---|---|
| `LEDGER` | `chain` | `chain` (web3) or `fake` (in-memory, no Node needed) |
| `RPC_URL` | `http://127.0.0.1:8545` | Hardhat node |
| `DEPLOYMENT_FILE` | `../contracts/deployments/localhost.json` | Addresses + ABIs written by the deploy script |
| `DATA_DIR` | `./data` | Uploaded documents |

## 7. Out of scope for v1

Real satellite data / State Forest Service integration, PDF export, real wallets (MetaMask),
multi-node/permissioned network deployment, user accounts and passwords, production hosting.
See [ADR-0007](decisions/0007-v1-scope.md).
