# Developer guide

## Setup (once)

Requirements: Python 3.10+, Node.js 22 LTS (Node only for contracts / real chain), git.

```bash
git clone git@github.com:eduardsosh/timber_blockchain.git && cd timber_blockchain

# Linux / macOS
python3 -m venv .venv && source .venv/bin/activate
# Windows PowerShell (if activation is blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned)
py -m venv .venv; .venv\Scripts\Activate.ps1

pip install -r backend/requirements.txt
npm install --prefix contracts
```

## Run

| Command | What you get |
|---|---|
| `python dev.py --fake` | Web app on http://127.0.0.1:8000 with the in-memory `FakeLedger` and demo data. No Node needed. Auto-reloads on code changes; data resets on every reload. |
| `python dev.py` | Starts a Hardhat node, deploys the contracts, loads demo data, starts the web app on the real chain. *(Needs WP1's deploy script.)* |
| `python dev.py --no-seed` | Same, but with an empty ledger. |

Log in by picking a company — there are no passwords (ADR-0004).

## Test

```bash
cd contracts && npx hardhat test            # Solidity contracts
cd backend && python -m pytest              # backend + shared ledger suite on FakeLedger
ruff check backend dev.py --config backend/pyproject.toml   # lint (CI runs this)
ruff format backend dev.py --config backend/pyproject.toml  # auto-format
```

Shared ledger suite against the real chain (from Thursday):

```bash
cd contracts && npx hardhat node                                # terminal 1
cd contracts && npx hardhat run scripts/deploy.ts --network localhost   # terminal 2
cd backend && LEDGER_TEST_CHAIN=1 python -m pytest tests/test_ledger_contract.py   # bash
# PowerShell: $env:LEDGER_TEST_CHAIN="1"; python -m pytest tests/test_ledger_contract.py
```

## Where your work plugs in

### WP1 — TimberRegistry
- Implement `contracts/contracts/TimberRegistry.sol` (`is AccessControl, ITimberRegistry`; constants from `interfaces/Roles.sol`).
- Tests in `contracts/test/TimberRegistry.ts` — copy the style of `test/Interfaces.ts`
  (`const { ethers } = await network.create();`). Use `revertedWithCustomError`.
- `contracts/scripts/deploy.ts` — format of the output file is in [contract-spec.md](contract-spec.md#deployment-file).
  Read ABIs from `artifacts/contracts/<Name>.sol/<Name>.json`.
- Thursday: fill the `WP1` methods in `backend/app/ledger/chain.py` (`register_participant` and
  `participant` are worked examples; `_transact`, `_call`, `_event_args` do the plumbing).

### WP2 — BatchToken
- Implement `contracts/contracts/BatchToken.sol` (`is ERC721, IBatchToken`), constructor takes the
  registry address. Override `transferFrom`/`safeTransferFrom`/`approve`/`setApprovalForAll` to revert.
- Until WP1 is merged, test against `contracts/contracts/mocks/MockTimberRegistry.sol` (write it:
  a simple contract implementing the view functions with settable return values and recording
  `consumePermitVolume(permitId, plotIds, volumes)`).
- Thursday: `WP2` methods in `chain.py`, incl. `events()`; gas report
  (`contracts/scripts/gas-report.ts`, `npm run gas-report`: gas used per business step from receipts).
- Status: done, see [batch-token.md](batch-token.md) (how it works, limitations).

### WP3 — Supply-chain UI  (done — see [ui.md](ui.md), [ADR-0012](decisions/0012-wp3-ui-conventions.md))
- Routers: `dashboard.py`, `custody.py`, `plots.py`, `harvest.py`, `transform.py`. Form pattern:
  POST → 303 + `flash()`; on `LedgerError`/`FormError` re-render with `error=` and status 400.
- One router module per area in `backend/app/routes/` (e.g. `plots.py`, `batches.py`, `transform.py`),
  registered in `backend/app/main.py`; add nav entries per role in `NAV` in `backend/app/web.py`.
- Templates in `backend/app/templates/`, extending `base.html`. Use `render(request, "x.html", ...)`.
- Get the user with `me: DemoAccount = Depends(current_account)` and the ledger with
  `ledger: LedgerService = Depends(get_ledger)`. Write calls take `me.key` as `actor`.
- A `LedgerError` raised in a route is turned into an error page automatically (or the `_error.html`
  fragment for HTMX requests). Add friendly texts to `ERROR_MESSAGES` in `web.py`.
- HTMX is loaded on every page (`hx-post`, `hx-target`, `hx-swap`) — use it for accept/cancel
  buttons and the live volume check; plain forms are fine elsewhere.

### WP4 — Evidence
- **Read [ADR-0012](decisions/0012-wp3-ui-conventions.md) first** — WP3 already decided some
  formats you build on.
- `backend/app/oracles/` — stubs exist; make them realistic (fixtures, evidence reports whose hash
  goes on-chain). The UI already calls `satellite.check(label, feature)` on plot registration
  (`routes/plots.py: run_satellite_check`, stores a JSON evidence report) and
  `permit_registry.lookup(number)` / `PERMITS` on permit import (`routes/harvest.py`). Keep
  those signatures or update the callers.
- `backend/app/documents.py` — **exists** (minimal, from WP3): `store`, `store_json`, `path_for`.
  Extend it (download route, verify page); keep those three functions compatible.
- Trace page: register it with `name="trace"` and a `token_id` path parameter; WP3's batch ids
  then link to it automatically (`web.trace_url`).
- `backend/app/services/trace.py`, `dds.py` (new) + routes/templates for trace, DDS and auditor views.
- `scripts/demo_scenario.py` — the full story; can build on `backend/app/dev_seed.py`.

## Conventions

- Volumes are **litres** everywhere in code (`30_000` = 30 m³); show m³ in the UI with the `m3` filter.
- Hashes are `"0x" + 64 hex` strings in Python, `bytes32` in Solidity.
- Never import `FakeLedger` or `ChainLedger` outside `app/ledger/` and tests — use `LedgerService`.
