"""A type named in a message as CPython's C names it: %T and %N are PyType_GetFullyQualifiedName (`Outer.X`, `decimal.Decimal`),
where tp_name is the bare name of a class statement's class (`X`).

Found 2026-11-30 with the move of json's walks (test_json_walk.py): the encoder's notes, "when serializing %T item %zd", named
the class by tp_name. The same was written in the _csv prelude's four argument checks, _struct's Struct(), and _warnings'
category and module_globals checks (%T, and %N for a class that is no Warning). Each row of `type_name_sweep.txt` passes an
instance of a nested class, of a class of another module and of a built-in type, and runs in its own process on both sides,
the output compared whole.

Run under pytest or directly: python3 -m pipeline.tests.test_type_names
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pipeline.build import build

HERE = Path(__file__).resolve().parent


def _run(command: list[str], folder: Path) -> tuple[int, str]:
    env = {**os.environ, "PYTHONHASHSEED": "0", "PYTHONWARNINGS": "ignore"}
    done = subprocess.run(command, capture_output=True, text=True, env=env, cwd=folder, timeout=120, stdin=subprocess.DEVNULL)
    return done.returncode, done.stdout + ("" if done.returncode == 0 else done.stderr[-300:])


def test_a_type_is_named_by_its_qualified_name() -> None:
    if shutil.which("g++") is None:
        return
    folder = Path(tempfile.mkdtemp(prefix="bella-typenames-"))
    try:
        program = folder / "prog.py"
        program.write_text((HERE / "type_name_sweep.txt").read_text(encoding="utf-8"), encoding="utf-8")
        binary = str(build(program, "prog.py", notes=False))
        count = int(_run([sys.executable, str(program), "count"], folder)[1])
        assert count >= 9, count
        with ThreadPoolExecutor(max_workers=4) as pool:
            reference = list(pool.map(lambda row: _run([sys.executable, str(program), str(row)], folder), range(count)))
            compiled = list(pool.map(lambda row: _run([binary, str(row)], folder), range(count)))
        wrong = [f"{row}: compiled {got[1].strip()[:300]!r} (status {got[0]}), CPython {want[1].strip()[:300]!r}"
                 for row, (want, got) in enumerate(zip(reference, compiled, strict=True)) if got != want]
        assert all(want[0] == 0 for want in reference), reference
        assert not wrong, "\n".join(wrong)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    test_a_type_is_named_by_its_qualified_name()
    print("ok")
