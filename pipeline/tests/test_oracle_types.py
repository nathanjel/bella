"""Phase 2's C1: the oracle's types in L2 (the author's decisions of 2026-12-09, docs/DECISIONS.md).

* the vocabulary (pipeline/typevocab.py): which types are well formed, the subtype rule wf2 uses, and `admits`, which the checking
  mode calls on the program's values and which runs none of the program's code;
* the oracle (pipeline/oracle.py): mypy's types of a program's expressions mapped into the vocabulary and matched to the `ast`
  (nested operators that share a start included), carried through the frontend to L2's temporaries and names;
* wf2's checks of the types, eval2's checking mode (BELLA_CHECK_TYPES), and the build's refusal of a program the checker rejects,
  which the tests' switch (BELLA_ORACLE=off) turns off for their ad-hoc programs.
"""
from __future__ import annotations

import ast
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

from pipeline import oracle
from pipeline.l1.frontend import lower
from pipeline.l2 import grammar as G
from pipeline.l2 import wf as wf2
from pipeline.l2.lifetimes import lifetimes
from pipeline.l2.lower import to_l2
from pipeline.typevocab import Typed, admits, attach, subtype, type_of, well_formed

ROOT = Path(__file__).resolve().parents[2]
_HAVE_CXX = shutil.which("g++") is not None


def _typed(src: str) -> tuple[Path, ast.Module, list[Typed]]:
    tmp = Path(tempfile.mkdtemp(prefix="bella-oracle-"))
    prog = tmp / "prog.py"
    prog.write_text(textwrap.dedent(src), encoding="utf-8")
    typed = oracle.check([(oracle.main_name(prog), prog)], [tmp])[prog]
    tree = ast.parse(prog.read_text(encoding="utf-8"))
    attach(tree, typed)
    return prog, tree, typed


def _types_of(tree: ast.Module) -> dict[str, str]:
    """Each expression's source text and its type (the last such expression's where a text repeats)."""
    return {ast.unparse(n): type_of(n) for n in ast.walk(tree) if isinstance(n, ast.expr)}


def test_the_vocabulary() -> None:
    assert all(well_formed(t) for t in ("object", "int", "NoneType", "list[int]", "dict[str, list[float]]", "tuple[()]",
                                        "tuple[int, str]", "tuple[bytes, ...]", "set[bool]"))
    assert not any(well_formed(t) for t in ("list", "dict[int]", "Foo", "tuple[int, ...][0]", "tuple[..., int]", "int[str]", "x y"))
    assert subtype("bool", "int") and subtype("int", "float") and subtype("bool", "float") and not subtype("float", "int")
    assert subtype("tuple[int, bool]", "tuple[int, ...]") and subtype("tuple[()]", "tuple[str, ...]")
    assert not subtype("tuple[int, ...]", "tuple[int]") and not subtype("object", "int") and subtype("dict[str, int]", "object")
    assert admits("float", 1) and admits("int", True) and not admits("int", 1.0) and not admits("bool", 1)
    assert admits("tuple[int, str]", (1, "a")) and not admits("tuple[int, str]", (1, 2)) and admits("tuple[()]", ())
    assert admits("NoneType", None) and not admits("NoneType", 0) and admits("dict[str, int]", {"a": 1}) and not admits("set[int]", {1.5})


def test_admits_runs_no_code_of_the_program() -> None:
    """The checking mode looks at a value by its class and the built-in types' own methods, whatever a subclass overrides: a
    property for __class__, __getitem__, __iter__, items()."""
    class Sneaky(list[int]):
        @property  # type: ignore[misc]
        def __class__(self) -> type:
            raise AssertionError("ran __class__")

        def __getitem__(self, i: object) -> int:  # type: ignore[override]
            raise AssertionError("ran __getitem__")

        def __iter__(self) -> object:          # type: ignore[override]
            raise AssertionError("ran __iter__")

    class Keys(dict[str, int]):
        def items(self) -> object:             # type: ignore[override]
            raise AssertionError("ran items")

    assert admits("list[int]", Sneaky([1, 2])) and not admits("list[str]", Sneaky([1]))
    assert admits("dict[str, int]", Keys(a=1)) and not admits("str", Sneaky([]))


def test_mypy_types_mapped_into_the_vocabulary() -> None:
    _, tree, _ = _typed('''
        from typing import Literal
        class C:
            pass
        def f(n: int, s: str, xs: list[int], d: dict[str, float], t: tuple[int, str], u: tuple[bytes, ...],
              o: int | None, c: C, lit: Literal[3]) -> None:
            print(n + 1, s.upper(), xs[0], d["k"], t, u, o, c, lit, n > 0, None, 2.5, b"x", {1, 2})
    ''')
    got = _types_of(tree)
    expected = {"n + 1": "int", "s.upper()": "str", "xs[0]": "int", "d['k']": "float", "t": "tuple[int, str]",
                "u": "tuple[bytes, ...]", "o": "object", "c": "__main__.C", "lit": "int", "n > 0": "bool", "2.5": "float",
                "b'x'": "bytes", "{1, 2}": "set[int]", "xs": "list[int]", "d": "dict[str, float]"}
    assert {k: got.get(k) for k in expected} == expected
    assert got["print(n + 1, s.upper(), xs[0], d['k'], t, u, o, c, lit, n > 0, None, 2.5, b'x', {1, 2})"] == "NoneType"


def test_a_programs_classes_in_the_vocabulary() -> None:
    """A plain class of the program's own modules at a module's top level is `__main__.Class` (Question 87: C1's program classes
    brought forward for the methods row, in the thinnest form); a generic, nested, protocol, enum, named tuple class, one with a
    metaclass of its own or a built-in base other than object, and what derives from one, stay `object`. A type admits an
    instance of the class or of one that derives from it, by the names along the value's class's MRO."""
    _, tree, _ = _typed('''
        import enum
        from typing import NamedTuple, Protocol
        class Plain:
            pass
        class Derived(Plain):
            pass
        class Box[T]:
            pass
        class Outer:
            class Inner:
                pass
        class Proto(Protocol):
            def f(self) -> int: ...
        class Colour(enum.Enum):
            RED = 1
        class Pair(NamedTuple):
            a: int
        class Meta(type):
            pass
        class Made(metaclass=Meta):
            pass
        class Number(int):
            pass
        class FromNumber(Number):
            pass
        def f(p: Plain, d: Derived, b: Box[int], i: Outer.Inner, pr: Proto, c: Colour, pa: Pair, m: Made, n: Number,
              fn: FromNumber, ps: list[Plain]) -> None:
            print(p, d, b, i, pr, c, pa, m, n, fn, ps)
    ''')
    got = _types_of(tree)
    expected = {"p": "__main__.Plain", "d": "__main__.Derived", "b": "object", "i": "object", "pr": "object", "c": "object",
                "pa": "object", "m": "object", "n": "object", "fn": "object", "ps": "list[__main__.Plain]"}
    assert {k: got.get(k) for k in expected} == expected
    assert well_formed("__main__.Plain") and well_formed("list[pkg.mod.Plain]") and not well_formed("__main__.Plain[int]")
    assert subtype("__main__.Derived", "__main__.Plain") and not subtype("__main__.Plain", "int") and not subtype("int", "m.C")

    class Plain:
        pass

    class Derived(Plain):
        pass
    Plain.__module__ = Derived.__module__ = "__main__"
    Plain.__qualname__, Derived.__qualname__ = "Plain", "Derived"
    assert admits("__main__.Plain", Derived()) and admits("__main__.Plain", Plain()) and not admits("__main__.Derived", Plain())
    assert not admits("__main__.Plain", 1) and admits("list[__main__.Plain]", [Derived()])


def test_each_check_is_the_same_check() -> None:
    """A second check of one program types it as the first did. With mypy's incremental cache it did not: a module found unchanged
    was not analysed again and had no types (every rerun of a program untyped), and C-7-32's verdict hung on what had passed
    through the cache before (2026-12-09)."""
    prog, _, first = _typed('''
        def f(n: int) -> str:
            return str(n * 2)
        print(f(3))
    ''')
    again = oracle.check([(oracle.main_name(prog), prog)], [prog.parent])[prog]
    assert first == again and sum(t.type != "object" for t in first) >= 5


def test_nested_operators_that_share_a_start() -> None:
    """mypy's end leaves out a closing parenthesis and nested operators share a start: matched by kind, operator, start and
    the order of the ends, each of the four operators gets its own type."""
    _, tree, _ = _typed('''
        def f(y: int, height: int, z: float) -> None:
            print(y * 8192 // (height - 1) - 4096, (y + 1) * z)
    ''')
    got = _types_of(tree)
    assert [got[k] for k in ("y * 8192 // (height - 1) - 4096", "y * 8192 // (height - 1)", "y * 8192", "height - 1")] == ["int"] * 4
    assert (got["(y + 1) * z"], got["y + 1"]) == ("float", "int")


def test_types_reach_l2_and_wf2_holds() -> None:
    prog, _, typed = _typed('''
        def steps(n: int) -> int:
            count = 0
            while n != 1:
                n = n // 2 if n % 2 == 0 else 3 * n + 1
                count += 1
            return count
        names: list[str] = ["a", "b"]
        print(steps(27), names, len(names) > 1, (1, "x"))
    ''')
    module = lifetimes(to_l2(lower(prog.read_text(encoding="utf-8"), str(prog), typed=typed)))
    wf2.check(module, lifetimes=True)
    temps: dict[str, int] = {}
    stores: dict[str, str] = {}

    def walk(x: object) -> None:
        if isinstance(x, G.Let):
            temps[x.t.type] = temps.get(x.t.type, 0) + 1
        if isinstance(x, G.Store) and x.ref.type != G.OBJECT:
            stores[x.ref.id] = x.ref.type
        if isinstance(x, tuple):
            for i in x:
                walk(i)
        elif hasattr(x, "__dataclass_fields__"):
            for f in x.__dataclass_fields__:
                walk(getattr(x, f))
    walk(module.code)
    assert temps.get("int", 0) >= 8 and temps.get("bool", 0) >= 2 and temps.get("list[str]", 0) >= 1, temps
    assert stores == {"count": "int", "n": "int", "names": "list[str]"}, stores
    untyped = lifetimes(to_l2(lower(prog.read_text(encoding="utf-8"), str(prog))))
    seen: set[str] = set()

    def types(x: object) -> None:
        if isinstance(x, G.Temp | G.NameRef):
            seen.add(x.type)
        elif isinstance(x, tuple):
            for i in x:
                types(i)
        elif hasattr(x, "__dataclass_fields__"):
            for f in x.__dataclass_fields__:
                types(getattr(x, f))
    types(untyped.code)
    assert seen == {G.OBJECT}, "a module without the oracle's types is all object"


def _module(*body: G.Stmt) -> G.Module:
    code = G.Code(name="<module>", qualname="<module>", kind="module", params=(), varnames=(), cellvars=(), freevars=(), body=body)
    return G.Module(code)


def _wf2_says(*body: G.Stmt) -> str:
    try:
        wf2.check(_module(*body), lifetimes=False)
    except wf2.WellFormednessError as exc:
        return str(exc)
    return ""


def test_wf2_checks_the_types() -> None:
    t = G.Temp(1, "int")
    assert _wf2_says(G.Let(G.Temp(1, "Foo"), G.Copy(G.Const(1)))).endswith("t1 has type 'Foo', which is no type of the vocabulary "
                                                                             "(pipeline/typevocab.py)")
    assert "Not makes a bool" in _wf2_says(G.Let(G.Temp(1, "str"), G.Not(G.Const(1))))
    assert _wf2_says(G.Let(G.Temp(1, "int"), G.Not(G.Const(1)))) == ""           # a bool is an int
    assert "the tuple made has 1 items" in _wf2_says(G.Let(G.Temp(1, "tuple[int, int]"), G.BuildTuple((G.Const(1),))))
    assert "is given the constant 'a'" in _wf2_says(G.Store(G.NameRef("global", "x", type="int"), G.Const("a")))
    assert "is given t1 of type 'float'" in _wf2_says(G.Let(G.Temp(1, "float"), G.Copy(G.Const(1.5))),
                                                     G.Store(G.NameRef("global", "x", type="int"), G.Temp(1, "float")))
    assert _wf2_says(G.Let(t, G.Copy(G.Const(1))), G.Store(G.NameRef("global", "x", type="float"), t)) == ""
    assert "here and 'int' where it is assigned" in _wf2_says(G.Let(t, G.Copy(G.Const(1))), G.Do(G.Unary("-", G.Temp(1, "str"))))
    assert "loads 'x' of type 'str'" in _wf2_says(G.Let(t, G.Load(G.NameRef("global", "x", type="str"))))


def _eval2(src: str, check: str | None, census: Path | None = None) -> subprocess.CompletedProcess[str]:
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text(textwrap.dedent(src), encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k not in ("BELLA_ORACLE", "BELLA_CHECK_TYPES", "BELLA_TYPES_REPORT")}
        if check is not None:
            env["BELLA_CHECK_TYPES"] = check
        if census is not None:
            env["BELLA_TYPES_REPORT"] = str(census)
        return subprocess.run([sys.executable, str(ROOT / "pipeline" / "l2" / "run.py"), str(prog)], capture_output=True,
                              text=True, check=False, env=env, cwd=tmp)


LIE = '''
    from typing import cast

    def show(v: int) -> None:
        try:
            print(v + 1)
        except BaseException as exc:
            print("caught", type(exc).__name__)

    show(cast(int, "not an int"))
    print("after")
'''


def test_the_checking_mode_holds_each_value_to_its_type() -> None:
    """A cast the program lies with: off, the program runs as CPython runs it; on, the value is refused where the oracle says int,
    and the run fails even when the program catches the refusal; "report" lets it run and says each place."""
    off = _eval2(LIE, None)
    assert (off.returncode, off.stdout) == (0, "caught TypeError\nafter\n")
    on = _eval2(LIE, "1")
    assert on.returncode == 70 and "a str where the oracle's type is int" in on.stderr, on.stderr
    report = _eval2(LIE, "report")
    assert report.stdout == "caught TypeError\nafter\n" and "a str where the oracle's type is int" in report.stderr
    with tempfile.TemporaryDirectory() as tmp:          # the census's file (tools/eval1_corpus.py --level 2): stderr is the program's
        census = Path(tmp, "census")
        counted = _eval2(LIE, "report", census)
        assert (counted.stdout, counted.stderr) == ("caught TypeError\nafter\n", "")
        assert census.read_text(encoding="utf-8").splitlines() == [   # the cast's value, then the parameter's load in show
            "prog.py: <module>, line 10: a str where the oracle's type is int", "prog.py: show, line 6: a str where the oracle's type is int"]
    fine = _eval2('''
        def mean(xs: list[float]) -> float:
            return sum(xs) / len(xs)
        print(mean([1, 2.5]), {k: len(k) for k in ("ab", "c")}, [n * 2 for n in range(3)], (1, "a"), None)
    ''', "1")
    assert (fine.returncode, fine.stdout) == (0, "1.75 {'ab': 2, 'c': 1} [0, 2, 4] (1, 'a') None\n"), fine.stderr


def test_the_build_refuses_what_the_checker_rejects() -> None:
    """The input contract (design section 2; C1's 5A): a program the checker rejects is not built, naming the checker's errors;
    under the tests' switch it is built, untyped, as every ad-hoc program of the test suite is."""
    if not _HAVE_CXX:
        return
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text("def f(x):\n    return x + 1\nprint(f(2))\n", encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k != "BELLA_ORACLE"}
        refused = subprocess.run([sys.executable, str(ROOT / "pipeline" / "build.py"), "--run", str(prog)], capture_output=True,
                                 text=True, check=False, env=env, cwd=tmp)
        assert refused.returncode == 70 and "the type checker rejects the program" in refused.stderr, refused.stderr
        assert "Function is missing a type annotation  [no-untyped-def]" in refused.stderr
        built = subprocess.run([sys.executable, str(ROOT / "pipeline" / "build.py"), "--run", str(prog)], capture_output=True,
                               text=True, check=False, env={**env, "BELLA_ORACLE": "off"}, cwd=tmp)
        assert (built.returncode, built.stdout) == (0, "3\n"), built.stderr


def test_type_facts_are_the_same_cold_and_warm() -> None:
    """The type facts a build used (the author's slice, refinement B, 2026-12-09) are written beside the binary: each module of
    the program's own and the typed places of its L2. A build whose units were all made anew (cold), the same build again
    (warm: the helper's unit from the cache, with the facts kept beside it), and one after the cached units are gone write the
    same facts."""
    if not _HAVE_CXX:
        return
    import uuid
    from pipeline.closed_world import namespace_of
    helper = f"facts_helper_{uuid.uuid4().hex[:12]}"           # a module no other build has made a unit of
    lowered = ROOT / "build" / "compiled" / "lowered"
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, f"{helper}.py").write_text(textwrap.dedent('''
            def total(n: int) -> int:
                out = 0
                for i in range(n):
                    out += i % 7
                return out
        '''), encoding="utf-8")
        prog = Path(tmp, "prog.py")
        prog.write_text(f"from {helper} import total\n\nnames: list[str] = ['a']\nprint(total(10), names)\n", encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k != "BELLA_ORACLE"}

        def facts() -> str:
            built = subprocess.run([sys.executable, str(ROOT / "pipeline" / "build.py"), str(prog)], capture_output=True, text=True,
                                   check=False, env=env, cwd=tmp)
            assert built.returncode == 0, built.stderr
            exe = Path(built.stdout.strip().splitlines()[-1])
            return (exe.parent / "prog.facts").read_text(encoding="utf-8")

        cold = facts()
        warm = facts()
        units = sorted(lowered.glob(namespace_of(helper).replace("::", "_") + "-*"))
        assert any(u.suffix == ".facts" for u in units), units
        for unit in units:
            unit.unlink()
        again = facts()
    assert cold == warm == again
    assert f"module {helper}\n" in cold and "  total, line 3: local out: int\n" in cold and "module __main__\n" in cold, cold


def test_the_compilers_sources_compile_without_a_warning() -> None:
    """A script the runners start (pipeline/l1/run.py, python program.py's stand-in) is compiled at each run, and a warning the
    compiler gives of its text goes to the program's stderr: C1's `return` in a `finally` block (PEP 765's SyntaxWarning in 3.15)
    put one into every eval1 case's stderr (2026-12-09). Every source of the compiler and its tools compiles silently."""
    import warnings
    noisy: list[str] = []
    for f in sorted([*(ROOT / "pipeline").rglob("*.py"), *(ROOT / "tools").rglob("*.py"), *(ROOT / "conformance").glob("*.py")]):
        with warnings.catch_warnings(record=True) as said:
            warnings.simplefilter("always")
            compile(f.read_text(encoding="utf-8"), str(f), "exec")
        noisy += [f"{f.relative_to(ROOT)}: {w.message}" for w in said]
    assert not noisy, noisy


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("ok")
