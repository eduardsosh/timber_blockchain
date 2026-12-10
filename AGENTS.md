# AGENTS.md

Onboarding notes for AI coding agents (and humans) working in this repository.

## What this project is

> **Prototype with a real business purpose.** Every rule must make sense for actual Latvian timber
> trade under the EUDR. When the course docs are silent, model reality (see
> `docs/requirements.md` and ADR-0009 for how we checked the real permit process), keep it simple,
> and record the simplification as an ADR.

**Tracing Timber on the Blockchain: A Solution for EUDR** — the practical implementation for the
course *DatZM029 Blockchain for Business (2026)*, University of Latvia, Group 11.

A web application backed by a **permissioned blockchain** that traces timber from forest plot to
buyer and produces the evidence needed for an EU Deforestation Regulation (EUDR, Reg. (EU)
2023/1115) **due diligence statement (DDS)**. Target users: Latvian forest owners, harvesters,
hauliers, sawmills, exporters, and auditors (read-only).

The code is a **prototype / partial technical solution**. The course grades a scholarly paper and
a presentation; the code must demonstrate the core mechanism convincingly, not be production-ready.
Prefer a small, working, well-tested end-to-end flow over breadth.

## Domain model (the business process)

1. **Felling registration** — the forest owner registers a plot (= a felling site, *cirsma*, with
   its geolocation polygon). The State Forest Service (mock oracle) records the felling permit
   (*apliecinājums*): its plots, the **planned volume per plot** and the harvester holding the
   cutting rights. The plot is checked against the **31 Dec 2020 deforestation cut-off** using
   satellite data (mock oracle). See ADR-0009/0011.
2. **Log batches** — each truckload is registered as a batch: species, volume (m³), origin plots.
   **Each batch is a unique token.**
3. **Custody transfer** — a batch changes holder only when the sender **offers** and the receiver
   **accepts** (both sign). Custody is never ambiguous.
4. **Transformation at the sawmill** — input batches are consumed (retired) and output batches
   (e.g. sawn boards) are minted. Outputs **inherit all origin plots** of their inputs, and
   **volume out must not exceed volume in**. Splits and merges conserve volume.
5. **Export / DDS** — exporter traces a batch through its parents to every origin plot; the app
   compiles DDS data. Auditors get read access.

### Smart-contract rules (invariants — must be enforced on-chain and covered by tests)

- Only the harvester named on a **valid permit** can create log batches, stating the volume taken
  from each plot; each must fit **that plot's remaining planned volume** (ADR-0009 — a plausibility
  check against inventory data, not a legal cap).
- Transfers are **two-step** (offer → accept); the holder cannot push a batch onto someone unilaterally.
- Split/merge/transform must **conserve volume** (out ≤ in) and **propagate origin plots**.
- A batch is **EUDR-ready** only if *every* origin plot has geolocation, a permit (valid **at
  felling time**, ADR-0010), and a passed deforestation check.
- Consumed batches are **retired** and can no longer be transferred or transformed.

### On-chain vs off-chain

- **On-chain:** participants/roles, plots (id + geolocation hash/reference), permits, check
  results, batch tokens (volume, species, holder, parents, origin plots, status), custody events,
  document **hashes**.
- **Off-chain:** documents (permits, delivery notes, sawing reports), prices and contracts,
  geometry files, satellite imagery. Only their hashes go on-chain — commercial data stays private.
- **Oracles (mocked in the prototype):** State Forest Service permit registry and the satellite
  deforestation check. Be explicit in code/comments that these are mocks — the paper discusses the
  oracle problem.

### Example scenario (use for seeds, tests and the demo)

Permit P-0815 covers plots A (20 m³ planned) and B (15 m³); P-0932 covers C (18 m³) and D (16 m³).
Log token **L-17** (spruce, 17 m³ from A + 13 m³ from B = 30 m³); **L-22** (pine, 16 m³ from C +
14 m³ from D = 30 m³). Both move harvester → haulier → sawmill (offer + accept). Sawmill
saws them into **S-45** (sawn boards, 33 m³, parents L-17 + L-22, origin plots A–D), then splits
S-45 into **E-1** (20 m³) and **E-2** (13 m³), transferred to the exporter. E-1 and E-2 are
EUDR-ready.

## Tech stack (decided — see `docs/decisions/`)

- **Contracts:** Solidity 0.8.x + OpenZeppelin Contracts 5.x, Hardhat (TypeScript tests, ethers v6),
  local Hardhat network (chainId 31337). Production target argued in the paper: Hyperledger Besu.
- **Backend + UI:** Python 3.10+, FastAPI, Jinja2 templates, HTMX (vendored, no JS build step),
  web3.py. Single process serves pages and talks to the chain.
- **Keys:** custodial — the backend signs with the Hardhat dev key of the logged-in demo company.
- **Ledger abstraction:** `LedgerService` with `FakeLedger` (in-memory) and `ChainLedger` (web3),
  selected by `LEDGER=fake|chain`.

## Where to look first

| Need | Read |
|---|---|
| **What we must satisfy, and where each requirement is implemented/tested** | `docs/requirements.md` |
| Setup, run, test, where code goes | `docs/development.md` |
| Components, data model, flows | `docs/architecture.md` |
| **Exact contract functions, rules, error names, events, demo accounts** | `docs/contract-spec.md` (source of truth) |
| Who does what, by when | `docs/work-plan.md` |
| UI pages, endpoints, form/HTMX conventions | `docs/ui.md`, ADR-0012 |
| Why a choice was made | `docs/decisions/` (ADRs) |
| Process diagrams (as-is / to-be / use cases) | `docs/process-models.md` |
| Metrics for the paper, course concepts | `docs/evaluation.md` |
| Git/PR rules, style | `CONTRIBUTING.md` |

## Repository layout

```
AGENTS.md / CLAUDE.md   agent onboarding (CLAUDE.md just imports this file)
README.md               human intro + quick start
CONTRIBUTING.md         workflow, PR checklist, style
dev.py                  one-command launcher (chain + deploy + seed + web); --fake = no chain
docs/                   architecture, contract spec, work plan, ADRs  (committed)
contracts/              Hardhat project
  contracts/            TimberRegistry.sol, BatchToken.sol, interfaces/, mocks/
  test/                 contract tests
  scripts/deploy.ts     deploys + writes contracts/deployments/localhost.json (git-ignored)
  scripts/gas-report.ts gas per business step (`npm run gas-report`, metric M3)
backend/
  app/main.py           FastAPI app
  app/ledger/           base.py (interface), fake.py, chain.py
  app/oracles/          mock State Forest Service + satellite check
  app/services/         trace.py, dds.py
  app/documents.py      off-chain DocumentStore (SHA-256); routes get it via get_documents  [WP4]
  app/accounts.py       demo companies + custodial Hardhat keys
  app/web.py            templates, render(), current_account, NAV, error messages
  app/dev_seed.py       minimal demo data (plots A–D, L-17, L-22)
  app/routes/, templates/, static/   (htmx.min.js vendored)
  tests/                pytest; test_ledger_contract.py runs against fake and chain
scripts/                demo_scenario.py (runs backend/app/demo_scenario.py)
.docs/                  course PDFs — LOCAL ONLY, git-ignored, never commit
```

(Paths not yet present are planned; see `docs/work-plan.md`.)

## Rules for agents

- **Before changing behaviour, check `docs/requirements.md`.** If your change affects a row
  (requirement, rule, DDS field), update the row and add an ADR. Never silently drop a requirement.
- `docs/contract-spec.md` is the contract between work packages. If you change an interface,
  update the spec, the Solidity interface, `backend/app/ledger/base.py` and `fake.py` in the same
  change — or don't change it.
- Stay inside the work package you were asked to work on; other people own the other packages
  (`docs/work-plan.md`). Don't "helpfully" implement someone else's package.
- Record any new architectural decision as an ADR (`docs/decisions/0000-template.md`).
- Run the tests you touched: `npx hardhat test` (in `contracts/`), `python -m pytest` (in `backend/`),
  and `ruff check backend dev.py --config backend/pyproject.toml`.
- Quick run without a chain: `python dev.py --fake` (see `docs/development.md`).
- `.docs/` holds course material (one-pager `eudr_timber_one_pager.pdf`, grading guidelines
  `2026_course_work_gudeilines_LU.pdf`). Read it if present; never commit it or copy it verbatim.

## Development workflow

- **Never commit directly to `main`.** Work on `feature/<short-name>` or `bugfix/<short-name>`
  branches and merge via pull request.
- **Rebase merges only** (no merge commits, no squash). Keep commits small and meaningful;
  rebase on `main` before opening/updating a PR.
- Commit messages: imperative mood, short subject line (`Add custody offer/accept to BatchToken`).
- Every PR that touches smart contracts must include or update tests for the affected invariants.
- Must run on **both Linux and Windows**: no bash-only scripts as the only way to do something, use
  cross-platform tooling, avoid hard-coded path separators, keep line endings consistent.
- Never commit secrets or real private keys. Hardhat's well-known dev accounts are fine for local
  use only.

## Things that help the paper (keep in mind while coding)

The paper must show measurable results and use diagrams. Where cheap, make the code produce
evidence for it:

- Tests that demonstrate each invariant (good appendix material).
- A scripted end-to-end demo of the example scenario.
- Gas / transaction-count measurements per business step (useful for "results" and cost discussion).
- Keep contract and data-model names aligned with the business-process vocabulary above so
  BPMN / use-case diagrams map 1:1 onto the code.
