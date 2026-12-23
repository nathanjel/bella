"""Question 111, step 4. Change one decision in an accepted production plan."""
from __future__ import annotations

from dataclasses import replace
from itertools import product
from textwrap import indent
from typing import Any
from unittest.mock import patch

import pytest

from pipeline import build
from pipeline.l4 import control as C
from validation.control import InvalidControl, check
from validation.tests.test_layout_inputs import _damage


def plans(body: str, **settings: str) -> list[tuple[C.Inputs, C.Plan]]:
    source = "def f(a, b, c):\n" + indent(body, "    ") + "\n"
    results = []
    real = C.control

    def capture(inputs: C.Inputs) -> C.Plan:
        result: C.Plan = real(inputs)
        if inputs.context.code.kind == "function":
            results.append((inputs, result))
        return result

    env = dict(BELLA_CHECK_LAYOUT="on", BELLA_TYPED="off", BELLA_COUNTED="on", BELLA_IS_IN="on",
               BELLA_TRUTHS="on", BELLA_VIEWS="off")
    with patch.dict("os.environ", env | settings), patch.object(C, "control", capture):
        build.to_cpp(source, "control.py", "bella::m_main")
    for inputs, result in results:
        check(inputs, result)
    return results


def nodes[T](p: C.Plan, kind: type[T]) -> list[T]:
    return [n for b in p.blocks.values() for n in b.nodes if isinstance(n, kind)]


def change(p: C.Plan, old: object, new: Any) -> C.Plan:
    return replace(p, blocks={k: replace(b, nodes=tuple(new if n is old else n for n in b.nodes))
                              for k, b in p.blocks.items()})


def reject(inputs: C.Inputs, p: C.Plan, old: Any, *bad: Any) -> None:
    for n in bad:
        with pytest.raises(InvalidControl):
            check(inputs, change(p, old, n))


@pytest.mark.parametrize("op,mode", tuple(product(("<", "<=", ">", ">=", "==", "!=", "is", "is not", "in", "not in"),
                                            ("on", "off"))))
def test_fusion(op: str, mode: str) -> None:
    (inputs, p), = plans(f"if a {op} b: return c", BELLA_TRUTHS=mode)
    f, = nodes(p, C.Fusion)
    assert len(f.hit.drops) == 2
    reject(inputs, p, f, replace(f, op="bogus"), replace(f, modes=f.modes[:1]),
           replace(f, hit=replace(f.hit, writes=None)), replace(f, miss=replace(f.miss, writes=None)))
    for field in ("hit", "miss"):
        arm = getattr(f, field)
        for coverage in (arm.cover[:-1], (*arm.cover, arm.cover[-1]), arm.cover[::-1]):
            reject(inputs, p, f, replace(f, **{field: replace(arm, cover=coverage)}))
        reject(inputs, p, f, replace(f, **{field: replace(arm, drops=arm.drops[::-1])}))
    if f.kind != "identity":
        # Skip the user truth hook while still releasing the comparison result.
        reject(inputs, p, f, replace(f, miss=replace(f.miss, run=(*f.miss.run[:-2], f.miss.run[-1]))))


def test_cover_join_and_ordinary_region() -> None:
    (inputs, p), = plans("return b(a) if a else c(a)")
    t, = nodes(p, C.Test)
    assert t.join
    reject(inputs, p, t, replace(t, join=()), replace(t, value=t.value + 1), replace(t, kind="end"))
    key = ("body", t.at, "body")
    b = p.blocks[key]
    indices = tuple(range(len(b.nodes)))
    assert indices and all(type(n) is int for n in b.nodes)
    region = C.Region(0, indices)
    wrapped = replace(p, blocks=p.blocks | {key: replace(b, nodes=(region,))})
    check(inputs, wrapped)
    for wrong in (indices[:-1], indices + indices, indices[::-1]):
        reject(inputs, wrapped, region, replace(region, ordinary=wrong))
    for block in (replace(b, owns=True), replace(b, nodes=b.nodes[:-1]), replace(b, nodes=b.nodes * 2)):
        with pytest.raises(InvalidControl):
            check(inputs, replace(p, blocks=p.blocks | {key: block}))


def test_loop_edges() -> None:
    for body in ("if b: continue\nif c: break", "try:\n    b()\nfinally:\n    c()"):
        (inputs, p), = plans("for i in a:\n" + indent(body, "    ") + "\nelse: return b")
        loop, = nodes(p, C.Loop)
        assert loop.turn == "increment" and loop.holds
        reject(inputs, p, loop, replace(loop, holds=()), replace(loop, otherwise=False),
               replace(loop, turn="none"), replace(loop, turn="body"))
        step, = nodes(p, C.Use)
        reject(inputs, p, step, replace(step, iterator=step.iterator + 1))
        for jump in nodes(p, C.Jump):
            reject(inputs, p, jump, replace(jump, drops=jump.drops + loop.holds),
                   replace(jump, run_else=not jump.run_else))
            if jump.drops:
                reject(inputs, p, jump, replace(jump, drops=()))
        with pytest.raises(InvalidControl):
            check(inputs, replace(p, entry_look=False))
    (inputs, p), = plans("for i in a:\n    for j in b: return c")
    ret = next(j for j in nodes(p, C.Jump) if j.kind == "return")
    assert len(ret.drops) == 2
    reject(inputs, p, ret, replace(ret, drops=ret.drops[::-1]))


def test_counter_and_child() -> None:
    (inputs, p), (child, sub) = plans("for i in range(10, a, -2): b(i)\nreturn [i for i in range(a)]")
    first, second = nodes(p, C.Count)
    for count, other in ((first, second), (second, first)):
        reject(inputs, p, count, replace(count, load=other.load), replace(count, at=other.at),
               replace(count, hit=count.hit[:-1]), replace(count, miss=count.miss[::-1]),
               replace(count, drops=()), replace(count, use=other.use),
               replace(count, words=other.words), replace(count, signs=()), replace(count, limit=1 << 63))
    assert first.signs == (-1,)
    reject(inputs, p, first, replace(first, signs=(1,)))
    call, step = nodes(p, C.Use)
    assert second.child and call.words and sub.incoming == second.child
    reject(inputs, p, call, replace(call, words=step.words), replace(call, words=replace(call.words, fields=("on", "step", "at", "left"))))
    reject(inputs, p, second, replace(second, child=None), replace(second, child=replace(second.child, iterator=999)))
    receive, = nodes(sub, C.Receive)
    reject(child, sub, receive, replace(receive, miss=receive.miss[:1]))
    with pytest.raises(InvalidControl):
        check(child, replace(sub, incoming=None))
    # A stretch starting before the load must not swallow the receive.
    b = sub.blocks["body",]
    pos = b.nodes.index(receive)
    wrapped = C.Region(0, tuple(range(receive.at + 2)))
    with pytest.raises(InvalidControl):
        check(child, replace(sub, blocks=sub.blocks | {("body",): replace(b, nodes=(wrapped, *b.nodes[pos+1:]))}))
    reject(inputs, p, first, replace(first, bounds=second.bounds),
           replace(first, drops=first.drops[::-1]), replace(first, miss=first.miss * 2))
    reject(inputs, p, step, replace(step, words=None))
    for key, block in p.blocks.items():
        if step in block.nodes:
            with pytest.raises(InvalidControl):
                check(inputs, replace(p, blocks=p.blocks | {key: replace(block, nodes=(step, *block.nodes))}))


def test_splice_and_exact_types() -> None:
    (inputs, p), = plans("if a is b: c()\nx = []\nfor i in range(a): x.append(i % 3)\nreturn x", BELLA_TYPED="on")
    s, = p.splices
    f, = nodes(p, C.Fusion)
    with pytest.raises(InvalidControl):
        check(inputs, replace(p, splices=(replace(s, miss=((f.at + 1, "wrong"),)),)))
    with pytest.raises(InvalidControl):
        check(inputs, replace(p, splices=()))
    # Even if the splice and its label agree, a label inside the window
    # cannot be entered. Supply the bad cut on both sides of the interface.
    fragment, = inputs.fragments
    start, miss, end = fragment.boundaries
    moved = replace(miss, at=f.at+1)
    crossed = replace(inputs, fragments=(replace(fragment, boundaries=(start, moved, end)),))
    with pytest.raises(InvalidControl, match="resume inside"):
        check(crossed, replace(p, splices=(replace(s, miss=((moved.at, moved.label),)),)))
    for wrong in _damage(p):
        with pytest.raises(InvalidControl):
            check(inputs, wrong)


def test_checker_failure() -> None:
    with patch.dict("os.environ", BELLA_CHECK_LAYOUT="on"), patch("validation.control.check", side_effect=RecursionError):
        with pytest.raises(RuntimeError, match="control checker"):
            build.to_cpp("pass", "control.py", "bella::m_main")
