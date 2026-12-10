# 0012. Supply-chain UI conventions and WP3 integration decisions

- Status: Accepted; items 4, 6, 7 and 10 amended by WP4 (see the note at the end)
- Date: 2026-12-08

## Context
WP3 (supply-chain UI) was finished before WP1, WP2 and WP4. Building the forms meant settling
questions the spec leaves open: who triggers the satellite check, how a permit gets on-chain from
the harvester UI, what `docHash` points to when the user uploads nothing, and where uploaded files
go before WP4's document store exists. These choices affect WP4 and the integration work, so they
are written down here. Builds on ADR-0009 (planned volume per plot) and ADR-0011 (who registers
what). The details are in [`docs/ui.md`](../ui.md).

## Decision

**Interaction pattern**
1. Forms are plain HTML POSTs. On success the route redirects (303) with a flash message
   (`web.flash`). On a `LedgerError`, or on invalid input (`web.FormError`), it re-renders the
   same page with status 400, the error, and the values the user entered.
2. HTMX is used only for in-place actions: offer, cancel and accept on the dashboard (the
   response is the `#dashboard-body` fragment plus an out-of-band `#flash`), the live volume
   balance on the transform page, and adding output rows. `base.html` sets `htmx-config` so 4xx
   responses are swapped. The `LedgerError` handler in `main.py` sends `HX-Retarget: #flash`, so
   errors appear in the page's message area.
3. Volumes are entered and shown in m³ with at most 3 decimals (litre precision), parsed by
   `web.parse_m3`. Code below the UI uses litres.
4. Pages are not restricted by role. They show the logged-in company's own data, and the ledger
   enforces permissions (a wrong role gets the "Your role is not allowed" error). The navigation
   (`NAV`) offers each role only its own pages.

**Data written on-chain from the UI**
5. **Plot registration:** accepts a GeoJSON Feature, a FeatureCollection with exactly one
   feature, or a bare Polygon/MultiPolygon (normalised to a Feature). The Feature is stored
   off-chain in canonical JSON, and `geoHash` = `sha256_json(feature)` (the same function
   `dev_seed` uses), so the stored file's SHA-256 equals the on-chain hash. If the label field is
   empty, the label comes from `properties.label`.
6. **Satellite check:** runs automatically right after `registerPlot`
   (`oracles.satellite.check_plot`). It runs the mock check and writes `recordCheck` through the
   `oracle` account. The evidence hash is the hash of a stored JSON evidence report
   (`type: deforestation_check_report`: provider, cut-off date, plot id and label, geometry hash,
   result, finding, checked at). This matches the flow in `architecture.md` §4.
7. **Permit import** (how ADR-0011 looks in the UI): the harvester types a permit number on
   `/permits`. The backend looks it up in `oracles.permit_registry` (plots + planned volume per
   plot) and writes `recordPermit` through the `oracle` account. If a plot's permit is still
   valid, the ledger refuses it (`PlotAlreadyPermitted`). The import itself is
   `oracles.permit_registry.import_permit`, shared with the seed scripts. The permit document is a
   full JSON record (`type: felling_permit`: number, issuer, legal basis, cutting-rights holder,
   felling sites with planned volume, issued at / valid until); its hash is the on-chain
   `docHash`. The UI reads the number back from the stored document to show it and to reject a
   second import of the same permit, and refuses a permit issued to a different harvester. The
   permit's plots are matched to registered plots by label; if any is missing, the import is
   refused.
8. **Mint form = one row per plot of the permit** (ADR-0009): the harvester enters the m³ taken from
   each plot, as on the delivery note; empty rows are left out, and the batch volume is the sum.
   Plots that are not compliant or have no remaining planned volume are disabled. Permit pages
   show planned / felled / remaining per plot.
9. **Every `docHash` refers to a stored document.** For mint (delivery note) and transform
   (sawing report), the user enters a reference number and may upload a file. With a file, the
   hash is the file's SHA-256. Without one, the backend stores a generated JSON record
   (`type: delivery-note` / `sawing-report`) and uses its hash.
10. **`app/documents.py`** was created by WP3 as a minimal store. **WP4 owns it** and replaced it
   with a content-addressed `DocumentStore` (files under `DATA_DIR/documents/<sha256 without
   0x>.bin` plus a `.name` file with the original filename, re-hashed on read), download and
   verification. The app holds one store (`app.state.documents`); every route, WP3's included,
   gets it with `documents.get_documents(request)`.

**Custody and transform**
11. The offer form lists only participants with custody roles (harvester, haulier, sawmill,
    exporter), never the oracle, the auditor or yourself, and preselects the next role in the
    chain (harvester→haulier→sawmill→exporter). The contract would accept any registered
    participant; this is a UI restriction only. A recipient cannot decline an offer (it isn't in
    the spec); only the holder can cancel.
12. One transform form covers sawing, merging and splitting. "Split" on the dashboard opens it
    with one input and two output rows of the same species. Output rows left completely empty
    are ignored. The live balance is advisory; the ledger stays the authority (`VolumeNotConserved`).
13. Batches are shown as `#<tokenId>`. The story names (L-17, S-45, E-1) are not on-chain.
14. **Link to WP4's trace page:** batch ids become links when a route **named `trace`** with a
    path parameter **`token_id`** exists (`web.trace_url`). WP4: register e.g.
    `@router.get("/trace/{token_id}", name="trace")` and the links appear without changes to WP3.

## Alternatives considered
- **HTMX everywhere (hx-boost)**: htmx does not swap 4xx responses by default, and multi-field
  forms with file uploads gain little from it. Plain POST/redirect is simpler and works without JS.
- **Separate "run check" button for the oracle**: one more manual step in the demo. Doing it
  automatically matches the architecture flow, and the result is visible right away.
- **Oracle UI login for permits**: the oracle account cannot log in (`can_log_in=False`); the
  harvester-triggered import plus the explicit "mock oracle" note is easier to demo.
- **Zero `docHash` when nothing is uploaded**: the batch would point to nothing. A generated
  record keeps the "hash on-chain, document off-chain" story consistent.

## Consequences
- WP4 builds on `documents.py`, the evidence-report format and the permit document format, and may
  extend them. Changing a format changes the hashes of the demo data, so do it in one go.
- The UI uses only `LedgerService`, so switching to `LEDGER=chain` needs no UI changes as long as
  `ChainLedger` follows the spec.
- Paper: the oracle writes come from the backend acting as the State Forest Service and the
  satellite provider. This is a prototype shortcut (oracle problem, architecture §5).

## Amendment (WP4, PR #9)
WP4 changed three formats in one go, as the consequences above require: the store location
(item 10), the satellite evidence report (item 6) and the permit document (item 7). WP4 also made
one exception to item 4: the DDS pages are restricted to the exporter and the auditor
(ADR-0013). The items
above describe the current state; how the evidence is used for trace and DDS is in
[ADR-0013](0013-evidence-derivations.md) and [tracing-and-dds.md](../tracing-and-dds.md).
