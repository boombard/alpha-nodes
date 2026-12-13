"""Hashes are stable across interpreter processes and `PYTHONHASHSEED`s (spawns subprocesses, so `e2e`)."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.e2e


_STABILITY_SCRIPT = """
from typing import ClassVar
from pydantic import BaseModel
from lensgraph.hashing import content_hash, memo_key
from lensgraph.node import CalcNode


class Tagged(BaseModel):
    tags: frozenset[str]


class TagNode(CalcNode):
    name: ClassVar[str] = "tag_node"
    tags: frozenset[str] = frozenset()


tags = frozenset({"alpha", "beta", "gamma", "delta", "epsilon", "zeta"})
print(content_hash(Tagged(tags=tags)))
print(memo_key(TagNode(tags=tags), {"x": "h"}, "S1"))
"""


def _hashes_under_seed(script: Path, seed: str) -> list[str]:
    result = subprocess.run(
        [sys.executable, str(script)],
        env={**os.environ, "PYTHONHASHSEED": seed},
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.split()


def test_model_and_memo_hashes_stable_across_processes_with_set_fields(tmp_path):
    # a real file, so inspect.getsource works for the node class
    script = tmp_path / "probe.py"
    script.write_text(_STABILITY_SCRIPT)
    first, second = _hashes_under_seed(script, "1"), _hashes_under_seed(script, "2")
    assert len(first) == 2
    assert first == second
