"""Assembles the server (read-only but for the two holdings actions): generic and finance routers, error mapping, the static bundle.

See documentation/design/frontend.md, Server. The one module allowed to import both the generic
server modules and the finance router. Binding (host, port) is the caller's choice.
"""

from collections.abc import Callable
from datetime import UTC, datetime
from functools import cache
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from lensgraph.glossary import Glossary, GlossaryExport
from lensgraph.store.location import StoreLocation

from ...glossary import FINANCE_GLOSSARY_DIR
from ...registry import build_registry
from ..finance.routes import finance_router
from .access import StoreAccess, StoreBusy, UnknownId
from .generic import generic_router

BUNDLE = Path(__file__).resolve().parents[1] / "app" / "index.html"
"""The committed app bundle (`pnpm -C packages/alpha-nodes-ui bundle`), served at `/`."""
NOT_BUILT = "app bundle not built (run pnpm -C packages/alpha-nodes-ui bundle)"
RETRY_AFTER_S = "2"


def _utc_now() -> datetime:
    return datetime.now(UTC)


def create_app(store: StoreLocation, *, clock: Callable[[], datetime] | None = None, config: Path | None = None) -> FastAPI:
    """The server over `store`; every route is a GET except the two holdings actions.

    Args:
        clock: current UTC time for the stalled check, the draft expiry and the ticket's trading day; tests pass a fake one.
        config: the campaign YAML (`alpha-nodes serve --config`) the holdings actions read the `portfolio:` block
            and sources from; without it they answer 400 and the server writes nothing.
    """
    now = clock or _utc_now
    access = StoreAccess(store, clock=now)

    @cache
    def current_glossary() -> GlossaryExport:
        return Glossary.load(FINANCE_GLOSSARY_DIR).export()

    app = FastAPI(title="alpha-nodes", docs_url=None, redoc_url=None, openapi_url=None)
    app.include_router(generic_router(access, current_glossary))
    app.include_router(finance_router(access, build_registry(), current_glossary, config=config, clock=now))

    @app.exception_handler(UnknownId)
    def not_found(_: Request, exc: UnknownId) -> JSONResponse:
        return JSONResponse({"detail": f"not found: {exc.args[0]}"}, status_code=404)

    @app.exception_handler(StoreBusy)
    def busy(_: Request, __: StoreBusy) -> JSONResponse:
        return JSONResponse({"detail": "store busy"}, status_code=503, headers={"Retry-After": RETRY_AFTER_S})

    @app.get("/", include_in_schema=False)
    def index() -> Response:
        if not BUNDLE.exists():
            return JSONResponse({"detail": NOT_BUILT}, status_code=503)
        return HTMLResponse(BUNDLE.read_text(encoding="utf-8"))

    return app
