# Contributing

## Workflow

1. Pull the latest `main`: `git switch main && git pull`.
2. Create a branch: `feature/<wp>-<short-name>` or `bugfix/<short-name>` (e.g. `feature/wp2-transform`).
3. Commit small, meaningful steps. Message: imperative mood, ≤ 72 chars subject
   (`Add offer/accept to BatchToken`).
4. Before pushing, rebase on main: `git fetch && git rebase origin/main`.
5. Open a pull request to `main`. Fill in the checklist below. Ask for one review
   (pairs are listed in [docs/work-plan.md](docs/work-plan.md)).
6. Merge with **"Rebase and merge"** only — no merge commits, no squash. Delete the branch afterwards.

**Never push directly to `main`.**

## PR checklist

- [ ] Tests pass locally (`npx hardhat test` in `contracts/`, `pytest` in `backend/`).
- [ ] New contract rules have tests (one test per rule *and* per revert).
- [ ] Interface changes update `docs/contract-spec.md`, the Solidity interface, `backend/app/ledger/base.py` and `fake.py` together.
- [ ] New decisions have an ADR in `docs/decisions/`.
- [ ] Works on Windows and Linux (no shell-only scripts, use `pathlib` for paths).
- [ ] No secrets, no real private keys, no course PDFs.

## Style

- Python: 3.10+, type hints, formatted with `ruff format`, linted with `ruff check`.
- Solidity: `0.8.x`, custom errors (not revert strings), NatSpec comments on public functions.
- TypeScript tests: one `describe` per function, test names state the rule
  (`"reverts when output volume exceeds input volume"`).
- Use the business vocabulary from `docs/contract-spec.md` in names (plot, permit, batch, offer,
  transform) so diagrams in the paper map 1:1 onto the code.
