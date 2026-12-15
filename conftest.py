"""Suite-wide pytest guards for both packages (see doc-1 "Global Constraints", Tests bullet).

* LLM guard: no test may reach a real model; only `FunctionModel`/`TestModel` instances answer.
* Duration guard: a quick-run (non-`e2e`) test whose setup + call exceeds `quick_test_budget`
  seconds fails, unless it carries `@pytest.mark.slow_ok(reason="...")`. Under pytest-xdist the
  timings are inflated by contention, so the guard only warns there, unless `--strict-durations`.
  Setup of a module- or session-scoped fixture counts toward the first test that uses it, so
  expensive shared fixtures belong in e2e modules, or that first test needs `slow_ok`.
  The exception is the Postgres server and template (`pg_server`, `pg_template`): their setup time
  is not charged to any test (see `EXEMPT_SETUP_FIXTURES`).
"""

import os
import time
from collections.abc import Iterator

import pydantic_ai.models
import pytest
from alpha_nodes.db import FINANCE_MIGRATIONS
from lensgraph.db.migrate import INDEX_MIGRATIONS, SOURCES_MIGRATIONS, MigrationSet

# pytester: the guard tests in test_suite_guards.py run inner sessions.
# pg_fixtures: the Postgres test server and per-test databases (packages/lensgraph/tests/pg_fixtures.py).
pytest_plugins = ["pytester", "pg_fixtures"]

DEFAULT_BUDGET_SECONDS = 2.0
EXEMPT_SETUP_FIXTURES = frozenset({"pg_server", "pg_template"})
"""Session fixtures whose setup (starting Postgres, migrating the template) the duration guard ignores."""
_SETUP_KEY = pytest.StashKey[float]()
_EXEMPT_KEY = pytest.StashKey[float]()


def pytest_addoption(parser: pytest.Parser) -> None:
    """Register the duration budget ini option and the `--strict-durations` switch."""
    parser.addini(
        "quick_test_budget",
        "Seconds (setup + call) a non-e2e test may take before the duration guard trips.",
        default=str(DEFAULT_BUDGET_SECONDS),
    )
    parser.addoption(
        "--strict-durations",
        action="store_true",
        help="Fail over-budget quick-run tests even under xdist (default there: warn only).",
    )


@pytest.fixture(scope="session")
def pg_migration_sets() -> list[MigrationSet]:
    """The template database's migration sets: the core two plus the finance set (`alpha_nodes.db`)."""
    return [INDEX_MIGRATIONS, SOURCES_MIGRATIONS, FINANCE_MIGRATIONS]


@pytest.fixture(autouse=True, scope="session")
def _forbid_real_model_requests() -> Iterator[None]:
    """Block real pydantic-ai model requests for every test in the session."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(pydantic_ai.models, "ALLOW_MODEL_REQUESTS", False)
        yield


@pytest.fixture(autouse=True)
def _restore_environ() -> Iterator[None]:
    """Undo whatever a test wrote to `os.environ`, so later tests in the worker start clean.

    The CLI groups call `load_env()`, which loads the cwd's `.env.local` straight into `os.environ`
    (`LENSGRAPH_INDEX_DB` and friends in a worktree); without this, the next tests in the worker inherit it.
    """
    snapshot = dict(os.environ)
    yield
    os.environ.clear()
    os.environ.update(snapshot)


@pytest.hookimpl(hookwrapper=True)
def pytest_fixture_setup(fixturedef: pytest.FixtureDef[object], request: pytest.FixtureRequest):
    """Time the exempt fixtures' setup so `pytest_runtest_makereport` can subtract it."""
    if fixturedef.argname not in EXEMPT_SETUP_FIXTURES:
        yield
        return
    start = time.perf_counter()
    yield
    stash = request.config.stash
    stash[_EXEMPT_KEY] = stash.get(_EXEMPT_KEY, 0.0) + time.perf_counter() - start


def _is_exempt(item: pytest.Item) -> bool:
    return item.get_closest_marker("e2e") is not None or item.get_closest_marker("slow_ok") is not None


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[None]):
    """Apply the duration guard to the `call` report using the setup time stored earlier."""
    outcome = yield
    report: pytest.TestReport = outcome.get_result()
    if report.when == "setup":
        exempt = item.config.stash.get(_EXEMPT_KEY, 0.0)
        item.config.stash[_EXEMPT_KEY] = 0.0
        item.stash[_SETUP_KEY] = max(report.duration - exempt, 0.0)
        return
    if report.when != "call":
        return
    marker = item.get_closest_marker("slow_ok")
    if marker is not None and not marker.kwargs.get("reason"):
        report.outcome = "failed"
        report.longrepr = "slow_ok needs a reason: @pytest.mark.slow_ok(reason='...')"
        return
    if not report.passed or _is_exempt(item):
        return
    budget = float(item.config.getini("quick_test_budget"))
    total = item.stash.get(_SETUP_KEY, 0.0) + report.duration
    if total <= budget:
        return
    message = (
        f"{item.nodeid} took {total:.2f}s (setup + call), over the {budget:g}s quick-run budget. "
        "Share its expensive state in a module/session fixture, mark the module e2e, or add "
        '@pytest.mark.slow_ok(reason="...").'
    )
    under_xdist = hasattr(item.config, "workerinput")
    if under_xdist and not item.config.getoption("--strict-durations"):
        item.warn(pytest.PytestWarning(message))
    else:
        report.outcome = "failed"
        report.longrepr = message
