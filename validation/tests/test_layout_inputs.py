"""Malformed witnesses at the boundary between L2 and the checked printer."""
from __future__ import annotations

import inspect
import os
from collections.abc import Iterator
from dataclasses import fields, is_dataclass, replace
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from pipeline import build
from pipeline.l1.grammar import Unsupported
from pipeline.l2 import grammar as G
from pipeline.l4 import layout as L
from tools import emitted_text
from validation import layout as V
from validation.tests.test_layout_plan import _accepted, _function


def _damage(value: Any) -> Iterator[Any]:
    """One edit, including keys that Python would merge if inserted over the original."""
    if type(value) is int:
        yield float(value)
        if value in (0, 1):
            yield bool(value)
    elif type(value) is bool:
        yield int(value)
    elif is_dataclass(value) and not isinstance(value, type):
        for f in fields(value):
            for wrong in _damage(getattr(value, f.name)):
                yield replace(value, **{f.name: wrong})
    elif isinstance(value, dict):
        for k, v in value.items():
            rest = value.copy()
            del rest[k]
            for bad_key in _damage(k):
                try:
                    hash(bad_key)
                except TypeError:  # a list, possibly inside a composite key
                    continue
                yield {**rest, bad_key: v}
            for wrong in _damage(v):
                yield {**rest, k: wrong}
    elif isinstance(value, tuple):
        yield list(value)
        if all(isinstance(s, str) for s in value):
            yield "".join(value)
        if value:
            yield (*value, value[0])
        for i, member in enumerate(value):
            for wrong in _damage(member):
                yield (*value[:i], wrong, *value[i + 1:])
    elif isinstance(value, frozenset):
        yield set(value)
        for member in value:
            for wrong in _damage(member):
                if not isinstance(wrong, list):
                    yield (value - {member}) | {wrong}


@pytest.mark.parametrize("body", [
    "return a(b, k=c)",
    "try:\n    a[0] = a[1] = b()\nexcept Exception as e:\n    b[0] = b[1] = c()\nfinally: c()",
    "if a and b: return a+b",
    "for i in a:\n    try:\n        b[0] = b[(yield i)] = c()\n    except Exception: yield b\n    finally: c()",
])
def test_shapes(body: str) -> None:
    c = _function(body, marks=True)
    cuts = frozenset({0})
    p = _accepted(c, cuts)
    paths = V.CodePaths(c)
    for wrong in _damage(p):
        with pytest.raises(V.InvalidLayout):
            V.check(c, wrong, cuts, paths)


def test_native_try_types_and_sources() -> None:
    class Name(str):
        pass

    class Names(tuple[str, ...]):
        pass

    c = _function("try:\n    a[0] = a[1] = b()\nexcept Exception as e:\n    b[0] = b[1] = c()\nfinally: c()")
    p = _accepted(c)
    path, entry = next(iter(p.native.items()))
    handler, = entry.before_delete
    assert handler and entry.to_handlers and entry.to_finally
    for wrong in (replace(entry, to_handlers=Names(entry.to_handlers)),
                  replace(entry, to_finally=tuple(map(Name, entry.to_finally))),
                  replace(entry, before_delete=(Names(handler),)),
                  replace(entry, before_delete=(tuple(map(Name, handler)),))):
        assert wrong == entry
        with pytest.raises(V.InvalidLayout, match="native"):
            V.check(c, replace(p, native={path: wrong}), frozenset(), V.CodePaths(c))
    # A consistent omission from all lists must still disagree with the L2 stores.
    with pytest.raises(V.InvalidLayout, match="native"):
        V.check(c, replace(p, native={path: L.NativeTry((), (), ((),))}), frozenset(), V.CodePaths(c))


def test_barrier_source() -> None:
    c = _function("return a+b", marks=True)
    cuts = frozenset({2})
    p = _accepted(c, cuts)
    missing = replace(p, barriers=frozenset())
    with pytest.raises(TypeError):
        inspect.signature(V.check).bind(c, missing, paths=V.CodePaths(c))
    with pytest.raises(V.InvalidLayout):
        V.check(c, missing, cuts, V.CodePaths(c))
    for bad in (-1, len(c.body) + 1, True):
        with pytest.raises(V.InvalidLayout):
            V.check(c, replace(p, barriers=frozenset({bad})), frozenset({bad}), V.CodePaths(c))


@pytest.mark.parametrize("damage", ["prefix", "sibling", "slot"])
def test_checked_printer(damage: str) -> None:
    source = "def g(a): return a\ndef f(tTrue): return bool(tTrue)\nprint(f(0))\n"
    original = L.layout
    paths: dict[str, L.Path] = {}

    def corrupt(c: G.Code, cuts: frozenset[int], *, code_path: L.Path) -> L.Layout:
        p = original(c, cuts, code_path=code_path)
        paths[c.name] = code_path
        if c.name != "f":
            return p
        if damage == "slot":
            n = next(n for n, slot in p.slots.items() if slot == 1)
            return replace(p, slots={**p.slots, n: True})
        return replace(p, code_path=paths["g"] if damage == "sibling" else ("body", 999))

    with patch.dict(os.environ, BELLA_CHECK_LAYOUT="on"), patch.object(L, "layout", corrupt):
        with pytest.raises(V.InvalidLayout):
            build.to_cpp(source, "collision.py", "bella::m_main")


@pytest.mark.parametrize("error", [RecursionError(), SyntaxError(), Unsupported("plant")])
def test_checker_failure(error: Exception) -> None:
    with patch.dict(os.environ, BELLA_CHECK_LAYOUT="on"), patch.object(V, "check", side_effect=error):
        with pytest.raises(RuntimeError, match="layout checker") as failure:
            build.to_cpp("pass", "plant.py", "bella::staged_plant")
        assert failure.value.__cause__ is error


def test_staged_and_archive_failures(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BELLA_CHECK_LAYOUT", "on")
    monkeypatch.setattr(build, "BUILD", tmp_path)
    program = tmp_path / "plant.py"
    program.write_text("exec('pass')")
    key = ("__main__:1", "", "pass", "plant.py", "exec", 0, -1, None, -1)
    made = dict(confined=[], compiled={}, texts={("__main__:1", "exec", "pass"): (None, 0)},
                warnings={}, failures={}, parsed={}, refused={}, unstaged={})
    with patch.object(V, "check", side_effect=RecursionError("plant")):
        with pytest.raises(RuntimeError, match="layout checker"):
            build._compile_row(key, ("ok", compile("pass", "plant.py", "exec")), {}, ())
        with patch.object(build, "_program_artefact", return_value=made):
            with pytest.raises(RuntimeError, match="layout checker"):
                build.staged_tables(program, [])
        with pytest.raises(RuntimeError, match="layout checker"):
            emitted_text.emit(("case", program, b'{"types": {}, "own": []}'))
