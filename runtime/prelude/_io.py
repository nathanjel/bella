"""_io, in Python from Modules/_io (iobase.c, fileio.c, bufferedio.c, bytesio.c, stringio.c, textio.c, _iomodule.c); see itertools.py beside it.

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

    def _type_name(value: object) -> str:        # a stand-in for CPython's run of this file
        return type(value).__name__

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
_SSIZE_MIN = -(2**63)
_READ_MAX = 2**31 - 1                            # _PY_READ_MAX
_SMALLCHUNK = 8 * 1024
_LARGE_BUFFER_CUTOFF_SIZE = 65536

_EINTR = 4
_OSERROR_ERRNO = OSError.__dict__["errno"].__get__   # the struct's myerrno
_EAGAIN = 11
_EISDIR = 21
_ESPIPE = 29
_O_RDONLY, _O_WRONLY, _O_RDWR = 0, 1, 2
_O_CREAT, _O_EXCL, _O_TRUNC, _O_APPEND = 0o100, 0o200, 0o1000, 0o2000
_O_CLOEXEC = 0o2000000                           # Linux, x86-64 and aarch64
_S_IFMT, _S_IFDIR, _S_IFCHR = 0o170000, 0o040000, 0o020000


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
        raise TypeError("argument should be integer or None, not '" + _tp_name(value) + "'")
    return _ssize(value)


def _ssize(value: object) -> int:                # Py_ssize_t's converter: __index__, within the C type
    out = _number_index(value)
    if out > _SSIZE_MAX or out < -_SSIZE_MAX - 1:
        raise OverflowError("Python int too large to convert to C ssize_t")
    return out


def _format_k(value: object, message: str) -> int:
    """PyArg_ParseTuple's "K": the low 64 bits of an int or of what __index__ gives, with a warning for a value that has
    more (RL-741)."""
    if not issubclass(type(value), int) and not _has_slot(value, "__index__"):
        raise TypeError(message)                 # converterr, which the format's own message replaces
    out = _number_index(value)
    if not -(2**63) <= out < 2**64:
        _warn("integer value out of range", "DeprecationWarning")
    return out & 0xFFFFFFFFFFFFFFFF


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
            raise TypeError("'" + _tp_name(value) + "' object cannot be interpreted as an integer")
    out = int.__index__(value)  # type: ignore[arg-type]
    if out > _SSIZE_MAX or out < -_SSIZE_MAX - 1:
        raise OverflowError("Python int too large to convert to C long")
    return out


def _c_string(value: object, what: str) -> str:  # str(accept={str, NoneType}): a C string, or None
    """The argument as the C has it from here on: its characters. What is made of a C string later is a plain str, whatever
    class the argument was of (RL-698)."""
    if not issubclass(type(value), str):
        raise TypeError(what + " must be str or None, not " + _tp_name(value))
    str.encode(value, "utf-8")
    if str.__contains__(value, "\0"):
        raise ValueError("embedded null character")
    return _own_data(value)  # type: ignore[no-any-return]


def _cut_name(name: str, limit: int) -> str:
    """PyUnicode_FromFormat's "%.{limit}s" of a C string: the first `limit` bytes of its UTF-8, and of those the characters
    that are whole (RL-763)."""
    data = str.encode(name, "utf-8")
    return name if bytes.__len__(data) <= limit else bytes.decode(data[:limit], "utf-8", "ignore")


def _full_name(value: object) -> str:            # %T: the runtime's, which asks no attribute of the class (RL-754)
    return _type_fullname(value)  # type: ignore[no-any-return]


def _special(value: object, name: str) -> object:
    """The type's method, bound, as PyOS_FSPath and path_converter read it: None where the type has none, where it is None,
    and where binding it raised ("(NULL == func) || (func == Py_None)": the C sets its TypeError over whatever the lookup
    left, so the caller raises its own after this handler has ended, RL-648)."""
    try:
        found = _lookup_special(value, name)
    except BaseException:
        return None
    return found[0] if found else None


def _optional_attr(value: object, name: str) -> object:   # PyObject_GetOptionalAttr: _ABSENT when it has none
    try:
        return getattr(value, name)
    except AttributeError:
        return _ABSENT


def _fail(code: int, filename: object = _ABSENT) -> None:   # PyErr_SetFromErrnoWithFilenameObject
    if code == _EINTR:                           # "if (i == EINTR && PyErr_CheckSignals()) return NULL;" (Python/errors.c)
        _sys("check")
    if filename is _ABSENT:
        raise OSError(code, _sys("strerror", code))
    raise OSError(code, _sys("strerror", code), filename)


def _mode_text(mode: str) -> str:
    """PyErr_Format's "%.200s" of a mode: the characters themselves (no __getitem__ of a class of the program's, RL-868), as
    many whole ones as fit in 200 bytes of UTF-8 (unicode_fromformat_write_utf8 leaves out a character the limit cuts)."""
    data = str.encode(mode, "utf-8")
    if bytes.__len__(data) <= 200:
        return str.__str__(mode)
    return bytes.decode(data[:200], "utf-8", "ignore")


def _trap_eintr(exc: OSError) -> bool:
    """_PyIO_trap_eintr, for an OSError the caller caught: whether its errno, as PyLong_AsLongAndOverflow reads it, is EINTR.
    The errno is the field of the C struct, whatever a subclass shows under the name."""
    code = _OSERROR_ERRNO(exc)
    if code is None:
        return False
    try:
        return _number_index(code) == _EINTR
    except BaseException:
        return False


def _fspath(path: object) -> object:             # PyOS_FSPath
    if issubclass(type(path), (str, bytes)):
        return path
    func = _special(path, "__fspath__")
    if func is None:
        raise TypeError("expected str, bytes or os.PathLike object, not " + _tp_name(path))
    result = func()  # type: ignore[operator]
    if not issubclass(type(result), (str, bytes)):
        raise TypeError("expected " + _type_name(path) + ".__fspath__() to return str or bytes, not " + _type_name(result))
    return result


def _is_bytes_like(value: object) -> bool:
    if issubclass(type(value), (bytes, bytearray)):
        return True
    if _is_view(value):                          # a memoryview, whose simple buffer _buffer_bytes takes
        return True
    if _has_slot(value, "__buffer__"):
        _refuse("[P2+] the buffer protocol (__buffer__)")
    return False


def _write_octets(value: object, data: bytes) -> tuple[bytes | bytearray, int]:
    """Where a buffer _buffer took is: a bytearray's octets are its own, a view's are what it views from its first octet (a
    simple buffer: its items next to each other), anything else's are the bytes taken."""
    if issubclass(type(value), (bytes, bytearray)):
        return value, 0  # type: ignore[return-value]
    if _is_view(value):
        target = _view_target(value, False)      # its simple buffer, which _buffer has taken already
        if target is not None:
            return target[0], target[1]
    return data, 0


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
    raise TypeError(method + "() " + argument + " must be read-write bytes-like object, not " + _tp_name(value))


def _buffer(value: object) -> bytes:             # PyObject_GetBuffer, read-only: the bytes
    if not _is_bytes_like(value):
        raise TypeError("a bytes-like object is required, not '" + _tp_name(value) + "'")
    return _buffer_bytes(value)


# ---- _IOBase (iobase.c) ----

def _is_closed(self: object) -> bool:            # iobase_is_closed: the instance has __IOBase_closed
    return hasattr(self, "__IOBase_closed")


def _check_closed(self: object) -> None:         # iobase_check_closed: the `closed` attribute as the object answers it
    closed = _optional_attr(self, "closed")
    if closed is not _ABSENT and closed:
        raise ValueError("I/O operation on closed file.")


def _check_ability(self: object, method: str, message: str) -> bool:   # _PyIOBase_check_seekable and the others
    result = getattr(self, method)()
    if result is not True:                       # "res != Py_True": True itself, no other true value (RL-727)
        raise UnsupportedOperation(message)
    return True


def _unsupported(message: str) -> None:
    raise UnsupportedOperation(message)


def _interrupted(failed: OSError) -> None:
    """What follows "if (_PyIO_trap_eintr())", where the C has taken the error off before it reads the errno: returns for
    EINTR (the caller goes round again) and raises the error on as it was for anything else. Called after the handler has
    ended, so that an errno with an __index__ of its own sees no error of the stream's as the handled one (review A38,
    RL-871). The sites keep their success path as it was: the way out of a failure is the code after the handler."""
    if not _trap_eintr(failed):
        _raise_as_is(failed)


def _peek_or_read(self: object, peek: object, limit: int) -> bytes | None:
    """_io__IOBase_readline_impl's loop body: one chunk, by peek() when there is one. None when the call was interrupted:
    "if (_PyIO_trap_eintr()) continue;", the loop's next turn (RL-656)."""
    nreadahead = 1
    if peek is not _ABSENT:
        while True:                              # one turn: what follows a failure is after its handler (RL-871)
            try:
                readahead = peek(1)  # type: ignore[operator]
                break
            except OSError as e:
                failed = e
            _interrupted(failed)
            return None
        if not issubclass(type(readahead), bytes):
            raise OSError("peek() should have returned a bytes object, not '" + _tp_name(readahead) + "'")
        n = bytes.__len__(readahead)
        if n > 0:
            found = 0
            while found < n and (limit < 0 or found < limit):
                c = bytes.__getitem__(readahead, found)  # type: ignore[arg-type]
                found += 1
                if c == 10:
                    break
            nreadahead = found
    while True:                                  # one turn, as above
        try:
            b = self.read(nreadahead)  # type: ignore[attr-defined]
            break
        except OSError as e:
            failed = e
        _interrupted(failed)
        return None
    if not issubclass(type(b), bytes):
        raise OSError("read() should have returned a bytes object, not '" + _tp_name(b) + "'")
    return b  # type: ignore[no-any-return]


class _IOBase:
    __slots__ = ("__dict__", "__weakref__")

    def seek(*args: object, **kwds: object) -> object:  # noqa: N805
        offset, whence = _unpack("seek", args[1:], kwds, ("offset", "whence"), 1, 2, 2)
        _int(offset)
        if whence is not _ABSENT:
            _int(whence)
        _unsupported("seek")
        return None

    def tell(*args: object, **kwds: object) -> object:  # noqa: N805
        _noargs("_IOBase.tell", args, kwds)
        return args[0].seek(0, 1)  # type: ignore[attr-defined]

    def truncate(*args: object, **kwds: object) -> object:  # noqa: N805
        _unpack("truncate", args[1:], kwds, ("size",), 0, 1, 1)
        _unsupported("truncate")
        return None

    def flush(*args: object, **kwds: object) -> None:  # noqa: N805
        _noargs("_IOBase.flush", args, kwds)
        if _is_closed(args[0]):
            raise ValueError("I/O operation on closed file.")

    @property
    def closed(self) -> bool:
        return _is_closed(self)

    def _checkClosed(*args: object, **kwds: object) -> None:  # noqa: N802, N805
        _noargs("_IOBase._checkClosed", args, kwds)
        _check_closed(args[0])

    def _checkSeekable(*args: object, **kwds: object) -> bool:  # noqa: N802, N805
        _noargs("_IOBase._checkSeekable", args, kwds)
        return _check_ability(args[0], "seekable", "File or stream is not seekable.")   # the checked result, True (RL-738)

    def _checkReadable(*args: object, **kwds: object) -> bool:  # noqa: N802, N805
        _noargs("_IOBase._checkReadable", args, kwds)
        return _check_ability(args[0], "readable", "File or stream is not readable.")

    def _checkWritable(*args: object, **kwds: object) -> bool:  # noqa: N802, N805
        _noargs("_IOBase._checkWritable", args, kwds)
        return _check_ability(args[0], "writable", "File or stream is not writable.")

    def close(*args: object, **kwds: object) -> None:  # noqa: N805
        _noargs("_IOBase.close", args, kwds)
        self = args[0]
        if _is_closed(self):
            return
        # the flush's error is taken off the thread, the flag is stored, and the two errors are chained after
        # (_PyErr_ChainExceptions1): a setter of the program's runs with no handler open (RL-850)
        failed: BaseException | None = None
        try:
            self.flush()  # type: ignore[attr-defined]
        except BaseException as e:
            failed = e
        second: BaseException | None = None
        try:
            setattr(self, "__IOBase_closed", True)  # noqa: B010
        except BaseException as e:
            second = e
        if second is not None:
            if failed is not None:
                _set_context(second, failed)
            _raise_as_is(second)
        if failed is not None:
            _raise_as_is(failed)

    def __del__(self) -> None:                   # iobase_finalize
        cls = type(self)                         # bytesio_dealloc, stringio_dealloc and bufferedrwpair_dealloc call no finaliser:
        if (cls is BytesIO or cls is StringIO or cls is BufferedRWPair) and not _gc("finalizing"):   # an exact one of the three has
            return                               # none, a subclass of the program's has (RL-585, RL-598); `in` would ask a metaclass's
                                                 # __eq__ (RL-785). The collection's pass calls the inherited one (RL-907)
        try:
            closed = _optional_attr(self, "closed")
            closed = -1 if closed is _ABSENT else (1 if closed else 0)
        except BaseException:  # noqa: BLE001
            closed = -1
        if closed == 0:
            try:
                self._finalizing = True
            except BaseException:  # noqa: BLE001, S110
                pass
            failed: BaseException | None = None
            try:
                self.close()  # type: ignore[attr-defined]
            except BaseException as e:  # noqa: BLE001
                failed = e
            if failed is not None:               # PyErr_FormatUnraisable has taken the pending error: the repr and the hook run
                try:                             # with whatever was handled around the finaliser, not this error (RL-728)
                    message: str | None = "Exception ignored while finalizing file " + _repr_text(self)   # %R: the characters (RL-748)
                except BaseException:  # noqa: BLE001  # %R failed: PyErr_Clear, and the report is without its first line
                    message = None
                _io_call("unraisable", message, failed)

    def seekable(*args: object, **kwds: object) -> bool:  # noqa: N805
        _noargs("_IOBase.seekable", args, kwds)
        return False

    def readable(*args: object, **kwds: object) -> bool:  # noqa: N805
        _noargs("_IOBase.readable", args, kwds)
        return False

    def writable(*args: object, **kwds: object) -> bool:  # noqa: N805
        _noargs("_IOBase.writable", args, kwds)
        return False

    def __enter__(*args: object, **kwds: object) -> object:  # noqa: N805
        _noargs("_IOBase.__enter__", args, kwds)
        _check_closed(args[0])
        return args[0]

    def __exit__(*args: object, **kwds: object) -> object:  # noqa: N805
        if kwds:
            raise TypeError("_IOBase.__exit__() takes no keyword arguments")
        return args[0].close()  # type: ignore[attr-defined]

    def fileno(*args: object, **kwds: object) -> object:  # noqa: N805
        _noargs("_IOBase.fileno", args, kwds)
        _unsupported("fileno")
        return None

    def isatty(*args: object, **kwds: object) -> bool:  # noqa: N805
        _noargs("_IOBase.isatty", args, kwds)
        _check_closed(args[0])
        return False

    def readline(*args: object, **kwds: object) -> bytes:  # noqa: N805
        n = _positional("readline", "_IOBase.readline", args, kwds, 0, 1)
        self = args[0]
        limit = _ssize_or_none(args[1]) if n else -1
        peek = _optional_attr(self, "peek")      # read once, before the loop
        chunks: list[bytes] = []
        total = 0
        while limit < 0 or total < limit:
            b = _peek_or_read(self, peek, limit - total if limit >= 0 else -1)
            if b is None:                        # interrupted: the loop's next turn
                continue
            size = bytes.__len__(b)
            if size == 0:
                break
            chunks.append(b)
            total += size
            if bytes.__getitem__(b, size - 1) == 10:
                break
        return b"".join(chunks)

    def __iter__(*args: object, **kwds: object) -> object:  # noqa: N805
        _noargs("_IOBase.__iter__", args, kwds)
        _check_closed(args[0])
        return args[0]

    def __next__(*args: object, **kwds: object) -> object:  # noqa: N805
        _noargs("_IOBase.__next__", args, kwds)
        line = args[0].readline()  # type: ignore[attr-defined]
        if len(line) == 0:
            raise StopIteration
        return line

    def readlines(*args: object, **kwds: object) -> list[object]:  # noqa: N805
        n = _positional("readlines", "_IOBase.readlines", args, kwds, 0, 1)
        self = args[0]
        hint = _ssize_or_none(args[1]) if n else -1
        result: list[object] = []
        if hint <= 0:
            result.extend(self)  # type: ignore[arg-type]
            return result
        length = 0
        for line in self:  # type: ignore[attr-defined]
            result.append(line)
            length += len(line)
            if length > hint:
                break
        return result

    def writelines(*args: object, **kwds: object) -> None:  # noqa: N805
        lines = _one("_IOBase.writelines", args, kwds)
        self = args[0]
        _check_closed(self)
        failed: BaseException | None = None      # a write that fails: the line goes, then the iterator, the error pending (RL-829)
        for line in _tp_iter(lines):
            try:
                while True:                      # "do { res = write(line); } while (res == NULL && _PyIO_trap_eintr());" (RL-656)
                    try:
                        self.write(line)  # type: ignore[attr-defined]
                        break
                    except OSError as e:
                        interrupted = e
                    _interrupted(interrupted)    # after the handler (RL-871)
                    del interrupted
            except BaseException as e:
                failed = e
            del line                             # Py_DECREF(line) before the next tp_iternext (RL-782)
            if failed is not None:
                break
        if failed is not None:
            _raise_as_is(failed)


# ---- _RawIOBase ----

class _RawIOBase(_IOBase):
    __slots__ = ()

    def read(*args: object, **kwds: object) -> object:  # noqa: N805
        n = _positional("read", "_RawIOBase.read", args, kwds, 0, 1)
        self = args[0]
        size = _ssize(args[1]) if n else -1
        if size < 0:
            return self.readall()  # type: ignore[attr-defined]
        b = bytearray(size)
        got = self.readinto(b)  # type: ignore[attr-defined]
        if got is None:
            return None
        got = _ssize(got)
        if got < 0 or got > size:
            raise ValueError("readinto returned " + str(got) + " outside buffer size " + str(size))
        del b[got:]
        return bytes(b)

    def readall(*args: object, **kwds: object) -> object:  # noqa: N805
        _noargs("_RawIOBase.readall", args, kwds)
        self = args[0]
        chunks: list[bytes] = []
        while True:
            while True:
                try:
                    data = self.read(DEFAULT_BUFFER_SIZE)  # type: ignore[attr-defined]
                    break
                except OSError as e:
                    failed = e
                _interrupted(failed)             # "if (_PyIO_trap_eintr()) continue;": what was read so far is kept (RL-654),
                del failed                       # and the test is made after the handler (RL-871)
            if data is None:
                if not chunks:
                    return None
                break
            if not issubclass(type(data), bytes):
                raise TypeError("read() should return bytes")
            if bytes.__len__(data) == 0:
                break
            chunks.append(data)
        return b"".join(chunks)

    def readinto(*args: object, **kwds: object) -> object:  # noqa: N805
        if kwds:
            raise TypeError("_RawIOBase.readinto() takes no keyword arguments")
        raise NotImplementedError

    def write(*args: object, **kwds: object) -> object:  # noqa: N805
        if kwds:
            raise TypeError("_RawIOBase.write() takes no keyword arguments")
        raise NotImplementedError


# ---- _BufferedIOBase ----

def _readinto_generic(self: object, b: object, method: str, read: str) -> object:   # _bufferediobase_readinto_generic
    target, first, length = _rw_buffer(b, method)   # held while read() runs: the program cannot resize it or release it
    try:
        data = getattr(self, read)(length)
        if not issubclass(type(data), bytes):
            raise TypeError("read() should return bytes")
        n = bytes.__len__(data)
        if n > length:
            raise ValueError("read() returned too much data: " + str(length) + " bytes requested, " + str(n) + " returned")
        bytearray.__setitem__(target, slice(first, first + n), _own_data(data))  # type: ignore[arg-type]  # memcpy
    finally:
        _buffer_export(b, -1)                    # PyBuffer_Release: the clinic's exit
    return n


class _BufferedIOBase(_IOBase):
    __slots__ = ()

    def detach(*args: object, **kwds: object) -> object:  # noqa: N805
        _noargs("_BufferedIOBase.detach", args, kwds)
        _unsupported("detach")
        return None

    def read(*args: object, **kwds: object) -> object:  # noqa: N805
        _positional("read", "_BufferedIOBase.read", args, kwds, 0, 1)
        _unsupported("read")
        return None

    def read1(*args: object, **kwds: object) -> object:  # noqa: N805
        _positional("read1", "_BufferedIOBase.read1", args, kwds, 0, 1)
        _unsupported("read1")
        return None

    def write(*args: object, **kwds: object) -> object:  # noqa: N805
        _positional("write", "_BufferedIOBase.write", args, kwds, 1, 1)
        _unsupported("write")
        return None

    def readinto(*args: object, **kwds: object) -> object:  # noqa: N805
        b = _one("_BufferedIOBase.readinto", args, kwds)
        return _readinto_generic(args[0], b, "readinto", "read")

    def readinto1(*args: object, **kwds: object) -> object:  # noqa: N805
        b = _one("_BufferedIOBase.readinto1", args, kwds)
        return _readinto_generic(args[0], b, "readinto1", "read1")


# ---- _TextIOBase ----

class _TextIOBase(_IOBase):
    __slots__ = ()

    def detach(*args: object, **kwds: object) -> object:  # noqa: N805
        _noargs("_TextIOBase.detach", args, kwds)
        _unsupported("detach")
        return None

    def read(*args: object, **kwds: object) -> object:  # noqa: N805
        if _positional("read", "_TextIOBase.read", args, kwds, 0, 1):
            _int(args[1])                        # size: int = -1, converted before the refusal (RL-740)
        _unsupported("read")
        return None

    def readline(*args: object, **kwds: object) -> object:  # noqa: N805
        if _positional("readline", "_TextIOBase.readline", args, kwds, 0, 1):
            _int(args[1])
        _unsupported("readline")
        return None

    def write(*args: object, **kwds: object) -> object:  # noqa: N805
        _positional("write", "_TextIOBase.write", args, kwds, 1, 1)
        if not issubclass(type(args[1]), str):   # s: str, a C string: a str, in UTF-8, with no NUL
            raise TypeError("write() argument 1 must be str, not " + _tp_name(args[1]))
        text = _own_data(args[1])
        str.encode(text, "utf-8")
        if str.__contains__(text, "\0"):
            raise ValueError("embedded null character")
        _unsupported("write")
        return None

    @property
    def encoding(self) -> object:
        return None

    @property
    def newlines(self) -> object:
        return None

    @property
    def errors(self) -> object:
        return None


# ---- FileIO (fileio.c) ----

def _fileio_closed(self: object) -> None:
    raise ValueError("I/O operation on closed file")


def _fileio_mode_string(self: FileIO) -> str:     # mode_string
    if self._b_created:
        return "xb+" if self._c_readable else "xb"
    if self._e_appending:
        return "ab+" if self._c_readable else "ab"
    if self._c_readable:
        if self._d_writable:
            return "wb+" if self._f_truncate else "rb+"
        return "rb"
    return "wb"


def _fileio_lseek(self: FileIO, posobj: object, whence: int, suppress_pipe_error: bool) -> int:   # portable_lseek
    pos = 0 if posobj is None else _off(posobj)
    res = _sys("lseek", self._a_fd, pos, whence)
    if self._g_seekable < 0:
        self._g_seekable = 1 if res >= 0 else 0
    if res < 0:
        if suppress_pipe_error and -res == _ESPIPE:
            return 0
        _fail(-res)
    return res  # type: ignore[no-any-return]


def _fileio_new_buffersize(currentsize: int) -> int:   # new_buffersize
    addend = currentsize >> 3 if currentsize > _LARGE_BUFFER_CUTOFF_SIZE else 256 + currentsize
    if addend < _SMALLCHUNK:
        addend = _SMALLCHUNK
    return addend + currentsize


def _fileio_internal_close(self: FileIO) -> None:
    fd = self._a_fd
    if fd >= 0:
        self._a_fd = -1
        res = _sys("close", fd)
        if res < 0:
            _fail(-res)


def _fileio_dealloc_warn(self: FileIO, source: object) -> None:   # fileio_dealloc_warn
    """The ResourceWarning of a file that is finalized open: about `source`, the object the program dropped (the text or
    buffered file above this one, or this one). A warning the filters made an error is reported as unraisable, about this
    file; any other error is dropped, as the C drops it when it puts the exception it saved back."""
    if self._a_fd >= 0 and self._h_closefd:
        warned: BaseException | None = None
        try:                                     # PyErr_ResourceWarning(source, 1, "unclosed file %R", source)
            _io_call("resource_warning", "unclosed file " + _repr_text(source), source)
        except Warning as e:                     # "spurious errors can appear at shutdown"
            warned = e
        except BaseException:  # noqa: BLE001, S110
            pass
        if warned is not None:                   # reported once the handler has ended, as the C reports a pending error (RL-728)
            try:
                message: str | None = "Exception ignored while finalizing file " + _repr_text(self)
            except BaseException:  # noqa: BLE001  # %R failed: PyErr_Clear, and the report is without its first line
                message = None
            _io_call("unraisable", message, warned)


class FileIO(_RawIOBase):
    __slots__ = ("_a_fd", "_b_created", "_c_readable", "_d_writable", "_e_appending", "_f_truncate", "_g_seekable", "_h_closefd", "_i_finalizing", "_j_blksize", "_k_stat_atopen", "_l_in_repr")

    def __new__(cls, *args: object, **kwds: object) -> FileIO:   # fileio_new
        self: FileIO = _bella_new_instance(cls)
        self._a_fd = -1
        self._b_created = False
        self._c_readable = False
        self._d_writable = False
        self._e_appending = False
        self._f_truncate = False
        self._g_seekable = -1
        self._h_closefd = True
        self._i_finalizing = False
        self._j_blksize = 0
        self._k_stat_atopen = None
        self._l_in_repr = False
        return self

    def __init__(*args: object, **kwds: object) -> None:  # noqa: N805
        self: FileIO = args[0]  # type: ignore[assignment]
        nameobj, mode, closefd, opener = _unpack("FileIO", args[1:], kwds, ("file", "mode", "closefd", "opener"), 1, 4)
        if mode is _ABSENT:
            mode = "r"
        elif not issubclass(type(mode), str):
            raise TypeError("FileIO() argument 'mode' must be str, not " + _tp_name(mode))
        else:
            str.encode(mode, "utf-8")
            if str.__contains__(mode, "\0"):
                raise ValueError("embedded null character")
        closefd = True if closefd is _ABSENT else (True if closefd else False)
        if opener is _ABSENT:
            opener = None
        if self._a_fd >= 0:
            if self._h_closefd:
                _fileio_internal_close(self)
            else:
                self._a_fd = -1
        if type(nameobj) is bool:                # PyBool_Check: the object's type, which its __class__ does not answer for (RL-651)
            _io_call("warn", "bool is used as a file descriptor", "RuntimeWarning")   # PyErr_WarnEx(PyExc_RuntimeWarning, ..., 1)
        fd = -1
        is_fd = False
        try:                                     # "fd = PyLong_AsInt(nameobj)", and "PyErr_Clear()" of whatever that raised: then
            fd = _int(nameobj)                   # the name is a path, and what follows is raised with nothing pending
            is_fd = True
        except BaseException:
            fd = -1
        if is_fd and fd < 0:
            raise ValueError("negative file descriptor")
        name: bytes = b""
        if fd < 0:
            path = _fspath(nameobj)
            name = str.encode(path, "utf-8", "surrogateescape") if issubclass(type(path), str) else path  # type: ignore[arg-type,assignment]
            if bytes.__contains__(name, 0):      # PyUnicode_FSConverter reads the bytes: no __contains__ of a class of the program's (RL-868)
                raise ValueError("embedded null byte")
        rwa = False
        plus = False
        flags = 0
        # the access flags are zeroed where the object is made (fileio_new) and only set here, letter by letter: a second
        # __init__ adds to what the first left, and one whose mode is refused leaves it (review A37, RL-858)
        for c in str.__str__(mode):
            if c == "x":
                if rwa:
                    raise ValueError("Must have exactly one of create/read/write/append mode and at most one plus")
                rwa = True
                self._b_created = True
                self._d_writable = True
                flags |= _O_EXCL | _O_CREAT
            elif c == "r":
                if rwa:
                    raise ValueError("Must have exactly one of create/read/write/append mode and at most one plus")
                rwa = True
                self._c_readable = True
            elif c == "w":
                if rwa:
                    raise ValueError("Must have exactly one of create/read/write/append mode and at most one plus")
                rwa = True
                self._d_writable = True
                self._f_truncate = True
                flags |= _O_CREAT | _O_TRUNC
            elif c == "a":
                if rwa:
                    raise ValueError("Must have exactly one of create/read/write/append mode and at most one plus")
                rwa = True
                self._d_writable = True
                self._e_appending = True
                flags |= _O_APPEND | _O_CREAT
            elif c == "b":
                pass
            elif c == "+":
                if plus:
                    raise ValueError("Must have exactly one of create/read/write/append mode and at most one plus")
                self._c_readable = self._d_writable = True
                plus = True
            else:
                raise ValueError("invalid mode: " + _mode_text(mode))
        if not rwa:
            raise ValueError("Must have exactly one of create/read/write/append mode and at most one plus")
        if self._c_readable and self._d_writable:
            flags |= _O_RDWR
        elif self._c_readable:
            flags |= _O_RDONLY
        else:
            flags |= _O_WRONLY
        flags |= _O_CLOEXEC                      # what an opener is given has it too (review A38, RL-862)
        fd_is_own = False
        try:
            if fd >= 0:
                self._a_fd = fd
                self._h_closefd = closefd
            else:
                self._h_closefd = True
                if not closefd:
                    raise ValueError("Cannot use closefd=False with file name")
                if opener is None:
                    opened = _sys("open", name, flags, 0o666)
                    if opened < 0:
                        _fail(-opened, nameobj)
                    self._a_fd = opened
                    fd_is_own = True
                else:
                    fdobj = opener(nameobj, flags)  # type: ignore[operator]
                    if not issubclass(type(fdobj), int):
                        del fdobj                # "Py_DECREF(fdobj)" comes before the error is set
                        raise TypeError("expected integer from opener")
                    try:
                        self._a_fd = _int(fdobj)
                    finally:
                        del fdobj                # and right after the number is read: before the stat, the name's store and
                    if self._a_fd < 0:           # the close of a failure (review A38, RL-869)
                        raise ValueError("opener returned " + str(self._a_fd))
                    fd_is_own = True
                    # "_Py_set_inheritable(self->fd, 0, NULL)": whatever the opener did to the descriptor, a child does not
                    # get it. (A descriptor the runtime opened has O_CLOEXEC from the start, as CPython's has: RL-862)
                    code = _sys("inheritable", self._a_fd, False)
                    if code < 0:
                        _fail(-code)
            st = _sys("stat", self._a_fd, True)
            self._j_blksize = DEFAULT_BUFFER_SIZE
            if issubclass(type(st), int):
                if -st == 9:                     # EBADF
                    _fail(-st)
                self._k_stat_atopen = None
            else:
                if st[0] & _S_IFMT == _S_IFDIR:
                    _fail(_EISDIR, nameobj)
                self._k_stat_atopen = (st[0], st[6])
                if st[13] > 1:
                    self._j_blksize = st[13]
            self.name = nameobj
            if self._e_appending:
                _fileio_lseek(self, None, 2, True)
        except BaseException:
            if not fd_is_own:
                self._a_fd = -1
            if self._a_fd >= 0:
                try:
                    _fileio_internal_close(self)   # its own error carries the first as its context: _PyErr_ChainExceptions1
                finally:
                    self._k_stat_atopen = None
            self._k_stat_atopen = None
            raise

    def __getstate__(*args: object, **kwds: object) -> object:  # noqa: N805
        _noargs("FileIO.__getstate__", args, kwds)
        raise TypeError("cannot pickle '" + _type_name(args[0]) + "' instances")

    def _dealloc_warn(*args: object, **kwds: object) -> None:  # noqa: N805
        source = _one("FileIO._dealloc_warn", args, kwds)
        _fileio_dealloc_warn(args[0], source)  # type: ignore[arg-type]

    def fileno(*args: object, **kwds: object) -> int:  # noqa: N805
        _noargs("FileIO.fileno", args, kwds)
        self: FileIO = args[0]  # type: ignore[assignment]
        if self._a_fd < 0:
            _fileio_closed(self)
        return self._a_fd

    def readable(*args: object, **kwds: object) -> bool:  # noqa: N805
        _noargs("FileIO.readable", args, kwds)
        self: FileIO = args[0]  # type: ignore[assignment]
        if self._a_fd < 0:
            _fileio_closed(self)
        return self._c_readable

    def writable(*args: object, **kwds: object) -> bool:  # noqa: N805
        _noargs("FileIO.writable", args, kwds)
        self: FileIO = args[0]  # type: ignore[assignment]
        if self._a_fd < 0:
            _fileio_closed(self)
        return self._d_writable

    def seekable(*args: object, **kwds: object) -> bool:  # noqa: N805
        _noargs("FileIO.seekable", args, kwds)
        self: FileIO = args[0]  # type: ignore[assignment]
        if self._a_fd < 0:
            _fileio_closed(self)
        if self._g_seekable < 0:
            try:
                _fileio_lseek(self, None, 1, False)
            except OSError:
                pass
        return self._g_seekable == 1

    def readinto(*args: object, **kwds: object) -> object:  # noqa: N805
        b = _one("FileIO.readinto", args, kwds)
        self: FileIO = args[0]  # type: ignore[assignment]
        target, first, length = _rw_buffer(b, "readinto", "argument 1")   # the clinic's defining_class counts it
        try:
            if self._a_fd < 0:
                _fileio_closed(self)
            if not self._c_readable:
                raise UnsupportedOperation("File not open for reading")
            data = _sys("read", self._a_fd, length)
            if issubclass(type(data), int):
                if -data == _EAGAIN:
                    return None
                _fail(-data)
            n = bytes.__len__(data)
            bytearray.__setitem__(target, slice(first, first + n), data)
        finally:
            _buffer_export(b, -1)                # PyBuffer_Release: the clinic's exit
        return n

    def readall(*args: object, **kwds: object) -> object:  # noqa: N805
        _noargs("FileIO.readall", args, kwds)
        self: FileIO = args[0]  # type: ignore[assignment]
        if self._a_fd < 0:
            _fileio_closed(self)
        if not self._c_readable:
            raise UnsupportedOperation("File not open for reading")
        end = -1
        if self._k_stat_atopen is not None and self._k_stat_atopen[1] < _READ_MAX:
            end = self._k_stat_atopen[1]
        if end <= 0:
            bufsize = _SMALLCHUNK
        else:
            bufsize = _READ_MAX if end > _READ_MAX - 1 else end + 1
            if bufsize > _LARGE_BUFFER_CUTOFF_SIZE:
                pos = _sys("lseek", self._a_fd, 0, 1)
                if end >= pos >= 0 and (end - pos) < (_READ_MAX - 1):
                    bufsize = end - pos + 1
        chunks: list[bytes] = []
        bytes_read = 0
        while True:
            if bytes_read >= bufsize:
                bufsize = _fileio_new_buffersize(bytes_read)
                if bufsize > _SSIZE_MAX or bufsize <= 0:
                    raise OverflowError("unbounded read returned more bytes than a Python bytes object can hold")
            data = _sys("read", self._a_fd, bufsize - bytes_read)
            if issubclass(type(data), int):
                if -data == _EAGAIN:
                    if bytes_read > 0:
                        break
                    return None
                _fail(-data)
            if bytes.__len__(data) == 0:
                break
            chunks.append(data)
            bytes_read += bytes.__len__(data)
        return b"".join(chunks)

    def read(*args: object, **kwds: object) -> object:  # noqa: N805
        n = _positional("read", "FileIO.read", args, kwds, 0, 1)
        self: FileIO = args[0]  # type: ignore[assignment]
        size = _ssize_or_none(args[1]) if n else -1
        if self._a_fd < 0:
            _fileio_closed(self)
        if not self._c_readable:
            raise UnsupportedOperation("File not open for reading")
        if size < 0:
            return self.readall()
        if size > _READ_MAX:
            size = _READ_MAX
        data = _sys("read", self._a_fd, size)
        if issubclass(type(data), int):
            if -data == _EAGAIN:
                return None
            _fail(-data)
        return data

    def write(*args: object, **kwds: object) -> object:  # noqa: N805
        b = _one("FileIO.write", args, kwds)
        self: FileIO = args[0]  # type: ignore[assignment]
        data = _buffer(b)
        if self._a_fd < 0:
            _fileio_closed(self)
        if not self._d_writable:
            raise UnsupportedOperation("File not open for writing")
        n = _sys("write", self._a_fd, data)
        if n < 0:
            if -n == _EAGAIN:
                return None
            _fail(-n)
        return n

    def seek(*args: object, **kwds: object) -> int:  # noqa: N805
        n = _positional("seek", "FileIO.seek", args, kwds, 1, 2)
        self: FileIO = args[0]  # type: ignore[assignment]
        whence = _int(args[2]) if n > 1 else 0
        if self._a_fd < 0:
            _fileio_closed(self)
        return _fileio_lseek(self, args[1], whence, False)

    def tell(*args: object, **kwds: object) -> int:  # noqa: N805
        _noargs("FileIO.tell", args, kwds)
        self: FileIO = args[0]  # type: ignore[assignment]
        if self._a_fd < 0:
            _fileio_closed(self)
        return _fileio_lseek(self, None, 1, False)

    def truncate(*args: object, **kwds: object) -> object:  # noqa: N805
        n = _positional("truncate", "FileIO.truncate", args, kwds, 0, 1)
        self: FileIO = args[0]  # type: ignore[assignment]
        posobj = args[1] if n else None
        if self._a_fd < 0:
            _fileio_closed(self)
        if not self._d_writable:
            raise UnsupportedOperation("File not open for writing")
        if posobj is None:
            posobj = _fileio_lseek(self, None, 1, False)
        pos = _off(posobj)
        res = _sys("ftruncate", self._a_fd, pos)
        if res < 0:
            _fail(-res)
        self._k_stat_atopen = None
        return posobj

    def close(*args: object, **kwds: object) -> None:  # noqa: N805
        _noargs("FileIO.close", args, kwds)
        self: FileIO = args[0]  # type: ignore[assignment]
        # _io_FileIO_close_impl: the base's error is taken off the thread (PyErr_GetRaisedException) before the warning is
        # formatted and the descriptor closed, and chained after: the source's __repr__ runs with no handler open (RL-854)
        failed: BaseException | None = None
        try:
            _RawIOBase.close(self)
        except BaseException as e:
            failed = e
        if not self._h_closefd:
            self._a_fd = -1
            if failed is not None:
                _raise_as_is(failed)
            return
        if self._i_finalizing:                   # the C function itself, not what a subclass calls _dealloc_warn
            _fileio_dealloc_warn(self, self)
        second: BaseException | None = None
        try:
            _fileio_internal_close(self)
        except BaseException as e:
            second = e
        if second is not None:
            if failed is not None:               # its own error carries the first as its context: _PyErr_ChainExceptions1
                _set_context(second, failed)
            _raise_as_is(second)
        if failed is not None:
            _raise_as_is(failed)

    def isatty(*args: object, **kwds: object) -> bool:  # noqa: N805
        _noargs("FileIO.isatty", args, kwds)
        self: FileIO = args[0]  # type: ignore[assignment]
        if self._a_fd < 0:
            _fileio_closed(self)
        return _sys("isatty", self._a_fd) != 0

    def _isatty_open_only(*args: object, **kwds: object) -> bool:  # noqa: N805
        _noargs("FileIO._isatty_open_only", args, kwds)
        self: FileIO = args[0]  # type: ignore[assignment]
        if self._k_stat_atopen is not None and self._k_stat_atopen[0] & _S_IFMT != _S_IFCHR:
            return False
        return self.isatty()

    def __repr__(self) -> str:
        type_name = _cut_name(_tp_name(self), 100)
        if self._a_fd < 0:
            return "<" + type_name + " [closed]>"
        nameobj = _optional_attr(self, "name")
        if nameobj is _ABSENT:
            return "<" + type_name + " fd=" + str(self._a_fd) + " mode='" + _fileio_mode_string(self) + "' closefd=" + ("True" if self._h_closefd else "False") + ">"
        if self._l_in_repr:
            raise RuntimeError("reentrant call inside " + type_name + ".__repr__")
        self._l_in_repr = True
        try:
            shown = _repr_text(nameobj)
        finally:
            self._l_in_repr = False
        return "<" + type_name + " name=" + shown + " mode='" + _fileio_mode_string(self) + "' closefd=" + ("True" if self._h_closefd else "False") + ">"

    @property
    def closed(self) -> bool:
        return self._a_fd < 0

    @property
    def closefd(self) -> bool:
        return self._h_closefd

    @property
    def mode(self) -> str:
        return _fileio_mode_string(self)

    @property
    def _blksize(self) -> int:
        return self._j_blksize

    @property
    def _finalizing(self) -> bool:
        return self._i_finalizing

    @_finalizing.setter
    def _finalizing(self, value: object) -> None:                # a Py_T_BOOL member: True and False alone, never deleted
        if value is not True and value is not False:
            raise TypeError("attribute value type must be bool")
        self._i_finalizing = value

    @_finalizing.deleter
    def _finalizing(self) -> None:
        raise TypeError("can't delete numeric/char attribute")


# ---- BufferedReader, BufferedWriter, BufferedRandom (bufferedio.c): one state, as the C's `buffered` struct ----

_BUFFERED_SLOTS = ("_a_raw", "_b_ok", "_c_detached", "_d_readable", "_e_writable", "_f_buffer", "_g_buffer_size", "_h_pos", "_i_raw_pos", "_j_read_end",
                   "_k_write_pos", "_l_write_end", "_m_abs_pos", "_n_buffer_mask", "_o_in_repr", "_p_owner", "_finalizing")


class _Buffered:                                 # the shape of the three classes' state, for the functions below; never a base
    _a_raw: object
    _b_ok: bool
    _c_detached: bool
    _d_readable: bool
    _e_writable: bool
    _f_buffer: bytearray
    _g_buffer_size: int
    _h_pos: int
    _i_raw_pos: int
    _j_read_end: int
    _k_write_pos: int
    _l_write_end: int
    _m_abs_pos: int
    _n_buffer_mask: int
    _o_in_repr: bool
    _p_owner: bool                               # the lock's `owner`: a method of the object is under way (ENTER_BUFFERED)
    _finalizing: bool


def _bf_alloc(self: _Buffered) -> None:
    """The struct as tp_alloc leaves it: `ok` false until __init__ has run. The three types take object's allocator and
    have no __new__ of their own; the runtime calls this for each object it allocates (`__alloc__`, allocated_state)."""
    self._a_raw = None
    self._b_ok = False
    self._c_detached = False
    self._d_readable = self._e_writable = False
    self._f_buffer = bytearray()
    self._g_buffer_size = 0
    self._h_pos = self._i_raw_pos = 0
    self._j_read_end = self._l_write_end = -1
    self._k_write_pos = 0
    self._m_abs_pos = -1
    self._n_buffer_mask = 0
    self._o_in_repr = False
    self._p_owner = False
    self._finalizing = False


def _bf_enter(self: _Buffered) -> None:          # ENTER_BUFFERED; LEAVE_BUFFERED is `self._p_owner = False` in a finally
    if self._p_owner:                            # _enter_buffered_busy: one thread, so a lock that is held is held by this one, which
        raise RuntimeError("reentrant call inside " + _repr_text(self))   # came back in: a signal's handler, a raw stream's method
    self._p_owner = True


def _bf_check_initialized(self: _Buffered) -> None:   # CHECK_INITIALIZED
    if not self._b_ok:
        if self._c_detached:
            raise ValueError("raw stream has been detached")
        raise ValueError("I/O operation on uninitialized object")


def _bf_valid_read(self: _Buffered) -> bool:
    return self._d_readable and self._j_read_end != -1


def _bf_valid_write(self: _Buffered) -> bool:
    return self._e_writable and self._l_write_end != -1


def _bf_readahead(self: _Buffered) -> int:       # READAHEAD
    return self._j_read_end - self._h_pos if self._d_readable and _bf_valid_read(self) else 0


def _bf_raw_offset(self: _Buffered) -> int:      # RAW_OFFSET
    return self._i_raw_pos - self._h_pos if (_bf_valid_read(self) or _bf_valid_write(self)) and self._i_raw_pos >= 0 else 0


def _bf_adjust_position(self: _Buffered, new_pos: int) -> None:   # ADJUST_POSITION
    self._h_pos = new_pos
    if _bf_valid_read(self) and self._j_read_end < self._h_pos:
        self._j_read_end = self._h_pos


def _bf_minus_last_block(self: _Buffered, size: int) -> int:   # MINUS_LAST_BLOCK
    if self._n_buffer_mask:
        return size & ~self._n_buffer_mask
    return self._g_buffer_size * (size // self._g_buffer_size)


def _bf_closed(self: _Buffered) -> bool:         # IS_CLOSED: no buffer any more, else the raw's `closed`
    _bf_check_initialized(self)
    if len(self._f_buffer) == 0:                 # close() freed it, also a close whose raw close failed: closed for every later write, flush and close (gh-138720; RL-522)
        return True
    return True if getattr(self._a_raw, "closed") else False  # noqa: B009


def _bf_check_closed(self: _Buffered, message: str) -> None:   # CHECK_CLOSED
    if _bf_closed(self) and _bf_readahead(self) == 0:
        raise ValueError(message)


def _bf_raw_tell(self: _Buffered) -> int:        # _buffered_raw_tell
    res = self._a_raw.tell()  # type: ignore[attr-defined]
    n = _off_t(res)
    if n < 0:
        raise OSError("Raw stream returned invalid position " + str(n))
    self._m_abs_pos = n
    return n


def _off_t(res: object) -> int:                  # PyNumber_AsOff_t(res, ValueError)
    if not issubclass(type(res), int) and not _has_slot(res, "__index__"):
        raise TypeError("'" + _tp_name(res) + "' object cannot be interpreted as an integer")
    n = _number_index(res)
    if n > _SSIZE_MAX or n < -_SSIZE_MAX - 1:
        raise ValueError("cannot fit 'int' into an offset-sized integer")
    return n


def _bf_raw_seek(self: _Buffered, target: int, whence: int) -> int:   # _buffered_raw_seek
    res = self._a_raw.seek(target, whence)  # type: ignore[attr-defined]
    n = _off_t(res)
    if n < 0:
        raise OSError("Raw stream returned invalid position " + str(n))
    self._m_abs_pos = n
    return n


def _bf_raw_tell_or_cached(self: _Buffered) -> int:   # RAW_TELL
    return self._m_abs_pos if self._m_abs_pos != -1 else _bf_raw_tell(self)


def _bf_init(self: _Buffered) -> None:           # _buffered_init
    if self._g_buffer_size <= 0:
        raise ValueError("buffer size must be strictly positive")
    self._f_buffer = bytearray(self._g_buffer_size)
    n = self._g_buffer_size - 1
    while n & 1:
        n >>= 1
    self._n_buffer_mask = self._g_buffer_size - 1 if n == 0 else 0
    try:
        _bf_raw_tell(self)
    except BaseException:  # noqa: BLE001, S110
        pass


def _bf_reset_read(self: _Buffered) -> None:
    self._j_read_end = -1


def _bf_reset_write(self: _Buffered) -> None:
    self._k_write_pos = 0
    self._l_write_end = -1


def _bf_raw_read(self: _Buffered, at: int, length: int, into: bytearray | None = None, base: int = 0, result: bool = False) -> int:
    """_bufferedreader_raw_read: raw.readinto() over `length` bytes at `at` of the buffer (or of `into`, from its octet `base`);
    -2 when it had nothing (None). The raw stream is handed a writable memoryview of those octets themselves, whose `obj` is
    None (PyBuffer_FillInfo with no object, PyMemoryView_FromBuffer); the stream only lets it go after the call, so a view the
    raw stream keeps stays usable and goes on aliasing the buffer (RL-991, RL-993). `result`: `into` is what read() or read1()
    returns the octets of, which CPython reads into the bytes it returns (or a PyBytesWriter's memory), and a kept view would
    alias that; here a bytearray is copied out, so a raw stream that keeps that view stops by name."""
    view = _view_of_memory(self._f_buffer if into is None else into, base + at, length, False)
    held = _holders(view)
    while True:                                  # "We then retry reading, ignoring the signal if no handler has raised" (RL-656)
        try:
            res = self._a_raw.readinto(view)  # type: ignore[attr-defined]
            break
        except OSError as e:
            failed = e
        _interrupted(failed)                     # after the handler (RL-871)
        del failed
    if result and _holders(view) > held + (res is view):   # a readinto() that returned the view holds it in `res` alone
        _refuse("a raw stream that keeps the memoryview a buffered read() or read1() handed its readinto() (CPython's view is of the "
                "memory of the bytes it returns)")
    del view                                     # Py_DECREF(memobj)
    if res is None:
        return -2
    try:
        n = _off_t(res)
    except BaseException as e:
        raise OSError("raw readinto() failed") from e
    if n < 0 or n > length:
        raise OSError("raw readinto() returned invalid length " + str(n) + " (should have been between 0 and " + str(length) + ")")
    if n > 0 and self._m_abs_pos != -1:
        self._m_abs_pos += n
    return n


def _bf_fill_buffer(self: _Buffered) -> int:     # _bufferedreader_fill_buffer
    start = self._j_read_end if _bf_valid_read(self) else 0
    n = _bf_raw_read(self, start, self._g_buffer_size - start)
    if n <= 0:
        return n
    self._j_read_end = start + n
    self._i_raw_pos = start + n
    return n


_blocked_errno = 0                               # the C's errno where a raw write would have blocked: what _set_BlockingIOError reads


def _bf_raw_write(self: _Buffered, octets: bytes | bytearray, start: int, length: int) -> int:
    """_bufferedwriter_raw_write; -2 when the raw would block (None). The raw stream is handed a read-only memoryview of the
    octets themselves (the buffer's, or those write() was given), whose `obj` is None (PyMemoryView_FromMemory, PyBUF_READ);
    a view the raw stream keeps stays usable and goes on aliasing them (RL-991, RL-993)."""
    global _blocked_errno
    view = _view_of_memory(octets, start, length, True)
    while True:                                  # "We then retry writing, ignoring the signal if no handler has raised" (RL-656)
        try:
            _io_call("errno", 0)                 # "errno = 0;" before the call, and "errnum = errno;" after it: EAGAIN after a
            res = self._a_raw.write(view)  # type: ignore[attr-defined]   # FileIO's write, 0 after a write written in Python (RL-751)
            errnum = _io_call("errno")
            break
        except OSError as e:
            failed = e
        _interrupted(failed)                     # after the handler (RL-871)
        del failed
    del view                                     # Py_DECREF(memobj)
    if res is None:
        _blocked_errno = errnum                  # "errno = errnum;"
        return -2
    n = -1                                       # "n = PyNumber_AsSsize_t(res, PyExc_ValueError); if (n < 0 || n > len)": a result that
    try:                                         # is no number is -1 with its error, and the OSError is set over that error: raised
        n = _off_t(res)                          # outside the handler, so that no __context__ of it shows (RL-655's sweep)
    except BaseException:
        n = -1
    if n < 0 or n > length:
        raise OSError("raw write() returned invalid length " + str(n) + " (should have been between 0 and " + str(length) + ")")
    if n > 0 and self._m_abs_pos != -1:
        self._m_abs_pos += n
    return n


def _bf_flush_unlocked(self: _Buffered) -> None:   # _bufferedwriter_flush_unlocked
    if not _bf_valid_write(self) or self._k_write_pos == self._l_write_end:
        _bf_reset_write(self)
        return
    rewind = _bf_raw_offset(self) + (self._h_pos - self._k_write_pos)
    if rewind != 0:
        _bf_raw_seek(self, -rewind, 1)
        self._i_raw_pos -= rewind
    while self._k_write_pos < self._l_write_end:
        n = _bf_raw_write(self, self._f_buffer, self._k_write_pos, self._l_write_end - self._k_write_pos)
        if n == -2:
            raise BlockingIOError(_blocked_errno, "write could not complete without blocking", 0)
        self._k_write_pos += n
        self._i_raw_pos = self._k_write_pos
        _sys("check")                            # "Partial writes can return successfully when interrupted by a signal (see write(2)).
    _bf_reset_write(self)                        # We must run signal handlers before blocking another time, possibly indefinitely."


def _bf_flush_and_rewind(self: _Buffered) -> None:   # buffered_flush_and_rewind_unlocked
    _bf_flush_unlocked(self)
    if self._d_readable:
        n = _bf_raw_offset(self)
        try:
            _bf_raw_seek(self, -n, 1)
        finally:
            _bf_reset_read(self)


def _bf_read_all(self: _Buffered) -> object:     # _bufferedreader_read_all
    current_size = _bf_readahead(self)
    data = b""
    if current_size:
        data = bytes(self._f_buffer[self._h_pos:self._h_pos + current_size])
        self._h_pos += current_size
    if self._e_writable:
        _bf_flush_and_rewind(self)
    _bf_reset_read(self)
    readall = _optional_attr(self._a_raw, "readall")
    if readall is not _ABSENT:
        tmp = readall()  # type: ignore[operator]
        if tmp is not None and not issubclass(type(tmp), bytes):
            raise TypeError("readall() should return bytes")
        if current_size == 0:
            return tmp
        return data if tmp is None else data + tmp  # type: ignore[operator]
    chunks: list[bytes] = []
    while True:
        if data:
            chunks.append(data)
        got = self._a_raw.read()  # type: ignore[attr-defined]
        if got is not None and not issubclass(type(got), bytes):
            raise TypeError("read() should return bytes")
        if got is None or bytes.__len__(got) == 0:
            return got if current_size == 0 else b"".join(chunks)
        current_size += bytes.__len__(got)
        if self._m_abs_pos != -1:
            self._m_abs_pos += bytes.__len__(got)
        data = got


def _bf_read_fast(self: _Buffered, n: int) -> object:   # _bufferedreader_read_fast: None when the buffer has less
    current_size = _bf_readahead(self)
    if n <= current_size:
        res = bytes(self._f_buffer[self._h_pos:self._h_pos + n])
        self._h_pos += n
        return res
    return None


def _bf_read_generic(self: _Buffered, n: int) -> object:   # _bufferedreader_read_generic
    current_size = _bf_readahead(self)
    if n <= current_size:
        return _bf_read_fast(self, n)
    out = bytearray(n)
    remaining = n
    written = 0
    if current_size > 0:
        out[0:current_size] = self._f_buffer[self._h_pos:self._h_pos + current_size]
        remaining -= current_size
        written += current_size
        self._h_pos += current_size
    if self._e_writable:
        _bf_flush_and_rewind(self)
    _bf_reset_read(self)
    while remaining > 0:
        r = _bf_minus_last_block(self, remaining)
        if r == 0:
            break
        r = _bf_raw_read(self, written, r, out, 0, True)
        if r == 0 or r == -2:
            if r == 0 or written > 0:
                return bytes(out[:written])
            return None
        remaining -= r
        written += r
    self._h_pos = 0
    self._i_raw_pos = 0
    self._j_read_end = 0
    while remaining > 0 and self._j_read_end < self._g_buffer_size:
        r = _bf_fill_buffer(self)
        if r == 0 or r == -2:
            if r == 0 or written > 0:
                return bytes(out[:written])
            return None
        if remaining > r:
            out[written:written + r] = self._f_buffer[self._h_pos:self._h_pos + r]
            written += r
            self._h_pos += r
            remaining -= r
        elif remaining > 0:
            out[written:written + remaining] = self._f_buffer[self._h_pos:self._h_pos + remaining]
            written += remaining
            self._h_pos += remaining
            remaining = 0
        if remaining == 0:
            break
    return bytes(out)


def _bf_peek_unlocked(self: _Buffered) -> bytes:   # _bufferedreader_peek_unlocked
    have = _bf_readahead(self)
    if have > 0:
        return bytes(self._f_buffer[self._h_pos:self._h_pos + have])
    _bf_reset_read(self)
    r = _bf_fill_buffer(self)
    if r == -2:
        r = 0
    self._h_pos = 0
    return bytes(self._f_buffer[0:r])


def _bf_readline(self: _Buffered, limit: int) -> bytes:   # _buffered_readline
    _bf_check_closed(self, "readline of closed file")
    n = _bf_readahead(self)
    if limit >= 0 and n > limit:
        n = limit
    start = self._h_pos
    found = self._f_buffer.find(b"\n", start, start + n)
    if found >= 0:
        self._h_pos = found + 1
        return bytes(self._f_buffer[start:found + 1])
    if n == limit:
        self._h_pos += n
        return bytes(self._f_buffer[start:start + n])
    _bf_enter(self)                              # the buffer was looked at unlocked; the raw stream is read locked
    try:
        chunks: list[bytes] = []
        if n > 0:
            chunks.append(bytes(self._f_buffer[start:start + n]))
            self._h_pos += n
            if limit >= 0:
                limit -= n
        if self._e_writable:
            _bf_flush_and_rewind(self)
        while True:
            _bf_reset_read(self)
            n = _bf_fill_buffer(self)
            if n <= 0:
                break
            if limit >= 0 and n > limit:
                n = limit
            found = self._f_buffer.find(b"\n", 0, n)
            if found >= 0:
                chunks.append(bytes(self._f_buffer[0:found + 1]))
                self._h_pos = found + 1
                break
            chunks.append(bytes(self._f_buffer[0:n]))
            if n == limit:
                self._h_pos = n
                break
            if limit >= 0:
                limit -= n
    finally:
        self._p_owner = False
    return b"".join(chunks)


def _bf_write(self: _Buffered, data: bytes, octets: bytes | bytearray, first: int) -> int:
    """_io_BufferedWriter_write_impl: `data` the octets of write()'s argument, which are `octets` from its octet `first`."""
    if _bf_closed(self):
        raise ValueError("write to closed file")
    if not _bf_valid_read(self) and not _bf_valid_write(self):
        self._h_pos = 0
        self._i_raw_pos = 0
    length = bytes.__len__(data)
    avail = self._g_buffer_size - self._h_pos
    if length <= avail and length < self._g_buffer_size:
        self._f_buffer[self._h_pos:self._h_pos + length] = data
        if not _bf_valid_write(self) or self._k_write_pos > self._h_pos:
            self._k_write_pos = self._h_pos
        _bf_adjust_position(self, self._h_pos + length)
        if self._h_pos > self._l_write_end:
            self._l_write_end = self._h_pos
        return length
    blocked = False
    try:
        _bf_flush_unlocked(self)
    except BlockingIOError:
        blocked = True                           # PyErr_Clear: what follows is not done while handling it
    if blocked:
        if self._d_readable:
            _bf_reset_read(self)
        kept = self._l_write_end - self._k_write_pos
        self._f_buffer[0:kept] = self._f_buffer[self._k_write_pos:self._l_write_end]
        self._l_write_end -= self._k_write_pos
        self._i_raw_pos -= self._k_write_pos
        self._h_pos -= self._k_write_pos
        self._k_write_pos = 0
        avail = self._g_buffer_size - self._l_write_end
        if length <= avail:
            self._f_buffer[self._l_write_end:self._l_write_end + length] = data
            self._l_write_end += length
            self._h_pos += length
            return length
        self._f_buffer[self._l_write_end:self._l_write_end + avail] = data[:avail]
        self._l_write_end += avail
        self._h_pos += avail
        raise BlockingIOError(_blocked_errno, "write could not complete without blocking", avail)
    offset = _bf_raw_offset(self)
    if offset != 0:
        _bf_raw_seek(self, -offset, 1)
        self._i_raw_pos -= offset
    remaining = length
    written = 0
    while remaining >= self._g_buffer_size:
        n = _bf_raw_write(self, octets, first + written, length - written)   # the argument's own octets
        if n == -2:
            if remaining > self._g_buffer_size:
                self._f_buffer[0:self._g_buffer_size] = data[written:written + self._g_buffer_size]
                self._i_raw_pos = 0
                _bf_adjust_position(self, self._g_buffer_size)
                self._l_write_end = self._g_buffer_size
                written += self._g_buffer_size
                raise BlockingIOError(_blocked_errno, "write could not complete without blocking", written)
            break
        written += n
        remaining -= n
        _sys("check")                            # the same, after each raw write of a large write
    if self._d_readable:
        _bf_reset_read(self)
    if remaining > 0:
        self._f_buffer[0:remaining] = data[written:written + remaining]
        written += remaining
    self._k_write_pos = 0
    self._l_write_end = remaining
    _bf_adjust_position(self, remaining)
    self._i_raw_pos = 0
    return written


def _bf_readinto_generic(self: _Buffered, b: object, readinto1: bool, shown: str) -> object:   # _buffered_readinto_generic
    _bf_check_initialized(self)
    target, first, length = _rw_buffer(b, shown)
    try:
        return _bf_readinto_held(self, target, first, length, readinto1)
    finally:
        _buffer_export(b, -1)                    # PyBuffer_Release: the clinic's exit


def _bf_readinto_held(self: _Buffered, target: bytearray, first: int, length: int, readinto1: bool) -> object:
    _bf_check_closed(self, "readinto of closed file")
    written = 0
    n = _bf_readahead(self)
    if n > 0:
        if n >= length:
            bytearray.__setitem__(target, slice(first, first + length), self._f_buffer[self._h_pos:self._h_pos + length])
            self._h_pos += length
            return length
        bytearray.__setitem__(target, slice(first, first + n), self._f_buffer[self._h_pos:self._h_pos + n])
        self._h_pos += n
        written = n
    _bf_enter(self)
    try:
        if self._e_writable:
            _bf_flush_and_rewind(self)
        _bf_reset_read(self)
        self._h_pos = 0
        remaining = length - written
        while remaining > 0:
            if remaining > self._g_buffer_size:
                n = _bf_raw_read(self, written, remaining, target, first)
            elif not (readinto1 and written):
                n = _bf_fill_buffer(self)
                if n > 0:
                    if n > remaining:
                        n = remaining
                    bytearray.__setitem__(target, slice(first + written, first + written + n), self._f_buffer[self._h_pos:self._h_pos + n])
                    self._h_pos += n
                    written += n
                    remaining -= n
                    continue
            else:
                n = 0
            if n == 0 or (n == -2 and written > 0):
                break
            if n < 0:
                return None
            if readinto1:
                written += n
                break
            written += n
            remaining -= n
    finally:
        self._p_owner = False
    return written


def _bf_repr(self: _Buffered) -> str:            # buffered_repr
    type_name = _tp_name(self)
    try:
        nameobj = getattr(self, "name")  # noqa: B009
    except ValueError:
        nameobj = _ABSENT
    except AttributeError:
        nameobj = _ABSENT
    if nameobj is _ABSENT:
        return "<" + type_name + ">"
    if self._o_in_repr:
        raise RuntimeError("reentrant call inside " + type_name + ".__repr__")
    self._o_in_repr = True
    try:
        shown = _repr_text(nameobj)
    finally:
        self._o_in_repr = False
    return "<" + type_name + " name=" + shown + ">"


def _bf_init_args(shown: str, args: tuple[object, ...], kwds: dict[str, object]) -> tuple[object, int]:
    raw, buffer_size = _unpack(shown, args[1:], kwds, ("raw", "buffer_size"), 1, 2)
    return raw, DEFAULT_BUFFER_SIZE if buffer_size is _ABSENT else _ssize(buffer_size)


def _bf_make_methods(cls: type, shown: str, can_read: bool, can_write: bool) -> None:
    """The methods of one of the three classes, from the shared functions: what the C registers in each type's method table."""
    def init(*args: object, **kwds: object) -> None:
        self: _Buffered = args[0]  # type: ignore[assignment]
        raw, buffer_size = _bf_init_args(shown, args, kwds)
        self._b_ok = False
        self._c_detached = False
        if can_read and can_write:               # _io_BufferedRandom___init___impl: seekable, then readable, then writable (RL-750)
            _check_ability(raw, "seekable", "File or stream is not seekable.")
        if can_read:
            _check_ability(raw, "readable", "File or stream is not readable.")
        if can_write:
            _check_ability(raw, "writable", "File or stream is not writable.")
        self._a_raw = raw
        self._g_buffer_size = buffer_size
        self._d_readable = can_read
        self._e_writable = can_write
        _bf_init(self)
        if can_read:
            _bf_reset_read(self)
        if can_write:
            _bf_reset_write(self)
            self._h_pos = 0
        self._b_ok = True

    def read(*args: object, **kwds: object) -> object:
        n = _positional("read", shown + ".read", args, kwds, 0, 1)
        self: _Buffered = args[0]  # type: ignore[assignment]
        size = _ssize_or_none(args[1]) if n else -1
        _bf_check_initialized(self)
        if size < -1:
            raise ValueError("read length must be non-negative or -1")
        _bf_check_closed(self, "read of closed file")
        if size == -1:
            _bf_enter(self)
            try:
                return _bf_read_all(self)
            finally:
                self._p_owner = False
        res = _bf_read_fast(self, size)          # unlocked, as the C's
        if res is not None:
            return res
        _bf_enter(self)
        try:
            return _bf_read_generic(self, size)
        finally:
            self._p_owner = False

    def read1(*args: object, **kwds: object) -> object:
        n = _positional("read1", shown + ".read1", args, kwds, 0, 1)
        self: _Buffered = args[0]  # type: ignore[assignment]
        size = _ssize(args[1]) if n else -1
        _bf_check_initialized(self)
        if size < 0:
            size = self._g_buffer_size
        _bf_check_closed(self, "read of closed file")
        if size == 0:
            return b""
        have = _bf_readahead(self)
        if have > 0:
            return _bf_read_fast(self, min(have, size))
        _bf_enter(self)
        try:
            if self._e_writable:
                _bf_flush_and_rewind(self)
            _bf_reset_read(self)
            out = bytearray(size)
            r = _bf_raw_read(self, 0, size, out, 0, True)
        finally:
            self._p_owner = False
        if r == -2:
            r = 0
        return bytes(out[:r])

    def peek(*args: object, **kwds: object) -> bytes:
        n = _positional("peek", shown + ".peek", args, kwds, 0, 1)
        self: _Buffered = args[0]  # type: ignore[assignment]
        if n:
            _ssize(args[1])
        _bf_check_initialized(self)
        _bf_check_closed(self, "peek of closed file")
        _bf_enter(self)
        try:
            if self._e_writable:
                _bf_flush_and_rewind(self)
            return _bf_peek_unlocked(self)
        finally:
            self._p_owner = False

    def readinto(*args: object, **kwds: object) -> object:
        b = _one(shown + ".readinto", args, kwds)
        return _bf_readinto_generic(args[0], b, False, "readinto")  # type: ignore[arg-type]

    def readinto1(*args: object, **kwds: object) -> object:
        b = _one(shown + ".readinto1", args, kwds)
        return _bf_readinto_generic(args[0], b, True, "readinto1")  # type: ignore[arg-type]

    def readline(*args: object, **kwds: object) -> bytes:
        n = _positional("readline", shown + ".readline", args, kwds, 0, 1)
        self: _Buffered = args[0]  # type: ignore[assignment]
        size = _ssize_or_none(args[1]) if n else -1
        _bf_check_initialized(self)
        return _bf_readline(self, size)

    def write(*args: object, **kwds: object) -> int:
        b = _one(shown + ".write", args, kwds)
        self: _Buffered = args[0]  # type: ignore[assignment]
        data = _buffer(b)                        # the clinic's Py_buffer, held to the exit: the program's raw write may be
        octets, first = _write_octets(b, data)   # handed a view of its octets, and cannot resize or release them meanwhile
        _buffer_export(b, 1)
        try:
            _bf_check_initialized(self)
            _bf_enter(self)                      # and only then "write to closed file" (gh-31976: the check after the lock)
            try:
                return _bf_write(self, data, octets, first)
            finally:
                self._p_owner = False
        finally:
            _buffer_export(b, -1)

    def flush(*args: object, **kwds: object) -> object:
        _noargs(shown + ".flush", args, kwds)
        self: _Buffered = args[0]  # type: ignore[assignment]
        _bf_check_initialized(self)
        if not can_write:                        # _io__Buffered_simple_flush: the reader's flush is the raw's
            return self._a_raw.flush()  # type: ignore[attr-defined]
        _bf_check_closed(self, "flush of closed file")
        _bf_enter(self)
        try:
            _bf_flush_and_rewind(self)
        finally:
            self._p_owner = False
        return None

    def tell(*args: object, **kwds: object) -> int:
        _noargs(shown + ".tell", args, kwds)
        self: _Buffered = args[0]  # type: ignore[assignment]
        _bf_check_initialized(self)
        pos = _bf_raw_tell(self) - _bf_raw_offset(self)
        return 0 if pos < 0 else pos

    def seek(*args: object, **kwds: object) -> int:
        n = _positional("seek", shown + ".seek", args, kwds, 1, 2)
        self: _Buffered = args[0]  # type: ignore[assignment]
        targetobj = args[1]
        whence = _int(args[2]) if n > 1 else 0
        _bf_check_initialized(self)
        if (whence < 0 or whence > 2) and whence != 3 and whence != 4:   # SEEK_DATA and SEEK_HOLE pass
            raise ValueError("whence value " + str(whence) + " unsupported")
        _bf_check_closed(self, "seek of closed file")
        _check_ability(self._a_raw, "seekable", "File or stream is not seekable.")
        target = _off_t(targetobj)
        if (whence == 0 or whence == 1) and self._d_readable:
            current = _bf_raw_tell_or_cached(self)
            avail = _bf_readahead(self)
            if avail > 0:
                offset = target - (current - _bf_raw_offset(self)) if whence == 0 else target
                if -self._h_pos <= offset <= avail:
                    self._h_pos += offset
                    if current - avail + offset < 0:
                        return 0
                    return current - avail + offset
        _bf_enter(self)                          # after the fast way within the buffer, which is unlocked
        try:
            if self._e_writable:
                _bf_flush_unlocked(self)
            if whence == 1:
                target -= _bf_raw_offset(self)
            res = _bf_raw_seek(self, target, whence)
            self._i_raw_pos = -1
            if self._d_readable:
                _bf_reset_read(self)
        finally:
            self._p_owner = False
        return res

    def truncate(*args: object, **kwds: object) -> object:
        n = _positional("truncate", shown + ".truncate", args, kwds, 0, 1)
        self: _Buffered = args[0]  # type: ignore[assignment]
        pos = args[1] if n else None
        _bf_check_initialized(self)
        _bf_check_closed(self, "truncate of closed file")
        if not self._e_writable:
            _unsupported("truncate")
        _bf_enter(self)
        try:
            _bf_flush_and_rewind(self)
            res = self._a_raw.truncate(pos)  # type: ignore[attr-defined]
            try:
                _bf_raw_tell(self)
            except BaseException:  # noqa: BLE001, S110
                pass
        finally:
            self._p_owner = False
        return res

    def close(*args: object, **kwds: object) -> object:
        _noargs(shown + ".close", args, kwds)
        self: _Buffered = args[0]  # type: ignore[assignment]
        _bf_check_initialized(self)
        _bf_enter(self)
        try:
            if _bf_closed(self):
                return None
            if self._finalizing:
                _dealloc_warn(self, self)        # _io__Buffered__dealloc_warn_impl itself, not what a subclass calls so
        finally:
            self._p_owner = False                # "flush() will most probably re-take the lock, so drop it first"
        exc: BaseException | None = None
        try:
            self.flush()  # type: ignore[attr-defined]
        except BaseException as e:  # noqa: BLE001
            exc = e
        _bf_enter(self)
        second: BaseException | None = None
        res: object = None
        try:
            res = self._a_raw.close()  # type: ignore[attr-defined]
        except BaseException as e:  # noqa: BLE001
            second = e
        # what follows the raw's close in the C, in its order and outside any handler: the buffer freed; where flush had
        # failed, the two errors chained and what close returned let go of, the lock still held (a finaliser of that
        # result that closes the stream again is a reentrant call: review A38, RL-873); the positions; the lock
        self._f_buffer = bytearray()
        if exc is not None:
            if second is not None:
                _set_context(second, exc)        # _PyErr_ChainExceptions1: the first failure is the second's context, no cause (RL-472, RL-759)
            del res
        self._j_read_end = 0
        self._h_pos = 0
        self._p_owner = False
        if second is not None:
            _raise_as_is(second)
        if exc is not None:
            raise exc
        return res

    def detach(*args: object, **kwds: object) -> object:
        _noargs(shown + ".detach", args, kwds)
        self: _Buffered = args[0]  # type: ignore[assignment]
        _bf_check_initialized(self)
        self.flush()  # type: ignore[attr-defined]
        raw = self._a_raw
        self._a_raw = None
        self._c_detached = True
        self._b_ok = False
        return raw

    def seekable(*args: object, **kwds: object) -> object:
        _noargs(shown + ".seekable", args, kwds)
        _bf_check_initialized(args[0])  # type: ignore[arg-type]
        return args[0]._a_raw.seekable()  # type: ignore[attr-defined]

    def readable(*args: object, **kwds: object) -> object:
        _noargs(shown + ".readable", args, kwds)
        _bf_check_initialized(args[0])  # type: ignore[arg-type]
        return args[0]._a_raw.readable()  # type: ignore[attr-defined]

    def writable(*args: object, **kwds: object) -> object:
        _noargs(shown + ".writable", args, kwds)
        _bf_check_initialized(args[0])  # type: ignore[arg-type]
        return args[0]._a_raw.writable()  # type: ignore[attr-defined]

    def fileno(*args: object, **kwds: object) -> object:
        _noargs(shown + ".fileno", args, kwds)
        _bf_check_initialized(args[0])  # type: ignore[arg-type]
        return args[0]._a_raw.fileno()  # type: ignore[attr-defined]

    def isatty(*args: object, **kwds: object) -> object:
        _noargs(shown + ".isatty", args, kwds)
        _bf_check_initialized(args[0])  # type: ignore[arg-type]
        return args[0]._a_raw.isatty()  # type: ignore[attr-defined]

    def _dealloc_warn(*args: object, **kwds: object) -> None:
        source = _one(shown + "._dealloc_warn", args, kwds)
        self: _Buffered = args[0]  # type: ignore[assignment]
        if self._b_ok and self._a_raw is not None:
            try:
                self._a_raw._dealloc_warn(source)  # type: ignore[attr-defined]
            except BaseException:  # noqa: BLE001, S110
                pass

    def __getstate__(*args: object, **kwds: object) -> object:
        _noargs(shown + ".__getstate__", args, kwds)
        raise TypeError("cannot pickle '" + _type_name(args[0]) + "' instances")

    def __sizeof__(*args: object, **kwds: object) -> int:
        _noargs(shown + ".__sizeof__", args, kwds)
        self: _Buffered = args[0]  # type: ignore[assignment]
        # buffered_sizeof: the struct and its buffer once made; the runtime's own sizes (spec section 2)
        return object.__sizeof__(self) + bytearray.__sizeof__(self._f_buffer)

    def __next__(*args: object, **kwds: object) -> object:   # buffered_iternext
        _noargs(shown + ".__next__", args, kwds)
        self: _Buffered = args[0]  # type: ignore[assignment]
        _bf_check_initialized(self)
        if type(self) is cls and can_read:
            line = _bf_readline(self, -1)
        else:
            line = self.readline()  # type: ignore[attr-defined]
            if not issubclass(type(line), bytes):
                raise OSError("readline() should have returned a bytes object, not '" + _tp_name(line) + "'")
        if bytes.__len__(line) == 0:
            raise StopIteration
        return line

    def __repr__(self: _Buffered) -> str:
        return _bf_repr(self)

    members: dict[str, object] = {"__init__": init, "flush": flush, "tell": tell, "seek": seek, "truncate": truncate, "close": close, "detach": detach,
                                  "seekable": seekable, "fileno": fileno, "isatty": isatty,
                                  "_dealloc_warn": _dealloc_warn, "__getstate__": __getstate__, "__sizeof__": __sizeof__,
                                  "__repr__": __repr__}
    # bufferedreader_methods, bufferedwriter_methods, bufferedrandom_methods and their slots: a reader has no writable of its
    # own and a writer no readable (IOBase's answer False), and a writer has no tp_iternext (RL-722)
    if can_read:
        members.update({"read": read, "read1": read1, "peek": peek, "readinto": readinto, "readinto1": readinto1, "readline": readline,
                        "readable": readable, "__next__": __next__})
    if can_write:
        members.update({"write": write, "writable": writable})
    for name, member in members.items():
        member.__name__ = name  # type: ignore[attr-defined]
        member.__qualname__ = shown + "." + name  # type: ignore[attr-defined]
        setattr(cls, name, member)
    cls.__alloc__ = _bf_alloc  # type: ignore[attr-defined]


def _bf_raw_property(self: _Buffered) -> object:   # a member of the struct (Py_READONLY): what is there, and None for a stream
    return self._a_raw                             # that was never initialised or is detached


def _bf_closed_property(self: _Buffered) -> object:
    _bf_check_initialized(self)
    return getattr(self._a_raw, "closed")  # noqa: B009


def _bf_name_property(self: _Buffered) -> object:
    _bf_check_initialized(self)
    return getattr(self._a_raw, "name")  # noqa: B009


def _bf_mode_property(self: _Buffered) -> object:
    _bf_check_initialized(self)
    return getattr(self._a_raw, "mode")  # noqa: B009


class BufferedReader(_BufferedIOBase):
    __slots__ = _BUFFERED_SLOTS
    __boolean__ = ("_finalizing",)               # a Py_T_BOOL member (runtime/src/call.cpp, note_prelude_class)
    raw = property(_bf_raw_property)
    closed = property(_bf_closed_property)
    name = property(_bf_name_property)
    mode = property(_bf_mode_property)


class BufferedWriter(_BufferedIOBase):
    __slots__ = _BUFFERED_SLOTS
    __boolean__ = ("_finalizing",)               # a Py_T_BOOL member (runtime/src/call.cpp, note_prelude_class)
    raw = property(_bf_raw_property)
    closed = property(_bf_closed_property)
    name = property(_bf_name_property)
    mode = property(_bf_mode_property)


class BufferedRandom(_BufferedIOBase):
    __slots__ = _BUFFERED_SLOTS
    __boolean__ = ("_finalizing",)               # a Py_T_BOOL member (runtime/src/call.cpp, note_prelude_class)
    raw = property(_bf_raw_property)
    closed = property(_bf_closed_property)
    name = property(_bf_name_property)
    mode = property(_bf_mode_property)


_bf_make_methods(BufferedReader, "BufferedReader", True, False)
_bf_make_methods(BufferedWriter, "BufferedWriter", False, True)
_bf_make_methods(BufferedRandom, "BufferedRandom", True, True)


# ---- BufferedRWPair ----

_ABSENT_FORWARD = object()


def _rw_forward(target: object, name: str, args: tuple[object, ...]) -> object:   # _forward_call
    if target is None:
        raise ValueError("I/O operation on uninitialized object")
    func = _ABSENT_FORWARD                       # the C sets its error over the pending one: raised outside the handler, so that no __context__ of that one shows
    try:
        func = getattr(target, name)
    except AttributeError:
        pass
    if func is _ABSENT_FORWARD:
        raise AttributeError(name)
    return func(*args)  # type: ignore[operator]


class BufferedRWPair(_BufferedIOBase):
    __slots__ = ("_a_reader", "_b_writer")

    def __alloc__(self) -> None:                 # the struct as tp_alloc leaves it: the type has no __new__ of its own
        self._a_reader = None
        self._b_writer = None

    def __init__(*args: object, **kwds: object) -> None:  # noqa: N805
        self: BufferedRWPair = args[0]  # type: ignore[assignment]
        # the clinic refuses keywords for the exact type and for a class whose tp_new is the type's (RL-846)
        if kwds and (type(self) is BufferedRWPair or _tp_new_is(type(self), BufferedRWPair)):
            raise TypeError("BufferedRWPair() takes no keyword arguments")
        n = len(args) - 1
        if n < 2:
            raise TypeError("BufferedRWPair expected at least 2 arguments, got " + str(n))
        if n > 3:
            raise TypeError("BufferedRWPair expected at most 3 arguments, got " + str(n))
        reader, writer = args[1], args[2]
        buffer_size = _ssize(args[3]) if n > 2 else DEFAULT_BUFFER_SIZE
        _check_ability(reader, "readable", "File or stream is not readable.")
        _check_ability(writer, "writable", "File or stream is not writable.")
        # "self->reader = ...": the C stores into its two fields without letting go of what they held, so a reader and a
        # writer of an earlier call are never released (their raw streams are not closed by it), and a call that fails
        # leaves NULL where its result was to be, with the reader cleared when the writer's fails (RL-791)
        made: object = None
        failed: BaseException | None = None      # pending while the fields are stored and the reader cleared: no handler (RL-853)
        if self._a_reader is not None:
            _io_call("leak", self._a_reader)
        try:
            made = BufferedReader(reader, buffer_size)
        except BaseException as e:
            failed = e
        self._a_reader = made
        if failed is not None:
            _raise_as_is(failed)
        made = None
        if self._b_writer is not None:
            _io_call("leak", self._b_writer)
        try:
            made = BufferedWriter(writer, buffer_size)
        except BaseException as e:
            failed = e
        self._b_writer = made
        if failed is not None:
            self._a_reader = None                # Py_CLEAR(self->reader)
            _raise_as_is(failed)

    def read(*args: object, **kwds: object) -> object:  # noqa: N805
        if kwds:
            raise TypeError("BufferedRWPair.read() takes no keyword arguments")
        return _rw_forward(args[0]._a_reader, "read", args[1:])  # type: ignore[attr-defined]

    def peek(*args: object, **kwds: object) -> object:  # noqa: N805
        if kwds:
            raise TypeError("BufferedRWPair.peek() takes no keyword arguments")
        return _rw_forward(args[0]._a_reader, "peek", args[1:])  # type: ignore[attr-defined]

    def read1(*args: object, **kwds: object) -> object:  # noqa: N805
        if kwds:
            raise TypeError("BufferedRWPair.read1() takes no keyword arguments")
        return _rw_forward(args[0]._a_reader, "read1", args[1:])  # type: ignore[attr-defined]

    def readinto(*args: object, **kwds: object) -> object:  # noqa: N805
        if kwds:
            raise TypeError("BufferedRWPair.readinto() takes no keyword arguments")
        return _rw_forward(args[0]._a_reader, "readinto", args[1:])  # type: ignore[attr-defined]

    def readinto1(*args: object, **kwds: object) -> object:  # noqa: N805
        if kwds:
            raise TypeError("BufferedRWPair.readinto1() takes no keyword arguments")
        return _rw_forward(args[0]._a_reader, "readinto1", args[1:])  # type: ignore[attr-defined]

    def write(*args: object, **kwds: object) -> object:  # noqa: N805
        if kwds:
            raise TypeError("BufferedRWPair.write() takes no keyword arguments")
        return _rw_forward(args[0]._b_writer, "write", args[1:])  # type: ignore[attr-defined]

    def flush(*args: object, **kwds: object) -> object:  # noqa: N805
        _noargs("BufferedRWPair.flush", args, kwds)
        return _rw_forward(args[0]._b_writer, "flush", ())  # type: ignore[attr-defined]

    def readable(*args: object, **kwds: object) -> object:  # noqa: N805
        _noargs("BufferedRWPair.readable", args, kwds)
        return _rw_forward(args[0]._a_reader, "readable", ())  # type: ignore[attr-defined]

    def writable(*args: object, **kwds: object) -> object:  # noqa: N805
        _noargs("BufferedRWPair.writable", args, kwds)
        return _rw_forward(args[0]._b_writer, "writable", ())  # type: ignore[attr-defined]

    def close(*args: object, **kwds: object) -> object:  # noqa: N805
        _noargs("BufferedRWPair.close", args, kwds)
        self: BufferedRWPair = args[0]  # type: ignore[assignment]
        exc: BaseException | None = None
        try:
            _rw_forward(self._b_writer, "close", ())
        except BaseException as e:  # noqa: BLE001
            exc = e
        try:
            ret = _rw_forward(self._a_reader, "close", ())
        except BaseException as e:
            if exc is not None:
                _set_context(e, exc)             # _PyErr_ChainExceptions1: the first failure is the second's context, no cause (RL-472, RL-759)
            raise
        if exc is not None:
            raise exc
        return ret

    def isatty(*args: object, **kwds: object) -> object:  # noqa: N805
        _noargs("BufferedRWPair.isatty", args, kwds)
        self: BufferedRWPair = args[0]  # type: ignore[assignment]
        ret = _rw_forward(self._b_writer, "isatty", ())
        if ret is not False:
            return ret
        return _rw_forward(self._a_reader, "isatty", ())

    @property
    def closed(self) -> object:
        if self._b_writer is None:
            raise RuntimeError("the BufferedRWPair object is being garbage-collected")
        return getattr(self._b_writer, "closed")  # noqa: B009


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
            raise TypeError(_tp_name(self) + ".__setstate__ argument should be 3-tuple, got " + _tp_name(state))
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
            raise TypeError("second item of state must be an integer, not " + _tp_name(position))
        pos = _ssize(position)
        if pos < 0:
            raise ValueError("position value cannot be negative")
        self._b_pos = pos
        d = tuple.__getitem__(state, 2)  # type: ignore[arg-type]
        if d is not None:
            if not issubclass(type(d), dict):
                raise TypeError("third item of state should be a dict, got a " + _tp_name(d))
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


# ---- IncrementalNewlineDecoder (textio.c) ----

_NEWLINES_BY_SEEN = (None, "\n", "\r", ("\r", "\n"), "\r\n", ("\n", "\r\n"), ("\r", "\r\n"), ("\r", "\n", "\r\n"))


def _nl_decode(self: IncrementalNewlineDecoder, input: object, final: bool) -> str:   # _PyIncrementalNewlineDecoder_decode
    if not self._a_ok:
        raise ValueError("IncrementalNewlineDecoder.__init__() not called")
    if self._b_decoder is not None:
        output = self._b_decoder.decode(input, True if final else False)  # type: ignore[attr-defined]
    else:
        output = input
    if not issubclass(type(output), str):
        raise TypeError("decoder should return a string result, not '" + _tp_name(output) + "'")
    # The C reads the characters and gives back the object it was given wherever it changes nothing: an instance of a str
    # subclass comes back as itself (RL-714). It makes a new string for a pending CR put in front, for a last CR held back,
    # and, when it translates, whenever the text has a CR or a line end other than LF was seen before.
    text: str = _own_data(output)
    changed = False
    if self._c_pendingcr and (final or str.__len__(text) > 0):
        text = "\r" + text
        self._c_pendingcr = False
        changed = True
    if not final and str.__len__(text) > 0 and text[-1] == "\r":
        text = text[:-1]
        self._c_pendingcr = True
        changed = True
    if str.__len__(text) == 0:
        return text if changed else output  # type: ignore[return-value]
    only_lf = self._d_seennl in (0, 1) and "\r" not in text
    crlf = text.count("\r\n")
    cr = text.count("\r") - crlf
    lf = text.count("\n") - crlf
    seen = 0
    if lf:
        seen |= 1
    if cr:
        seen |= 2
    if crlf:
        seen |= 4
    self._d_seennl |= seen
    if only_lf or not self._e_translate:
        return text if changed else output  # type: ignore[return-value]
    if crlf:
        text = text.replace("\r\n", "\n")
    if cr:
        text = text.replace("\r", "\n")
    return text


class IncrementalNewlineDecoder:
    __slots__ = ("_a_ok", "_b_decoder", "_c_pendingcr", "_d_seennl", "_e_translate", "_f_errors")

    def __alloc__(self) -> None:                 # the struct as tp_alloc leaves it: the type has no __new__ of its own
        self._a_ok = False
        self._b_decoder = None
        self._c_pendingcr = False
        self._d_seennl = 0
        self._e_translate = False
        self._f_errors = "strict"

    def __init__(*args: object, **kwds: object) -> None:  # noqa: N805
        self: IncrementalNewlineDecoder = args[0]  # type: ignore[assignment]
        decoder, translate, errors = _unpack("IncrementalNewlineDecoder", args[1:], kwds, ("decoder", "translate", "errors"), 2, 3)
        translate = True if translate else False   # the clinic's conversion, before anything of the object changes (RL-792)
        # The C's test for an initialised decoder is "self->errors != NULL", true from the first store on. So an object that
        # is initialised again is never seen uninitialised: a finaliser of the errors or the decoder it lets go of finds
        # the new ones stored and the old history still there (review A38, RL-874)
        self._a_ok = True
        self._f_errors = "strict" if errors is _ABSENT else errors   # Py_XSETREF(self->errors, ...), then the decoder
        self._b_decoder = decoder
        self._e_translate = translate
        self._d_seennl = 0
        self._c_pendingcr = False

    def decode(*args: object, **kwds: object) -> str:  # noqa: N805
        input, final = _unpack("decode", args[1:], kwds, ("input", "final"), 1, 2)  # noqa: A001
        return _nl_decode(args[0], input, final is not _ABSENT and (True if final else False))  # type: ignore[arg-type]

    def getstate(*args: object, **kwds: object) -> tuple[object, int]:  # noqa: N805
        _noargs("IncrementalNewlineDecoder.getstate", args, kwds)
        self: IncrementalNewlineDecoder = args[0]  # type: ignore[assignment]
        if not self._a_ok:
            raise ValueError("IncrementalNewlineDecoder.__init__() not called")
        if self._b_decoder is not None:
            state = self._b_decoder.getstate()  # type: ignore[attr-defined]
            if not issubclass(type(state), tuple) or tuple.__len__(state) != 2:
                raise TypeError("illegal decoder state")
            buffer = tuple.__getitem__(state, 0)
            flag = _format_k(tuple.__getitem__(state, 1), "illegal decoder state")
        else:
            buffer = b""
            flag = 0
        flag = (flag << 1) & 0xFFFFFFFFFFFFFFFF    # an unsigned long long's shift: the top bit is gone (RL-723)
        if self._c_pendingcr:
            flag |= 1
        return buffer, flag

    def setstate(*args: object, **kwds: object) -> object:  # noqa: N805
        state = _one("IncrementalNewlineDecoder.setstate", args, kwds)
        self: IncrementalNewlineDecoder = args[0]  # type: ignore[assignment]
        if not self._a_ok:
            raise ValueError("IncrementalNewlineDecoder.__init__() not called")
        if not issubclass(type(state), tuple):
            raise TypeError("state argument must be a tuple")
        if tuple.__len__(state) != 2:
            raise TypeError("setstate(): illegal state argument")
        buffer = tuple.__getitem__(state, 0)
        flag = _format_k(tuple.__getitem__(state, 1), "setstate(): illegal state argument")
        self._c_pendingcr = (flag & 1) != 0
        flag >>= 1
        if self._b_decoder is not None:          # what the decoder's method returns is the result (RL-724)
            return self._b_decoder.setstate((buffer, flag))  # type: ignore[attr-defined]
        return None

    def reset(*args: object, **kwds: object) -> object:  # noqa: N805
        _noargs("IncrementalNewlineDecoder.reset", args, kwds)
        self: IncrementalNewlineDecoder = args[0]  # type: ignore[assignment]
        if not self._a_ok:
            raise ValueError("IncrementalNewlineDecoder.__init__() not called")
        self._d_seennl = 0
        self._c_pendingcr = False
        if self._b_decoder is not None:
            return self._b_decoder.reset()  # type: ignore[attr-defined]
        return None

    @property
    def newlines(self) -> object:
        if not self._a_ok:
            raise ValueError("IncrementalNewlineDecoder.__init__() not called")
        return _NEWLINES_BY_SEEN[self._d_seennl]


# ---- TextIOWrapper ----

def _find_line_ending(translated: bool, universal: bool, readnl: object, text: str, start: int, end: int, after: object) -> tuple[int, int]:
    """_PyIO_find_line_ending over text[start:end]: the length of the first line with its ending, or -1 and how much holds no ending;
    `after` is what the C reads past `end` (the NUL that ends its strings), which decides a '\\r' at the end in universal mode."""
    length = end - start
    if translated:
        pos = str.find(text, "\n", start, end)
        return (pos - start + 1, 0) if pos >= 0 else (-1, length)
    if universal:
        s = start
        while True:
            while s < end and text[s] > "\r":
                s += 1
            if s >= end:
                return -1, length
            ch = text[s]
            s += 1
            if ch == "\n":
                return s - start, 0
            if ch == "\r":
                following = text[s] if s < end else after
                if following == "\n":
                    return s - start + 1, 0
                return s - start, 0
    nl: str = readnl  # type: ignore[assignment]
    nl_len = str.__len__(nl)
    if nl_len == 1:
        pos = str.find(text, nl, start, end)
        return (pos - start + 1, 0) if pos >= 0 else (-1, length)
    pos = str.find(text, nl, start, end)
    if pos >= 0:
        return pos - start + nl_len, 0
    pos = str.find(text, nl[0], start, end)
    return -1, (pos - start if pos >= 0 else length)


def _tw_check_attached(self: TextIOWrapper) -> None:   # CHECK_ATTACHED
    if not self._a_ok:
        raise ValueError("I/O operation on uninitialized object")
    if self._b_detached:
        raise ValueError("underlying buffer has been detached")


def _tw_check_closed(self: TextIOWrapper) -> None:   # CHECK_CLOSED
    if type(self) is TextIOWrapper:
        if self._ta_raw is not None:             # _PyFileIO_closed(self->raw): the cached FileIO's descriptor (RL-832)
            closed = self._ta_raw._a_fd < 0
        else:
            closed = self.closed
        if closed:
            raise ValueError("I/O operation on closed file.")
    else:
        _check_closed(self)


def _tw_buffer(self: TextIOWrapper) -> object:   # buffer_access_safe
    """The buffer wherever there is one, whatever `ok` says: the C hands it out "during construction and finalization
    where self->ok == 0", so an object whose __init__ failed after the buffer was stored, or before the old one was
    cleared, still delegates (review A36, RL-806)."""
    buffer = self._c_buffer
    if buffer is _ABSENT:                        # NULL; a buffer that is None is a buffer (`t.__init__(None)` stores it and fails)
        if not self._a_ok:
            raise ValueError("I/O operation on uninitialized object")
        raise ValueError("underlying buffer has been detached")
    return buffer


def _tw_validate_newline(newline: object) -> None:
    if newline is not None and newline != "" and newline != "\n" and newline != "\r" and newline != "\r\n":
        raise ValueError("illegal newline value: " + str(newline))


def _tw_set_decoded_chars(self: TextIOWrapper, chars: str | None) -> None:
    self._j_decoded_chars = chars
    self._k_decoded_chars_used = 0


def _tw_get_decoded_chars(self: TextIOWrapper, n: int) -> str:   # textiowrapper_get_decoded_chars
    if self._j_decoded_chars is None:
        return ""
    avail = str.__len__(self._j_decoded_chars) - self._k_decoded_chars_used
    if n < 0 or n > avail:
        n = avail
    used = self._k_decoded_chars_used
    if used > 0 or n < avail:                    # PyUnicode_Substring: the characters, whatever a subclass's __getitem__ gives (RL-721)
        chars = str.__getitem__(self._j_decoded_chars, slice(used, used + n))
    else:                                        # all of them: the decoder's result itself
        chars = self._j_decoded_chars
    self._k_decoded_chars_used += n
    return chars


def _tw_decode(decoder: object, data: object, eof: bool) -> str:   # _textiowrapper_decode
    if type(decoder) is IncrementalNewlineDecoder:
        decoded = _nl_decode(decoder, data, eof)
    else:
        decoded = decoder.decode(data, True if eof else False)  # type: ignore[attr-defined]
    if not issubclass(type(decoded), str):
        raise TypeError("decoder should return a string result, not '" + _tp_name(decoded) + "'")
    return decoded


def _tw_decoder_state(self: TextIOWrapper) -> tuple[bytes, object]:
    state = self._h_decoder.getstate()  # type: ignore[attr-defined]
    if not issubclass(type(state), tuple):
        raise TypeError("illegal decoder state")
    if tuple.__len__(state) != 2:
        raise TypeError("illegal decoder state")
    dec_buffer, dec_flags = tuple.__getitem__(state, 0), tuple.__getitem__(state, 1)
    if not issubclass(type(dec_buffer), bytes):
        raise TypeError("illegal decoder state: the first item should be a bytes object, not '" + _tp_name(dec_buffer) + "'")
    return dec_buffer, dec_flags


def _tw_tell_state(self: TextIOWrapper) -> tuple[int, int]:
    """tell's DECODER_GETSTATE: the length of the decoder's pending bytes and its flag as a C int ("Oi": an int, or what
    __index__ gives, within the type's range), converted before the first item is looked at (RL-737)."""
    state = self._h_decoder.getstate()  # type: ignore[attr-defined]
    if not issubclass(type(state), tuple):
        raise TypeError("illegal decoder state")
    if tuple.__len__(state) != 2:
        raise TypeError("illegal decoder state")
    dec_buffer = tuple.__getitem__(state, 0)
    dec_flags = _int(tuple.__getitem__(state, 1))
    if not issubclass(type(dec_buffer), bytes):
        raise TypeError("illegal decoder state: the first item should be a bytes object, not '" + _tp_name(dec_buffer) + "'")
    return bytes.__len__(dec_buffer), dec_flags


def _tw_tell_decode(decoder: object, data: bytes) -> int:   # tell's DECODER_DECODE: decoder.decode(bytes), and how many characters came
    decoded = decoder.decode(data)  # type: ignore[attr-defined]
    if not issubclass(type(decoded), str):
        raise TypeError("decoder should return a string result, not '" + _tp_name(decoded) + "'")
    return str.__len__(decoded)


def _tw_tell_cookie(self: TextIOWrapper, start_pos: int, dec_flags: int, next_input: bytes, chars_to_skip: int) -> int:
    """_io_TextIOWrapper_tell_impl between taking the decoder's state and giving it back: the nearest point before the
    position at which the decoder holds nothing, found by decoding the snapshot's bytes again. Every state the decoder is
    given here is (b"", a plain int), as the C builds it from its cookie."""
    decoder = self._h_decoder
    total = bytes.__len__(next_input)
    # the C asserts skip_bytes <= len(next_input) and, built without the assert, decodes past the snapshot's bytes when the
    # ratio is stale after a seek (its result then comes from the terminating NUL); the cap keeps the asserted invariant
    skip_bytes = min(int(self._l_b2cratio * chars_to_skip), total)
    skip_back = 1
    while skip_bytes > 0:                        # a fast search for a start point close to the position
        _tw_decoder_setstate(self, start_pos, dec_flags)
        chars_decoded = _tw_tell_decode(decoder, next_input[:skip_bytes])
        if chars_decoded <= chars_to_skip:
            pending, flags = _tw_tell_state(self)
            if pending == 0:                     # before the position, and no bytes held in the decoder
                dec_flags = flags
                chars_to_skip -= chars_decoded
                break
            skip_bytes -= pending
            skip_back = 1
        else:
            skip_bytes -= skip_back
            skip_back = skip_back * 2
    if skip_bytes <= 0:
        skip_bytes = 0
        _tw_decoder_setstate(self, start_pos, dec_flags)
    start_pos += skip_bytes
    if chars_to_skip == 0:
        return _tw_pack_cookie(start_pos, dec_flags)
    chars_decoded = 0                            # a byte at a time from there, noting the last safe start point on the way
    bytes_to_feed = 0
    need_eof = False
    i = skip_bytes
    while i < total:
        chars_decoded += _tw_tell_decode(decoder, next_input[i:i + 1])
        bytes_to_feed += 1
        pending, flags = _tw_tell_state(self)
        if pending == 0 and chars_decoded <= chars_to_skip:
            start_pos += bytes_to_feed
            chars_to_skip -= chars_decoded
            dec_flags, bytes_to_feed, chars_decoded = flags, 0, 0
        if chars_decoded >= chars_to_skip:
            break
        i += 1
    if i == total:                               # not enough decoded data: the end of the input is signalled to get more
        decoded = decoder.decode(b"", True)  # type: ignore[attr-defined]
        if not issubclass(type(decoded), str):
            raise TypeError("decoder should return a string result, not '" + _tp_name(decoded) + "'")
        chars_decoded += str.__len__(decoded)
        need_eof = True
        if chars_decoded < chars_to_skip:
            raise OSError("can't reconstruct logical file position")
    return _tw_pack_cookie(start_pos, dec_flags, bytes_to_feed, need_eof, chars_to_skip)


def _tw_read_chunk(self: TextIOWrapper, size_hint: int) -> bool:   # textiowrapper_read_chunk: True unless at the end
    if self._h_decoder is None:
        _unsupported("not readable")
    dec_buffer: bytes = b""
    dec_flags: object = 0
    if self._f_telling:
        dec_buffer, dec_flags = _tw_decoder_state(self)
    if size_hint > 0:
        scaled = max(self._l_b2cratio, 1.0) * size_hint
        # (Py_ssize_t) of a double past the range is what x86-64's conversion gives, INT64_MIN, so a read(sys.maxsize) reads
        # by chunks (RL-1136; the C's cast is undefined there, and an aarch64 CPython saturates instead)
        size_hint = int(scaled) if scaled < 9.223372036854775807e18 else _SSIZE_MIN
    chunk_size = max(self._e_chunk_size, size_hint)
    input_chunk = self._c_buffer.read1(chunk_size) if self._g_has_read1 else self._c_buffer.read(chunk_size)  # type: ignore[attr-defined]
    if not _is_bytes_like(input_chunk) or (_is_view(input_chunk) and not _view_ok(input_chunk)):   # PyObject_GetBuffer's failure (RL-893)
        raise TypeError("underlying " + ("read1" if self._g_has_read1 else "read") + "() should have returned a bytes-like object, not '" + _tp_name(input_chunk) + "'")
    data = _buffer_bytes(input_chunk)            # PyObject_GetBuffer: its length, and the bytes of the snapshot below
    nbytes = bytes.__len__(data)
    eof = nbytes == 0
    decoded_chars = _tw_decode(self._h_decoder, input_chunk, eof)   # the decoder is given the object itself (RL-716)
    _tw_set_decoded_chars(self, decoded_chars)
    nchars = str.__len__(decoded_chars)
    self._l_b2cratio = nbytes / nchars if nchars > 0 else 0.0
    if nchars > 0:
        eof = False
    if self._f_telling:
        self._m_snapshot = (dec_flags, dec_buffer + data)
    return not eof


def _tw_writeflush(self: TextIOWrapper) -> None:   # _textiowrapper_writeflush
    if self._n_pending is None:
        return
    pending = self._n_pending
    self._n_pending = None
    self._o_pending_count = 0
    parts: list[bytes] = []
    for item in pending:
        if issubclass(type(item), str):          # a short ASCII text kept as it was, or what an encoder gave back: its bytes
            try:
                parts.append(str.encode(item, "latin-1"))   # type: ignore[arg-type]
            except UnicodeEncodeError:
                _refuse("TextIOWrapper: an encoder that returns its text, which is not Latin-1 (the C copies the string's memory)")
        else:
            parts.append(item)  # type: ignore[arg-type]
    data = b"".join(parts)
    while True:                                  # "do { ret = write(b); } while (ret == NULL && _PyIO_trap_eintr());" (RL-656)
        try:
            self._c_buffer.write(data)  # type: ignore[attr-defined]
            break
        except OSError as e:
            failed = e
        _interrupted(failed)                     # after the handler (RL-871)
        del failed


def _tw_readline(self: TextIOWrapper, limit: int) -> str:   # _textiowrapper_readline
    _tw_check_closed(self)
    _tw_writeflush(self)
    chunked = 0
    chunks: list[str] = []
    remaining: str | None = None
    line: str | None = None
    start = endpos = offset_to_buffer = 0
    while True:
        res = True
        while self._j_decoded_chars is None or str.__len__(self._j_decoded_chars) == 0:
            try:
                res = _tw_read_chunk(self, 0)
            except OSError as e:
                failed = e
            else:
                if not res:
                    break
                continue
            _interrupted(failed)                 # "if (_PyIO_trap_eintr()) continue;" (RL-656), after the handler (RL-871)
            del failed
        if not res:
            _tw_set_decoded_chars(self, None)
            self._m_snapshot = None
            start = endpos = offset_to_buffer = 0
            line = None
            break
        if remaining is None:
            line = self._j_decoded_chars
            start = self._k_decoded_chars_used
            offset_to_buffer = 0
        else:
            line = str.__add__(remaining, _own_data(self._j_decoded_chars))   # PyUnicode_Concat: the characters of both
            start = 0
            offset_to_buffer = str.__len__(remaining)
            remaining = None
        text: str = _own_data(line)              # the line's characters (PyUnicode_READ, PyUnicode_Substring), RL-721
        line_len = str.__len__(text)
        found, consumed = _find_line_ending(self._p_readtranslate, self._q_readuniversal, self._r_readnl, text, start, line_len, "")
        if found >= 0:
            endpos = found + start
            if limit >= 0 and (endpos - start) + chunked >= limit:
                endpos = start + limit - chunked
            break
        endpos = consumed + start
        if limit >= 0 and (endpos - start) + chunked >= limit:
            endpos = start + limit - chunked
            break
        if endpos > start:
            chunks.append(text[start:endpos])
            chunked += endpos - start
        if endpos < line_len:
            remaining = text[endpos:line_len]
        line = None
        _tw_set_decoded_chars(self, None)
    if line is not None:
        self._k_decoded_chars_used = endpos - offset_to_buffer
        if start > 0 or endpos < str.__len__(line):
            line = _own_data(line)[start:endpos]
    if remaining is not None:
        chunks.append(remaining)
    if chunks:
        if line is not None:
            chunks.append(line)
        return "".join(chunks)
    return "" if line is None else line


def _tw_pack_cookie(position: int, dec_flags: int = 0, bytes_to_feed: int = 0, need_eof: bool = False, chars_to_skip: int = 0) -> int:
    """textiowrapper_build_cookie: the struct's bytes read as one unsigned number, little-endian: start_pos (Py_off_t, 8
    bytes), dec_flags, bytes_to_feed and chars_to_skip (int, 4 bytes each), need_eof (char). Each field is its bits in that
    width, so a decoder's flag of -1 is 0xFFFFFFFF in the cookie and the cookie is never negative (RL-736)."""
    return ((position & 0xFFFFFFFFFFFFFFFF) | ((dec_flags & 0xFFFFFFFF) << 64) | ((bytes_to_feed & 0xFFFFFFFF) << 96) |
            ((chars_to_skip & 0xFFFFFFFF) << 128) | ((1 if need_eof else 0) << 160))


def _tw_signed(bits: int, width: int) -> int:    # a C integer of that width from its bits
    return bits - (1 << width) if bits >> (width - 1) else bits


def _tw_unpack_cookie(bigint: int) -> tuple[int, int, int, bool, int]:
    """textiowrapper_parse_cookie: _PyLong_AsByteArray into the struct's 21 bytes, unsigned, and each field a signed C
    integer of its width again."""
    if bigint < 0:
        raise OverflowError("can't convert negative int to unsigned")
    if bigint >> 168:
        raise OverflowError("int too big to convert")
    return (_tw_signed(bigint & 0xFFFFFFFFFFFFFFFF, 64), _tw_signed((bigint >> 64) & 0xFFFFFFFF, 32), _tw_signed((bigint >> 96) & 0xFFFFFFFF, 32),
            ((bigint >> 160) & 0xFF) != 0, _tw_signed((bigint >> 128) & 0xFFFFFFFF, 32))


def _tw_set_newline(self: TextIOWrapper, newline: str | None) -> None:   # what __init__ keeps of newline: readnl, readuniversal, readtranslate, writetranslate, writenl
    self._r_readnl = newline
    self._q_readuniversal = newline is None or newline == ""
    self._p_readtranslate = newline is None
    self._x_writetranslate = newline is None or newline != ""
    self._y_writenl = None
    if not self._q_readuniversal and newline is not None and newline != "\n":
        self._y_writenl = newline


def _tw_decoder_setstate(self: TextIOWrapper, start_pos: int, dec_flags: int) -> None:
    """_textiowrapper_decoder_setstate: at the start of the stream the decoder is reset, not given (b"", 0), for the codecs whose
    state at the start is not that (UTF-16's BOM); IncrementalNewlineDecoder's reset also forgets the newlines seen."""
    if start_pos == 0 and dec_flags == 0:
        self._h_decoder.reset()  # type: ignore[attr-defined]
    else:
        self._h_decoder.setstate((b"", dec_flags))  # type: ignore[attr-defined]


# textio.c's encodefuncs: a codec that names itself one of these is encoded by the C's own function for it, and its
# incremental encoder is never asked. Two of them write something else than the encoder would: away from the start of a
# stream UTF-16 and UTF-32 have no byte-order mark and the machine's byte order, whatever the encoder's state, and a stream
# that cannot seek is never at its start (RL-531)
_ENCODEFUNCS = ("ascii", "iso8859-1", "utf-8", "utf-16-be", "utf-16-le", "utf-16", "utf-32-be", "utf-32-le", "utf-32")
_NATIVE_ORDER = "-le" if bytes.__getitem__(str.encode("a", "utf-16"), slice(2, 3)) == b"a" else "-be"


def _tw_encodefunc(codec_info: object) -> object:   # the end of _textiowrapper_set_encoder
    name = getattr(codec_info, "name", None)
    if issubclass(type(name), str):              # PyUnicode_Check: the type, whatever __class__ says
        for known in _ENCODEFUNCS:
            if str.__eq__(name, known):
                return known
    return None


_ASCII_COMPATIBLE = ("ascii", "iso8859-1", "utf-8")   # is_asciicompat_encoding


def _tw_encode(self: TextIOWrapper, text: str) -> object:   # the stream's encodefunc
    name = self._zz_encodefunc
    if not self._s_encoding_start_of_stream and (name == "utf-16" or name == "utf-32"):
        name = name + _NATIVE_ORDER                # utf16le_encode: no mark, and a failure names utf-16-le
    self._s_encoding_start_of_stream = False       # also when the encoding fails: the C sets it before it looks
    return str.encode(text, name, self._t_errors)  # type: ignore[arg-type]


def _tw_encoder_reset(self: TextIOWrapper, start_of_stream: bool) -> None:   # _textiowrapper_encoder_reset
    if start_of_stream:
        self._i_encoder.reset()  # type: ignore[attr-defined]
        self._s_encoding_start_of_stream = True
    else:
        self._i_encoder.setstate(0)  # type: ignore[attr-defined]
        self._s_encoding_start_of_stream = False


def _tw_optional_bool(value: object, default: bool) -> bool:   # convert_optional_bool: None keeps it, else PyLong_AsLong != 0
    if value is None:
        return default
    out = _number_index(value)
    if out > _SSIZE_MAX or out < _SSIZE_MIN:
        raise OverflowError("Python int too large to convert to C long")
    return out != 0


def _tw_set_decoder(self: TextIOWrapper, codec_info: object, errors: str) -> None:   # _textiowrapper_set_decoder
    if not self._c_buffer.readable():  # type: ignore[attr-defined]
        return
    self._h_decoder = None
    self._h_decoder = codec_info.incrementaldecoder(errors)  # type: ignore[attr-defined]
    if self._q_readuniversal:
        self._h_decoder = IncrementalNewlineDecoder(self._h_decoder, self._p_readtranslate)


def _tw_set_encoder(self: TextIOWrapper, codec_info: object, errors: str) -> None:   # _textiowrapper_set_encoder
    if not self._c_buffer.writable():  # type: ignore[attr-defined]
        return
    self._i_encoder = None
    self._zz_encodefunc = None
    self._i_encoder = codec_info.incrementalencoder(errors)  # type: ignore[attr-defined]
    self._zz_encodefunc = _tw_encodefunc(codec_info)


def _tw_fix_encoder_state(self: TextIOWrapper) -> None:   # _textiowrapper_fix_encoder_state
    if not self._u_seekable or self._i_encoder is None:
        return
    self._s_encoding_start_of_stream = True
    cookie = self._c_buffer.tell()  # type: ignore[attr-defined]
    if not cookie == 0:
        self._s_encoding_start_of_stream = False
        self._i_encoder.setstate(0)  # type: ignore[attr-defined]


def _tw_change_encoding(self: TextIOWrapper, encoding: object, errors: object, newline_changed: bool) -> None:
    """textiowrapper_change_encoding: the settings not given are the stream's own; "locale" is the locale's encoding (UTF-8,
    D-15); a new decoder and encoder from the codec, then the names, then the encoder's state."""
    if encoding is None and errors is None and not newline_changed:
        return
    if encoding is None:
        encoding = self._d_encoding
        if errors is None:
            errors = self._t_errors
    else:
        if str.__eq__(encoding, "locale"):  # type: ignore[arg-type]
            encoding = "UTF-8"
        if errors is None:
            errors = "strict"
    c_encoding = _c_string(encoding, "reconfigure() argument 'encoding'")
    c_errors = _c_string(errors, "reconfigure() argument 'errors'")
    codec_info = _io_call("lookup_text", c_encoding)
    _tw_set_decoder(self, codec_info, c_errors)
    _tw_set_encoder(self, codec_info, c_errors)
    self._d_encoding = encoding
    self._t_errors = errors
    _tw_fix_encoder_state(self)


class TextIOWrapper(_TextIOBase):
    # in textiowrapper_clear's order, which is the order an object lets go of them: the buffer, the encoding, the encoder, the
    # decoder, readnl, the decoded characters, the pending bytes, the snapshot, errors, the cached raw stream (RL-819)
    __slots__ = ("_a_ok", "_b_detached", "_c_buffer", "_d_encoding", "_e_chunk_size", "_f_telling", "_g_has_read1", "_i_encoder", "_h_decoder",
                 "_r_readnl", "_j_decoded_chars", "_k_decoded_chars_used", "_l_b2cratio", "_n_pending", "_o_pending_count", "_m_snapshot",
                 "_p_readtranslate", "_q_readuniversal", "_s_encoding_start_of_stream", "_t_errors", "_ta_raw", "_u_seekable", "_v_line_buffering",
                 "_w_write_through", "_x_writetranslate", "_y_writenl", "_z_in_repr", "_zz_encodefunc", "_finalizing")
    __boolean__ = ("_finalizing",)               # a Py_T_BOOL member

    def __alloc__(self) -> None:                 # the struct as tp_alloc leaves it: the type has no __new__ of its own
        self._a_ok = False
        self._b_detached = False
        self._c_buffer = _ABSENT
        self._ta_raw = None
        self._d_encoding = None
        self._e_chunk_size = 8192
        self._f_telling = False
        self._g_has_read1 = False
        self._h_decoder = None
        self._i_encoder = None
        self._j_decoded_chars = None
        self._k_decoded_chars_used = 0
        self._l_b2cratio = 0.0
        self._m_snapshot = None
        self._n_pending = None
        self._o_pending_count = 0
        self._p_readtranslate = False
        self._q_readuniversal = False
        self._r_readnl = None
        self._s_encoding_start_of_stream = False
        self._t_errors = None
        self._u_seekable = False
        self._v_line_buffering = False
        self._w_write_through = False
        self._x_writetranslate = False
        self._y_writenl = None
        self._z_in_repr = False
        self._zz_encodefunc = None
        self._finalizing = False

    def __init__(*args: object, **kwds: object) -> None:  # noqa: N805
        self: TextIOWrapper = args[0]  # type: ignore[assignment]
        buffer, encoding, errors, newline, line_buffering, write_through = _unpack(
            "TextIOWrapper", args[1:], kwds, ("buffer", "encoding", "errors", "newline", "line_buffering", "write_through"), 1, 6)
        if encoding is _ABSENT or encoding is None:
            encoding = None
        elif not issubclass(type(encoding), str):
            raise TypeError("TextIOWrapper() argument 'encoding' must be str or None, not " + _tp_name(encoding))
        else:
            encoding = _c_string(encoding, "TextIOWrapper() argument 'encoding'")
        if newline is _ABSENT or newline is None:
            newline = None
        elif not issubclass(type(newline), str):
            raise TypeError("TextIOWrapper() argument 'newline' must be str or None, not " + _tp_name(newline))
        else:
            newline = _c_string(newline, "TextIOWrapper() argument 'newline'")
        line_buffering = line_buffering is not _ABSENT and (True if line_buffering else False)
        write_through = write_through is not _ABSENT and (True if write_through else False)
        self._a_ok = False
        self._b_detached = False
        # `errors` is checked by the function itself, after it has said the object is not initialised: the clinic converts
        # the other arguments before (RL-824)
        if errors is _ABSENT or errors is None:
            errors = "strict"
        elif not issubclass(type(errors), str):
            raise TypeError("TextIOWrapper() argument 'errors' must be str or None, not " + bytes.decode(str.encode(_tp_name(errors), "utf-8")[:50], "utf-8", "ignore"))
        else:
            _c_string(errors, "TextIOWrapper() argument 'errors'")   # checked as a C string; the object is kept as it was given
        _tw_validate_newline(newline)
        # the C clears what an earlier __init__ left, in this order: buffer, encoding, encoder, decoder, readnl, decoded chars,
        # pending bytes, snapshot, errors, the cached raw stream; then the counts and the ratio (A13 #3, RL-819)
        self._c_buffer = _ABSENT
        self._d_encoding = None
        self._i_encoder = None
        self._h_decoder = None
        self._r_readnl = None
        self._j_decoded_chars = None
        self._n_pending = None
        self._m_snapshot = None
        self._t_errors = None
        self._ta_raw = None
        self._k_decoded_chars_used = 0
        self._o_pending_count = 0
        self._zz_encodefunc = None
        self._l_b2cratio = 0.0
        if encoding is None:
            encoding = "utf-8"                   # _Py_GetLocaleEncoding in UTF-8 mode (D-15)
        elif encoding == "locale":
            encoding = "UTF-8"
        codec_info = _io_call("lookup_text", encoding)
        self._d_encoding = encoding
        self._t_errors = errors
        self._e_chunk_size = 8192
        self._v_line_buffering = line_buffering
        self._w_write_through = write_through
        _tw_set_newline(self, newline)
        self._c_buffer = buffer
        if buffer.readable():  # type: ignore[attr-defined]
            self._h_decoder = codec_info.incrementaldecoder(errors)
            if self._q_readuniversal:
                self._h_decoder = IncrementalNewlineDecoder(self._h_decoder, self._p_readtranslate)
        if buffer.writable():  # type: ignore[attr-defined]
            self._i_encoder = codec_info.incrementalencoder(errors)
            self._zz_encodefunc = _tw_encodefunc(codec_info)
        # "Cache the raw FileIO object to speed up 'closed' checks": an exact buffered stream over an exact FileIO. The
        # wrapper holds it from here on, past detach(), and asks it, not the buffer, whether the file is closed (RL-832)
        kind = type(buffer)
        if kind is BufferedReader or kind is BufferedWriter or kind is BufferedRandom:
            raw = _optional_attr(buffer, "raw")
            if raw is not _ABSENT and type(raw) is FileIO:
                self._ta_raw = raw
            del raw
        self._u_seekable = self._f_telling = True if buffer.seekable() else False  # type: ignore[attr-defined]
        self._g_has_read1 = hasattr(buffer, "read1")
        self._s_encoding_start_of_stream = False
        if self._u_seekable and self._i_encoder is not None:
            cookie = buffer.tell()  # type: ignore[attr-defined]
            if cookie == 0:
                self._s_encoding_start_of_stream = True
            else:
                self._i_encoder.setstate(0)
        self._a_ok = True

    def detach(*args: object, **kwds: object) -> object:  # noqa: N805
        _noargs("TextIOWrapper.detach", args, kwds)
        self: TextIOWrapper = args[0]  # type: ignore[assignment]
        self.flush()  # type: ignore[attr-defined]
        buffer = _tw_buffer(self)                # "_PyFile_Flush could detach before returning"
        self._c_buffer = _ABSENT
        self._b_detached = True
        return buffer

    def reconfigure(*args: object, **kwds: object) -> None:  # noqa: N805
        """_io_TextIOWrapper_reconfigure_impl (the author's decision of 2026-12-03 on RL-1147): the arguments' types, the
        refusal once something is read, the newline, the two flags, a flush, then the newline and the encoding set."""
        self: TextIOWrapper = args[0]  # type: ignore[assignment]
        encoding, errors, newline_obj, line_buffering_obj, write_through_obj = _unpack(
            "reconfigure", args[1:], kwds, ("encoding", "errors", "newline", "line_buffering", "write_through"), 0, 0)
        encoding = None if encoding is _ABSENT else encoding
        errors = None if errors is _ABSENT else errors
        line_buffering_obj = None if line_buffering_obj is _ABSENT else line_buffering_obj
        write_through_obj = None if write_through_obj is _ABSENT else write_through_obj
        if encoding is not None and not issubclass(type(encoding), str):
            raise TypeError("reconfigure() argument 'encoding' must be str or None, not " + _tp_name(encoding))
        if errors is not None and not issubclass(type(errors), str):
            raise TypeError("reconfigure() argument 'errors' must be str or None, not " + _tp_name(errors))
        if newline_obj is not _ABSENT and newline_obj is not None and not issubclass(type(newline_obj), str):
            raise TypeError("reconfigure() argument 'newline' must be str or None, not " + _tp_name(newline_obj))
        if self._j_decoded_chars is not None:     # something is in the read buffer
            if encoding is not None or errors is not None or newline_obj is not _ABSENT:
                _unsupported("It is not possible to set the encoding or newline of stream after the first read")
        newline: str | None = None
        if newline_obj is not _ABSENT and newline_obj is not None:
            newline = _c_string(newline_obj, "reconfigure() argument 'newline'")
            _tw_validate_newline(newline)
        line_buffering = _tw_optional_bool(line_buffering_obj, self._v_line_buffering)
        write_through = _tw_optional_bool(write_through_obj, self._w_write_through)
        self.flush()  # type: ignore[attr-defined]  # _PyFile_Flush
        self._l_b2cratio = 0.0
        if newline_obj is not _ABSENT:
            _tw_set_newline(self, newline)
        _tw_change_encoding(self, encoding, errors, newline_obj is not _ABSENT)
        self._v_line_buffering = line_buffering
        self._w_write_through = write_through

    def write(*args: object, **kwds: object) -> int:  # noqa: N805
        text = _one("TextIOWrapper.write", args, kwds)
        self: TextIOWrapper = args[0]  # type: ignore[assignment]
        if not issubclass(type(text), str):
            raise TypeError("write() argument must be str, not " + _tp_name(text))
        _tw_check_attached(self)
        _tw_check_closed(self)
        if self._i_encoder is None:
            _unsupported("not writable")
        textlen = str.__len__(text)
        haslf = False
        if (self._x_writetranslate and self._y_writenl is not None) or self._v_line_buffering:
            if str.find(text, "\n") != -1:
                haslf = True
        if haslf and self._x_writetranslate and self._y_writenl is not None:
            text = text.replace("\n", self._y_writenl)   # _PyObject_CallMethod(text, "replace", ...): the text's own method
        text_needflush = self._w_write_through
        needflush = self._v_line_buffering and (haslf or str.find(text, "\r") != -1)
        b: object
        if self._zz_encodefunc is not None:
            # a short ASCII text under an encoding that keeps ASCII is kept itself until the flush (bpo-43260)
            if str.isascii(text) and str.__len__(text) <= self._e_chunk_size and self._zz_encodefunc in _ASCII_COMPATIBLE:
                b = text
                self._s_encoding_start_of_stream = False
            else:
                b = _tw_encode(self, text)
        else:
            b = self._i_encoder.encode(text)  # type: ignore[attr-defined]
        if b is not text and not issubclass(type(b), bytes):
            raise TypeError("encoder should return a bytes object, not '" + _tp_name(b) + "'")
        bytes_len = str.__len__(b) if b is text else bytes.__len__(b)  # type: ignore[arg-type]
        if bytes_len >= self._e_chunk_size:
            while self._n_pending is not None:
                _tw_writeflush(self)
        if bytes_len > 0:
            if self._n_pending is None:
                self._n_pending = [b]
            else:
                self._n_pending.append(b)
            self._o_pending_count += bytes_len
        if self._o_pending_count >= self._e_chunk_size or needflush or text_needflush:
            _tw_writeflush(self)
        if needflush:
            self._c_buffer.flush()  # type: ignore[attr-defined]
        if self._m_snapshot is not None:
            _tw_set_decoded_chars(self, None)
            self._m_snapshot = None
        if self._h_decoder is not None:
            self._h_decoder.reset()  # type: ignore[attr-defined]
        return textlen

    def read(*args: object, **kwds: object) -> str:  # noqa: N805
        n = _positional("read", "TextIOWrapper.read", args, kwds, 0, 1)
        self: TextIOWrapper = args[0]  # type: ignore[assignment]
        size = _ssize_or_none(args[1]) if n else -1
        _tw_check_attached(self)
        _tw_check_closed(self)
        if self._h_decoder is None:
            _unsupported("not readable")
        _tw_writeflush(self)
        if size < 0:
            data = self._c_buffer.read()  # type: ignore[attr-defined]
            if data is None:
                raise BlockingIOError("Read returned None.")
            decoded = _tw_decode(self._h_decoder, data, True)   # whatever read() gave: the decoder says what it takes (RL-717)
            result = _tw_get_decoded_chars(self, -1)
            if str.__len__(result) == 0:         # PyUnicode_AppendAndDel: an empty left is replaced by the right object itself,
                result = decoded                 # an empty right leaves the left, and the rest is the characters of both (RL-718)
            elif str.__len__(decoded) > 0:
                result = str.__add__(_own_data(result), _own_data(decoded))
            if self._m_snapshot is not None:
                _tw_set_decoded_chars(self, None)
                self._m_snapshot = None
            return result
        remaining = size
        chunks: list[str] = []
        result = _tw_get_decoded_chars(self, size)
        remaining -= str.__len__(result)
        joined = False                           # the C's `chunks != NULL`: a chunk was read, so the result is a join of the pieces,
        while remaining > 0:                     # a plain str even where one piece is all of it (RL-718)
            try:
                res = _tw_read_chunk(self, remaining)
            except OSError as e:
                failed = e
            else:
                if not res:                      # the end of the file
                    break
                joined = True
                if str.__len__(result) > 0:
                    chunks.append(result)
                result = _tw_get_decoded_chars(self, remaining)
                remaining -= str.__len__(result)
                continue
            _interrupted(failed)                 # "if (_PyIO_trap_eintr()) continue;" (RL-656), after the handler (RL-871)
            del failed
        if joined:
            chunks.append(result)
            return "".join(chunks)
        return result

    def readline(*args: object, **kwds: object) -> str:  # noqa: N805
        n = _positional("readline", "TextIOWrapper.readline", args, kwds, 0, 1)
        self: TextIOWrapper = args[0]  # type: ignore[assignment]
        size = _ssize(args[1]) if n else -1
        _tw_check_attached(self)
        return _tw_readline(self, size)

    def flush(*args: object, **kwds: object) -> object:  # noqa: N805
        _noargs("TextIOWrapper.flush", args, kwds)
        self: TextIOWrapper = args[0]  # type: ignore[assignment]
        _tw_check_attached(self)
        _tw_check_closed(self)
        self._f_telling = self._u_seekable
        _tw_writeflush(self)
        return self._c_buffer.flush()  # type: ignore[attr-defined]

    def close(*args: object, **kwds: object) -> object:  # noqa: N805
        _noargs("TextIOWrapper.close", args, kwds)
        self: TextIOWrapper = args[0]  # type: ignore[assignment]
        _tw_check_attached(self)
        if getattr(self._c_buffer, "closed"):  # noqa: B009
            return None
        if self._b_detached:
            return None
        if self._finalizing:
            try:
                self._c_buffer._dealloc_warn(self)  # type: ignore[attr-defined]
            except BaseException:  # noqa: BLE001, S110
                pass
        exc: BaseException | None = None
        try:
            self.flush()  # type: ignore[attr-defined]
        except BaseException as e:  # noqa: BLE001
            exc = e
        try:
            res = self._c_buffer.close()  # type: ignore[attr-defined]
        except BaseException as e:
            if exc is not None:
                _set_context(e, exc)             # _PyErr_ChainExceptions1: the first failure is the second's context, no cause (RL-472, RL-759)
            raise
        if exc is not None:
            raise exc
        return res

    def fileno(*args: object, **kwds: object) -> object:  # noqa: N805
        _noargs("TextIOWrapper.fileno", args, kwds)
        return _tw_buffer(args[0]).fileno()  # type: ignore[arg-type, attr-defined]  # buffer_callmethod_noargs

    def seekable(*args: object, **kwds: object) -> object:  # noqa: N805
        _noargs("TextIOWrapper.seekable", args, kwds)
        return _tw_buffer(args[0]).seekable()  # type: ignore[arg-type, attr-defined]  # buffer_callmethod_noargs

    def readable(*args: object, **kwds: object) -> object:  # noqa: N805
        _noargs("TextIOWrapper.readable", args, kwds)
        return _tw_buffer(args[0]).readable()  # type: ignore[arg-type, attr-defined]  # buffer_callmethod_noargs

    def writable(*args: object, **kwds: object) -> object:  # noqa: N805
        _noargs("TextIOWrapper.writable", args, kwds)
        return _tw_buffer(args[0]).writable()  # type: ignore[arg-type, attr-defined]  # buffer_callmethod_noargs

    def isatty(*args: object, **kwds: object) -> object:  # noqa: N805
        _noargs("TextIOWrapper.isatty", args, kwds)
        return _tw_buffer(args[0]).isatty()  # type: ignore[arg-type, attr-defined]  # buffer_callmethod_noargs

    def truncate(*args: object, **kwds: object) -> object:  # noqa: N805
        n = _positional("truncate", "TextIOWrapper.truncate", args, kwds, 0, 1)
        self: TextIOWrapper = args[0]  # type: ignore[assignment]
        pos = args[1] if n else None
        _tw_check_attached(self)
        self.flush()  # type: ignore[attr-defined]
        return self._c_buffer.truncate(pos)  # type: ignore[attr-defined]

    def seek(*args: object, **kwds: object) -> object:  # noqa: N805
        n = _positional("seek", "TextIOWrapper.seek", args, kwds, 1, 2)
        self: TextIOWrapper = args[0]  # type: ignore[assignment]
        cookie_obj = args[1]
        whence = _int(args[2]) if n > 1 else 0
        _tw_check_attached(self)
        _tw_check_closed(self)
        if not self._u_seekable:
            _unsupported("underlying stream is not seekable")
        if whence == 1:
            if cookie_obj != 0:
                _unsupported("can't do nonzero cur-relative seeks")
            cookie_obj = self.tell()  # type: ignore[attr-defined]
            whence = 0
        elif whence == 2:
            if cookie_obj != 0:
                _unsupported("can't do nonzero end-relative seeks")
            self.flush()  # type: ignore[attr-defined]
            _tw_set_decoded_chars(self, None)
            self._m_snapshot = None
            if self._h_decoder is not None:
                self._h_decoder.reset()  # type: ignore[attr-defined]
            res = self._c_buffer.seek(0, 2)  # type: ignore[attr-defined]
            if self._i_encoder is not None:
                _tw_encoder_reset(self, res == 0)
            return res
        elif whence != 0:
            raise ValueError("invalid whence (" + str(whence) + ", should be 0, 1 or 2)")
        if cookie_obj < 0:  # type: ignore[operator]
            raise ValueError("negative seek position " + _repr_text(cookie_obj))
        self.flush()  # type: ignore[attr-defined]
        cookie = int(cookie_obj)  # type: ignore[call-overload]  # textiowrapper_parse_cookie: PyNumber_Long, which calls the __int__ of an int's subclass (RL-669)
        start_pos, dec_flags, bytes_to_feed, need_eof, chars_to_skip = _tw_unpack_cookie(cookie)
        self._c_buffer.seek(start_pos)  # type: ignore[attr-defined]
        _tw_set_decoded_chars(self, None)
        self._m_snapshot = None
        if self._h_decoder is not None:
            _tw_decoder_setstate(self, start_pos, dec_flags)
        if chars_to_skip:
            input_chunk = self._c_buffer.read(bytes_to_feed)  # type: ignore[attr-defined]
            if not issubclass(type(input_chunk), bytes):
                raise TypeError("underlying read() should have returned a bytes object, not '" + _tp_name(input_chunk) + "'")
            self._m_snapshot = (dec_flags, input_chunk)
            decoded = self._h_decoder.decode(input_chunk, True if need_eof else False)  # type: ignore[attr-defined]
            if not issubclass(type(decoded), str):
                raise TypeError("decoder should return a string result, not '" + _tp_name(decoded) + "'")
            _tw_set_decoded_chars(self, decoded)
            if str.__len__(decoded) < chars_to_skip:
                raise OSError("can't restore logical file position")
            self._k_decoded_chars_used = chars_to_skip
        else:
            self._m_snapshot = (dec_flags, b"")
        if self._i_encoder is not None:
            _tw_encoder_reset(self, start_pos == 0 and dec_flags == 0)
        return cookie_obj

    def tell(*args: object, **kwds: object) -> object:  # noqa: N805
        _noargs("TextIOWrapper.tell", args, kwds)
        self: TextIOWrapper = args[0]  # type: ignore[assignment]
        _tw_check_attached(self)
        _tw_check_closed(self)
        if not self._u_seekable:
            _unsupported("underlying stream is not seekable")
        if not self._f_telling:
            raise OSError("telling position disabled by next() call")
        _tw_writeflush(self)
        self.flush()  # type: ignore[attr-defined]
        posobj = self._c_buffer.tell()  # type: ignore[attr-defined]
        if self._h_decoder is None or self._m_snapshot is None:
            return posobj
        position = _off(posobj)                  # PyLong_AsLongLong
        # the snapshot's flag is the object the decoder gave: "iO" makes a C int of it here, and from here on the C has
        # that int alone; the bytes are read where they lie (PyBytes_AS_STRING), whatever class they are of (RL-737)
        dec_flags = _int(tuple.__getitem__(self._m_snapshot, 0))
        next_input = _own_data(tuple.__getitem__(self._m_snapshot, 1))
        position -= bytes.__len__(next_input)
        chars_to_skip = self._k_decoded_chars_used
        if chars_to_skip == 0:
            return _tw_pack_cookie(position, dec_flags)
        decoder = self._h_decoder
        saved_state = decoder.getstate()  # type: ignore[attr-defined]
        failed: BaseException | None = None
        try:
            cookie = _tw_tell_cookie(self, position, dec_flags, next_input, chars_to_skip)
        except BaseException as e:  # noqa: BLE001
            failed = e
        if failed is not None:
            # "fail:": the C takes the pending error, gives the decoder its state back and chains (_PyErr_ChainExceptions1):
            # setstate runs with the error pending, not handled, and what it raises has the error as its context (RL-742)
            second: BaseException | None = None
            try:
                decoder.setstate(saved_state)  # type: ignore[attr-defined]
            except BaseException as e:  # noqa: BLE001
                second = e
            if second is not None:
                _set_context(second, failed)
                _raise_as_is(second)
            _raise_as_is(failed)
        decoder.setstate(saved_state)  # type: ignore[attr-defined]
        return cookie

    def __next__(*args: object, **kwds: object) -> str:  # noqa: N805
        _noargs("TextIOWrapper.__next__", args, kwds)
        self: TextIOWrapper = args[0]  # type: ignore[assignment]
        _tw_check_attached(self)
        self._f_telling = False
        if type(self) is TextIOWrapper:
            line = _tw_readline(self, -1)
        else:
            line = self.readline()  # type: ignore[attr-defined]
            if not issubclass(type(line), str):
                raise OSError("readline() should have returned a str object, not '" + _tp_name(line) + "'")
        if str.__len__(line) == 0:
            self._m_snapshot = None
            self._f_telling = self._u_seekable
            raise StopIteration
        return line

    def __getstate__(*args: object, **kwds: object) -> object:  # noqa: N805
        _noargs("TextIOWrapper.__getstate__", args, kwds)
        raise TypeError("cannot pickle '" + _type_name(args[0]) + "' instances")

    def __repr__(self) -> str:
        type_name = _cut_name(_tp_name(self), 100)
        if not self._a_ok:
            raise ValueError("I/O operation on uninitialized object")
        if self._z_in_repr:
            raise RuntimeError("reentrant call inside " + type_name + ".__repr__")
        self._z_in_repr = True
        try:
            parts = ["<" + type_name]
            try:
                nameobj = getattr(self, "name")  # noqa: B009
            except (AttributeError, ValueError):
                nameobj = _ABSENT
            if nameobj is not _ABSENT:
                parts.append(" name=" + _repr_text(nameobj))
            modeobj = _optional_attr(self, "mode")
            if modeobj is not _ABSENT:
                parts.append(" mode=" + _repr_text(modeobj))
            parts.append(" encoding=" + _repr_text(self._d_encoding) + ">")
            return "".join(parts)
        finally:
            self._z_in_repr = False

    @property
    def encoding(self) -> object:                # a member of the struct: what is there, for a stream that was never initialised
        return self._d_encoding                  # (None) or is detached too; line_buffering and write_through the same

    @property
    def errors(self) -> object:                  # CHECK_INITIALIZED alone: a detached stream still says
        if not self._a_ok:
            raise ValueError("I/O operation on uninitialized object")
        return self._t_errors

    @property
    def line_buffering(self) -> bool:
        return self._v_line_buffering

    @property
    def write_through(self) -> bool:
        return self._w_write_through

    @property
    def buffer(self) -> object:
        return _tw_buffer(self)

    @property
    def closed(self) -> object:
        if not self._a_ok:                       # "If partially constructed or deconstructed, return that the underlying
            return True                          # buffer is closed."
        return getattr(_tw_buffer(self), "closed")  # noqa: B009  # buffer_getattr

    @property
    def name(self) -> object:
        return getattr(_tw_buffer(self), "name")  # noqa: B009  # buffer_getattr

    @property
    def newlines(self) -> object:
        _tw_check_attached(self)
        if self._h_decoder is None or type(self._h_decoder) is not IncrementalNewlineDecoder:
            return None
        return self._h_decoder.newlines

    @property
    def _CHUNK_SIZE(self) -> int:  # noqa: N802
        _tw_check_attached(self)
        return self._e_chunk_size

    @_CHUNK_SIZE.setter
    def _CHUNK_SIZE(self, value: object) -> None:  # noqa: N802
        _tw_check_attached(self)
        if value is _ABSENT:
            raise AttributeError("cannot delete attribute")
        n = _off_t(value)
        if n <= 0:
            raise ValueError("a strictly positive integer is required")
        self._e_chunk_size = n


# ---- StringIO (stringio.c) ----

def _sio_check(self: StringIO) -> None:
    if not self._a_ok:
        raise ValueError("I/O operation on uninitialized object")
    if self._b_closed:
        raise ValueError("I/O operation on closed file")


def _sio_text(self: StringIO) -> str:            # realize(): the pieces written at the end, joined once
    parts = self._j_parts
    if parts:
        self._d_text = self._d_text + "".join(parts)
        self._j_parts = []
        self._k_pending = 0
    return self._d_text


def _sio_write_str(self: StringIO, obj: str) -> None:   # write_str
    decoded: str = _nl_decode(self._c_decoder, obj, True) if self._c_decoder is not None else obj
    if type(decoded) is not str:                 # the C copies code points: a subclass's +, slicing and replace are not asked (review F17 #4)
        decoded = str.__str__(decoded)
    if self._h_writenl is not None:
        decoded = decoded.replace("\n", self._h_writenl)
    length = str.__len__(decoded)
    if self._e_pos > _SSIZE_MAX - length:
        raise OverflowError("new position too large")
    if self._e_pos == str.__len__(self._d_text) + self._k_pending:
        # STATE_ACCUMULATING: a write at the end is kept as a piece until something reads the text (RL-1144)
        list.append(self._j_parts, decoded)
        self._k_pending += length
        self._e_pos += length
        return
    text = _sio_text(self)
    size = str.__len__(text)
    if self._e_pos > size:
        text = text + "\0" * (self._e_pos - size)
    self._d_text = text[:self._e_pos] + decoded + text[self._e_pos + length:]
    self._e_pos += length


def _sio_readline(self: StringIO, limit: int) -> str:   # _stringio_readline
    size = str.__len__(_sio_text(self))
    if self._e_pos >= size:
        return ""
    if limit < 0 or limit > size - self._e_pos:
        limit = size - self._e_pos
    end = self._e_pos + limit                    # the C puts a NUL at `end` for the search: a '\r' there ends the line
    found, _consumed = _find_line_ending(self._g_readtranslate, self._f_readuniversal, self._i_readnl, self._d_text, self._e_pos, end, "")
    if found < 0:
        found = limit
    out = self._d_text[self._e_pos:self._e_pos + found]
    self._e_pos += found
    return out


class StringIO(_TextIOBase):
    __slots__ = ("_a_ok", "_b_closed", "_c_decoder", "_d_text", "_e_pos", "_f_readuniversal", "_g_readtranslate", "_h_writenl", "_i_readnl",
                 "_j_parts", "_k_pending")
    # stringio_dealloc: what it holds and its dict (stringio_clear), then the weak references
    __release__ = ("_a_ok", "_b_closed", "_c_decoder", "_d_text", "_e_pos", "_f_readuniversal", "_g_readtranslate", "_h_writenl", "_i_readnl",
                   "_j_parts", "_k_pending", "__dict__", "__weakref__")

    def __new__(cls, *args: object, **kwds: object) -> StringIO:
        self: StringIO = _bella_new_instance(cls)
        self._a_ok = False
        self._b_closed = False
        self._c_decoder = None
        self._d_text = ""
        self._e_pos = 0
        self._f_readuniversal = False
        self._g_readtranslate = False
        self._h_writenl = None
        self._i_readnl = None
        self._j_parts = []
        self._k_pending = 0
        return self

    def __init__(*args: object, **kwds: object) -> None:  # noqa: N805
        self: StringIO = args[0]  # type: ignore[assignment]
        value, newline_obj = _unpack("StringIO", args[1:], kwds, ("initial_value", "newline"), 0, 2)
        newline: str | None = "\n"
        if newline_obj is None:
            newline = None
        elif newline_obj is not _ABSENT:
            if not issubclass(type(newline_obj), str):
                raise TypeError("newline must be str or None, not " + _tp_name(newline_obj))
            str.encode(newline_obj, "utf-8")
            newline = str.__str__(newline_obj)   # PyUnicode_AsUTF8, then PyUnicode_FromString: the text, an exact str
            cut = str.find(newline, "\0")
            if cut >= 0:
                newline = newline[:cut]
        if newline is not None and newline != "" and newline != "\n" and newline != "\r" and newline != "\r\n":
            raise ValueError("illegal newline value: " + _repr_text(newline_obj))
        if value is not _ABSENT and value is not None and not issubclass(type(value), str):
            raise TypeError("initial_value must be str or None, not " + _tp_name(value))
        self._a_ok = False
        self._i_readnl = newline
        self._f_readuniversal = newline is None or newline == ""
        self._g_readtranslate = newline is None
        self._h_writenl = newline if newline is not None and newline[:1] == "\r" else None
        self._c_decoder = IncrementalNewlineDecoder(None, self._g_readtranslate) if self._f_readuniversal else None
        self._d_text = ""
        self._j_parts = []
        self._k_pending = 0
        self._e_pos = 0
        if value is not _ABSENT and value is not None and str.__len__(value) > 0:
            _sio_write_str(self, value)
        self._e_pos = 0
        self._b_closed = False
        self._a_ok = True

    def getvalue(*args: object, **kwds: object) -> str:  # noqa: N805
        _noargs("StringIO.getvalue", args, kwds)
        self: StringIO = args[0]  # type: ignore[assignment]
        _sio_check(self)
        return _sio_text(self)

    def tell(*args: object, **kwds: object) -> int:  # noqa: N805
        _noargs("StringIO.tell", args, kwds)
        self: StringIO = args[0]  # type: ignore[assignment]
        _sio_check(self)
        return self._e_pos

    def read(*args: object, **kwds: object) -> str:  # noqa: N805
        n = _positional("read", "StringIO.read", args, kwds, 0, 1)
        self: StringIO = args[0]  # type: ignore[assignment]
        size = _ssize_or_none(args[1]) if n else -1
        _sio_check(self)
        text = _sio_text(self)
        avail = str.__len__(text) - self._e_pos
        if size < 0 or size > avail:
            size = avail if avail > 0 else 0
        out = text[self._e_pos:self._e_pos + size]
        self._e_pos += size
        return out

    def readline(*args: object, **kwds: object) -> str:  # noqa: N805
        n = _positional("readline", "StringIO.readline", args, kwds, 0, 1)
        self: StringIO = args[0]  # type: ignore[assignment]
        size = _ssize_or_none(args[1]) if n else -1
        _sio_check(self)
        return _sio_readline(self, size)

    def __next__(*args: object, **kwds: object) -> str:  # noqa: N805
        _noargs("StringIO.__next__", args, kwds)
        self: StringIO = args[0]  # type: ignore[assignment]
        _sio_check(self)
        if type(self) is StringIO:
            line = _sio_readline(self, -1)
        else:
            line = self.readline()  # type: ignore[attr-defined]
            if not issubclass(type(line), str):
                raise OSError("readline() should have returned a str object, not '" + _tp_name(line) + "'")
        if str.__len__(line) == 0:
            raise StopIteration
        return line

    def truncate(*args: object, **kwds: object) -> int:  # noqa: N805
        n = _positional("truncate", "StringIO.truncate", args, kwds, 0, 1)
        self: StringIO = args[0]  # type: ignore[assignment]
        pos = args[1] if n else None
        _sio_check(self)
        if pos is None:
            size = self._e_pos
        else:
            size = _off(pos)
            if size < 0:
                raise ValueError("negative pos value " + str(size))
        text = _sio_text(self)
        if size < str.__len__(text):
            self._d_text = text[:size]
        return size

    def seek(*args: object, **kwds: object) -> int:  # noqa: N805
        n = _positional("seek", "StringIO.seek", args, kwds, 1, 2)
        self: StringIO = args[0]  # type: ignore[assignment]
        pos = _ssize(args[1])
        whence = _int(args[2]) if n > 1 else 0
        _sio_check(self)
        if whence != 0 and whence != 1 and whence != 2:
            raise ValueError("Invalid whence (" + str(whence) + ", should be 0, 1 or 2)")
        if pos < 0 and whence == 0:
            raise ValueError("Negative seek position " + str(pos))
        if whence != 0 and pos != 0:
            raise OSError("Can't do nonzero cur-relative seeks")
        if whence == 1:
            pos = self._e_pos
        elif whence == 2:
            pos = str.__len__(self._d_text) + self._k_pending   # string_size, the pieces included
        self._e_pos = pos
        return pos

    def write(*args: object, **kwds: object) -> int:  # noqa: N805
        obj = _one("StringIO.write", args, kwds)
        self: StringIO = args[0]  # type: ignore[assignment]
        if not self._a_ok:
            raise ValueError("I/O operation on uninitialized object")
        if not issubclass(type(obj), str):
            raise TypeError("string argument expected, got '" + _tp_name(obj) + "'")
        _sio_check(self)
        size = str.__len__(obj)
        if size > 0:
            _sio_write_str(self, obj)
        return size

    def close(*args: object, **kwds: object) -> None:  # noqa: N805
        _noargs("StringIO.close", args, kwds)
        self: StringIO = args[0]  # type: ignore[assignment]
        self._b_closed = True
        self._d_text = ""
        self._j_parts = []
        self._k_pending = 0

    def readable(*args: object, **kwds: object) -> bool:  # noqa: N805
        _noargs("StringIO.readable", args, kwds)
        _sio_check(args[0])  # type: ignore[arg-type]
        return True

    def writable(*args: object, **kwds: object) -> bool:  # noqa: N805
        _noargs("StringIO.writable", args, kwds)
        _sio_check(args[0])  # type: ignore[arg-type]
        return True

    def seekable(*args: object, **kwds: object) -> bool:  # noqa: N805
        _noargs("StringIO.seekable", args, kwds)
        _sio_check(args[0])  # type: ignore[arg-type]
        return True

    def __getstate__(*args: object, **kwds: object) -> tuple[object, ...]:  # noqa: N805
        _noargs("StringIO.__getstate__", args, kwds)
        self: StringIO = args[0]  # type: ignore[assignment]
        value = StringIO.getvalue(self)
        return value, self._i_readnl, self._e_pos, (dict(_own_dict(self)) if _has_dict(self) else None)

    def __setstate__(*args: object, **kwds: object) -> None:  # noqa: N805
        state = _one("StringIO.__setstate__", args, kwds)
        self: StringIO = args[0]  # type: ignore[assignment]
        if self._b_closed:                       # stringio_setstate: CHECK_CLOSED alone, before the state is looked at (RL-595); the
            raise ValueError("I/O operation on closed file")   # state initialises a stream copy.copy has only allocated (RL-764)
        if not issubclass(type(state), tuple) or tuple.__len__(state) < 4:
            raise TypeError(_tp_name(self) + ".__setstate__ argument should be 4-tuple, got " + _tp_name(state))
        StringIO.__init__(self, tuple.__getitem__(state, 0), tuple.__getitem__(state, 1))
        initial = tuple.__getitem__(state, 0)
        self._d_text = str.__str__(initial) if issubclass(type(initial), str) else ""  # type: ignore[arg-type]
        self._j_parts = []                       # the text as given: what __init__ wrote is replaced
        self._k_pending = 0
        position_obj = tuple.__getitem__(state, 2)
        if not issubclass(type(position_obj), int):
            raise TypeError("third item of state must be an integer, got " + _tp_name(position_obj))
        pos = _ssize(position_obj)
        if pos < 0:
            raise ValueError("position value cannot be negative")
        self._e_pos = pos
        d = tuple.__getitem__(state, 3)
        if d is not None:
            if not issubclass(type(d), dict):
                raise TypeError("fourth item of state should be a dict, got a " + _tp_name(d))
            if _has_dict(self):                  # stringio_setstate: as bytesio_setstate
                dict.update(_own_dict(self), d)
            else:
                _own_dict(self, d)

    @property
    def closed(self) -> bool:
        if not self._a_ok:
            raise ValueError("I/O operation on uninitialized object")
        return self._b_closed

    @property
    def line_buffering(self) -> bool:
        _sio_check(self)
        return False

    @property
    def newlines(self) -> object:
        _sio_check(self)
        if self._c_decoder is None:
            return None
        return self._c_decoder.newlines


# ---- open, open_code, text_encoding (_iomodule.c) ----

def open(*args: object, **kwds: object) -> object:  # noqa: A001
    file, mode, buffering, encoding, errors, newline, closefd, opener = _unpack(
        "open", args, kwds, ("file", "mode", "buffering", "encoding", "errors", "newline", "closefd", "opener"), 1, 8)
    if mode is _ABSENT:
        mode = "r"
    elif not issubclass(type(mode), str):
        raise TypeError("open() argument 'mode' must be str, not " + _tp_name(mode))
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
        raise TypeError("open_code() argument 'path' must be str, not " + _tp_name(path))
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


