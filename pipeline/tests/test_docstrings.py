"""A126. Sweep the position of a NUL across name characters and multibyte text."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from pipeline.build import build


def test_docstrings(tmp_path: Path) -> None:
    if not shutil.which("g++"):
        pytest.skip("needs g++")
    template = Path(__file__).with_name("docstrings.txt").read_text(encoding="utf-8")
    rows: list[str] = []
    for text in ("", "abc", "é界𐀀", "a\0b"):
        for i in range(len(text) + 1):
            doc = text[:i] + "\0" + text[i:]
            name = "abc" if doc == "abc\0" else f"doc_{len(rows)}"
            rows.append(template.format(name=name, doc=ascii(doc)))
    source = tmp_path / "prog.py"
    source.write_text("# mypy: ignore-errors\n" + "\n".join(rows), encoding="utf-8")

    def run(*cmd: str) -> tuple[bytes, bytes]:
        proc = subprocess.run(cmd, cwd=tmp_path, env=dict(os.environ, PYTHONHASHSEED="0"),
                              capture_output=True, check=True)
        return proc.stdout, proc.stderr

    want = run(sys.executable, "-P", "-s", str(source))
    assert len(want[0].splitlines()) == len(rows)
    assert run(str(build(source, source.name, notes=False))) == want
