"""FastAPI application. Run: `python dev.py` (or `uvicorn app.main:app --reload` in backend/)."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.config import get_settings
from app.ledger import LedgerError, create_ledger
from app.routes import auth, dashboard
from app.web import NotLoggedIn, render


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = app.state.settings
    app.state.ledger = create_ledger(settings)
    if settings.ledger == "fake" and settings.seed:
        from app.dev_seed import seed

        seed(app.state.ledger)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="TimberTrace", lifespan=lifespan)
    app.state.settings = settings
    app.add_middleware(SessionMiddleware, secret_key=settings.session_secret)
    app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")

    app.include_router(auth.router)
    app.include_router(dashboard.router)
    # WP3 / WP4: include your routers here.

    @app.exception_handler(NotLoggedIn)
    async def _not_logged_in(request: Request, exc: NotLoggedIn):
        return RedirectResponse("/login", status_code=303)

    @app.exception_handler(LedgerError)
    async def _ledger_error(request: Request, exc: LedgerError):
        # HTMX requests get just the error fragment; normal requests a full page.
        template = "_error.html" if request.headers.get("HX-Request") else "error.html"
        return render(request, template, status_code=400, error=exc)

    return app


app = create_app()
