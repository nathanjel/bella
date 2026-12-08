"""Review S52, RL-1168: datetime's error messages, compiled from the Python version (D-20), against CPython's C module.

The six classes carry the C types' tp_names (`__bella_tp_name__` in runtime/replaced/_pydatetime.py), which the runtime's
messages name; the functions whose C words are a few lines are replaced (D-20's rule B). The rows D-20 lists are LISTED; the
rows still in the Python version's words are OPEN, each with its kind, until the author decides them. A row of either that
agrees fails, so the lists only shrink.

Run under pytest or directly: python3 -m pipeline.tests.test_datetime_messages
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline.build import build

HERE = Path(__file__).resolve().parent
# D-20 lists them: `datetime(...).isoformat(5)` and `time(1).isoformat(5)` (timespec)
LISTED = {"isoformat sep": "D-20", "time isoformat int": "D-20"}
# the rows in the Python version's words, by kind (RL-1168, with the author since 2026-12-08)
OPEN = {
    **LISTED,
    "set attr": "a property's setter message where C has a getset",
    **{row: "an argument error in a Python function's binding words" for row in
       ("date kw", "date extra", "date zz", "timedelta kw", "replace zz", "ctime", "weekday arg", "isocalendar arg", "timetuple arg",
        "toordinal arg")},
    **{row: "a range or overflow text" for row in ("date big", "timedelta big", "timedelta float big", "date + td huge", "date - td huge",
                                                  "td range")},
    **{row: "an argument's conversion" for row in ("fromisocalendar str", "strptime int", "fromisoformat int")},
    "fromisoformat bad": "fromisoformat's parse message",
    "tzinfo abstract": "the abstract tzinfo's text",
}


def label_of(line: str) -> str:
    return next((row for row in sorted(OPEN, key=len, reverse=True) if line.startswith(row + " ")), line)


def test_datetime_messages() -> None:
    if shutil.which("g++") is None:
        return
    with tempfile.TemporaryDirectory() as tmp:
        program = Path(tmp, "prog.py")
        program.write_text((HERE / "datetime_messages_sweep.txt").read_text(encoding="utf-8"), encoding="utf-8")
        env = dict(os.environ, PYTHONHASHSEED="0")
        want = subprocess.run([sys.executable, "prog.py"], capture_output=True, text=True, cwd=tmp, env=env, check=True).stdout.splitlines()
        got = subprocess.run([str(build(program, "prog.py", notes=False))], capture_output=True, text=True, cwd=tmp, env=env,
                             stdin=subprocess.DEVNULL, check=False)
    assert got.returncode == 0, got.stderr[-500:]
    lines = got.stdout.splitlines()
    assert len(lines) == len(want), (len(lines), len(want))
    wrong = [f"compiled {g!r}, CPython {w!r}" for w, g in zip(want, lines, strict=True) if w != g and label_of(w) not in OPEN]
    agreeing = sorted({label_of(w) for w, g in zip(want, lines, strict=True) if label_of(w) in OPEN} -
                      {label_of(w) for w, g in zip(want, lines, strict=True) if w != g})
    assert not wrong, "\n".join(wrong)
    assert not agreeing, f"agree now, take out of OPEN: {agreeing}"


if __name__ == "__main__":
    test_datetime_messages()
    print("ok")
