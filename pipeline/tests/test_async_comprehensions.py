"""PEP 709 in a suspending frame. Compare complete runs or compilation errors."""
from itertools import product
from pathlib import Path
from textwrap import indent

import pytest

from pipeline.l1.frontend import lower
from pipeline.tests.test_async_define import PY, legs, run

HERE = Path(__file__).with_name("async_comprehensions")
CLAUSES = {
    "async": ("x", "async for x in source(kind)"),
    "later": ("x + y", "for x in source(kind) async for y in stream()"),
    "inner": ("x + y", "async for x in source(kind) for y in [1, 2]"),
    "two": ("x + y", "async for x in source(kind) async for y in stream()"),
    "filter": ("x", "for x in source(kind) if await Token(x > 1)"),
    "element": ("await Token(x)", "for x in source(kind)"),
    "outer": ("x", "for x in await Token(source(kind))"),
    "iterable": ("y", "for x in source(kind) for y in await Token([x])"),
}
SHADOWS = {
    "none": ("", "'none'"),
    "local": ("x = 20", "x"),
    "cell": ("x = 30\ndef read(): return x", "read()"),
    "global": ("global x", "x"),
}
SHAPES = [f"{kind}_{clause}" for kind, clause in product(("list", "set", "dict"), CLAUSES)] + ["dict_value"]


def syntax(text: str) -> None:
    with pytest.raises(SyntaxError) as ref:
        compile(text, "<test>", "exec")
    with pytest.raises(SyntaxError) as got:
        lower(text)
    assert (type(got.value), got.value.msg, got.value.lineno) == (type(ref.value), ref.value.msg, ref.value.lineno)


def sweep(shape: str) -> str:
    kind, clause = shape.split("_")
    element, tail = CLAUSES["element" if clause == "value" else clause]
    pair = f"{element}: x" if clause != "value" else f"x: {element}"
    expr = {"list": f"[{element} {tail}]", "set": f"{{{element} {tail}}}", "dict": f"{{{pair} {tail}}}"}[kind]
    factories, runs = [], []
    for shadow, (start, read) in SHADOWS.items():
        # A syntax error precedes source selection and driving. Check each
        # rejected scope once for all twenty runtime combinations.
        for prefix in ("", "def unused():\n", "class C:\n", "f = lambda: "):
            if prefix.endswith("\n"):
                syntax(prefix + indent(f"{start}\nresult = {expr}", "    "))
            elif prefix:
                syntax(f"{start}\n{prefix}{expr}")
            else:
                syntax(f"{start}\nresult = {expr}")
        for context in ("async", "generator", "nested", "genexpr"):
            name = f"work_{context}_{shadow}"
            call = f"{name}(kind)"
            if context in ("generator", "genexpr"):
                call = f"consume({call})"
            if context == "genexpr":
                head = f"def {name}(kind):"
                body = f"{start}\ng = ({expr} for _ in [0])\nprint('outer', {read})\nreturn g"
            else:
                head = f"async def {name}(kind):"
                value = f"[{expr} for _ in [0]][0]" if context == "nested" else expr
                action = f"yield {value}" if context == "generator" else f"report({value})"
                body = (f"{start}\ntry:\n    {action}\nexcept Exception as exc:\n    error(exc)\n"
                        f"finally:\n    print('outer', {read})")
            factories.append(head + "\n" + indent(body, "    "))
            runs.append(f"print('#', {name!r}, kind, op)\ndrive({call}, op)")
    return (HERE / "sweep.txt").read_text().replace("FACTORIES", "\n".join(factories)).replace(
        "        RUNS", indent("\n".join(runs), " " * 8))


@pytest.mark.parametrize("name", [*SHAPES, "scopes", "lifetime", "captures", "trace", "nested", "bindings", "generator"])
def test_async_comprehensions(name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BELLA_ORACLE", "off")
    monkeypatch.setenv("BELLA_CHECK_LAYOUT", "on")
    src = tmp_path / "prog.py"
    src.write_text(sweep(name) if name in SHAPES else (HERE / f"{name}.txt").read_text())
    want = run([*PY, str(src)])
    assert want[0] == 0 and not want[2], want
    if name in SHAPES:
        assert want[1].count("# ") == 4 * 4 * 5 * 4
    for cmd in legs(src):
        assert run(cmd) == want, cmd


@pytest.mark.parametrize("text", [
    "async def f():\n    return [(yield x) async for x in xs]",
    "async def f():\n    return {x: (yield x) for x in xs}",
    "def unused():\n    return [\n        y for y in await source()]",
    "def unused():\n    return [\n        [y async for y in xs] for x in xs]",
    "async def f():\n    class C:\n        out = {await f() for x in xs}",
    "async def f():\n    return lambda: [x async for x in xs]",
])
def test_syntax(text: str) -> None:
    syntax(text)
