"""Dashboard: incoming offers, batches I hold (with offer actions), my pending outgoing offers."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from app.accounts import DemoAccount
from app.ledger.base import LedgerService, Role
from app.web import NEXT_ROLE, current_account, get_ledger, offer_recipients, render

router = APIRouter()


def dashboard_context(ledger: LedgerService, me: DemoAccount) -> dict:
    held = ledger.batches_held_by(me.address)
    active = [b for b in held if b.active]
    recipients = offer_recipients(ledger, me)
    suggested = next((p.address for p in recipients if p.role == NEXT_ROLE.get(me.role)), None)
    context = {
        "incoming": ledger.offers_to(me.address),
        "held": [b for b in active if not b.pending_offer],
        "outgoing": [b for b in active if b.pending_offer],
        "retired": [b for b in held if not b.active],
        "ready": {b.id: ledger.is_eudr_ready(b.id) for b in active},
        "recipients": recipients,
        "suggested": suggested,
        "can_transform": me.role == Role.SAWMILL,
    }
    if me.role == Role.FOREST_OWNER:
        mine = me.address.lower()
        context["my_plots"] = [p for p in ledger.list_plots() if p.owner.lower() == mine]
    if me.role == Role.HARVESTER:
        mine = me.address.lower()
        context["my_permits"] = [p for p in ledger.list_permits() if p.harvester.lower() == mine]
        context["valid"] = {p.id: ledger.is_permit_valid(p.id) for p in context["my_permits"]}
    return context


@router.get("/dashboard")
def dashboard(
    request: Request,
    me: DemoAccount = Depends(current_account),
    ledger: LedgerService = Depends(get_ledger),
):
    return render(request, "dashboard.html", **dashboard_context(ledger, me))
