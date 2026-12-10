"""Harvester: felling permits (list + import from the mock State Forest Service) and minting a log
batch ("register truckload") from a permit.

Permit import (ADR-0011, ADR-0012): the harvester types a permit number; the mock registry
(app.oracles.permit_registry, WP4) returns its record (plots + planned volume per plot, ADR-0009);
the backend writes it on-chain through the `oracle` account (`recordPermit`). The permit document
is `{"permit": "<number>"}` in canonical JSON (same as dev_seed), so the on-chain `docHash` also
identifies the permit number.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import RedirectResponse

from app import documents
from app.accounts import DemoAccount
from app.hashing import sha256_json
from app.ledger.base import LedgerError, LedgerService, Permit
from app.oracles import permit_registry
from app.web import FormError, current_account, flash, get_ledger, m3_exact, parse_m3, render

router = APIRouter()

DAY = 24 * 3600
SPECIES = ["spruce logs", "pine logs", "birch logs", "aspen logs", "black alder logs", "oak logs"]


def permit_document(number: str) -> dict:
    return {"permit": number}


def permit_numbers() -> dict[str, str]:
    """docHash -> permit number, for every permit the mock registry knows."""
    return {sha256_json(permit_document(n)): n for n in permit_registry.PERMITS}


def my_permits(ledger: LedgerService, me: DemoAccount) -> list[Permit]:
    mine = me.address.lower()
    return [p for p in ledger.list_permits() if p.harvester.lower() == mine]


def import_permit(ledger: LedgerService, me: DemoAccount, number: str) -> int:
    """Look the permit up in the mock registry and record it on-chain via the oracle account."""
    number = number.strip().upper()
    record = permit_registry.lookup(number)
    if record is None:
        raise FormError(f"Permit “{number}” was not found in the State Forest Service registry.")
    doc_hash = sha256_json(permit_document(number))
    if any(p.doc_hash == doc_hash for p in ledger.list_permits()):
        raise FormError(f"Permit {number} has already been imported.")
    by_label = {}
    for plot in ledger.list_plots():
        by_label.setdefault(plot.label, plot.id)
    missing = [lbl for lbl in record.planned_volumes if lbl not in by_label]
    if missing:
        raise FormError(
            f"Permit {number} covers plots that are not registered yet: {', '.join(missing)}. "
            "The forest owner must register them first."
        )
    documents.store_json(permit_document(number))
    return ledger.record_permit(
        "oracle",
        me.address,
        [by_label[lbl] for lbl in record.planned_volumes],
        list(record.planned_volumes.values()),
        ledger.now() + record.valid_days * DAY,
        doc_hash,
    )


# ---------------------------------------------------------------------- permits
def _permits_page(request, ledger, me, status_code=200, **extra):
    permits = my_permits(ledger, me)
    return render(
        request,
        "permits.html",
        status_code=status_code,
        permits=permits,
        valid={p.id: ledger.is_permit_valid(p.id) for p in permits},
        numbers=permit_numbers(),
        known=sorted(permit_registry.PERMITS),
        **extra,
    )


@router.get("/permits")
def permits_page(
    request: Request,
    me: DemoAccount = Depends(current_account),
    ledger: LedgerService = Depends(get_ledger),
):
    return _permits_page(request, ledger, me)


@router.post("/permits/import")
def permits_import(
    request: Request,
    number: str = Form(""),
    me: DemoAccount = Depends(current_account),
    ledger: LedgerService = Depends(get_ledger),
):
    try:
        if not number.strip():
            raise FormError("Enter a permit number, e.g. P-0815.")
        permit_id = import_permit(ledger, me, number)
    except (FormError, LedgerError) as e:
        return _permits_page(request, ledger, me, status_code=400, error=e, number=number)
    flash(request, f"Permit {number.strip().upper()} imported as permit #{permit_id}.")
    return RedirectResponse("/permits", status_code=303)


# ---------------------------------------------------------------------- mint
def remaining_total(p: Permit) -> int:
    return p.total_planned - p.total_used


def _mint_page(request, ledger, me, permit_id: int | None, status_code=200, **extra):
    permits = [p for p in my_permits(ledger, me) if ledger.is_permit_valid(p.id)]
    usable = [p for p in permits if remaining_total(p) > 0]
    selected = next((p for p in usable if p.id == permit_id), usable[0] if usable else None)
    plots = [ledger.get_plot(pid) for pid in selected.plot_ids] if selected else []
    return render(
        request,
        "mint.html",
        status_code=status_code,
        permits=usable,
        selected=selected,
        plots=plots,
        compliant={p.id: ledger.is_plot_compliant(p.id) for p in plots},
        numbers=permit_numbers(),
        species_options=SPECIES,
        remaining_total=remaining_total,
        form=extra.pop("form", {}),
        **extra,
    )


def parse_plot_volumes(plots: list[int], volumes: list[str]) -> tuple[list[int], list[int]]:
    """Rows of (plot, m³ text) -> (plot ids, litres). Blank rows mean "nothing from this plot"."""
    ids, litres = [], []
    for pid, text in zip(plots, volumes, strict=False):
        if text.strip():
            ids.append(pid)
            litres.append(parse_m3(text, f"Plot #{pid}"))
    if not ids:
        raise FormError("Enter the volume taken from at least one plot.")
    return ids, litres


@router.get("/mint")
def mint_page(
    request: Request,
    permit: int | None = None,
    me: DemoAccount = Depends(current_account),
    ledger: LedgerService = Depends(get_ledger),
):
    return _mint_page(request, ledger, me, permit)


@router.post("/mint")
async def mint(
    request: Request,
    permit: int = Form(...),
    plots: list[int] = Form([]),
    volumes: list[str] = Form([]),
    species: str = Form(""),
    note_number: str = Form(""),
    note_file: UploadFile | None = File(None),
    me: DemoAccount = Depends(current_account),
    ledger: LedgerService = Depends(get_ledger),
):
    """`plots` and `volumes` are parallel lists, one row per plot of the permit (ADR-0009)."""
    form = {
        "volumes": dict(zip(plots, volumes, strict=False)),
        "species": species,
        "note_number": note_number,
    }
    try:
        species = species.strip()
        if not species:
            raise FormError("Enter the species / assortment, e.g. spruce logs.")
        plot_ids, litres = parse_plot_volumes(plots, volumes)
        if not note_number.strip():
            raise FormError("Enter the delivery note number.")
        data = await note_file.read() if note_file is not None else b""
        if data:
            doc_hash = documents.store(data)
        else:
            doc_hash = documents.store_json(
                {
                    "type": "delivery-note",
                    "number": note_number.strip(),
                    "permitId": permit,
                    "plots": [
                        {"plotId": pid, "volumeLitres": v}
                        for pid, v in zip(plot_ids, litres, strict=True)
                    ],
                    "species": species,
                    "harvester": me.name,
                }
            )
        token_id = ledger.mint_from_permit(me.key, permit, plot_ids, litres, species, doc_hash)
    except (FormError, LedgerError) as e:
        return _mint_page(request, ledger, me, permit, status_code=400, error=e, form=form)
    flash(
        request,
        f"Truckload registered as batch #{token_id} ({species}, {m3_exact(sum(litres))}).",
    )
    return RedirectResponse("/dashboard", status_code=303)
