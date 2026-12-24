"""The runtime library keyed by its members (review A59's throughput items, the author's A of 2026-12-12): each member's object
is kept by what makes it, so an edit of one source compiles that one, and a pipeline edit lowers the preludes again but
compiles only those whose text changed; the library is the archive of its members in D5's order, with no debug information
unless BELLA_KEEP_DEBUG asks for it."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from pipeline import build as B

ROOT = Path(__file__).resolve().parents[2]


def test_a_members_key_holds_its_text_what_it_includes_its_flags_and_compiler(monkeypatch: pytest.MonkeyPatch) -> None:
    key = B._member_key(b"int x;", (b"header",), ["-O2"], "g++", "c++26")
    assert B._member_key(b"int y;", (b"header",), ["-O2"], "g++", "c++26") != key
    assert B._member_key(b"int x;", (b"another header",), ["-O2"], "g++", "c++26") != key
    assert B._member_key(b"int x;", (b"header",), ["-O1"], "g++", "c++26") != key
    monkeypatch.setattr(B, "_compiler_identity", lambda cxx: b"g++ 99.0.0 another-target")
    assert B._member_key(b"int x;", (b"header",), ["-O2"], "g++", "c++26") != key


def test_the_runtimes_units_may_include_every_header_beside_them() -> None:
    held = B._runtime_headers()
    for h in [*sorted(B.INCLUDE.rglob("*.hpp")), *B.INCLUDED, *B.VENDORED_H]:
        assert h.read_bytes() in held, h
    assert any(h.suffix == ".inc" for h in B.INCLUDED) and B.VENDORED_H


def test_a_preludes_key_holds_the_slot_names_and_not_the_other_preludes(monkeypatch: pytest.MonkeyPatch) -> None:
    first = B.PRELUDE[0][0]
    key = B._prelude_key(first)
    monkeypatch.setattr(B, "prelude_state", lambda: frozenset({"a_name_no_prelude_declares"}))
    assert B._prelude_key(first) != key
    monkeypatch.undo()
    monkeypatch.setattr(B, "header_macros", lambda: frozenset({"A_MACRO"}))
    assert B._prelude_key(first) != key
    monkeypatch.undo()
    assert B._prelude_key(first) == key
    assert B._prelude_key(B.PRELUDE[1][0]) != key


def test_a_preludes_key_holds_each_internal_switch(monkeypatch: pytest.MonkeyPatch) -> None:
    """A prelude is lowered by the passes a program's module is (to_cpp), so what a switch changes in a module it changes in
    a prelude: the key of the kept text holds each switch away from its default, or the first build to lower a prelude would decide
    what every later build of the other setting links (review A77, RL-1274). Held for each switch of the table by itself,
    for the kept file's place, and on a prelude's own text for switches whose passes reach a prelude's code."""
    first = B.PRELUDE[0][0]
    for name, _ in B.SWITCH_NAMES:
        monkeypatch.delenv(name, raising=False)
    key, kept = B._prelude_key(first), B._kept_prelude(first)
    assert len(B.SWITCH_NAMES) == len(B.SWITCHES)
    seen = {key}
    for name, on in B.SWITCH_NAMES:
        default = name != "BELLA_CHECK_LAYOUT"
        assert on() is default
        monkeypatch.setenv(name, "off" if default else "on")
        assert on() is not default
        assert B._prelude_key(first) not in seen, name
        assert B._kept_prelude(first) != kept and B._kept_prelude(first).name == kept.name, name
        seen.add(B._prelude_key(first))
        monkeypatch.delenv(name)
        assert B._prelude_key(first) == key
    source = "def f(xs):\n    total = 0\n    for i in range(len(xs)):\n        total = total + xs[i]\n    return total\n"
    # Include a view whose bound test survives definite assignment.
    source += "def maybe(flag):\n    if flag: x = 1\n    return x + 1\n"
    source += "def scale(x, xs):\n    for _ in xs: x *= 0.5\n    return x\n"
    texts: dict[str, str] = {}
    for name in ("", "BELLA_VIEWS", "BELLA_COUNTED", "BELLA_BOUND", "BELLA_DOUBLE_LOCALS"):
        if name:
            monkeypatch.setenv(name, "off")
        texts[name] = B.to_cpp(source, "<bella prelude sample.py>", "bella::prelude_sample", prelude=True)
        if name:
            monkeypatch.delenv(name)
    assert "rt::bound(" in texts[""] and "rt::bound(" not in texts["BELLA_VIEWS"]
    assert texts["BELLA_BOUND"].count("rt::bound(") > texts[""].count("rt::bound(")
    assert "rt::range_here(" in texts[""] and "rt::range_here(" not in texts["BELLA_COUNTED"]
    assert "Obj::float_fits(" in texts[""] and "Obj::float_fits(" not in texts["BELLA_DOUBLE_LOCALS"]


def test_an_annotate_units_key_holds_each_internal_switch(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The entry points of a module's annotate functions are lowered by the passes the module is (to_cpp) and kept under
    build/compiled/entries: the kept text's key holds each switch away from its default and whether the typed paths are, or the first
    build to lower them decides what a build of the other setting links (review A82, RL-1282: lowered with the entries on
    and asked again with them off, the kept text came back, and the other way round). Held for each switch by the kept
    file, and for the entries' switch by the text, in both orders."""
    source = "def f(a: int, b: 'list[int]') -> int:\n    return a\n"
    for name, _ in B.SWITCH_NAMES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("BELLA_TYPED", raising=False)

    def unit() -> str:
        _, cpp = B.annotate_entries(source, "prog.py", "bella::annotate_m_prog")
        assert cpp is not None
        return cpp

    def kept(folder: Path) -> set[str]:
        return {p.name for p in (folder / "entries").iterdir()}

    for first in ("on", "off"):
        folder = tmp_path / first
        monkeypatch.setattr(B, "BUILD", folder)
        texts: dict[str, str] = {}
        for way in (first, "off" if first == "on" else "on", first):
            if way == "off":
                monkeypatch.setenv("BELLA_ENTRIES", "off")
            texts.setdefault(way, unit())
            assert unit() == texts[way]                       # warm: what this setting lowered, not the other's
            monkeypatch.delenv("BELLA_ENTRIES", raising=False)
        assert "rt::bind_here(" in texts["on"] and "rt::bind_here(" not in texts["off"], first
        assert len(kept(folder)) == 2, first
    folder = tmp_path / "each"
    monkeypatch.setattr(B, "BUILD", folder)
    unit()
    for count, name in enumerate([name for name, _ in B.SWITCH_NAMES] + ["BELLA_TYPED"], start=2):
        monkeypatch.setenv(name, "on" if name == "BELLA_CHECK_LAYOUT" else "off")
        unit()
        monkeypatch.delenv(name)
        assert len(kept(folder)) == count, name


def test_a_modules_kept_text_and_a_binarys_key_hold_each_internal_switch(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The other two readers of the switches (`_ways`): the key of a module's kept text (lowered_unit) and the key of
    what is linked (_link_key). A test of the table and of `_ways` alone passes with a reader that left them out (review
    A84), so each is asked: for each switch by itself, the same objects and library have another link key, and a module
    lowered with the switch on and asked for with it off is lowered again and kept beside the first, each setting's text
    returned warm in either order; and for the views' switch the two texts differ where its pass writes."""
    if shutil.which("g++") is None:
        return                                   # a kept text's key holds the compiler's identity
    for name, _ in B.SWITCH_NAMES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(B, "BUILD", tmp_path)
    source = "def f(xs: list[int]) -> int:\n    total = 0\n    for x in xs:\n        total = total + x\n    return total\n"
    source += "def maybe(flag: bool) -> int:\n    if flag: x = 1\n    return x + 1\n"
    objs, lib = [tmp_path / "a-1.o", tmp_path / "b-2.o"], tmp_path / "lib-3" / "libbella.a"

    def unit() -> str:
        return B.lowered_unit(source, "prog.py", "m_prog")

    def kept() -> int:
        return sum(1 for p in (tmp_path / "lowered").iterdir() if p.suffix == ".cpp")

    link, text = B._link_key(objs, lib, [], "exact"), unit()
    assert kept() == 1 and unit() == text
    for count, (name, _) in enumerate(B.SWITCH_NAMES, start=2):
        monkeypatch.setenv(name, "on" if name == "BELLA_CHECK_LAYOUT" else "off")
        assert B._link_key(objs, lib, [], "exact") != link, name
        off = unit()
        assert kept() == count and unit() == off, name
        if name == "BELLA_BOUND":
            assert off.count("rt::bound(") > text.count("rt::bound(")
        if name == "BELLA_VIEWS":
            assert "rt::bound(" in text and "rt::bound(" not in off
        monkeypatch.delenv(name)
        assert B._link_key(objs, lib, [], "exact") == link and unit() == text and kept() == count, name


def test_the_library_has_no_debug_information_unless_asked() -> None:
    if os.environ.get("BELLA_KEEP_DEBUG"):
        assert "-g" in B.RUNTIME_FLAGS and "-g" in B.PRELUDE_FLAGS
    else:
        assert "-g" not in B.RUNTIME_FLAGS and "-g" not in B.PRELUDE_FLAGS
    assert "-g" not in B.PROGRAM_FLAGS and "-g" not in B.LIBRARY_FLAGS


def file_symbols(obj: Path) -> list[str]:
    out = subprocess.run(["readelf", "-sW", str(obj)], capture_output=True, text=True, check=True).stdout
    return [cols[7] for cols in (line.split() for line in out.splitlines()) if len(cols) > 7 and cols[3] == "FILE"]


def test_an_object_names_its_source_without_a_key_or_a_build() -> None:
    """An object keeps its source's name, a symbol of the file's in every binary linked from it: a prelude's object named the
    prelude's key, which a pipeline edit changes where the text stays, and a unit's the process that compiled it. Each is
    now compiled from a file named as the module alone, so one key is one object, whichever build made it."""
    assert B._kept_prelude(B.PRELUDE[0][0]).name == f"prelude_{B.PRELUDE[0][0].stem}.cpp"
    obj = B._object("int bella_an_object_names_its_source;\n", "probe", B.CXX, B.STD)
    assert file_symbols(obj) == ["probe.cpp"], file_symbols(obj)
    assert not [p for p in obj.parent.glob(f"{obj.stem}.*") if p.is_dir()]


LOWER = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from pipeline import build as B
p = Path(sys.argv[2])
sys.stdout.write(B.to_cpp(p.read_text(encoding="utf-8"), f"<bella prelude {p.name}>", f"bella::prelude_{p.stem.lstrip('_')}",
                          prelude=True, frames=B.bootstrap_frames().get(p.name), class_lines=B.bootstrap_class_lines().get(p.name)))
"""


@pytest.mark.parametrize("name", ["errno.py", "_stat.py"])
def test_a_prelude_lowers_to_one_text_whatever_the_hash_seed(name: str) -> None:
    """A member's object is kept by its lowered text, which must not depend on the order of a set of strs."""
    texts = set()
    for seed in ("1", "2"):
        proc = subprocess.run([sys.executable, "-P", "-c", LOWER, str(ROOT), str(ROOT / "runtime" / "prelude" / name)],
                              capture_output=True, text=True, check=True, env={**os.environ, "PYTHONHASHSEED": seed})
        texts.add(proc.stdout)
    assert len(texts) == 1


def test_layout_switch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BELLA_CHECK_LAYOUT", raising=False)
    default = B._pointer(Path("x.py"), "exact", settings=B._switches())
    monkeypatch.setenv("BELLA_CHECK_LAYOUT", "on")
    assert B._pointer(Path("x.py"), "exact", settings=B._switches()) != default
    for value in ("ON", "0", "yes", "", "off "):
        monkeypatch.setenv("BELLA_CHECK_LAYOUT", value)
        with pytest.raises(ValueError, match="BELLA_CHECK_LAYOUT"):
            B._prelude_key(B.PRELUDE[0][0])
        with pytest.raises(ValueError, match="BELLA_CHECK_LAYOUT"):
            B.to_cpp("pass", "prog.py", "bella::m_main")
    assert dict(B.SWITCH_NAMES)["BELLA_CHECK_LAYOUT"] in dict(B.SWITCHES)


def test_sequence_end_switch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BELLA_SEQ_END", raising=False)
    assert dict(B.SWITCH_NAMES)["BELLA_SEQ_END"]()
    for value in ("ON", "0", "yes", "", "off "):
        monkeypatch.setenv("BELLA_SEQ_END", value)
        with pytest.raises(ValueError, match="BELLA_SEQ_END"):
            B._switches()
        with pytest.raises(ValueError, match="BELLA_SEQ_END"):
            B.to_cpp("pass", "prog.py", "bella::m_main")
