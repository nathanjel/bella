"""Entries of the deviation register decided on 2026-12-24 (the author, Questions 110, 112 and 119) and on 2026-12-28 (D-71,
D-72, D-73, D-74, D-75, D-76 and D-77), each held on both sides.

D-67 and D-68 (RL-1420, RL-1365): two places where CPython 3.15.2 departs from its own documentation and a compiled program
follows the documentation.

* D-67: a `StopIteration` that leaves the body of a generator made by a lambda that yields. CPython's compiler gives a
  lambda's code no conversion, so it leaves as it is; every other generator's becomes RuntimeError (PEP 479), and a compiled
  program's lambda does the same.
* D-68: a function reads a variable of an enclosing function; a list, set or dict comprehension in it uses the same name as
  a target, and a function made inside the comprehension captures the target. CPython runs the comprehension inside the
  function (PEP 709) and afterwards the function reads the comprehension's last value; the language reference gives a
  comprehension a scope of its own, and a compiled program reads the enclosing function's variable.
  Where the function does not read the name itself (addition of 2026-12-29), CPython gives the other uses of the
  name in the function a variable of the function's own: a nested function's read raises NameError before, inside
  or after the comprehension, even when nothing captures the target; another comprehension's read after it raises
  UnboundLocalError and a generator expression's NameError; a nested function's `nonlocal` assignment does not
  reach the enclosing function's variable. A compiled program reads and writes the enclosing function's variable.
  In a class body a captured target can redirect free reads and nonlocal writes through functions defined
  on either side of the comprehension. CPython gives them an initially empty class cell. A read before a
  write raises NameError. A later annotation scope can lose a type parameter of its own declaration
  or of an enclosing class or function. If the class namespace does not supply the name, CPython looks in the
  module and builtins, including in bounds, constraints and defaults. A compiled program keeps the enclosing
  binding and the type parameter respectively. Other class uses can prevent either change.

Three orders in which values are let go of when something raises (RL-1348, RL-1350, RL-1354), where a compiled program's is
the reverse of CPython's and no exact fix is free:

* D-63: the attributes a class pattern takes out, when the guard raises (with names in place of wildcards both sides agree).
* D-43: a dictionary comprehension's key and value, when the key's hash raises.
* D-69: the two bounds of a slice in an augmented assignment whose right side raises (with a step both sides agree).

Registered on 2026-12-28 (RL-1659, RL-1462, RL-1461, RL-1463):

* D-71: a target of D-68's kind read inside the comprehension before the clause that binds it. CPython hands the read a cell
  object and goes on; a compiled program raises UnboundLocalError, or its base NameError where a function, a
  generator expression or another comprehension made inside the comprehension makes the read. Both sides raise when
  nothing captures the target and for a generator expression.
* D-72: a property's getter raises an AttributeError with neither `name` nor `obj`. CPython fills them at a place's first run
  and not from its second, once the read is specialised; a compiled program at every run. In a call both leave them unset.
* D-74: a statement fails while it holds an object that nothing else holds. CPython adds the frame's entry to the traceback
  before that object is let go of, a compiled program after: the object's finaliser finds the entry under CPython alone,
  and where it clears the traceback the handler finds the entry in a compiled program alone. The lines printed are counted
  from a marker's. With the object held by a name both sides agree.
* D-75: `raise E() from C()` where `C()` is no exception: CPython lets go of the exception first, a compiled program of the
  cause. With the class `E` both sides agree.

Three native module observations (RL-1700, RL-1474, RL-1468):

* D-73: after retrying a failed import of _asyncio, CPython reuses the iterator just released from the first generation.
* D-76: where getsockname is denied even for a closed descriptor, an explicit family lets initialization reach the
  mode change. Only CPython keeps the number after that fails. On ordinary Linux both reject the descriptor earlier.
* D-77: epoll.fromfd below -1 raises OSError. Its precise subclass and errno depend on the C library's last error.

The rows (registered_departures.txt) are run on both sides; the lines that differ are exactly the entries' own, each with
the compiled program's answer written here, so that a change on either side shows. The second evaluator is held to the
compiled program's lines, since both follow L2's scopes and its generators, except for D-73, D-76 and D-74's two rows, where it has CPython's:
the host runs those native modules and D-74's failing statement. Two controls outside D-71 go the other way
(RL-1790, open): a nested comprehension's read of the enclosing comprehension's target before its binding raises
UnboundLocalError on both sides and NameError under the second evaluator alone, which is held to that here.

Run under pytest or directly: python3 -m pipeline.tests.test_registered_departures
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from pipeline.build import build

ROWS = Path(__file__).with_name("registered_departures.txt")
RUN = Path(__file__).resolve().parents[1] / "l2" / "run.py"
# the lines CPython and a compiled program print differently: CPython's, then the compiled program's
DEPARTURES = {
    "lambda, thrown:": ("StopIteration (12,)", "RuntimeError StopIteration"),                       # D-67
    "lambda, next of an empty iterator:": ("StopIteration ()", "RuntimeError StopIteration"),       # D-67
    "list, declared nonlocal:": ("2 [2, 2, 2]", "70 [2, 2, 2]"),                                    # D-68
    "list, only read:": ("2 [2, 2, 2]", "70 [2, 2, 2]"),                                            # D-68
    "set, only read:": ("2 [2, 2, 2]", "70 [2, 2, 2]"),                                             # D-68
    "dict, only read:": ("2 [2, 2, 2]", "70 [2, 2, 2]"),                                            # D-68
    "child after a list comprehension:": ("[7] NameError", "[7] 37"),                              # D-68
    "child before a list comprehension:": ("NameError [7]", "37 [7]"),                             # D-68
    "child inside a list comprehension:": ("NameError", "[37]"),                                   # D-68
    "child after a set comprehension:": ("[7] NameError", "[7] 37"),                               # D-68
    "child after a dict comprehension:": ("{7: 7} NameError", "{7: 7} 37"),                        # D-68
    "child after a list, not captured:": ("[7] NameError", "[7] 37"),                              # D-68
    "another comprehension reads after it:": ("[7] UnboundLocalError", "[7] [37]"),                # D-68
    "a dict comprehension reads after a set comprehension:": ("[7] UnboundLocalError", "[7] {2: 37}"),  # D-68
    "a generator expression reads after it:": ("[7] NameError", "[7] [37]"),                       # D-68
    "the enclosing function's variable after the nested assignment:": ("37", "81"),               # D-68
    # D-68 in a class body
    "class, method:": ("NameError", "37"),
    "class, before list:": ("NameError", "37"),
    "class, nested function:": ("NameError", "37"),
    "class, lambda:": ("NameError", "37"),
    "class, property:": ("NameError", "37"),
    "class, lambda in nested comprehension:": ("NameError", "37"),
    "class, before lambda in nested comprehension:": ("NameError", "37"),
    "class, generator inside:": ("NameError", "37"),
    "class, before generator inside:": ("NameError", "37"),
    "class, set:": ("NameError", "37"),
    "class, before set:": ("NameError", "37"),
    "class, dict:": ("NameError", "37"),
    "class, before dict:": ("NameError", "37"),
    "alias value:": ("53", "parameter"),
    "alias bound:": ("53", "parameter"),
    "alias default:": ("53", "parameter"),
    "method parameter:": ("53", "parameter"),
    "method return:": ("53", "parameter"),
    "method bound:": ("53", "parameter"),
    "method default type:": ("53", "parameter"),
    "class bound:": ("53", "parameter"),
    "class default:": ("53", "parameter"),
    "missing global, alias value:": ("NameError", "parameter"),
    "missing global, alias bound:": ("NameError", "parameter"),
    "missing global, alias default:": ("NameError", "parameter"),
    "missing global, method parameter:": ("NameError", "parameter"),
    "missing global, method return:": ("NameError", "parameter"),
    "missing global, method bound:": ("NameError", "parameter"),
    "missing global, method default type:": ("NameError", "parameter"),
    "missing global, class bound:": ("NameError", "parameter"),
    "missing global, class default:": ("NameError", "parameter"),
    "inside function, alias:": ("53", "parameter"),
    "inside function, method:": ("53", "parameter"),
    "class, before nested function:": ("NameError", "37"),
    "class, before lambda:": ("NameError", "37"),
    "class, before property:": ("NameError", "37"),
    "class, list in method:": ("NameError", "37"),
    "class, classmethod:": ("NameError", "37"),
    "class, inner method:": ("NameError", "37"),
    "class, inner method past local:": ("NameError", "37"),
    "class, generator in method:": ("NameError", "37"),
    "class, sibling generator:": ("NameError", "37"),
    "class, sibling lambda:": ("NameError", "37"),
    "class, alias in method:": ("NameError", "37"),
    "class, annotation in method:": ("NameError", "37"),
    "class, augmented assignment:": ("NameError 37", "38 38"),
    "class, enclosing variable after write:": ("37", "99"),
    "class, enclosing local:": ("NameError", "37"),
    "class, enclosing nonlocal:": ("NameError", "37"),
    "class, enclosing class parameter:": ("NameError", "parameter"),
    "class, enclosing function parameter:": ("NameError", "parameter"),
    "type variable tuple:": ("53", "parameter"),
    "parameter specification:": ("53", "parameter"),
    "constraint:": ("53", "parameter"),
    "self bound:": ("53", "parameter"),
    "self default:": ("53", "parameter"),
    "forward bound:": ("53", "parameter"),
    "builtin fallback:": ("builtin", "parameter"),
    "private class bound:": ("NameError", "parameter"),
    "same enclosing name, alias:": ("53", "parameter"),
    "same enclosing name, method:": ("53", "parameter"),
    "same enclosing name, class:": ("53", "parameter"),
    "annotation:": ("53", "parameter"),
    "later use:": ("53", "parameter"),
    "later inner iterable:": ("53", "parameter"),
    "own field after list:": ("53", "parameter"),
    "own field after capture:": ("53", "parameter"),
    "own field before capture:": ("NameError", "parameter"),
    "own alias after list:": ("53", "parameter"),
    "own alias after capture:": ("53", "parameter"),
    "own alias before capture:": ("NameError", "parameter"),
    "own argument after list:": ("53", "parameter"),
    "own argument after capture:": ("53", "parameter"),
    "own argument before capture:": ("NameError", "parameter"),
    "own return after list:": ("53", "parameter"),
    "own return after capture:": ("53", "parameter"),
    "own return before capture:": ("NameError", "parameter"),
    "own bound after list:": ("53", "parameter"),
    "own bound after capture:": ("53", "parameter"),
    "own bound before capture:": ("NameError", "parameter"),
    "own default after list:": ("53", "parameter"),
    "own default after capture:": ("53", "parameter"),
    "own default before capture:": ("NameError", "parameter"),
    "own constraint after list:": ("53", "parameter"),
    "own constraint after capture:": ("53", "parameter"),
    "own constraint before capture:": ("NameError", "parameter"),
    "own body after capture:": ("NameError", "parameter"),
    "own body before capture:": ("NameError", "parameter"),
    "own lambda after capture:": ("NameError", "parameter"),
    "own lambda before capture:": ("NameError", "parameter"),
    "own field after set:": ("53", "parameter"),
    "own field after dict:": ("53", "parameter"),
    "own missing global:": ("NameError", "parameter"),
    "own builtin:": ("builtin", "parameter"),
    "generic function field:": ("53", "parameter"),
    "class pattern, wildcards, the guard raises:": ("subject a b handler", "subject b a handler"),  # D-63
    "dict comprehension, the key's hash raises:": ("key value handler", "value key handler"),       # D-43
    "two bounds, the right side raises:": ("old hi lo box handler", "old lo hi box handler"),       # D-69
    "early read, list, declared nonlocal:": ("no error [7] ['cell'] 7", "UnboundLocalError 37"),    # D-71
    "early read, list, only read:": ("no error [7] ['cell'] 7", "UnboundLocalError 37"),            # D-71
    "early read, set, only read:": ("no error [7] ['cell'] 7", "UnboundLocalError 37"),             # D-71
    "early read, dict, only read:": ("no error {1: 7} ['cell'] 7", "UnboundLocalError 37"),         # D-71
    "early read in a later clause's iterable:": ("no error [7] ['cell'] 7", "UnboundLocalError 37"),  # D-71
    "early read by a function made inside:": ("no error [7] ['cell'] 7", "NameError 37"),           # D-71
    "early read by a generator expression made inside:": ("no error [7] ['cell'] 7", "NameError 37"),  # D-71
    "early read by a comprehension made inside:": ("no error [7] ['cell'] 7", "NameError 37"),  # D-71
    "early read by a set comprehension made inside:": ("no error [7] ['cell'] 7", "NameError 37"),  # D-71
    "early read by a dict comprehension made inside:": ("no error [7] ['cell'] 7", "NameError 37"),  # D-71
    "property read, six runs of one place:": (                                                       # D-72
        "x True False, None False True, None False True, None False True, None False True, None False True",
        "x True False, x True False, x True False, x True False, x True False, x True False",
    ),
    "a temporary's finaliser reads the traceback:": ("finaliser [36, 31], handler [36, 31]",
                                                     "finaliser [31], handler [36, 31]"),           # D-74
    "a temporary's finaliser clears the traceback:": ("finaliser [36, 31], handler []", "finaliser [31], handler [36]"),  # D-74
    "Future iterator after retry:": ("False", "True"),  # D-73
    "raise from what is no exception, an instance:": ("exception cause handler", "cause exception handler"),  # D-75
}
# Pin the common controls too. The first socket attempt determines which path the second can reach.
CONTROLS = {
    "epoll below -1: OSError", "Future iterators held together: True",
    "class, nested comprehension: 37",
    "class, before nested comprehension: 37",
    "class, plain list: 37",
    "class, before plain list: 37",
    "class, plain set: 37",
    "class, before plain set: 37",
    "class, plain dict: 37",
    "class, before plain dict: 37",
    "class base: parameter",
    "class body: parameter",
    "class method annotation: parameter",
    "nested generic class: parameter",
    "earlier alias: parameter",
    "generator before alias: parameter",
    "class variable before alias: 1",
    "only a bound: 53",
    "class, read after write: 99 99",
    "class, enclosing global: 53",
    "class, assignment: 37",
    "class, direct read: 37",
    "class, declaration: 37",
    "class, earlier target: 37",
    "class, outer generator: 37",
    "alias lambda: parameter",
    "alias list: parameter",
    "alias generator: parameter",
    "generic function body: parameter",
    "generic class keyword: parameter",
    "generic class method body: parameter",
    "declaration and alias: parameter",
    "earlier method: parameter",
    "earlier class: parameter",
    "generator before method: parameter",
    "generator before class: parameter",
    "read before: parameter",
    "read between: parameter",
    "read after: parameter",
    "value default: parameter",
    "decorator: parameter",
    "base expression: parameter",
    "prior use: parameter",
    "first iterable: parameter",
    "earlier inner iterable: parameter",
    "assignment and target: 81",
    "deletion and target: 53",
    "own field before list: parameter",
    "own alias before list: parameter",
    "own argument before list: parameter",
    "own return before list: parameter",
    "own bound before list: parameter",
    "own default before list: parameter",
    "own constraint before list: parameter",
    "own body after list: parameter",
    "own body before list: parameter",
    "own lambda after list: parameter",
    "own lambda before list: parameter",
    "own field after generator: parameter",
    "own protected field: parameter",
    "own direct use: parameter",
}
LATE = "socket init late failure:"
EARLY = "socket init early failure: False True"
# the rows where the second evaluator has CPython's line and not the compiled program's
AS_CPYTHON = {"Future iterator after retry:", "a temporary's finaliser reads the traceback:", "a temporary's finaliser clears the traceback:"}
# the rows where the second evaluator alone differs (RL-1790, open): CPython's and the compiled program's line, then its
SECOND_EVALUATOR = {
    "a nested comprehension's early read, captured:": ("UnboundLocalError", "NameError"),
    "a nested comprehension's early read, not captured:": ("UnboundLocalError", "NameError"),
}


def _lines(*cmd: str, cwd: Path) -> list[str]:
    proc = subprocess.run(cmd, cwd=cwd, env=dict(os.environ, PYTHONHASHSEED="0"), capture_output=True, text=True, check=False)
    assert proc.returncode == 0 and not proc.stderr, (cmd[0], proc.returncode, proc.stderr[-400:])
    return proc.stdout.splitlines()


def _expected(reference: list[str], *, evaluator: bool = False) -> list[str]:
    """CPython's lines with the registered departures replaced by the compiled program's; each must be there as CPython's.
    For the second evaluator the rows of AS_CPYTHON stay CPython's and those of SECOND_EVALUATOR take its own line."""
    assert CONTROLS <= set(reference)
    departures = DEPARTURES.copy()
    if EARLY not in reference:
        departures[LATE] = ("True False", "False True")  # D-76
    out = []
    seen = set()
    for line in reference:
        for label, (theirs, ours) in departures.items():
            if line.startswith(label):
                assert line == f"{label} {theirs}", line
                if not (evaluator and (label in AS_CPYTHON or label == LATE)):
                    line = f"{label} {ours}"
                seen.add(label)
        for label, (theirs, its) in SECOND_EVALUATOR.items():
            if line.startswith(label):
                assert line == f"{label} {theirs}", line
                if evaluator:
                    line = f"{label} {its}"
                seen.add(label)
        out.append(line)
    assert seen == set(departures) | set(SECOND_EVALUATOR), sorted((set(departures) | set(SECOND_EVALUATOR)) - seen)
    return out


def _program(tmp: Path) -> Path:
    source = tmp / "prog.py"
    source.write_text("# mypy: ignore-errors\n" + ROWS.read_text(encoding="utf-8"), encoding="utf-8")
    return source


def test_the_first_evaluator_on_class_scopes(tmp_path: Path) -> None:
    source = _program(tmp_path)
    reference = _lines(sys.executable, "-P", "-s", str(source), cwd=tmp_path)
    expected = _expected(reference)
    # Later rows include lifetime observations specific to L2.
    first = expected.index("class, method: 37")
    end = expected.index("generic function field: parameter") + 1
    run = RUN.parents[1] / "l1" / "run.py"
    assert _lines(sys.executable, str(run), str(source), cwd=tmp_path)[first:end] == expected[first:end]


def test_the_second_evaluator_follows_the_documentation(tmp_path: Path) -> None:
    source = _program(tmp_path)
    reference = _lines(sys.executable, "-P", "-s", str(source), cwd=tmp_path)
    assert len(reference) == 221
    assert AS_CPYTHON <= set(DEPARTURES)
    assert _lines(sys.executable, str(RUN), str(source), cwd=tmp_path) == _expected(reference, evaluator=True)


def test_a_compiled_program_follows_the_documentation(tmp_path: Path) -> None:
    if not shutil.which("g++"):
        pytest.skip("needs g++")
    source = _program(tmp_path)
    reference = _lines(sys.executable, "-P", "-s", str(source), cwd=tmp_path)
    assert _lines(str(build(source, source.name, notes=False)), cwd=tmp_path) == _expected(reference)


if __name__ == "__main__":
    for test in (test_the_first_evaluator_on_class_scopes, test_the_second_evaluator_follows_the_documentation,
                 test_a_compiled_program_follows_the_documentation):
        with tempfile.TemporaryDirectory() as tmp:
            test(Path(tmp))
        print("ok", test.__name__)
