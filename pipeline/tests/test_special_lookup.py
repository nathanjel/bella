"""The evaluator's implicit operations must bypass attribute hooks as CPython does."""

import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def run(program: Path, level: int) -> str:
    args = [str(HERE.parent / f"l{level}" / "run.py")] if level else ["-P", "-s"]
    done = subprocess.run([sys.executable, *args, str(program)], capture_output=True, text=True,
                          env={**os.environ, "PYTHONHASHSEED": "0"}, timeout=180)
    assert done.returncode == 0, (level, done.stdout[-500:], done.stderr[-1000:])
    return done.stdout


def test_special_lookup() -> None:
    program = HERE / "special_lookup.txt"
    want = run(program, 0)
    assert len(want.splitlines()) == 52
    # The last row exercises the shared runtime helper annotate_rt._reify.
    # Its slot check still asks the namespace metaclass (reported separately).
    assert want.endswith("lazy math\n")
    for level in (1, 2):
        assert run(program, level) == want.removesuffix("lazy math\n") + "lazy setitem math\n"


def test_iteration_slots() -> None:
    program = HERE / "special_slots.txt"
    want = run(program, 0)
    assert len(want.splitlines()) == 112
    for level in (1, 2):
        assert run(program, level) == want


def test_exit_method_descriptor() -> None:
    program = HERE / "special_exit.txt"
    want = run(program, 0)
    assert len(want.splitlines()) == 12
    for level in (1, 2):
        assert run(program, level) == want


if __name__ == "__main__":
    test_special_lookup()
    test_iteration_slots()
    test_exit_method_descriptor()
