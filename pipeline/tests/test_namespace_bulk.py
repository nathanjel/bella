"""Bulk writes to live module dictionaries, read through both typed and boxed global loads."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import textwrap

import pytest

from pipeline.build import build

HERE = Path(__file__).with_name("namespace_bulk")
FILLS = {
    "update": "d.update(src)",
    "ior": "d |= src",
    "ior_slot": "dict.__ior__(d, src)",
    "union": "d.update(d | src)",
    "init": "dict.__init__(d, src)",
    "init_kw": "dict.__init__(d, src, value=17)",
    "frozen": "d.update(frozendict(src))",
    "mapping": "d.update(mapping(src))",
    "pairs": "d.update(list(src.items()))",
    "keys": "d.update(dict.fromkeys(src.items()).keys())",
    "keywords": "d.update(value=7, absent=8, again=9, str=shadow)",
    "copy": "d.update(src.copy())",
    "fromkeys": "d.update(dict.fromkeys(src, shadow))\nd.update(src.items())",
    "display": "d.update({**src})",
    "call": "d.update(**{k: src[k] for k in ('value', 'absent', 'again', 'str')})",
    "default": "for k, v in src.items():\n    d.setdefault(k, v)",
    "partial": "d['value'] = 1\nd.update(src)",
    "holes": "src['hole'] = 0\ndel src['hole']\nd.update(src)",
    "peer": """other = vars(peer)
saved = other.copy()
try:
    other.clear()
    other.update(src.items())
    d.update(vars(peer))
finally:
    other.clear()
    other.update(saved)""",
    "exec": """exec("globals().clear()\\nglobals().update({'value': 7, 'str': lambda n: 'changed', 'absent': 8, 'again': 9})", d)""",
    "state": """s = stream()
s.__setstate__(("", None, 0, d))
s.__setstate__(("", None, 0, src))""",
    "bytes": """s = binary()
s.__setstate__((b"", 0, d))
s.__setstate__((b"", 0, src))""",
    "json": """d.update(loads('{"value":7,"again":9,"absent":8}'))
d["str"] = shadow""",
    "class": """d.update(value=7, absent=8, again=9, str=shadow)
cls = type("Made", (), d)
print(cls.value, cls.str(3), cls.again)  # type: ignore[attr-defined]""",
}


def program(folder: Path) -> Path:
    readers = (HERE / "readers.txt").read_text(encoding="utf-8")
    (folder / "helper.py").write_text(readers, encoding="utf-8")
    sweep = (HERE / "sweep.txt").read_text(encoding="utf-8")
    cases = "\n".join(f"    if kind == {k!r}:\n{textwrap.indent(code, '        ')}" for k, code in FILLS.items())
    source = folder / "prog.py"
    source.write_text(readers + sweep.replace("    # FILLS", cases).replace("KINDS", repr(tuple(FILLS))), encoding="utf-8")
    return source


def test_namespace_bulk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    if shutil.which("g++") is None:
        pytest.skip("needs g++")
    source = program(tmp_path)
    monkeypatch.delenv("BELLA_ORACLE", raising=False)
    kept = tmp_path / "prog.cpp"
    binary = build(source, source.name, keep=kept, notes=False)
    cpp = kept.read_text(encoding="utf-8")
    assert "// typed body of typed " in cpp and "// typed body of boxed " not in cpp
    env = dict(os.environ, PYTHONHASHSEED="0", PYTHONPATH=str(tmp_path))
    for mode in ("plain", "int", "subclass"):
        want = subprocess.run([sys.executable, "-P", "-s", str(source), mode], cwd=tmp_path, env=env, capture_output=True, check=True)
        got = subprocess.run([str(binary), mode], cwd=tmp_path, env=env, capture_output=True, check=True)
        assert want.stdout and (want.stdout, want.stderr) == (got.stdout, got.stderr)
