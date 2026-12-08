"""Review G53 of 2026-12-08 (D15 (b)'s write path, 2b23e7e..84de17b), compiled against CPython: one program for each finding.

agy (Gemini 4 Carbon) read `io.FileIO`, the buffered classes, `io.TextIOWrapper` and `io.IncrementalNewlineDecoder` in C++;
the review log has its seven findings as RL-1180 to RL-1186. Each program is the report's reproduction, widened where the
finding was one of a class, run under CPython and compiled: standard output, the exit status and standard error must agree.
RL-1186's class (a field the C reads after a call back into the program, which may have emptied it) has rows of both kinds:
where CPython formats or refuses the NULL (the repr's `<NULL>`, null_error's SystemError) the two agree, and where CPython
reads it and crashes the compiled program stops by name.

Run under pytest or directly: python3 -m pipeline.tests.test_review_2026_12_08_g53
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
    ('RL-1180', "an exact io object's dealloc sets _finalizing before its finaliser runs; a subclass's is finalised first", r'''
import io
import weakref
saved = []
def probe(kind, ret_closed, resurrect, raise_in_closed=False):
    events = []
    box = []
    class Raw(io.RawIOBase):
        def readable(self): return True
        def writable(self): return True
        def seekable(self): return True
        def tell(self): return 0
        def seek(self, pos, whence=0): return 0
        def flush(self):
            w = box[0]()
            events.append(("flush", w._finalizing if w is not None else None))
        def close(self):
            w = box[0]()
            events.append(("close", w._finalizing if w is not None else None))
        def _dealloc_warn(self, src):
            events.append(("warn", type(src).__name__, src._finalizing))
        @property
        def closed(self):
            w = box[0]()
            events.append(("closed", w is not None, w._finalizing if w is not None else None))
            if resurrect and w is not None:
                saved.append(w)
            if raise_in_closed:
                raise RuntimeError("closed boom")
            return ret_closed
    class SubReader(io.BufferedReader):
        pass
    class SubText(io.TextIOWrapper):
        pass
    raw = Raw()
    make = {"reader": io.BufferedReader, "writer": io.BufferedWriter, "random": io.BufferedRandom, "sub reader": SubReader,
            "text": lambda r: io.TextIOWrapper(r, encoding="utf-8"), "sub text": lambda r: SubText(r, encoding="utf-8")}[kind]
    w = make(raw)
    box.append(weakref.ref(w))
    del w
    after = None
    if saved:
        w2 = saved.pop()
        after = w2._finalizing
        Raw.closed = True
        del w2
    return events, after
for kind in ("reader", "writer", "random", "text", "sub reader", "sub text"):
    for label, args in (("open", (False, False)), ("closed, revived", (True, True)), ("raising, revived", (False, True, True))):
        print(kind, label, probe(kind, *args))
'''),
    ('RL-1181', "write keeps an ASCII text pending by the length of what the text's replace() returned", r'''
import io
def probe(given, made, chunk):
    events = []
    class S2(str):
        def __del__(self):
            events.append("S2 dies")
    class S1(str):
        def replace(self, old, new):
            events.append(("replace", old, new))
            return S2(made)
    class Buf(io.BytesIO):
        def write(self, b):
            events.append(("buffer write", bytes(b)))
            return super().write(b)
    t = io.TextIOWrapper(Buf(), encoding="utf-8", newline="\r\n")
    t._CHUNK_SIZE = chunk
    s1 = S1(given)
    events.append(("write", t.write(s1)))
    del s1
    t.flush()
    events.append("flushed")
    return events
for given, made in (("12345\n", "ab"), ("a\n", "123456"), ("12345\n", "abc"), ("1\n", "abcde")):
    print(repr(given), repr(made), probe(given, made, 5))
'''),
    ('RL-1182', "readinto's refusal names None as None and a type's name to 50 bytes (_PyArg_BadArgument)", r'''
import io, os, tempfile
Long = type("A" * 80, (), {})
def row(label, f):
    try:
        print(label, f())
    except TypeError as e:
        print(label, "TypeError", e)
with tempfile.TemporaryDirectory() as d:
    p = os.path.join(d, "f.bin")
    with open(p, "wb") as out:
        out.write(b"abcdef")
    with io.FileIO(p, "r+") as f:
        row("FileIO none", lambda: f.readinto(None))
        row("FileIO long", lambda: f.readinto(Long()))
        row("FileIO int", lambda: f.readinto(5))
for cls in (io.BufferedReader, io.BufferedRandom):
    b = cls(io.BytesIO(b"abcdef"))
    row(cls.__name__ + " none", lambda: b.readinto(None))
    row(cls.__name__ + " readinto1 none", lambda: b.readinto1(None))
    row(cls.__name__ + " long", lambda: b.readinto(Long()))
b = io.BufferedReader(io.BytesIO(b"abcdef"))
row("_BufferedIOBase none", lambda: io.BufferedIOBase.readinto(b, None))
row("_BufferedIOBase readinto1 none", lambda: io.BufferedIOBase.readinto1(b, None))
'''),
    ('RL-1183', "tell after a read, with the buffer's tell() past 64 bits: PyLong_AsLongLong's message", r'''
import io
class Told(io.BytesIO):
    def __init__(self, data, value):
        super().__init__(data)
        self.value = value
    def tell(self):
        return self.value
for value in (2**70, -(2**70), 2**63, -(2**63) - 1, 1.5):
    b = Told(b"abcdef", 6)
    t = io.TextIOWrapper(b, encoding="utf-8")
    t.read(1)
    b.value = value
    try:
        print(value, t.tell())
    except Exception as e:
        print(value, type(e).__name__, e)
'''),
    ('RL-1184', "BlockingIOError's errno is the one the failed raw write left, not an earlier stream's", r'''
import io, os
rfd, wfd = os.pipe()
try:
    os.set_blocking(wfd, False)
    while True:
        try:
            os.write(wfd, b"x" * 65536)
        except BlockingIOError:
            break
    class PipeRaw(io.RawIOBase):
        closed = False
        def writable(self): return True
        def write(self, b): return os.write(wfd, b)
    raw1 = PipeRaw()
    w1 = io.BufferedWriter(raw1, buffer_size=8)
    w1.write(b"12345")
    try:
        w1.write(b"67890")
    except BlockingIOError as e:
        print("pipe raw", e.errno, e.characters_written, e.args)
    raw1.closed = True
    fio = io.FileIO(wfd, "w", closefd=False)
    w2 = io.BufferedWriter(fio, buffer_size=4)
    try:
        w2.write(b"12345678")
    except BlockingIOError as e:
        print("FileIO", e.errno, e.characters_written)
    fio.close()
    class ZeroRaw(io.RawIOBase):
        closed = False
        def writable(self): return True
        def write(self, b): raise BlockingIOError(0, "custom zero", 0)
    raw3 = ZeroRaw()
    w3 = io.BufferedWriter(raw3, buffer_size=8)
    w3.write(b"12345")
    try:
        w3.write(b"67890")
    except BlockingIOError as e:
        print("zero raw after FileIO", e.errno, e.characters_written, e.args)
    raw3.closed = True
finally:
    os.close(rfd)
    os.close(wfd)
'''),
    ('RL-1185', "FileIO.__init__ refused for its mode frees the open's stat", r'''
import io, os, tempfile
out = []
with tempfile.TemporaryDirectory() as d:
    p = os.path.join(d, "reg.bin")
    with open(p, "wb") as w:
        w.write(b"hello")
    for label, close_first, mode in (("bad char", False, "invalid"), ("rw", False, "rw"), ("empty", False, ""), ("r++", False, "r++"),
                                     ("closed then bad", True, "invalid"), ("good again", False, "r")):
        fd = os.open(p, os.O_RDONLY)
        try:
            f = io.FileIO(fd, "r", closefd=False)
            before = f._blksize == io.DEFAULT_BUFFER_SIZE
            if close_first:
                f.close()
            try:
                f.__init__(fd, mode, closefd=False)
                error = None
            except Exception as e:
                error = type(e).__name__
            after = f._blksize == io.DEFAULT_BUFFER_SIZE
            try:
                tty = f._isatty_open_only()
            except Exception as e:
                tty = (type(e).__name__, str(e))
            out.append((label, before, error, after, tty, f.closed))
        finally:
            os.close(fd)
for row in out:
    print(row)
'''),
    ('RL-1186', "the repr formats an encoding a reentrant __init__ cleared as <NULL>; seek's decode of a decoder gone is SystemError", r'''
import io
b = io.BytesIO(b"hello")
t = io.TextIOWrapper(b, encoding="utf-8")
class Name:
    def __repr__(self):
        try:
            t.__init__(b, encoding="no-such-encoding-g53")
        except LookupError as e:
            print("init", type(e).__name__)
        return "'f.txt'"
b.name = Name()
print(repr(t))
class WriteOnly(io.BytesIO):
    def readable(self):
        return False
armed = []
class Gone(io.BytesIO):
    def read(self, n=-1):
        if armed:
            t2.__init__(WriteOnly(), encoding="utf-8")   # a stream that cannot read: no decoder
        return super().read(n)
t2 = io.TextIOWrapper(Gone(b"abc"), encoding="utf-8")
armed.append(1)
try:   # a cookie at 0 that feeds one byte and skips one character: seek reads it, then decodes
    t2.seek((1 << 96) | (1 << 128))
    print("seek", "no error")
except SystemError as e:
    print("seek", type(e).__name__, e)
'''),
]

# compiled alone: what CPython crashes at, where the compiled program stops by name (RL-1186's class)
COMPILED: list[tuple[str, str, str, int, str]] = [
    ('RL-1186b', "write's encoder emptied by the text's own replace() stops by name; CPython reads NULL", r'''
import io
class ReadOnly(io.BytesIO):
    def writable(self):
        return False
class Text(str):
    def replace(self, old, new):
        t.__init__(ReadOnly(), encoding="utf-8")   # no encoder from here on
        return str(self)
t = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", newline="\r\n")
t.write(Text("a\nb"))
''', 70, "bella: not implemented: TextIOWrapper.write after a call back into the program left it no encoder"),
    ('RL-1186c', "read's decoder emptied by the buffer's read() stops by name; CPython reads NULL", r'''
import io
class WriteOnly(io.BytesIO):
    def readable(self):
        return False
class Gone(io.BytesIO):
    def read(self, n=-1):
        t.__init__(WriteOnly(), encoding="utf-8")   # no decoder from here on
        return super().read(n)
t = io.TextIOWrapper(Gone(b"abc"), encoding="utf-8")
t.read()
''', 70, "bella: not implemented: TextIOWrapper.read after a call back into the program left it no decoder"),
]


def pytest_generate_tests(metafunc: Any) -> None:
    if "finding" in metafunc.fixturenames:
        metafunc.parametrize("finding", FINDINGS, ids=[f"{rl}-{name}" for rl, name, _ in FINDINGS])
    if "case" in metafunc.fixturenames:
        metafunc.parametrize("case", COMPILED, ids=[f"{rl}-{name}" for rl, name, *_ in COMPILED])


def test_finding(finding: tuple[str, str, str]) -> None:
    same(finding[2])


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
    assert expected in got.stderr, (got.stdout[-500:], got.stderr[-500:])


if __name__ == "__main__":
    for item in FINDINGS:
        test_finding(item)
    for case in COMPILED:
        test_compiled(case)
    print("ok")
