# 0013. How trace and DDS data are derived (mass, species, period, customer)

- Status: Accepted
- Date: 2026-12-09

## Context
EUDR Art. 9(1) asks for species, net mass, production period, supplier and customer. The ledger
stores only volume (litres), a free-text species on log batches, and event timestamps (ADR-0005).

## Decision
- **Species** come from the *log batches in the ancestry* (processed batches carry "sawn boards").
  A processed batch's species mix is the volume-weighted mix of its inputs; all outputs of one
  transform share it. Scientific names via a fixed table in `services/dds.py`.
- **Mass** = volume × a documented density per species (air-dried Nordic averages), weighted by the mix.
- **Production period** = min/max `BatchMinted` timestamp of the ancestor log batches — a proxy for
  felling dates, labelled as such in the output.
- **Supplier** = sender of the last `TransferAccepted` (else the producer); **customer** is outside
  the ledger: the pending-offer recipient, or free text entered by the exporter. Postal address and
  e-mail are off-chain fixtures.
- **Readiness reasons** are recomputed from plot data and mirror `isEudrReady`; a test asserts they
  agree with the ledger for every batch. Missing/corrupt off-chain files are *warnings*, not reasons.
- **Demo negative cases:** plot F fails the satellite check (mint rejected, SC3); plot G passes,
  is exported, then a later check fails (ADR-0010: compliance is re-evaluated at read time).
- `SEED=full` loads the whole story (`app/demo_scenario.py`), `SEED=1` only plots A–D and L-17/L-22.
- **DDS pages are role-gated** (`/dds`, `/dds/{id}`, `/dds/{id}.json`): only the exporter (the
  operator who files the DDS) and the auditor may open them; others get a 403 page
  (`web.Forbidden`). This is an exception to ADR-0012 item 4 ("pages are not role-gated"). It is a
  UI rule, not a ledger rule: all chain data stays readable (ADR-0005), so it does not pretend to be
  a contract error. Trace, audit and document pages stay open to every role.
- **Oracle import failures are not `LedgerError`s.** `LedgerError` codes are contract error names
  only (contract-spec). The mock permit registry raises `PermitImportError` (a `ValueError`) for an
  unknown permit number or plots that are not registered yet.

## Alternatives considered
Store scientific name / mass on-chain — more gas, and the values are derivable. Real felling dates —
not on the ledger; would need a harvester-signed field (future work).

## Consequences
Mass is an estimate; say so in the paper. The DDS is *data for* a statement, not a filed one.
