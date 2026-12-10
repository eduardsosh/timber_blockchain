# Supply-chain UI (WP3)

Server-rendered pages (FastAPI + Jinja2) with HTMX for in-place updates. No JS build step.
Decisions and their reasons: [ADR-0012](decisions/0012-wp3-ui-conventions.md) (builds on ADR-0009/0011).

## Pages per role

| Role | Page | Path | What it does | Ledger calls |
|---|---|---|---|---|
| everyone | Dashboard | `/dashboard` | Offers waiting for you (Accept), batches you hold (Offer to…), your pending offers (Cancel), processed (retired) batches | `offer`, `accept`, `cancel_offer` |
| forest owner | My plots | `/plots` | List my plots with check status and compliance; register a plot from a GeoJSON upload; sample files to download | `register_plot`, then `record_check` as oracle |
| harvester | Permits | `/permits` | My permits: planned/felled/remaining volume **per plot**, validity; import a permit by number from the mock State Forest Service | `record_permit` as oracle |
| harvester | Register truckload | `/mint` | Mint a log batch: permit, m³ taken **from each plot**, species, delivery note | `mint_from_permit` |
| sawmill | Transform | `/transform` | Saw, merge or split: choose inputs, add N outputs, live volume balance, sawing report | `transform` |

The forest-owner and harvester dashboards also show a summary (plots / permits with remaining
volume). Haulier, exporter and auditor use the dashboard only. WP4 adds trace, DDS and auditor
pages to `NAV` in `backend/app/web.py`.

### HTTP endpoints

| Method | Path | Returns |
|---|---|---|
| POST | `/batches/{id}/offer` (form `to`) | HTMX: `_dashboard_body.html` + OOB `#flash`; otherwise 303 → `/dashboard` |
| POST | `/batches/{id}/cancel` | same |
| POST | `/batches/{id}/accept` | same |
| POST | `/plots` (multipart `label`, `geojson`) | 303 → `/plots`, or 400 with the form |
| GET | `/plots/sample.geojson?label=&deforested=` | a demo polygon (`deforested=true` fails the mock check) |
| POST | `/permits/import` (form `number`) | 303 → `/permits`, or 400 |
| GET | `/mint?permit=<id>` | mint form for that permit |
| POST | `/mint` (multipart `permit`, parallel `plots`[] + `volumes`[] (m³, blank = none), `species`, `note_number`, `note_file`?) | 303 → `/dashboard`, or 400 |
| GET | `/transform?inputs=<id>&split=1` | transform form, preselected (split shortcut) |
| POST | `/transform` (multipart `inputs`[], `out_species`[], `out_volume`[], `report_number`, `report_file`?) | 303 → `/dashboard`, or 400 |
| POST | `/transform/balance` | HTMX fragment `_balance.html` |
| GET | `/transform/output-row` | HTMX fragment `_output_row.html` |

## How it works

- **Code:** `backend/app/routes/{dashboard,custody,plots,harvest,transform}.py`, templates in
  `backend/app/templates/` (fragments start with `_`), shared helpers in `backend/app/web.py`
  (`render`, `flash`, `parse_m3`, `FormError`, `ERROR_MESSAGES`, `NAV`, `trace_url`), styles in
  `backend/app/static/app.css`.
- **Errors:** every `LedgerError` code from the spec has a plain-language text in
  `ERROR_MESSAGES` (a test checks this against `fake.py` and the Solidity interfaces).
  `error_detail` adds context, e.g. "Requested 6 m³, remaining 5 m³." Form pages show errors
  inline and keep what the user entered. HTMX actions show them in `#flash`.
- **Documents:** uploads and generated records go through `app/documents.py` into
  `DATA_DIR/documents/` (WP4's content-addressed store). Only hashes go on-chain.
- **Mock oracles:** plot registration triggers the satellite check, and permit import writes the
  permit, both through the `oracle` account. The UI labels them as mocks.
- **Tests:** `backend/tests/test_ui_flows.py` runs every flow on the seeded fake, including the
  full example scenario (L-17 + L-22 → S-45 → E-1 + E-2 → exporter, both EUDR-ready).

## Demo walkthrough (fake or chain)

1. `python dev.py --fake` (or `python dev.py` for the real chain) → http://127.0.0.1:8000
2. **Harvester** (MežaCirte SIA): dashboard shows L-17 (#1) and L-22 (#2) → *Offer* both to KokVedējs SIA.
3. **Haulier**: *Accept* both → *Offer* to Zāģētava Vidzeme SIA. **Sawmill**: *Accept*.
4. **Sawmill** → *Transform*: inputs #1 + #2, one output "sawn boards" 33 m³ (balance box shows
   60 → 33, 27 m³ loss, plots A–D inherited) → batch #3 (S-45).
5. Dashboard → *Split* on #3: outputs 20 and 13 m³ → #4 (E-1), #5 (E-2). *Offer* both to the exporter.
6. **Exporter**: *Accept* → both show **EUDR ready**.
7. Negative case: **Forest owner** → *My plots* → download the "fails the check" sample and
   register it → check **failed**, plot never compliant.
8. Rule violations to show: mint more than a plot's remaining planned volume (e.g. 3 m³ from Plot B,
   which has 2 m³ left); transform with output >
   input; accept as a company the batch was not offered to.

## Known limitations

- No CSRF protection and no real authentication (demo login, ADR-0004).
- Pages are not role-gated; the ledger enforces permissions on writes (ADR-0012 §4).
- On-chain batch ids are numbers (`#3`); the human names in the story (S-45) exist only in the docs.
- Reads are not paginated or cached: each page reads all plots, permits and batches. Fine for a
  demo; slow with thousands of tokens on a real chain (an indexer would be the fix).
- Fake-ledger data resets on every server reload.
- Runs on the real chain (M2, checked 11.12: `test_ui_flows.py` and `test_web.py` pass with the app
  on a seeded Hardhat chain, and `python dev.py` serves the full demo). Screenshots for the paper
  appendix are taken by hand from that run.
