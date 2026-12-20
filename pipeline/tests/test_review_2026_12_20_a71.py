"""Review A71 (codex gpt-6.3-astra, high effort, on Question 95's steps), its second finding: D-56, both sides. The other two are
C-6-37's and refmodel/tests/test_table.py's."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline.tests.test_typed_slice import _HAVE_CXX

NAMESPACE = '''
class Body3:
    a = 1
    b = 2
    c = 3


def walk(d: dict[str, object], tag: str) -> str:
    steps = 0
    try:
        for _ in d:
            del d[next(iter(d))]
            d[f"{tag}{steps}"] = 1
            steps += 1
    except RuntimeError:
        return f"{steps} RuntimeError"
    return str(steps)


copy = vars(Body3).copy()
print(list(copy))
print([k for k in copy], len(copy))
print(walk(copy, "x"), walk(copy, "y"))
'''


def test_d_56_a_copy_of_a_classs_namespace_changed_while_walked() -> None:
    if not _HAVE_CXX:
        return
    from pipeline.build import build
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text(NAMESPACE, encoding="utf-8")
        env = {**os.environ, "PYTHONHASHSEED": "0"}
        ref = subprocess.run([sys.executable, str(prog)], capture_output=True, text=True, check=True, cwd=tmp, env=env).stdout.splitlines()
        got = subprocess.run([str(build(prog, "prog.py"))], capture_output=True, text=True, check=True, cwd=tmp, env=env).stdout.splitlines()
    assert ref[:2] == got[:2]                                    # what it holds, the order, a loop that changes nothing
    assert (ref[2], got[2]) == ("9 RuntimeError 5", "9 RuntimeError 6")


if __name__ == "__main__":
    test_d_56_a_copy_of_a_classs_namespace_changed_while_walked()
    print("ok")
