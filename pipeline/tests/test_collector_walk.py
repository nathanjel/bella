"""Ordered trials across kinds. D-04 makes counts, saved garbage and cross-finalizer order Bella-to-Bella checks."""
import shutil
import sys
from pathlib import Path

import pytest

from pipeline import build
from pipeline.tests.test_collector_cost import EDGES, HERE, _run


def program() -> str:
    edges = {**EDGES, "slot": "Slot(x)", "module": "module(x)", "suspended": "suspended(x)",
             "namespace": "module(x).__dict__", "boundary": "[x] * 32768"}
    factories = "\n".join(f"def edge_{name}(x):\n    return {expr}\n" for name, expr in edges.items())
    cases = "\n    ".join(f'run("{name}", edge_{name})' for name in edges)
    return (HERE / "walk.txt").read_text().replace("# factories", factories).replace("# cases", cases)


@pytest.mark.skipif(shutil.which("g++") is None, reason="requires g++")
def test_walk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src = tmp_path / "prog.py"
    src.write_text(program())
    want = _run([sys.executable, "-P", "-s", src.name], tmp_path, False)
    assert want[0] and not want[1]
    exe = build.build(src, src.name, notes=False)
    assert _run([str(exe)], tmp_path, False) == want
    # Keep D-04 observables too. As in test_throw_memory, the defines are in the source key.
    # call and gc instantiate the two collection entry points. core registers the function traversal.
    detail = _run([str(exe), "detail"], tmp_path, False)
    assert detail[0] and not detail[1]
    sources = build.SOURCES.copy()
    shutil.copyfile(build.ROOT / "runtime/src/cpython_names.inc", tmp_path / "cpython_names.inc")
    for name in ("call.cpp", "gc.cpp", "core.cpp"):
        path = build.ROOT / "runtime/src" / name
        alternate = tmp_path / name
        alternate.write_bytes(b"#define BELLA_GC_PLAIN\n#define BELLA_GC_FULL\n#define BELLA_GC_RELIST\n" + path.read_bytes())
        sources[sources.index(path)] = alternate
    monkeypatch.setattr(build, "SOURCES", sources)
    reference = build.build(src, src.name, notes=False)
    assert _run([str(reference), "detail"], tmp_path, False) == detail
