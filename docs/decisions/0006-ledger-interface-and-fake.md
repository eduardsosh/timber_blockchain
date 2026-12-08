# 0006. `LedgerService` interface with an in-memory fake

- Status: Accepted
- Date: 2026-12-08

## Context
Five people work in parallel for three days. The UI and services cannot wait for the contracts,
and the contracts cannot wait for the UI.

## Decision
All backend code talks to the ledger only through the `LedgerService` interface
(`backend/app/ledger/base.py`), which mirrors `docs/contract-spec.md`. Two implementations:
`FakeLedger` (pure Python, enforces the same rules, no Node needed) and `ChainLedger` (web3.py).
Selected with `LEDGER=fake|chain`. A shared pytest suite runs against both to prove they behave
the same.

## Consequences
UI and service work starts on day 1 using the fake. The spec must be kept in sync in three places
(Solidity, `base.py`, `fake.py`) — the shared test suite catches drift. The fake is also handy for
fast UI demos when no chain is running.
