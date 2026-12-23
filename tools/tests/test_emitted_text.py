"""The port's byte gate, using just two little programs and a refusal."""
from __future__ import annotations

import io
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from tools import emitted_text as tool


def test_archive() -> None:
    with tempfile.TemporaryDirectory(dir=tool.ROOT) as directory:
        root = Path(directory)
        programs = [root / name for name in ("one.py", "two.py", "bad.py")]
        for path, source in zip(programs, ("print(1)", "print(2)", "if :"), strict=True):
            path.write_text(source + "\n", encoding="utf-8")
        base = root / "base.zip"
        with patch.object(tool, "sources", return_value=[("case", programs)]):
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


if __name__ == "__main__":
    test_archive()
