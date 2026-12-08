"""The lens path never imports the evaluation lab (documentation/design/overview.md, D20)."""

import subprocess
import sys
import textwrap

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
