"""Question 105 (RL-1331, RL-1334). Sweep failure points while a loop holds an iterator or a finally holds a return.

Run under pytest or directly with python3 -m pipeline.tests.test_loop_edge.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path
from tempfile import TemporaryDirectory

from pipeline import oracle
from pipeline.build import build, to_cpp

ROOT = Path(__file__).resolve().parents[2]
HEAD = '''# mypy: ignore-errors
events = []
plan = ""

def step(name):
    events.append(name)
    if name == plan:
        raise ValueError
    return True


class Token:
    def __init__(self, name):
        self.name = name

    def __del__(self):
        events.append("-" + self.name)

    @property
    def first(self):
        del self
        return step("first")

    @property
    def second(self):
        del self
        return step("second")

    def __call__(self, fn):
        name = self.name
        del self
        step("apply " + name)
        return fn

    def __setitem__(self, key, value):
        name = self.name
        del self, key, value
        step("store " + name)


def make(name, *args):
    step(name)
    return Token(name)


def run(label, action, fn, points):
    global plan
    for plan in points:
        events.clear()
        try:
            if action:
                stream = fn()
                next(stream)
                events.append("suspended")
                if action == "throw":
                    stream.throw(KeyError)
                else:
                    next(stream)
                for _ in stream:
                    events.append("again")
            else:
                fn()
        except StopIteration:
            events.append("stop")
        except (ValueError, KeyError):
            events.append("caller")
        print(label, action, plan, "|", " ".join(events))
'''
# A temporary in front of the failing call distinguishes the two levels above the iterator.
STATEMENTS = {
    "match": ('''match make("subject"):
    case Token(first=True) if (Token("left"), step("guard"))[1] and plan not in ("second", "body2"):
        step("body1")
    case Token(second=True):
        step("body2")''', ("subject", "first", "guard", "body1", "second", "body2")),
    "decorators": ('''@make("outer")
@make("inner", Token("left"), step("argument"))
def decorated(x=step("default")):
    pass''', ("outer", "argument", "inner", "default", "apply inner", "apply outer")),
    "assignment": ('''make("a")[step("key1")] = make("b")[step("key2")] = make("value")''',
                   ("value", "a", "key1", "store a", "b", "key2", "store b")),
}
LOOP = 'for _ in (None, Token("iterator")):'
PAUSE = '''try:
    yield 1
except KeyError:
    events.append("resumed")'''


def _inside(header: str, body: str) -> str:
    return header + "\n" + textwrap.indent(body, "    ")


def _contexts(stmt: str) -> dict[str, str]:
    loop = _inside(LOOP, stmt + "\nbreak")
    handler = '\nexcept ValueError:\n    events.append("handler")'
    suspended = _inside(LOOP, PAUSE + "\n" + stmt + "\nbreak")
    returning = _inside('try:\n    return Token("ret")\nfinally:', suspended)
    outer = 'for _outer in (None, Token("older")):'
    return {
        "one": loop,
        "two": _inside(outer, loop + "\nbreak"),
        "while": _inside("while True:", stmt + "\nbreak"),
        "handled": _inside("try:", loop) + handler,
        "propagate": _inside("try:", loop) + '\nexcept KeyError:\n    pass',
        "handler": _inside("try:\n    raise KeyError\nexcept KeyError:", loop),
        "exception_copy": _inside("try:\n    raise KeyError\nfinally:", loop),
        "returning": _inside("try:", _inside('try:\n    return Token("ret")\nfinally:', loop)) + handler,
        "generator": _inside("try:", suspended) + handler,
        "after_resume": PAUSE + "\n" + loop,
        "nested_generator": _inside(outer, suspended + "\nbreak"),
        "returning_generator": _inside("try:", returning) + handler,
        "around_return": _inside("try:", _inside(outer, returning)) + handler,
        "generator_handler": _inside("try:\n    raise KeyError\nexcept KeyError:", suspended),
        "generator_exception_copy": _inside("try:\n    raise KeyError\nfinally:", suspended),
    }


def _program() -> tuple[str, int]:
    parts = [HEAD]
    rows = 0

    def add(name: str, body: str, points: tuple[str, ...]) -> None:
        nonlocal rows
        parts.append(_inside(f"def {name}():", body))
        for action in (("next", "throw") if "yield" in body else ("",)):
            parts.append(f'run("{name}", "{action}", {name}, {points!r})')
            rows += len(points)

    for label, (statement, points) in STATEMENTS.items():
        for context, body in _contexts(statement).items():
            add(f"{label}_{context}", body, (*points, "ok"))
        # Suspend with the subject, outer decorator or assignment value on the stack. A throw now leaves the loop.
        call = {"match": 'step("guard")', "decorators": 'step("argument")', "assignment": 'step("key1")'}[label]
        paused = statement.replace(call, "(yield 1)")
        add(f"{label}_paused", _inside(LOOP, paused + "\nbreak"), ("ok",))
    for jump in ("break", "continue", "return"):
        body = _inside("try:", jump) + '\nfinally:\n    events.append("finally")'
        for_loop = _inside('for _ in (None, None, Token("iterator")):', STATEMENTS["assignment"][0] + "\n" + body)
        add(f"leave_{jump}", for_loop + '\nevents.append("after")', ("ok", "key1"))
        add(f"resume_{jump}", _inside(LOOP, PAUSE + "\n" + STATEMENTS["assignment"][0] + "\n" + body), ("ok", "key1"))
    return "\n\n".join(parts) + "\n", rows


def _run(command: list[str], folder: Path) -> str:
    env = dict(os.environ, PYTHONHASHSEED="0", PYTHONWARNINGS="ignore")
    result = subprocess.run(command, cwd=folder, env=env, capture_output=True, text=True, timeout=600)
    assert result.returncode == 0, (command, result.stderr[-1000:])
    return result.stdout


def _compare(compiled: bool) -> None:
    source, rows = _program()
    with TemporaryDirectory(prefix="bella-loop-edge-") as directory:
        folder = Path(directory)
        program = folder / "prog.py"
        program.write_text(source, encoding="utf-8")
        want = _run([sys.executable, "-P", "-s", str(program)], folder)
        assert len(want.splitlines()) == rows
        command = ([str(build(program, program.name, notes=False))] if compiled else
                   [sys.executable, str(ROOT / "pipeline/l2/run.py"), str(program)])
        got = _run(command, folder)
        assert got == want, [(w, g) for w, g in zip(want.splitlines(), got.splitlines(), strict=False) if w != g][:4]


def test_eval2() -> None:
    _compare(False)


def test_compiled() -> None:
    if shutil.which("g++"):
        _compare(True)


def test_unchanged_loops() -> None:
    examples = ROOT / "pipeline/examples"
    for kept in sorted((examples / "out").glob("*.cpp")):
        path = examples / (kept.stem + ".py")
        typed = oracle.check([(oracle.main_name(path), path)], [examples])[path]
        assert to_cpp(path.read_text(), path.name, "bella::m_main", typed=typed) == kept.read_text(), path
    # Preludes whose loops store no stack value and that have no returning `finally`: five and eight loops, and no edge added.
    for name, loops in (("match", 5), ("_heapq", 8)):
        path = ROOT / "runtime/prelude" / (name + ".py")
        cpp = to_cpp(path.read_text(), f"<bella prelude {path.name}>", f"bella::prelude_{name.lstrip('_')}", prelude=True)
        assert cpp.count("for (;;)") == loops and "catch (...)" not in cpp, path


if __name__ == "__main__":
    test_unchanged_loops()
    test_eval2()
    test_compiled()
