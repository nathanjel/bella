"""A192. Named imports by native code observe the qualified module after the hook runs."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

from pipeline.build import build
from pipeline.tests.test_asyncio_import import run

HERE = Path(__file__).with_name("import_attr")
MODES = ("cache", "reader", "missing", "hook")
SITES = ("template", "warning", "compare", "time", "decimal", "method", "variable", "generic", "union", "unpack")
pytestmark = pytest.mark.skipif(not shutil.which("g++"), reason="needs g++")


@pytest.mark.parametrize("name", ["decoder", "regex", "sites", "forwardref", "entry_names", "entry_helpers"])
def test_import_attr(tmp_path: Path, name: str) -> None:
    program = tmp_path / "prog.py"
    source = (HERE / f"{name}.txt").read_text(encoding="utf-8")
    program.write_text("# mypy: ignore-errors\n" + source, encoding="utf-8")
    binary = str(build(program, "prog.py", notes=False))
    # Start afresh for each lookup of a function the C module can cache.
    rows: list[tuple[str, ...]] = [()]
    if name == "regex":
        rows = [(mode,) for mode in MODES]
    elif name == "forwardref":                   # the import under an annotate entry point's frame (C-3-65's red night)
        rows = [("plain",), ("hook",)]
    elif name == "sites":
        rows = [(site, mode) for site in SITES for mode in MODES]
        rows.extend([("template", "package"), ("compare", "import error"), ("compare", "memory error")])
        rows.extend((site, "lifetime") for site in ("time", "variable", "union"))
    for args in rows:
        want = run(sys.executable, "-P", "-s", str(program), *args)
        assert want[0] == 0 and want[1] and not want[2], (args, want)
        assert run(binary, *args) == want, args


def test_entry_point_globals(tmp_path: Path) -> None:
    """A220 A-1 and A-2. The import hook and the next annotation load share the globals of this invocation."""
    program = tmp_path / "prog.py"
    source = (HERE / "entry_globals.txt").read_text(encoding="utf-8")
    program.write_text("# mypy: ignore-errors\n" + source, encoding="utf-8")
    binary = str(build(program, "prog.py", notes=False))
    for mode in ("plain", "hook"):
        want = run(sys.executable, "-P", "-s", str(program), mode)
        assert want[0] == 0 and want[1] and not want[2], (mode, want)
        assert run(binary, mode) == want, mode
