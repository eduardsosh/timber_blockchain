# 0005. Only hashes on-chain; documents and geometry off-chain

- Status: Accepted
- Date: 2026-12-08

## Context
Competing companies will not share prices or contracts, and documents/GeoJSON are large. Buyers
and auditors still need to verify that a document was not changed after the fact.

## Decision
On-chain: participants, roles, plots (geometry hash + label), permits, check results, batches,
custody and transformation events, SHA-256 hashes of documents. Off-chain: the files themselves,
stored by the backend under `backend/data/documents/<sha256>.bin` (`app/documents.py`). Anyone holding a file can verify it
against the on-chain hash (the UI offers a "verify document" action).

## Consequences
Off-chain storage is single-server in the prototype; production would keep documents with each
company (or IPFS/private storage) and share them on request. Plot geolocation itself must go into
the DDS, so the exporter needs the GeoJSON from the forest owner off-chain — the hash proves it
is the registered one.
