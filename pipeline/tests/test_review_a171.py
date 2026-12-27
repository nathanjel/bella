"""A171. Empty names and source positions in suspending comprehensions."""
import ast
import re
from itertools import product
from pathlib import Path
from textwrap import indent

import pytest

from pipeline.tests.test_async_define import PY, legs, run

HERE = Path(__file__).with_name("review_a171")
KINDS = ("list", "set", "dict", "gen")
FIRST = {"async": "async for x in source()", "outer": "for x in await Token([1])", "element": "for x in [1]"}


def expression(kind: str, element: str, clauses: list[str], multiline: bool = False) -> str:
    left, right = {"list": ("[", "]"), "set": ("{", "}"), "dict": ("{", "}"), "gen": ("(", ")")}[kind]
    if multiline:
        return "\n".join([left, *("    " + item for item in [element, *clauses]), right])
    return left + " ".join([element, *clauses]) + right


def bindings(kind: str, first: str) -> str:
    cases = []
    for scope, where in product(("local", "lambda", "def", "free", "global", "walrus"),
                                ("condition", "later", "element", "deleted")):
        name = f"work_{scope}_{where}"
        setup = {"def": "def read(): return y", "lambda": "read = lambda: y", "free": "nonlocal y",
                 "global": "global y", "local": "", "walrus": "def read(): return y"}[scope]
        # Only a later target can be read before its first assignment. For
        # element reads use the unbound enclosing name. A walrus binds there too.
        shadow = scope in ("local", "lambda", "def") and where in ("condition", "later")
        if shadow or where == "deleted" or scope == "free":
            setup += "\ny = 37"
        if where == "deleted" or scope == "free":
            setup += "\ndel y"
        elif not shadow:
            setup += "\nif False: y = 37"
        value = "x" if shadow else "y"
        if scope == "lambda":
            value = f"({value}, lambda: y)"
        if scope == "walrus":
            value = f"({value}, (y := x))"
        if first == "element":
            value = f"await Token({value})"
        if kind == "dict":
            value = "x: " + value
        clauses = [FIRST[first]]
        if where == "condition":
            clauses.append("if y")
        if where == "later":
            clauses.append("for z in [y]")
        if shadow:
            clauses.append("for y in [2]")
        expr = expression(kind, value, clauses)
        if kind == "gen":
            expr = f"next({expr})" if first == "outer" else f"await anext({expr})"
        snapshot = "print('after')" if kind == "gen" else "print('after', 'y' in locals())"
        body = f"""{setup}
try:
    raise LookupError
except LookupError:
    try:
        {expr}
    except NameError as exc:
        error(exc)
{snapshot}
try:
    print(y)
except NameError as exc:
    error(exc)
try:
    del y
except NameError as exc:
    error(exc)"""
        if scope in ("lambda", "def", "walrus"):
            body += "\ntry: read()\nexcept NameError as exc: error(exc)"
        outside = "y = 9" if scope == "free" else "pass"
        cases.append(f"def outer():\n    {outside}\n    async def {name}():\n{indent(body, ' ' * 8)}\n"
                     f"    print('#', {name!r})\n    drive({name}())\nouter()")
    return (HERE / "bindings.txt").read_text().replace("CASES", "\n".join(cases))


def lines(kind: str, *, uncaught: bool = False) -> str:
    definitions, runs = [], []
    for generator, multi in product((False, True), repeat=2):
        name = f"work_{int(generator)}_{int(multi)}"
        warn = "warnings.warn('element', stacklevel=1) if mode == 'warning' else "
        value = warn + "check('element', y)"
        if kind == "dict":
            value = "check('key', x):" + ("\n        " if multi else " ") + warn + "check('value', y)"
        clauses = ["async for x in Source('a')", "if check('condition', x)",
                   "async for y in check('later', Source('b'))", "if check('second', y)"]
        expr = expression(kind, value, clauses, multi)
        body = f"result = {expr}"
        if kind == "gen":
            body += "\nprint(result.ag_code.co_firstlineno)\nawait anext(result)"
        if generator:
            body += "\nyield 1"
        definitions.append(f"async def {name}():\n" + indent(body, "    "))
        call = name + "()" + (".asend(None)" if generator else "")
        modes = [a + b for a, b in product("ab", ("get", "next", "invalid", "throw", "await"))]
        modes += ["condition", "later", "second", *(["key", "value"] if kind == "dict" else ["element"])]
        if uncaught:
            runs.append(f"if sys.argv[1] == {name!r}:\n    mode = 'anext'\n    {call}.send(None)")
        else:
            runs.append(f"print({name}.__code__.co_firstlineno)\nfor mode in {modes!r}:\n"
                        f"    print('#', {name!r}, mode)\n    drive({call})\n"
                        f"mode = 'warning'\nwith warnings.catch_warnings(record=True) as rec:\n"
                        f"    warnings.simplefilter('always')\n    drive({call})\n    print('warning', rec[0].lineno)")
    return (HERE / "lines.txt").read_text().replace("DEFINITIONS", "\n".join(definitions)).replace("RUNS", "\n".join(runs))


def entries(out: str) -> list[object]:
    # Eval1 also reports interpreter frames. Compare the source frame at
    # entry and the genexpr where present, in both traceback APIs.
    rows: list[object] = []
    for line in out.splitlines():
        if " [" not in line:
            rows.append(line)
            continue
        error, _, data = line.partition(" [")
        trace, numbers = data.split("] [")
        frames = ast.literal_eval("[" + trace + "]")
        positions = ast.literal_eval("[" + numbers)
        seen: dict[str, tuple[int, int]] = {}
        for (fn, lineno), number in zip(frames, positions, strict=True):
            if fn.startswith("work") or fn == "<genexpr>":
                seen.setdefault(fn, (lineno, number))
        rows.append((error, seen))
    return rows


@pytest.mark.parametrize(("kind", "first"), list(product(KINDS, FIRST)))
def test_names(kind: str, first: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BELLA_ORACLE", "off")
    src = tmp_path / "prog.py"
    src.write_text(bindings(kind, first))
    want = run([*PY, str(src)])
    assert want[0] == 0 and not want[2] and want[1].count("# ") == 24
    for cmd in legs(src):
        assert run(cmd) == want


@pytest.mark.parametrize("kind", [*KINDS, "protocol", "snapshot"])
def test_lines(kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BELLA_ORACLE", "off")
    src = tmp_path / "prog.py"
    src.write_text(lines(kind) if kind in KINDS else (HERE / f"{kind}.txt").read_text())
    want = run([*PY, str(src)])
    assert want[0] == 0 and not want[2]
    for i, cmd in enumerate(legs(src)):
        got = run(cmd)
        if i == 0 and kind != "snapshot":
            assert got[0] == 0 and not got[2]
            assert entries(got[1]) == entries(want[1])
        else:
            assert got == want


@pytest.mark.parametrize("kind", KINDS)
def test_uncaught(kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BELLA_ORACLE", "off")
    src = tmp_path / "prog.py"
    monkeypatch.setenv("BELLA_EVAL1_TRACEBACK", "1")
    src.write_text(lines(kind, uncaught=True))
    pattern = r'File ".*?", line (\d+), in (\S+)'

    def frames(stderr: str, leg: int) -> list[tuple[str, str]]:
        # The evaluator launchers include their own frames in debug mode.
        return [(line, fn) for line, fn in re.findall(pattern, stderr)
                if leg == 2 or fn.startswith("work_") or fn == "<genexpr>" or leg == 1 and fn in ("<module>", "__anext__", "check")]

    commands = legs(src)
    for generator, multi in product(range(2), repeat=2):
        name = f"work_{generator}_{multi}"
        want = run([*PY, str(src), name])
        assert want[0] == 1 and frames(want[2], 0)
        for i, cmd in enumerate(commands):
            got = run([*cmd, name])
            assert got[:2] == want[:2]
            assert frames(got[2], i) == frames(want[2], i)
