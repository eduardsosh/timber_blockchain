"""FastAPI application. Run: `python dev.py` (or `uvicorn app.main:app --reload` in backend/)."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.config import get_settings
from app.documents import default_store
from app.ledger import LedgerError, create_ledger
from app.routes import auth, custody, dashboard, evidence, harvest, plots, transform
from app.web import Forbidden, NotLoggedIn, render


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = app.state.settings
    app.state.ledger = create_ledger(settings)
    app.state.documents = default_store(settings)
    if settings.ledger == "fake" and settings.seed:
        if settings.seed_full:
            from app.demo_scenario import run
        else:
            from app.dev_seed import seed as run

        run(app.state.ledger, app.state.documents)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="TimberTrace", lifespan=lifespan)
    app.state.settings = settings
    app.add_middleware(SessionMiddleware, secret_key=settings.session_secret)
    app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")

    app.include_router(auth.router)
    app.include_router(dashboard.router)
    # WP3
    app.include_router(custody.router)
    app.include_router(plots.router)
    app.include_router(harvest.router)
    app.include_router(transform.router)
    # WP4: trace, DDS, documents, auditor view
    app.include_router(evidence.router)

    @app.exception_handler(NotLoggedIn)
    async def _not_logged_in(request: Request, exc: NotLoggedIn):
        return RedirectResponse("/login", status_code=303)

    @app.exception_handler(Forbidden)
    async def _forbidden(request: Request, exc: Forbidden):
        return render(request, "error.html", status_code=403, error=exc)

    @app.exception_handler(LedgerError)
    async def _ledger_error(request: Request, exc: LedgerError):
        # HTMX requests get just the error fragment, shown in the page's #flash region
        # (base.html lets HTMX swap 4xx responses); normal requests get a full error page.
        if request.headers.get("HX-Request"):
            response = render(request, "_error.html", status_code=400, error=exc)
            response.headers["HX-Retarget"] = "#flash"
            response.headers["HX-Reswap"] = "innerHTML"
            return response
        return render(request, "error.html", status_code=400, error=exc)

    return app


app = create_app()
