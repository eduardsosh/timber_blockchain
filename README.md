# timber_blockchain — Tracing Timber on the Blockchain (EUDR)

University of Latvia, DatZM029 *Blockchain for Business* (2026) — Group 11 final project.

A web application backed by a permissioned-style EVM blockchain that traces timber from forest plot
to export and compiles the evidence for an EU Deforestation Regulation due diligence statement.
Each batch of wood is a token; smart contracts enforce permits, two-sided custody handovers,
volume conservation at the sawmill, and the "EUDR-ready" check.

> Status: under construction — see [docs/work-plan.md](docs/work-plan.md).

## Stack

Solidity + OpenZeppelin on a local Hardhat network · Python FastAPI + Jinja2 + HTMX web app ·
web3.py. Reasons: [docs/decisions/](docs/decisions/).

## Quick start

Requirements: **Python 3.10+** and **Node.js 22 LTS** (Node only needed for the real chain).

```bash
# one-time setup (Linux / macOS)
python -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
npm install --prefix contracts

# one-time setup (Windows PowerShell)
py -m venv .venv; .venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
npm install --prefix contracts

# run everything: local chain + contracts + demo data + web app on http://127.0.0.1:8000
python dev.py

# UI-only mode without a blockchain (in-memory fake ledger)
python dev.py --fake
```

`--fake` works today; the full chain mode needs the contracts and deploy script (WP1/WP2).
More: [docs/development.md](docs/development.md).

## Documentation

- [Developer guide](docs/development.md) — setup, run, test, where your work plugs in
- [Architecture](docs/architecture.md)
- [Contract specification](docs/contract-spec.md)
- [Work plan](docs/work-plan.md)
- [Decision records](docs/decisions/)
- [Contributing](CONTRIBUTING.md) — **all changes to `main` go through pull requests; rebase merges only.**
- [AGENTS.md](AGENTS.md) — onboarding for AI coding agents
