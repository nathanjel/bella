"""Run repeated unwinds with the runtime checking each remembered answer against libstdc++."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from conformance.harness import mask_stderr
from pipeline import build

HERE = Path(__file__).with_name("throw_memory")


def checking_sources(folder: Path) -> list[Path]:
    """Only this archive member differs. Its full text, including the define, goes into the build key."""
    sources = build.SOURCES.copy()
    original = build.ROOT / "runtime/src/unwind.cpp"
    checked = folder / original.name
    checked.write_bytes(b"#define BELLA_CHECK_UNWIND\n" + original.read_bytes())
    sources[sources.index(original)] = checked
    return sources


@pytest.mark.parametrize("name", ["exits", "exit", "uncaught", "stop"])
def test_throw_memory(name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    if shutil.which("g++") is None:
        pytest.skip("needs g++")
    source = tmp_path / "prog.py"
    shutil.copyfile(HERE / f"{name}.txt", source)
    env = dict(os.environ, PYTHONHASHSEED="0", PYTHON_COLORS="0")
    want = subprocess.run([sys.executable, "-P", "-s", str(source)], cwd=tmp_path, env=env, capture_output=True)
    monkeypatch.setattr(build, "SOURCES", checking_sources(tmp_path))
    exe = build.build(source, source.name, notes=False)
    got = subprocess.run([str(exe)], cwd=tmp_path, env=env, capture_output=True)
    if name == "stop":
        assert (want.returncode, want.stdout, want.stderr) == (0, b"42\n", b"")
        assert (got.returncode, got.stdout) == (70, b"")
        assert got.stderr == b"bella: not implemented: [P2+] a class that overrides __getattribute__ (spec section 3)\n"
    else:
        assert want.returncode == {"exits": 0, "exit": 12, "uncaught": 1}[name]
        assert (got.returncode, got.stdout) == (want.returncode, want.stdout)
        if name == "uncaught":
            # D-06, as in test_runtime_reports. Compare the whole report without source echoes.
            assert mask_stderr(got.stderr.decode()) == mask_stderr(want.stderr.decode())
        else:
            assert got.stderr == want.stderr
