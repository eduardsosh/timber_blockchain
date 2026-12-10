"""Shared web helpers: templates, current user, navigation, flash messages, LedgerError texts.

UI conventions (ADR-0012, docs/ui.md):
- Plain HTML forms that POST and redirect (303) on success, with a flash message. On a rule
  violation the route re-renders the form with the error and the user's input (status 400).
- HTMX for in-place actions (offer / cancel / accept on the dashboard, live volume balance).
  An unhandled LedgerError in an HTMX request is shown in the `#flash` region.
- Volumes are entered and shown in m³; everything below the UI uses litres.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from fastapi import Request
from fastapi.templating import Jinja2Templates
from starlette.routing import NoMatchFound

from app import accounts
from app.accounts import DemoAccount
from app.ledger.base import LITRES_PER_M3, LedgerError, LedgerService, Role

templates = Jinja2Templates(directory=Path(__file__).parent / "templates")

# Navigation per role: (label, path).
_DASH = ("Dashboard", "/dashboard")
_TRACE = ("Trace", "/audit")
_DOCS = ("Documents", "/documents")
NAV: dict[Role, list[tuple[str, str]]] = {
    Role.FOREST_OWNER: [_DASH, ("My plots", "/plots"), _DOCS],
    Role.HARVESTER: [_DASH, ("Permits", "/permits"), ("Register truckload", "/mint"), _DOCS],
    Role.HAULIER: [_DASH, _TRACE, _DOCS],
    Role.SAWMILL: [_DASH, ("Transform", "/transform"), _TRACE, _DOCS],
    Role.EXPORTER: [_DASH, ("DDS", "/dds"), _TRACE, _DOCS],
    Role.AUDITOR: [("Audit", "/audit"), ("DDS", "/dds"), _DOCS],
}

# Human-readable messages for every LedgerError code in docs/contract-spec.md.
ERROR_MESSAGES: dict[str, str] = {
    # access control
    "AccessControlUnauthorizedAccount": "Your role is not allowed to do this.",
    # registry
    "AlreadyRegistered": "This account is already a registered participant.",
    "MissingGeolocation": "A plot needs a geolocation (GeoJSON polygon).",
    "UnknownPlot": "This plot does not exist.",
    "UnknownPermit": "This permit does not exist.",
    "NotHarvester": "Permits can only be issued to a registered harvester.",
    "EmptyPlotList": "Select at least one plot.",
    "LengthMismatch": "Each plot needs exactly one volume.",
    "DuplicatePlot": "A plot was listed twice.",
    "PlotAlreadyPermitted": "A plot already has a felling permit that is still valid.",
    "InvalidVolume": "Volumes must be greater than zero.",
    "PermitVolumeExceeded": "This exceeds the plot's remaining planned volume on the permit.",
    "OnlyBatchToken": "Only the batch token contract may use permit volume.",
    "BatchTokenAlreadySet": "The batch token contract is already linked.",
    # minting
    "NotPermitHolder": "This permit was issued to a different harvester.",
    "PermitInvalid": "The permit has expired.",
    "PlotNotInPermit": "A selected plot is not covered by this permit.",
    "PlotNotCompliant": "A plot has no passed deforestation check or permit.",
    # custody
    "UnknownBatch": "This batch does not exist.",
    "NotHolder": "You do not hold this batch.",
    "BatchRetired": "This batch was already processed (retired) and can no longer be used.",
    "SelfOffer": "You cannot offer a batch to yourself.",
    "UnknownParticipant": "The recipient is not a registered participant.",
    "NoOffer": "There is no pending offer for this batch.",
    "NotOfferRecipient": "This batch was not offered to you.",
    "DirectTransferDisabled": "Batches can only change hands by offer and accept.",
    # transform
    "EmptyInputs": "Select at least one input batch.",
    "EmptyOutputs": "Add at least one output batch.",
    "DuplicateInput": "An input batch was selected twice.",
    "VolumeNotConserved": "Output volume cannot exceed input volume.",
}


class NotLoggedIn(Exception):
    """Raised by `current_account`; main.py turns it into a redirect to /login."""


class Forbidden(Exception):
    """A page restricted to some roles was opened by another role (UI rule, not a contract rule;
    ADR-0013). main.py renders it as a 403 error page."""

    code = None


class FormError(Exception):
    """Invalid user input caught before calling the ledger (e.g. "abc" as a volume).
    Rendered like a LedgerError by `_error.html`, but has no contract error code."""

    code = None


def current_account(request: Request) -> DemoAccount:
    key = request.session.get("actor")
    if not key or key not in accounts.BY_KEY:
        raise NotLoggedIn
    return accounts.BY_KEY[key]


def get_ledger(request: Request) -> LedgerService:
    return request.app.state.ledger


def is_htmx(request: Request) -> bool:
    return request.headers.get("HX-Request") == "true"


# ---------------------------------------------------------------------- flash messages
def flash(request: Request, text: str, kind: str = "ok") -> None:
    """Queue a one-time message shown on the next rendered page (kind: ok | info)."""
    # Reassign (not .append): the session only saves changes made by item assignment.
    request.session["flash"] = [*request.session.get("flash", []), [kind, text]]


# ---------------------------------------------------------------------- formatting / parsing
def m3(litres: int) -> str:
    return f"{litres / LITRES_PER_M3:,.1f} m³"


def m3_exact(litres: int) -> str:
    """Up to litre precision, for inputs and balances (33.5 m³, 0.001 m³)."""
    text = f"{Decimal(litres) / LITRES_PER_M3:,.3f}".rstrip("0").rstrip(".")
    return f"{text} m³"


def parse_m3(text: str | None, field: str = "Volume") -> int:
    """'12.5' (m³, comma also accepted) -> 12500 litres. Raises FormError."""
    raw = (text or "").strip().replace(",", ".")
    if not raw:
        raise FormError(f"{field}: enter a volume in m³.")
    try:
        value = Decimal(raw)
    except InvalidOperation:
        raise FormError(f"{field}: “{text}” is not a number.") from None
    if not value.is_finite() or value <= 0:
        raise FormError(f"{field}: must be greater than 0 m³.")
    litres = value * LITRES_PER_M3
    if litres != litres.to_integral_value():
        raise FormError(f"{field}: at most 3 decimals (1 litre precision).")
    return int(litres)


def date(ts: int) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")


def short_hash(h: str | None) -> str:
    return f"{h[:10]}…" if h else ""


def error_message(code: str | None) -> str:
    return ERROR_MESSAGES.get(code, code) if code else ""


def error_detail(error: Exception) -> str:
    """Extra context for some errors, from LedgerError.details."""
    d: dict[str, Any] = getattr(error, "details", {}) or {}
    if "remaining" in d and "requested" in d:
        where = f"Plot #{d['plotId']}: " if "plotId" in d else ""
        return f"{where}requested {m3_exact(d['requested'])}, remaining {m3_exact(d['remaining'])}."
    if "inputVolume" in d and "outputVolume" in d:
        return f"Outputs {m3_exact(d['outputVolume'])}, inputs {m3_exact(d['inputVolume'])}."
    if "plotId" in d:
        return f"Plot #{d['plotId']}."
    if "tokenId" in d:
        return f"Batch #{d['tokenId']}."
    return ""


# ---------------------------------------------------------------------- participants
# Roles that physically hold timber and can be chosen as offer recipients (ADR-0012).
CUSTODY_ROLES = (Role.HARVESTER, Role.HAULIER, Role.SAWMILL, Role.EXPORTER)
# Suggested next holder in the supply chain, preselected in the offer form.
NEXT_ROLE: dict[Role, Role] = {
    Role.HARVESTER: Role.HAULIER,
    Role.HAULIER: Role.SAWMILL,
    Role.SAWMILL: Role.EXPORTER,
}


def offer_recipients(ledger: LedgerService, me: DemoAccount):
    """Registered participants a batch can be offered to (custody roles, not me)."""
    return [
        p
        for p in ledger.participants()
        if p.role in CUSTODY_ROLES and p.address.lower() != me.address.lower()
    ]


# ---------------------------------------------------------------------- rendering
def trace_url(request: Request, token_id: int) -> str | None:
    """Link to WP4's trace page if it exists (a route named "trace" with a `token_id` path
    parameter), else None. Lets WP3 pages link to it without depending on WP4's merge order."""
    try:
        return str(request.app.url_path_for("trace", token_id=str(token_id)))
    except NoMatchFound:
        return None


def render(request: Request, template: str, status_code: int = 200, **context):
    """Render a template with the common context (me, nav, flashes, helpers)."""
    key = request.session.get("actor")
    me = accounts.BY_KEY.get(key) if key else None
    ledger: LedgerService | None = getattr(request.app.state, "ledger", None)
    labels: dict[int, str] = {}

    def plot_label(plot_id: int) -> str:
        if plot_id not in labels:
            try:
                labels[plot_id] = ledger.get_plot(plot_id).label if ledger else f"#{plot_id}"
            except LedgerError:
                labels[plot_id] = f"#{plot_id}"
        return labels[plot_id]

    return templates.TemplateResponse(
        request,
        template,
        {
            "me": me,
            "nav": NAV.get(me.role, []) if me and me.role else [],
            "ledger_mode": request.app.state.settings.ledger,
            "flashes": request.session.pop("flash", []),
            "plot_label": plot_label,
            "trace_url": lambda token_id: trace_url(request, token_id),
            **context,
        },
        status_code=status_code,
    )


templates.env.filters["m3"] = m3
templates.env.filters["m3_exact"] = m3_exact
templates.env.filters["date"] = date
templates.env.filters["short_hash"] = short_hash
templates.env.globals["name_of"] = accounts.name_of
templates.env.globals["error_message"] = error_message
templates.env.globals["error_detail"] = error_detail
