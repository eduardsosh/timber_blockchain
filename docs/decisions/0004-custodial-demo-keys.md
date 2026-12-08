# 0004. Custodial demo keys, no browser wallets

- Status: Accepted
- Date: 2026-12-08

## Context
Each company must sign its own actions (offer, accept, transform). Real wallets (MetaMask) per
role make a live demo with 6+ roles slow and fragile.

## Decision
The backend holds the private keys of the Hardhat default accounts, one per demo company (mapping
in `docs/contract-spec.md`). The user picks "who am I" on a login page (no passwords); the backend
signs every transaction with that company's key. Contracts still see a distinct `msg.sender` per
company, so all on-chain rules (two-sided handover, role checks) are genuinely enforced.

## Alternatives considered
- **MetaMask per role** — real self-custody, but complex UI work and awkward to demo.
- **Single backend account** — would make every on-chain check meaningless.

## Consequences
The paper must state this as a prototype limitation: in production every company runs its own node
and signs with keys it controls (wallet or HSM); the backend would never hold others' keys.
