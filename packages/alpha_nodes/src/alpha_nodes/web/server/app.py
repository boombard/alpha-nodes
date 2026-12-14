"""Assembles the server (read-only but for the two holdings actions and the account update): generic and finance routers, error mapping, the static bundle.

See documentation/design/frontend.md, Server. The one module allowed to import both the generic
server modules and the finance router. Binding (host, port) is the caller's choice.
"""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from functools import cache
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from lensgraph.glossary import Glossary, GlossaryExport
from lensgraph.store.location import StoreLocation

from ...glossary import FINANCE_GLOSSARY_DIR
from ...registry import build_registry
from ..finance.portfolio import PortfolioAccess
from ..finance.routes import finance_router
from .access import StoreAccess, UnknownId
from .generic import generic_router

BUNDLE = Path(__file__).resolve().parents[1] / "app" / "index.html"
"""The committed app bundle (`pnpm -C packages/alpha-nodes-ui bundle`), served at `/`."""
NOT_BUILT = "app bundle not built (run pnpm -C packages/alpha-nodes-ui bundle)"


def _utc_now() -> datetime:
    return datetime.now(UTC)


def create_app(location: StoreLocation, *, clock: Callable[[], datetime] | None = None) -> FastAPI:
    """The server over `location`; every route is a GET except the two holdings actions and the account PUT.

    Everything the write actions need is in the store: the campaign's config in the run index, the portfolio,
    accounts and holdings in the finance tables.

    Args:
        clock: current UTC time for the stalled check, the draft expiry and the ticket's trading day; tests pass a fake one.
    """
    now = clock or _utc_now
    access = StoreAccess(location, clock=now)
    portfolios = PortfolioAccess(location)

    @cache
    def current_glossary() -> GlossaryExport:
        return Glossary.load(FINANCE_GLOSSARY_DIR).export()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        access.close()  # the pooled run-index connections
        portfolios.close()

    app = FastAPI(title="alpha-nodes", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.include_router(generic_router(access, current_glossary, portfolios.notice_count))
    app.include_router(finance_router(access, build_registry(), current_glossary, portfolios, clock=now))

    @app.exception_handler(UnknownId)
    def not_found(_: Request, exc: UnknownId) -> JSONResponse:
        return JSONResponse({"detail": f"not found: {exc.args[0]}"}, status_code=404)

    @app.get("/", include_in_schema=False)
    def index() -> Response:
        if not BUNDLE.exists():
            return JSONResponse({"detail": NOT_BUILT}, status_code=503)
        return HTMLResponse(BUNDLE.read_text(encoding="utf-8"))

    return app
