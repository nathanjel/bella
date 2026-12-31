"""Public closure cells, their bindings and the class replacement done by dataclasses."""
import itertools
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import pytest

HERE = Path(__file__).resolve().parent


def _program(name: str) -> str:
    lines = [HERE.joinpath(name + ".txt").read_text(encoding="utf-8")]
    if name == "function_closures":
        # Every subset, including an empty closure. Declaration and load order
        # differ from the free variable order and straddle host helper names.
        names = ("z", "run", "a", "Z", "frame")
        for size in range(len(names) + 1):
            for subset in itertools.combinations(names, size):
                lines.extend((
                    "def sweep(z, run, a, Z, frame):",
                    f"    def inner(): return [{', '.join(subset)}]",
                    "    return inner",
                    "fn = sweep(1, 2, 3, 4, 5)",
                    "observe('sweep', fn)",
                    "print(fn())",
                ))
    return "\n".join(lines) + "\n"


@pytest.mark.parametrize("level", ["l1", "l2"])
@pytest.mark.parametrize("name", ["function_closures", "function_closure_slots"])
def test_function_closures(level: str, name: str) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        program = Path(tmp, "prog.py")
        program.write_text(_program(name), encoding="utf-8")

        def run(*args: str) -> str:
            result = subprocess.run([sys.executable, "-P", "-s", *args, str(program)],
                                    cwd=tmp, capture_output=True, encoding="utf-8", timeout=120,
                                    env=dict(os.environ, PYTHONHASHSEED="0"))
            assert result.returncode == 0 and not result.stderr, (level, result.stderr, result.stdout[-500:])
            return result.stdout

        want = run()
        got = run(str(HERE.parent / level / "run.py"))
        assert got == want


if __name__ == "__main__":
    for evaluator in ("l1", "l2"):
        for program_name in ("function_closures", "function_closure_slots"):
            test_function_closures(evaluator, program_name)
