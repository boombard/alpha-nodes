"""Import boundaries: the lens path and the CLI never import the evaluation lab, the web app and lenses never import cvxpy; of the backtest the lens path imports nothing and the web app only `backtest.models` and `backtest.storage` (documentation/design/overview.md, D20).

Each check starts a fresh interpreter, so the module is `e2e`.
"""

import subprocess
import sys
import textwrap

import pytest

pytestmark = pytest.mark.e2e

LENS_PATH = ["alpha_nodes.registry", "alpha_nodes.campaigns", "alpha_nodes.lenses",
             "alpha_nodes.nodes", "alpha_nodes.web"]  # fmt: skip


def test_lens_path_never_imports_evaluation() -> None:
    code = textwrap.dedent(f"""
        import importlib, pkgutil, sys
        for name in {LENS_PATH!r}:
            mod = importlib.import_module(name)
            if hasattr(mod, "__path__"):
                for info in pkgutil.walk_packages(mod.__path__, name + "."):
                    importlib.import_module(info.name)
        bad = sorted(m for m in sys.modules if m.startswith("alpha_nodes.evaluation"))
        assert not bad, bad
    """)
    result = subprocess.run(
        [sys.executable, "-c", code], check=False, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr


def test_cli_import_does_not_load_evaluation() -> None:
    code = "import sys, alpha_nodes.cli; sys.exit('alpha_nodes.evaluation' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


def test_cvxpy_not_imported_by_web_or_lenses():
    code = (
        "import sys, alpha_nodes.web, alpha_nodes.lenses, alpha_nodes.portfolio, "
        "alpha_nodes.portfolio.optimise\n"
        "sys.exit(1 if 'cvxpy' in sys.modules else 0)"
    )
    done = subprocess.run([sys.executable, "-c", code], check=False, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


def _backtest_modules_loaded(roots: list[str]) -> subprocess.CompletedProcess[str]:
    """Import every module under `roots`, then print the loaded `alpha_nodes.backtest*` modules, one `BT:<name>` line each."""
    code = textwrap.dedent(f"""
        import importlib, pkgutil, sys
        for name in {roots!r}:
            mod = importlib.import_module(name)
            if hasattr(mod, "__path__"):
                for info in pkgutil.walk_packages(mod.__path__, name + "."):
                    importlib.import_module(info.name)
        print("\\n".join("BT:" + m for m in sorted(sys.modules) if m.startswith("alpha_nodes.backtest")))
    """)
    return subprocess.run([sys.executable, "-c", code], check=False, capture_output=True, text=True)


def _loaded(result: subprocess.CompletedProcess[str]) -> set[str]:
    return {line[3:] for line in result.stdout.splitlines() if line.startswith("BT:")}


def test_lens_path_never_imports_backtest() -> None:
    """Registry, campaigns, lenses and nodes load no `alpha_nodes.backtest` module at all."""
    result = _backtest_modules_loaded([m for m in LENS_PATH if m != "alpha_nodes.web"])
    assert result.returncode == 0, result.stderr
    assert _loaded(result) == set()


def test_web_imports_only_backtest_models_and_storage() -> None:
    """The web app may load `backtest.models` and `backtest.storage`, never the loop, the panel or cvxpy."""
    result = _backtest_modules_loaded(["alpha_nodes.web"])
    assert result.returncode == 0, result.stderr
    allowed = {
        "alpha_nodes.backtest",
        "alpha_nodes.backtest.models",
        "alpha_nodes.backtest.storage",
    }
    assert _loaded(result) <= allowed


def test_cli_import_loads_only_backtest_models_and_storage() -> None:
    """The web app (loaded by the CLI) may read stored reports, never run them: no loop, panel, `evaluation` or `cvxpy`."""
    code = (
        "import sys, alpha_nodes.cli\n"
        "allowed = {'alpha_nodes.backtest', 'alpha_nodes.backtest.models', 'alpha_nodes.backtest.storage'}\n"
        "bad = [m for m in sys.modules if (m.startswith('alpha_nodes.backtest') and m not in allowed)\n"
        "       or m == 'cvxpy' or m.split('.')[:2] == ['alpha_nodes', 'evaluation']]\n"
        "print(bad)\n"
        "sys.exit(bool(bad))"
    )
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0
