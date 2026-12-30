"""Nested bindings, directives and uses against the pinned compiler and interpreter.

Both evaluators cover every row. The compiled leg keeps the regression rows and
group controls by default. BELLA_SCOPE_FULL=1 compiles the full sweep. CPython decides which rows
can run. The rest are separate inputs to the common front end, including the conflicts
checked in symtable_visit_stmt and the missing bindings checked in analyze_name.
"""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from pipeline import build as builder
from pipeline.l1.frontend import lower
from pipeline.staging.annotations import evaluators_for_source, evaluators_for_text
from pipeline.tests.scope_resolution import ANNOTATIONS, PREAMBLE, invalid, rows

PIPELINE = Path(__file__).resolve().parents[1]
BATCHES = 4
NATIVE_BATCHES = 8


def _partition() -> tuple[list[tuple[str, str]], list[tuple[str, type[SyntaxError], str]]]:
    accepted = []
    rejected = []
    for label, source in rows():
        try:
            compile(source, "prog.py", "exec", dont_inherit=True)
        except SyntaxError as exc:
            rejected.append((source, type(exc), exc.msg))
        else:
            accepted.append((label, source))
    for source in invalid():
        with pytest.raises(SyntaxError) as error:
            compile(source, "prog.py", "exec", dont_inherit=True)
        rejected.append((source, type(error.value), error.value.msg))
    return accepted, rejected


def test_refusals() -> None:
    accepted, rejected = _partition()
    assert (len(accepted), len(rejected)) == (1110, 183)
    for source, kind, message in rejected:
        with pytest.raises(SyntaxError) as error:
            lower(source, "prog.py")
        assert (type(error.value), error.value.msg) == (kind, message), source


def _run(*command: str) -> list[str]:
    done = subprocess.run(command, env=dict(os.environ, PYTHONHASHSEED="0", BELLA_ORACLE="off"),
                          capture_output=True, text=True, timeout=600)
    assert done.returncode == 0 and not done.stderr, (command, done.returncode, done.stderr[-1500:])
    return done.stdout.splitlines()


def _expected(reference: list[str], level: str) -> list[str]:
    # D-68: after an eager comprehension captures its target, CPython reads the
    # last value in place of the free variable. D-71 (Question 121): a guard
    # before the target is bound can see the enclosing cell on CPython
    # even without a nonlocal declaration.
    departures = {}
    for kind in ("list", "set", "dict"):
        departures[f"local/free/{kind}_x/lambda"] = ("[3, 3, 3, 1, 0]", "[3, 3, 1, 1, 0]")
        for child in ("lambda", "gen/lambda"):
            departures[f"local/nread/{kind}_x/{child}"] = ("[1, 3, 3, 3, 1, 0]", "[1, 3, 3, 1, 1, 0]")
        departures[f"local/nread/{kind}_guard"] = ("[1, 3, 3, 3, 1, 0]", "[1, 'UnboundLocalError', 1, 1, 0]")
        departures[f"local/free/{kind}_type_guard"] = ("['cell', 3, 3, 3, 1, 0]", "['UnboundLocalError', 1, 1, 0]")
        # D-68: an earlier inlined target in a class changes CPython's
        # subsequent annotation lookup. Only the lambda still captures x.
        prefix = f"order/{kind}/"
        for site in ("alias", "generic", "bound", "default"):
            departures[prefix + "before/" + site] = ("[3, 0, ()]", "[3, 1, ('x',)]")
        departures[prefix + "before/method"] = ("[3, 0, 0, 'x', ()]", "[3, 1, 1, 'x', ('x',)]")
        departures[prefix + "nested/method"] = departures[prefix + "before/method"]
        departures[prefix + "before/mixed"] = ("[3, 1, ('x',)]", "[3, 101, ('x',)]")
        departures[prefix + "both"] = ("[1, 3, 1, ('x',)]", "[1, 3, 101, ('x',)]")
        departures[prefix + "deferred"] = ("[3, {'b': 0}, ()]", "[3, {'b': 1}, ('x',)]")
    expected = []
    for line in reference:
        label, trace = line.split(" ", 1)
        if label in departures:
            cpython, bella = departures[label]
            assert trace == cpython, line
            line = f"{label} {bella}"
        if level == "l1" and (label.startswith("stage/") or label.endswith("/method")):
            # RL-1516: STRING on eval1. Leave VALUE, FORWARDREF and the cell tuple intact.
            assert "'x'" in line
            line = line.replace("'x'", "'ValueError'", 1)
        expected.append(line)
    return expected


def _regressions() -> set[str]:
    """The 64 original differing rows, including the twelve registered departures."""
    labels = {"local/clocal/mixed_alias"}
    for cls in ("cglobal", "cdeleted", "prepared_global"):
        labels.update(f"local/{cls}/{site}" for site in ANNOTATIONS)
    for cls in ("prepared", "prepared_del"):
        labels.update(f"local/{cls}/{site}" for site in ("default", "decorator"))
    for form in ("list", "set", "dict"):
        labels.add(f"local/nread/{form}_guard")
        labels.add(f"local/free/{form}_x/lambda")
        for child in ("lambda", "gen/lambda"):
            labels.add(f"local/nread/{form}_x/{child}")
    labels.update(f"{outer}/cnonlocal/global/def" for outer in ("local", "param", "deleted", "dead"))
    labels.update(label for label, _ in rows() if label.startswith("local/prepared_add/"))
    assert len(labels) == 64
    return labels


def _selection() -> list[tuple[str, str]]:
    accepted, _ = _partition()
    if os.environ.get("BELLA_SCOPE_FULL") == "1":
        return accepted
    # Binding sources, boundary reads, mutation sites, expression targets,
    # unused declarations and nested annotations. Keep all new rows as well.
    keep = _regressions() | {
        "local/skip/def", "local/global/def", "local/skip/function.own.assign",
        "local/class/class.nonlocal.add", "local/lambda/gen/lambda",
        "local/cglobal/global/def", "local/global/cglobal/bound",
        "local/free/list_type_guard", "local/free/set_type_guard", "local/free/dict_type_guard",
    }
    assert keep <= {label for label, _ in accepted}
    selected = [(label, s) for label, s in accepted
                if label in keep or label.startswith(("stage/", "order/", "implicit/", "layout/"))]
    assert len(selected) == 335
    return selected


def test_staging_replay_uses_original_closure(tmp_path: Path) -> None:
    program = """def f():
    x = 1
    class C:
        [x for x in ()]
        def g(t: x): pass
"""
    path = tmp_path / "replay.py"
    path.write_text(program, encoding="utf-8")
    # D-68 gives the compiled method an x cell. Replay must check the
    # unmodified CPython closure, where the annotation falls back to globals.
    found, declined = evaluators_for_text(program, str(path))
    assert not declined and len(found) == 1
    assert next(iter(found.values())).freevars == ("__classdict__", "x")
    replay, declined = evaluators_for_source(str(path))
    assert not replay and len(declined) == 1
    assert all(part in declined[0] for part in ("MISMATCH loads", "LOAD_FROM_DICT_OR_DEREF", "LOAD_FROM_DICT_OR_GLOBALS"))


def test_staged_unpacking_target() -> None:
    program = """def f():
    x = 1
    class C:
        {**{} for x in ()}
        def g(t: x): pass
"""
    found, declined = evaluators_for_text(program, "prog.py")
    assert not declined and len(found) == 1
    assert next(iter(found.values())).freevars == ("__classdict__", "x")


def test_staged_scopes() -> None:
    program = PREAMBLE + "".join(s for label, s in rows() if label.startswith(("stage/", "order/")))
    found, declined = evaluators_for_text(program, "prog.py")
    # Lambdas in alias values have no fallback evaluator. No method is declined.
    assert len(found) == 179
    assert len(declined) == 28 and all(reason.endswith("Lambda in an annotation") for reason in declined)


def test_eval2_annotation_formats(tmp_path: Path) -> None:
    # annotationlib must re-run the lazy expression itself with its substitute
    # globals and cells. Include two evaluators of the same type parameter.
    program = tmp_path / "lazy.py"
    template = Path(__file__).with_name("scope_lazy.txt").read_text(encoding="utf-8")
    bindings = ("pass", "token = 3", "global token", "nonlocal token", "token = 3\n        del token")
    program.write_text("".join(template.format(binding=b) for b in bindings), encoding="utf-8")
    reference = _run(sys.executable, "-P", "-s", str(program))
    assert len(reference) == len(bindings) * 11 * 3
    assert _run(sys.executable, "-P", str(PIPELINE / "l2/run.py"), str(program)) == reference


def _program(tmp_path: Path, name: str, items: list[tuple[str, str]]) -> tuple[Path, list[str]]:
    program = tmp_path / f"{name}.py"
    program.write_text(PREAMBLE + "".join(source for _, source in items), encoding="utf-8")
    reference = _run(sys.executable, "-P", "-s", str(program))
    assert [line.split(" ", 1)[0] for line in reference] == [label for label, _ in items]
    return program, reference


@pytest.mark.parametrize("batch", range(BATCHES))
def test_scopes(batch: int, tmp_path: Path) -> None:
    program, reference = _program(tmp_path, f"scope{batch}", _partition()[0][batch::BATCHES])
    for level in ("l1", "l2"):
        assert _run(sys.executable, "-P", str(PIPELINE / level / "run.py"), str(program)) == _expected(reference, level)


@pytest.mark.skipif(not shutil.which("g++"), reason="no C++ compiler")
@pytest.mark.parametrize("batch", range(NATIVE_BATCHES))
def test_compiled_scopes(batch: int, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Keep the generated test units inexpensive on a cold night. The
    # library, prelude, fidelity and normal build cache keys are unchanged.
    if os.environ.get("BELLA_SCOPE_FULL") != "1":
        monkeypatch.setattr(builder, "PROGRAM_FLAGS", [*builder.PROGRAM_FLAGS, "-O0"])
    program, reference = _program(tmp_path, f"scope_native{batch}", _selection()[batch::NATIVE_BATCHES])
    assert _run(str(builder.build(program, program.name, notes=False))) == _expected(reference, "compiled")


@pytest.mark.parametrize("name", ("scope_implicit", "scope_formats"))
def test_reductions(name: str, tmp_path: Path) -> None:
    program = tmp_path / f"{name}.py"
    shutil.copyfile(Path(__file__).with_name(f"{name}.txt"), program)
    reference = _run(sys.executable, "-P", "-s", str(program))
    for level in ("l1", "l2"):
        # RL-1516 is independent of the namespace selected for the load.
        expected = ["ValueError"] * 4 if name == "scope_formats" and level == "l1" else reference
        assert _run(sys.executable, "-P", str(PIPELINE / level / "run.py"), str(program)) == expected
    if shutil.which("g++"):
        assert _run(str(builder.build(program, program.name, notes=False))) == reference
