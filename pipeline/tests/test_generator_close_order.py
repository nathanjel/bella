"""A100 7 and 8. Close while the stack holds more than the loop's iterator."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path
from tempfile import TemporaryDirectory

from pipeline.build import build

HERE = Path(__file__).resolve().with_name("generator_close_order")
ROOT = HERE.parents[2]

POINTS = {
    "guard": '''match watch("subject"):
    case _ if (watch("left"), (yield 0))[1]:
        mark("body")
    case 1:
        pass''',
    "key": '''watch("a")[0] = watch("b")[(watch("left"), (yield 0))[1]] = watch("value")''',
    "decorator": '''@watch("outer")
@watch("inner")
@(watch("left"), (yield 0), watch("third"))[2]
def decorated():
    pass''',
    "returning": '''try:
    return watch("ret")
finally:
    (watch("left"), (yield 0))''',
}


def _inside(header: str, body: str) -> str:
    return header + "\n" + textwrap.indent(body, "    ")


def _review() -> str:
    parts = [(HERE / "review.txt").read_text()]
    for target in ('.x', '[watch("K")]', '[0]'):
        statement = f'Target("b", "bad"){target} += watch("V")'
        for body in (statement, _inside('for _ in [0, watch("it")]:', statement)):
            parts.append(_inside("def store():", body) + "\ncheck(store)")
    return "\n\n".join(parts) + "\n"


def _sweep() -> str:
    parts = [(HERE / "sweep.txt").read_text()]
    for point, stmt in POINTS.items():
        for shape in ("f", "ff", "fff", "w", "wf", "fwf", "fmf", "sf"):
            body = stmt
            for i, kind in reversed(list(enumerate(shape))):
                if kind == "m":
                    body = _inside('with watch("manager"):', body)
                    continue
                it = "shared" if kind == "s" else f'[0, watch("it{i}")]'
                header = "while True:" if kind == "w" else f"for item{i} in {it}:"
                body = _inside(header, body + "\nbreak")
            for active in (False, True):
                name = f"{point}_{shape}_{int(active)}"
                code = (_inside("try:", body) + '\nexcept GeneratorExit:\n    mark("caught")') if active else body
                parts.append(_inside(f"def {name}(cycle):", code))
                parts.append(f'run({name}, "{name}", {active})')
    return "\n\n".join(parts) + '\nprint("exit")\nexiting = True\n'


def _run(command: list[str], folder: Path) -> str:
    env = dict(os.environ, PYTHONHASHSEED="0", PYTHONWARNINGS="ignore")
    result = subprocess.run(command, cwd=folder, env=env, capture_output=True, text=True, timeout=600)
    assert result.returncode == 0 and not result.stderr, (command, result.stderr[-1000:])
    return result.stdout


def _compare(source: str, compiled: bool) -> None:
    with TemporaryDirectory(prefix="bella-close-") as directory:
        folder = Path(directory)
        program = folder / "prog.py"
        program.write_text(source)
        want = _run([sys.executable, "-P", "-s", str(program)], folder)
        command = ([str(build(program, program.name, notes=False))] if compiled else
                   [sys.executable, str(ROOT / "pipeline/l2/run.py"), str(program)])
        got = _run(command, folder)
        assert got == want, [(w, g) for w, g in zip(want.splitlines(), got.splitlines(), strict=False) if w != g][:4]


def test_eval2() -> None:
    _compare(_review(), False)
    _compare(_sweep(), False)


def test_compiled() -> None:
    if shutil.which("g++"):
        _compare(_review(), True)
        _compare(_sweep(), True)
        # eval2 handles close by raising inside the host generator. Only the compiled runtime hands
        # the suspended stack to the retained frame as CPython does.
        _compare((HERE / "frame.txt").read_text(), True)


if __name__ == "__main__":
    test_eval2()
    test_compiled()
