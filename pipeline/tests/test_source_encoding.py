"""Source files at the two evaluator entry points, including modules the program imports."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).with_name("source_encoding")
LITERALS = (HERE / "literals.txt").read_text(encoding="utf-8")
BOM = b"\xef\xbb\xbf"
VALID = {
    "default": LITERALS.encode(),
    "bom": BOM + LITERALS.encode(),
    "bom_cookie": BOM + b"# coding: UTF_8\n" + LITERALS.encode(),
    "late": b"# first\n# second\n# coding: latin-1\n" + LITERALS.encode(),
    "after_code": b"x = 1\n# coding: latin-1\n" + LITERALS.encode(),
    "cp1252": '# coding=cp1252\nprint(ord("€"))\n'.encode("cp1252"),
}
for i, first in enumerate(("", "#!/usr/bin/python\n", "\n", "# déjà\n")):
    for j, newline in enumerate(("\n", "\r\n", "\r")):
        text = first + "# -*- coding: latin-1 -*-\n" + LITERALS
        VALID[f"latin_{i}_{j}"] = text.replace("\n", newline).encode("latin-1")

BAD = {
    "nontext": b"# coding: hex\npass\n",
    "bad_header": b"# \xff\n# coding: ascii\n",
    "unknown": b"# coding: no-such-source-codec\npass\n",
    "second": b"#!/usr/bin/python\n# coding=no-such-codec\n",
    "conflict": BOM + b"# coding: latin-1\n",
    "implicit": b'print("\xff")\n',
    "third": b"# first\n# second\n# coding: latin-1\n# \xe9\n",
    "explicit": b'# coding: utf-8\nprint("\xff")\n',
    "marked": BOM + b'print("\xff")\n',
    "ascii": b'# coding: ascii\nprint("\xff")\n',
    "later_block": b"# coding: ascii\n" + 2400 * b"# a\n" + b'print("\x81")\n',
    "charmap": b'# coding: cp1252\nprint("\x81")\n',
}


def compare(path: Path, status: int, *args: str) -> None:
    env = dict(os.environ, PYTHONHASHSEED="0", PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(path.parent))
    env.pop("BELLA_CHECK_TYPES", None)

    def run(*launcher: str) -> tuple[int, bytes, bytes]:
        proc = subprocess.run([sys.executable, "-P", "-s", *launcher, str(path), *args], env=env,
                              capture_output=True, timeout=120)
        return proc.returncode, proc.stdout, proc.stderr

    reference = run()
    assert reference[0] == status, reference
    if status:
        assert b"SyntaxError:" in reference[2]
    for level in ("l1", "l2"):
        assert run(str(HERE.parents[1] / level / "run.py")) == reference, level


@pytest.mark.parametrize("name", [*VALID, *BAD])
def test_launcher(tmp_path: Path, name: str) -> None:
    path = tmp_path / "main.py"
    path.write_bytes((VALID | BAD)[name])
    compare(path, int(name in BAD))


def test_imported_sources(tmp_path: Path) -> None:
    modules = {f"helper_{name}": data for name, data in (VALID | BAD).items()}
    for name, data in modules.items():
        (tmp_path / f"{name}.py").write_bytes(data)
    path = tmp_path / "main.py"
    path.write_bytes((HERE / "imports.txt").read_bytes())
    compare(path, 0, *modules)


def test_program_readers(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The slice, printers and header readers see the same program in either encoding."""
    from conformance.harness import read_header
    from pipeline import slice as program_slice
    from pipeline.l1 import pretty as pretty1
    from pipeline.l2 import pretty as pretty2
    from pipeline.staging.run import declares

    path = tmp_path / "main.py"

    def read(encoding: str) -> tuple[str, str, str]:
        header = f"# coding: {encoding}\n# spec: café\n# deviation: D-20\n# xfail: été\n"
        path.write_bytes((header + LITERALS).encode(encoding))
        assert read_header(path).spec == "café"
        assert declares(path, "D-20")
        assert program_slice.xfail_reason(path) == "été"
        out = program_slice.run_eval1(path)
        assert out == program_slice.run_cpython(path)
        assert pretty1.main([str(path)]) == 0
        first = capsys.readouterr().out
        assert pretty2.main(["pretty", str(path)]) == 0
        return out, first, capsys.readouterr().out

    assert read("latin-1") == read("utf-8")
