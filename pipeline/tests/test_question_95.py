"""Question 95 (the author, 2026-12-20): D-55, a chain of objects too long for the native stack, and D-04's clause on classes that
gc.DEBUG_SAVEALL kept, each with both sides: what CPython does, what a compiled program does, and what they agree on; and H's count:
a display's and an append's objects are no candidates of the collector (C-9-19 holds that none is lost by it)."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline.tests.test_typed_slice import _HAVE_CXX

CHAIN = '''
log: list[int] = []


class Mark:
    def __init__(self, n: int) -> None:
        self.n = n

    def __del__(self) -> None:
        log.append(self.n)


class Link:
    def __init__(self, n: int, next_: "Link | None") -> None:
        self.mark = Mark(n)
        self.next = next_


def run(size: int) -> int:
    head: Link | None = None
    for i in range(size, 0, -1):
        head = Link(i, head)
    log.clear()
    head = None
    assert sorted(log) == list(range(1, size + 1))
    return next((i + 1 for i, n in enumerate(log) if n != i + 1), 0)


for size in (10_000, 40_000, 200_000):
    print(size, run(size))
'''

KEPT = '''
import gc


class Root:
    x = 0


def world() -> None:
    class A(Root):
        x = 1

    class B(A):
        pass

    print(B.x)
    setattr(A, "me", B)


gc.collect()
gc.set_debug(gc.DEBUG_SAVEALL)
world()
gc.collect()
gc.set_debug(0)
kept: dict[str, type[Root]] = {c.__name__: c for c in gc.garbage if isinstance(c, type)}
a, b = kept["A"], kept["B"]
print(b.x)
a.x = 2
print(a.x, b.x)
a.x = 3
print(a.x, b.x)
'''


COUNTS = '''
import gc


def displays(n: int) -> object:
    return [{"id": i, "tags": ["a", ("b", [i])]} for i in range(n)]


def sets(n: int) -> object:
    return [{1: [i]} for i in range(n)]


gc.collect()
gc.disable()
for make in (displays, sets):
    before = gc.get_count()[0]
    held = make(1000)
    print(make.__name__, gc.get_count()[0] - before)
    del held
'''


def _both(source: str) -> tuple[list[str], list[str]]:
    from pipeline.build import build
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text(source, encoding="utf-8")
        env = {**os.environ, "PYTHONHASHSEED": "0"}
        ref = subprocess.run([sys.executable, str(prog)], capture_output=True, text=True, check=True, cwd=tmp, env=env)
        got = subprocess.run([str(build(prog, "prog.py"))], capture_output=True, text=True, check=True, cwd=tmp, env=env)
    assert (ref.stderr, got.stderr) == ("", "")
    return ref.stdout.splitlines(), got.stdout.splitlines()


def test_a_chain_too_long_for_the_native_stack_d_55() -> None:
    if not _HAVE_CXX:
        return
    for side in _both(CHAIN):
        assert side[:2] == ["10000 0", "40000 0"]
        # where it begins is each one's own, and the machine's: 0 is a native stack that takes the whole chain
        assert int(side[2].split()[1]) == 0 or int(side[2].split()[1]) > 40_000


def test_an_attribute_of_a_class_saveall_kept_d_04() -> None:
    if not _HAVE_CXX:
        return
    theirs, ours = _both(KEPT)
    assert theirs == ["1", "1", "2 2", "3 2"] and ours == ["1", "1", "2 2", "3 3"]


def test_what_a_display_holds_is_no_candidate_of_the_collector() -> None:
    if not _HAVE_CXX:
        return
    _, ours = _both(COUNTS)
    counts = {line.split()[0]: int(line.split()[1]) for line in ours}
    assert counts["displays"] < 10                               # 4,000 containers, each a candidate before the step
    assert counts["sets"] >= 1000                                # a dict display with other keys makes its values ones still


if __name__ == "__main__":
    for _name, _fn in list(globals().items()):
        if _name.startswith("test_"):
            _fn()
            print("ok", _name)
