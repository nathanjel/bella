"""_io, in Python from Modules/_io (bufferedio.c, bytesio.c, textio.c, _iomodule.c); see itertools.py beside it. The four base
classes, StringIO and FileIO are C++ (runtime/src/io.cpp, D15), handed over by `_io_call`.

Each class is the C's: its name, its bases, what it keeps and the order it does things in, with the C's messages. What the C keeps in its struct
is in private slots here, and the instance has a __dict__ as the C's does (`name` and `mode` are set in it). The system calls are posix.cpp's
(`_sys`), with the convention of posix.py: a negative result is -errno.

A buffered stream hands its raw stream's readinto() a writable memoryview of its buffer and its write() a read-only one, of no object's
(`obj` is None), as CPython does; a view the raw stream keeps aliases the octets. Not written: readinto1 on a program's buffer, and
reconfigure.
"""

__all__ = ["BufferedRWPair", "BufferedRandom", "BufferedReader", "BufferedWriter", "BytesIO", "DEFAULT_BUFFER_SIZE", "FileIO",
           "IncrementalNewlineDecoder", "StringIO", "TextIOWrapper", "UnsupportedOperation", "_BufferedIOBase", "_BytesIOBuffer", "_IOBase", "_RawIOBase",
           "_TextIOBase", "open", "open_code", "text_encoding"]

__name__ = "_io"

try:
    _number_index                                # noqa: B018  # PyNumber_Index
    _tp_name                                     # noqa: B018  # Py_TYPE(obj)->tp_name
    _keyword_suggestion                          # noqa: B018  # _Py_CalculateSuggestions
    _bella_new_instance                          # noqa: B018  # tp_alloc
    _sys                                         # noqa: B018  # the system calls, by name (posix.cpp)
    _io_call                                     # noqa: B018  # the runtime's part, by name
    _has_dict                                    # noqa: B018  # the C's self->dict is not NULL
    _own_dict                                    # noqa: B018  # the C's self->dict, read or (with a second argument) replaced
    _has_slot                                    # noqa: B018  # a slot of the type, by its own MRO and dicts: the runtime's (RL-644)
    _lookup_special                              # noqa: B018  # _PyObject_LookupSpecial
    _buffer_bytes                                # noqa: B018  # a bytes's or bytearray's octets as an exact bytes: the runtime's (RL-698)
    _own_data                                    # noqa: B018  # an argument's own data as the exact base object: the runtime's (RL-698)
    _warn                                        # noqa: B018  # PyErr_WarnEx(category, message, 1): a message and the category's name
    _raise_as_is                                 # noqa: B018  # a pending error raised on after the C's work on it, no context taken
    _repr_text                                   # noqa: B018  # %R: the characters of an object's repr, an exact str (RL-748's class)
    _tp_new_is                                   # noqa: B018  # type->tp_new == base->tp_new: the slot, with its history (RL-810)
    _set_context                                 # noqa: B018  # PyException_SetContext: the field, no __setattr__ of the class (RL-759)
    _is_c_type                                   # noqa: B018  # the object's type is CPython's, not a class of the program's
    _type_name                                   # noqa: B018  # _PyType_Name(Py_TYPE(x)): tp_name after its last dot, no attribute of the class (RL-767)
    _type_fullname                               # noqa: B018  # %T: the fully qualified name of an object's type
    _is_view                                     # noqa: B018  # the object is a memoryview, whatever builtins.memoryview is now
    _view_ok                                     # noqa: B018  # a memoryview whose simple buffer can be had
    _view_target                                 # noqa: B018  # a writable view's (bytearray, first octet, length), or None
    _view_of_memory                              # noqa: B018  # PyMemoryView_FromMemory: a view of octets no object exports
    _holders                                     # noqa: B018  # how many hold an object, as the runtime counts them
    _buffer_export                               # noqa: B018  # a Py_buffer taken or let go: a bytearray's export, a view's own
    _gc                                          # noqa: B018  # gc's primitives: "finalizing", the collection's finaliser pass running
except NameError:
    def _arg_type(value: object) -> str:
        return "None" if value is None else _tp_name(value).encode()[:50].decode("utf-8", "ignore")

    def _view_target(value: object, writable: bool = True) -> tuple[bytearray, int, int] | None:   # a stand-in for CPython's run of this file
        raise ImportError("this file needs the runtime's primitives")

    def _buffer_export(value: object, delta: int) -> None:   # a stand-in for CPython's run of this file
        pass

    def _view_of_memory(data: object, start: int, length: int, readonly: bool) -> memoryview:   # a stand-in for CPython's run of this file
        return memoryview(data)[start:start + length]  # type: ignore[arg-type]

    def _holders(value: object) -> int:          # a stand-in for CPython's run of this file
        return 0

    def _gc(what: str) -> bool:                  # a stand-in for CPython's run of this file
        return False


    def _is_view(value: object) -> bool:         # a stand-in for CPython's run of this file
        return type(value) is memoryview

    def _view_ok(value: object) -> bool:         # a stand-in for CPython's run of this file
        if type(value) is not memoryview:
            return False
        try:
            memoryview.__len__(value)  # type: ignore[arg-type]
        except ValueError:
            return False
        return value.c_contiguous  # type: ignore[attr-defined, no-any-return]

    from collections.abc import Callable
    from typing import Any

    def _missing(*args: object) -> Any:
        raise ImportError("this file needs the runtime's primitives")

    _number_index: Callable[..., int] = _missing
    _tp_name: Callable[..., str] = _missing
    _keyword_suggestion: Callable[..., str | None] = _missing
    _bella_new_instance: Callable[..., Any] = _missing
    _sys: Callable[..., Any] = _missing
    _io_call: Callable[..., Any] = _missing
    _has_dict: Callable[..., bool] = _missing
    _own_dict: Callable[..., Any] = _missing
    _has_slot: Callable[..., bool] = _missing
    _lookup_special: Callable[..., tuple[Any, ...]] = _missing
    _buffer_bytes: Callable[..., bytes] = _missing
    _own_data: Callable[..., Any] = _missing
    _warn: Callable[..., Any] = _missing
    _raise_as_is: Callable[..., Any] = _missing

    def _repr_text(value: object) -> str:        # a stand-in for CPython's run of this file
        return str.__str__(repr(value))

    def _tp_new_is(cls: type, base: type) -> bool:   # a stand-in for CPython's run of this file
        return cls.__new__ is base.__new__

    def _set_context(error: BaseException, context: BaseException) -> None:   # a stand-in for CPython's run of this file
        BaseException.__dict__["__context__"].__set__(error, context)

    def _is_c_type(value: object) -> bool:       # a stand-in for CPython's run of this file
        return type(value).__module__ != "__main__"

    def _type_name(value: object, limit: int | None = None) -> str:        # a stand-in for CPython's run of this file
        name = type(value).__name__
        return name.encode()[:limit].decode("utf-8", "ignore")

    def _type_fullname(value: object) -> str:    # a stand-in for CPython's run of this file
        cls = type(value)
        return cls.__qualname__ if cls.__module__ in ("builtins", "__main__") else cls.__module__ + "." + cls.__qualname__

_END = object()


def _next_only(it: object) -> object:
    """An iterator the C holds, for a `for` of this file: its __next__ alone is called from here on. A `for` asks its
    operand for an iterator again, which is a second __iter__ call on an iterator of a class of the program's; the C took
    the iterator once (PyObject_GetIter) and calls tp_iternext (RL-765). The item is handed on and not kept: the C has
    let go of it before it asks for the next one, and a loop of this file does the same with `del` (RL-782)."""
    held: list[object] = []
    while True:
        held.append(next(it, _END))  # type: ignore[call-overload]
        if held[0] is _END:
            return
        yield held.pop()


def _tp_iter(iterable: object) -> object:        # PyObject_GetIter, once
    it = iter(iterable)  # type: ignore[call-overload]
    return it if _is_c_type(it) else _next_only(it)

DEFAULT_BUFFER_SIZE = 128 * 1024
_ABSENT = object()
_SSIZE_MAX = 2**63 - 1


class UnsupportedOperation(OSError, ValueError):
    pass


UnsupportedOperation.__module__ = "io"


def _refuse(what: str) -> None:
    _io_call("refuse", what)


def _unpack(name: str, args: tuple[object, ...], kwds: dict[str, object], names: tuple[str, ...], minpos: int, maxpos: int, posonly: int = 0) -> list[object]:
    """_PyArg_UnpackKeywords: the values, or _ABSENT for one not given; the first `posonly` names cannot be given by keyword."""
    nargs = len(args)
    nkw = len(kwds)
    maxargs = len(names)
    if nargs + nkw > maxargs:
        raise TypeError(name + "() takes at most " + str(maxargs) + (" keyword" if nargs == 0 else "") + " argument" + ("" if maxargs == 1 else "s") + " (" + str(nargs + nkw) + " given)")
    if nargs > maxpos:
        if maxpos == 0:
            raise TypeError(name + "() takes no positional arguments")
        raise TypeError(name + "() takes " + ("at most" if minpos < maxpos else "exactly") + " " + str(maxpos) + " positional argument" + ("" if maxpos == 1 else "s") + " (" + str(nargs) + " given)")
    minposonly = min(minpos, posonly)
    if nargs < minposonly:
        raise TypeError(name + "() takes " + ("at least" if minposonly < maxpos else "exactly") + " " + str(minposonly) + " positional argument" + ("" if minposonly == 1 else "s") + " (" + str(nargs) + " given)")
    out: list[object] = [*args, *[_ABSENT] * (maxargs - nargs)]
    if nkw:
        i = posonly
        while i < nargs:
            if names[i] in kwds:
                raise TypeError("argument for " + name + "() given by name ('" + names[i] + "') and position (" + str(i + 1) + ")")
            i += 1
    left = nkw
    i = nargs
    while i < maxargs:
        if not left and i >= minpos:
            break
        if left and i >= posonly and names[i] in kwds:
            out[i] = kwds[names[i]]
            left -= 1
        elif i < minpos:
            raise TypeError(name + "() missing required argument '" + names[i] + "' (pos " + str(i + 1) + ")")
        i += 1
    if left > 0:                                 # error_unexpected_keyword
        keyword_names = names[posonly:]
        for keyword in kwds:
            if keyword not in keyword_names:
                suggestion = _keyword_suggestion(keyword_names, keyword)
                if suggestion is not None:
                    raise TypeError(name + "() got an unexpected keyword argument '" + keyword + "'. Did you mean '" + suggestion + "'?")
                raise TypeError(name + "() got an unexpected keyword argument '" + keyword + "'")
    return out


def _noargs(shown: str, args: tuple[object, ...], kwds: dict[str, object]) -> None:   # METH_NOARGS, bound: args[0] is self
    if kwds:
        raise TypeError(shown + "() takes no keyword arguments")
    if len(args) != 1:
        raise TypeError(shown + "() takes no arguments (" + str(len(args) - 1) + " given)")


def _one(shown: str, args: tuple[object, ...], kwds: dict[str, object]) -> object:   # METH_O, bound
    if kwds:
        raise TypeError(shown + "() takes no keyword arguments")
    if len(args) != 2:
        raise TypeError(shown + "() takes exactly one argument (" + str(len(args) - 1) + " given)")
    return args[1]


def _positional(name: str, shown: str, args: tuple[object, ...], kwds: dict[str, object], low: int, high: int) -> int:   # METH_FASTCALL, bound
    if kwds:
        raise TypeError(shown + "() takes no keyword arguments")
    n = len(args) - 1
    if n < low:
        raise TypeError(name + " expected " + ("" if low == high else "at least ") + str(low) + " argument" + ("" if low == 1 else "s") + ", got " + str(n))
    if n > high:
        raise TypeError(name + " expected " + ("" if low == high else "at most ") + str(high) + " argument" + ("" if high == 1 else "s") + ", got " + str(n))
    return n


def _ssize_or_none(value: object, absent: int = -1) -> int:   # Py_ssize_t(accept={int, NoneType}) = -1
    if value is _ABSENT or value is None:
        return absent
    if not issubclass(type(value), int) and not _has_slot(value, "__index__"):
        raise TypeError("argument should be integer or None, not '" + _tp_name(value, 200) + "'")
    return _ssize(value)


def _ssize(value: object) -> int:                # Py_ssize_t's converter: __index__, within the C type
    out = _number_index(value)
    if out > _SSIZE_MAX or out < -_SSIZE_MAX - 1:
        raise OverflowError("Python int too large to convert to C ssize_t")
    return out


def _int(value: object) -> int:                  # PyLong_AsInt
    out = _number_index(value)
    if out > 2**31 - 1 or out < -(2**31):
        raise OverflowError("Python int too large to convert to C int")
    return out


def _off(value: object) -> int:                  # Py_off_t: PyLong_AsLongLong
    if not issubclass(type(value), int):
        if _has_slot(value, "__index__"):
            value = _number_index(value)
        else:
            raise TypeError("'" + _tp_name(value, 200) + "' object cannot be interpreted as an integer")
    out = int.__index__(value)  # type: ignore[arg-type]
    if out > _SSIZE_MAX or out < -_SSIZE_MAX - 1:
        raise OverflowError("Python int too large to convert to C long")
    return out


def _c_string(value: object, what: str) -> str:  # str(accept={str, NoneType}): a C string, or None
    """The argument as the C has it from here on: its characters. What is made of a C string later is a plain str, whatever
    class the argument was of (RL-698)."""
    if not issubclass(type(value), str):
        raise TypeError(what + " must be str or None, not " + _arg_type(value))
    str.encode(value, "utf-8")
    if str.__contains__(value, "\0"):
        raise ValueError("embedded null character")
    return _own_data(value)  # type: ignore[no-any-return]


def _special(value: object, name: str) -> object:
    """The type's method, bound, as PyOS_FSPath and path_converter read it: None where the type has none, where it is None,
    and where binding it raised ("(NULL == func) || (func == Py_None)": the C sets its TypeError over whatever the lookup
    left, so the caller raises its own after this handler has ended, RL-648)."""
    try:
        found = _lookup_special(value, name)
    except BaseException:
        return None
    return found[0] if found else None


def _fspath(path: object) -> object:             # PyOS_FSPath
    if issubclass(type(path), (str, bytes)):
        return path
    func = _special(path, "__fspath__")
    if func is None:
        raise TypeError("expected str, bytes or os.PathLike object, not " + _type_name(path, 200))
    result = func()  # type: ignore[operator]
    if not issubclass(type(result), (str, bytes)):
        raise TypeError("expected " + _type_name(path, 200) + ".__fspath__() to return str or bytes, not " + _type_name(result, 200))
    return result


def _is_bytes_like(value: object) -> bool:
    if issubclass(type(value), (bytes, bytearray)):
        return True
    if _is_view(value):                          # a memoryview, whose simple buffer _buffer_bytes takes
        return True
    if _has_slot(value, "__buffer__"):
        _refuse("[P2+] the buffer protocol (__buffer__)")
    return False


def _rw_buffer(value: object, method: str, argument: str = "argument") -> tuple[bytearray, int, int]:
    """Py_buffer(accept={rwbuffer}): PyObject_GetBuffer(PyBUF_WRITABLE), held until the caller's _buffer_export(value, -1): the
    bytearray the octets are in, the first and how many (a bytearray's own, or a writable view's with its items next to each
    other; any other view's refusal is the converter's TypeError)."""
    if issubclass(type(value), bytearray):
        _buffer_export(value, 1)
        return value, 0, bytearray.__len__(value)  # type: ignore[arg-type, return-value]
    target = _view_target(value) if _is_view(value) else None
    if target is not None:
        _buffer_export(value, 1)
        return target
    if not _is_view(value) and not issubclass(type(value), bytes) and _has_slot(value, "__buffer__"):
        _refuse("[P2+] the buffer protocol (__buffer__)")
    raise TypeError(method + "() " + argument + " must be read-write bytes-like object, not " + _arg_type(value))


def _buffer(value: object) -> bytes:             # PyObject_GetBuffer, read-only: the bytes
    if not _is_bytes_like(value):
        raise TypeError("a bytes-like object is required, not '" + _tp_name(value, 100) + "'")
    return _buffer_bytes(value)


# ---- _IOBase (iobase.c) ----

# The four base classes are C++ (runtime/src/io.cpp, D15): CPython's C types, which every class below derives from
_IOBase, _RawIOBase, _BufferedIOBase, _TextIOBase = _io_call("bases", UnsupportedOperation)


# ---- FileIO (fileio.c) is C++ (runtime/src/io.cpp, D15): CPython's C type ----

FileIO = _io_call("fileio")


# ---- BufferedReader, BufferedWriter, BufferedRandom, BufferedRWPair (bufferedio.c) are C++ (runtime/src/io.cpp, D15) ----

BufferedReader, BufferedWriter, BufferedRandom, BufferedRWPair = _io_call("buffered")


# ---- BytesIO (bytesio.c) ----

def _bio_check_closed(self: BytesIO) -> None:
    if self._a_buf is None:
        raise ValueError("I/O operation on closed file.")


def _bio_data(self: BytesIO) -> bytes | bytearray:   # PyBytes_AS_STRING(self->buf): the shared object while there is one
    shared: bytes | None = self._e_shared
    return shared if shared is not None else self._a_buf  # type: ignore[return-value]


def _bio_unshare(self: BytesIO) -> None:   # unshare_buffer: before a write, a resize or an export, a buffer of the stream's own
    shared: bytes | None = self._e_shared
    if shared is not None:
        self._e_shared = None
        if bytearray.__len__(self._a_buf) != self._c_string_size:   # made of the shared object and never filled: copied now
            self._a_buf = bytearray(shared)


def _bio_scan_eol(self: BytesIO, length: int) -> int:   # scan_eol: the bytes up to and including the next newline, at most `length` (-1: all)
    buf = _bio_data(self)
    if self._b_pos >= self._c_string_size:
        return 0
    maxlen = self._c_string_size - self._b_pos
    if 0 <= length < maxlen:
        maxlen = length
    found = buf.find(b"\n", self._b_pos, self._b_pos + maxlen)
    return maxlen if found < 0 else found - self._b_pos + 1


def _bio_read_bytes(self: BytesIO, size: int) -> bytes:   # read_bytes: the buffer itself when it is all that is read, from 0
    if size > 1 and self._b_pos == 0 and self._e_shared is not None and size == bytes.__len__(self._e_shared) and self._d_exports == 0:
        self._b_pos += size
        return self._e_shared
    out = bytes(_bio_data(self)[self._b_pos:self._b_pos + size])
    self._b_pos += size
    return out


def _bio_write_bytes(self: BytesIO, data: bytes) -> int:   # write_bytes
    _bio_check_closed(self)
    if self._d_exports > 0:
        raise BufferError("Existing exports of data: object cannot be re-sized")
    length = bytes.__len__(data)
    if length == 0:
        return 0
    _bio_unshare(self)                           # what was given out stays as it was
    buf: bytearray = self._a_buf  # type: ignore[assignment]
    endpos = self._b_pos + length
    if self._b_pos > self._c_string_size:
        buf[self._c_string_size:self._b_pos] = bytes(self._b_pos - self._c_string_size)
    buf[self._b_pos:endpos] = data
    if endpos > self._c_string_size:
        self._c_string_size = endpos
    self._b_pos = endpos
    return length


class BytesIO(_BufferedIOBase):
    # _e_shared: the bytes object CPython's buffer is while the stream shares it (an exact bytes it was made with, or what
    # getvalue gave out): getvalue, and a read of all of it from 0, give that object back, as CPython's do, and a stream made
    # of one reads it in place; _a_buf is filled from it at the first write, resize or export (unshare_buffer; RL-973)
    __slots__ = ("_a_buf", "_b_pos", "_c_string_size", "_d_exports", "_e_shared")
    __release__ = ("_a_buf", "_e_shared", "_b_pos", "_c_string_size", "_d_exports", "__dict__", "__weakref__")   # bytesio_dealloc: the weak references last

    def __new__(cls, *args: object, **kwds: object) -> BytesIO:
        self: BytesIO = _bella_new_instance(cls)
        self._a_buf = bytearray()
        self._b_pos = 0
        self._c_string_size = 0
        self._d_exports = 0
        self._e_shared = None
        return self

    def __init__(*args: object, **kwds: object) -> None:  # noqa: N805
        self: BytesIO = args[0]  # type: ignore[assignment]
        (initial_bytes,) = _unpack("BytesIO", args[1:], kwds, ("initial_bytes",), 0, 1)
        if self._d_exports > 0:
            raise BufferError("Existing exports of data: object cannot be re-sized")
        self._c_string_size = 0                  # "In case, __init__ is called multiple times."
        self._b_pos = 0
        self._e_shared = None
        if initial_bytes is _ABSENT or initial_bytes is None:
            if self._a_buf is not None:          # nothing more: a closed stream stays closed (RL-789)
                self._a_buf = bytearray()
        elif type(initial_bytes) is bytes:       # Py_XSETREF(self->buf, initvalue): the buffer of a closed stream too, open again
            self._a_buf = bytearray()            # filled from the shared object when it is first written (_bio_unshare)
            self._c_string_size = bytes.__len__(initial_bytes)
            self._e_shared = initial_bytes       # the object itself
        else:                                    # _io_BytesIO_write_impl: the argument's buffer first, then a closed stream's refusal
            data = _buffer(initial_bytes)
            _bio_check_closed(self)
            self._a_buf = bytearray()
            _bio_write_bytes(self, data)
            self._b_pos = 0

    def getvalue(*args: object, **kwds: object) -> bytes:  # noqa: N805
        _noargs("BytesIO.getvalue", args, kwds)
        self: BytesIO = args[0]  # type: ignore[assignment]
        _bio_check_closed(self)
        if self._c_string_size <= 1 or self._d_exports > 0:
            return bytes(_bio_data(self)[:self._c_string_size])
        if self._e_shared is None:               # the buffer made the size of the stream, and kept: given out from now on
            self._e_shared = bytes(self._a_buf[:self._c_string_size])  # type: ignore[index]
        return self._e_shared

    def getbuffer(*args: object, **kwds: object) -> object:  # noqa: N805
        if len(args) > 1 or kwds:                # the clinic's defining class: METH_METHOD, and no arguments
            raise TypeError("getbuffer() takes no arguments")
        self: BytesIO = args[0]  # type: ignore[assignment]
        _bio_check_closed(self)
        _bio_unshare(self)                       # bytesio_getbuffer unshares the buffer first: a view writes into it
        buf: _BytesIOBuffer = _bella_new_instance(_BytesIOBuffer)   # the buffer object, which holds the stream; the view's
        buf._source = self                       # managed buffer holds it, and counts an export on the stream while it lasts
        return memoryview(buf)                   # PyMemoryView_FromObject

    def read(*args: object, **kwds: object) -> bytes:  # noqa: N805
        n = _positional("read", "BytesIO.read", args, kwds, 0, 1)
        self: BytesIO = args[0]  # type: ignore[assignment]
        size = _ssize_or_none(args[1]) if n else -1
        _bio_check_closed(self)
        avail = self._c_string_size - self._b_pos
        if avail < 0:
            avail = 0
        if size < 0 or size > avail:
            size = avail
        return _bio_read_bytes(self, size)

    def read1(*args: object, **kwds: object) -> bytes:  # noqa: N805
        n = _positional("read1", "BytesIO.read1", args, kwds, 0, 1)
        self: BytesIO = args[0]  # type: ignore[assignment]
        size = _ssize_or_none(args[1]) if n else -1
        return BytesIO.read(self, size)

    def readline(*args: object, **kwds: object) -> bytes:  # noqa: N805
        n = _positional("readline", "BytesIO.readline", args, kwds, 0, 1)
        self: BytesIO = args[0]  # type: ignore[assignment]
        size = _ssize_or_none(args[1]) if n else -1
        _bio_check_closed(self)
        count = _bio_scan_eol(self, size)
        return _bio_read_bytes(self, count)

    def readlines(*args: object, **kwds: object) -> list[bytes]:  # noqa: N805
        n = _positional("readlines", "BytesIO.readlines", args, kwds, 0, 1)
        self: BytesIO = args[0]  # type: ignore[assignment]
        arg = args[1] if n else None
        _bio_check_closed(self)
        if issubclass(type(arg), int):
            maxsize = _ssize(arg)
        elif arg is None:
            maxsize = -1
        else:
            raise TypeError("integer argument expected, got '" + _tp_name(arg) + "'")
        result: list[bytes] = []
        size = 0
        while True:
            count = _bio_scan_eol(self, -1)
            if count == 0:
                break
            result.append(bytes(_bio_data(self)[self._b_pos:self._b_pos + count]))
            self._b_pos += count
            size += count
            if maxsize > 0 and size >= maxsize:
                break
        return result

    def readinto(*args: object, **kwds: object) -> int:  # noqa: N805
        b = _one("BytesIO.readinto", args, kwds)
        self: BytesIO = args[0]  # type: ignore[assignment]
        target, first, length = _rw_buffer(b, "readinto")
        try:
            _bio_check_closed(self)
            avail = self._c_string_size - self._b_pos
            if length > avail:
                length = avail
            if length < 0:
                length = 0
            bytearray.__setitem__(target, slice(first, first + length), _bio_data(self)[self._b_pos:self._b_pos + length])
            self._b_pos += length
        finally:
            _buffer_export(b, -1)                # PyBuffer_Release: the clinic's exit
        return length

    def truncate(*args: object, **kwds: object) -> int:  # noqa: N805
        n = _positional("truncate", "BytesIO.truncate", args, kwds, 0, 1)
        self: BytesIO = args[0]  # type: ignore[assignment]
        arg = args[1] if n else None
        _bio_check_closed(self)
        if self._d_exports > 0:
            raise BufferError("Existing exports of data: object cannot be re-sized")
        if arg is None:
            size = self._b_pos
        else:
            size = _off(arg)
            if size < 0:
                raise ValueError("negative size value " + str(size))
            _bio_check_closed(self)              # the size's conversion may have run the program's code
            if self._d_exports > 0:
                raise BufferError("Existing exports of data: object cannot be re-sized")
        if size < self._c_string_size:
            _bio_unshare(self)                   # resize_buffer: unshared first
            self._c_string_size = size
            del self._a_buf[size:]  # type: ignore[union-attr]
        return size

    def seek(*args: object, **kwds: object) -> int:  # noqa: N805
        n = _positional("seek", "BytesIO.seek", args, kwds, 1, 2)
        self: BytesIO = args[0]  # type: ignore[assignment]
        pos = _off(args[1])
        whence = _int(args[2]) if n > 1 else 0
        _bio_check_closed(self)
        if pos < 0 and whence == 0:
            raise ValueError("negative seek value " + str(pos))
        if whence == 1:
            if pos > _SSIZE_MAX - self._b_pos:
                raise OverflowError("new position too large")
            pos += self._b_pos
        elif whence == 2:
            if pos > _SSIZE_MAX - self._c_string_size:
                raise OverflowError("new position too large")
            pos += self._c_string_size
        elif whence != 0:
            raise ValueError("invalid whence (" + str(whence) + ", should be 0, 1 or 2)")
        if pos < 0:
            pos = 0
        self._b_pos = pos
        return pos

    def tell(*args: object, **kwds: object) -> int:  # noqa: N805
        _noargs("BytesIO.tell", args, kwds)
        self: BytesIO = args[0]  # type: ignore[assignment]
        _bio_check_closed(self)
        return self._b_pos

    def write(*args: object, **kwds: object) -> int:  # noqa: N805
        b = _one("BytesIO.write", args, kwds)
        self: BytesIO = args[0]  # type: ignore[assignment]
        data = _buffer(b)                        # write_bytes: the argument's buffer first, then closed and exports (RL-789's kin)
        _bio_check_closed(self)
        if self._d_exports > 0:
            raise BufferError("Existing exports of data: object cannot be re-sized")
        return _bio_write_bytes(self, data)

    def writelines(*args: object, **kwds: object) -> None:  # noqa: N805
        lines = _one("BytesIO.writelines", args, kwds)
        self: BytesIO = args[0]  # type: ignore[assignment]
        _bio_check_closed(self)
        failed: BaseException | None = None      # a line that is refused: the item goes, then the iterator (RL-829)
        for item in _tp_iter(lines):
            try:
                _bio_write_bytes(self, _buffer(item))
            except BaseException as e:
                failed = e
            del item                             # Py_DECREF(item) before the next tp_iternext (RL-782)
            if failed is not None:
                break
        if failed is not None:
            _raise_as_is(failed)

    def close(*args: object, **kwds: object) -> None:  # noqa: N805
        _noargs("BytesIO.close", args, kwds)
        self: BytesIO = args[0]  # type: ignore[assignment]
        if self._d_exports > 0:
            raise BufferError("Existing exports of data: object cannot be re-sized")
        self._a_buf = None
        self._e_shared = None

    def flush(*args: object, **kwds: object) -> None:  # noqa: N805
        _noargs("BytesIO.flush", args, kwds)
        _bio_check_closed(args[0])  # type: ignore[arg-type]

    def isatty(*args: object, **kwds: object) -> bool:  # noqa: N805
        _noargs("BytesIO.isatty", args, kwds)
        _bio_check_closed(args[0])  # type: ignore[arg-type]
        return False

    def readable(*args: object, **kwds: object) -> bool:  # noqa: N805
        _noargs("BytesIO.readable", args, kwds)
        _bio_check_closed(args[0])  # type: ignore[arg-type]
        return True

    def writable(*args: object, **kwds: object) -> bool:  # noqa: N805
        _noargs("BytesIO.writable", args, kwds)
        _bio_check_closed(args[0])  # type: ignore[arg-type]
        return True

    def seekable(*args: object, **kwds: object) -> bool:  # noqa: N805
        _noargs("BytesIO.seekable", args, kwds)
        _bio_check_closed(args[0])  # type: ignore[arg-type]
        return True

    def __getstate__(*args: object, **kwds: object) -> tuple[object, ...]:  # noqa: N805
        _noargs("BytesIO.__getstate__", args, kwds)
        self: BytesIO = args[0]  # type: ignore[assignment]
        value = BytesIO.getvalue(self)
        # bytesio_getstate: a copy of the dict the object has, None while it has none (an empty one is a dict: RL-548). The
        # C reads its field, so a deriving class's own `__dict__` is not asked
        return value, self._b_pos, (dict(_own_dict(self)) if _has_dict(self) else None)

    def __setstate__(*args: object, **kwds: object) -> None:  # noqa: N805
        state = _one("BytesIO.__setstate__", args, kwds)
        self: BytesIO = args[0]  # type: ignore[assignment]
        if not issubclass(type(state), tuple) or tuple.__len__(state) < 3:  # type: ignore[arg-type]
            raise TypeError(_tp_name(self, 200) + ".__setstate__ argument should be 3-tuple, got " + _tp_name(state, 200))
        if self._d_exports > 0:                  # CHECK_EXPORTS, before the state is written
            raise BufferError("Existing exports of data: object cannot be re-sized")
        # bytesio_setstate empties the stream (string_size and pos 0) and then writes the buffer in with the stream's own write:
        # a closed stream is its error, and so is what is no buffer, None among it, each after the emptying (RL-595, RL-596,
        # RL-1120). The state's bytes are copied in, never shared (getvalue gives a new object)
        self._c_string_size = 0
        self._b_pos = 0
        if self._a_buf is not None:              # a closed stream stays closed
            self._e_shared = None
            self._a_buf = bytearray()
        _bio_check_closed(self)
        if tuple.__getitem__(state, 0) is None:  # type: ignore[arg-type]
            raise TypeError("a bytes-like object is required, not 'NoneType'")
        _bio_write_bytes(self, _buffer(tuple.__getitem__(state, 0)))  # type: ignore[arg-type]
        position = tuple.__getitem__(state, 1)  # type: ignore[arg-type]
        if not issubclass(type(position), int):
            raise TypeError("second item of state must be an integer, not " + _tp_name(position, 200))
        pos = _ssize(position)
        if pos < 0:
            raise ValueError("position value cannot be negative")
        self._b_pos = pos
        d = tuple.__getitem__(state, 2)  # type: ignore[arg-type]
        if d is not None:
            if not issubclass(type(d), dict):
                raise TypeError("third item of state should be a dict, got a " + _tp_name(d, 200))
            if _has_dict(self):                  # bytesio_setstate: PyDict_Update into the dict it has (RL-547),
                dict.update(_own_dict(self), d)
            else:                                # or the given dict itself when it has none
                _own_dict(self, d)

    def __sizeof__(*args: object, **kwds: object) -> int:  # noqa: N805
        _noargs("BytesIO.__sizeof__", args, kwds)
        self: BytesIO = args[0]  # type: ignore[assignment]
        # bytesio_sizeof: the struct, and the buffer unless it is shared (what it shares is the bytes object's own); the
        # runtime's own sizes (spec section 2)
        return object.__sizeof__(self) + (bytearray.__sizeof__(self._a_buf) if self._a_buf is not None else 0)

    def __iter__(*args: object, **kwds: object) -> object:  # noqa: N805
        _noargs("BytesIO.__iter__", args, kwds)
        return args[0]

    def __next__(*args: object, **kwds: object) -> bytes:  # noqa: N805
        _noargs("BytesIO.__next__", args, kwds)
        self: BytesIO = args[0]  # type: ignore[assignment]
        _bio_check_closed(self)
        count = _bio_scan_eol(self, -1)
        if count == 0:
            raise StopIteration
        return _bio_read_bytes(self, count)

    @property
    def closed(self) -> bool:
        return self._a_buf is None


class _BytesIOBuffer:                            # bytesiobuf: the exporter behind BytesIO.getbuffer, no instances from Python
    __slots__ = ("_source",)
    __release__ = ("_source",)

    def __buffer__(self, *args: object) -> object:   # wrap_buffer, then bytesiobuf_getbuffer (the count is the runtime's check)
        """Return a buffer object that exposes the underlying memory of the object."""
        flags = _buffer_flags(args[0])
        if flags == 0x100 or flags == 0x200:     # PyBuffer_FillInfo's refusal, which bytesiobuf_getbuffer ignores
            _refuse("the buffer of BytesIO.getbuffer()'s object asked with PyBUF_READ or PyBUF_WRITE alone (CPython returns with an error set)")
        return memoryview._from_flags(self, flags)

    def __release_buffer__(self, *args: object) -> None:   # wrap_releasebuffer
        """Release the buffer object that exposes the underlying memory of the object."""
        view = args[0]
        if not _is_view(view):
            raise TypeError("expected a memoryview object")
        if view._obj_id != id(self):  # type: ignore[attr-defined]  # view->view.obj, which a released view keeps
            raise ValueError("memoryview's buffer is not this object")
        if view._hold is None:  # type: ignore[attr-defined]
            raise ValueError("memoryview's buffer has already been released")
        memoryview.release(view)  # type: ignore[arg-type]  # PyObject_CallMethodNoArgs(mview, "release")


def _buffer_flags(value: object) -> int:         # wrap_buffer: PyNumber_AsSsize_t(arg, PyExc_OverflowError), then a C int
    n = _number_index(value)
    if n > _SSIZE_MAX or n < -_SSIZE_MAX - 1:
        raise OverflowError("cannot fit 'int' into an index-sized integer")
    if n > 2147483647 or n < -2147483648:
        raise OverflowError("buffer flags out of range")
    return n


# ---- TextIOWrapper and IncrementalNewlineDecoder (textio.c), StringIO (stringio.c) ----

# C++ (runtime/src/io.cpp, D15)
TextIOWrapper, IncrementalNewlineDecoder = _io_call("textio")
StringIO = _io_call("stringio")


# ---- open, open_code, text_encoding (_iomodule.c) ----

def open(*args: object, **kwds: object) -> object:  # noqa: A001
    file, mode, buffering, encoding, errors, newline, closefd, opener = _unpack(
        "open", args, kwds, ("file", "mode", "buffering", "encoding", "errors", "newline", "closefd", "opener"), 1, 8)
    if mode is _ABSENT:
        mode = "r"
    elif not issubclass(type(mode), str):
        raise TypeError("open() argument 'mode' must be str, not " + _arg_type(mode))
    else:
        mode = _c_string(mode, "open() argument 'mode'")
    buffering = -1 if buffering is _ABSENT else _int(buffering)
    if encoding is _ABSENT or encoding is None:
        encoding = None
    else:
        encoding = _c_string(encoding, "open() argument 'encoding'")
    if errors is _ABSENT or errors is None:
        errors = None
    else:
        errors = _c_string(errors, "open() argument 'errors'")
    if newline is _ABSENT or newline is None:
        newline = None
    else:
        newline = _c_string(newline, "open() argument 'newline'")
    closefd = True if closefd is _ABSENT else (True if closefd else False)
    if opener is _ABSENT:
        opener = None
    # PyNumber_Check: the type's slots, or a complex; the object's __class__ is not asked (RL-651)
    is_number = _has_slot(file, "__index__") or _has_slot(file, "__int__") or _has_slot(file, "__float__") or issubclass(type(file), complex)
    path_or_fd = file if is_number else _fspath(file)
    if not is_number and not issubclass(type(path_or_fd), (str, bytes)):
        raise TypeError("invalid file: " + _repr_text(file))
    creating = reading = writing = appending = updating = text = binary = False
    shown: str = mode
    i = 0
    length = str.__len__(shown)
    while i < length:
        c = shown[i]
        if c == "x":
            creating = True
        elif c == "r":
            reading = True
        elif c == "w":
            writing = True
        elif c == "a":
            appending = True
        elif c == "+":
            updating = True
        elif c == "t":
            text = True
        elif c == "b":
            binary = True
        else:
            raise ValueError("invalid mode: '" + shown + "'")
        if str.find(shown, c, i + 1) >= 0:
            raise ValueError("invalid mode: '" + shown + "'")
        i += 1
    rawmode = ("x" if creating else "") + ("r" if reading else "") + ("w" if writing else "") + ("a" if appending else "") + ("+" if updating else "")
    if text and binary:
        raise ValueError("can't have text and binary mode at once")
    if (1 if creating else 0) + (1 if reading else 0) + (1 if writing else 0) + (1 if appending else 0) > 1:
        raise ValueError("must have exactly one of create/read/write/append mode")
    if binary and encoding is not None:
        raise ValueError("binary mode doesn't take an encoding argument")
    if binary and errors is not None:
        raise ValueError("binary mode doesn't take an errors argument")
    if binary and newline is not None:
        raise ValueError("binary mode doesn't take a newline argument")
    if binary and buffering == 1:
        _io_call("warn", "line buffering (buffering=1) isn't supported in binary mode, the default buffer size will be used", "RuntimeWarning")
    raw = FileIO(path_or_fd, rawmode, closefd, opener)
    result: object = raw
    try:
        isatty = False
        if buffering < 0:
            isatty = True if raw._isatty_open_only() else False
        if buffering == 1 or isatty:
            buffering = -1
            line_buffering = True
        else:
            line_buffering = False
        if buffering < 0:
            buffering = _int(raw._blksize)
            buffering = max(min(buffering, 8192 * 1024), DEFAULT_BUFFER_SIZE)
        if buffering < 0:
            raise ValueError("invalid buffering size")
        if buffering == 0:
            if not binary:
                raise ValueError("can't have unbuffered text I/O")
            return result
        if updating:
            buffer: object = BufferedRandom(raw, buffering)
        elif creating or writing or appending:
            buffer = BufferedWriter(raw, buffering)
        elif reading:
            buffer = BufferedReader(raw, buffering)
        else:
            raise ValueError("unknown mode: '" + shown + "'")
        result = buffer
        if binary:
            return result
        wrapper = TextIOWrapper(buffer, encoding, errors, newline, line_buffering)
        result = wrapper
        wrapper.mode = shown  # type: ignore[attr-defined]
        return result
    except BaseException as exc:
        try:
            result.close()  # type: ignore[attr-defined]
        except BaseException as e:  # noqa: BLE001
            _set_context(e, exc)                 # _PyErr_ChainExceptions1 (RL-472, RL-759)
            raise
        raise


def open_code(*args: object, **kwds: object) -> object:
    (path,) = _unpack("open_code", args, kwds, ("path",), 1, 1)
    if not issubclass(type(path), str):
        raise TypeError("open_code() argument 'path' must be str, not " + _arg_type(path))
    return open(path, "rb")


def text_encoding(*args: object, **kwds: object) -> object:
    if kwds:
        raise TypeError("_io.text_encoding() takes no keyword arguments")
    n = len(args)
    if n < 1:
        raise TypeError("text_encoding expected at least 1 argument, got 0")
    if n > 2:
        raise TypeError("text_encoding expected at most 2 arguments, got " + str(n))
    if n > 1:
        _int(args[1])
    if args[0] is None:
        return "utf-8"
    return args[0]


def _std_stream(fd: int, name: str, mode: str, encoding: str, errors: str, buffered: bool) -> object:
    """create_stdio (Python/pylifecycle.c): open(fd, mode, -1, closefd=False), the raw named, line buffering on a tty and for stderr,
    then a TextIOWrapper with the encoding and errors the configuration chose (PYTHONIOENCODING, else UTF-8 by D-15) and newline "\n",
    with its mode set. Without buffered streams (PYTHONUNBUFFERED) a stream that writes is over the raw file itself and writes
    through, and none is line buffered; standard input keeps its buffer, which the text layer's read1() needs."""
    buffering = 0 if not buffered and mode == "wb" else -1
    buf = open(fd, mode, buffering, None, None, None, False)
    raw = buf.raw if buffering else buf  # type: ignore[attr-defined]
    raw.name = name  # type: ignore[attr-defined]
    isatty = True if raw.isatty() else False
    line_buffering = buffered and (isatty or fd == 2)
    stream = TextIOWrapper(buf, encoding, errors, "\n", line_buffering, not buffered)
    stream.mode = mode[:1]  # type: ignore[attr-defined]
    return stream


_io_call("hooks", open, _std_stream)
# bytesio_dealloc, stringio_dealloc and bufferedrwpair_dealloc call no finaliser: an exact one of the three has none at its
# death, a subclass's and the collector's pass have the inherited one (RL-585, RL-598, RL-907)
_io_call("no_finalizer_at_death", BytesIO)
