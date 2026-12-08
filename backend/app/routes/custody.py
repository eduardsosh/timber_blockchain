"""Two-step custody transfer: holder offers, recipient accepts, holder may cancel.

HTMX requests get the refreshed dashboard body (plus the flash region out-of-band); plain form
posts are redirected to the dashboard with a flash message. A LedgerError (e.g. NotHolder,
NotOfferRecipient) is rendered by the handler in main.py.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse

from app.accounts import DemoAccount, name_of
from app.ledger.base import LedgerService
from app.routes.dashboard import dashboard_context
from app.web import current_account, flash, get_ledger, is_htmx, render

router = APIRouter()


def _done(request: Request, ledger: LedgerService, me: DemoAccount, message: str):
    flash(request, message)
    if is_htmx(request):
        return render(
            request, "_dashboard_body.html", oob_flash=True, **dashboard_context(ledger, me)
        )
    return RedirectResponse("/dashboard", status_code=303)


@router.post("/batches/{token_id}/offer")
def offer(
    request: Request,
    token_id: int,
    to: str = Form(...),
    me: DemoAccount = Depends(current_account),
    ledger: LedgerService = Depends(get_ledger),
):
    ledger.offer(me.key, token_id, to)
    return _done(
        request,
        ledger,
        me,
        f"Batch #{token_id} offered to {name_of(to)}. Custody moves when they accept.",
    )


@router.post("/batches/{token_id}/cancel")
def cancel(
    request: Request,
    token_id: int,
    me: DemoAccount = Depends(current_account),
    ledger: LedgerService = Depends(get_ledger),
):
    ledger.cancel_offer(me.key, token_id)
    return _done(request, ledger, me, f"Offer for batch #{token_id} cancelled.")


@router.post("/batches/{token_id}/accept")
def accept(
    request: Request,
    token_id: int,
    me: DemoAccount = Depends(current_account),
    ledger: LedgerService = Depends(get_ledger),
):
    sender = ledger.get_batch(token_id).holder
    ledger.accept(me.key, token_id)
    return _done(request, ledger, me, f"You now hold batch #{token_id} (from {name_of(sender)}).")
