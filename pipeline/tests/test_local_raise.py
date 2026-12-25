"""A local try, with both transfers and all observable output checked against CPython."""
import shutil
import subprocess
import sys
from itertools import product
from pathlib import Path

import pytest

from pipeline.build import build, to_cpp

HERE = Path(__file__).with_name("local_raise")
OPERATIONS = (
    ("{}[(1, 2)]", "KeyError"),
    ("'x'[-2]", "IndexError"),
    ("[][0]", "IndexError"),
    ("()[0]", "IndexError"),
    ("target.absent", "AttributeError"),
    ("raise ValueError", "ValueError"),
    ("raise LookupError(1) from ValueError", "LookupError"),
)


def program(name: str) -> str:
    if name == "case":
        return (HERE.parents[2] / "conformance/cases/C-2-11_local_raise.py").read_text()
    src = (HERE / f"{name}.txt").read_text()
    if name != "sweep":
        return src
    rows = []
    template = (HERE / "row.txt").read_text()
    forms = ("KIND", "(TypeError, KIND) as e", "BaseException", "match()", "ArithmeticError")
    for i, ((expr, kind), form) in enumerate(product(OPERATIONS, forms)):
        prefix = 'make(life >= 1, "a"), make(life >= 2, "b")'
        op = (f"held = ({prefix})\n            {expr}" if expr.startswith("raise")
              else f"print({prefix}, {expr})")
        rows.append(template.replace("NAME", f"row{i}").replace("OP", op).replace("FORM", form.replace("KIND", kind)))
    return src.replace("# ROWS", "\n".join(rows))


@pytest.mark.parametrize("name", ["case", "guards", "sweep"])
def test_both_transfers(name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    if shutil.which("g++") is None:
        pytest.skip("needs g++")
    source = tmp_path / "prog.py"
    source.write_text(program(name))
    monkeypatch.setenv("PYTHONHASHSEED", "0")
    monkeypatch.setenv("BELLA_CHECK_LAYOUT", "on")
    monkeypatch.setenv("BELLA_ORACLE", "off")
    want = subprocess.run([sys.executable, "-P", "-s", str(source)], cwd=tmp_path, capture_output=True, check=True)
    for switch in ("on", "off"):
        monkeypatch.setenv("BELLA_LOCAL_RAISE", switch)
        cpp = tmp_path / (switch + ".cpp")
        exe = build(source, source.name, keep=cpp, notes=False)
        assert ("rt::LocalRaise " in cpp.read_text()) == (switch == "on")
        got = subprocess.run([str(exe)], cwd=tmp_path, capture_output=True, check=True)
        assert want.stdout and (want.stdout, want.stderr) == (got.stdout, got.stderr), switch


def test_local_edges() -> None:
    for body, yes in (
        ("try: return x[0]\n except KeyError: pass", True),
        ("try: raise x\n except BaseException: pass", True),
        ("try: return x.missing\n except (KeyError, AttributeError): pass", True),
        ("try: yield x[0]\n except KeyError: pass", False),
        ("try: return x[0]\n except KeyError: pass\n finally: print(1)", False),
        ("try:\n  with x: return x[0]\n except KeyError: pass", False),
        ("try:\n  for y in x: print(y[0])\n except KeyError: pass", False),
        ("try: return x[0]\n except: pass", False),
    ):
        with pytest.MonkeyPatch.context() as m:
            m.setenv("BELLA_LOCAL_RAISE", "on")
            m.setenv("BELLA_CHECK_LAYOUT", "on")
            cpp = to_cpp("def f(x):\n " + body + "\n", "example.py", "bella::m_main")
            assert ("rt::LocalRaise " in cpp) == yes


def test_local_switch(monkeypatch: pytest.MonkeyPatch) -> None:
    from pipeline import build as compiler
    monkeypatch.delenv("BELLA_LOCAL_RAISE", raising=False)
    assert dict(compiler.SWITCH_NAMES)["BELLA_LOCAL_RAISE"]()
    for value in ("ON", "0", "yes", "", "off "):
        monkeypatch.setenv("BELLA_LOCAL_RAISE", value)
        with pytest.raises(ValueError, match="BELLA_LOCAL_RAISE"):
            compiler._switches()
        with pytest.raises(ValueError, match="BELLA_LOCAL_RAISE"):
            to_cpp("pass", "prog.py", "bella::m_main")
