# BatchToken (WP2): how it works and its limitations

`contracts/contracts/BatchToken.sol` turns every batch of wood (a truckload of logs, a lot of sawn
boards) into one ERC-721 token ([ADR-0008](decisions/0008-one-batch-one-nft.md)). The exact
functions, errors and events are in [contract-spec.md](contract-spec.md); this page explains the
mechanism and what it does not do.

## How it works

**Roles come from the registry.** `BatchToken` keeps no role list of its own. For
`mintFromPermit` (HARVESTER) and `transform` (SAWMILL) it asks `TimberRegistry.participant(msg.sender)`,
and if the role is wrong it reverts with OpenZeppelin's `AccessControlUnauthorizedAccount(account, role)`,
the same error the registry uses. `offer` also asks the registry whether the recipient is a
registered participant.

**Minting a log batch** (`mintFromPermit`). The harvester names a permit, the plots the wood comes
from and the volume taken from each plot. The checks run in a fixed order, and `FakeLedger` uses
the same order so both return the same error. First the input shape (plots given, one volume per
plot, every volume > 0). Then the permit: it exists, the sender is its harvester, and it is still
valid. Then each plot: plots are distinct, each is covered by this permit, and each is compliant
(geolocation, passed deforestation check, permit on record). Last, `BatchToken` calls
`registry.consumePermitVolume`, which subtracts each volume from that plot's remaining planned
volume or reverts the whole transaction ([ADR-0009](decisions/0009-per-plot-planned-volume.md)).
The token's volume is the sum, its origin plots are the plots given, and it is minted to the
harvester.

**Custody: two signatures per handover.** The holder calls `offer(token, to)`. This records a
pending recipient and nothing else, and the token does not move. Only when the recipient calls
`accept(token)` does it change hands, through OpenZeppelin's internal `_update`, which also emits
the standard ERC-721 `Transfer`. A new offer replaces the old one, and `cancelOffer` withdraws it.
The public ERC-721 functions `transferFrom`, `safeTransferFrom` (both overloads), `approve` and
`setApprovalForAll` always revert with `DirectTransferDisabled`. That makes `offer` plus `accept`
the only path, so no one can push a batch onto someone else, and approved operators can't move
it either.

**Transform (saw, merge, split).** The sawmill names input batches it holds and the outputs it
produced (species and volume each). The contract checks that the inputs are distinct and Active,
that every output volume is > 0, and that **Σ output ≤ Σ input**. A lower output is allowed,
because sawing loses volume to sawdust, bark and offcuts. A higher output would mean wood of
unknown origin was added. The inputs are then marked `Retired` and their pending offers are
cleared. Every output records `parents = inputs` and `originPlots` = the deduplicated union of the
inputs' origin plots, in first-seen order. Merges, sawing and splits are all this one function,
with N→1, N→M or 1→M.

**EUDR-ready.** `isEudrReady(token)` is true only if the batch is Active and the registry says
**every** origin plot is compliant *right now*. Because origin plots are inherited, a plot that
later fails a re-check makes every descendant batch not ready.

**Retired tokens are not burned.** They stay with their last holder, so `ownerOf`, `getBatch` and
the history keep working for tracing. They can no longer be offered or transformed (`BatchRetired`).

## Python side

`ChainLedger` (`backend/app/ledger/chain.py`) maps the batch methods 1:1 onto the contract.
`get_batch` combines `getBatch`, `ownerOf` and `pendingOffer`. New ids are read from the
`BatchMinted` and `BatchTransformed` events in the receipt. `events()` reads the logs of both
contracts in one `eth_getLogs` call and keeps only the domain events of the spec, dropping ERC-721
`Transfer` and AccessControl events. It converts role ids to role names and `bytes32` to `"0x…"`,
so the output looks exactly like `FakeLedger.events()`.

## Tests and measurements

- `contracts/test/BatchToken.ts`: one test per rule and per custom error, against
  `contracts/mocks/MockTimberRegistry.sol` (a test-only registry with settable state). Run with
  `cd contracts && npx hardhat test`.
- `backend/tests/test_ledger_contract.py`: the shared suite, which proves `ChainLedger` behaves
  like `FakeLedger` (`LEDGER_TEST_CHAIN=1`, needs WP1's registry and deploy script).
- `contracts/scripts/gas-report.ts` (`npm run gas-report` in `contracts/`): gas per business step
  for the example scenario, printed as a Markdown table (metric M3 in
  [evaluation.md](evaluation.md)). It uses the real `TimberRegistry` once WP1 is merged and falls
  back to the mock before that. Only the run with the real registry gives the numbers for the paper.

## Limitations (prototype)

- **Trust in the registry.** `BatchToken` trusts whatever `TimberRegistry` reports, and the
  registry trusts its oracles, which are mocks here (the oracle problem, discussed in the paper).
- **Declared volumes are not measured.** The contract checks that volumes add up, not that they
  match reality. A harvester can under-declare and a sawmill can report less than it produced.
  The planned-volume cap and Σ out ≤ Σ in limit the damage but cannot detect this. Measurement
  data (scaling, sensors) would have to come in through further oracles.
- **No mixing ratios.** Outputs inherit all origin plots of their inputs but not *how much* comes
  from each. That is enough for an EUDR DDS, which lists all plots, but not for mass-balance
  accounting.
- **Volume lost in sawing is not recorded** as its own by-product token. The difference just
  disappears.
- **Gas grows with history.** Every transform copies the origin-plot list (O(n²) deduplication),
  so merging many batches from many plots gets more expensive. This is fine at prototype scale
  (see the gas report) and irrelevant on a permissioned network without fees, but it would need a
  different design (e.g. Merkle roots of plot sets) at national scale.
- **Compliance is evaluated live.** `isEudrReady` reflects the registry's current state, not a
  snapshot at the time of export. ADR-0010 explains why permit expiry is deliberately ignored.
- **No reversal.** A wrong mint or transform cannot be undone on-chain. Corrections would need an
  admin "void" flow, which is out of scope for v1.
- **Event reads are not indexed.** `ChainLedger.events()` fetches every log from block 0 on each
  call, and the trace page calls it once per batch in the tree. Fine for the demo chain; a real
  deployment would use an indexer (or a block-range cache).
- **No access control on reads.** Everything on the ledger is readable by every participant
  ([ADR-0005](decisions/0005-on-chain-off-chain-split.md): commercial data stays off-chain).
