"""RL-414, C-8-33. The tokenizer, parser, AST preprocessor and code generator's warnings on every staged compile."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from pipeline.build import build

HERE = Path(__file__).with_name("staged_warnings")
EXPRESSIONS = (
    *(f"{n}if True else 0" for n in ("1", "0x1", "0o1", "0b1", "1j")),
    *(prefix + r"'\{1}'" for prefix in ("f", "t")),
    *(prefix + escape for prefix in ("", "b", "f", "t") for escape in (r"'\q'", r"'\777'")),
    r"'''one" + "\n" + r"two\d'''", "1 is 1", "x is not 'a'", "(1)(2)", "None[0]", "[1][1.0]",
    "(1 is 1, 2 is 2)", "('\\z', 1 is 1, '\\y')", "('\\z',",
)
STATEMENTS = ("assert (x, 'msg')", "from . lazy import x")
FINALLY = ("def f():\n try: pass\n finally: return\n",
           *(f"while 1:\n try: pass\n finally: {kw}\n" for kw in ("break", "continue")))


def program(name: str) -> str:
    src = (HERE / f"{name}.txt").read_text(encoding="utf-8")
    cases = [(mode, text) for mode in ("exec", "eval", "single")
             for text in EXPRESSIONS + (() if mode == "eval" else STATEMENTS)]
    return src.replace("CASES", repr(cases)).replace("FINALLY", repr(FINALLY))


@pytest.mark.parametrize("name", ["sweep", "effects", "plain"])
def test_staged_warnings(name: str, tmp_path: Path) -> None:
    if shutil.which("g++") is None:
        pytest.skip("needs g++")
    (tmp_path / "latin.py").write_bytes(b"# coding: latin-1\n# \xe9\n")
    source = tmp_path / "prog.py"
    source.write_text(program(name), encoding="utf-8")
    env = dict(os.environ, PYTHONHASHSEED="0")
    want = subprocess.run([sys.executable, "-P", "-s", str(source)], cwd=tmp_path, env=env, capture_output=True, check=True)
    got = subprocess.run([str(build(source, source.name, notes=False))], cwd=tmp_path, env=env, capture_output=True, check=True)
    assert want.stdout and (want.stdout, want.stderr) == (got.stdout, got.stderr)


@pytest.mark.parametrize("mode", ["exec", "single"])
def test_staged_warnings_leaving_finally(mode: str) -> None:
    """D-10 refuses the body. Compare the warning and error table itself to CPython for those statements."""
    import warnings

    from pipeline.staging.diagnostics import recorded

    for source in FINALLY:
        outcome, table = recorded(source, "made.py", mode, 0, -1, -1)
        assert outcome[0] == "code" and len(table) == 1
        category, message, line, failure, tail = table[0]
        assert category == "SyntaxWarning" and not tail
        for action in ("default", "always", "ignore", "once", "error"):
            with warnings.catch_warnings(record=True) as seen:
                warnings.simplefilter(action)
                try:
                    compile(source, "made.py", mode)
                except SyntaxError as exc:
                    assert action == "error" and failure[:2] == (type(exc).__name__, exc.args)
                else:
                    assert [(w.category.__name__, str(w.message), w.lineno) for w in seen] == (
                        [] if action == "ignore" else [(category, message, line)])


RECORDED = '''\
import warnings
with warnings.catch_warnings(record=True) as seen:
    warnings.simplefilter("always")
    print("eval", eval("1 is 1", globals()), len(seen))
    print("eval", eval("1 is 1", globals()), len(seen))
    import helper_mod
    for w in seen:
        print(w.category.__name__, str(w.message)[:40], str(w.filename).rsplit("/", 1)[-1], w.lineno)
    print("records", len(seen), helper_mod.value)
'''


@pytest.mark.parametrize("level", ["l1", "l2"])
def test_an_evaluators_own_compiles_do_not_warn_the_program(level: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The launcher keeps the compiler's `warnings` module apart from the program's (pipeline/l1/run.py), and the
    host's C finds the filters in sys.modules. A host compile an evaluator makes while the program runs (the staged
    texts, lowered at the first staged call; the second evaluator's translation of a module at its import) must still
    be silent: under a recorder the first evaluator gave C-8-33 fourteen records for one, and the second gave an
    imported module's warning twice."""
    monkeypatch.delenv("BELLA_ORACLE", raising=False)
    (tmp_path / "helper_mod.py").write_text("value = 1 is 1\nword = '\\q'\n", encoding="utf-8")
    source = tmp_path / "prog.py"
    source.write_text(RECORDED, encoding="utf-8")
    env = dict(os.environ, PYTHONHASHSEED="0", PYTHONDONTWRITEBYTECODE="1")
    env.pop("BELLA_ORACLE", None)
    want = subprocess.run([sys.executable, "-s", str(source)], cwd=tmp_path, env=env, capture_output=True, check=True)
    runner = Path(__file__).resolve().parents[1] / level / "run.py"
    got = subprocess.run([sys.executable, "-s", str(runner), str(source)], cwd=tmp_path, env=env, capture_output=True, check=False)
    assert want.stdout.count(b"\n") == 7 and (got.returncode, got.stdout, got.stderr) == (0, want.stdout, want.stderr)
