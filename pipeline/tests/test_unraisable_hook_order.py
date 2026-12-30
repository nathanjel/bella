"""RL-1492. When sys.unraisablehook fails, who still holds the exception being reported?
Run each hook in a fresh process for the shutdown rows. Markers and reports share stderr.
Of the 27 reports, two signals and the GC warning raise built-in exceptions. For the other
24 the original exception marks its own death. Distinct markers for the hook and writer
failures catch swaps even when the hook's frame keeps the original alive.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from conformance.harness import mask_stderr
from pipeline.build import build

PROGRAM = Path(__file__).with_name("unraisable_hook_order.txt")
HOOKS = (
    "default", "returns", "number", "builtin", "holds", "drops", "rebinds", "stores", "deleted",
    "interrupt", "blocked", "syntax", "broken-holds", "broken-drops", "broken-missing",
)


def _run(command: list[str], folder: Path) -> tuple[int, str, str]:
    env = dict(os.environ, PYTHONHASHSEED="0", PYTHON_COLORS="0")
    env.pop("PYTHONWARNINGS", None)
    done = subprocess.run(command, cwd=folder, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    return done.returncode, done.stdout, mask_stderr(re.sub(r" at 0x[0-9a-f]+", "", done.stderr))


def test_finalizer_passes_error_to_cold_helper() -> None:
    """Taking ownership inline gives the same output but adds work to successful finalizers."""
    source = (Path(__file__).resolve().parents[2] / "runtime/src/call.cpp").read_text(encoding="utf-8")
    finalizer = source.split("void call_finalizer(", 1)[1].split("\n}", 1)[0]
    assert "take_raised" not in finalizer
    assert re.search(r"catch\s*\(PyError&\s+(\w+)\)\s*\{\s*report_failed_call\([^;]*,\s*\1\s*\);", finalizer)


def test_unraisable_hook_order() -> None:
    if shutil.which("g++") is None:
        return
    with tempfile.TemporaryDirectory(prefix="bella-unraisable-") as tmp:
        folder = Path(tmp)
        program = folder / "prog.py"
        shutil.copyfile(PROGRAM, program)
        binary = str(build(program, program.name, notes=False))
        for hook in HOOKS:
            want = _run([sys.executable, "-P", "-s", program.name, hook], folder)
            got = _run([binary, hook], folder)
            assert want[0] == 120 and want[2].count("after\n") == 21, (hook, want)
            if hook == "returns":
                assert want[2].count("returned\n") == 27, want
            elif hook in ("default", "deleted"):
                # The atexit callback whose repr raises has no introductory line.
                assert want[2].count("Exception ignored") == 26, want
                assert "ignored while calling weakref callback" in want[2]
                assert "ignored on calling weakref callback" in want[2]
            elif hook.startswith("broken-"):
                assert "writer-dead\n" in want[2]
                if hook != "broken-missing":
                    assert want[2].count("hook-dead\n") == 27, want
            else:
                assert want[2].count("Exception ignored in sys.unraisablehook") == 27, want
                if hook == "interrupt":
                    assert "KeyboardInterrupt\n" in want[2] and "KeyboardInterrupt: \n" in want[2]
                elif hook == "blocked":
                    assert want[2].count("KeyboardInterrupt: \n") == 27, want
            assert got == want, hook


if __name__ == "__main__":
    test_finalizer_passes_error_to_cold_helper()
    test_unraisable_hook_order()
