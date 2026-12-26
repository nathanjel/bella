"""D-20. Compare the compiled import with the pin and host-library evaluators under the same omissions."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from conformance.harness import simulation_env
from pipeline.build import build

HERE = Path(__file__).with_name("ssl_absent")


def run(*args: str, env: dict[str, str] | None = None) -> tuple[int, str, str]:
    proc = subprocess.run(args, text=True, capture_output=True, timeout=120, stdin=subprocess.DEVNULL,
                          env={**os.environ, "PYTHONHASHSEED": "0", **(env or {})})
    return proc.returncode, proc.stdout, proc.stderr


@pytest.mark.parametrize("row", ["imports", "specs", "guards", "cache", "pkgutil"])
def test_ssl_absent(tmp_path: Path, row: str) -> None:
    body = (HERE / f"{row}.txt").read_text(encoding="utf-8")
    main = tmp_path / "main.py"
    main.write_text("# mypy: ignore-errors\n" + body, encoding="utf-8")
    # Block the omissions before the host library starts, as the harness does when recording D-20.
    env = simulation_env("D-20", sys.executable)
    want = run(sys.executable, "-P", "-s", str(main), env=env)
    assert want[0] == 0 and want[1] and not want[2], want
    if row == "specs":
        # Compare PathFinder.discover on the library directory with the pin's pkgutil listing.
        assert run(sys.executable, "-P", "-s", str(HERE / "pkgutil.txt"), env=env) == (
            0, want[1].splitlines()[-1] + "\n", "")
    for level in ("l1", "l2"):
        assert run(sys.executable, str(HERE.parents[1] / level / "run.py"), str(main), env=env) == want
    if not shutil.which("g++"):
        pytest.skip("needs g++")
    got = run(str(build(main, main.name, notes=False)))
    if row == "pkgutil":
        # pkgutil needs zipimport and sys.path_hooks (P2+, E-04).
        assert got[0] == 70 and not got[1] and "importing 'pkgutil'" in got[2], got
    else:
        assert got == want
