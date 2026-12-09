"""WP4 pages: provenance trace, DDS, documents, auditor view, oracle actions."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import RedirectResponse, Response

from app.accounts import DemoAccount
from app.documents import DocumentStore, get_documents, normalize_hash, on_chain_hashes
from app.hashing import sha256_hex
from app.ledger.base import LedgerError, LedgerService, Role
from app.services.dds import compile_dds
from app.services.trace import trace_batch
from app.web import current_account, get_ledger, render

router = APIRouter()

DDS_ROLES = (Role.EXPORTER, Role.AUDITOR)


def _require(me: DemoAccount, *roles: Role) -> None:
    if me.role not in roles:
        raise LedgerError("AccessControlUnauthorizedAccount", f"{me.name} may not do this")


# ------------------------------------------------------------------ trace
@router.get("/trace")
def trace_search(batch: int | None = None, me: DemoAccount = Depends(current_account)):
    if batch is None:
        return RedirectResponse("/audit", 303)
    return RedirectResponse(f"/trace/{batch}", 303)


@router.get("/trace/{token_id}", name="trace")
def trace_page(
    token_id: int,
    request: Request,
    me: DemoAccount = Depends(current_account),
    ledger: LedgerService = Depends(get_ledger),
    docs: DocumentStore = Depends(get_documents),
):
    trace = trace_batch(ledger, docs, token_id)
    return render(request, "trace.html", trace=trace, can_dds=me.role in DDS_ROLES)


# ------------------------------------------------------------------ DDS
@router.get("/dds")
def dds_index(
    request: Request,
    me: DemoAccount = Depends(current_account),
    ledger: LedgerService = Depends(get_ledger),
):
    _require(me, *DDS_ROLES)
    batches = (
        ledger.batches_held_by(me.address) if me.role == Role.EXPORTER else ledger.list_batches()
    )
    return render(
        request, "dds_index.html", batches=batches,
        ready={b.id: ledger.is_eudr_ready(b.id) for b in batches},
    )  # fmt: skip


@router.get("/dds/{batch_id}.json")
def dds_json(
    batch_id: int,
    customer: str | None = None,
    me: DemoAccount = Depends(current_account),
    ledger: LedgerService = Depends(get_ledger),
    docs: DocumentStore = Depends(get_documents),
):
    _require(me, *DDS_ROLES)
    import json

    body = json.dumps(compile_dds(ledger, docs, batch_id, customer), indent=2, ensure_ascii=False)
    return Response(
        body, media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="dds-batch-{batch_id}.json"'},
    )  # fmt: skip


@router.get("/dds/{batch_id}")
def dds_page(
    batch_id: int,
    request: Request,
    customer: str | None = None,
    me: DemoAccount = Depends(current_account),
    ledger: LedgerService = Depends(get_ledger),
    docs: DocumentStore = Depends(get_documents),
):
    _require(me, *DDS_ROLES)
    return render(
        request,
        "dds.html",
        dds=compile_dds(ledger, docs, batch_id, customer),
        customer=customer or "",
    )


# ------------------------------------------------------------------ auditor (read-only)
@router.get("/audit")
def audit(
    request: Request,
    me: DemoAccount = Depends(current_account),
    ledger: LedgerService = Depends(get_ledger),
):
    batches = ledger.list_batches()
    return render(
        request, "audit.html", batches=batches,
        ready={b.id: ledger.is_eudr_ready(b.id) for b in batches}, can_dds=me.role in DDS_ROLES,
    )  # fmt: skip


# ------------------------------------------------------------------ documents
@router.get("/documents")
def documents_page(
    request: Request,
    me: DemoAccount = Depends(current_account),
    ledger: LedgerService = Depends(get_ledger),
    docs: DocumentStore = Depends(get_documents),
):
    refs = on_chain_hashes(ledger)
    rows = [
        {"hash": h, "uses": uses, "status": docs.status(h), "name": docs.name(h)}
        for h, uses in refs.items()
    ]
    return render(request, "documents.html", rows=rows)


@router.post("/documents")
async def upload_document(
    file: UploadFile = File(...),
    me: DemoAccount = Depends(current_account),
    docs: DocumentStore = Depends(get_documents),
):
    h = docs.put(await file.read(), file.filename or "upload")
    return RedirectResponse(f"/documents/verify?hash={h}", 303)


@router.get("/documents/verify")
def verify_page(
    request: Request,
    hash: str | None = None,
    me: DemoAccount = Depends(current_account),
    ledger: LedgerService = Depends(get_ledger),
    docs: DocumentStore = Depends(get_documents),
):
    return render(request, "verify.html", result=_verify(hash, ledger, docs) if hash else None)


@router.post("/documents/verify")
async def verify_upload(
    request: Request,
    file: UploadFile = File(...),
    me: DemoAccount = Depends(current_account),
    ledger: LedgerService = Depends(get_ledger),
    docs: DocumentStore = Depends(get_documents),
):
    """Hash an uploaded file (nothing is stored) and look the hash up on-chain."""
    data = await file.read()
    result = _verify(sha256_hex(data), ledger, docs)
    result["filename"] = file.filename
    return render(request, "verify.html", result=result)


def _verify(h: str, ledger: LedgerService, docs: DocumentStore) -> dict:
    try:
        h = normalize_hash(h)
    except ValueError as e:
        return {"hash": h, "error": str(e), "uses": [], "status": "missing"}
    return {
        "hash": h,
        "error": None,
        "uses": on_chain_hashes(ledger).get(h, []),
        "status": docs.status(h),
    }


@router.get("/documents/{doc_hash}")
def download(
    doc_hash: str,
    me: DemoAccount = Depends(current_account),
    docs: DocumentStore = Depends(get_documents),
):
    try:
        data = docs.get(normalize_hash(doc_hash))
    except ValueError:
        data = None
    if data is None:
        raise HTTPException(
            404, "document not stored here, or its content no longer matches the hash"
        )
    return Response(
        data, media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{docs.name(doc_hash)}"'},
    )  # fmt: skip
