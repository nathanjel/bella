# Bella review G53 (the write path, `2b23e7e..84de17b`): agy, Gemini 4 Carbon

- **Date:** 2026-12-08
- **Reviewer:** `agy` (Google Antigravity CLI), model `gemini-4-carbon-medium`, effort medium, print mode in its sandbox
- **Scope:** D15 (b)'s write path: `io.FileIO` (`6bf4d5f`), the buffered classes (`c7fb93a`), `io.TextIOWrapper` and
  `io.IncrementalNewlineDecoder` (`84de17b`) in C++, in the worktree `bella-r53` at `84de17b`
- **Reference interpreter:** CPython 3.15.2 (the worktree's `.venv/bin/python`), its C source read from the 3.15.2 tarball

One narrow run, as the cross-check rule asks for a step that changes runtime semantics broadly. agy wrote four programs and
this report in about 30 minutes, then ended on the five-hour quota (a 429) with its closing list of what agreed unwritten. The
report is as agy wrote it (`r53/R53-agy-review.md`), its headings one level down. Tag G53 in the review log.

## R53 Review: `io.FileIO`, `io.Buffered*`, `io.TextIOWrapper`, and `io.IncrementalNewlineDecoder` in C++ (`2b23e7e..84de17b`)

### Findings

#### 1. `BufferedReader`, `BufferedWriter`, `BufferedRandom`, and `TextIOWrapper` do not set `_finalizing = True` on `tp_dealloc` entry before running the finaliser

When an exact `BufferedReader`, `BufferedWriter`, `BufferedRandom`, or `TextIOWrapper` reaches reference count zero, CPython's `buffered_dealloc` and `textiowrapper_dealloc` set `self->finalizing = 1` before calling `_PyIOBase_finalize(op)`. Consequently, while `iobase_finalize` reads `self.closed` (delegating to `raw.closed` or `buffer.closed`), `wrapper._finalizing` is already `True`, and if `closed` resurrects the wrapper and either returns `True` or raises an exception (so `iobase_finalize` never executes `setattr(self, "_finalizing", True)`), `wrapper._finalizing` remains `True`.

In Bella, `dealloc` calls `detail::release_attributes`, which invokes `io_del` without setting `finalizing = true` beforehand; `_finalizing` is only set inside `io_del` after `self.closed` evaluates to false.

**Program (`r53/p01.py`, rows `dealloc_fin_*`):**
```python
import io
import weakref

saved = []

def probe(kind, ret_closed, resurrect, raise_in_closed=False):
    events = []
    ref_box = []

    class Raw(io.RawIOBase):
        def readable(self): return True
        def writable(self): return True
        def seekable(self): return True
        def tell(self): return 0
        def seek(self, pos, whence=0): return 0
        @property
        def closed(self):
            w = ref_box[0]()
            events.append(("closed_get", w._finalizing))
            if resurrect and w is not None:
                saved.append(w)
            if raise_in_closed:
                raise RuntimeError("closed boom")
            return ret_closed

    raw = Raw()
    cls = {"reader": io.BufferedReader, "writer": io.BufferedWriter,
           "random": io.BufferedRandom}[kind]
    w = cls(raw) if kind != "text" else io.TextIOWrapper(raw, encoding="utf-8")
    ref_box.append(weakref.ref(w))
    del w
    after = None
    if saved:
        w2 = saved.pop()
        after = w2._finalizing
        Raw.closed = True
        del w2
    return events, after

for k in ("reader", "writer", "random"):
    print(k, "closed_resurrect:", probe(k, True, True))
    print(k, "raise_resurrect:", probe(k, False, True, True))
```

**CPython 3.15.2 output (from `r53/p01.py`):**
```text
dealloc_fin_reader_open: OK ([('closed_get', True, True), ('closed_get', True, True), ('warn', 'BufferedReader', True), ('flush', True), ('close', True), ('closed_get', False, None), ('close', None)], None)
dealloc_fin_reader_closed_resurrect: OK ([('closed_get', True, True)], True)
dealloc_fin_reader_raise_resurrect: OK ([('closed_get', True, True)], True)
dealloc_fin_writer_closed_resurrect: OK ([('closed_get', True, True)], True)
dealloc_fin_random_closed_resurrect: OK ([('closed_get', True, True)], True)
dealloc_fin_text_closed_resurrect: OK ([('closed_get', True, True)], True)
```

**Compiled output:**
```text
dealloc_fin_reader_open: OK ([('closed_get', True, False), ('closed_get', True, True), ('warn', 'BufferedReader', True), ('flush', True), ('close', True), ('closed_get', False, None), ('close', None)], None)
dealloc_fin_reader_closed_resurrect: OK ([('closed_get', True, False)], False)
dealloc_fin_reader_raise_resurrect: OK ([('closed_get', True, False)], False)
dealloc_fin_writer_closed_resurrect: OK ([('closed_get', True, False)], False)
dealloc_fin_random_closed_resurrect: OK ([('closed_get', True, False)], False)
dealloc_fin_text_closed_resurrect: OK ([('closed_get', True, False)], False)
```

**Where in the code:**
- CPython: `Modules/_io/bufferedio.c:429-431` (`buffered_dealloc` sets `self->finalizing = 1;` before `_PyIOBase_finalize(op)`), `Modules/_io/textio.c:1540-1542` (`textiowrapper_dealloc` sets `self->finalizing = 1;` before `_PyIOBase_finalize(op)`), and `Modules/_io/fileio.c:570-572` (`fileio_dealloc`).
- Bella: `runtime/include/bella/object.hpp:2971-2975` & `2751-2762` (`release_attributes` runs `io_del` before any kind-specific dealloc step), and `runtime/src/io.cpp:174-199` (`io_del` only sets `_finalizing = True` via `setattr` if `closed == 0`).

---

#### 2. `TextIOWrapper.write` checks pre-`replace()` length against `_CHUNK_SIZE`, encoding and releasing a shortened replaced `str` early

In `_io_TextIOWrapper_write_impl`, after calling `text.replace("\n", self->writenl)`, CPython checks `PyUnicode_IS_ASCII(text) && PyUnicode_GET_LENGTH(text) <= self->chunk_size && is_asciicompat_encoding(self->encodefunc)` using the **new** `text`'s length. When true, CPython stores a reference to `text` directly in `self->pending_bytes`, keeping it alive until the pending buffer is flushed.

In `runtime/src/io.cpp` (`tw_write`), `textlen` is computed from `given` before `replace()` (`std::int64_t textlen = str_length(given);`), and line 3352 checks `textlen <= t->chunk_size` instead of `str_length(text.get()) <= t->chunk_size`. When `given` is longer than `_CHUNK_SIZE` but `given.replace(...)` returns an ASCII `str` subclass instance whose length is `<= _CHUNK_SIZE`, Bella encodes it into a new `bytes` object immediately via `tw_encode` and drops `text` before `write()` returns instead of holding `text` until `flush()`.

**Program (`r53/p01.py`, row `tw_replace_long_to_short`):**
```python
import io

events = []

class S2(str):
    def __del__(self):
        events.append("S2_del")

class S1(str):
    def replace(self, old, new):
        events.append(("replace", old, new))
        return S2("ab")

class Buf(io.BytesIO):
    def write(self, b):
        events.append(("buf_write", bytes(b)))
        return super().write(b)

t = io.TextIOWrapper(Buf(), encoding="utf-8", newline="\r\n")
t._CHUNK_SIZE = 5
s1 = S1("12345\n")
n = t.write(s1)
del s1
events.append(("after_write", n))
t.flush()
events.append("after_flush")
print(events)
```

**CPython 3.15.2 output:**
```text
tw_replace_long_to_short: OK [('replace', '\n', '\r\n'), ('after_write', 6), 'S2_del', ('buf_write', b'ab'), 'after_flush']
```

**Compiled output:**
```text
tw_replace_long_to_short: OK [('replace', '\n', '\r\n'), 'S2_del', ('after_write', 6), ('buf_write', b'ab'), 'after_flush']
```

**Where in the code:**
- CPython: `Modules/_io/textio.c:1751-1780` (`textlen` is saved at line 1751 for the return value, while line 1777 checks `PyUnicode_GET_LENGTH(text) <= self->chunk_size` on the post-`replace` `text`).
- Bella: `runtime/src/io.cpp:3336` & `3352` (`if (s->ascii && textlen <= t->chunk_size && ascii_compatible(t->encodefunc))` uses pre-`replace` `textlen`).

---

#### 3. `FileIO.readinto` and `BufferedReader`/`BufferedRandom.readinto`/`readinto1` format `TypeError` with `NoneType` and 200-byte type names instead of `_PyArg_BadArgument`'s `None` and 50-byte limit

Argument Clinic's `Py_buffer(accept={rwbuffer})` converter for `FileIO.readinto`, `BufferedReader.readinto`, `BufferedReader.readinto1`, `BufferedRandom.readinto`, and `BufferedRandom.readinto1` calls `_PyArg_BadArgument`, which formats `Py_None` as `"None"` and truncates `Py_TYPE(arg)->tp_name` with `%.50s`.

Bella's `rw_buffer` (`runtime/src/io.cpp:433`, shared by `fio_readinto` at line 1522 and `readinto_buffered` at line 2137) formats `tp_name_200(value)` directly, printing `"NoneType"` for `None` and up to 200 bytes of the type name instead of 50 (unlike `bad_argument` at `runtime/src/io.cpp:3232`).

**Program (`r53/p01.py`, rows `fio_readinto_*`, `br_readinto*`):**
```python
import io, os, tempfile

LongType = type("A" * 80, (), {})
with tempfile.TemporaryDirectory() as td:
    p = os.path.join(td, "f.bin")
    open(p, "wb").close()
    with io.FileIO(p, "r") as f:
        for arg in (None, LongType()):
            try:
                f.readinto(arg)
            except TypeError as e:
                print(type(e).__name__, e)

br = io.BufferedReader(io.BytesIO(b"abc"))
for fn in (lambda: br.readinto(None), lambda: br.readinto1(None), lambda: br.readinto(LongType())):
    try:
        fn()
    except TypeError as e:
        print(type(e).__name__, e)
```

**CPython 3.15.2 output:**
```text
fio_readinto_none: EXC TypeError: readinto() argument 1 must be read-write bytes-like object, not None | ctx=None cause=None
fio_readinto_longtype: EXC TypeError: readinto() argument 1 must be read-write bytes-like object, not AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA | ctx=None cause=None
br_readinto_none: EXC TypeError: readinto() argument must be read-write bytes-like object, not None | ctx=None cause=None
br_readinto1_none: EXC TypeError: readinto1() argument must be read-write bytes-like object, not None | ctx=None cause=None
br_readinto_longtype: EXC TypeError: readinto() argument must be read-write bytes-like object, not AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA | ctx=None cause=None
```

**Compiled output:**
```text
fio_readinto_none: EXC TypeError: readinto() argument 1 must be read-write bytes-like object, not NoneType | ctx=None cause=None
fio_readinto_longtype: EXC TypeError: readinto() argument 1 must be read-write bytes-like object, not AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA | ctx=None cause=None
br_readinto_none: EXC TypeError: readinto() argument must be read-write bytes-like object, not NoneType | ctx=None cause=None
br_readinto1_none: EXC TypeError: readinto1() argument must be read-write bytes-like object, not NoneType | ctx=None cause=None
br_readinto_longtype: EXC TypeError: readinto() argument must be read-write bytes-like object, not AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA | ctx=None cause=None
```

**Where in the code:**
- CPython: `Modules/_io/clinic/fileio.c.h:256`, `Modules/_io/clinic/bufferedio.c.h:746,780`, and `Python/getargs.c:663-670` (`_PyArg_BadArgument`: `arg == Py_None ? "None" : Py_TYPE(arg)->tp_name` with `%.50s`).
- Bella: `runtime/src/io.cpp:433` (`rw_buffer`, used by `fio_readinto` at line 1522 and `readinto_buffered` at line 2137).

---

#### 4. `TextIOWrapper.tell` raises wrong `OverflowError` message when `buffer.tell()` overflows 64 bits after a read snapshot

When `TextIOWrapper` has an active decoder and snapshot (i.e. after reading), `_io_TextIOWrapper_tell_impl` converts the underlying buffer's `tell()` result with `PyLong_AsLongLong(posobj)`, which raises `OverflowError: Python int too large to convert to C long` (or `C long long` where `long` is 32-bit; on 64-bit Linux `PyLong_AsLongLong` delegates to `PyLong_AsLong` and says `"Python int too large to convert to C long"`).

In `runtime/src/io.cpp` (`tw_tell`), line 3645 raises `OverflowError("int too big to convert")` instead of `c_long`'s `"Python int too large to convert to C long"`.

**Program (`r53/p01.py`, rows `tw_tell_big_with_snap`, `tw_tell_neg_big_with_snap`):**
```python
import io

class CustomTellBuf(io.BytesIO):
    def __init__(self, data, tell_val):
        super().__init__(data)
        self.tell_val = tell_val
    def tell(self):
        return self.tell_val

for val in (2**70, -(2**70)):
    b = CustomTellBuf(b"abcdef", 6)
    t = io.TextIOWrapper(b, encoding="utf-8")
    t.read(1)
    b.tell_val = val
    try:
        t.tell()
    except OverflowError as e:
        print(type(e).__name__, e)
```

**CPython 3.15.2 output:**
```text
tw_tell_big_with_snap: EXC OverflowError: Python int too large to convert to C long | ctx=None cause=None
tw_tell_neg_big_with_snap: EXC OverflowError: Python int too large to convert to C long | ctx=None cause=None
```

**Compiled output:**
```text
tw_tell_big_with_snap: EXC OverflowError: int too big to convert | ctx=None cause=None
tw_tell_neg_big_with_snap: EXC OverflowError: int too big to convert | ctx=None cause=None
```

**Where in the code:**
- CPython: `Modules/_io/textio.c:2873` (`cookie.start_pos = PyLong_AsLongLong(posobj);`).
- Bella: `runtime/src/io.cpp:3645` (`if (!int_fits_i64(i.get(), cookie.start_pos)) raise_new("OverflowError", "int too big to convert");`).

---

#### 5. `BufferedWriter.write` and `BufferedRandom.write` use a stale/separate `blocked_errno` instead of `errno` when `raw.write` raises `BlockingIOError`

In CPython's `_io_BufferedWriter_write_impl`, when flushing the existing write buffer fails with `BlockingIOError` (`_buffered_check_blocking_error() != NULL`) and the new write exceeds the remaining space in the buffer, CPython buffers `avail` bytes and calls `_set_BlockingIOError("write could not complete without blocking", avail)`, which constructs `BlockingIOError(errno, msg, written)` from C's `errno`.

In `runtime/src/io.cpp`, `set_blocking_error` instead reads a separate global `int blocked_errno = 0;`, which is only assigned when `raw_write` sees `raw.write()` return `None` (`if (res.get() == None()) { blocked_errno = errnum; return -2; }`), and is neither updated when `raw.write()` raises `BlockingIOError` (e.g. by calling `os.write` on a non-blocking descriptor, which sets `errno = EAGAIN`) nor cleared before `raw.write()`. This causes two observable divergences in `BlockingIOError.errno` (and `e.args[0]`):
1. If a Python raw stream's `write()` calls `os.write()` on a full non-blocking pipe (raising `BlockingIOError` with `errno == EAGAIN == 11`), CPython raises `BlockingIOError` with `e.errno == 11`, whereas Bella raises `BlockingIOError` with `e.errno == 0` (the initial `blocked_errno`).
2. Once any `BufferedWriter` has seen `raw.write()` return `None` with `errno == EAGAIN` (setting `blocked_errno = 11`), a subsequent unrelated `BufferedWriter` whose Python raw stream raises `BlockingIOError(0, "custom zero", 0)` (after `_bufferedwriter_raw_write` set `errno = 0`) raises `BlockingIOError` with `e.errno == 0` in CPython, whereas Bella leaks `e.errno == 11` from the earlier stream.

**Program (`r53/p02.py`, row `blocked_errno_cases`):**
```python
import io, os

rfd, wfd = os.pipe()
try:
    os.set_blocking(wfd, False)
    while True:
        try:
            os.write(wfd, b"x" * 65536)
        except BlockingIOError:
            break

    class RaisingRawPipe(io.RawIOBase):
        closed = False
        def writable(self): return True
        def write(self, b): return os.write(wfd, b)

    raw1 = RaisingRawPipe()
    bw1 = io.BufferedWriter(raw1, buffer_size=8)
    bw1.write(b"12345")
    try:
        bw1.write(b"67890")
    except BlockingIOError as e:
        print("case_b_pipe_raise:", e.errno, e.characters_written, e.args)
    raw1.closed = True

    fio = io.FileIO(wfd, "w", closefd=False)
    bw_fio = io.BufferedWriter(fio, buffer_size=4)
    try:
        bw_fio.write(b"12345678")
    except BlockingIOError as e:
        print("fio_none_block:", e.errno, e.characters_written)
    fio.close()

    class RaisingRawZero(io.RawIOBase):
        closed = False
        def writable(self): return True
        def write(self, b): raise BlockingIOError(0, "custom zero", 0)

    raw2 = RaisingRawZero()
    bw2 = io.BufferedWriter(raw2, buffer_size=8)
    bw2.write(b"12345")
    try:
        bw2.write(b"67890")
    except BlockingIOError as e:
        print("case_a_stale_after_fio:", e.errno, e.characters_written, e.args)
    raw2.closed = True
finally:
    os.close(rfd)
    os.close(wfd)
```

**CPython 3.15.2 output:**
```text
blocked_errno_cases: OK [('case_b_pipe_raise', 11, 3, (11, 'write could not complete without blocking', 3)), ('fio_none_block', 11, 4), ('case_a_stale_after_fio', 0, 3, (0, 'write could not complete without blocking', 3))]
```

**Compiled output:**
```text
blocked_errno_cases: OK [('case_b_pipe_raise', 0, 3, (0, 'write could not complete without blocking', 3)), ('fio_none_block', 11, 4), ('case_a_stale_after_fio', 11, 3, (11, 'write could not complete without blocking', 3))]
```

**Where in the code:**
- CPython: `Modules/_io/bufferedio.c:756-765` (`_set_BlockingIOError` uses `errno`), `1995-2008` (`_bufferedwriter_raw_write` zeroes `errno = 0` before `raw.write`), and `2164-2165`.
- Bella: `runtime/src/io.cpp:1843-1848` (`blocked_errno` global read by `set_blocking_error`), `1909-1924` (`blocked_errno` only updated when `res.get() == None()`), and `2458`.


---

#### 6. `FileIO.__init__` fails to clear `stat_atopen` when mode validation fails, leaving stale `_blksize` and `_isatty_open_only()`

In CPython's `_io_FileIO___init___impl`, every mode-validation failure (`bad_mode` for empty/duplicate/conflicting mode flags and `default:` for invalid mode characters) jumps to `goto error;`, which frees and zeroes `self->stat_atopen`:
```c
    PyMem_Free(self->stat_atopen);
    self->stat_atopen = NULL;
```
Consequently, if an already-initialised `FileIO` with `closefd=False` on a regular file is re-initialised with an invalid mode (e.g. `f.__init__(fd, "invalid")`, `"rw"`, `""`, or `"r++"`), `self->fd` becomes `-1` and `self->stat_atopen` is cleared to `NULL`, so `f._blksize` falls back to `io.DEFAULT_BUFFER_SIZE` (`131072`) and `f._isatty_open_only()` calls `_io_FileIO_isatty_impl`, raising `ValueError: I/O operation on closed file`.

In `runtime/src/io.cpp` (`fio_init`, lines 1320–1357), mode validation raises `ValueError` *before* entering the `try` block at line 1361 whose `catch` handler sets `f->has_stat = false;` (line 1432). As a result, `f->has_stat` remains `true` after the failed `__init__`: `f._blksize` continues returning the previous file's `st_blksize`, and `f._isatty_open_only()` returns `False` instead of raising `ValueError: I/O operation on closed file` even though `f.closed` is `True`.

**Program (`r53/p03.py`, row `fileio_reinit_stat`):**
```python
import io, os, tempfile

out = []
with tempfile.TemporaryDirectory() as td:
    p = os.path.join(td, "reg.bin")
    with open(p, "wb") as fp:
        fp.write(b"hello")
    for label, close_first, mode in [
        ("bad_mode_char", False, "invalid"),
        ("bad_mode_rw", False, "rw"),
        ("bad_mode_empty", False, ""),
        ("bad_mode_plusplus", False, "r++"),
        ("closed_then_bad_mode", True, "invalid"),
    ]:
        fd = os.open(p, os.O_RDONLY)
        try:
            f = io.FileIO(fd, "r", closefd=False)
            blk_before = f._blksize == io.DEFAULT_BUFFER_SIZE
            if close_first:
                f.close()
            try:
                f.__init__(fd, mode)
            except Exception as e:
                err_name = type(e).__name__
            blk_after = f._blksize == io.DEFAULT_BUFFER_SIZE
            try:
                tty = ("OK", f._isatty_open_only())
            except Exception as e:
                tty = (type(e).__name__, str(e))
            out.append((label, blk_before, err_name, blk_after, tty))
        finally:
            os.close(fd)
print(out)
```

**CPython 3.15.2 output:**
```text
fileio_reinit_stat: OK [('bad_mode_char', False, 'ValueError', True, ('ValueError', 'I/O operation on closed file')), ('bad_mode_rw', False, 'ValueError', True, ('ValueError', 'I/O operation on closed file')), ('bad_mode_empty', False, 'ValueError', True, ('ValueError', 'I/O operation on closed file')), ('bad_mode_plusplus', False, 'ValueError', True, ('ValueError', 'I/O operation on closed file')), ('closed_then_bad_mode', False, 'ValueError', True, ('ValueError', 'I/O operation on closed file')), ('neg_fd', False, 'ValueError', False, ('OK', False)), ('closefd_false_with_name', False, 'ValueError', True, ('ValueError', 'I/O operation on closed file'))]
```

**Compiled output:**
```text
fileio_reinit_stat: OK [('bad_mode_char', False, 'ValueError', False, ('OK', False)), ('bad_mode_rw', False, 'ValueError', False, ('OK', False)), ('bad_mode_empty', False, 'ValueError', False, ('OK', False)), ('bad_mode_plusplus', False, 'ValueError', False, ('OK', False)), ('closed_then_bad_mode', False, 'ValueError', False, ('OK', False)), ('neg_fd', False, 'ValueError', False, ('OK', False)), ('closefd_false_with_name', False, 'ValueError', True, ('ValueError', 'I/O operation on closed file'))]
```

**Where in the code:**
- CPython: `Modules/_io/fileio.c:327-376` (`goto bad_mode;` / `goto error;`), `538-539` (`PyMem_Free(self->stat_atopen); self->stat_atopen = NULL;`), `1250-1253` (`_io_FileIO_isatty_open_only`), and `1306-1310` (`fileio_get_blksize`).
- Bella: `runtime/src/io.cpp:1320-1357` (mode errors raised before `try` at line 1361, skipping `f->has_stat = false;` at line 1432), `1659-1660` (`fio_isatty_open_only`), and `1670-1673` (`fio_blksize_get`).


---

#### 7. `TextIOWrapper.__repr__` segfaults when `name` or `mode` reentrantly leaves `encoding` unset via a failed `__init__`

In `textiowrapper_repr` (`Modules/_io/textio.c:3105-3134`), CPython checks `CHECK_INITIALIZED(self)` at entry, then evaluates `self.name`, `repr(name)`, `self.mode`, and `repr(mode)` before formatting `self->encoding` with `PyUnicode_FromFormat("%U encoding=%R>", res, self->encoding)`. If any of those Python callbacks reentrantly calls `self.__init__(...)` and that re-initialisation fails after resetting `self` (e.g. `LookupError` on an unknown encoding), `self->encoding` is cleared to `NULL`. `PyUnicode_FromFormat`'s `%R` handler explicitly formats a `NULL` `PyObject *` pointer as `<NULL>`, returning `"<_io.TextIOWrapper name='f.txt' encoding=<NULL>>"`.

In `runtime/src/io.cpp` (`tw_repr`, line 3865), Bella passes `fld(t, TW_ENCODING)` directly to `repr_of(...)` without checking `.is_unset()`. Because `Obj{}` has raw bits `0` (tag bit `0`, i.e. a `nullptr` `Object*`), `repr_of(Obj{})` dereferences `nullptr` in `repr_unchecked` (`runtime/src/ops.cpp:1098-1177`) and crashes with `Segmentation fault` (exit 139).

**Program (`r53/p04.py`):**
```python
import io

def probe_tw_repr_reentrant_init():
    b = io.BytesIO(b"hello")
    t = io.TextIOWrapper(b, encoding="utf-8")

    class EvilName:
        def __repr__(self):
            try:
                t.__init__(b, encoding="definitely-no-such-encoding-r53")
            except LookupError:
                pass
            return "'f.txt'"

    b.name = EvilName()
    return repr(t)

print("tw_repr_reinit:", probe_tw_repr_reentrant_init())
```

**CPython 3.15.2 output:**
```text
tw_repr_reinit: <_io.TextIOWrapper name='f.txt' encoding=<NULL>>
```
(exit code `0`)

**Compiled output:**
```text
Segmentation fault (core dumped)
```
(exit code `139`)

**Where in the code:**
- CPython: `Modules/_io/textio.c:1197-1210` (`_io_TextIOWrapper___init___impl` clears `self->encoding` via `Py_CLEAR(self->encoding)` before codec lookup) and `3133-3134` (`PyUnicode_FromFormat("%U encoding=%R>", res, self->encoding)`, where `%R` formats `NULL` as `<NULL>`).
- Bella: `runtime/src/io.cpp:3264` (`tw_clear(t, TW_ENCODING)` sets `fld(t, TW_ENCODING)` to `Obj{}`) and `3865` (`Ref shown = repr_of(fld(t, TW_ENCODING));` passes unset `Obj{}` to `repr_of`, dereferencing `nullptr` in `runtime/src/ops.cpp`).
