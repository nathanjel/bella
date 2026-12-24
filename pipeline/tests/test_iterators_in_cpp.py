"""D14. Each program exercises a native iterator and its consumers, compared whole with CPython."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from pipeline.tests.test_compiled import same

HERE = Path(__file__).with_name("iterators_in_cpp")


POOLS = ("product", "permutations", "combinations")
STREAMS = ("chain", "pairwise", "filterfalse")


def _program(name: str) -> str:
    parts = ["common"]
    if name in POOLS:
        parts.append("pools")
    elif name in STREAMS:
        parts.append("stream")
    parts.append(name)
    program = "\n".join((HERE / f"{part}.txt").read_text(encoding="utf-8") for part in parts)
    return program.replace("BASE", f"itertools.{name}")


@pytest.mark.skipif(shutil.which("g++") is None, reason="needs the C++ compiler")
@pytest.mark.parametrize("name", ["callable", "recursive", "reversed", "reversed_reentry", "reversed_hints", "chain_source", "methods", *POOLS, *STREAMS])
def test_iterator(name: str) -> None:
    assert same(_program(name), hashseed="0").endswith("done\n")


@pytest.mark.skipif(shutil.which("g++") is None, reason="needs the C++ compiler")
@pytest.mark.parametrize("name", POOLS + STREAMS)
def test_native_cycle(name: str) -> None:
    """D-04 allows other counts. Check the number of objects in each native layout."""
    program = "\n".join((HERE / f"{part}.txt").read_text(encoding="utf-8") for part in ("common", "cycle"))
    assert same(program.replace("BASE", f"itertools.{name}"), hashseed="0").endswith("done\n")


def _inventory() -> str:
    """Reach the native modules, MROs and anonymous types of the missing-names check."""
    import tomllib

    from tools.missing_names import NOT_IMPORTED, PROGRAM, ROOT

    phase = tomllib.loads((ROOT / "manifest.toml").read_text())["phase1"]
    modules = [m for m in phase["core"] + phase["mapped"] + ["_thread"]
               if m not in NOT_IMPORTED and m not in ("builtins", "sys")]
    body = PROGRAM.format(imports="\n".join("import " + m for m in modules), modules=", ".join(modules))
    return (body[:body.index("seen =")] + """
found = {}
def show(t):
    if t.__module__ == "_sitebuiltins":  # D-18
        return
    found[t.__module__ + "." + t.__qualname__] = t
""" + body[body.index("def reach"):].replace('for m in MODULES:\n    print("module", m.__name__, sorted(vars(m)))', ''))


def _review(name: str) -> str:
    prefix = _inventory() if name == "annotations" else ""
    if name in ("live", "live_getattr"):
        prefix = (HERE / "lookup.txt").read_text()
    return "# mypy: ignore-errors\n" + prefix + (HERE / f"{name}.txt").read_text() + "\nprint('done')\n"


A112 = ("short", "mutations", "widths", "inherit", "bound", "annotations", "live", "slots", "bases", "sequences")


@pytest.mark.skipif(shutil.which("g++") is None, reason="needs the C++ compiler")
@pytest.mark.parametrize("name", [*A112, "live_getattr", "consumers"])
def test_a112(name: str) -> None:
    source = _review(name)
    if name == "consumers":
        # __class__ assignment is [P2+] (C-3-18). Run that mode under eval2 only.
        source = source.replace(', "class"):', '):')
    assert same(source, hashseed="0").endswith("done\n")


# eval2 itself uses getattr in annotation replay and while restoring sys.modules.
@pytest.mark.parametrize("name", [*A112, "consumers"])
def test_a112_eval2(name: str, tmp_path: Path) -> None:
    program = tmp_path / "prog.py"
    program.write_text(_review(name))
    run = HERE.parents[1] / "l2" / "run.py"
    env = dict(os.environ, PYTHONHASHSEED="0")
    want, got = (subprocess.run([sys.executable, *args, str(program)], cwd=tmp_path, env=env,
                                capture_output=True, check=True, timeout=600)
                 for args in (["-P", "-s"], [str(run)]))
    assert want.stdout.endswith(b"done\n")
    assert got.stdout == want.stdout
