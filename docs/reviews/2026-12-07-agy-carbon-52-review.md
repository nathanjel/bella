# Bella review G52 (the io area of `a5b1f65..55e12aa`): agy, Gemini 4 Carbon

- **Date:** 2026-12-07
- **Reviewer:** `agy` (Google Antigravity CLI), model `gemini-4-carbon-medium`, effort medium, print mode in its sandbox; the author's choice of reviewer on 2026-12-07, in place of codex
- **Scope:** `_io`'s four base classes and `io.StringIO` in C++ (`860ea40`, `55e12aa`) and `print` in C++ (`fb957b3`), in the worktree `bella-r52` at `55e12aa`
- **Reference interpreter:** CPython 3.15.2 (the worktree's `.venv/bin/python`), its C source read from the 3.15.2 tarball

The round's first agy run took the whole range and ended on the quota after 25 minutes with nothing written; the author chose
narrow runs (option C). This second run had one area, about 25 minutes of a five-hour window, and was told to write programs
from its first minutes and its report as it went. The report is as agy wrote it (`r52/agy/R52-agy-carbon.md`), its headings one
level down. Tag G52 in the review log.

## R52 Review Report — `_io` and `print` in C++

### Findings

#### F1: Calling `__del__()` directly on an exact `StringIO`, `BytesIO`, or `BufferedRWPair` does not close the stream

- **Implicated file:** `runtime/src/io.cpp` (`io_del`, `quiet_at_death`)
- **Minimal program:**
```python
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
```
- **CPython 3.15.2 output:**
```text
StringIO: True
BytesIO: True
BufferedRWPair: True
```
- **Compiled output:**
```text
StringIO: False
BytesIO: False
BufferedRWPair: False
```

#### F2: Exact `StringIO`, `BytesIO`, or `BufferedRWPair` dying by refcount inside a GC finaliser erroneously invokes `close()`

- **Implicated file:** `runtime/src/io.cpp` (`io_del`, `quiet_at_death` gated on `detail::collector().finalizing == 0`)
- **Minimal program:**
```python
import gc
import io

events = []

class Holder:
    def __del__(self):
        s = io.StringIO("hi")
        s.close = lambda: events.append("sio_close_called")
        del s
        events.append("after_del_s")

h = Holder()
h.cycle = h
del h
gc.collect()
print(events)
```
- **CPython 3.15.2 output:**
```text
['after_del_s']
```
- **Compiled output:**
```text
['sio_close_called', 'after_del_s']
```

#### F3: `_io` EINTR retry (`trap_eintr`) does not match CPython's 32-bit `int` truncation of `OSError.errno`

- **Implicated file:** `runtime/src/io.cpp` (`trap_eintr`, lines 52–61; also `_trap_eintr` in `runtime/src/imports.cpp` used by `runtime/prelude/_io.py`)
- **Minimal program:**
```python
import errno
import io

class R(io.RawIOBase):
    def __init__(self):
        self.n = 0
    def read(self, sz=-1):
        self.n += 1
        if self.n == 1:
            raise OSError((1 << 32) + errno.EINTR, "eintr32")
        return b"hi\n"

r = R()
try:
    print("OK", r.readline(), r.n)
except OSError as e:
    print("EXC", type(e).__name__, e.errno)
```
- **CPython 3.15.2 output:**
```text
OK b'hi\n' 2
```
- **Compiled output:**
```text
EXC OSError 4294967300
```

#### F4: `_RawIOBase.read(n)` does not resize the buffer back up to `bytes_filled` when `readinto(b)` shrinks or clears `b`

- **Implicated file:** `runtime/src/io.cpp` (`raw_read`, lines 352–355)
- **Minimal program:**
```python
import io

class ClearReadinto(io.RawIOBase):
    def readinto(self, b):
        b.clear()
        return 3

class ShrinkReadinto(io.RawIOBase):
    def readinto(self, b):
        b[:] = b"a"
        return 4

r1 = ClearReadinto().read(5)
r2 = ShrinkReadinto().read(5)
print(len(r1), len(r2), r2[:1])
```
- **CPython 3.15.2 output:**
```text
3 4 b'a'
```
- **Compiled output:**
```text
0 1 b'a'
```

#### F5: Slotted subclasses of `IOBase` (`RawIOBase`, `BufferedIOBase`, `TextIOBase`) run weakref callbacks before clearing `__slots__` at death

- **Implicated file:** `runtime/src/io.cpp` (`put_io_bases`, missing `set_release(io, {"__weakref__", "__dict__"})`; compare `set_release(sio_type, ...)` at line 959 and `runtime/include/bella/object.hpp` line 2758)
- **Minimal program:**
```python
import io
import weakref

events = []

class Marker:
    def __init__(self, name):
        self.name = name
    def __del__(self):
        events.append("del_" + self.name)

class SubSlotsIO(io.IOBase):
    __slots__ = ("s",)
    def close(self):
        events.append("close")
        super().close()

x = SubSlotsIO()
x.s = Marker("slot")
x.d = Marker("dict")
w = weakref.ref(x, lambda r: events.append("weak"))
del x
print(events)
```
- **CPython 3.15.2 output:**
```text
['close', 'del_slot', 'weak', 'del_dict']
```
- **Compiled output:**
```text
['close', 'weak', 'del_slot', 'del_dict']
```

### Areas Checked That Agreed

- `StringIO.__new__` with extra positional/keyword arguments and uninitialised `StringIO` operations (`closed`, `getvalue`, `read`, `readline`, `tell`, `truncate`, `seek`, `write`, `readable`, `writable`, `seekable`, `line_buffering`, `newlines`, `__getstate__`, `__iter__`, `__next__`, `flush`, `isatty`, `close`).
- `StringIO.__getstate__` dictionary presence (`None` vs `{}` after `__dict__` read or attribute set/delete) and `StringIO.__setstate__` tuple validation, newline decoder side effects, dict aliasing, `dict` subclasses overriding `__iter__`/`keys`/`__getitem__`, and uninitialised/closed targets.
- `StringIO` overseek (`read`, `readline`, empty `write("")`, `truncate()`, `truncate(n)` preserving overseek `tell()`), lone surrogates, non-BMP characters, and embedded NUL characters across all five newline modes (`None`, `""`, `"\n"`, `"\r"`, `"\r\n"`).
- `StringIO` subclass overriding `closed = True` (C methods read `s->closed` while inherited `_IOBase` methods read the derived `closed` attribute, and `flush()` reads `__IOBase_closed`).
- `print()` with `str` subclasses overriding `__str__` in positional args/`sep`/`end`, argument validation vs `flush.__bool__` evaluation order, repeated `file.write` lookup and return-value lifetime per write, and mid-`print` replacement of `sys.stdout`.
- `_RawIOBase.read(n)` when `readinto(b)` grows `b` beyond `n` (truncated to `bytes_filled`) or retains an exported `memoryview(b)` (`BufferError` on `(5, 3)`, `(5, 5)`, `(5, 0)`, `(0, 0)`).
- `_BufferedIOBase.readinto` / `readinto1` with released, strided, read-only, sliced, and empty-slice `memoryview`s, and active buffer export locking (`BufferError` on `mv.release()` or `bytearray.append()` inside `read()`).
- Death order (`close`, `__dict__`, weakref callbacks) on exact and unslotted subclasses of `_IOBase` and `StringIO`, slotted subclasses of `StringIO`, `BytesIO`, and `TextIOWrapper` (`close`, subclass `__slots__`, weakref callbacks, inner `buffer`, `__dict__`), cyclic GC finalisation of exact `StringIO` and `BytesIO`, and single-shot finalisation upon resurrection in `close()`.
- Subclass `__dict__` assignment/deletion (`AttributeError`), `__slots__` alongside inherited `__dict__` and weakrefs, multiple inheritance (`(RawIOBase, BufferedIOBase)` and `(RawIOBase, StringIO)`), `copy.copy`/`copy.deepcopy`, and `object.__getstate__`/`__setattr__`/`__delattr__` on `_io` base and `StringIO` instances.
- Iteration overrides (`__iter__ = None`, `__next__ = None` on `IOBase`, `StringIO`, `BytesIO`; `StopIteration(value)` raised from `readline()`), `BufferedWriter` iteration (`UnsupportedOperation`), `_IOBase.close()` exception chaining (including self-context when `flush` and `__setattr__` raise the same instance), and `sys.exc_info()` preservation across `close()` and finalisers.

