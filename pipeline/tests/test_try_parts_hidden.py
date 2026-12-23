"""A113. Sweep the stack values that an exception takes out of a try statement."""
from __future__ import annotations

import itertools
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from textwrap import indent

import pytest

from pipeline.build import build
from pipeline.l1.frontend import lower
from pipeline.l1.grammar import DialectError

HERE = Path(__file__).with_name("try_parts_hidden")
EVAL2 = HERE.parents[1] / "l2/run.py"

# Suspend at the failing expression, or at the key just before the setter refuses.
STATEMENTS = {
    "one": '''@Token("one")
@fail()
def f(): pass''',
    "two": '''@Token("one")
@Token("two")
@fail()
def f(): pass''',
    "class": '''@Token("class")
@fail()
class C: pass''',
    "guard": '''match Token("subject"):
    case Token() if (Token("left"), fail())[1]: pass
    case None: pass''',
    "store": '''Token("target")[0] = unused = Token("value")''',
    "manager": '''with Token("manager"):
    fail()''',
    "return": '''try:
    return Token("returned")
finally:
    note("cancel")
    fail()''',
    "augmented": '''Token("container")[Token("key")] += fail()''',
}
# The type of a handler takes an expression only. Its operands are temporaries.
MATCH = '(Token("first"), Token("second"), fail(), TypeError)[3]'


def _under(header: str, body: str) -> str:
    return header + "\n" + indent(body, "    ")


def _parts(stmt: str) -> dict[str, str]:
    return {
        "body": _under("try:", stmt) + '\nexcept TypeError:\n    note("miss")',
        "handler": _under('try:\n    raise TypeError\nexcept TypeError:\n    note("handler")', stmt),
        # The exception name is cleared on exit. Give it a value whose death we can see.
        "named": _under('try:\n    raise TypeError\nexcept KeyError:\n    pass\nexcept TypeError as e:',
                        'e = Token("binding")\n' + stmt),
        "else": _under("try:\n    pass\nexcept TypeError:\n    pass\nelse:", stmt),
        "finally": _under('try:\n    pass\nfinally:\n    note("final")', stmt),
        "exception": _under('try:\n    raise TypeError\nfinally:\n    note("final")', stmt),
    }


def _sinks(part: str, body: str) -> dict[str, str]:
    # The final block itself can only reach the next try statement's finally.
    inside = _under("try:", body)
    combined = inside if part in ("finally", "exception") else body
    return {
        "same": combined + '\nfinally:\n    note("finally")',
        "handled": inside + '\nexcept BaseException:\n    note("outer handler")',
        "outer": inside + '\nfinally:\n    note("outer finally")',
        "caller": body,
    }


def _program(kinds: tuple[str, ...], suspend: bool) -> tuple[str, int]:
    chunks = [(HERE / "head.txt").read_text()]
    rows = 0

    def add(name: str, body: str) -> None:
        nonlocal rows
        chunks.append(_under(f"def {name}():", body))
        for action in (("exhaust", "throw", "close") if "yield" in body else ("call",)):
            chunks.append(f'run({name}, "{name}", "{action}")')
            rows += 1

    def sweep(kind: str, part: str, body: str) -> None:
        for sink, code in _sinks(part, body).items():
            name = f"test_{kind}_{part}_{sink}"
            add(name, code)
            if not suspend:
                # No suspension in the try itself. A generator uses the native catches here too.
                add(name + "_native", "try:\n    yield 1\nexcept BaseException:\n    pass\n" + code)
                loop = _under("try:", code) + '\nfinally:\n    for inner in (1,):\n        note("break")\n        break'
                add(name + "_loop", _under('for i in (0, Token("iterator")):', loop + "\nbreak"))
                nested = _under("try:\n    pass\nexcept KeyError:\n    pass\nelse:", code)
                add(name + "_nested", nested + '\nfinally:\n    note("last")')

    for kind in kinds:
        stmt = STATEMENTS[kind]
        if suspend:
            stmt = stmt.replace("fail()", "((yield 1), fail())[1]").replace("[0]", "[(yield 1)]")
        for part, body in _parts(stmt).items():
            # D-10 forbids returning out of a finally. The return row itself raises in its finally.
            if kind == "return" and part in ("finally", "exception"):
                continue
            sweep(kind, part, body)
    if "guard" in kinds:
        test = MATCH.replace("fail()", "((yield 1), fail())[1]") if suspend else MATCH
        sweep("type", "match", f"try:\n    raise TypeError\nexcept {test}:\n    pass")
    return "\n\n".join(chunks) + "\n", rows


def _run(command: list[str], folder: Path) -> str:
    result = subprocess.run(command, cwd=folder, env=dict(os.environ, PYTHONHASHSEED="0"),
                            capture_output=True, text=True, timeout=600)
    assert result.returncode == 0, (command, result.stderr[-1500:])
    return result.stdout


def _compare(kinds: tuple[str, ...], suspend: bool, compiled: bool) -> None:
    source, rows = _program(kinds, suspend)
    with TemporaryDirectory(prefix="bella-try-parts-") as directory:
        folder = Path(directory)
        program = folder / "prog.py"
        program.write_text(source)
        want = _run([sys.executable, "-P", "-s", str(program)], folder)
        assert len(want.splitlines()) == rows
        command = ([str(build(program, program.name, notes=False))] if compiled else
                   [sys.executable, str(EVAL2), str(program)])
        got = _run(command, folder)
        assert got == want, [(w, g) for w, g in zip(want.splitlines(), got.splitlines(), strict=False) if w != g][:5]


# Keep the C++ units small enough to build on separate workers.
GROUPS = tuple(itertools.batched(STATEMENTS, 2, strict=True))


@pytest.mark.parametrize("kinds", GROUPS)
def test_eval2(kinds: tuple[str, ...]) -> None:
    for suspend in (False, True):
        _compare(kinds, suspend, False)


@pytest.mark.parametrize("kinds", GROUPS)
def test_compiled(kinds: tuple[str, ...]) -> None:
    if shutil.which("g++"):
        for suspend in (False, True):
            _compare(kinds, suspend, True)


def test_break_leaving_finally() -> None:
    path = HERE / "break.txt"
    try:
        lower(path.read_text(), path.name)
    except DialectError as exc:
        assert "D-10: 'break' leaving a finally block" in str(exc)
    else:
        raise AssertionError("accepted break leaving finally")


if __name__ == "__main__":
    test_break_leaving_finally()
    for group in GROUPS:
        test_eval2(group)
        test_compiled(group)
