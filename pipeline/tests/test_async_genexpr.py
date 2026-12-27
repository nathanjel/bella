"""Generator expression construction, suspension and cleanup against CPython 3.15.2."""
from pathlib import Path
from textwrap import indent

import pytest

from pipeline.l1.frontend import lower
from pipeline.tests.test_async_define import PY, legs, run

HERE = Path(__file__).with_name("async_genexpr")
SHAPES = {
    "async": "(x async for x in SOURCE)",
    "later": "(x + y for x in SOURCE async for y in stream(end))",
    "inner": "(x + y async for x in SOURCE for y in [1, 2])",
    "two": "(x + y async for x in SOURCE async for y in stream(end))",
    "filter": "(x for x in SOURCE if await identity(x))",
    "element": "(await identity(x) for x in SOURCE)",
    "outer": "(x for x in await identity(SOURCE))",
    "iterable": "(y for x in SOURCE for y in await identity([x]))",
}
CONTEXTS = {
    "async": ("async def factory():\n    return EXPR", "finish(factory())"),
    "def": ("def ordinary():\n    return EXPR", "ordinary()"),
    "module": ("", "EXPR"),
    "class": ("", "class C:\n    item = EXPR\nfinish(drive(C.item, op, end))"),
    "lambda": ("", "(lambda: EXPR)()"),
    "nested": ("", "[EXPR for _ in [0]][0]"),
}


def sweep(shape: str) -> tuple[str, int]:
    factories, runs = [], []
    expr = SHAPES[shape].replace("SOURCE", "source(kind, end)")
    for context, (factory, use) in CONTEXTS.items():
        if context != "class":
            use = f"finish(drive({use}, op, end))"
        factory = factory.replace("EXPR", expr)
        use = use.replace("EXPR", expr)
        source = f"{factory}\n{use}\n"
        try:
            compile(source, "<test>", "exec")
        except SyntaxError as ref:
            with pytest.raises(SyntaxError) as got:
                lower(source)
            assert (type(got.value), got.value.msg, got.value.lineno) == (type(ref), ref.msg, ref.lineno)
            continue
        factories.append(factory)
        runs.append(f'print("#", {context!r}, kind, op, end)\ntry:\n{indent(use, "    ")}\nexcept Exception as exc:\n    error(exc)')
    template = (HERE / "sweep.txt").read_text()
    text = template.replace("FACTORIES", "\n".join(factories)).replace("            RUNS", indent("\n".join(runs), " " * 12))
    return text, len(runs) * 5 * 7 * 3


@pytest.mark.parametrize("name", [*SHAPES, "scopes", "lifetime", "nested", "errors"])
def test_async_genexpr(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.setenv("BELLA_ORACLE", "off")
    monkeypatch.setenv("BELLA_CHECK_LAYOUT", "on")
    src = tmp_path / "prog.py"
    if name in SHAPES:
        text, count = sweep(name)
    else:
        text, count = (HERE / f"{name}.txt").read_text(), 0
    src.write_text(text)
    want = run([*PY, str(src)])
    assert want[0] == 0 and not want[2], want
    assert want[1].count("# ") == count
    for cmd in legs(src):
        assert run(cmd) == want, cmd


@pytest.mark.parametrize("body", [
    "def unused():\n    return (x for x in\n            await xs())",
    "g = (x for x in\n     await xs())",
    "class C:\n    g = (x for x in await xs())",
    "g = lambda: (x for x in await xs())",
    "def unused():\n    return [x async for x in xs]",
    "class C:\n    g = ((y := x) async for x in xs)",
])
def test_genexpr_syntax(body: str) -> None:
    with pytest.raises(SyntaxError) as ref:
        compile(body, "<test>", "exec")
    with pytest.raises(SyntaxError) as got:
        lower(body)
    assert (type(got.value), got.value.msg, got.value.lineno) == (type(ref.value), ref.value.msg, ref.value.lineno)
