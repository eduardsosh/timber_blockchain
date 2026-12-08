"""Shared web helpers: templates, current user, navigation, LedgerError handling."""

from __future__ import annotations

from pathlib import Path

from fastapi import Request
from fastapi.templating import Jinja2Templates

from app import accounts
from app.accounts import DemoAccount
from app.ledger.base import LITRES_PER_M3, LedgerService, Role

templates = Jinja2Templates(directory=Path(__file__).parent / "templates")

# Navigation per role: (label, path). WP3/WP4 add their pages here.
NAV: dict[Role, list[tuple[str, str]]] = {
    Role.FOREST_OWNER: [("Dashboard", "/dashboard")],
    Role.HARVESTER: [("Dashboard", "/dashboard")],
    Role.HAULIER: [("Dashboard", "/dashboard")],
    Role.SAWMILL: [("Dashboard", "/dashboard")],
    Role.EXPORTER: [("Dashboard", "/dashboard")],
    Role.AUDITOR: [("Dashboard", "/dashboard")],
}

# Human-readable messages for LedgerError codes (WP3 extends).
ERROR_MESSAGES: dict[str, str] = {
    "AccessControlUnauthorizedAccount": "Your role is not allowed to do this.",
    "VolumeNotConserved": "Output volume cannot exceed input volume.",
    "PermitVolumeExceeded": "This exceeds the volume remaining on the permit.",
    "PlotNotCompliant": "A plot has no passed deforestation check or permit.",
    "NotOfferRecipient": "This batch was not offered to you.",
}


class NotLoggedIn(Exception):
    """Raised by `current_account`; main.py turns it into a redirect to /login."""


def current_account(request: Request) -> DemoAccount:
    key = request.session.get("actor")
    if not key or key not in accounts.BY_KEY:
        raise NotLoggedIn
    return accounts.BY_KEY[key]


def get_ledger(request: Request) -> LedgerService:
    return request.app.state.ledger


def m3(litres: int) -> str:
    return f"{litres / LITRES_PER_M3:,.1f} m³"


def error_message(code: str) -> str:
    return ERROR_MESSAGES.get(code, code)


def render(request: Request, template: str, status_code: int = 200, **context):
    """Render a template with the common context (me, nav, helpers)."""
    key = request.session.get("actor")
    me = accounts.BY_KEY.get(key) if key else None
    return templates.TemplateResponse(
        request,
        template,
        {
            "me": me,
            "nav": NAV.get(me.role, []) if me and me.role else [],
            "ledger_mode": request.app.state.settings.ledger,
            **context,
        },
        status_code=status_code,
    )


templates.env.filters["m3"] = m3
templates.env.globals["name_of"] = accounts.name_of
templates.env.globals["error_message"] = error_message
