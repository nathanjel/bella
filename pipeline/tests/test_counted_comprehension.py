"""C-6-45. An inlined comprehension's range counter crosses its direct call only for the first clause."""

from __future__ import annotations

import dataclasses
import os
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline.l4 import control
from pipeline.l2 import grammar as G
from pipeline.tests.test_counted_range import ROOT, _counters_whole, _cpp, _switch, _windows


def _sweep() -> str:
    """Vary the result, the number of arguments and the clause at the same sites across successes and failures."""
    rng = random.Random(6045)
    source = [Path(__file__).with_name("counted_comprehension.txt").read_text(encoding="utf-8")]
    for kind in ("list", "set", "dict"):
        for arity, arguments in enumerate(("b", "a, b", "a, b, c"), 1):
            for outer in (True, False):
                name = f"{kind}_{arity}_{'outer' if outer else 'inner'}"
                first = arguments if outer else "1, 4"
                second = "i" if outer else arguments
                value = "(i, last := element(j, fail))"
                clauses = f"for i in range({first}) if i > 0 for j in range({second}) if (j + i) % 3"
                expression = {"list": f"[{value} {clauses}]", "set": f"sorted({{{value} {clauses}}})",
                              "dict": f"list({{(i, j): {value} {clauses}}}.items())"}[kind]
                source.append(f"""
def {name}(a, b, c, fail):
    i, j, last = 51, 52, -1
    try:
        print("{name}", {expression}, i, j, last)
    except (ArithmeticError, LookupError, TypeError, ValueError) as exc:
        print("{name}", type(exc).__name__, i, j, last)
""")
                trials = ["1, 5, 1, 1", "False, True, True, -1", "0, Whole(4), 2, -1", "1, 3, 0, -1",
                          "0, Limit(3), 1, -1", "Limit(1), Limit(9), Limit(0), -1", "0, None, 1, -1",
                          "0, -(2**80), 1, -1"]
                for _ in range(20):
                    trials.append(f"{rng.randrange(-2, 6)}, {rng.randrange(-2, 7)}, {rng.randrange(-3, 4)}, {rng.randrange(-1, 4)}")
                rng.shuffle(trials)
                source.extend(f"{name}({args})" for args in trials)
    return "\n".join(source) + "\n"


def test_sweep() -> None:
    if shutil.which("g++") is None:
        return
    from pipeline.build import build
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text(_sweep(), encoding="utf-8")

        def run(*cmd: str) -> str:
            return subprocess.run(cmd, check=True, text=True, capture_output=True, timeout=60,
                                  env=dict(os.environ, PYTHONHASHSEED="0")).stdout

        expected = run(sys.executable, "-P", "-s", str(prog))
        assert len(expected.splitlines()) >= 18 * 28
        emitted: dict[str, str] = {}
        for switch in ("on", "off"):
            with _switch(switch):
                exe = build(prog, "prog.py", notes=False, keep=Path(tmp, "prog.cpp"))
            assert run(str(exe)) == expected
            emitted[switch] = Path(tmp, "prog.cpp").read_text(encoding="utf-8")
        assert "rt::range_here(" not in emitted["off"]
        assert _counters_whole(emitted["on"], emitted["off"]) >= 36


SAMPLE = """
def f(a, b, c):
    return [(i, j, a, b) for i in
            range(a, b, c) if i for j in range(i)]


def h(a):
    return [[j for j in range(i)] for i in range(a)]


g = lambda n: {i: i*n for i in range(n)}
"""


def test_both_clauses() -> None:
    case = next((ROOT / "conformance" / "cases").glob("C-6-45_*.py")).read_text(encoding="utf-8")
    for typed in ("on", "off"):
        on, off = _cpp(SAMPLE, "on", typed), _cpp(SAMPLE, "off", typed)
        assert _counters_whole(on, off) == 5
        assert on.count("rt::range_step(rng0_at, rng0_step, rng0_left)") == 4
        assert "rng0_" not in off and "rt::range_here(" not in off and "rt::range_step(" not in off
        # Fifteen eligible first clauses, plus the inner clauses of forms and generated.
        assert _counters_whole(_cpp(case, "on", typed), _cpp(case, "off", typed)) == 17


def test_the_inner_clause_is_already_an_ordinary_loop() -> None:
    source = "def f(xs):\n    return [j for i in xs if i for j in range(i)]"
    on = _cpp(source, "on")
    assert _counters_whole(on, _cpp(source, "off")) == 1
    assert "rt::range_here(" in on.split("an inlined comprehension")[1]


def test_other_calls_keep_the_iterator() -> None:
    source = """
class Body:
    result = [i for i in range(3)]
print([i for i in range(4)])

def f(n, args):
    yield [i for i in range(n)]
    yield from (i for i in range(n))

def h(n, args):
    return ([i for i in range(*args)], [i for i in range(stop=n)], [i for i in range()],
            [i for i in range(1, 2, 3, 4)], [i for i in iter(range(n))], (i for i in range(n) for j in range(i)))

def named(range):
    return [i for i in range(3)]
"""
    assert _cpp(source, "on") == _cpp(source, "off")


def test_only_the_hidden_iterator_goes_to_the_loop() -> None:
    source = "def f(n):\n    return [i+n for i in range(n)]"
    [(body, k, loads)] = _windows(source)
    call, it, release, cell, entry = body[k:k + 5]
    assert isinstance(call, G.Let) and isinstance(call.op, G.Call)
    assert isinstance(it, G.Let) and isinstance(entry, G.Let) and isinstance(entry.op, G.CallInlined)
    op = entry.op
    code = op.code
    assert control._counted_range(body, k, loads) == 5

    def accepts(changed: G.CallInlined) -> bool:
        window = (*body[:k + 4], dataclasses.replace(entry, op=changed), *body[k + 5:])
        return bool(control._counted_range(window, k, loads))

    assert not accepts(dataclasses.replace(op, it=call.t))
    assert not accepts(dataclasses.replace(op, closure=(it.t,)))
    assert not accepts(dataclasses.replace(op, code=dataclasses.replace(code, meta=())))
    assert not control._counted_range(body, k, frozenset())
    for bad in (G.Let(it.t, G.Iter(call.t)), G.Let(it.t, G.Runtime("other", (call.t,)))):
        assert not control._counted_range((*body[:k + 1], bad, *body[k + 2:]), k, loads)
    assert not control._counted_range((*body[:k + 3], G.Release(it.t), *body[k + 3:]), k, loads)
    i = next(i for i, stmt in enumerate(code.body) if isinstance(stmt, G.Loop))
    load, delete, loop = code.body[i - 2:i + 1]
    assert isinstance(load, G.Let) and isinstance(load.op, G.Load) and isinstance(loop, G.Loop)
    for replacement in ((load, loop), (load, delete, dataclasses.replace(loop, holds=())),
                        (load, delete, dataclasses.replace(loop, body=(*loop.body, G.Let(G.Temp(999), G.ForNext(load.t))))),
                        (load, delete, dataclasses.replace(loop, body=(*loop.body, G.Let(G.Temp(999), G.Iter(load.t))))),
                        (G.Let(G.Temp(999), load.op), load, delete, loop)):
        changed = dataclasses.replace(code, body=(*code.body[:i - 2], *replacement, *code.body[i + 1:]))
        assert not accepts(dataclasses.replace(op, code=changed))


if __name__ == "__main__":
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print("ok", name)
