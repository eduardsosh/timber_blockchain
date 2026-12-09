# Architecture Decision Records

Short notes on decisions that shape the project, so the reasoning is not lost (and can be cited
in the paper's "analysis of alternatives" section).

- One file per decision: `NNNN-short-title.md`, numbered sequentially.
- Never rewrite an accepted ADR. To change a decision, add a new ADR and set the old one's
  status to `Superseded by NNNN`.
- Template: copy [`0000-template.md`](0000-template.md).

| # | Decision | Status |
|---|---|---|
| [0001](0001-record-decisions.md) | Record decisions as ADRs | Accepted |
| [0002](0002-evm-solidity-hardhat.md) | EVM + Solidity + Hardhat; Besu as production target | Accepted |
| [0003](0003-python-fastapi-htmx.md) | Python FastAPI backend with server-rendered HTMX UI | Accepted |
| [0004](0004-custodial-demo-keys.md) | Custodial demo keys, no wallets | Accepted |
| [0005](0005-on-chain-off-chain-split.md) | Only hashes on-chain; documents off-chain | Accepted |
| [0006](0006-ledger-interface-and-fake.md) | `LedgerService` interface with in-memory fake | Accepted |
| [0007](0007-v1-scope.md) | v1 scope | Accepted |
| [0008](0008-one-batch-one-nft.md) | One ERC-721 token per batch, volume as attribute | Accepted |
| [0009](0009-per-plot-planned-volume.md) | Volume cap per plot from the permit's planned volume | Accepted |
| [0010](0010-compliance-judged-at-felling-time.md) | Plot compliance does not require a still-valid permit | Accepted |
| [0011](0011-felling-registration-roles.md) | Owner registers plots; State Forest Service records permits | Accepted |
| [0012](0012-wp3-ui-conventions.md) | Supply-chain UI conventions; oracle triggers, permit import, document hashes | Accepted |
| [0013](0013-evidence-derivations.md) | How trace and DDS data are derived | Accepted |
