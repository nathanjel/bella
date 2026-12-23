"""The port's byte gate, using just two little programs and a refusal."""
from __future__ import annotations

import io
import json
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import pytest

from tools import emitted_text as tool


def test_archive() -> None:
    with tempfile.TemporaryDirectory(dir=tool.ROOT) as directory:
        root = Path(directory)
        programs = [root / name for name in ("one.py", "two.py", "bad.py")]
        for path, source in zip(programs, ("print(1)", "print(2)", "if :"), strict=True):
            path.write_text(source + "\n", encoding="utf-8")
        base = root / "base.zip"
        # Syntax failure during lowering, after discovery. A malformed main instead fails discovery.
        with patch.object(tool, "sources", return_value=[("case", programs[:2]), ("prelude", programs[2:])]):
            assert tool.main(["save", str(base)]) == 0
            assert tool.main(["check", str(base)]) == 0
            assert tool.main(["replay", str(base)]) == 0
            with ZipFile(base) as archive:
                units = {key: archive.read(key) for key in archive.namelist()}
            key = "case/one.cpp"
            assert units[key].endswith(b"\n")
            refusal = "refusal/bad.txt"
            assert units[refusal].startswith(b"SyntaxError")
            for changes, removed, message in (
                ({"inputs/one.json": units["inputs/one.json"] + b" "}, "", "changed inputs/one.json"),
                ({key: units[key][:-1]}, "", "changed " + key),
                ({}, key, "added " + key),
                ({"case/extra.cpp": b"extra"}, "", "removed case/extra.cpp"),
                ({key: units["case/two.cpp"]}, "", "changed " + key),
                ({refusal: units[refusal] + b"!"}, "", "changed " + refusal),
            ):
                damaged = root / "other.zip"
                with ZipFile(damaged, "w") as archive:
                    for name, data in (units | changes).items():
                        if name != removed:
                            archive.writestr(name, data)
                with redirect_stdout(io.StringIO()) as output:
                    assert tool.main(["replay", str(damaged)]) == 1
                assert message in output.getvalue(), output.getvalue()


def test_refused_main_keeps_own(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BELLA_ORACLE", "off")
    with tempfile.TemporaryDirectory(dir=tool.ROOT) as directory:
        root = Path(directory)
        main, own = root / "x.py", root / "b.py"
        main.write_text("import b\nxs = [*x for x in []]\n")
        own.write_text("print(2)\n")
        base = root / "base.zip"
        with patch.object(tool, "sources", return_value=[("case", [main])]):
            assert tool.main(["save", str(base)]) == 0
            # A real worker exception during replay must reach the parent.
            broken = root / "broken.zip"
            with ZipFile(broken, "w") as archive:
                archive.writestr("inputs/x.json", b"{")
            with pytest.raises(json.JSONDecodeError):
                tool.main(["replay", str(broken)])
            own.write_text("print(3)\n")
            assert tool.main(["replay", str(base)]) == 1
            own.write_text("print(2)\n")
            main.write_text("xs = [*x for x in []]\n")
            # The refusal stays the same. Only fresh discovery sees the lost import.
            assert tool.main(["replay", str(base)]) == 0
            assert tool.main(["check", str(base)]) == 1
            main.write_text("if :\n")
            with redirect_stdout(io.StringIO()) as output:
                assert tool.main(["save", str(root / "failed.zip")]) == 1
            assert "discovery" in output.getvalue()


def test_refused_own_keeps_later(tmp_path: Path) -> None:
    p, a, b = [tmp_path / name for name in ("x.py", "a.py", "b.py")]
    p.write_text("pass")
    a.write_text("if :")
    b.write_text("print(1)")
    with patch.object(tool, "ROOT", tmp_path):
        own = [["a", "a.py"], ["b", "b.py"]]
        before = tool.emit(("case", p, json.dumps(dict(types={}, own=own)).encode()))
        assert before["refusal/own/x/a.txt"].startswith("SyntaxError")
        assert "own/x/b.cpp" in before
        other = tmp_path / "y.py"
        other.write_text("pass")
        after = tool.emit(("case", other, json.dumps(dict(types={}, own=own)).encode()))
        assert before["own/x/b.cpp"] == after["own/y/b.cpp"]
        assert before.keys().isdisjoint(after)
        with pytest.raises(ValueError, match="duplicate"):
            tool.emit(("case", p, json.dumps(dict(types={}, own=own * 2)).encode()))


def test_duplicates_and_worker_failures(tmp_path: Path) -> None:
    base = tmp_path / "duplicate.zip"
    p = tmp_path / "x.py"
    p.write_text("pass")
    with ZipFile(base, "w") as archive:
        archive.writestr("case/x.cpp", b"changed")
        with pytest.warns(UserWarning, match="Duplicate"):
            archive.writestr("case/x.cpp", b"correct")
    with patch.object(tool, "sources", return_value=[("case", [p])]), patch("tools.emitted_text.ProcessPoolExecutor.map") as results:
        results.return_value = [{"case/x.cpp": "correct"}]
        assert tool.main(["replay", str(base)]) == 1
        results.assert_not_called()
        results.side_effect = RuntimeError("worker died")
        with pytest.raises(RuntimeError, match="worker died"):
            tool.main(["save", str(tmp_path / "worker.zip")])
        results.side_effect = None
        incomplete: list[list[dict[str, str]]] = [[], [{}], [{"inputs/x.json": '{"own": []}'}]]
        for i, missing in enumerate(incomplete):
            results.return_value = missing
            with pytest.raises(ValueError, match="missing"):
                tool.main(["save", str(tmp_path / f"missing{i}.zip")])
        with patch.object(tool, "sources", return_value=[("case", [p, p])]):
            results.return_value = [{"case/x.cpp": "correct", "inputs/x.json": '{"own": []}'}] * 2
            with pytest.raises(ValueError, match="duplicate"):
                tool.main(["save", str(tmp_path / "repeated.zip")])


if __name__ == "__main__":
    test_archive()
