"""Dashboard: the batches I hold and the offers waiting for me. Example page for WP3/WP4."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from app.accounts import DemoAccount
from app.ledger.base import LedgerService
from app.web import current_account, get_ledger, render

router = APIRouter()


@router.get("/dashboard")
def dashboard(
    request: Request,
    me: DemoAccount = Depends(current_account),
    ledger: LedgerService = Depends(get_ledger),
):
    held = ledger.batches_held_by(me.address)
    return render(
        request,
        "dashboard.html",
        held=held,
        ready={b.id: ledger.is_eudr_ready(b.id) for b in held},
        incoming=ledger.offers_to(me.address),
    )
