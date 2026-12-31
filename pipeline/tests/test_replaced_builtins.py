"""Compare each change of a builtin in a fresh process with the pinned interpreter."""
import builtins
import os
from pathlib import Path
import py_compile
import subprocess
import sys

import pytest

HERE = Path(__file__).with_name("replaced_builtins")
RUNNERS = [HERE.parents[1] / level / "run.py" for level in ("l1", "l2")]


def _compare(folder: Path, case: str, *args: str) -> None:
    program = folder / "program.py"
    text = (HERE / f"{case}.txt").read_text()
    if case == "stores":
        text = text.replace("ROWS", _unpacking_rows())
    program.write_text(text)
    sibling = folder / "sibling.py"
    sibling.write_bytes((HERE / "sibling.txt").read_bytes())
    (folder / "cold.py").write_bytes(sibling.read_bytes())
    # A cold source import itself calls builtins.compile in importlib. Exercise
    # the evaluator's late lowering even when the host only needs bytecode.
    py_compile.compile(str(sibling), doraise=True)
    env = {**os.environ, "PYTHONHASHSEED": "0", "PYTHONPATH": str(folder), "PYTHONDONTWRITEBYTECODE": "1"}

    def run(*prefix: Path) -> tuple[int, bytes, bytes]:
        proc = subprocess.run([sys.executable, "-P", "-s", *prefix, program, *args],
                              capture_output=True, env=env, cwd=folder, timeout=60)
        return proc.returncode, proc.stdout, proc.stderr

    want = run()
    actual = [run(runner) for runner in RUNNERS]
    assert want[0] == 0 and actual == [want, want], (case, args, want, actual)


@pytest.mark.parametrize("name", dir(builtins))
@pytest.mark.parametrize("change", ["store", "delete"])
def test_replaced_builtin(tmp_path: Path, name: str, change: str) -> None:
    _compare(tmp_path, "sweep", name, change)


@pytest.mark.parametrize("case", ["bindings", "equality", "annotations", "release", "release_plain", "lookups", "hooks", "import_code",
                                  "cells", "cell_snapshots", "stores", "awaitstore", "replay"])
def test_evaluator_regression(tmp_path: Path, case: str) -> None:
    _compare(tmp_path, case)


def test_host_tree_helpers() -> None:
    """The tool's AST and the program's ast must have distinct globals."""
    env = {**os.environ, "PYTHONHASHSEED": "0", "PYTHONPATH": str(HERE.parents[2])}
    subprocess.run([sys.executable, "-P", "-s", HERE / "tree.txt"], env=env, check=True, timeout=60)


def _unpacking_rows() -> str:
    """Fail each store, with the star before, at or after it, or absent."""
    rows = []
    for star in (None, 0, 1, 2, 3):
        for fail in range(4):
            targets = ["box[0]" if i == fail else f"x{i}" for i in range(4)]
            if star is not None:
                targets[star] = "*" + targets[star]
            values = ", ".join(f"Value({i})" for i in range(4 if star is None else 5))
            rows.append(f"""def row():
    try:
        {', '.join(targets)} = {values}
    except TypeError as exc:
        kept.append(exc)
        print('handler', {star}, {fail})
row()
""")
    return "".join(rows)


def test_launcher_imports() -> None:
    """L1 needs neither the AST formatters nor the L2 operations."""
    script = """import sys
executed = []
def observe(event, args):
    if event == 'exec':
        executed.append(args[0].co_filename)
sys.addaudithook(observe)
import pipeline.l1.run
assert not any(f.endswith('/_ast_unparse.py') for f in executed)
assert '_colorize' not in sys.modules
assert 'pipeline.l2.grammar' not in sys.modules
"""
    subprocess.run([sys.executable, "-s", "-c", script], cwd=HERE.parents[2], check=True)
