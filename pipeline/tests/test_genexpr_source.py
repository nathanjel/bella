"""A generator expression's source belongs to the generator alone (review A286).

Language Reference, expressions.rst, "Generator expressions": the iterable of the leftmost `for` clause is evaluated
in the enclosing scope and handed to the generator. When the generator is exhausted or closed nothing else holds
it, so a bytearray whose temporary memoryview was the source can be resized again; a view the program holds under
a name of its own keeps the bytearray fixed until that name goes. The first evaluator kept the source in its own
storage for as long as a function created inside the expression lived, and `append` raised BufferError.

The program uses no finaliser, weak reference or collector call: `resize` reports whether the bytearray can grow.
Four parts: an exhausted generator expression whose lambdas outlive it, one closed early, one over a named view,
and an asynchronous one."""
import shutil
from pathlib import Path

import pytest

from pipeline.build import build
from pipeline.tests.test_async_define import PY, evaluators, run

PROGRAM = '''# mypy: ignore-errors
def resize(data):
    try:
        data.append(99)
    except BufferError:
        print("blocked")
    else:
        print("ok")

buf = bytearray(b"ab")
callbacks = list(lambda x=x: x for x in memoryview(buf))
resize(buf)
print(callbacks[0](), callbacks[1]())
del callbacks
resize(buf)

buf = bytearray(b"ab")
g = (lambda: x for x in memoryview(buf))
read = next(g)
resize(buf)
g.close()
resize(buf)
print(read())

# A named view remains an independent owner.
buf = bytearray(b"ab")
held = memoryview(buf)
g = (lambda: x for x in held)
read = next(g)
g.close()
resize(buf)
del held
resize(buf)
print(read())

async def value(x):
    return x

buf = bytearray(b"ab")
g = (await value(lambda: x) for x in memoryview(buf))
try:
    g.__anext__().send(None)
except StopIteration as result:
    read = result.value
resize(buf)
try:
    g.aclose().send(None)
except StopIteration:
    pass
resize(buf)
print(read())
'''

EXPECTED = "ok\n97 98\nok\nblocked\nok\n97\nblocked\nok\n97\nblocked\nok\n97\n"


@pytest.fixture
def source(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("BELLA_ORACLE", "off")
    path = tmp_path / "prog.py"
    path.write_text(PROGRAM, encoding="utf-8")
    assert run([*PY, str(path)]) == (0, EXPECTED, "")
    return path


def test_evaluators(source: Path) -> None:
    first, second = evaluators(source)
    assert run(first) == (0, EXPECTED, "")
    assert run(second) == (0, EXPECTED, "")


@pytest.mark.skipif(not shutil.which("g++"), reason="needs g++")
def test_compiled(source: Path) -> None:
    assert run([str(build(source, str(source), notes=False))]) == (0, EXPECTED, "")
