# 0003. Python FastAPI backend with server-rendered HTMX UI

- Status: Accepted
- Date: 2026-12-08

## Context
Easy setup on Linux and Windows is a priority; the team is more comfortable with Python than with
frontend frameworks. The one-pager tentatively mentioned React. The backend is needed anyway for
off-chain documents, mock oracles and DDS compilation.

## Decision
One Python service: FastAPI + Jinja2 templates + HTMX (vendored JS file, no build step) + web3.py.
Plain CSS (optionally a classless/small CSS file such as Pico.css, vendored).

## Alternatives considered
- **React + Vite + ethers.js** (one-pager's tentative choice) — enables in-browser wallet signing,
  but adds a second JS toolchain, state management and MetaMask integration, all reported as the
  hard parts by previous teams.
- **Next.js full-stack** — same toolchain cost, and off-chain logic would be in TS rather than Python.
- **Flask** — fine too; FastAPI chosen for typed request models and auto-generated API docs at `/docs`.

## Consequences
No `npm run build` for the UI; any team member who knows HTML can work on pages. Transactions are
signed server-side, which requires [ADR-0004](0004-custodial-demo-keys.md).
