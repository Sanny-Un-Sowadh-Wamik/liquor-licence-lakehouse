"""README numbers must equal what the generated JSON files say (no hand-typed figures)."""

import importlib.util
import re
from pathlib import Path

import pytest

SCRIPT = Path("scripts/render_docs.py")
pytestmark = pytest.mark.skipif(
    not (Path("docs/results.json").exists() and Path("docs/benchmark.json").exists()),
    reason="results not generated",
)


def test_readme_results_block_is_up_to_date():
    spec = importlib.util.spec_from_file_location("render_docs", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    r, b = mod.load()
    readme = Path("README.md").read_text()
    m = re.search(r"\| Python tests \| (\d+) \|", readme)
    assert m, "README missing the generated results block"
    expected = mod.replace_block(readme, mod.build_block(r, b, int(m.group(1))))
    assert expected == readme, "README stale: run `make docs`"
