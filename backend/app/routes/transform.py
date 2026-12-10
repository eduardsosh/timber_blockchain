"""Sawmill: transform input batches into N output batches (saw, merge, split).

The form posts `inputs` (token ids) and parallel lists `out_species` / `out_volume` (m³). The
live balance box re-posts the form to /transform/balance on every change (HTMX) and shows
input vs. output volume and the origin plots the outputs will inherit. The contract (or
FakeLedger) is still the authority: VolumeNotConserved etc. come back as errors.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import RedirectResponse

from app.accounts import DemoAccount
from app.documents import get_documents
from app.ledger.base import Batch, LedgerError, LedgerService, Output
from app.web import FormError, current_account, flash, get_ledger, parse_m3, render

router = APIRouter()

OUTPUT_SPECIES = [
    "sawn boards",
    "spruce boards",
    "pine boards",
    "planks",
    "beams",
    "sawdust",
    "wood chips",
]


def available_inputs(ledger: LedgerService, me: DemoAccount) -> list[Batch]:
    return [b for b in ledger.batches_held_by(me.address) if b.active]


def parse_outputs(species: list[str], volumes: list[str]) -> list[Output]:
    """Rows with both fields empty are ignored. Raises FormError."""
    outputs = []
    for n, (s, v) in enumerate(zip(species, volumes, strict=False), start=1):
        s, v = s.strip(), v.strip()
        if not s and not v:
            continue
        if not s:
            raise FormError(f"Output {n}: enter the species / product.")
        outputs.append(Output(s, parse_m3(v, f"Output {n}")))
    return outputs


def _page(request, ledger, me, status_code=200, *, inputs, rows, **extra):
    return render(
        request,
        "transform.html",
        status_code=status_code,
        batches=available_inputs(ledger, me),
        selected=set(inputs),
        rows=rows or [("", "")],
        species_options=OUTPUT_SPECIES,
        **extra,
    )


@router.get("/transform")
def transform_page(
    request: Request,
    inputs: list[int] = Query([]),
    split: bool = False,
    me: DemoAccount = Depends(current_account),
    ledger: LedgerService = Depends(get_ledger),
):
    rows: list[tuple[str, str]] = [("", "")]
    held = {b.id: b for b in available_inputs(ledger, me)}
    chosen = [held[i] for i in inputs if i in held]
    if split and len(chosen) == 1:
        # Split shortcut: same product, two parts — the user only fills in the volumes.
        rows = [(chosen[0].species, ""), (chosen[0].species, "")]
    return _page(request, ledger, me, inputs=[b.id for b in chosen], rows=rows, split=split)


@router.post("/transform")
async def transform(
    request: Request,
    inputs: list[int] = Form([]),
    out_species: list[str] = Form([]),
    out_volume: list[str] = Form([]),
    report_number: str = Form(""),
    report_file: UploadFile | None = File(None),
    me: DemoAccount = Depends(current_account),
    ledger: LedgerService = Depends(get_ledger),
):
    rows = list(zip(out_species, out_volume, strict=False))
    try:
        outputs = parse_outputs(out_species, out_volume)
        if not report_number.strip():
            raise FormError("Enter the sawing report number.")
        docs = get_documents(request)
        data = await report_file.read() if report_file is not None else b""
        if data:
            doc_hash = docs.put(data, report_file.filename or "sawing-report")
        else:
            doc_hash = docs.put_json(
                {
                    "type": "sawing-report",
                    "number": report_number.strip(),
                    "inputIds": inputs,
                    "outputs": [{"species": o.species, "volumeLitres": o.volume} for o in outputs],
                    "processor": me.name,
                }
            )
        out_ids = ledger.transform(me.key, inputs, outputs, doc_hash)
    except (FormError, LedgerError) as e:
        return _page(
            request,
            ledger,
            me,
            status_code=400,
            inputs=inputs,
            rows=rows,
            error=e,
            report_number=report_number,
        )
    ins = ", ".join(f"#{i}" for i in inputs)
    outs = ", ".join(f"#{i}" for i in out_ids)
    flash(request, f"Transformed {ins} into {outs}. The inputs are now retired.")
    return RedirectResponse("/dashboard", status_code=303)


@router.post("/transform/balance")
def balance(
    request: Request,
    inputs: list[int] = Form([]),
    out_species: list[str] = Form([]),
    out_volume: list[str] = Form([]),
    me: DemoAccount = Depends(current_account),
    ledger: LedgerService = Depends(get_ledger),
):
    """HTMX fragment: live volume balance. Advisory only; the ledger enforces the rule."""
    held = {b.id: b for b in available_inputs(ledger, me)}
    chosen = [held[i] for i in dict.fromkeys(inputs) if i in held]
    volume_in = sum(b.volume for b in chosen)
    volume_out, problems = 0, []
    for n, v in enumerate(out_volume, start=1):
        if not v.strip():
            continue
        try:
            volume_out += parse_m3(v, f"Output {n}")
        except FormError as e:
            problems.append(str(e))
    origin: list[int] = []
    for b in chosen:
        origin.extend(p for p in b.origin_plots if p not in origin)
    return render(
        request,
        "_balance.html",
        volume_in=volume_in,
        volume_out=volume_out,
        n_inputs=len(chosen),
        n_outputs=sum(1 for v in out_volume if v.strip()),
        problems=problems,
        origin=origin,
    )


@router.get("/transform/output-row")
def output_row(request: Request, me: DemoAccount = Depends(current_account)):
    return render(
        request, "_output_row.html", species="", volume="", species_options=OUTPUT_SPECIES
    )
