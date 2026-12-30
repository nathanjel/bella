"""Question 70's cost item: a frame the size of its deepest expression. The emitter names each temporary by a slot
(pipeline/l4/layout.py, `_temp_slots`), a slot being taken again once whatever had it is released, so a function of eighty
statements has the frame of one.

Two things make that safe, and both are held here over every code object of the preludes, the conformance corpus, the
examples and the standard library's modules the closure compiles, each checked where it happens rather than from what the
emitter recorded: wherever a temporary is assigned (each place, for one assigned in two branches), its slot is above the slot
of every temporary live there, but a method load's: its object, made before it, has the slot above it, so that unwinding
lets go of the object first, as CPython's method form does (RL-1208); and but a chained comparison's middle operand's, which
to-anf numbers before the comparison's left operand: its slot is above the older temporaries live there and below the newer
ones, the left operand among them, so that unwinding lets go of the left operand first, as CPython does of the value it
keeps above (RL-1297). So two temporaries live together never share a slot,
and, a region declaring its slots in order, unwinding still lets go of the newest first, a method call's object before its
function and a chain's left operand before its middle one. An augmented store reserves its result below the owner and key the same way.
A generator keeps a slot for each temporary (its slots are the
generator's, and its rows clear them by number). And the frame's size: a function of eighty statements of the same shape has
the slots of one.

Run under pytest or directly: python3 -m pipeline.tests.test_temp_slots [--all]   (--all: every module of the closure)
"""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

from pipeline.closed_world import read_source
from pipeline.l4 import unit
from pipeline.l4 import layout
from pipeline.l1 import grammar as L
from pipeline.l1.frontend import lower
from pipeline.l2 import grammar as G
from pipeline.l2 import wf as wf2
from pipeline.l2.lifetimes import lifetimes
from pipeline.l2.lower import to_l2

ROOT = Path(__file__).resolve().parents[2]
# a few of the standard library's modules the closure compiles, of every shape: long functions, comprehensions, try in loops,
# conditional expressions, with statements, class bodies (all of them with --all)
SOME_LIBRARY = ("json/encoder.py", "json/decoder.py", "re/_parser.py", "re/_compiler.py", "argparse.py", "textwrap.py",
                "_pydecimal.py", "dataclasses.py", "enum.py", "collections/__init__.py", "traceback.py", "pathlib/_local.py")


CHAINS = 100                                     # of 165 on 2026-12-22


class _Check(wf2._Checker):
    """wf2's walk with its lifetimes; at each assignment, the slot against what is live right there."""

    def __init__(self, slots: dict[int, dict[int, int]], pairs: dict[int, dict[int, int]],
                 middles: dict[int, set[int]]) -> None:
        super().__init__(lifetimes=True)
        self.slots = slots
        self.pairs = pairs                       # each code's method loads: the load's temporary, its object's
        self.middles = middles                   # each code's reserved slots, including augmented stores
        self.wrong: list[str] = []
        self.counted = 0
        self.methods = 0
        self.chains = 0
        self.stores: set[tuple[int, int]] = set()

    def stmt(self, code: G.Code, s: G.Stmt, live: set[int], loops: list[wf2._Loop]) -> set[int] | None:
        if isinstance(s, G.Let) and isinstance(s.op, G.InPlace):
            self.stores.add((id(code), s.t.n))
        return super().stmt(code, s, live, loops)

    def define(self, code: G.Code, live: set[int], t: G.Temp) -> None:
        names = self.slots.get(id(code))
        if names:
            self.counted += 1
            mine = names[t.n]
            owner = self.pairs[id(code)].get(t.n)
            if owner in live:                    # the object above its method's function, both live from the load on
                self.methods += 1
                if names[owner] <= mine:
                    self.wrong.append(f"{code.qualname}: method load t{t.n} (slot {mine}) not below its object t{owner} "
                                      f"(slot {names[owner]})")
            if t.n in self.middles[id(code)]:    # above the older ones, below the newer ones: the newest goes first
                if (id(code), t.n) not in self.stores:
                    self.chains += any(a > t.n for a in live)
                clash = sorted(a for a in live if (names[a] >= mine if a < t.n else names[a] <= mine))
            else:
                clash = sorted(a for a in live if names[a] >= mine and not (a == owner and names[a] > mine))
            if clash:
                self.wrong.append(f"{code.qualname}: t{t.n} takes slot {mine} where "
                                  + ", ".join(f"t{a} (slot {names[a]})" for a in clash) + " is live")
        super().define(code, live, t)


def _codes(code: G.Code) -> list[G.Code]:
    out = [code]
    for c in unit._nested_codes(code.body):
        out += _codes(c)
    return out


def _l2(source: str, filename: str) -> G.Module:
    with warnings.catch_warnings():              # the corpus's own invalid escapes (C-8-19), the host's to say, not ours
        warnings.simplefilter("ignore", SyntaxWarning)
        module: G.Module = lifetimes(to_l2(lower(source, filename)))
    wf2.check(module, lifetimes=True)
    return module


def check_module(source: str, filename: str) -> tuple[list[str], int, int, int, int, int] | None:
    """(what is wrong, assignments checked, temporaries, slots, method loads below their objects, chains' middle operands
    below their left ones) of one module; None for a text the compiler refuses (a case of a later milestone), which no
    build compiles."""
    try:
        module = _l2(source, filename)
    except (L.Unsupported, L.DialectError, SyntaxError):
        return None
    walk = layout._LiveAtDefs()
    walk.code(module.code)
    assert not walk.errors, walk.errors
    slots: dict[int, dict[int, int]] = {}
    pairs: dict[int, dict[int, int]] = {}
    middles: dict[int, set[int]] = {}
    temps = used = 0
    for code in _codes(module.code):
        pairs[id(code)] = layout._method_pairs(code.body)
        middles[id(code)] = layout._reserved_temps(code.body)
        if code.kind == "generator":
            continue
        names = layout._temp_slots(code, walk.at.get(id(code), {}))
        slots[id(code)] = names
        temps += len(names)
        used += len(set(names.values()))
    check = _Check(slots, pairs, middles)
    check.code(module.code)
    return [f"{filename}: {w}" for w in check.wrong], check.counted, temps, used, check.methods, check.chains


def sources(everything: bool = False) -> list[Path]:
    out = sorted((ROOT / "runtime" / "prelude").glob("*.py")) + sorted((ROOT / "conformance" / "cases").glob("*.py"))
    out += sorted((ROOT / "pipeline" / "examples").glob("*.py"))
    stdlib = Path(json.__file__).parent.parent
    if everything:
        lock = json.loads((ROOT / "closure.lock.json").read_text(encoding="utf-8"))["modules"]
        out += sorted({stdlib / v["path"] for v in lock.values() if v["status"] == "compiled" and v.get("path")
                       and str(v["path"]).endswith(".py")})          # the lock's paths are the standard library's
    else:
        out += [stdlib / name for name in SOME_LIBRARY]
    return out


def test_a_slot_is_free_and_above_the_live_ones_wherever_a_temporary_is_assigned() -> None:
    wrong: list[str] = []
    counted = methods = chains = 0
    for path in sources():
        result = check_module(read_source(path), path.name)
        if result is not None:
            wrong += result[0]
            counted += result[1]
            methods += result[4]
            chains += result[5]
    assert counted > 100_000, counted                # the walk saw the assignments
    assert methods > 5_000, methods                  # and the method loads, each below its object (RL-1208)
    assert chains > CHAINS, chains                   # and the chains' middle operands, each below its left one (RL-1297)
    assert not wrong, "\n".join(wrong[:30])


def test_a_long_function_has_the_slots_of_one_statement() -> None:
    def text(n: int) -> str:
        lines = ["def f(k: int, a: list[int]) -> int:"]
        lines += [f"    a[{i % 4}] = a[{(i + 1) % 4}] + k * {i + 2} - len(a) if k else -k" for i in range(n)]
        return "\n".join([*lines, "    return f(k + 1, a)", ""])

    def slots(n: int) -> int:
        module = _l2(text(n), "prog.py")
        walk = layout._LiveAtDefs()
        walk.code(module.code)
        f = next(c for c in _codes(module.code) if c.name == "f")
        return len(set(layout._temp_slots(f, walk.at[id(f)]).values()))

    assert slots(80) == slots(1) <= 12, (slots(1), slots(80))


if __name__ == "__main__":
    total: list[str] = []
    seen = temps = used = refused = 0
    for path in sources("--all" in sys.argv):
        result = check_module(read_source(path), path.name)
        if result is None:
            refused += 1
            continue
        total += result[0]
        seen, temps, used = seen + result[1], temps + result[2], used + result[3]
    print("\n".join(total[:50]))
    print(f"{seen} assignments checked, {temps} temporaries in {used} slots, {len(total)} wrong, {refused} texts refused")
