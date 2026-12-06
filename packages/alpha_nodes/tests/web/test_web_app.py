"""The committed app bundle and generated types stay in step with the UI sources (no Node needed).

See documentation/design/frontend.md, Constraints: Python users never need Node, and contract
drift is a test failure.
"""

import hashlib
import json
import re
from pathlib import Path

from alpha_nodes.web.finance import schema_hash

UI = Path(__file__).resolve().parents[3] / "alpha-nodes-ui"
APP = Path(__file__).resolve().parents[2] / "src" / "alpha_nodes" / "web" / "app"
TYPES = UI / "src" / "generic" / "types" / "contracts.ts"
ROOT_FILES = ("package.json", "pnpm-lock.yaml", "index.html", "vite.config.ts", "tsconfig.json")


def ui_source_hash() -> str:
    """Hash of everything that shapes the bundle; must match `scripts/bundle.mjs`.

    Covers the root files above and all of `src/**` (tests live in `tests/`, outside the hash),
    each as `relative/path NUL bytes NUL` in sorted path order.
    """
    paths = [UI / name for name in ROOT_FILES]
    paths += [p for p in (UI / "src").rglob("*") if p.is_file()]
    digest = hashlib.sha256()
    for p in sorted(paths, key=lambda p: p.relative_to(UI).as_posix()):
        digest.update(p.relative_to(UI).as_posix().encode() + b"\0" + p.read_bytes() + b"\0")
    return digest.hexdigest()


def test_bundle_is_self_contained():
    html = (APP / "index.html").read_text()
    assert '<div id="root">' in html
    assert "<link" not in html  # styles are inlined
    assert not re.search(r"<script[^>]+src=", html)  # no external scripts


def test_build_info_up_to_date():
    info = json.loads((APP / "BUILD_INFO.json").read_text())
    assert info["source_hash"] == ui_source_hash(), (
        "UI sources changed: run `pnpm -C packages/alpha-nodes-ui bundle` and commit the result"
    )
    assert info["built_at"]


def test_generated_types_hash_matches_schema():
    first = TYPES.read_text().splitlines()[0]
    assert first == f"// schema-hash: {schema_hash()}", (
        "contract changed: run `pnpm -C packages/alpha-nodes-ui gen:types`"
    )
