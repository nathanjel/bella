"""Review A55 of 2026-12-10 (phase 2's C4, cf891fb..51f46ab: the method form and the type lookup cache), compiled against
CPython: one program for each finding.

codex (gpt-6.2-astra) read the method call without a bound method object (54757fe) and the type lookup cache (51f46ab); the
review log has its six findings as RL-1195 to RL-1200, of which RL-1198 (super's read once CPython's place is specialised) is
the author's and has no row here. Each program is the report's reproduction, widened where the finding was one of a class,
run under CPython and compiled: standard output, the exit status and standard error must agree. C-3-104 holds RL-1195 on
every leg.

Run under pytest or directly: python3 -m pipeline.tests.test_review_2026_12_10_a55
"""
from __future__ import annotations

from typing import Any

from pipeline.tests.test_review_2026_11_19 import same

FINDINGS: list[tuple[str, str, str]] = [
    ('RL-1195', "a call of an attribute of a name the module imports is a read and a call, wherever the name is", r'''
from math import pi as imported
import json as shadowed

events = []

class Value:
    def __init__(self, label):
        self.label = label
    def __del__(self):
        events.append(self.label)

class Parent:
    def m(self):
        return 17

class Failure(Parent):
    @property
    def m(self):
        raise AttributeError()

imported = Failure()

def module_level():
    try:
        imported.m()
    except AttributeError as e:
        print("module-level", e.name, e.obj is imported)

def local(shadowed):
    try:
        shadowed.m()
    except AttributeError as e:
        print("local", e.name, e.obj is shadowed)

def other(x):
    try:
        x.m()
    except AttributeError as e:
        print("other", e.name, e.obj is x)

def nested():
    def inner(shadowed):
        try:
            return shadowed.m()
        except AttributeError as e:
            return e.name, e.obj is shadowed
    print("nested", inner(Failure()))

def dict_order(shadowed):
    seed = Parent()
    seed.first = 0
    seed.second = 0
    del shadowed.__dict__
    shadowed.m()
    shadowed.second = Value("second")
    shadowed.first = Value("first")
    del shadowed

module_level()
local(Failure())
other(Failure())
nested()
dict_order(Parent())
print("died", events)
print("lambda", (lambda shadowed: shadowed.m())(Parent()))
'''),
    ('RL-1196', "a method_descriptor or wrapper_descriptor is given unbound: the call checks the receiver after the arguments", r'''
events = []

def arg():
    events.append("arg")
    return 1

def stop():
    events.append("stop")
    raise LookupError()

class Foreign:
    append = list.append
    add = int.__add__
    upper = str.upper
    make = dict.__dict__["fromkeys"]

class L(list):
    pass

def result(label, f):
    events.clear()
    try:
        value = f()
    except Exception as e:
        value = type(e).__name__
    print(label, value, events)

o = Foreign()
result("foreign append", lambda: o.append(arg()))
result("foreign append raising", lambda: o.append(stop()))
result("foreign wrapper", lambda: o.add(arg()))
result("foreign no args", lambda: o.upper())
result("foreign classmethod", lambda: o.make(arg()))
lst = [1]
result("own append", lambda: (lst.append(arg()), lst)[1])
result("own add", lambda: (5).__add__(arg()))
result("subclass append", lambda: (L([0]).append(arg())))
result("str method", lambda: "ab".upper())
result("too many", lambda: lst.append(1, 2))
result("unbound", lambda: list.append(lst, arg()))
result("unbound foreign", lambda: list.append(o, arg()))
for _ in range(3):
    result("loop", lambda: lst.append(arg()))
print(len(lst))
'''),
    ('RL-1197', "a method call that only the class's __getattr__ answers gives its error the name and the object", r'''
events = []

class Hook:
    def __getattr__(self, name):
        events.append(name)
        raise AttributeError()

class Gives:
    def __getattr__(self, name):
        return lambda: name

class Raises:
    def __getattr__(self, name):
        raise KeyError(name)

def f(obj):
    try:
        return obj.m()
    except AttributeError as e:
        return (e.name, e.obj is obj)
    except KeyError as e:
        return ("KeyError", e.args)

for obj in (Hook(), Hook(), Gives(), Raises()):
    events.clear()
    print(type(obj).__name__, f(obj), events)
'''),
    ('RL-1199', "an AttributeError of the dict's probe is cleared where the read suppresses: a hook, or an optional read", r'''
events = []

class Key:
    def __init__(self, exc):
        self.exc = exc
    def __hash__(self):
        return hash("m")
    def __eq__(self, other):
        events.append("eq")
        raise self.exc

class Parent:
    def m(self):
        return 17

class Hooked(Parent):
    def __getattr__(self, name):
        events.append("hook")
        return lambda: "hook"

class Nothing:
    def __getattr__(self, name):
        events.append("hook " + name)
        return lambda: "hook"

def show(label, f):
    events.clear()
    try:
        value = f()
    except Exception as e:
        value = (type(e).__name__, getattr(e, "name", None))
    print(label, value, events)

for exc in (AttributeError(), KeyError("k")):
    tag = type(exc).__name__
    for cls in (Parent, Hooked, Nothing):
        o = cls()
        o.__dict__[Key(exc)] = 1
        show(f"{tag} {cls.__name__} call", lambda: o.m())
        show(f"{tag} {cls.__name__} read", lambda: o.m)
        show(f"{tag} {cls.__name__} hasattr", lambda: hasattr(o, "m"))
        show(f"{tag} {cls.__name__} getattr default", lambda: getattr(o, "m", "default"))
'''),
    ('RL-1200', "a site's InstanceDict entry that misses probes the storage once, and still finds another object's field", r'''
events = []

class Key:
    def __hash__(self):
        return hash("m")
    def __eq__(self, other):
        events.append("eq")
        return self.present

class Parent:
    def m(self):
        return 17

class Fields:
    def __init__(self, v):
        self.v = v

def f(obj):
    return obj.m()

def g(obj):
    return obj.v

key = Key()
key.present = True
o = Parent()
o.__dict__[key] = lambda: "shadow"
for flag in (True, False, False, True):
    key.present = flag
    events.clear()
    print("probe", flag, f(o), events)

exposed = Fields(1)
exposed.__dict__["v"] = 2
plain = Fields(3)
for obj in (exposed, plain, exposed, plain):
    print("field", g(obj))
del exposed.__dict__["v"]
print("gone", getattr(exposed, "v", "none"))
for obj in (exposed, plain):
    try:
        print("after", g(obj))
    except AttributeError as e:
        print("after", type(e).__name__, e.name)
Fields.v = "class"
print("class", g(exposed), g(plain))
'''),
]


def pytest_generate_tests(metafunc: Any) -> None:
    if "finding" in metafunc.fixturenames:
        metafunc.parametrize("finding", FINDINGS, ids=[f"{rl}-{name}" for rl, name, _ in FINDINGS])


def test_finding(finding: tuple[str, str, str]) -> None:
    same(finding[2])


if __name__ == "__main__":
    for item in FINDINGS:
        test_finding(item)
    print("ok")
