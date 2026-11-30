"""memoryview, as far as phase 1 has it (the author's decisions of 2026-11-14, 2026-11-24 and 2026-11-28: Questions 40 and 62;
runtime/prelude/memoryview.py; cases C-6-25, C-6-27, C-6-28, C-7-100).

Seven programs, each run once under CPython and once compiled:

* SURFACE: what a view is made of and what refuses, with CPython's words; items, slices and keys of every kind; what a
  view says of itself; equality, hash, repr, iteration, `tobytes` and `tolist` with their argument checks; assignment of an
  item where the view is writable, and the refusals where it is not; the context manager; weak references.
* EDGES: contiguity (a strided view of one item is contiguous, one of none is not), iteration after a release, slices with
  `__index__` and None, comparison with views, bytes, bytearrays and bytes subclasses, the exporter's own hash asked first,
  what a released view refuses, `obj` of a slice, the Sequence ABC.
* CONSUMERS: 51 places that take bytes-like data, each with a contiguous view, a strided one and a released one (review A40's
  class: RL-893 to RL-897, RL-901): most take a simple buffer
  (BufferError for the strided), some copy (bytes(), bytearray(), slice assignment, %b, equality, hash), and some word the
  failure as a TypeError of their own (join, concatenation, str() with an encoding, re).
* REGULAR_EXPRESSIONS: re over a view of bytes and of a bytearray; the engine holds a buffer of the view itself, so a
  callback that releases it, or a scanner that is alive, is a BufferError.

* METHODS: `hex`, `count`, `index`, `toreadonly` and `cast` with every argument check of theirs, the items of the formats `b`
  and `c`, comparison across formats (which imports struct, as CPython's does), and slice assignment (case C-6-27).

* BUFFERS: `__buffer__` of bytes, bytearray and a view under every kind of flags, `__release_buffer__`, `memoryview._from_flags`,
  and `io.BytesIO.getbuffer()` with what its export refuses (case C-6-28).

* WRITTEN_INTO: every phase-1 function CPython writes into a buffer with (the sweep of Modules/ for
  `Py_buffer(accept={rwbuffer})` and PyBUF_WRITABLE: _struct.c's two pack_into, posixmodule.c's readinto, readv and preadv,
  fileio.c's, bytesio.c's and bufferedio.c's four readinto; fcntl's ioctl and _ssl's read are not phase 1), each with a
  bytearray and with views of every kind, and the hold each keeps while the program's code runs.

STOPS: what stops by name, each in a program of its own.

What stops by name and is not here: `__sizeof__`, pickling. Left out as well: `vars(memoryview)` lists only the names the
runtime has, as `vars(dict)` does (TODO.md).

Run under pytest or directly: python3 -m pipeline.tests.test_memoryview
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from pipeline.build import build
from pipeline.tests.test_review_2026_11_19 import same

SURFACE = r'''
import sys
def t(label, f):
    try: r = f(); print(label, "->", repr(r)[:120])
    except BaseException as e: print(label, "->", type(e).__name__ + ":", str(e)[:150])
m = memoryview(b"abcdef")
w = memoryview(bytearray(b"abc"))
gone = memoryview(b"x"); gone.release()
t("type", lambda: (type(m).__name__, type(m).__module__, type(m).__qualname__))
t("subclass", lambda: type("S", (memoryview,), {}))
t("memoryview('s')", lambda: memoryview("s"))
t("memoryview(5)", lambda: memoryview(5))
t("memoryview()", lambda: memoryview())
t("memoryview(b'', b'')", lambda: memoryview(b"", b""))
t("memoryview(x=b'')", lambda: memoryview(x=b""))
t("memoryview(object=b'a', x=1)", lambda: memoryview(object=b"a", x=1))
t("m[6]", lambda: m[6])
t("m['a']", lambda: m["a"])
t("m[1.5]", lambda: m[1.5])
t("m[::0]", lambda: m[::0])
t("m[True]", lambda: m[True])
t("m[...]", lambda: m[...])
t("m[()]", lambda: m[()])
t("m[0,]", lambda: m[0,])
t("m[0, 1]", lambda: m[0, 1])
t("m[2**70]", lambda: m[2**70])
class I:
    def __index__(self): return 2
t("m[I()]", lambda: m[I()])
t("m[I():]", lambda: m[I():].tobytes())
t("len gone", lambda: len(gone))
t("gone[0]", lambda: gone[0])
t("gone.format", lambda: gone.format)
t("gone.obj", lambda: gone.obj)
t("repr m", lambda: repr(m)[:13])
t("repr gone", lambda: repr(gone)[:22])
t("str m", lambda: str(m)[:13])
t("hash m", lambda: hash(m) == hash(b"abcdef"))
t("hash m[::2]", lambda: hash(m[::2]) == hash(b"ace"))
t("hash w", lambda: hash(w))
t("hash gone", lambda: hash(gone))
t("m == b'abcdef'", lambda: m == b"abcdef")
t("m == bytearray", lambda: m == bytearray(b"abcdef"))
t("m == m[:]", lambda: m == m[:])
t("m == 'abcdef'", lambda: m == "abcdef")
t("m != b'x'", lambda: m != b"x")
t("m < m", lambda: m < m)
t("gone == gone", lambda: gone == gone)
t("gone == b'x'", lambda: gone == b"x")
t("m == gone", lambda: m == gone)
t("m.__eq__(5)", lambda: m.__eq__(5))
t("list(m[:3])", lambda: list(m[:3]))
t("iter type", lambda: type(iter(m)).__name__)
t("iter gone", lambda: iter(gone))
t("reversed(m)", lambda: list(reversed(m))[:2])
t("b'a' in m", lambda: 97 in m)
t("m.tolist()", lambda: m[:2].tolist())
t("m.tobytes('C')", lambda: m.tobytes("C"))
t("m.tobytes('X')", lambda: m.tobytes("X"))
t("m.tobytes(order=None)", lambda: m.tobytes(order=None))
t("m.release(1)", lambda: m.release(1))
t("w[0] = 120", lambda: w.__setitem__(0, 120))
t("m[0] = 120", lambda: m.__setitem__(0, 120))
t("del w[0]", lambda: w.__delitem__(0))
t("nbytes shape strides", lambda: (m.nbytes, m.shape, m.strides, m.suboffsets, m.c_contiguous, m.f_contiguous, m.contiguous, m[::2].contiguous))
t("obj", lambda: m.obj is m.obj and type(m.obj).__name__)
t("obj of view of view", lambda: memoryview(m).obj is m.obj)
t("m.__enter__() is m", lambda: m.__enter__() is m)
t("gone.__enter__", lambda: gone.__enter__())
t("m.__exit__(1,2,3)", lambda: memoryview(b"a").__exit__(1, 2, 3))
t("m.__exit__()", lambda: memoryview(b"a").__exit__())
t("bytes(gone)", lambda: bytes(gone))
t("bool(m)", lambda: (bool(m), bool(memoryview(b""))))
t("dir extra", lambda: sorted(set(dir(m)) - set(dir(object))))
t("readonly set", lambda: setattr(m, "readonly", False))
t("attr set", lambda: setattr(m, "x", 1))
t("weakref", lambda: __import__("weakref").ref(m)() is m)

'''

EDGES = r'''
import sys
def t(label, f):
    try: r = f(); print(label.ljust(34), "->", repr(r)[:200])
    except BaseException as e: print(label.ljust(34), "->", type(e).__name__ + ":", str(e)[:150])
m = memoryview(b"abcdef")
t("one strided contiguous", lambda: (m[::5].contiguous, m[::5].strides, len(m[::5])))
t("empty strided contiguous", lambda: (m[2:2:3].contiguous, len(m[2:2:3]), m[2:2:3].strides))
t("reversed contiguous", lambda: (m[::-1].contiguous, m[::-1].strides))
t("crc of one strided", lambda: __import__("zlib").crc32(m[::5]))
t("crc of empty strided", lambda: __import__("zlib").crc32(m[2:2:3]))
t("crc of reversed", lambda: __import__("zlib").crc32(m[::-1]))
t("bytes join one strided", lambda: b"".join([m[::5]]))
it = iter(memoryview(b"ab"))
v2 = memoryview(b"xyz"); it2 = iter(v2); next(it2)
t("release with an iterator", lambda: v2.release())
t("next after release", lambda: next(it2))
t("iter of iter", lambda: iter(it) is it)
t("memory_iterator repr", lambda: repr(it)[:24])
t("length_hint", lambda: it.__length_hint__())
t("mv[int]", lambda: memoryview[int])
t("m.__len__()", lambda: m.__len__())
t("m.__getitem__(slice(1,2)).tobytes()", lambda: m.__getitem__(slice(1, 2)).tobytes())
t("slice with None", lambda: m[None:None].tobytes())
t("slice with __index__", lambda: m[slice(True, 3)].tobytes())
t("slice bad", lambda: m["a":2])
t("m[-1]", lambda: m[-1])
t("m[-7]", lambda: m[-7])
t("format of bytearray view", lambda: memoryview(bytearray(b"a")).format)
t("memoryview(memoryview(bytearray)).readonly", lambda: memoryview(memoryview(bytearray(b"a"))).readonly)
t("view of view of released", lambda: memoryview(memoryview(b"a")[0:0]))
t("eq other view", lambda: memoryview(b"ab") == memoryview(bytearray(b"ab")))
t("eq different lengths", lambda: memoryview(b"ab") == b"abc")
t("eq strided vs bytes", lambda: memoryview(b"abcd")[::2] == b"ac")
t("eq bytes subclass", lambda: memoryview(b"ab") == type("B", (bytes,), {})(b"ab"))
t("hash cached", lambda: hash(memoryview(b"ab")) == hash(b"ab"))
t("bool released", lambda: bool((lambda g: (g.release(), g)[1])(memoryview(b"a"))))
t("len released", lambda: len((lambda g: (g.release(), g)[1])(memoryview(b""))))
t("released release again", lambda: (lambda g: (g.release(), g.release())[1])(memoryview(b"a")))
t("with exit returns", lambda: memoryview(b"a").__exit__(None, None, None))
t("exit released", lambda: (lambda g: (g.release(), g.__exit__(None, None, None))[1])(memoryview(b"a")))
t("enter released", lambda: (lambda g: (g.release(), g.__enter__())[1])(memoryview(b"a")))
t("dir released", lambda: len(dir((lambda g: (g.release(), g)[1])(memoryview(b"a")))))
t("obj of slice", lambda: memoryview(b"ab")[1:].obj)
t("isinstance Sequence", lambda: isinstance(m, __import__("collections.abc").abc.Sequence))
t("reversed type", lambda: type(reversed(m)).__name__)
t("m.tolist() strided", lambda: m[::2].tolist())
t("tobytes(order='A')", lambda: m.tobytes(order="A"))
t("tobytes(1)", lambda: m.tobytes(1))
t("tobytes('C', 1)", lambda: m.tobytes("C", 1))
t("tobytes(x=1)", lambda: m.tobytes(x=1))
t("tolist(1)", lambda: m.tolist(1))
t("private names", lambda: [n for n in ("_hold", "_start", "_step", "_length", "_readonly", "_obj") if hasattr(m, n)])
t("dir equal", lambda: sorted(dir(m)))
t("release attr kinds", lambda: (type(memoryview.release).__name__, type(memoryview.obj).__name__, type(memoryview.__getitem__).__name__, type(memoryview.__new__).__name__))
t("isinstance check", lambda: isinstance(m, memoryview) and type(m) is memoryview)

'''

CONSUMERS = r'''
import binascii, hashlib, io, os, struct, zlib, base64, re, codecs, _md5, _sha2, _blake2, hmac
s = memoryview(b"\x01\x02\x03\x04\x05\x06")[::2]
c = memoryview(b"\x01\x02\x03\x04")
def t(label, f):
    try: r = f(); print(label.ljust(28), "ok", repr(r)[:60])
    except BaseException as e: print(label.ljust(28), type(e).__name__ + ":", str(e)[:80])
rows = {
 "bytes(v)": lambda v: bytes(v), "bytearray(v)": lambda v: bytearray(v), "b''.join([v])": lambda v: b"".join([v]),
 "b'a' + v": lambda v: b"a" + v, "bytearray()+=v": lambda v: (lambda b: (b.__iadd__(v), b)[1])(bytearray()),
 "b'a'.startswith(v)": lambda v: b"\x01".startswith(v), "v in b'..'": lambda v: v in b"\x01\x03\x05",
 "b'..'.find(v)": lambda v: b"\x01\x03".find(v), "b'..'.split(v)": lambda v: b"\x01\x03".split(v),
 "bytes.fromhex": lambda v: None, "int.from_bytes": lambda v: int.from_bytes(v, "big"),
 "str(v,'latin-1')": lambda v: str(v, "latin-1"), "codecs.decode": lambda v: codecs.decode(v, "latin-1"),
 "BytesIO(v)": lambda v: io.BytesIO(v).getvalue(), "BytesIO.write(v)": lambda v: io.BytesIO().write(v),
 "struct.unpack": lambda v: struct.unpack("3B", v), "struct.unpack_from": lambda v: struct.unpack_from("B", v),
 "struct.iter_unpack": lambda v: list(struct.iter_unpack("B", v)),
 "binascii.hexlify": lambda v: binascii.hexlify(v), "binascii.crc32": lambda v: binascii.crc32(v),
 "binascii.a2b_hex": lambda v: binascii.a2b_hex(memoryview(b"0a0b")[::1]),
 "zlib.crc32": lambda v: zlib.crc32(v), "zlib.compress": lambda v: len(zlib.compress(v)),
 "hashlib.sha256": lambda v: hashlib.sha256(v).hexdigest()[:8], "hashlib.md5": lambda v: hashlib.md5(v).hexdigest()[:8],
 "blake2b": lambda v: hashlib.blake2b(v).hexdigest()[:8], "hmac.digest key": lambda v: hmac.digest(v, b"m", "sha256")[:2],
 "base64.b64encode": lambda v: base64.b64encode(v), "re.match": lambda v: re.match(b".", v),
 "os.write": lambda v: os.write(os.open(os.devnull, os.O_WRONLY), v), "os.fsencode": lambda v: None,
 "memoryview(v)": lambda v: memoryview(v).tobytes(), "v == b'..'": lambda v: v == b"\x01\x03\x05",
 "hash(v)": lambda v: hash(v) == hash(bytes(v)), "v.tobytes()": lambda v: v.tobytes(),
 "bytearray(b'..')[0:2]=v": lambda v: (lambda b: (b.__setitem__(slice(0, 2), v), b)[1])(bytearray(b"zz")),
 "b'%b' % v": lambda v: b"%b" % v, "bytes.maketrans": lambda v: len(bytes.maketrans(v, v)),
 "float.fromhex": lambda v: None, "complex": lambda v: None,
 "ascii(v)": lambda v: ascii(v)[:8], "print to BytesIO": lambda v: None,
}
r = memoryview(b"\x01\x02\x03\x04")
r.release()
rows["TextIOWrapper chunk"] = lambda v: __import__("io").TextIOWrapper(type("Raw", (__import__("io").BytesIO,), {"read1": lambda self, n: v})()).read(1)
rows["bytearray.extend"] = lambda v: (lambda b: (b.extend(v), b)[1])(bytearray())
rows["bytes.fromhex"] = lambda v: bytes.fromhex(memoryview(b"0102")[::1] if v is c else memoryview(b"0x1x2x")[::2] if v is s else v)
rows["bytearray.fromhex"] = lambda v: bytearray.fromhex(memoryview(b"0102") if v is c else memoryview(b"0x1x2x")[::2] if v is s else v)
rows["binascii.unhexlify"] = lambda v: binascii.unhexlify(memoryview(b"0102") if v is c else memoryview(b"0x1x2x")[::2] if v is s else v)
rows["bytearray.partition"] = lambda v: bytearray(b"\x00\x01\x03\x05\x06").partition(v)
rows["bytearray.rpartition"] = lambda v: bytearray(b"\x00\x01\x03\x05\x06").rpartition(v)
rows["bytes.partition"] = lambda v: b"\x00\x01\x03\x05\x06".partition(v)
rows["re.sub replacement"] = lambda v: re.sub(b"\x00", v, b"\x00a")
for name, f in rows.items():
    t(name + " contiguous", lambda: f(c))
    t(name + " strided", lambda: f(s))
    t(name + " released", lambda: f(r))

'''

REGULAR_EXPRESSIONS = r'''
import re
v = memoryview(b"abc abd")
def t(label, f):
    try: r = f(); print(label.ljust(26), "->", repr(r)[:150])
    except BaseException as e: print(label.ljust(26), "->", type(e).__name__ + ":", str(e)[:120])
t("match", lambda: re.match(b"ab", v))
t("match string", lambda: re.match(b"ab", v).string is v)
t("group", lambda: (re.match(b"(a)(b)", v).group(0, 1, 2), type(re.match(b"ab", v).group()).__name__))
t("findall", lambda: re.findall(b"ab.", v))
t("sub", lambda: re.sub(b"a", b"z", v))
t("split", lambda: re.split(b" ", v))
t("finditer", lambda: [m.span() for m in re.finditer(b"ab", v)])
t("strided", lambda: re.match(b"a", v[::2]))
t("released", lambda: (lambda g: (g.release(), re.match(b"a", g)))(memoryview(b"a")))
t("release during sub", lambda: re.sub(b".", lambda m: (v.release(), b"")[1], v))
t("released after", lambda: v.tobytes())
w = memoryview(bytearray(b"xyz"))
t("bytearray view search", lambda: re.search(b"y", w).span())
t("scanner hold", lambda: (lambda it: (next(it).span(), w.release()))(re.finditer(b".", w)))
t("pattern from view", lambda: re.compile(memoryview(b"ab")))
t("fullmatch str pattern", lambda: re.fullmatch("a", memoryview(b"a")))

'''


METHODS = r'''
import struct, sys
def t(label, f):
    try: r = f(); print(label.ljust(30), "->", repr(r)[:150])
    except BaseException as e: print(label.ljust(30), "->", type(e).__name__ + ":", str(e)[:150])
m = memoryview(b"\xb9\x01\xef\x10")
gone = memoryview(b"x"); gone.release()
for args, kwds in [((), {}), ((":",), {}), ((":", 2), {}), ((":", -3), {}), ((b"-",), {"bytes_per_sep": 1}), ((1, 2, 3), {}),
                   ((), {"other": 1}), ((), {"sepp": ":"}), ((":",), {"sep": ":"}), ((":", "2"), {}), ((":", 2.0), {}),
                   ((":", 1 << 70), {}), ((5,), {}), (("ab",), {}), (("\xe9",), {}), (("Ā",), {}), ((b"\xff",), {}), ((None,), {}),
                   ((bytearray(b":"),), {}), (("",), {})]:
    t("hex " + repr(args) + " " + repr(kwds), lambda: m.hex(*args, **kwds))
t("hex released", lambda: gone.hex())
t("hex released bad sep", lambda: gone.hex(5))
class Sep(str):
    def __len__(self):
        held.append(m.obj)
        try: view.release()
        except BufferError as e: held.append(str(e))
        return 1
held = []
view = memoryview(b"abc")
t("hex sep holds the view", lambda: (view.hex(Sep(":")), held))
view = memoryview(b"abcd")[::2]
held = []
t("hex sep, strided", lambda: (view.hex(Sep(":")), held))
class Lying(str):
    def __len__(self): return 1
t("hex lying sep", lambda: m.hex(Lying("ab")))
t("hex lying empty sep", lambda: m.hex(Lying("")))
c = memoryview(b"abcabca")
for args, kwds in [((97,), {}), ((), {}), ((1, 2), {}), ((), {"value": 1}), ((b"a",), {})]:
    t("count " + repr(args) + " " + repr(kwds), lambda: c.count(*args, **kwds))
for args, kwds in [((97,), {}), ((97, 1),  {}), ((97, -2), {}), ((), {}), ((1, 2, 3, 4), {}), ((), {"value": 1}), ((1, None), {}),
                   ((1, 1.0), {}), ((100,), {}), ((97, 1 << 80), {}), ((97, -(1 << 80)), {})]:
    t("index " + repr(args) + " " + repr(kwds), lambda: c.index(*args, **kwds))
class Boom:
    def __eq__(self, other): raise KeyError("boom")
t("count raising eq", lambda: c.count(Boom()))
t("index raising eq", lambda: c.index(Boom()))
t("count released", lambda: gone.count(1))
t("index released", lambda: gone.index(1))
t("toreadonly args", lambda: c.toreadonly(1))
t("toreadonly kwds", lambda: c.toreadonly(x=1))
t("toreadonly released", lambda: gone.toreadonly())
t("toreadonly hash of bytearray", lambda: hash(memoryview(bytearray(b"a")).toreadonly()))
s = memoryview(b"abcd")
for args, kwds in [(("b",), {}), (("@c",), {}), ((), {}), (("B", [4], 1), {}), ((b"B",), {}), (("B",), {"sep": 1}), (("B",), {"shap": 1}),
                   (("B",), {"format": "B"}), (("x",), {}), (("\xe9",), {}), (("<B",), {}), (("",), {}), (("B\x00junk",), {}),
                   (("B", "ab"), {}), (("B", [3.0]), {}), (("B", [0]), {}), (("B", [1 << 70]), {}), (("B", [2]), {}), (("B", [1] * 65), {}),
                   (("q",), {}), (("i", [2]), {}), (("B", [1 << 62, 1 << 62]), {}), (("B", [True * 4]), {}), ((), {"shape": [4]}), (("Zf", [3]), {})]:
    t("cast " + repr(args) + " " + repr(kwds), lambda: (lambda v: (v.format, v.shape, v.tolist()))(s.cast(*args, **kwds)))
t("cast strided", lambda: s[::2].cast("B"))
t("cast empty with shape", lambda: memoryview(b"").cast("B", [1]))
t("cast released", lambda: gone.cast("B"))
t("cast obj", lambda: s.cast("c").obj is s.obj)
t("cast then release", lambda: (lambda v: (s.release(), v.tolist()))(memoryview(b"ab").cast("c")))
sb = memoryview(bytearray(b"abcd")).cast("b")
cb = memoryview(bytearray(b"abcd")).cast("c")
for value in (127, -128, 128, -129, 1 << 70, -(1 << 70), "a", 1.0, None, True):
    t("b item " + repr(value), lambda: (sb.__setitem__(0, value), sb[0]))
for value in (b"z", b"zz", b"", 97, bytearray(b"z"), memoryview(b"z")):
    t("c item " + (repr(value) if type(value) is not memoryview else "a view"), lambda: (cb.__setitem__(1, value), cb[1]))
class Releasing:
    def __index__(self):
        sb.release()
        return 1
t("b item releasing", lambda: sb.__setitem__(0, Releasing()))
t("formats differ", lambda: memoryview(b"a\xff").cast("b") == memoryview(b"a\xff"))
t("formats differ c", lambda: memoryview(b"ab").cast("c") == b"ab")
t("formats differ alike", lambda: memoryview(b"a\x01").cast("b") == b"a\x01")
t("formats @", lambda: memoryview(b"ab").cast("@c") == memoryview(b"ab").cast("c"))
d = bytearray(b"abcdefgh")
v = memoryview(d)
for key, value in [(slice(0, 2), b"XY"), (slice(0, 2), b"X"), (slice(0, 2), 5), (slice(0, 2), "ab"), (slice(None, None, 2), b"1234"),
                   (slice(None, None, -3), b"QRS"), (slice(0, 2), memoryview(b"ab").cast("c")), (slice(0, 2, 0), b"ab"),
                   (slice("a", 2), b"ab"), (slice("a", 2), 5), (slice(0, 2), gone), (slice(1, 4), v[0:3]), (slice(0, 0), b""),
                   (slice(2, 1), b"x"), (slice(0, 2), memoryview(b"abcd")[::2]), (slice(10, 20), b"")]:
    t("slice " + repr(key) + " " + (repr(value) if type(value) is not memoryview else "a view"), lambda: (v.__setitem__(key, value), bytes(d)))
t("slice of read-only", lambda: memoryview(b"ab").__setitem__(slice(0, 1), b"z"))
t("slice delete", lambda: v.__delitem__(slice(0, 1)))
t("slice of released", lambda: gone.__setitem__(slice(0, 1), b"z"))
src = memoryview(b"ab")
class ReleasingSource:
    def __index__(self):
        try: src.release()
        except BufferError as e: print("   the source view is held:", e)
        return 2
t("slice source held", lambda: (v.__setitem__(slice(0, ReleasingSource()), src), bytes(d)))
'''


BUFFERS = r'''
import gc, io, weakref
def t(label, f):
    try: r = f(); print(label.ljust(30), "->", repr(r)[:150])
    except BaseException as e: print(label.ljust(30), "->", type(e).__name__ + ":", str(e)[:150])
def facts(m):
    return (m.format, len(m), m.readonly, m.shape, m.strides, m.tolist())
b = b"abc"
ba = bytearray(b"wxyz")
m = memoryview(b"abcdef")
gone = memoryview(b"q"); gone.release()
for flags in (0, 1, 4, 8, 0x18, 0x1c, 0x11c, -1, 0x100, 0x200, 1 << 31, -(1 << 31), -(1 << 31) - 1, 1 << 63, "0", 1.0, True):
    t("bytes " + repr(flags), lambda: facts(b.__buffer__(flags)))
    t("bytearray " + repr(flags), lambda: facts(ba.__buffer__(flags)))
    t("view " + repr(flags), lambda: facts(m.__buffer__(flags)))
    t("strided " + repr(flags), lambda: facts(m[::2].__buffer__(flags)))
    t("c view " + repr(flags), lambda: facts(m.cast("c").__buffer__(flags)))
t("from flags " + repr(flags), lambda: facts(memoryview._from_flags(b, 0x200)))
for args, kwds in [((), {}), ((0, 1), {}), ((), {"flags": 0})]:
    t("bytes count " + repr(args) + repr(kwds), lambda: b.__buffer__(*args, **kwds))
    t("view count " + repr(args) + repr(kwds), lambda: m.__buffer__(*args, **kwds))
    t("release count " + repr(args) + repr(kwds), lambda: ba.__release_buffer__(*args, **kwds))
    t("view release count " + repr(args) + repr(kwds), lambda: m.__release_buffer__(*args, **kwds))
for other in (5, gone, m, memoryview(ba)[::2], memoryview(memoryview(ba)), ba.__buffer__(0)):
    t("bytearray release", lambda: (ba.__release_buffer__(other), repr(other)[:10]))
t("bytearray resizes", lambda: (ba.append(1), ba))
inner = m.__buffer__(0)
t("view release outer", lambda: m.release())
t("view release other", lambda: m.__release_buffer__(memoryview(b"abcdef")))
t("view release itself", lambda: m.__release_buffer__(m))
t("view release inner", lambda: (m.__release_buffer__(inner), repr(inner)[:10]))
t("view release again", lambda: m.__release_buffer__(inner))
t("view released", lambda: m.__buffer__(0))
t("view of a view's buffer", lambda: memoryview(m.__buffer__(0)).obj is m)
for args, kwds in [((b"a", 0), {}), ((bytearray(b"a"), 1), {}), ((memoryview(b"a"), 1), {}), ((5, 0), {}), ((b"a",), {}), ((b"a", 1 << 31), {}),
                   ((b"a", "x"), {}), ((gone, 0), {}), ((), {"object": b"q", "flags": 0}), ((b"a", 0x100), {}), ((b"a", 0), {"flags": 1}),
                   ((b"a", 0, 1), {})]:
    t("from flags " + " ".join(type(x).__name__ for x in args) + repr(kwds), lambda: facts(memoryview._from_flags(*args, **kwds)))
t("kinds", lambda: [type(c.__dict__[n]).__name__ for c, n in ((bytes, "__buffer__"), (bytearray, "__buffer__"), (bytearray, "__release_buffer__"),
                                                              (memoryview, "__buffer__"), (memoryview, "__release_buffer__"), (memoryview, "_from_flags"))])
t("docs", lambda: [bytes.__buffer__.__doc__, bytearray.__release_buffer__.__doc__, memoryview.__buffer__.__doc__, memoryview._from_flags.__doc__])
s = io.BytesIO(b"hello")
w = s.getbuffer()
t("stream", lambda: (facts(w), type(w.obj).__name__, type(w.obj).__module__, sorted(vars(type(w.obj)))))
for name, call in [("write", lambda: s.write(b"x")), ("write nothing", lambda: s.write(b"")), ("writelines", lambda: s.writelines([b"a"])),
                   ("writelines empty", lambda: s.writelines([])), ("truncate", lambda: s.truncate()), ("truncate 9", lambda: s.truncate(9)),
                   ("close", lambda: s.close()), ("init", lambda: s.__init__()), ("setstate", lambda: s.__setstate__((b"x", 0, None))),
                   ("setstate None", lambda: s.__setstate__((None, 0, None))), ("read", lambda: s.read()), ("seek", lambda: s.seek(0)),
                   ("getvalue", lambda: s.getvalue()), ("new", lambda: type(w.obj)()), ("buffer of it", lambda: facts(w.obj.__buffer__(0))),
                   ("buffer flags", lambda: w.obj.__buffer__("x")), ("release other", lambda: w.obj.__release_buffer__(memoryview(b"a"))),
                   ("compare", lambda: (w == b"hello", w == w.obj, w.obj == w))]:
    t("held " + name, call)
class Index:
    def __index__(self):
        global w2
        w2 = s.getbuffer()
        return 0
w.release()
t("truncate with a view made", lambda: s.truncate(Index()))
w2.release()
t("stream again", lambda: (s.write(b"!"), s.getvalue()))
t("closed", lambda: (lambda c: (c.close(), c.getbuffer()))(io.BytesIO()))
t("getbuffer args", lambda: io.BytesIO().getbuffer(1))
'''

WRITTEN_INTO = r'''
import io, os, struct, tempfile
def t(label, f):
    try: r = f(); print(label.ljust(34), "->", repr(r)[:150])
    except BaseException as e: print(label.ljust(34), "->", type(e).__name__ + ":", str(e)[:150])
fd, path = tempfile.mkstemp()
os.write(fd, b"0123456789abcdef")
class Read(io.BufferedIOBase):
    def read(self, n=-1): return b"xyz"[:n]
    def read1(self, n=-1): return b"pq"[:n]
def views():
    gone = memoryview(bytearray(6)); gone.release()
    return [("bytearray", bytearray(6)), ("view", memoryview(bytearray(6))), ("slice", memoryview(bytearray(8))[1:7]),
            ("cast c", memoryview(bytearray(6)).cast("c")), ("cast b", memoryview(bytearray(6)).cast("@b")),
            ("one strided", memoryview(bytearray(8))[2:3:4]), ("strided", memoryview(bytearray(12))[::2]),
            ("read-only", memoryview(b"......")), ("released", gone), ("of bytes", b"......"), ("a BytesIO's", io.BytesIO(b"......").getbuffer()),
            ("toreadonly", memoryview(bytearray(6)).toreadonly())]
CONSUMERS = [
    ("struct.pack_into", lambda v: struct.pack_into("3s", v, 1, b"PQR")),
    ("Struct.pack_into", lambda v: struct.Struct(">H").pack_into(v, -2, 0x4142)),
    ("os.readinto", lambda v: (os.lseek(fd, 0, 0), os.readinto(fd, v))[1]),
    ("os.readv", lambda v: (os.lseek(fd, 0, 0), os.readv(fd, [v, bytearray(2)]))[1]),
    ("os.preadv", lambda v: os.preadv(fd, [bytearray(1), v], 3)),
    ("FileIO.readinto", lambda v: io.FileIO(path).readinto(v)),
    ("BytesIO.readinto", lambda v: io.BytesIO(b"hello").readinto(v)),
    ("BufferedReader.readinto", lambda v: io.BufferedReader(io.FileIO(path)).readinto(v)),
    ("BufferedReader.readinto1", lambda v: io.BufferedReader(io.FileIO(path), 4).readinto1(v)),
    ("BufferedReader small buffer", lambda v: io.BufferedReader(io.FileIO(path), 2).readinto(v)),
    ("BufferedRandom.readinto", lambda v: io.BufferedRandom(io.FileIO(path, "r+")).readinto(v)),
    ("BufferedRWPair.readinto", lambda v: io.BufferedRWPair(io.FileIO(path), io.BytesIO()).readinto(v)),
    ("BufferedIOBase.readinto", lambda v: Read().readinto(v)),
    ("BufferedIOBase.readinto1", lambda v: Read().readinto1(v)),
]
for name, call in CONSUMERS:
    for label, v in views():
        t(name + " " + label, lambda: (call(v), bytes(v) if label not in ("released", "read-only", "of bytes") else None))
held = bytearray(8)
class Grows:
    def __index__(self):
        try: held.append(1)
        except BufferError as e: print("   the buffer is held:", e)
        return 7
t("pack_into holds a bytearray", lambda: (struct.pack_into("B", held, 0, Grows()), held))
window = memoryview(bytearray(4))
class Releases:
    def __index__(self):
        try: window.release()
        except BufferError as e: print("   the view is held:", e)
        return 9
t("pack_into holds a view", lambda: (struct.pack_into("B", window, 0, Releases()), window.tobytes()))
class Reader(io.BufferedIOBase):
    def read(self, n=-1):
        try: window.release()
        except BufferError as e: print("   the view is held while read() runs:", e)
        return b"ab"
t("readinto holds a view", lambda: (Reader().readinto(window), window.tobytes()))
class Lends(io.RawIOBase):
    def readable(self): return True
    def readinto(self, b):
        b[0:2] = b"ok"
        return 2
t("read through a raw stream that keeps nothing", lambda: (io.BufferedReader(Lends(), 2).read(6), io.BufferedReader(Lends(), 2).read1(5)))
t("read through FileIO", lambda: (io.BufferedReader(io.FileIO(path), 2).read(9), io.BufferedReader(io.FileIO(path), 2).read1(7)))
os.close(fd)
os.unlink(path)
'''

PROGRAMS = {"surface": SURFACE, "edges": EDGES, "consumers": CONSUMERS, "regular_expressions": REGULAR_EXPRESSIONS,
            "methods": METHODS, "buffers": BUFFERS, "written_into": WRITTEN_INTO}


def pytest_generate_tests(metafunc: Any) -> None:
    if "program" in metafunc.fixturenames:
        metafunc.parametrize("program", sorted(PROGRAMS))
    if "stop" in metafunc.fixturenames:
        metafunc.parametrize("stop", sorted(STOPS))


def test_programs(program: str) -> None:
    same(PROGRAMS[program])


KEEPS = """import io
class Keeps(io.RawIOBase):
    kept = []
    def readable(self): return True
    def readinto(self, b):
        Keeps.kept.append(b)
        b[0:1] = b"k"
        return 1
"""
STOPS = {
    "a cast to two octets": ('memoryview(b"ab").cast("h")', "[P2+] a memoryview of format 'h'"),
    "a cast to a format of no number": ('memoryview(b"a").cast("?")', "[P2+] a memoryview of format '?'"),
    "a cast to two dimensions": ('memoryview(b"abcd").cast("B", [2, 2])', "[P2+] a memoryview of 2 dimensions"),
    "a cast to none": ('memoryview(b"a").cast("B", [])', "[P2+] a memoryview of 0 dimensions"),
    "formats compared without struct": ('memoryview(b"a").cast("c") == b"a"', "in a program without the struct module, which CPython imports to compare them (import struct, or list it in bella.toml's [closure] include)"),
    "a BytesIO buffer asked for PyBUF_READ": ('__import__("io").BytesIO().getbuffer().obj.__buffer__(0x100)', "PyBUF_READ or PyBUF_WRITE alone"),
    "a raw stream that keeps a read()'s view": (KEEPS + "io.BufferedReader(Keeps(), 2).read(6)", "a raw stream that keeps the memoryview"),
    "a raw stream that keeps a read1()'s view": (KEEPS + "io.BufferedReader(Keeps(), 2).read1(6)", "a raw stream that keeps the memoryview"),
}


def test_what_stops_by_name(stop: str) -> None:
    source, words = STOPS[stop]
    if shutil.which("g++") is None:
        return
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text("print('start')\n" + source + "\nprint('went on')\n", encoding="utf-8")
        got = subprocess.run([str(build(prog, "prog.py"))], capture_output=True, text=True, check=False, cwd=tmp, stdin=subprocess.DEVNULL)
    assert (got.returncode, got.stdout) == (70, "start\n") and "bella: not implemented" in got.stderr and words in got.stderr, (stop, got)


if __name__ == "__main__":
    for name in sorted(PROGRAMS):
        same(PROGRAMS[name])
    print("ok")
