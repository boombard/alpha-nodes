"""`lensgraph` is a generic engine: it ships no viewer and writes no reports.

The finance app serves run views itself; see documentation/design/frontend.md, Removal from lensgraph.
"""

import importlib.util
from pathlib import Path

SRC = Path(__file__).parents[1] / "src"
FORBIDDEN = ("lensgraph-ui", "install_app", "write_run_view", "ReportOptions")


def test_lensgraph_has_no_view_module() -> None:
    assert importlib.util.find_spec("lensgraph.view") is None


def test_lensgraph_sources_mention_no_report_or_ui() -> None:
    hits = [
        f"{path.relative_to(SRC)}: {word}"
        for path in SRC.rglob("*")
        if path.is_file() and path.suffix in {".py", ".md", ".j2", ".yaml", ".html", ".json"}
        for word in FORBIDDEN
        if word in path.read_text(errors="ignore")
    ]
    assert hits == []
