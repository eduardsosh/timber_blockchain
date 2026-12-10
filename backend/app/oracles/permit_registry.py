"""Mock State Forest Service (Valsts meža dienests) felling-permit registry.

MOCK — real world: permits come from the State Forest Service. Here: fixtures. The oracle problem
(why should the chain trust this data?) is discussed in the paper: the permit *document* is stored
off-chain and its SHA-256 goes on-chain, signed by the oracle account (ADR-0011).
"""

from __future__ import annotations

from dataclasses import dataclass

from app import accounts
from app.documents import DocumentStore
from app.ledger.base import LedgerService

ISSUER = "Valsts meža dienests (MOCK oracle)"
LEGAL_BASIS = "MK noteikumi Nr. 935 'Noteikumi par koku ciršanu mežā'"
DAY = 24 * 3600


@dataclass(frozen=True)
class PermitRecord:
    """Shape of a Latvian felling permit ("apliecinājums koku ciršanai", MK Nr. 935 p.74) plus the
    planned volume per felling site from the application (p.76.4). See ADR-0009."""

    number: str  # e.g. "P-0815"
    planned_volumes: dict[str, int]  # plot label -> planned felling volume, litres
    valid_days: int  # 3 calendar years for most fellings (p.84.2); shortened in the demo
    holder_key: str = "harvester"  # demo account holding the cutting rights


PERMITS: dict[str, PermitRecord] = {
    "P-0815": PermitRecord("P-0815", {"Plot A": 20_000, "Plot B": 15_000}, 365),
    "P-0932": PermitRecord("P-0932", {"Plot C": 18_000, "Plot D": 16_000}, 365),
    # Negative cases of the demo scenario (see app/demo_scenario.py)
    "P-1044": PermitRecord("P-1044", {"Plot F (FAIL)": 10_000}, 365),
    "P-1107": PermitRecord("P-1107", {"Plot G": 12_000}, 365),
}


class PermitImportError(ValueError):
    """The mock registry cannot import a permit (unknown number, plots not registered yet).
    Not a LedgerError: those carry contract error names only (docs/contract-spec.md)."""


def lookup(number: str) -> PermitRecord | None:
    return PERMITS.get(number)


def permit_document(rec: PermitRecord, issued_at: int) -> dict:
    """The off-chain permit document whose hash is recorded on-chain."""
    holder = accounts.account(rec.holder_key)
    return {
        "type": "felling_permit",
        "number": rec.number,
        "issuer": ISSUER,
        "legal_basis": LEGAL_BASIS,
        "cutting_rights_holder": {"name": holder.name, "address": holder.address},
        "felling_sites": [
            {"label": label, "planned_volume_m3": litres / 1000}
            for label, litres in rec.planned_volumes.items()
        ],
        "issued_at": issued_at,
        "valid_until": issued_at + rec.valid_days * DAY,
    }


def import_permit(ledger: LedgerService, docs: DocumentStore, number: str) -> int:
    """Oracle action: look the permit up in the registry, store its document and record it on
    the ledger (signed by the oracle account). Plots are matched by label to registered plots.
    Returns the on-chain permit id."""
    rec = lookup(number)
    if rec is None:
        raise PermitImportError(f"no permit {number!r} in the registry")
    by_label: dict[str, int] = {}
    for plot in ledger.list_plots():
        by_label.setdefault(plot.label, plot.id)
    missing = [label for label in rec.planned_volumes if label not in by_label]
    if missing:
        raise PermitImportError(f"plot(s) not registered yet: {', '.join(missing)}")
    doc = permit_document(rec, ledger.now())
    return ledger.record_permit(
        "oracle",
        accounts.address_of(rec.holder_key),
        [by_label[label] for label in rec.planned_volumes],
        list(rec.planned_volumes.values()),
        doc["valid_until"],
        docs.put_json(doc, f"permit-{number}.json"),
    )
