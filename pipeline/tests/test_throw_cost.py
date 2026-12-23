"""A throw's visible effects, including the ones a protocol consumes and weak reference hash misses."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from pipeline.build import build

HERE = Path(__file__).with_name("throw_cost")
OPERATIONS = (
    "use(Marker('temp'), [][0])",
    "use(Marker('temp'), {}[42])",
    "use(Marker('temp'), object().missing)",
    "use(Marker('temp'), next(iter([])))",
    "raise ValueError",
    "raise ValueError('caused') from TypeError('cause')",
    "for item in Sequence():\n            print(item)",
    "use(Marker('temp'), getattr(Missing(), 'x', 7))",
    "use(Marker('temp'), hasattr(Missing(), 'x'))",
    "use(Marker('temp'), {}.get(42))",
    "use(Marker('temp'), ()[-1])",
    "use(Marker('temp'), ''[1])",
    "del [][0]",
)


def program(name: str) -> str:
    src = (HERE / f"{name}.txt").read_text(encoding="utf-8")
    cases = "\n".join(f"    if kind == {i}:\n        {op}" for i, op in enumerate(OPERATIONS))
    return src.replace("    # OPERATIONS", cases).replace("COUNT", str(len(OPERATIONS)))


@pytest.mark.parametrize("name", ["edges", "hashes"])
def test_throw_cost(name: str, tmp_path: Path) -> None:
    if shutil.which("g++") is None:
        pytest.skip("needs g++")
    source = tmp_path / "prog.py"
    source.write_text(program(name), encoding="utf-8")
    env = dict(os.environ, PYTHONHASHSEED="0")
    want = subprocess.run([sys.executable, "-P", "-s", str(source)], cwd=tmp_path, env=env, capture_output=True, check=True)
    got = subprocess.run([str(build(source, source.name, notes=False))], cwd=tmp_path, env=env, capture_output=True, check=True)
    assert want.stdout and (want.stdout, want.stderr) == (got.stdout, got.stderr)
