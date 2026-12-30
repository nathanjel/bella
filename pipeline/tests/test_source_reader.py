"""File tokenizer cases (A235 §4). source_reader.txt holds the pin's whole output.

Each script runs under CPython itself, never compile(bytes), then in a fresh process
per evaluator. Batch only the launchers' imports, in a single-threaded helper.
Reproduce the table with python -m pipeline.tests.test_source_reader > table.txt.
"""
from __future__ import annotations

import gc
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
BOM = b"\xef\xbb\xbf"
EOL = {"lf": b"\n", "crlf": b"\r\n", "cr": b"\r"}
REVIEW = {
    "rawcomment": b"# \xff",
    "emptybad": b"#\xff\n",
    "markedcomment": BOM + b"# \xff\n",
    "ignorebad": b'x=0 # coding=latin1\nprint("ol\xe9")\n',
    "badfirst": BOM + b"# \xff\npass\n",
    "badmulti": b'# coding: utf-8\nx="""\n\xff"""\n',
    "early": b'if )\npass\nprint("ol\xe9")\n',
}


def scripts() -> dict[str, bytes]:
    rows = {**REVIEW, "empty": b"", "mark": BOM}
    lines = {"comment": b"# comment", "bang": b"#!/usr/bin/python", "blank": b"",
             "form": b" \t\f", "code": b"pass", "utf": b"# coding: UTF_8",
             "ascii": b"# coding=ascii", "latin": b"# coding: latin-1"}
    bad = {"comment": b"# \xff", "string": b'print("\xff")', "code": b"\xff = 1",
           "multi": b'x="""start\n\xff"""', "nul": b"# a\x00b"}
    for mark, prefix in (("plain", b""), ("bom", BOM)):
        for end, nl in EOL.items():
            for final in (False, True):
                suffix = nl if final else b""
                for kind, body in bad.items():
                    rows[f"{mark}_{end}_{kind}_{int(final)}"] = prefix + body.replace(b"\n", nl) + suffix
        for i in range(4):
            for name, line in lines.items():
                # Move each kind of line through positions 1..4. Put the bad
                # byte on either side of it, including in the declaration itself.
                head = prefix + b"# first\n" * i
                for kind, body in bad.items():
                    rows[f"{mark}_{i+1}_{name}_{kind}"] = head + line + b"\n" + body + b"\n"
                if name in ("ascii", "latin", "utf"):
                    rows[f"{mark}_{i+1}_{name}_tail"] = head + line + b" \xff\npass\n"
                    if i:
                        rows[f"{mark}_{i+1}_{name}_before"] = prefix + b"# first\n" * (i-1) + b"# \xff\n" + line + b"\npass\n"
        for name, first in lines.items():
            for enc in ("latin", "utf", "ascii"):
                rows[f"{mark}_{name}_then_{enc}"] = prefix + first + b"\n" + lines[enc] + b'\nprint("\xe9")\n'
    for name, head in (("raw", b""), ("marked", BOM), ("declared", b"# coding:utf-8\n"),
                       ("stream", b"# coding:ascii\n")):
        for i in range(4):
            for kind, body in bad.items():
                rows[f"{name}_bad_{i+1}_{kind}"] = head + b"pass\n" * i + body
        for problem, line in (("close", b"if )"), ("syntax", b"if True"), ("nul", b"x=\x00"),
                              ("quote", b"'"), ("open", b"(")):
            for position, pair in (("before", [line, b"# \xff"]), ("after", [b"# \xff", line])):
                rows[f"{name}_{problem}_{position}"] = head + b"\n".join(pair) + b"\n"
    long = b"#" + b"x" * 17000
    for end, nl in EOL.items():
        for i in range(2):
            for kind, line in (("pending", long), ("declare", long + b" coding=latin_1"),
                               ("bad", long + b"\xff"), ("after", b"# coding:ascii " + long)):
                rows[f"long_{i+1}_{kind}_{end}"] = (b"#\n" * i + line + b'\nprint("\xe9")\n').replace(b"\n", nl)
        for enc in ("ascii", "cp1252"):
            for kind, line in (("comment", b"# bad \x81"), ("multi", b'x="""\n\x81"""')):
                rows[f"refill_{enc}_{kind}_{end}"] = (b"# coding:" + enc.encode() + b"\n" + b"# a\n" * 2400 + line).replace(b"\n", nl)
    return rows


ROWS = scripts()
IMPORTS = [*REVIEW, "empty", "mark", "plain_1_ascii_string", "plain_1_utf_tail",
           "bom_2_latin_before", "plain_2_latin_before", "plain_1_code_nul",
           "plain_1_bang_multi", "plain_1_form_string", "plain_cr_comment_0",
           "plain_crlf_string_1", "bom_latin_then_utf", "plain_blank_then_latin"]
BATCHES = 14
type Result = tuple[int, bytes, bytes]


def environment(folder: Path) -> dict[str, str]:
    env = dict(os.environ, PYTHONHASHSEED="0", PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(folder))
    env.pop("BELLA_CHECK_TYPES", None)
    return env


def reference(path: Path) -> Result:
    assert sys.version_info[:3] == (3, 15, 2)
    proc = subprocess.run([sys.executable, "-P", "-s", path], capture_output=True,
                          env=environment(path.parent), timeout=30)
    assert proc.returncode in (0, 1)
    return proc.returncode, proc.stdout, proc.stderr


def record(path: Path, result: Result) -> str:
    status, out, err = result
    return json.dumps([path.stem, status, out.decode(), err.decode().replace(str(path), "<file>")])


def batch(folder: Path, names: list[str]) -> None:
    sys.path.insert(0, str(HERE.parents[1]))
    from pipeline.l1 import eval1, run  # noqa: F401
    from pipeline.l2 import eval2  # noqa: F401
    sys.path.pop(0)
    gc.freeze()
    for name in names:
        for level in (1, 2):
            dest = folder / f"{name}.{level}"
            pid = os.fork()
            if pid == 0:
                with dest.with_suffix(f".{level}.out").open("wb") as out, dest.with_suffix(f".{level}.err").open("wb") as err:
                    os.dup2(out.fileno(), 1)
                    os.dup2(err.fileno(), 2)
                status = run.main([str(folder / f"{name}.py")], level)
                sys.stdout.flush()
                sys.stderr.flush()
                os._exit(status)
            _, status = os.waitpid(pid, 0)
            dest.write_text(str(os.waitstatus_to_exitcode(status)))


@pytest.mark.parametrize("index", range(BATCHES))
def test_scripts(tmp_path: Path, index: int) -> None:
    table = (HERE / "source_reader.txt").read_text().splitlines()
    assert [json.loads(row)[0] for row in table] == list(ROWS)
    names = list(ROWS)[index::BATCHES]
    for name in names:
        (tmp_path / f"{name}.py").write_bytes(ROWS[name])
    subprocess.run([sys.executable, "-P", "-s", __file__, tmp_path, *names],
                   env=environment(tmp_path), check=True, timeout=110)
    failures = []
    for name, row in zip(names, table[index::BATCHES], strict=True):
        path = tmp_path / f"{name}.py"
        want = reference(path)
        assert record(path, want) == row
        for level in (1, 2):
            stem = tmp_path / f"{name}.{level}"
            got = (int(stem.read_text()), (tmp_path / f"{stem.name}.out").read_bytes(),
                   (tmp_path / f"{stem.name}.err").read_bytes())
            if want != got:
                failures.append((name, level, want, got))
    assert not failures, failures


def test_imports(tmp_path: Path) -> None:
    from pipeline.tests.test_source_encoding import compare
    for name in IMPORTS:
        (tmp_path / f"helper_{name}.py").write_bytes(ROWS[name])
    path = tmp_path / "main.py"
    path.write_bytes((HERE / "source_encoding" / "imports.txt").read_bytes())
    compare(path, 0, *(f"helper_{name}" for name in IMPORTS))


def test_diagnostic_never_executes(tmp_path: Path) -> None:
    """Even if the file changed between reads, a successful parse must stop."""
    from pipeline.l1.grammar import Unsupported
    from pipeline.l1.run import _file_error
    path = tmp_path / "changed.py"
    path.write_text("raise AssertionError('executed')\n")
    with pytest.raises(Unsupported):
        _file_error(path)


def test_local_diagnostic_dependency(tmp_path: Path) -> None:
    from pipeline.tests.test_source_encoding import compare
    (tmp_path / "ctypes.py").write_text("print('local ctypes imported')\n")
    (tmp_path / "codecs.py").write_text("print('local codecs imported')\n")
    path = tmp_path / "input.py"
    path.write_bytes(b"# coding: no_such_encoding\nprint(88)\n")
    compare(path, 1)
    path.write_text("import codecs, ctypes\nprint(17)\n")
    compare(path, 0)
    # A startup hook can also have blocked the module before the launcher.
    (tmp_path / "sitecustomize.py").write_text("import sys\nsys.modules['ctypes'] = None\n")
    path.write_bytes(b"# coding: no_such_encoding\nprint(88)\n")
    compare(path, 1)


def test_launcher_imports(tmp_path: Path) -> None:
    """Loading a child and reporting the census must use the launcher's own references."""
    from pipeline.tests.test_source_encoding import compare
    (tmp_path / "child.py").write_text("print('child')\n")
    path = tmp_path / "main.py"
    path.write_bytes((HERE / "source_encoding" / "launcher_imports.txt").read_bytes())
    compare(path, 0)


@pytest.mark.parametrize("data", [
    b"# coding:unicode_escape \\nprint(8)\nprint(123)\n",
    b"# \\nprint(9)\n# coding:unicode_escape\nprint(123)\n",
    b"# coding:utf-7 +AAo-print(8)\nprint(123)\n",
    b"# coding:cp037\nprint(123)\n",
    b"# coding:cp037\n" + "print(123)\n".encode("cp037"),
])
def test_raw_declaration(tmp_path: Path, data: bytes) -> None:
    from pipeline.tests.test_source_encoding import compare
    path = tmp_path / "input.py"
    path.write_bytes(data)
    compare(path, 0)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        batch(Path(sys.argv[1]), sys.argv[2:])
    else:
        with tempfile.TemporaryDirectory() as folder:
            for name, data in ROWS.items():
                path = Path(folder) / f"{name}.py"
                path.write_bytes(data)
                print(record(path, reference(path)))
