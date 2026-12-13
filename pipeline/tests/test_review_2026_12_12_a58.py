"""Review A58 (codex, the methods row and the strings row's steps, `9462257..b5dee47`;
docs/reviews/2026-12-12-codex-astra-58-review.md). Its four findings were build failures of programs that pass the checker
and run under CPython, each row here compiled with the oracle on and run beside CPython:

* RL-1204: a direct method call that leaves a defaulted parameter out (now the generic call of what the load found);
* RL-1205: a typed `__init__` entered directly with 13 and 20 arguments (wf4 took 12 at most);
* RL-1206: a store a coded `# type: ignore` lets outside its name's claimed type, of a class and of an int, at module level
  and in a function, a constant's and another class's object, and beside it a plain store of a subclass's object (the
  reference is object's where the value is not within the claim, C1's rule);
* RL-1207: the emitter's own names in a function's scope, each a Python parameter or local in every kind of code a probe
  could think of (a plain function, a typed function, a typed method and `__init__`, a class attribute, a generator
  expression, a comprehension, a generator with `yield from` and a handler, a closure and a generator expression that
  captures it).

Found rerunning its programs, RL-1208 (older, exotic; the author's A on Question 89): a method call whose argument removes the
method from its class and raises let go of the function before its object, where CPython's method form lets go of the
object first. The function's temporary is now numbered before the object's (L2), given the slot below it (the emitter) and
declared before it in a typed body; its row runs the order in a typed body, a boxed one, one inside `try` and a
generator, compiled and under eval2."""
from __future__ import annotations

import textwrap

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline.tests.test_typed_methods import _both
from pipeline.tests.test_typed_slice import _HAVE_CXX, same_typed


def test_rl_1204_a_direct_method_call_that_leaves_a_default_out() -> None:
    if not _HAVE_CXX:
        return
    assert same_typed('''
        class Defaulted:
            def read(self, value: int = 17) -> int:
                return value


        def read_twice(reader: Defaulted) -> int:
            result = 0
            for _ in range(2):
                result = reader.read() + reader.read(1)
            return result


        print(read_twice(Defaulted()))
    ''', {"read_twice", "Defaulted.read"}) == "18\n"


def _wide(n: int) -> str:
    params = ", ".join(f"p{i}: int" for i in range(n))
    args = ", ".join(str(i + 1) for i in range(n))
    return f'''
        class Sample{n}:
            def __init__(self, {params}) -> None:
                self.last = p{n - 1}


        def read_last{n}() -> int:
            sample = Sample{n}({args})
            return sample.last


        print(read_last{n}())
    '''


def test_rl_1205_a_typed_init_entered_with_many_arguments() -> None:
    if not _HAVE_CXX:
        return
    for n in (13, 20):
        assert same_typed(_wide(n), {f"read_last{n}", f"Sample{n}.__init__"}) == f"{n}\n"


def test_rl_1206_a_store_outside_its_names_claimed_type() -> None:
    if not _HAVE_CXX:
        return
    assert same_typed('''
        class Reading:
            def read(self) -> int:
                return 12


        def read_value(reader: Reading) -> int:
            return reader.read()


        reader = Reading()
        print(read_value(reader))
        reader = 7  # type: ignore[assignment]
        print(reader)
        count = 1
        count = "many"  # type: ignore[assignment]
        print(count)


        class Other:
            def read(self) -> int:
                return 99


        class Derived(Reading):
            def read(self) -> int:
                return 13


        def local() -> None:
            n = 1
            n = "many"  # type: ignore[assignment]
            print(n)
            r = Reading()
            r = 3  # type: ignore[assignment]
            print(r)
            o = Reading()
            o = Other()  # type: ignore[assignment]
            print(o.read())
            b: Reading = Derived()
            print(read_value(b))


        local()
    ''', {"read_value", "Reading.read", "local"}) == "12\n7\nmany\nmany\n3\n99\n13\n"   # local typed since str constants are atoms


# every name the emitter declares in a function's scope that a Python identifier could spell (the sweep of RL-1207)
EMITTER_NAMES = ("again", "handed", "made", "keep", "recorded", "step", "closure0", "closure1", "constants_made")


def _probe(n: str) -> str:
    return f'''
        def plain_{n}({n}: int) -> int:
            return {n} + 1


        def typed_{n}({n}: int) -> int:
            total = 0
            for i in range({n}):
                total += i
            return total


        class Holder_{n}:
            {n} = 1

            def __init__(self, {n}: int) -> None:
                self.value = {n}

            def get(self, {n}: int) -> int:
                return self.value + {n}


        def walk_{n}(h: Holder_{n}, k: int) -> int:
            out = 0
            for {n} in range(k):
                out = h.get({n})
            h2 = Holder_{n}(k)
            return out + h2.value


        def gen_{n}(k: int) -> Iterator[int]:
            {n} = k
            try:
                yield {n}
                yield from range({n})
                raise ValueError
            except ValueError:
                {n} = -1
            yield {n}


        def outer_{n}(k: int) -> Callable[[], int]:
            {n} = k

            def inner() -> int:
                return {n} + sum(x + {n} for x in range(3))
            return inner


        print(plain_{n}(1), typed_{n}(4), walk_{n}(Holder_{n}(2), 3), sum({n} for {n} in range(3)),
              [{n} * 2 for {n} in range(2)], Holder_{n}.{n}, list(gen_{n}(2)), outer_{n}(5)())
    '''


def test_rl_1207_the_emitters_names_as_a_programs_names() -> None:
    if not _HAVE_CXX:
        return
    src = "from collections.abc import Callable, Iterator\n" + "".join(textwrap.dedent(_probe(n)) for n in EMITTER_NAMES)
    ref, got, cpp = _both(src)
    assert (got.stdout, got.returncode) == (ref.stdout, ref.returncode), (got, ref)
    assert ref.stdout.count("\n") == len(EMITTER_NAMES) and ref.returncode == 0, ref
    for n in EMITTER_NAMES:                      # the split bodies the names collided in are there
        for typed in (f"typed_{n}", f"walk_{n}", f"Holder_{n}.get", f"Holder_{n}.__init__"):
            assert f"typed body of {typed} " in cpp, typed


UNWOUND = """
from collections.abc import Iterator

events: list[str] = []


class LoggedDefault:
    def __init__(self, label: str) -> None:
        self.label = label

    def __del__(self) -> None:
        events.append(self.label + " function released")


def receiver(n: int) -> type:
    class Receiver:
        def consume(self, value: object = LoggedDefault(str(n))) -> None:
            pass

        def __del__(self) -> None:
            events.append(f"receiver {n} released")
    return Receiver


R1, R2, R3, R4 = receiver(1), receiver(2), receiver(3), receiver(4)


def argument(owner: type, turn: int) -> int:
    if turn:
        delattr(owner, "consume")
        raise ValueError
    return 0


def plain() -> None:
    for turn in range(2):
        R1().consume(argument(R1, turn))


def listed() -> None:
    log: list[str] = []
    for turn in range(2):
        log.append("turn")
        R2().consume(argument(R2, turn))


def guarded() -> None:
    try:
        for turn in range(2):
            R3().consume(argument(R3, turn))
    finally:
        events.append("finally")


def generated() -> Iterator[int]:
    for turn in range(2):
        R4().consume(argument(R4, turn))
        yield turn


for each in (plain, listed, guarded, lambda: list(generated())):
    try:
        each()
    except ValueError:
        print(events)
        events.clear()
"""


def test_rl_1208_an_unwound_method_calls_object_dies_before_its_function() -> None:
    expected = "".join(f"['receiver {n} released', 'receiver {n} released', '{n} function released'{extra}]\n"
                       for n, extra in ((1, ""), (2, ""), (3, ", 'finally'"), (4, "")))
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text(UNWOUND, encoding="utf-8")
        ref = subprocess.run([sys.executable, str(prog)], capture_output=True, text=True, check=True, cwd=tmp)
        assert ref.stdout == expected, ref.stdout
        root = Path(__file__).resolve().parents[2]
        env = {**os.environ, "PYTHONHASHSEED": "0"}
        got = subprocess.run([sys.executable, "-P", str(root / "pipeline" / "l2" / "run.py"), str(prog)], capture_output=True,
                             text=True, check=False, cwd=tmp, env=env)
        assert (got.stdout, got.returncode) == (expected, 0), got.stdout + got.stderr
    if _HAVE_CXX:
        same_typed(UNWOUND, {"plain"})       # a typed body; `listed` boxed (its display), `guarded` in a try, a generator
