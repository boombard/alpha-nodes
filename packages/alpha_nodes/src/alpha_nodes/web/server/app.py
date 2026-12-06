"""Assembles the read-only server: generic and finance routers, error mapping, the static bundle.

See documentation/design/frontend.md, Server. The one module allowed to import both the generic
server modules and the finance router. Binding (host, port) is the caller's choice.
"""

from collections.abc import Callable
from datetime import datetime
from functools import cache
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from lensgraph.glossary import Glossary, GlossaryExport

from ...glossary import FINANCE_GLOSSARY_DIR
from ...registry import build_registry
from ..finance.routes import finance_router
from .access import StoreAccess, StoreBusy, UnknownId
from .generic import generic_router

BUNDLE = Path(__file__).resolve().parents[1] / "app" / "index.html"
"""The committed app bundle (`pnpm -C packages/alpha-nodes-ui bundle`), served at `/`."""
NOT_BUILT = "app bundle not built (run pnpm -C packages/alpha-nodes-ui bundle)"
RETRY_AFTER_S = "2"


def create_app(store_root: Path, *, clock: Callable[[], datetime] | None = None) -> FastAPI:
    """The server over the store at `store_root`; every route is a GET and nothing is written.

    Args:
        clock: current UTC time for the stalled check; tests pass a fake one.
    """
    access = StoreAccess(store_root, clock=clock) if clock else StoreAccess(store_root)

    @cache
    def current_glossary() -> GlossaryExport:
        return Glossary.load(FINANCE_GLOSSARY_DIR).export()

    app = FastAPI(title="alpha-nodes", docs_url=None, redoc_url=None, openapi_url=None)
    app.include_router(generic_router(access, current_glossary))
    app.include_router(finance_router(access, build_registry(), current_glossary))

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
