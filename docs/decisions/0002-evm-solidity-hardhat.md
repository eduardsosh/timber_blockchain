# 0002. EVM smart contracts in Solidity, Hardhat local network, Besu as production target

- Status: Accepted
- Date: 2026-12-08

## Context
The one-pager requires a permissioned blockchain run by the participating companies, batches as
tokens, and smart contracts enforcing creation, custody and compliance rules. The team has little
blockchain experience and must deliver within days; setup has to work on Linux and Windows.

## Decision
Write the contracts in Solidity with OpenZeppelin Contracts 5.x, develop and test with Hardhat
(TypeScript tests, ethers v6) on the local Hardhat network. Permissioning is enforced inside the
contracts with `AccessControl` roles. The production deployment we argue for in the paper is a
permissioned EVM network — Hyperledger Besu (IBFT/QBFT consensus, node permissioning) with one
validator node per participating company — which runs the same contracts unchanged.

## Alternatives considered
- **Hyperledger Fabric + chaincode** — natively permissioned with private data collections, but
  heavy configuration and documentation issues reported by previous course teams; too slow to set
  up in the time available.
- **Custom blockchain in Python (e.g. Flask)** — educational, but no smart contracts, so the
  rules would not be enforced by the ledger; weakens the core argument of the project.
- **Public Ethereum / L2 (Polygon, testnets)** — fees, public data, and participants are not
  known/licensed firms; contradicts the privacy requirement.
- **Truffle + Ganache** — discontinued.
- **Foundry** — excellent, but Solidity-only tests and less beginner documentation than Hardhat.
- **Python frameworks (Brownie, Ape)** — Brownie is unmaintained; Ape has a much smaller community.

## Consequences
Node.js is required to compile/test contracts and run the local chain. The local chain is not
actually permissioned at network level — the paper must state that the prototype demonstrates
permissioning at contract level and that network-level permissioning comes from Besu.
