"""`del obj.__dict__` compiled, against CPython on the same machine. Case C-3-58 compares which dict the object gets by the order
in which its values go; here are the words of the refusals, which the case does not print, the method call as the first thing
asked of the object (deviation D-23 until the method form, 2026-12-10) with the row in which the evaluators still differ; and the
kind of dict (case C-3-59) of forty more types."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

from pipeline.build import build
from pipeline.tests import test_frontend_eval1, test_l2
from pipeline.tests.test_review_2026_11_03 import same

MESSAGES = r"""
import functools


def m(g):
    try:
        return repr(g())
    except BaseException as e:
        return type(e).__name__ + ": " + str(e)


class C:
    pass


class E(Exception):
    pass


class NoDict:
    __slots__ = ("a",)


class I(int):
    pass


class T(tuple):
    pass


o = C()
o.a = 1
print(m(lambda: delattr(o, "__dict__")), m(lambda: o.a), m(lambda: delattr(o, "__dict__")), m(lambda: vars(o)))
print(m(lambda: setattr(o, "__dict__", 1)), m(lambda: setattr(o, "__dict__", None)), m(lambda: setattr(o, "__dict__", {"k": 2})), o.k)
del o.__dict__
print(m(lambda: o.k), m(lambda: delattr(o, "k")), m(lambda: o.__dict__))
print(m(lambda: delattr(E(), "__dict__")), m(lambda: delattr(NoDict(), "__dict__")), m(lambda: delattr(C, "__dict__")), m(lambda: delattr(1, "__dict__")),
      m(lambda: delattr(object(), "__dict__")))
print(m(lambda: delattr(I(), "__dict__")), m(lambda: delattr(T(), "__dict__")), m(lambda: delattr(functools.partial(print), "__dict__")), m(lambda: delattr(m, "__dict__")))
i = I(5)
i.a = 1
del i.__dict__
print(m(lambda: i.a), i + 1, m(lambda: vars(i)))
"""

# the keys of C are y, z; z is set first: "y z" is a dict that shares the keys, "z y" an ordinary one
D23 = """
log = []


class V:
    def __init__(self, n):
        self.n = n

    def __del__(self):
        log.append(self.n)


class C:
    def m(self):
        return 1


first = C()
first.y = 1
first.z = 2
o = C()
del o.__dict__
o.m()
o.z = V("z")
o.y = V("y")
del o
print(" ".join(log))
"""
D23_READ = D23.replace("o.m()\n", "o.m()\no.m\n")


# which dict an instance has, for forty more types than case C-3-59 prints: "a b" shares the class's keys, "b a" is an ordinary dict
KINDS = r"""
import argparse
import collections
import contextlib
import datetime
import functools
import io
import json
import random
import string
import threading
import types
import weakref

log = []


class V:
    def __init__(self, n):
        self.n = n

    def __del__(self):
        log.append(self.n)


def order(make):
    try:
        first = make()
        first.a = 1
        first.b = 2
        o = make()
        o.b = V("b")
        o.a = V("a")
    except Exception as e:
        log.clear()
        return type(e).__name__
    del first
    log.clear()
    del o
    s = " ".join(log) or "-"
    log.clear()
    return s


def f():
    pass


made = {}


def sub(base, *args):
    def make():
        if base not in made:
            made[base] = type("Sub", (base,), {})
        return made[base](*args)
    return make


ROWS = [
    ("threading.local", threading.local), ("local subclass", sub(threading.local)),
    ("weakref.ref subclass", sub(weakref.ref, f)), ("WeakValueDictionary", weakref.WeakValueDictionary),
    ("random.Random", random.Random), ("Random subclass", sub(random.Random)),
    ("cached_property", lambda: functools.cached_property(f)), ("partialmethod", lambda: functools.partialmethod(f)),
    ("Counter", collections.Counter), ("ChainMap", collections.ChainMap), ("UserDict", collections.UserDict),
    ("complex subclass", sub(complex)),
    ("datetime subclass", sub(datetime.datetime, 2020, 1, 1)), ("timedelta subclass", sub(datetime.timedelta)), ("date subclass", sub(datetime.date, 2020, 1, 1)),

    ("json.JSONDecoder", json.JSONDecoder), ("argparse.Namespace", argparse.Namespace),
    ("Template", lambda: string.Template("a")), ("ExitStack", contextlib.ExitStack),
    ("TextIOWrapper", lambda: io.TextIOWrapper(io.BytesIO())), ("BufferedReader", lambda: io.BufferedReader(io.BytesIO())),
    ("IOBase subclass", sub(io.IOBase)), ("RawIOBase subclass", sub(io.RawIOBase)), ("TextIOWrapper subclass", sub(io.TextIOWrapper, io.BytesIO())),
    ("enumerate subclass", sub(enumerate, [])), ("zip subclass", sub(zip)), ("map subclass", sub(map, len, [])), ("filter subclass", sub(filter, None, [])),
    ("Event", threading.Event), ("BaseExceptionGroup", lambda: BaseExceptionGroup("m", [ValueError()])),
    ("UnicodeDecodeError", lambda: UnicodeDecodeError("utf-8", b"", 0, 1, "r")), ("SystemExit", SystemExit), ("ImportError", ImportError), ("AttributeError", AttributeError),
    ("classmethod subclass", sub(classmethod, f)), ("property", lambda: property(f)), ("object", object), ("GenericAlias", lambda: list[int]),
    ("SimpleNamespace(a)", lambda: types.SimpleNamespace(q=1)),
]
for title, make in ROWS:
    print(title + ":", order(make), flush=True)
"""


def test_messages() -> None:
    same(MESSAGES)


def test_the_kind_of_dict_of_forty_more_types() -> None:
    same(KINDS)


def test_a_method_call_first_asks_nothing_of_the_instance() -> None:
    """CPython's call form asks nothing of the instance (_PyObject_GetMethod), so after `del obj.__dict__` the write still
    decides and the object gets the dict that shares the class's keys. The compiler tells a call's load from a plain one
    (phase 2's C4, 2026-12-10), which ended deviation D-23: a compiled program and both evaluators agree. A plain read after the
    call gives the object an ordinary dict, in CPython and compiled; the evaluators read the host object's dict through its
    `__dict__`, which makes the sharing one where CPython's method form makes none (eval1's load_method), and differ there.
    When their row fails because they agree, the note in eval1's load_method goes."""
    for program in (D23, D23_READ):
        evaluated, cpython = test_frontend_eval1.both(program)
        evaluated2, _ = test_l2.both(program)
        assert (cpython, evaluated, evaluated2) == (("y z\n",) * 3 if program is D23 else ("z y\n", "y z\n", "y z\n"))
    if shutil.which("g++") is None:
        return
    env = dict(os.environ, PYTHONHASHSEED="0")
    for program, want in ((D23, "y z\n"), (D23_READ, "z y\n")):
        with tempfile.TemporaryDirectory() as tmp:
            prog = Path(tmp, "prog.py")
            prog.write_text(textwrap.dedent(program), encoding="utf-8")
            ref = subprocess.run([sys.executable, str(prog)], capture_output=True, text=True, check=False, env=env, cwd=tmp)
            got = subprocess.run([str(build(prog, "prog.py"))], capture_output=True, text=True, check=False, env=env, cwd=tmp)
        assert (ref.stdout, ref.returncode) == (want, 0)
        assert (got.stdout, got.returncode) == (want, 0), got.stderr
