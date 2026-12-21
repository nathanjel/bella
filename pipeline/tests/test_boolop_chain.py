"""Which `and`s are a chained comparison's (review A75, RL-1267; C-2-06).

CPython threads the jump of an `and` or `or` that is an operand of another: the operand that decided the inner one decides
the outer one too and its truth is asked once. A chained comparison is no `and` of the program's (its links jump on a truth
of their own), so its value is asked again by an `and` or `or` around it. The frontend writes a chain as an `and` and marks
it (`L.BoolOp.chain`); a mark lost on the way would thread a chain. So: every `and` a chain makes carries the mark wherever
the chain stands, and no `and` or `or` of the program's does.

Run under pytest or directly: python3 -m pipeline.tests.test_boolop_chain
"""
from __future__ import annotations

import dataclasses
from collections.abc import Iterator

from pipeline.l1 import grammar as L
from pipeline.l1.frontend import lower

CHAINS = '''
import functools


def plain(a: int, b: int, c: int) -> object:
    return a < b < c


def longer(a: int, b: int, c: int, d: int) -> object:
    return a < b <= c != d


def default(a: int, b: int, c: object = 1 < 2 < 3) -> object:
    return c


@functools.lru_cache(maxsize=1 < 2 < 3)
def decorated(a: int) -> object:
    return [a < x < 9 for x in range(3)], {x: a < x < 9 for x in range(3)}, {a < x < 9 for x in range(3)}


def more(a: int, b: int, c: int) -> object:
    f = lambda x: a < x < c
    g = (a < x < c for x in range(3))
    text = f"{a < b < c}"
    kept = (v := a < b < c)
    picked = (a < b < c) if a else (c < b < a)
    return f, g, text, kept, picked, [a < b < c][0], (a < b < c,), not (a < b < c)


class Body:
    held = 1 < 2 < 3

    def method(self, a: int) -> object:
        match a:
            case 1:
                return 0 < a < 2
        return 0 < a < 1 < 2


value = 1 < 2 < 3
'''

PROGRAMS = '''
def plain(a: object, b: object, c: object) -> object:
    return a and b or c


def more(a: object, b: object, c: object, d: object) -> object:
    f = lambda x: (a or x) and c
    g = ((a and x) or d for x in range(3))
    text = f"{a and b and c}"
    kept = (v := (a or b) or c)
    return f, g, text, kept, [a and (b or c)][0], not (a and b), (a or b) if c else (c and d)


class Body:
    held = (1 and 2) or 3

    def method(self, a: object, b: object) -> object:
        return (a or b) and (b or a)


value = (1 or 2) and 3
'''


def walk(x: object) -> Iterator[object]:
    """Every node below `x`: the fields of each dataclass, and the items of each tuple and list."""
    if dataclasses.is_dataclass(x) and not isinstance(x, type):
        yield x
        for f in dataclasses.fields(x):
            yield from walk(getattr(x, f.name))
    elif isinstance(x, (tuple, list)):
        for item in x:
            yield from walk(item)


def values(source: str) -> list[L.BoolOp]:
    """The `and`s and `or`s that are values: a condition's are of truths (`type` bool) and nothing asks them again."""
    return [e for e in walk(lower(source, "unit.py")) if isinstance(e, L.BoolOp) and e.type != "bool"]


def test_a_chains_ands_are_marked_wherever_it_stands() -> None:
    found = values(CHAINS)
    assert len(found) == 22, len(found)          # one for each link after the first
    assert all(e.chain and e.op == "and" for e in found), [(e.line, e.chain) for e in found if not e.chain]


def test_the_programs_own_are_not() -> None:
    found = values(PROGRAMS)
    assert len(found) == 22, len(found)
    assert not any(e.chain for e in found), [(e.line, e.op) for e in found if e.chain]


if __name__ == "__main__":
    test_a_chains_ands_are_marked_wherever_it_stands()
    test_the_programs_own_are_not()
    print("ok")
