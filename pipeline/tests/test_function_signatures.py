"""Public parameter slots, introspection and actual argument binding under both evaluators."""
import itertools
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import pytest

HERE = Path(__file__).resolve().parent


def _program() -> str:
    lines = [HERE.joinpath("function_signatures.txt").read_text(encoding="utf-8")]
    # Every subset of the five parameter kinds, with and without each legal default.
    # Return each slot so a successful call also checks the transfer to the L1 body.
    for pos, arg, star, key, extra in itertools.product(
        ("", "a", "a=1"), ("", "b", "b=2"), ("", "*args"), ("", "c", "c=3"), ("", "**kw")
    ):
        if pos == "a=1" and arg == "b":
            continue
        parts = (pos, "/" if pos else "", arg, star or ("*" if key else ""), key, extra)
        params = ", ".join(filter(None, parts))
        values = ", ".join(p.lstrip("*").split("=")[0] for p in (pos, arg, star, key, extra) if p)
        lines.append(f"def sweep({params}): return [{values}]")
        lines.append(f"observe('sweep({params})', sweep)")
    return "\n".join(lines) + "\n"


@pytest.mark.parametrize("level", ["l1", "l2"])
def test_function_signatures(level: str) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        program = Path(tmp, "prog.py")
        program.write_text(_program(), encoding="utf-8")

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
        test_function_signatures(evaluator)
