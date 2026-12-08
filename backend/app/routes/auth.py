"""'Who am I' login (custodial demo keys, ADR-0004). No passwords by design."""

from __future__ import annotations

from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse

from app import accounts
from app.web import render

router = APIRouter()


@router.get("/")
def index(request: Request):
    return RedirectResponse("/dashboard" if request.session.get("actor") else "/login", 303)


@router.get("/login")
def login_page(request: Request):
    choices = [a for a in accounts.ACCOUNTS if a.can_log_in]
    return render(request, "login.html", choices=choices)


@router.post("/login")
def login(request: Request, actor: str = Form(...)):
    acc = accounts.BY_KEY.get(actor)
    if acc is None or not acc.can_log_in:
        return RedirectResponse("/login", 303)
    request.session["actor"] = acc.key
    return RedirectResponse("/dashboard", 303)


@router.post("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", 303)
