"""Review R52 of 2026-12-07 (range a5b1f65..55e12aa), compiled against CPython: one program for each finding fixed.

agy (Gemini 4 Carbon, G52) read the io area: `_io`'s four base classes and `io.StringIO` in C++, and `print` in C++; seven
Sonnet reviewers (S52) the rest of the range. The review log has the 30 findings as RL-1150 to RL-1179. Each program here
is the report's reproduction, widened where the finding was one of a class, run under CPython and compiled: standard
output, the exit status and standard error must agree. A class with a sweep of its own has it in a test of its own
(RL-1169: pipeline/tests/test_index_resizes.py).

Run under pytest or directly: python3 -m pipeline.tests.test_review_2026_12_07_r52
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from pipeline.build import build
from pipeline.tests.test_review_2026_11_19 import same

FINDINGS: list[tuple[str, str, str]] = [
    ('RL-1150', 'an explicit __del__ of an exact StringIO, BytesIO or BufferedRWPair closes it', r'''
import io
s = io.StringIO("hello")
s.__del__()
print("StringIO:", s.closed)
b = io.BytesIO(b"hello")
b.__del__()
print("BytesIO:", b.closed)
p = io.BufferedRWPair(io.BytesIO(b"a"), io.BytesIO())
p.__del__()
print("BufferedRWPair:", p.closed)
class Sub(io.StringIO):
    def close(self):
        print("Sub.close")
        super().close()
x = Sub()
x.__del__()
print("Sub:", x.closed)
'''),
    ('RL-1151', 'an exact StringIO, BytesIO or BufferedRWPair dying inside a finaliser the collector runs calls no close', r'''
import gc
import io
events = []
makers = [("StringIO", lambda: io.StringIO("hi")), ("BytesIO", lambda: io.BytesIO(b"hi")),
          ("pair", lambda: io.BufferedRWPair(io.BytesIO(b"a"), io.BytesIO())),
          ("subclass", lambda: type("S", (io.StringIO,), {})())]
for name, make in makers:
    class Holder:
        def __del__(self):
            s = make()
            s.close = lambda: events.append(name + " close")
            del s
            events.append(name + " after")
    h = Holder()
    h.cycle = h
    del h
    gc.collect()
    s = make()
    s.close = lambda: events.append(name + " close at its count")
    del s
    s = make()
    s.close = lambda: events.append(name + " close in a cycle")
    s.cycle = s
    del s
    gc.collect()
print(events)
'''),
    ('RL-1152', "an OSError whose errno is EINTR in its low 32 bits is retried, as the C's int keeps it", r'''
import errno
import io
class Code:
    def __init__(self, v): self.v = v
    def __index__(self): return self.v
class Big(int):
    pass
for given in [(1 << 32) + errno.EINTR, -(1 << 32) + errno.EINTR, Big(errno.EINTR), Code((1 << 32) + errno.EINTR), (1 << 64) + errno.EINTR,
              errno.EINTR + 1, "4", None]:
    class R(io.RawIOBase):
        def __init__(self):
            self.n = 0
        def readable(self):
            return True
        def read(self, sz=-1):
            self.n += 1
            if self.n == 1:
                e = OSError(1, "x")
                e.errno = given
                raise e
            return b"hi\n" if self.n == 2 else b""
    r = R()
    try:
        print("readline", r.readline(), r.n)
    except OSError as e:
        print("readline raised", type(e.errno).__name__, r.n)
    r = R()
    try:
        print("readlines", r.readlines(), r.n)
    except OSError as e:
        print("readlines raised", r.n)
'''),
    ('RL-1153', 'RawIOBase.read(n) gives as many bytes as readinto said, though readinto shrank its buffer', r'''
import io
class ClearReadinto(io.RawIOBase):
    def readinto(self, b):
        b.clear()
        return 3
class ShrinkReadinto(io.RawIOBase):
    def readinto(self, b):
        b[:] = b"a"
        return 4
class GrowReadinto(io.RawIOBase):
    def readinto(self, b):
        b.extend(b"xyz")
        return 4
r1 = ClearReadinto().read(5)
r2 = ShrinkReadinto().read(5)
r3 = GrowReadinto().read(5)
print(len(r1), len(r2), r2[:1], len(r3))
class Held(io.RawIOBase):
    def readinto(self, b):
        self.view = memoryview(b)
        b2 = self.view
        return 2
try:
    Held().read(5)
except BufferError as e:
    print("BufferError", e)
'''),
    ('RL-1154', "a slotted subclass of an io base clears its slots before its weak references, as iobase_dealloc runs after them", r'''
import io
import weakref
events = []
class Marker:
    def __init__(self, name):
        self.name = name
    def __del__(self):
        events.append("del_" + self.name)
for base in (io.IOBase, io.RawIOBase, io.BufferedIOBase, io.TextIOBase):
    class SubSlotsIO(base):
        __slots__ = ("s", "t")
        def close(self):
            events.append("close")
            super().close()
    x = SubSlotsIO()
    x.t = Marker("t")
    x.s = Marker("s")
    x.d = Marker("dict")
    w = weakref.ref(x, lambda r: events.append("weak"))
    del x
    print(base.__name__, events)
    events.clear()
    class Plain(base):
        pass
    y = Plain()
    y.d = Marker("dict")
    w = weakref.ref(y, lambda r: events.append("weak"))
    del y
    print(base.__name__, "plain", events)
    events.clear()
'''),
    ('RL-1155', 'del obj.__class__ raises TypeError, as object_set_class refuses it', r'''
class C:
    pass
class S:
    __slots__ = ("a",)
import types
for o in (C(), S(), [], 5, enumerate("a"), zip(), types.SimpleNamespace(), types.ModuleType("m")):
    try:
        del o.__class__
    except BaseException as e:
        print("del", type(e).__name__, e)
    try:
        object.__delattr__(o, "__class__")
    except BaseException as e:
        print("object.__delattr__", type(e).__name__, e)
    try:
        type(o).__class__.__delete__(o)
    except BaseException as e:
        print("__delete__", type(e).__name__, e)
    try:
        object.__dict__["__class__"].__delete__(o)
    except BaseException as e:
        print("object's __delete__", type(e).__name__, e)
'''),
    ('RL-1169', "an __index__ that empties or shrinks the list it indexes (the report's rows a to i)", r'''
class Ix:
    def __init__(self, l, act): self.l, self.act = l, act
    def __index__(self):
        if self.act == "clear": del self.l[:]
        elif self.act == "grow": self.l.extend(range(100))
        elif self.act == "shrink": del self.l[3:]
        return 2
def run(label, f):
    try:
        print(label, f())
    except Exception as e:
        print(label, type(e).__name__, e)
l = list(range(10)); run("a", lambda: l[Ix(l, "clear"):8:1])
l = list(range(10)); run("b", lambda: l.__delitem__(slice(Ix(l, "clear"), 8))); print(l)
l = list(range(10)); run("c", lambda: l.__delitem__(slice(Ix(l, "shrink"), 8, 1))); print(l)
l = list(range(10)); run("d", lambda: l[Ix(l, "shrink"):8:1])
l = list(range(10)); run("e", lambda: l.__setitem__(slice(Ix(l, "grow"), 8), [1, 2])); print(len(l))
l = list(range(10)); run("f", lambda: l.__setitem__(slice(Ix(l, "grow"), 8, 2), [1, 2, 3])); print(len(l))
b = bytearray(range(10)); run("g", lambda: b.__setitem__(slice(Ix(b, "clear"), 8), b"\1\2")); print(b)
b = bytearray(range(10)); run("h", lambda: b.__setitem__(slice(Ix(b, "shrink"), 8, 2), b"\1\2\3")); print(b)
b = bytearray(range(10)); run("i", lambda: len(b[Ix(b, "clear"):8:1]))
l = list(range(10)); run("j", lambda: l[Ix(l, "clear")])
b = bytearray(range(10)); run("k", lambda: b.index(2, Ix(b, "clear")))
'''),
    ('RL-1170', "a bytearray's slice assignment from a value that is not a bytearray reads the slice twice; an empty value deletes an extended slice", r'''
log = []
class Ix:
    def __init__(self, v, n): self.v, self.n = v, n
    def __index__(self): log.append(self.n); return self.v
b = bytearray(range(10))
b[Ix(2, "a"):Ix(4, "b")] = [1]
print(log, b)
b[Ix(2, "c"):Ix(8, "d"):Ix(3, "e")] = [1, 2]
print(log, b)
b[Ix(1, "f"):Ix(3, "g")] = b"xy"
print(log, b)
b[Ix(1, "h"):Ix(3, "i")] = bytearray(b"zw")
print(log, b)
b[::2] = b""
print(b)
b[0:1] = b
print(b)
for bad in (5, 2.5, 1j, "ab", object()):
    try:
        b[0:1] = bad
    except TypeError as e:
        print(type(bad).__name__, e)
m = memoryview(b)
try:
    del b[::2]
except BufferError as e:
    print("BufferError", e)
try:
    del b[5:5:2]
except BufferError as e:
    print("BufferError empty", e)
m.release()
'''),
    ('RL-1179', "object's docstring is the whole text, for the type, its dict and an instance", r'''
print(repr(object().__doc__))
print(repr(object.__dict__['__doc__']))
print(repr(object.__doc__))
class C:
    pass
print(repr(C().__doc__), repr(C.__doc__))
'''),
    ('RL-1171', 'the class of RL-1171 to RL-1173: argument errors as _PyArg_UnpackKeywords, _PyArg_CheckPositional and tp_name word them', r'''
import binascii, codecs, collections, contextvars, csv, functools, io, itertools, math, os, re, struct, time, typing
import _codecs
import string.templatelib as tl

p = re.compile("a")
calls = [
    ("os.stat_result", lambda: os.stat_result(zz=1)),
    ("time.struct_time", lambda: time.struct_time(zz=1)),
    ("ParamSpec", lambda: typing.ParamSpec(zz=1)),
    ("TypeVarTuple", lambda: typing.TypeVarTuple(zz=1)),
    ("TypeVar", lambda: typing.TypeVar(zz=1)),
    ("TypeAliasType", lambda: typing.TypeAliasType(zz=1)),
    ("ParamSpecArgs", lambda: typing.ParamSpecArgs(zz=1)),
    ("ParamSpecKwargs", lambda: typing.ParamSpecKwargs(zz=1)),
    ("Interpolation", lambda: tl.Interpolation(zz=1)),
    ("cmp_to_key", lambda: functools.cmp_to_key(zz=1)),
    ("reduce", lambda: functools.reduce(zz=1)),
    ("a2b_base64", lambda: binascii.a2b_base64(zz=1)),
    ("b2a_hex", lambda: binascii.b2a_hex(zz=1)),
    ("crc32", lambda: binascii.crc32(zz=1)),
    ("a2b_hex", lambda: binascii.a2b_hex(zz=1)),
    ("deque", lambda: collections.deque(zz=1)),
    ("ContextVar", lambda: contextvars.ContextVar(zz=1)),
    ("_codecs.encode", lambda: _codecs.encode(zz=1)),
    ("_codecs.utf_8_decode", lambda: _codecs.utf_8_decode(zz=1)),
    ("_codecs.lookup", lambda: _codecs.lookup(zz=1)),
    ("csv.reader", lambda: csv.reader(zz=1)),
    ("csv.writer", lambda: csv.writer(zz=1)),
    ("math.prod", lambda: math.prod(zz=1)),
    ("math.nextafter", lambda: math.nextafter(zz=1)),
    ("pattern.match", lambda: p.match(zz=1)),
    ("pattern.sub", lambda: p.sub(zz=1)),
    ("pattern.split", lambda: p.split(zz=1)),
    ("re.compile", lambda: re.compile(zz=1)),
    ("accumulate", lambda: itertools.accumulate(zz=1)),
    ("combinations", lambda: itertools.combinations(zz=1)),
    ("permutations", lambda: itertools.permutations(zz=1)),
    ("groupby", lambda: itertools.groupby(zz=1)),
    ("count", lambda: itertools.count(zz=1)),
    ("islice", lambda: itertools.islice(zz=1)),
    ("zip_longest", lambda: itertools.zip_longest(zz=1)),
    ("batched", lambda: itertools.batched(zz=1)),
    ("pairwise", lambda: itertools.pairwise(zz=1)),
    ("struct.Struct", lambda: struct.Struct(zz=1)),
    ("struct.pack", lambda: struct.pack(zz=1)),
    ("struct.unpack", lambda: struct.unpack(zz=1)),
    ("struct.iter_unpack", lambda: struct.iter_unpack(zz=1)),
    ("io.open", lambda: io.open(zz=1)),
    ("io.FileIO", lambda: io.FileIO(zz=1)),
    ("io.TextIOWrapper", lambda: io.TextIOWrapper(zz=1)),
    ("io.BufferedReader", lambda: io.BufferedReader(zz=1)),
    ("io.BufferedWriter", lambda: io.BufferedWriter(zz=1)),
    ("io.BufferedRWPair", lambda: io.BufferedRWPair(zz=1)),
    ("io.BytesIO", lambda: io.BytesIO(zz=1)),
    ("io.StringIO", lambda: io.StringIO(zz=1)),
    ("io.IncrementalNewlineDecoder", lambda: io.IncrementalNewlineDecoder(zz=1)),
    ("io.text_encoding", lambda: io.text_encoding(zz=1)),
    ("sentinel", lambda: sentinel(zz=1)),
    ("memoryview", lambda: memoryview(zz=1)),
    ("int", lambda: int(zz=1)),
    ("str", lambda: str(zz=1)),
    ("bytes", lambda: bytes(zz=1)),
    ("sorted", lambda: sorted(zz=1)),
    ("enumerate", lambda: enumerate(zz=1)),
    ("compile", lambda: compile(zz=1)),
    ("round", lambda: round(zz=1)),
    ("pow", lambda: pow(zz=1)),
    ("print", lambda: print(zz=1)),
    ("open", lambda: open(zz=1)),
    ("os.open", lambda: os.open(zz=1)),
    ("os.stat", lambda: os.stat(zz=1)),
    ("os.scandir", lambda: os.scandir(zz=1)),
]
for name, f in calls:
    try:
        f()
        print(name, "ok")
    except Exception as e:
        print(name, type(e).__name__, e)
import sys as _sys
more = [
    ("sentinel 3", lambda: sentinel('a', 'b', 'c')),
    ("sentinel kw", lambda: sentinel('a', zz=1)),
    ("pack_into", lambda: struct.pack_into(zz=1)),
    ("from_bytes", lambda: int.from_bytes(zz=1)),
    ("set_int_max_str_digits", lambda: _sys.set_int_max_str_digits(zz=1)),
    ("pow by name and position", lambda: pow(2, base=2, zz=1)),
    ("round by name and position", lambda: round(2, number=2)),
    ("structseq by name and position", lambda: os.stat_result((0,) * 10, sequence=1, zz=1)),
    ("ParamSpec by name and position", lambda: typing.ParamSpec("P", name="Q", zz=1)),
    ("Interpolation by name and position", lambda: tl.Interpolation(1, value=2, zz=1)),
    ("Sub(UnicodeDecodeError)", lambda: type("Sub", (UnicodeDecodeError,), {})(a=1)),
    ("binascii.Error", lambda: binascii.Error(zz=1)),
    ("binascii.Incomplete", lambda: binascii.Incomplete(zz=1)),
    ("slice kw", lambda: slice(start=1)),
    ("slice none", lambda: slice()),
    ("slice four", lambda: slice(1, 2, 3, 4)),
    ("slice.__new__ kw", lambda: slice.__new__(slice, start=1)),
    ("OSError sub", lambda: type("OS", (OSError,), {})(zz=1)),
    ("StopIteration sub", lambda: type("SI", (StopIteration,), {})(zz=1)),
    ("SyntaxError sub", lambda: type("SE", (SyntaxError,), {})(zz=1)),
    ("SystemExit sub", lambda: type("SX", (SystemExit,), {})(zz=1)),
    ("UnicodeTranslateError sub", lambda: type("UT", (UnicodeTranslateError,), {})(zz=1)),
    ("ValueError sub", lambda: type("VE", (ValueError,), {})(zz=1)),
]
for name, f in more:
    try:
        f()
        print(name, "ok")
    except Exception as e:
        print(name, type(e).__name__, e)
'''),
    ('RL-1156', "the truth of a program's subclass of enumerate, zip, map, filter and the io kinds asks its __bool__ and __len__", r'''
import io
class B(zip):
    def __bool__(self): print("  __bool__"); return False
class L(enumerate):
    def __len__(self): print("  __len__"); return 0
class M(map):
    def __len__(self): return -1
class F(filter):
    def __bool__(self): return 1
class S(io.StringIO):
    def __len__(self): return 0
class R(io.RawIOBase):
    def __bool__(self): return False
b, l = B("ab"), L("ab")
print(bool(b), "yes" if b else "no", not b, bool(l), "yes" if l else "no", [1 for _ in range(1) if l])
print(b and 1, b or 2, any([b]), len(list(filter(None, [b, l]))))
for o in (M(abs, []), F(None, [])):
    try:
        print(bool(o))
    except Exception as e:
        print(type(e).__name__, e)
print(bool(S()), bool(R()), bool(io.StringIO()), bool(enumerate("")), bool(zip()))
'''),
    ('RL-1160', "a comprehension's outermost iterable and a for statement's are reported at the iterable's line", r'''
import traceback
def lines(f):
    try:
        f()
    except TypeError as e:
        return [t.lineno for t in traceback.extract_tb(e.__traceback__)]
def f1():
    return [
        y
        for y in 3
    ]
def f2():
    return {
        y
        for y in
        3
    }
def f3():
    return {y: 1
            for y in 3}
def f4():
    for x in \
            3:
        pass
def f5():
    return [y for y in [1]
            for z in 3]
for f in (f1, f2, f3, f4, f5):
    print(f.__name__, lines(f))
class C:
    try:
        r = [y
             for y in 4]
    except TypeError as e:
        print("class", [t.lineno for t in traceback.extract_tb(e.__traceback__)])
'''),
    ('RL-1161', "an attribute read, store, delete and method look-up on a continuation line are reported at the name's line", r'''
import traceback
class O:
    __slots__ = ()
o = O()
def run(label, f):
    try:
        f()
    except AttributeError as e:
        print(label, [t.lineno for t in traceback.extract_tb(e.__traceback__)])
def load():
    return (o
            .nope)
def store():
    (o
     ).nope = 1
def store2():
    o.\
        nope = 1
def delete():
    del (o
         .nope)
def method():
    return (o
            .nope())
def chained():
    return (o.__class__
            .__name__
            .nope)
def in_comprehension():
    return [v for v in [1] if (o
                               .nope)]
for f in (load, store, store2, delete, method, chained, in_comprehension):
    run(f.__name__, f)
'''),
    ('RL-1164', 'exec with a dict subclass that overrides its item access stops by name; one that overrides nothing runs', r'''
class Plain(dict):
    pass
d = Plain(p=1)
exec("def ff():\n return p\nr = ff()\n", d)
print("plain", d["r"])
'''),
    ('RL-1165', "_getframemodulename and sentinel stop once the module rebinds __name__", r'''
import collections
print(collections.namedtuple("X", "a").__module__, sentinel("S").__module__)
'''),
    ('RL-1167', "an import in a staged text uses the text's own builtins: a missing __import__ is ImportError, a replacement is called", r'''
import builtins
calls = []
def myimp(name, *a, **k):
    calls.append(name)
    return builtins.__import__(name, *a, **k)
g = {"__builtins__": {"__import__": myimp, "__name__": "bn"}}
exec("import sys\nr = sys.__name__", g)
print("r", g["r"], calls)
for text in ("import sys", "from sys import path"):
    try:
        exec(text, {"__builtins__": {}, "__name__": "g3"})
        print(text, "no error")
    except ImportError as e:
        print(text, type(e).__name__, e)
try:
    eval("len('ab')", {"__builtins__": {}})
except NameError as e:
    print("NameError", e)
print(eval("len('ab')", {"__builtins__": {"len": len}}))
'''),
    ('RL-1168', "an order between a naive and an aware time or datetime raises in the C module's words", r'''
import datetime
naive, aware = datetime.datetime(2020, 1, 1), datetime.datetime(2020, 1, 1, tzinfo=datetime.timezone.utc)
for f in (lambda: naive < aware, lambda: aware > naive, lambda: naive == aware, lambda: datetime.time(1) < datetime.time(1, tzinfo=datetime.timezone(datetime.timedelta(hours=1))),
          lambda: datetime.time(1) == datetime.time(1, tzinfo=datetime.timezone(datetime.timedelta(hours=1)))):
    try:
        print(f())
    except TypeError as e:
        print("TypeError", e)
'''),
    ('RL-1175', "a C type's own tp_setattro words its error without 'and no __dict__' (decimal.Context), the generic one with it", r'''
import collections
import decimal
import functools
import io
import itertools
import operator
import re
import struct
import zlib

samples = [
    ("Context", decimal.Context()), ("Decimal", decimal.Decimal(1)), ("Pattern", re.compile("a")), ("Match", re.match("a", "a")),
    ("count", itertools.count()), ("chain", itertools.chain()), ("deque", collections.deque()), ("defaultdict", collections.defaultdict()),
    ("partial", functools.partial(len)), ("itemgetter", operator.itemgetter(1)), ("Struct", struct.Struct("b")),
    ("compressobj", zlib.compressobj()), ("BytesIO", io.BytesIO()), ("StringIO", io.StringIO()), ("list", []), ("int", 1),
    ("str", ""), ("object", object()), ("enumerate", enumerate("")), ("zip", zip()), ("slice", slice(1)), ("range", range(1)),
    ("property", property()), ("staticmethod", staticmethod(len)), ("SimpleNamespace", __import__("types").SimpleNamespace()),
    ("lru", functools.lru_cache(len)), ("cmp_to_key", functools.cmp_to_key(len)(1)), ("OrderedDict", collections.OrderedDict()),
    ("Counter", collections.Counter()), ("LocalContext", decimal.localcontext()), ("TextIOWrapper", io.TextIOWrapper(io.BytesIO())),
]
for name, o in samples:
    try:
        o.zz_new = 1
        print(name, "set")
    except Exception as e:
        print(name, type(e).__name__, e)
    if name in ("list", "int", "str", "object", "enumerate", "zip", "slice", "range", "property", "staticmethod", "SimpleNamespace"):
        continue                                 # object.__setattr__ on a C++ type's object stops by name (older, not this finding)
    try:
        object.__setattr__(o, "zz_new2", 1)
        print(name, "object.__setattr__ set")
    except Exception as e:
        print(name, "object.__setattr__", type(e).__name__, e)
'''),
    ('RL-1178', "a METH_METHOD method binds as builtin_method, whose __doc__ is None; another as builtin_function_or_method", r'''
import _md5, _sha2, decimal, io, os, re, types, zlib   # hashlib's objects are _hashlib's in CPython (no OpenSSL here: D-20)
D = decimal.Decimal
samples = [("Decimal.quantize", D(1).quantize), ("Decimal.is_nan", D(1).is_nan), ("Decimal.from_float", D.from_float),
           ("Decimal.__round__", D(1).__round__), ("Context.add", decimal.Context().add), ("Context.copy", decimal.Context().copy),
           ("Pattern.match", re.compile("a").match), ("Pattern.sub", re.compile("a").sub), ("Match.group", re.match("a", "a").group),
           ("Compress.compress", zlib.compressobj().compress), ("Decompress.decompress", zlib.decompressobj().decompress),
           ("sha256.copy", _sha2.sha256().copy), ("md5.copy", _md5.md5().copy), ("BytesIO.read", io.BytesIO().read),
           ("BytesIO.getbuffer", io.BytesIO().getbuffer), ("StringIO.read", io.StringIO().read), ("FileIO.read", io.FileIO(os.devnull).read),
           ("IOBase.seek", io.IOBase().seek), ("IOBase.close", io.IOBase().close), ("RawIOBase.read", io.RawIOBase().read),
           ("BufferedIOBase.read", io.BufferedIOBase().read), ("TextIOBase.read", io.TextIOBase().read), ("list.append", [].append)]
for name, m in samples:
    print(name, type(m).__name__, m.__doc__ is None, type(m).__mro__[1].__name__, isinstance(m, types.BuiltinMethodType))
print(type(D(1).quantize).__doc__, types.BuiltinMethodType.__name__)
'''),
    ('RL-1163', "a dict display lets go of a repeated key and the value it replaced as BUILD_MAP's stack does, last pushed first", r'''
class H:
    def __init__(self, n): self.n = n
    def __hash__(self): print("  hash", self.n); return 1
    def __eq__(self, o): print("  eq", self.n, o.n); return True
    def __del__(self): print("  del H", self.n)
class V:
    def __init__(self, n): self.n = n
    def __del__(self): print("  del V", self.n)
def f(): return {H(0): V(0), H(1): V(1)}
r = f(); print("dict literal built"); r = None
def g(): return {H(0): V(0), H(1): V(1), H(2): V(2)}
r = g(); print("three built"); r = None
def h(k): return {k: V(0), H(1): V(1)}
k = H(5)
r = h(k); print("a variable's key"); r = None
'''),
    ('RL-1167', "a class statement looks __build_class__ up in its frame's builtins before its bases: missing, CPython's NameError", r'''
import builtins
seen = []
def base():
    seen.append("base")
    return object
for label, g in (("empty", {"__builtins__": {}}), ("only print", {"__builtins__": {"print": print}})):
    g["base"] = base
    try:
        exec("class A(base()): pass", g)
        print(label, "made")
    except NameError as e:
        print(label, type(e).__name__, e, seen)
g = {"__builtins__": dict(vars(builtins))}
exec("class B:\n    x = 1\nr = B.x", g)
print("a copy of the builtins", g["r"])
g = {"__builtins__": builtins}
exec("class C: pass\nr = C.__name__", g)
print("the module", g["r"])
print(repr(builtins.__build_class__), builtins.__build_class__.__name__, type(builtins.__build_class__).__name__)
saved = builtins.__build_class__
del builtins.__build_class__
try:
    class D:
        pass
except NameError as e:
    print("deleted", e)
finally:
    builtins.__build_class__ = saved
class E:
    pass
print("restored", E.__name__)
'''),
]


# compiled alone: what CPython cannot run, or what the program stops at by name (the runtime's own outcome, its words)
COMPILED: list[tuple[str, str, str, int, str]] = [
    ('RL-1157', 'a chain of 200,000 nested iterators of each kind ends in RecursionError (D-17), not a crash; CPython crashes there', r"""
for kind in ("enumerate", "zip", "map", "filter"):
    it = iter([1])
    for i in range(200000):
        it = {"enumerate": enumerate, "zip": zip, "map": lambda x: map(abs, x), "filter": lambda x: filter(None, x)}[kind](it)
    try:
        next(it)
        print(kind, "next ok")
    except RecursionError:
        print(kind, "RecursionError")
    del it
""", 0, "enumerate RecursionError\nzip RecursionError\nmap RecursionError\nfilter RecursionError\n"),
    ('RL-1167b', "a class statement where the builtins' __build_class__ was replaced stops by name", r"""
def hook(func, name, *bases, **kw):
    return None
exec("class A: pass", {"__builtins__": {"__build_class__": hook}})
""", 70, "bella: not implemented: a class statement where the builtins' __build_class__ was replaced"),
    ('RL-1167c', "builtins.__build_class__ called directly stops by name (E-01)", r"""
import builtins
builtins.__build_class__(lambda: None, "C")
""", 70, "bella: not implemented: builtins.__build_class__ (builtins.__build_class__ called directly"),
    ('RL-1164', 'exec into a dict subclass whose __getitem__ CPython would call stops by name', r"""
class DD(dict):
    def __getitem__(self, k):
        return dict.__getitem__(self, k)
exec("def ff():\n return p\n", DD(p=1))
""", 70, "bella: not implemented: exec() with globals of a dict subclass that overrides its item access"),
    ('RL-1166', 'a dict subclass as a staged text\'s __builtins__ that overrides __missing__ stops by name', r"""
class BB(dict):
    def __missing__(self, k):
        return k
exec("r = 1", {"__builtins__": BB(len=len)})
""", 70, "bella: not implemented: exec() with __builtins__ of a dict subclass that overrides its item access"),
    ('RL-1165', 'sentinel() and _getframemodulename after the module rebinds __name__ stop by name', r"""
__name__ = "renamed"
print(sentinel("S").__module__)
""", 70, "bella: not implemented: sentinel() in a module whose __name__ was rebound"),
]


def test_compiled(case: tuple[str, str, str, int, str]) -> None:
    if shutil.which("g++") is None:
        return
    _, _, source, status, expected = case
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text(source, encoding="utf-8")
        got = subprocess.run([str(build(prog, "prog.py"))], capture_output=True, text=True, check=False, cwd=tmp, stdin=subprocess.DEVNULL,
                             env=dict(os.environ, PYTHONHASHSEED="0"), timeout=600)
    assert got.returncode == status, (got.returncode, got.stdout[-500:], got.stderr[-500:])
    assert (got.stdout if status == 0 else got.stderr).startswith(expected) or expected in got.stderr, (got.stdout[-500:], got.stderr[-500:])



def pytest_generate_tests(metafunc: Any) -> None:
    if "finding" in metafunc.fixturenames:
        metafunc.parametrize("finding", FINDINGS, ids=[f"{rl}-{name}" for rl, name, _ in FINDINGS])
    if "case" in metafunc.fixturenames:
        metafunc.parametrize("case", COMPILED, ids=[f"{rl}-{name}" for rl, name, *_ in COMPILED])


def test_finding(finding: tuple[str, str, str]) -> None:
    same(finding[2])


def test_the_dry_runs_key_holds_the_phase_1_configuration() -> None:
    """The dry run imports through conformance/simulate and the replaced functions (runtime/replaced): a program's record keyed
    without them kept a failed import (a NameError of phase 1's _pydatetime stand-in, 2026-12-08) after its fix."""
    from pipeline.staging import run
    root = Path(__file__).resolve().parents[2]
    wanted = {*(root / "conformance" / "simulate").glob("*.py"), *(root / "runtime" / "replaced").glob("*.py")}
    assert wanted and wanted <= set(run.INPUTS), sorted(map(str, wanted - set(run.INPUTS)))


if __name__ == "__main__":
    test_the_dry_runs_key_holds_the_phase_1_configuration()
    for item in FINDINGS:
        test_finding(item)
    for case in COMPILED:
        test_compiled(case)
    print("ok")
