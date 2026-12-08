# Contract specification (v1)

This is the **interface agreement** between the contract, backend and UI work packages. The
Solidity contracts, `LedgerService` (`backend/app/ledger/base.py`) and `FakeLedger` must all match
it. Changing it = PR that updates this file, both contracts' interfaces and `base.py` together.

Code form of this spec (authoritative for exact signatures):
- `contracts/contracts/interfaces/ITimberRegistry.sol`, `IBatchToken.sol`, `Roles.sol`
- `backend/app/ledger/base.py` (Python interface) and `backend/app/ledger/fake.py` (reference behaviour)
- `backend/tests/test_ledger_contract.py` (every rule as a test)

`TimberRegistry` must inherit OpenZeppelin `AccessControl`; `BatchToken` must inherit `ERC721`.
Role violations revert with OpenZeppelin's `AccessControlUnauthorizedAccount(account, neededRole)`.

Domain grounding: a *plot* is a felling site (*cirsma*), a *permit* is a State Forest Service
felling permit (*apliecinājums koku ciršanai*) covering one or more sites, each with a planned
felling volume from the application. See [ADR-0009](decisions/0009-per-plot-planned-volume.md)
and [requirements.md](requirements.md).

Conventions: Solidity `0.8.x`, OpenZeppelin Contracts 5.x. Volumes are **litres** (`uint256`,
1 m³ = 1000). Hashes are SHA-256 `bytes32`. Ids are auto-incremented `uint256` starting at **1**
(0 = "none"). Revert with **custom errors** (names below) so tests and the backend can match them.

## Roles

`DEFAULT_ADMIN_ROLE`, `FOREST_OWNER`, `HARVESTER`, `HAULIER`, `SAWMILL`, `EXPORTER`, `AUDITOR`,
`ORACLE` — `bytes32 constant X = keccak256("X")` in `TimberRegistry`. An address has exactly one
business role in v1. Auditors and everyone else can read everything (all data on the local chain is
readable anyway; the auditor role matters for the UI).

## TimberRegistry

| Function | Who | Rules |
|---|---|---|
| `registerParticipant(address account, bytes32 role, string name)` | admin | grants role, stores name; `AlreadyRegistered` |
| `participant(address) → Participant{name, role}` | view | role 0 if unknown |
| `registerPlot(bytes32 geoHash, string label) → uint256 plotId` | FOREST_OWNER | `geoHash != 0` (`MissingGeolocation`); owner = sender |
| `recordCheck(uint256 plotId, bool passed, bytes32 evidenceHash)` | ORACLE | plot must exist (`UnknownPlot`); overwrites previous result |
| `recordPermit(address harvester, uint256[] plotIds, uint256[] plannedVolumes, uint64 validUntil, bytes32 docHash) → uint256 permitId` | ORACLE | harvester has HARVESTER role (`NotHarvester`); ≥1 plot (`EmptyPlotList`); one planned volume per plot (`LengthMismatch`); plots exist (`UnknownPlot`) and are distinct (`DuplicatePlot`); every planned volume > 0 (`InvalidVolume`); no plot's latest permit is still valid (`PlotAlreadyPermitted`). Sets `latestPermitOf[plot]`. |
| `consumePermitVolume(uint256 permitId, uint256[] plotIds, uint256[] volumes)` | only `BatchToken` contract (`OnlyBatchToken`) | for each plot: `used + volume ≤ planned` (`PermitVolumeExceeded(permitId, plotId, requested, remaining)`); all-or-nothing |
| `setBatchToken(address)` | admin, once (`BatchTokenAlreadySet`) | wires the two contracts |
| `getPlot(uint256) → Plot{owner, geoHash, label, checkDone, checkPassed, checkedAt, evidenceHash}` | view | `UnknownPlot` |
| `getPermit(uint256) → Permit{harvester, plotIds, plannedVolumes, usedVolumes, validUntil, docHash}` | view | `UnknownPermit`; `plannedVolumes[i]` belongs to `plotIds[i]` |
| `plotCount()`, `permitCount() → uint256` | view | ids are `1..count` |
| `permitCoversPlot(uint256 permitId, uint256 plotId) → bool` | view | |
| `remainingVolume(uint256 permitId, uint256 plotId) → uint256` | view | planned − used (`PlotNotInPermit`) |
| `latestPermitOf(uint256 plotId) → uint256` | view | most recent permit id for the plot, 0 if none |
| `isPermitValid(uint256 permitId) → bool` | view | exists and `block.timestamp ≤ validUntil` |
| `isPlotCompliant(uint256 plotId) → bool` | view | `geoHash != 0` **and** check done and passed **and** `latestPermitOf(plot) != 0`. Permit expiry deliberately ignored — legality is judged at felling time ([ADR-0010](decisions/0010-compliance-judged-at-felling-time.md)) |

Events: `ParticipantRegistered(address account, bytes32 role, string name)`,
`PlotRegistered(uint256 plotId, address owner, bytes32 geoHash, string label)`,
`CheckRecorded(uint256 plotId, bool passed, bytes32 evidenceHash)`,
`PermitRecorded(uint256 permitId, address harvester, uint256[] plotIds, uint256[] plannedVolumes, uint64 validUntil)`.

## BatchToken (ERC-721, name "Timber Batch", symbol "TMB")

```solidity
enum Status { Active, Retired }
struct Batch {
    string species;          // "spruce logs", "sawn boards", ...
    uint256 volume;          // litres
    uint256[] parents;       // empty for log batches
    uint256[] originPlots;   // deduplicated union of parents' origin plots
    uint256 permitId;        // 0 unless minted from a permit
    Status status;
    bytes32 docHash;         // delivery note / sawing report
}
struct Output { string species; uint256 volume; }
```

| Function | Who | Rules (custom error) |
|---|---|---|
| `mintFromPermit(uint256 permitId, uint256[] plotIds, uint256[] volumes, string species, bytes32 docHash) → uint256 tokenId` | HARVESTER | ≥1 plot (`EmptyPlotList`); one volume per plot (`LengthMismatch`); every volume > 0 (`InvalidVolume`); unknown permit → `UnknownPermit`; sender is the permit's harvester (`NotPermitHolder`); permit valid (`PermitInvalid`); plots distinct (`DuplicatePlot`), covered by the permit (`PlotNotInPermit`) and compliant (`PlotNotCompliant`); calls `consumePermitVolume` (`PermitVolumeExceeded`). Batch volume = Σ volumes; origin plots = `plotIds`. Token minted to sender. |
| `offer(uint256 tokenId, address to)` | current holder (`NotHolder`) | batch Active (`BatchRetired`); `to` is not sender (`SelfOffer`) and is a registered participant (`UnknownParticipant`); replaces any existing offer |
| `cancelOffer(uint256 tokenId)` | current holder | offer exists (`NoOffer`) |
| `accept(uint256 tokenId)` | offered recipient | no offer → `NoOffer`; other caller → `NotOfferRecipient`; transfers token, clears offer |
| `transform(uint256[] inputIds, Output[] outputs, bytes32 docHash) → uint256[] outputIds` | SAWMILL | ≥1 input (`EmptyInputs`), ≥1 output (`EmptyOutputs`); sender holds every input (`NotHolder`); inputs Active (`BatchRetired`) and distinct (`DuplicateInput`); every output volume > 0 (`InvalidVolume`); `Σ output.volume ≤ Σ input.volume` (`VolumeNotConserved`); inputs become Retired and lose pending offers; every output gets `parents = inputIds`, `originPlots = union(inputs.originPlots)`, holder = sender |
| `getBatch(uint256) → Batch` | view | `UnknownBatch` |
| `batchCount() → uint256` | view | ids are `1..count` |
| `pendingOffer(uint256) → address` | view | `address(0)` if none |
| `isEudrReady(uint256 tokenId) → bool` | view | Active **and** every origin plot `isPlotCompliant` |

Standard ERC-721 `transferFrom` / `safeTransferFrom` / `approve` **revert** (`DirectTransferDisabled`):
custody only moves through `offer`/`accept`. `ownerOf` = current holder.

Events: `BatchMinted(uint256 tokenId, uint256 permitId, address holder, uint256 volume)`,
`TransferOffered(uint256 tokenId, address from, address to)`,
`OfferCancelled(uint256 tokenId)`,
`TransferAccepted(uint256 tokenId, address from, address to)`,
`BatchTransformed(uint256[] inputIds, uint256[] outputIds, address processor, bytes32 docHash)`.
(Plus the standard ERC-721 `Transfer` event.)

## Python mirror (`LedgerService`)

Python names are snake_case versions of the Solidity names (`mint_from_permit`, `get_batch`, …).
Every write method takes `actor: str` (demo-account key, e.g. `"harvester"`) as first argument;
`ChainLedger` signs with that account's key, `FakeLedger` uses it as `msg.sender`. Violations raise
`LedgerError(code, message)` where `code` is the Solidity custom-error name above. Reads return
dataclasses (`Plot`, `Permit`, `Batch`, `Participant`, `LedgerEvent`); `Batch` also carries
`holder` (`ownerOf`) and `pending_offer`. Extra methods:

- `participants()` — all registered participants (chain: from `ParticipantRegistered` events).
- `events(token_id=None)` — domain events from both contracts, in chain order, with the Solidity
  event names and argument names (role ids converted to role names). ERC-721 `Transfer` and
  AccessControl events are excluded.
- `now()` / `advance_time(seconds)` — chain time; `advance_time` is for tests and demos only.

## Deployment file

`contracts/scripts/deploy.ts` (WP1) deploys `TimberRegistry`, then `BatchToken(registryAddress)`,
calls `setBatchToken`, registers accounts 1–7 below with their roles and names, and writes
`contracts/deployments/localhost.json` (git-ignored):

```json
{
  "chainId": 31337,
  "contracts": {
    "TimberRegistry": { "address": "0x…", "abi": [ … ] },
    "BatchToken":     { "address": "0x…", "abi": [ … ] }
  }
}
```

## Demo accounts (Hardhat default accounts)

| Index | Key in backend | Role | Display name |
|---|---|---|---|
| 0 | `admin` | admin (deployer) | Consortium admin |
| 1 | `oracle` | ORACLE | State Forest Service (mock) |
| 2 | `forest_owner` | FOREST_OWNER | Forest owner Jānis Bērziņš |
| 3 | `harvester` | HARVESTER | MežaCirte SIA |
| 4 | `haulier` | HAULIER | KokVedējs SIA |
| 5 | `sawmill` | SAWMILL | Zāģētava Vidzeme SIA |
| 6 | `exporter` | EXPORTER | Baltic Timber Export SIA |
| 7 | `auditor` | AUDITOR | EUDR auditor |

(Fictional company names.) Hardhat's dev keys are public knowledge — never use them anywhere real.
