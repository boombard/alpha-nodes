"""The generic/finance import boundary inside `alpha_nodes.web` (frontend.md, Where things live)."""

import ast
from pathlib import Path

import alpha_nodes.web as web_pkg

WEB_ROOT = Path(web_pkg.__file__).parent
GENERIC = [
    *WEB_ROOT.glob("*.py"),
    *(WEB_ROOT / "views").rglob("*.py"),
    *(WEB_ROOT / "events").rglob("*.py"),
    *(p for p in (WEB_ROOT / "server").rglob("*.py") if p.name != "app.py"),  # app.py assembles both
]


def _imported_modules(path: Path) -> set[str]:
    """Absolute dotted names of every module imported by `path` (relative ones resolved)."""
    rel = path.relative_to(WEB_ROOT.parent.parent)  # alpha_nodes/web/...
    package = list(rel.with_suffix("").parts[:-1]) if path.name != "__init__.py" else list(rel.parts[:-1])
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = package[: len(package) - node.level + 1] if node.level else []
            module = ".".join([*base, *([node.module] if node.module else [])])
            found.add(module)
            found.update(f"{module}.{alias.name}" for alias in node.names)
    return found


def test_generic_web_modules_import_no_finance() -> None:
    assert len(GENERIC) >= 11
    offenders = []
    for path in GENERIC:
        for module in _imported_modules(path):
            if module.split(".")[0] != "alpha_nodes":
                continue
            outside_web = not module.startswith("alpha_nodes.web") and module != "alpha_nodes"
            if outside_web or module.startswith("alpha_nodes.web.finance"):
                offenders.append((path.name, module))
    assert offenders == []


def test_backtests_view_imports_only_backtest_models_and_storage() -> None:
    """The Backtests view reads stored reports: no `cvxpy`, lab or loop through `alpha_nodes.backtest`."""
    imported = _imported_modules(WEB_ROOT / "finance" / "backtests.py")
    backtest = {m for m in imported if m.startswith("alpha_nodes.backtest")}
    submodules = ("alpha_nodes.backtest.models", "alpha_nodes.backtest.storage")
    # `from alpha_nodes.backtest.models import X` also lists `alpha_nodes.backtest.models.X`; the bare package is fine
    allowed = lambda m: m == "alpha_nodes.backtest" or any(m == s or m.startswith(f"{s}.") for s in submodules)
    offenders = {m for m in backtest if not allowed(m)}
    assert offenders == set()
