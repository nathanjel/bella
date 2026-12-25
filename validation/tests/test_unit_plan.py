"""Question 111, step 7. Damage the exact records supplied to the printer."""
from __future__ import annotations

from dataclasses import replace
from itertools import product
from unittest.mock import patch

import pytest

from pipeline import build
from pipeline.l4 import body as B, unit as U
from pipeline.l4.operations import Arg, H
from validation.unit import InvalidUnit, check


def plan(source: str, namespace: str = "bella::m_main", *, prelude: bool = False,
         mode: str = "exec", refuse: tuple[tuple[str, str], ...] = ()) -> tuple[U.Inputs, U.Unit]:
    real = U.unit
    results = []

    def capture(inputs: U.Inputs) -> U.Unit:
        result: U.Unit = real(inputs)
        results.append((inputs, result))
        return result

    with patch.dict("os.environ", BELLA_CHECK_LAYOUT="on", BELLA_ENTRIES="on"), patch.object(U, "unit", capture):
        build.to_cpp(source, "units.py", namespace, mode=mode, prelude=prelude, refuse=refuse)
    (pair,) = results
    return pair


def reject(pair: tuple[U.Inputs, U.Unit], *wrong: U.Unit) -> None:
    inputs, good = pair
    check(inputs, good)
    for bad in wrong:
        with pytest.raises(InvalidUnit):
            check(inputs, bad)


def change(u: U.Unit, old: U.Function, new: U.Function) -> U.Unit:
    return replace(u, functions=tuple(new if f is old else f for f in u.functions))


def test_resume() -> None:
    pair = plan("""def f(it):
    for x in it:
        try:
            yield x
            return x
        finally:
            yield from it
""")
    _, u = pair
    f = u.functions[1]
    steps = f.body.steps
    for name in ("resume-case", "save-frame-line", "return-unless-end", "keep-recording", "escape-row", "cancel-any"):
        i = next(i for i, s in enumerate(steps) if isinstance(s, B.Action) and s.kind == name)
        a = steps[i]
        assert isinstance(a, B.Action)
        for damaged in (steps[:i] + steps[i+1:], (*steps[:i-1], a, steps[i-1], *steps[i+1:]),
                        (*steps[:i], replace(a, number=True), *steps[i+1:])):
            reject(pair, change(u, f, replace(f, body=replace(f.body, steps=damaged))))


@pytest.mark.parametrize("suspend,exit_", tuple(product(("", "yield x"), ("return x", "raise x from None", "break", "continue"))))
def test_transfers(suspend: str, exit_: str) -> None:
    pair = plan(f"""def f(xs):
    for x in xs:
        try:
            {suspend}
            {exit_}
        except Exception as e:
            print(e)
        finally:
            print(x)
    else:
        return 2
""")
    _, u = pair
    f = u.functions[1]
    for i, s in enumerate(f.body.steps):
        if isinstance(s, B.Action) and (s.args or s.kind in ("turn", "dispatch", "match", "clear", "if-ended")):
            steps = (*f.body.steps[:i], replace(s, args=(), number=-1), *f.body.steps[i+1:])
            reject(pair, change(u, f, replace(f, body=replace(f.body, steps=steps))))


def test_frames() -> None:
    pair = plan("""def f(x, /, y=1, *a, z='z', **kw):
    class C:
        v = x
    return C
""")
    _, u = pair
    top, f, cls = u.functions
    frame = f.frame
    param, *rest = frame.params
    entry, = f.entries
    at = next(i for i, e in enumerate(entry.actions) if e.kind in ("frame", "marked"))
    delayed = (*entry.actions[:at], *entry.actions[at+1:], entry.actions[at])
    reject(pair, change(u, f, replace(f, frame=replace(frame, params=(replace(param, kind="keyword-only"), *rest)))),
           change(u, f, replace(f, entries=(replace(entry, actions=delayed),))),
           change(u, f, replace(f, frame=replace(frame, slots=(frame.slots[0] ^ 1, *frame.slots[1:])))),
           change(u, cls, replace(cls, frame=replace(cls.frame, namespace="fast"))))
    make = next(s for s in top.body.steps if isinstance(s, B.Apply) and s.row.helper is H.FUNCTION)
    bad = replace(make, row=replace(make.row, args=make.row.args[:2] + make.row.args[3:]))
    reject(pair, change(u, top, replace(top, body=replace(top.body, steps=tuple(
        bad if s is make else s for s in top.body.steps)))))


def test_unit() -> None:
    pair = plan("""def f(x):
    return x.alpha, -0.0, 0.0, (123456789123456789123, (b'a\\0', 'b\\0')), 2j
def g():
    return {1, 2, 3}
""")
    _, u = pair
    top, f, g = u.functions
    i = next(i for i, x in enumerate(u.pool) if x.kind == "float")
    other = replace(u.pool[i], digits=("0x1.0000000000000p+0",))
    reject(pair, replace(u, functions=(top, f)), replace(u, functions=(top, g, f)),
           replace(u, functions=(*u.functions, replace(f, symbol="code_other"))),
           change(u, g, replace(g, symbol=f.symbol)),
           change(u, f, replace(f, record=replace(f.record, flags=True))),
           replace(u, prototypes=u.prototypes[1:]), replace(u, names=(("other", u.names[0][1]), *u.names[1:])),
           replace(u, pool=(*u.pool[:i], other, *u.pool[i+1:])))


@pytest.mark.parametrize("mode", ["exec", "eval"])
def test_staged(mode: str) -> None:
    pair = plan("a + b", "bella::staged_compile_x", mode=mode)
    _, ordinary = plan("a + b", mode=mode)
    _, staged = pair
    assert staged.globals is None
    reject(pair, replace(staged, globals=ordinary.globals), replace(staged, functions=ordinary.functions))
    pair = plan("lambda a: a", "bella::staged_first", mode=mode)
    _, first = pair
    _, second = plan("lambda b: b", "bella::staged_second", mode=mode)
    f = first.functions[1]
    reject(pair, change(first, f, replace(f, frame=second.functions[1].frame)))


def test_split_retry() -> None:
    with patch.dict("os.environ", BELLA_TYPED="on"):
        pair = plan("def rec(x):\n    return rec(x)\n")
    _, u = pair
    f = u.functions[1]
    wrapper, split = f.entries
    guard, retry, *rest = split.actions
    assert guard.kind == "parameters" and retry.kind == "split-retry"
    for bad in ((retry, guard, *rest), (guard, replace(retry, names=(wrapper.signature.symbol, "x")), *rest)):
        reject(pair, change(u, f, replace(f, entries=(wrapper, replace(split, actions=bad)))))
    tree, = f.fragments
    reject(pair, change(u, f, replace(f, fragments=(tree[1:],))))


def test_state() -> None:
    name = next(n for n in sorted(build.prelude_state()) if n.isidentifier())
    pair = plan(f"def f(x): return x.{name}", prelude=True)
    _, u = pair
    f = u.functions[1]
    steps = tuple(replace(s, row=replace(s.row, helper=H.GETATTR)) if isinstance(s, B.Apply)
                  and s.row.helper is H.STATE_GET else s for s in f.body.steps)
    reject(pair, change(u, f, replace(f, body=replace(f.body, steps=steps))))


def test_literal_sweep() -> None:
    pair = plan(r"""def f():
    return (0.0, -0.0, 1e500, -1e500, 2j, b'a\0', 'b\0', '\ud800', 123456789123456789123, (1, 2))
def g():
    return {'z', 'a', 't', 'b'}
""")
    _, u = pair
    assert {"float", "complex", "bytes", "sized", "codepoints", "int", "tuple"} <= {x.kind for x in u.pool}
    for i, lit in enumerate(u.pool):
        bad = (replace(lit, digits=(*lit.digits, "1")) if lit.digits else
               replace(lit, data=lit.data + b"\0") if lit.data else replace(lit, items=lit.items[::-1]))
        reject(pair, replace(u, pool=(*u.pool[:i], bad, *u.pool[i+1:])))
    g = u.functions[-1]
    folded = next(s for s in g.body.steps if isinstance(s, B.Apply) and s.row.helper is H.FOLDED)
    items, = folded.row.args
    assert not isinstance(items, Arg)
    wrong = replace(folded, row=replace(folded.row, args=(items[::-1],)))
    reject(pair, change(u, g, replace(g, body=B.Body(tuple(wrong if s is folded else s for s in g.body.steps)))))


def test_entry_sweep() -> None:
    pair = plan("""class Read:
    def __getitem__(self, i):
        return self.data[i]
def g(a, /, b=1, *args, c=None, **kw):
    yield [a + x for x in range(b)]
def f(é, truth1, pyA, errno):
    return lambda: (é, truth1, pyA, errno)
""")
    _, u = pair
    for f in u.functions:
        for i, entry in enumerate(f.entries):
            for j in range(len(entry.actions)):
                missing = replace(entry, actions=(*entry.actions[:j], *entry.actions[j+1:]))
                reject(pair, change(u, f, replace(f, entries=(*f.entries[:i], missing, *f.entries[i+1:]))))


def test_checked_path() -> None:
    real = U.unit

    def missing(src: U.Inputs) -> U.Unit:
        result: U.Unit = real(src)
        return replace(result, functions=())

    with patch.dict("os.environ", BELLA_CHECK_LAYOUT="on"), patch.object(U, "unit", missing):
        with pytest.raises(InvalidUnit):
            build.to_cpp("pass", "stage.py", "bella::staged_xyz")
    with patch.dict("os.environ", BELLA_CHECK_LAYOUT="on"), patch("validation.unit.check", side_effect=RecursionError):
        with pytest.raises(RuntimeError, match="unit checker"):
            build.to_cpp("pass", "stage.py", "bella::staged_xyz")


def test_unroll() -> None:
    pair = plan("def f(x):\n    a, *b, c = x\n    return b")
    _, u = pair
    f = u.functions[1]
    steps = f.body.steps
    i = next(i for i, s in enumerate(steps) if isinstance(s, B.Action) and s.kind == "unpacked")
    for j in (i, i+1):
        reject(pair, change(u, f, replace(f, body=B.Body((*steps[:j], steps[j+1], steps[j], *steps[j+2:])))))


def test_literal_identity() -> None:
    from pipeline.backend.cpp import Emitter
    from pipeline.l2 import grammar as G, wf

    nan = float("nan")
    pair = plan("pass")
    m = pair[0].module
    values = (nan, nan, float("nan"), -0.0, 0.0, 1 << 15000, frozenset((1, 2)))
    body = tuple(G.Do(G.Copy(G.Const(x))) for x in values) + (G.Return(G.Const(None)),)
    module = replace(m, code=replace(m.code, body=body))
    wf.check(module, lifetimes=True)
    inputs = U.Planner(module, "bella::m_test", "literals.py").inputs()
    u = U.unit(inputs)
    check(inputs, u)
    assert len(u.pool) == 5
    assert "rt::unsupported_constant(" in Emitter(u).emit()
    for i, lit in enumerate(u.pool):
        reject((inputs, u), replace(u, pool=(*u.pool[:i], replace(lit, digits=("0x1",)), *u.pool[i+1:])))


def test_code_order_and_symbols() -> None:
    pair = plan("""try:
    def f(): return a.b_
except Exception:
    def f(): return a.b
else:
    def f(): return a.b__
finally:
    def f(): return a._b
""")
    _, u = pair
    assert tuple(f.record.first for f in u.functions[1:]) == (2, 6, 8, 4)
    for f in u.functions:
        reject(pair, change(u, f, replace(f, path=(*f.path, True))),
               change(u, f, replace(f, record=replace(f.record, shown=not f.record.shown))))


def test_literal_tokens() -> None:
    import ast

    from pipeline.backend.cpp import c_bytes, c_string

    octets = bytes(range(256))
    assert ast.literal_eval("b" + c_bytes(octets)) == octets
    for name in ("", "a\0b", "é?\\", "中文", "\ud800\udfff", "𐀀", "".join(map(chr, octets))):
        assert ast.literal_eval("b" + c_string(name)).decode("utf-8", "surrogatepass") == name


def test_printer_input() -> None:
    from dataclasses import fields, is_dataclass

    from pipeline.backend.cpp import Emitter

    def inspect(value: object) -> None:
        assert not type(value).__module__.startswith(("pipeline.l2.", "pipeline.l3.", "pipeline.typevocab"))
        if isinstance(value, tuple):
            for x in value:
                inspect(x)
        elif isinstance(value, dict):
            inspect(tuple(value.items()))
        elif is_dataclass(value):
            for field in fields(value):
                inspect(getattr(value, field.name))

    _, u = plan("""def f(n):
    x = []
    for i in range(n):
        x.append('a')
    return x
def g(x):
    try:
        yield from f(x)
    except Exception as e:
        raise e from None
""")
    inspect(u)
    text = Emitter(u).emit()
    with patch.dict("os.environ", BELLA_TYPED="invalid", BELLA_CHECK_LAYOUT="invalid", BELLA_SEQ_END="invalid"), \
            patch.object(U, "header_macros", side_effect=AssertionError):
        assert Emitter(u).emit() == text


def test_unplanned_operation_has_no_printer_fallback() -> None:
    from pipeline.l1.grammar import Unsupported
    from pipeline.l2 import grammar as G

    class Unplanned(G.Op):
        pass

    inputs, _ = plan("print(1)")
    src, control = inputs.controls[id(inputs.module.code)]
    code = src.context.code
    i = next(i for i, s in enumerate(code.body) if isinstance(s, G.Let))
    source = replace(code, body=(*code.body[:i], G.Do(Unplanned()), *code.body[i+1:]))
    rows = {p: r for p, r in src.operations.rows.items() if p != ("body", i)}
    forged = replace(src, context=replace(src.context, code=source), operations=replace(src.operations, rows=rows))
    with pytest.raises(Unsupported, match="Unplanned"):
        B.Lower(forged, control, {}).build()


def test_genexpr_public_parameters() -> None:
    pair = plan("g = (y for y in ())")
    _, unit = pair
    _, gen = unit.functions
    frame = gen.frame
    iterable, iterator = frame.params
    assert iterable.public == ".0" and iterator.name.startswith("_loopit")
    assert iterator.public is None
    _, factory = gen.entries
    binding, = (a for a in factory.actions if a.kind == "factory-arguments")
    assert binding.names == (iterable.name, iterator.name)
    assert frame.names == (".0", "y")
    assert frame.slots == (0, 2)
    assert gen.record.positional == 1
    leaked = replace(frame, names=(".0", iterator.name, "y"))
    reject(pair, change(unit, gen, replace(gen, frame=leaked)),
           change(unit, gen, replace(gen, record=replace(gen.record, positional=2))))


def test_double_region_stream() -> None:
    with patch.dict("os.environ", BELLA_DOUBLE_LOCALS="on", BELLA_FLOAT_WORDS="on", BELLA_VIEWS="off"):
        pair = plan("""def f(x, y, it):
    for i in it:
        z = x * 2.0
        y = z - y
        x = abs(y)
        x /= 2.0
        x = x ** 0.5
        z = -x
        flag = x < 1.0
        if y >= 0.5:
            print(flag)
        print(x)
""")
    _, u = pair
    f = u.functions[1]
    steps = f.body.steps

    def damage(*changed: B.Instruction) -> None:
        reject(pair, change(u, f, replace(f, body=B.Body(changed))))

    kinds = set()
    guards = set()
    for i, a in enumerate(steps):
        if not isinstance(a, B.Action) or not a.kind.startswith("double-"):
            continue
        kinds.add(a.kind)
        damage(*steps[:i], *steps[i+1:])
        if a.kind == "double-entry":
            for j, guard in enumerate(a.args):
                guards.add(guard.mode)
                damage(*steps[:i], replace(a, args=a.args[:j] + a.args[j+1:]), *steps[i+1:])
        elif a.kind in ("double-arith", "double-truth", "double-bool"):
            damage(*steps[:i], replace(a, items=a.items[:1] + a.items[1:][::-1]), *steps[i+1:])
        elif a.kind in ("double-div-fit", "double-pow-fit"):
            damage(*steps[:i], replace(a, items=a.items[::-1]), *steps[i+1:])
        elif a.kind == "double-label":
            damage(*steps[:i], steps[i+1], a, *steps[i+2:])
        elif a.kind == "double-publish" and a.items[0] == "z":
            read = next(j for j, b in enumerate(steps) if j > i and isinstance(b, B.Action) and b.kind == "double-load")
            damage(*steps[:i], *steps[i+1:read+1], a, *steps[read+1:])
        elif a.kind == "double-goto" and a.items == ("after",):
            # Extend the fast arm by the first ordinary statement.
            damage(*steps[:i], steps[i+2], *steps[i:])
    assert guards == {"input", "output", "builtin-abs"}
    assert {"double-entry", "double-arith", "double-fit", "double-restore", "double-label", "double-publish",
            "double-abs", "double-release", "double-goto", "double-div-fit", "double-pow-fit", "double-negate",
            "double-truth", "double-bool"} <= kinds


def test_doc_length() -> None:
    pair = plan('def f(): "é\\0b"\ndef g(): "abc"\n')
    _, u = pair
    _, f, g = u.functions
    assert f.record.doc_length == 4 and g.record.doc_length is None
    reject(pair, change(u, f, replace(f, record=replace(f.record, doc_length=None))),
           change(u, f, replace(f, record=replace(f.record, doc_length=3))),
           change(u, g, replace(g, record=replace(g.record, doc_length=3))))


def test_local_status_stream() -> None:
    with patch.dict("os.environ", BELLA_LOCAL_RAISE="on"):
        pair = plan("""def f(x, y):
    try:
        raise x[y].error from y
    except LookupError as e:
        print(e)
    try:
        raise x
    except TypeError:
        pass
""")
    _, u = pair
    fn = u.functions[1]
    steps = fn.body.steps
    kinds = set()
    for i, a in enumerate(steps):
        if not isinstance(a, B.Action) or not (a.kind.startswith("local-") or a.kind == "propagate"):
            continue
        kinds.add(a.kind)
        for replacement in ((), (replace(a, path=()),), (replace(a, args=(Arg("unset"),)),)):
            bad = B.Body((*steps[:i], *replacement, *steps[i+1:]))
            reject(pair, change(u, fn, replace(fn, body=bad)))
    assert kinds == {"local-handlers", "local-catch", "local-subscript", "local-getattr",
                     "local-raise", "local-cause", "propagate"}


@pytest.mark.parametrize("body", ["return x", "if x: yield x", "return await x"])
def test_async_unit(body: str) -> None:
    pair = plan(f"async def f(x):\n    {body}")
    _, u = pair
    f = u.functions[1]
    resume, factory = f.entries
    assert (resume.signature.kind, factory.signature.kind) == ("resume", "factory")
    assert f.record.flags & 0x3a0 == (512 if "yield" in body else 128)
    old = replace(factory, signature=replace(factory.signature, kind="ordinary"))
    reject(pair, change(u, f, replace(f, body=B.Body(()))), change(u, f, replace(f, entries=(old,))),
           change(u, f, replace(f, record=replace(f.record, flags=3))))
    for entry in f.entries:
        for index, action in enumerate(entry.actions):
            stale = replace(action, kind="make" if action.kind.startswith("make-") else
                            "frame" if action.kind == "captured-frame" else "stop")
            damaged = replace(entry, actions=(*entry.actions[:index], stale, *entry.actions[index+1:]))
            reject(pair, change(u, f, replace(f, entries=tuple(damaged if e is entry else e for e in f.entries))))
    for index, step in enumerate(f.body.steps):
        if isinstance(step, B.Action) and step.kind in ("poll", "case", "pending", "resume", "finish", "escape-row", "install-await", "delegate-step"):
            reject(pair, change(u, f, replace(f, body=B.Body(f.body.steps[:index] + f.body.steps[index+1:]))))



@pytest.mark.parametrize("source", [
    "def f(a, b=1):\n    return a\n",
    "def f(a, *rest, key=None):\n    return a\n",
    "def f(a):\n    def g():\n        return a\n    return g\n",
    "class C:\n    def f(self, a, /, *, b):\n        return a\n",
])
def test_refused_entry(source: str) -> None:
    """A function the manifest refuses binds its call before it stops, so that a bad call raises what CPython raises: the
    stop follows the binding in the function's entry, and the validator takes it nowhere else (RL-1493)."""
    pair = plan(source, refuse=(("C.f" if source.startswith("class") else "f", "the words of the stop"),))
    _, u = pair
    (f,) = [x for x in u.functions if any(a.kind == "stop" for e in x.entries for a in e.actions)]
    (entry,) = [e for e in f.entries if any(a.kind == "stop" for a in e.actions)]
    kinds = [a.kind for a in entry.actions]
    stop = kinds.index("stop")
    bind = next(i for i, k in enumerate(kinds) if k.startswith("rt::bind"))
    assert bind < stop
    moved = (*entry.actions[:bind], entry.actions[stop], *entry.actions[bind:stop], *entry.actions[stop + 1:])
    dropped = (*entry.actions[:stop], *entry.actions[stop + 1:])
    reject(pair, *(change(u, f, replace(f, entries=tuple(replace(entry, actions=acts) if e is entry else e for e in f.entries)))
                   for acts in (moved, dropped)))
