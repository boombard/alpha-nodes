"""Guards on the test suite itself (root `conftest.py`): the quick-run duration budget and the LLM block.

Each test runs a tiny inner pytest session with `pytester`, loading a copy of the root conftest.
"""

from pathlib import Path

import pytest

ROOT_CONFTEST = Path(__file__).parents[3] / "conftest.py"

SLEEPY = """
import time
import pytest

def test_sleepy():
    time.sleep(0.3)
"""

FAKE_WORKER = """
def pytest_configure(config):
    config.workerinput = {}  # what an xdist worker looks like to the guard
"""


@pytest.fixture
def inner(pytester: pytest.Pytester) -> pytest.Pytester:
    """A pytester project with the root conftest installed and a 0.1s budget."""
    pytester.makeconftest(ROOT_CONFTEST.read_text())
    pytester.makeini("[pytest]\nquick_test_budget = 0.1\nmarkers =\n    e2e: e2e\n    slow_ok: slow_ok\n")
    return pytester


def test_quick_test_over_budget_fails(inner: pytest.Pytester):
    inner.makepyfile(SLEEPY)
    result = inner.runpytest()
    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(["*over the 0.1s quick-run budget*"])


def test_over_budget_only_warns_under_xdist(inner: pytest.Pytester):
    inner.makeconftest(ROOT_CONFTEST.read_text() + FAKE_WORKER)
    inner.makepyfile(SLEEPY)
    result = inner.runpytest()
    result.assert_outcomes(passed=1, warnings=1)


def test_strict_durations_fails_under_xdist(inner: pytest.Pytester):
    inner.makeconftest(ROOT_CONFTEST.read_text() + FAKE_WORKER)
    inner.makepyfile(SLEEPY)
    result = inner.runpytest("--strict-durations")
    result.assert_outcomes(failed=1)


def test_slow_ok_marker_exempts(inner: pytest.Pytester):
    inner.makepyfile(SLEEPY.replace("def test_sleepy", '@pytest.mark.slow_ok(reason="sleeps on purpose")\ndef test_sleepy'))
    result = inner.runpytest()
    result.assert_outcomes(passed=1)


def test_slow_ok_needs_a_reason(inner: pytest.Pytester):
    inner.makepyfile(SLEEPY.replace("def test_sleepy", "@pytest.mark.slow_ok\ndef test_sleepy"))
    result = inner.runpytest()
    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(["*slow_ok needs a reason*"])


def test_e2e_tests_not_budgeted(inner: pytest.Pytester):
    inner.makepyfile(SLEEPY.replace("def test_sleepy", "@pytest.mark.e2e\ndef test_sleepy"))
    result = inner.runpytest("-m", "")
    result.assert_outcomes(passed=1)


def test_model_requests_forbidden_everywhere(inner: pytest.Pytester):
    inner.makepyfile(
        """
        from pydantic_ai import Agent
        from pydantic_ai.models.openai import OpenAIChatModel
        from pydantic_ai.providers.openai import OpenAIProvider

        def test_real_model_is_blocked():
            model = OpenAIChatModel("gpt-x", provider=OpenAIProvider(api_key="not-a-key"))
            try:
                Agent(model).run_sync("hi")
            except RuntimeError as exc:
                assert "not allowed" in str(exc)
            else:
                raise AssertionError("a real model request went through")
        """
    )
    result = inner.runpytest()
    result.assert_outcomes(passed=1)


PG_SETUP = """
import time
import pytest

@pytest.fixture(scope="session")
def pg_server():
    time.sleep(0.4)

@pytest.fixture(scope="session")
def pg_template(pg_server):
    time.sleep(0.4)

@pytest.fixture(scope="session")
def other_slow():
    time.sleep(0.4)

def test_uses_pg(pg_template):
    pass

def test_uses_other_slow(other_slow):
    pass
"""


def test_pg_server_and_template_setup_is_not_charged_to_a_test(inner: pytest.Pytester):
    inner.makepyfile(PG_SETUP)
    result = inner.runpytest()
    # the pg fixtures' 0.8s setup is exempt, but an ordinary slow session fixture still trips the guard
    result.assert_outcomes(passed=1, failed=1)
    result.stdout.fnmatch_lines(["*test_uses_other_slow*over the 0.1s quick-run budget*"])
