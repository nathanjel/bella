"""memoryview, in Python (Objects/memoryobject.c), as far as phase 1 has it (the author's decisions of 2026-11-14, 2026-11-24 and
2026-11-28: Questions 40 and 62): one-dimensional views of octets over bytes and bytearray, and views of views, in the
formats of one octet (`B`, `b`, `c`, each with or without `@`). What else CPython's type has (other formats and shapes,
the buffer protocol of a program's own classes) stops by name.

A view does not hold its object: it holds a managed buffer, the one hold on the object's octets that every view made of it
shares, and the hold ends when the last view holding it is released or dies (refmodel/objects.py, "Buffers"). While it lasts
a bytearray cannot change its size, which is what lets the runtime read a contiguous view's octets where they are.

It runs as `builtins`, after builtins.py has made staticmethod (a class with a __new__ of its own needs it)."""

__all__ = ["memoryview"]
__hidden_classes__ = ["memory_iterator"]         # a type of the builtins that is no name of theirs

try:
    _bella_new_instance                          # noqa: B018  # tp_alloc: this type's __new__ makes its instance
    _bella_export                                # noqa: B018  # a bytearray's ob_exports, up or down (bytearray_getbuffer, bytearray_releasebuffer)
    _number_index                                # noqa: B018  # PyNumber_Index
    _has_slot                                    # noqa: B018  # a slot of the type, by its own MRO and dicts: the runtime's (RL-644)
    _tp_name                                     # noqa: B018  # Py_TYPE(obj)->tp_name
    _class_name                                  # noqa: B018  # _PyType_Name of a class itself
    _bella_refuse                                # noqa: B018  # a stop by name
    _unpack_keywords                             # noqa: B018  # _PyArg_UnpackKeywords
    _own_data                                    # noqa: B018  # an argument's own data, as the C reads it (RL-698)
    _is_c_type                                   # noqa: B018  # the object's type is CPython's, not a class of the program's
    _bella_holds                                 # noqa: B018  # the program holds a module of this name
except NameError:                                # CPython runs this file: what stands for them
    from typing import Any

    def _import_module_attr(module: str, name: str) -> Any:
        raise ImportError("this file needs the runtime's primitives")

    def _arg_type(value: object) -> str:
        return "None" if value is None else _tp_name(value).encode()[:50].decode("utf-8", "ignore")

    _bella_new_instance = object.__new__

    def _is_c_type(value: object) -> bool:
        return type(value).__module__ != "__main__"

    def _bella_holds(name: str) -> bool:
        return True

    def _unpack_keywords(*args: object) -> list[object]:
        raise ImportError("this file needs the runtime's primitives")

    def _own_data(value: object) -> object:
        return value

    def _bella_export(obj: object, delta: int) -> None:
        pass

    def _number_index(value: object) -> int:
        import operator
        return operator.index(value)

    def _has_slot(value: object, name: str) -> bool:   # read from type's own descriptors: no metaclass answers (RL-644)
        mro = type.__dict__["__mro__"].__get__(type(value))
        return any(name in type.__dict__["__dict__"].__get__(k) for k in mro)

    def _tp_name(obj: object, limit: int | None = None) -> str:
        name = type(obj).__name__
        return name.encode()[:limit].decode("utf-8", "ignore")

    def _class_name(cls: type) -> str:
        return cls.__name__

    def _bella_refuse(what: str) -> None:
        raise NotImplementedError(what)


_RELEASED = "operation forbidden on released memoryview object"
_SSIZE_MAX = (1 << 63) - 1
_ABSENT: object = object()
_NATIVE = "cbBhHiIlLqQnNfde?P"                    # get_native_fmtchar's formats of one character (and Zf, Zd)


def _ssize(value: object) -> int:                # the clinic's Py_ssize_t: PyNumber_Index, then PyLong_AsSsize_t
    n = _number_index(value)
    if n > _SSIZE_MAX or n < -_SSIZE_MAX - 1:
        raise OverflowError("Python int too large to convert to C ssize_t")
    return n


def _ssize_product(a: int, b: int) -> int:     # init_slice's `strides[dim] * step`: a Py_ssize_t, which wraps (RL-890)
    return ((a * b + (1 << 63)) % (1 << 64)) - (1 << 63)


class _ManagedBuffer:
    """_PyManagedBufferObject: the master buffer of an exporter, which the views share: `_obj` the exporter, `_data` the bytes
    or bytearray its octets are in. Only views that are not released hold it, so its end is mbuf_release: the exporter's
    count of exports goes down (bytearray_releasebuffer, memory_releasebuf, bytesiobuf_releasebuffer), then the exporter is
    let go of, as the slots are cleared after this."""

    __bella_dealloc__ = True                     # its __del__ is C dealloc code: the collection's finaliser pass leaves it (RL-908)
    __slots__ = ("_data", "_obj")

    def __del__(self) -> None:
        exporter = self._obj
        if type(exporter) is memoryview:         # a buffer of a view (memoryview.__buffer__)
            exporter._exports -= 1
        elif _is_bytesio_buffer(exporter):       # BytesIO.getbuffer()'s buffer object
            exporter._source._d_exports -= 1  # type: ignore[attr-defined]
        else:
            _bella_export(exporter, -1)          # a bytearray's (a bytes has none)


def _is_bytesio_buffer(value: object) -> bool:   # io.BytesIO.getbuffer()'s exporter, _io._BytesIOBuffer (runtime/prelude/_io.py)
    return _is_c_type(value) and _tp_name(value) == "_io._BytesIOBuffer"


def _bytesio_data(stream: object) -> object:   # bytesiobuf_getbuffer: with no exports, a stream sharing its buffer copies it first
    shared = stream._e_shared  # type: ignore[attr-defined]  # (unshare_buffer, as _io's _bio_unshare)
    if shared is not None and stream._d_exports == 0:  # type: ignore[attr-defined]
        stream._e_shared = None  # type: ignore[attr-defined]
        if bytearray.__len__(stream._a_buf) != stream._c_string_size:  # type: ignore[attr-defined]
            stream._a_buf = bytearray(shared)  # type: ignore[attr-defined]
    return stream._a_buf  # type: ignore[attr-defined]


def _fill_from_exporter(view: memoryview, source: object, flags: int) -> bool:
    """_PyManagedBuffer_FromObject(source, flags) and mbuf_add_view: PyObject_GetBuffer of a bytes, a bytearray or a BytesIO's
    buffer object into a new managed buffer, and `view` its first view; False for anything else."""
    if issubclass(type(source), bytes):
        data: object = source
        length = bytes.__len__(source)  # type: ignore[arg-type]
        readonly = True
    elif issubclass(type(source), bytearray):
        data = source
        length = bytearray.__len__(source)  # type: ignore[arg-type]
        readonly = False
    elif _is_bytesio_buffer(source):
        stream = source._source  # type: ignore[attr-defined]
        data = _bytesio_data(stream)
        length = stream._c_string_size
        readonly = False
    else:
        return False
    if flags == 0x100 or flags == 0x200:         # PyObject_GetBuffer: PyBUF_READ and PyBUF_WRITE are no request
        raise SystemError("Objects/abstract.c:443: bad argument to internal function")
    if flags & 1 and readonly:                   # PyBuffer_FillInfo: PyBUF_WRITABLE of what is read-only
        raise BufferError("Object is not writable.")
    hold = _bella_new_instance(_ManagedBuffer)
    hold._obj = source
    hold._data = data
    if _is_bytesio_buffer(source):               # bytesiobuf_getbuffer: the BytesIO's exports
        source._source._d_exports += 1  # type: ignore[attr-defined]
    else:
        _bella_export(source, 1)                 # bytearray_getbuffer's (a bytes has none)
    view._hold = hold
    view._start = 0
    view._step = 1
    view._length = length
    view._readonly = readonly
    view._format = "B"
    view._obj_id = id(source)
    return True


def _buffer_flags(value: object) -> int:         # wrap_buffer: PyNumber_AsSsize_t(arg, PyExc_OverflowError), then a C int
    n = _number_index(value)
    if n > _SSIZE_MAX or n < -_SSIZE_MAX - 1:
        raise OverflowError("cannot fit 'int' into an index-sized integer")
    if n > 2147483647 or n < -2147483648:
        raise OverflowError("buffer flags out of range")
    return n


def _view_of_memory(data: bytearray | bytes, start: int, length: int, readonly: bool) -> memoryview:
    """PyMemoryView_FromMemory (and PyMemoryView_FromBuffer of a buffer no object exports): a view of octets with no exporter.
    `obj` is None, nothing is counted or held but the octets, and the view stays usable after whoever made it has let it go:
    what a buffered stream hands its raw stream's readinto() and write(), aliasing the stream's buffer (bufferedio.c). The
    runtime hands it to _io (runtime/src/call.cpp)."""
    view: memoryview = _bella_new_instance(memoryview)
    view._exports = 0
    view._hash = -1
    hold = _bella_new_instance(_ManagedBuffer)
    hold._obj = None
    hold._data = data
    view._hold = hold
    view._start = start
    view._step = 1
    view._length = length
    view._readonly = readonly
    view._format = "B"
    view._obj_id = 0                             # view->obj is NULL
    return view


def _release_buffer_of(exporter: object, view: object) -> None:   # wrap_releasebuffer: a view of this object's buffer, released
    if type(view) is not memoryview:
        raise TypeError("expected a memoryview object")
    if view._obj_id == 0:  # type: ignore[attr-defined]  # no object's: "Already released, ignore"
        return
    if view._obj_id != id(exporter):  # type: ignore[attr-defined]  # view->view.obj, which a released view keeps
        raise ValueError("memoryview's buffer is not this object")
    if view._hold is None:  # type: ignore[attr-defined]
        raise ValueError("memoryview's buffer has already been released")
    memoryview.release(view)                     # PyObject_CallMethodNoArgs(mview, "release")


def _exporter_octets(exporter: object, start: int, step: int, length: int) -> bytes:
    """The view's octets as an exact bytes: read from the exporter itself, so a bytearray changed in place is seen."""
    if length == 0:
        return b""
    if length == 1:
        return bytes((_octet(exporter, start),))
    stop: int | None = start + (length - 1) * step + (1 if step > 0 else -1)
    if stop is not None and stop < 0:
        stop = None
    key = slice(start, stop, step)
    if issubclass(type(exporter), bytes):
        return bytes.__getitem__(exporter, key)  # type: ignore[arg-type]
    return bytes(bytearray.__getitem__(exporter, key))  # type: ignore[arg-type]


def _octet(exporter: object, at: int) -> int:
    if issubclass(type(exporter), bytes):
        return bytes.__getitem__(exporter, at)  # type: ignore[arg-type]
    return bytearray.__getitem__(exporter, at)  # type: ignore[arg-type]


def _slice_index(value: object) -> int:          # _PyEval_SliceIndex: an int, or what __index__ gives, clamped to a Py_ssize_t
    if not _has_slot(value, "__index__"):
        raise TypeError("slice indices must be integers or have an __index__ method")
    n = _number_index(value)
    return max(-_SSIZE_MAX - 1, min(_SSIZE_MAX, n))


def _adjusted(key: slice, length: int) -> tuple[int, int, int]:
    """PySlice_Unpack (the step first, then the start and the stop) and PySlice_AdjustIndices: start, step, how many."""
    step = 1 if key.step is None else _slice_index(key.step)
    if step == 0:
        raise ValueError("slice step cannot be zero")
    if step < -_SSIZE_MAX:
        step = -_SSIZE_MAX
    if key.start is None:
        start = _SSIZE_MAX if step < 0 else 0
    else:
        start = _slice_index(key.start)
    if key.stop is None:
        stop = -_SSIZE_MAX - 1 if step < 0 else _SSIZE_MAX
    else:
        stop = _slice_index(key.stop)
    if start < 0:
        start += length
        if start < 0:
            start = -1 if step < 0 else 0
    elif start >= length:
        start = length - 1 if step < 0 else length
    if stop < 0:
        stop += length
        if stop < 0:
            stop = -1 if step < 0 else 0
    elif stop >= length:
        stop = length - 1 if step < 0 else length
    if step < 0:
        count = (start - stop - 1) // (-step) + 1 if stop < start else 0
    else:
        count = (stop - start - 1) // step + 1 if start < stop else 0
    return start, step, count


def _exporter(view: memoryview) -> object:       # CHECK_RELEASED, and the bytes or bytearray the octets are in
    if view._hold is None:
        raise ValueError(_RELEASED)
    return view._hold._data  # type: ignore[attr-defined]


def _release(view: memoryview) -> None:         # _memory_release: not while something holds a buffer of the view itself
    if view._hold is None:
        return
    if view._exports > 0:
        raise BufferError("memoryview has " + str(view._exports) + " exported buffer" + ("s" if view._exports > 1 else ""))
    view._hold = None                            # the hold ends with the last view that keeps it


def _fmt(view: memoryview) -> str:              # adjust_fmt: the format without its '@'
    return view._format[-1]


def _unpack(view: memoryview, exporter: object, at: int) -> object:   # unpack_single, for the formats of one octet
    octet = _octet(exporter, at)
    fmt = view._format[-1]
    if fmt == "B":
        return octet
    if fmt == "b":
        return octet - 256 if octet > 127 else octet
    return bytes((octet,))


def _pack_single(view: memoryview, at: int, value: object) -> None:   # pack_single, for the formats of one octet
    fmt = _fmt(view)
    if fmt == "c":                               # a bytes of one octet: PyBytes_Check, and nothing of the program's runs
        if not issubclass(type(value), bytes):
            raise TypeError("memoryview: invalid type for format 'c'")
        if bytes.__len__(value) != 1:  # type: ignore[arg-type]
            raise ValueError("memoryview: invalid value for format 'c'")
        bytearray.__setitem__(_exporter(view), at, bytes.__getitem__(value, 0))  # type: ignore[arg-type]
        return
    octet = 0
    wrong: type[Exception] | None = None
    try:
        octet = _number_index(value)             # pylong_as_lu or pylong_as_ld: PyNumber_Index
        if fmt == "B" and octet < 0:             # PyLong_AsUnsignedLong: a negative int is an OverflowError
            raise OverflowError("can't convert negative int to unsigned")
        if not -(1 << 63) <= octet < (1 << 64 if fmt == "B" else 1 << 63):   # beyond a C long: an OverflowError
            raise OverflowError("Python int too large to convert to C long")
    except (TypeError, OverflowError, ValueError) as error:
        wrong = TypeError if issubclass(type(error), TypeError) else ValueError   # PyErr_ExceptionMatches: the class
    if wrong is not None:                        # fix_error_int: the error replaced, outside the handler (RL-448, RL-902)
        raise wrong("memoryview: invalid " + ("type" if wrong is TypeError else "value") + " for format '" + fmt + "'")
    exporter = _exporter(view)                   # CHECK_RELEASED_INT_AGAIN: the conversion may have released the view (RL-891)
    if not (0 <= octet <= 255 if fmt == "B" else -128 <= octet <= 127):
        raise ValueError("memoryview: invalid value for format '" + fmt + "'")
    bytearray.__setitem__(exporter, at, octet & 255)  # type: ignore[arg-type]


def _contiguous(view: memoryview) -> bool:       # MV_CONTIGUOUS_NDIM1: one item, or items next to each other
    return view._length == 1 or view._step == 1


def _item(view: memoryview, at: object) -> int:  # memory_item: an index, from the end where it is negative
    n = _number_index(at)
    if n < -_SSIZE_MAX - 1 or n > _SSIZE_MAX:    # PyNumber_AsSsize_t(key, PyExc_IndexError)
        raise IndexError("cannot fit 'int' into an index-sized integer")
    if n < 0:
        n += view._length
    if n < 0 or n >= view._length:
        raise IndexError("index out of bounds on dimension 1")
    return n


def _other_side(other: object) -> tuple[object, str, int, int, int] | None:
    """memory_richcompare's other side, PyObject_GetBuffer(w, PyBUF_FULL_RO) where it is no view: the object its octets are
    in, its format, start, step and length; None where it has no buffer (NotImplemented)."""
    if issubclass(type(other), bytes):
        return other, "B", 0, 1, bytes.__len__(other)  # type: ignore[arg-type]
    if issubclass(type(other), bytearray):
        return other, "B", 0, 1, bytearray.__len__(other)  # type: ignore[arg-type]
    if _is_bytesio_buffer(other):                # its buffer, taken and let go of around the comparison: nothing runs between
        stream = other._source  # type: ignore[attr-defined]
        return _bytesio_data(stream), "B", 0, 1, stream._c_string_size
    if _has_slot(other, "__buffer__"):
        _bella_refuse("[P2+] comparing a memoryview with a buffer of a type other than bytes, bytearray and memoryview")
    return None


def _equal_items(mine: memoryview, exporter: object, other: tuple[object, str, int, int, int]) -> bool:
    """cmp_base over two buffers of the same length: the octets where the formats are the same (without '@'); else each
    item unpacked by the struct module's Struct for its format, the two tuples compared (struct_unpack_cmp)."""
    theirs, fmt, start, step, length = other
    if mine._format[-1] == fmt[-1]:
        return _exporter_octets(exporter, mine._start, mine._step, mine._length) == _exporter_octets(theirs, start, step, length)
    if not _bella_holds("struct"):               # a compiled program holds only the modules its imports reach and its policy includes
        _bella_refuse("comparing memoryviews whose formats differ ('B', 'b', 'c') in a program without the struct module, which "
                      "CPython imports to compare them (import struct, or list it in bella.toml's [closure] include)")
    try:                                        # struct_get_unpacker imports Struct afresh for each operand
        unpack_v = _import_module_attr("struct", "Struct")(str.encode(mine._format, "ascii")).unpack_from
        unpack_w = _import_module_attr("struct", "Struct")(str.encode(fmt, "ascii")).unpack_from
    except (ImportError, MemoryError):          # fix_struct_error_int
        raise
    except BaseException:
        return False
    item_v = bytearray(1)                        # the unpacker's item, which it copies each item into (x->item, x->mview)
    item_w = bytearray(1)
    view_v = memoryview(item_v)
    view_w = memoryview(item_w)
    for i in range(length):
        item_v[0] = _octet(exporter, mine._start + i * mine._step)
        item_w[0] = _octet(theirs, start + i * step)
        if not unpack_v(view_v) == unpack_w(view_w):   # PyObject_RichCompareBool of the two tuples
            return False
    return True


def _add_view(source: memoryview) -> memoryview:   # mbuf_add_view: one more view of the same hold, as the source has it
    view: memoryview = _bella_new_instance(memoryview)
    view._exports = 0
    view._hash = -1
    view._hold = source._hold
    view._start = source._start
    view._step = source._step
    view._length = source._length
    view._readonly = source._readonly
    view._format = source._format
    view._obj_id = source._obj_id
    return view


def _native_size(fmt: str) -> int:               # get_native_fmtchar: the size of a native format, or -1
    if fmt[:1] == "@":
        fmt = fmt[1:]
    if len(fmt) == 2 and fmt[0] == "Z" and fmt[1] in "fd":
        return 8 if fmt[1] == "f" else 16
    if len(fmt) != 1 or fmt not in _NATIVE:
        return -1
    return {"c": 1, "b": 1, "B": 1, "?": 1, "h": 2, "H": 2, "e": 2, "i": 4, "I": 4, "f": 4}.get(fmt, 8)


def _hex_separator(sep: object) -> int | None:   # _Py_strhex_impl's separator: its length (PyObject_Length), then its type
    if sep is _ABSENT:
        return None
    if len(sep) != 1:  # type: ignore[arg-type]
        raise ValueError("sep must be length 1.")
    if issubclass(type(sep), str):
        text: str = _own_data(sep)  # type: ignore[assignment]
        if any(ord(c) > 255 for c in text):      # PyUnicode_KIND: wider than one octet
            raise ValueError("sep must be ASCII.")
        char = ord(text[0]) if text else 0
    elif issubclass(type(sep), bytes):
        data: bytes = _own_data(sep)  # type: ignore[assignment]
        char = data[0] if data else 0
    else:
        raise TypeError("sep must be str or bytes.")
    if char > 127:
        raise ValueError("sep must be ASCII.")
    return char


def _hexlify(octets: bytes, sep: int | None, per: int) -> str:   # _Py_strhex_impl: groups of `per` from the right, from the left below 0
    digits = bytes.hex(octets)
    if sep is None or per == 0 or abs(per) >= len(octets):
        return digits
    n = abs(per)
    pairs = [digits[i:i + 2] for i in range(0, len(digits), 2)]
    if per < 0:
        groups = ["".join(pairs[i:i + n]) for i in range(0, len(pairs), n)]
    else:
        first = len(pairs) % n or n
        groups = ["".join(pairs[:first])] + ["".join(pairs[i:i + n]) for i in range(first, len(pairs), n)]
    return chr(sep).join(groups)


def _take_source(value: object) -> tuple[object, str, int, int, int]:
    """PyObject_GetBuffer(value, PyBUF_FULL_RO) for a slice assignment: the value's octets (the object they are in, its format,
    start, step and length), held until _drop_source: a bytearray cannot change its size, a view cannot be released."""
    if type(value) is memoryview:
        if value._hold is None:  # type: ignore[attr-defined]
            raise ValueError(_RELEASED)
        value._exports += 1  # type: ignore[attr-defined]
        return value._hold._data, value._format, value._start, value._step, value._length  # type: ignore[attr-defined]
    if issubclass(type(value), bytes):
        return value, "B", 0, 1, bytes.__len__(value)  # type: ignore[arg-type]
    if issubclass(type(value), bytearray):
        _bella_export(value, 1)
        return value, "B", 0, 1, bytearray.__len__(value)  # type: ignore[arg-type]
    if _has_slot(value, "__buffer__"):
        _bella_refuse("[P2+] the buffer protocol of a type other than bytes, bytearray and memoryview (__buffer__)")
    raise TypeError("a bytes-like object is required, not '" + _tp_name(value, 100) + "'")


def _drop_source(value: object) -> None:         # PyBuffer_Release of what _take_source took
    if type(value) is memoryview:
        value._exports -= 1  # type: ignore[attr-defined]
    elif issubclass(type(value), bytearray):
        _bella_export(value, -1)


def _assign_slice(view: memoryview, key: slice, value: object) -> None:   # memory_ass_sub's one-dimensional slice, copy_single
    source = _take_source(value)
    try:
        start, step, count = _adjusted(key, view._length)   # init_slice: the bounds may run the program's code
        exporter = _exporter(view)               # CHECK_RELEASED_INT_AGAIN
        theirs, fmt, at, stride, length = source
        if fmt[-1] != view._format[-1] or length != count:   # equiv_structure: the formats without '@', and the shapes
            raise ValueError("memoryview assignment: lvalue and rvalue have different structures")
        octets = _exporter_octets(theirs, at, stride, length)   # all of them before any is written: the two may overlap
        first = view._start + start * view._step
        stride = _ssize_product(view._step, step)
        if stride == 1:
            bytearray.__setitem__(exporter, slice(first, first + count), octets)  # type: ignore[arg-type]
        else:
            for i in range(count):
                bytearray.__setitem__(exporter, first + i * stride, octets[i])  # type: ignore[arg-type]
    finally:
        _drop_source(value)


class memoryview:  # noqa: N801
    """Create a new memoryview object which references the given object."""

    # _obj_id: the identity of view->obj, which a view keeps after its release (wrap_releasebuffer compares it)
    __slots__ = ("_exports", "_format", "_hash", "_hold", "_length", "_obj_id", "_readonly", "_start", "_step")
    # memory_dealloc: the view is released (with the last view, the exporter let go of) before its weak references are cleared
    __release__ = ("_hold", "_exports", "_format", "_hash", "_length", "_obj_id", "_readonly", "_start", "_step", "__weakref__")

    def __new__(*args: object, **kwds: object) -> memoryview:  # noqa: N805  # memoryview_impl
        if not args:
            raise TypeError("memoryview.__new__(): not enough arguments")
        cls = args[0]
        if not issubclass(type(cls), type):
            raise TypeError("memoryview.__new__(X): X is not a type object (" + _tp_name(cls) + ")")
        if not issubclass(cls, memoryview):  # type: ignore[arg-type]
            raise TypeError("memoryview.__new__(" + _class_name(cls) + "): " + _class_name(cls) + " is not a subtype of memoryview")  # type: ignore[arg-type]
        given = args[1:]
        total = len(given) + len(kwds)
        if total > 1:
            if given:
                raise TypeError("memoryview() takes at most 1 argument (" + str(total) + " given)")
            raise TypeError("memoryview() takes at most 1 keyword argument (" + str(total) + " given)")
        if given:
            source = given[0]
        elif "object" in kwds:
            source = kwds["object"]
        else:
            raise TypeError("memoryview() missing required argument 'object' (pos 1)")
        self: memoryview = _bella_new_instance(cls)
        self._exports = 0                        # what holds a buffer of this view itself (the regular expression engine, a hash)
        self._hash = -1                          # memory_hash keeps what it computed: -1 for none yet
        if type(source) is memoryview:           # PyMemoryView_Check: mbuf_add_view, one more view of the same hold
            hold = source._hold  # type: ignore[attr-defined]
            if hold is None:
                raise ValueError(_RELEASED)
            self._hold = hold
            self._start = source._start  # type: ignore[attr-defined]
            self._step = source._step  # type: ignore[attr-defined]
            self._length = source._length  # type: ignore[attr-defined]
            self._readonly = source._readonly  # type: ignore[attr-defined]
            self._format = source._format  # type: ignore[attr-defined]
            self._obj_id = source._obj_id  # type: ignore[attr-defined]
            return self
        if _fill_from_exporter(self, source, 0x11C):   # PyBUF_FULL_RO: a new hold on the exporter
            return self
        if _has_slot(source, "__buffer__"):
            _bella_refuse("[P2+] the buffer protocol of a type other than bytes, bytearray and memoryview (__buffer__)")
        raise TypeError("memoryview: a bytes-like object is required, not '" + _tp_name(source, 200) + "'")

    # ---- what it is --------------------------------------------------------------------------------------------------
    @property
    def obj(self) -> object:
        """The underlying object of the memoryview."""
        _exporter(self)
        return self._hold._obj  # type: ignore[attr-defined]

    @property
    def nbytes(self) -> int:
        """The amount of space in bytes that the array would use in a contiguous representation."""
        _exporter(self)
        return self._length

    @property
    def readonly(self) -> bool:
        """A bool indicating whether the memory is read only."""
        _exporter(self)
        return self._readonly

    @property
    def itemsize(self) -> int:
        """The size in bytes of each element of the memoryview."""
        _exporter(self)
        return 1

    @property
    def format(self) -> str:
        """A string containing the format (in struct module style) for each element in the view."""
        _exporter(self)
        return self._format

    @property
    def ndim(self) -> int:
        """An integer indicating how many dimensions of a multi-dimensional array the memory represents."""
        _exporter(self)
        return 1

    @property
    def shape(self) -> tuple[int, ...]:
        """A tuple of ndim integers giving the shape of the memory as an N-dimensional array."""
        _exporter(self)
        return (self._length,)

    @property
    def strides(self) -> tuple[int, ...]:
        """A tuple of ndim integers giving the size in bytes to access each element for each dimension of the array."""
        _exporter(self)
        return (self._step,)

    @property
    def suboffsets(self) -> tuple[int, ...]:
        """A tuple of integers used internally for PIL-style arrays."""
        _exporter(self)
        return ()

    @property
    def c_contiguous(self) -> bool:
        """A bool indicating whether the memory is C contiguous."""
        _exporter(self)
        return _contiguous(self)

    @property
    def f_contiguous(self) -> bool:
        """A bool indicating whether the memory is Fortran contiguous."""
        _exporter(self)
        return _contiguous(self)

    @property
    def contiguous(self) -> bool:
        """A bool indicating whether the memory is contiguous."""
        _exporter(self)
        return _contiguous(self)

    # ---- the items -----------------------------------------------------------------------------------------------------
    def __len__(self) -> int:
        _exporter(self)
        return self._length

    def __getitem__(self, key: object) -> object:   # memory_subscript
        _exporter(self)                          # CHECK_RELEASED
        if _has_slot(key, "__index__"):
            at = _item(self, key)                # PyNumber_AsSsize_t, which may run the program's code; memory_item checks again
            return _unpack(self, _exporter(self), self._start + at * self._step)
        if type(key) is slice:
            view: memoryview = _bella_new_instance(memoryview)   # mbuf_add_view: the slice holds the buffer before its bounds
            view._exports = 0                    # are converted, so a bound that releases this view leaves the slice whole
            view._hash = -1
            view._hold = self._hold
            view._readonly = self._readonly
            view._format = self._format
            view._obj_id = self._obj_id
            view._start = self._start
            view._step = self._step
            view._length = self._length
            start, step, count = _adjusted(key, self._length)   # init_slice
            view._start = self._start + start * self._step
            view._step = _ssize_product(self._step, step)
            view._length = count
            return view
        if issubclass(type(key), tuple):         # PyTuple_GET_SIZE and PyTuple_GET_ITEM: the tuple's own cells
            size = tuple.__len__(key)  # type: ignore[arg-type]
            items = [tuple.__getitem__(key, i) for i in range(size)]  # type: ignore[arg-type]
            if all(_has_slot(k, "__index__") for k in items):   # is_multiindex (an empty tuple is one): memory_item_multi
                if size < 1:
                    raise NotImplementedError("sub-views are not implemented")
                if size > 1:
                    raise TypeError("cannot index 1-dimension view with " + str(size) + "-element tuple")
                at = _item(self, items[0])       # ptr_from_tuple; unpack_single checks for a release again
                return _unpack(self, _exporter(self), self._start + at * self._step)
            if size > 0 and all(type(k) is slice for k in items):   # is_multislice
                raise NotImplementedError("multi-dimensional slicing is not implemented")
        raise TypeError("memoryview: invalid slice key")

    def __setitem__(self, key: object, value: object) -> None:   # memory_ass_sub, for format 'B'
        _exporter(self)                          # CHECK_RELEASED_INT
        if self._readonly:
            raise TypeError("cannot modify read-only memory")
        if _has_slot(key, "__index__"):
            _pack_single(self, self._start + _item(self, key) * self._step, value)
            return
        if type(key) is slice:                   # one dimension: the value's buffer first, then the slice's bounds
            _assign_slice(self, key, value)
            return
        if issubclass(type(key), tuple):         # PyTuple_GET_SIZE and PyTuple_GET_ITEM: the tuple's own cells
            size = tuple.__len__(key)  # type: ignore[arg-type]
            items = [tuple.__getitem__(key, i) for i in range(size)]  # type: ignore[arg-type]
            if all(_has_slot(k, "__index__") for k in items):   # is_multiindex
                if size < 1:
                    raise NotImplementedError("sub-views are not implemented")
                if size > 1:
                    raise TypeError("cannot index 1-dimension view with " + str(size) + "-element tuple")
                _pack_single(self, self._start + _item(self, items[0]) * self._step, value)
                return
            if size > 0 and all(type(k) is slice for k in items):   # is_multislice
                raise NotImplementedError("memoryview slice assignments are currently restricted to ndim = 1")
        raise TypeError("memoryview: invalid slice key")

    def __delitem__(self, key: object) -> None:
        _exporter(self)
        if self._readonly:
            raise TypeError("cannot modify read-only memory")
        raise TypeError("cannot delete memory")

    def __iter__(self) -> memory_iterator:       # memory_iter
        _exporter(self)
        it: memory_iterator = _bella_new_instance(memory_iterator)
        it._seq = self
        it._index = 0
        return it

    def hex(self, *args: object, **kwds: object) -> str:
        """Return the data in the buffer as a str of hexadecimal numbers.

  sep
    An optional single character or byte to separate hex bytes.
  bytes_per_sep
    How many bytes between separators.  Positive values count from
    the right, negative values count from the left.

Example:
>>> value = memoryview(b'\\xb9\\x01\\xef')
>>> value.hex()
'b901ef'
>>> value.hex(':')
'b9:01:ef'
>>> value.hex(':', 2)
'b9:01ef'
>>> value.hex(':', -2)
'b901:ef'"""
        sep, per = _unpack_keywords("hex", ("sep", "bytes_per_sep"), 0, 0, 2, 0, args, kwds, _ABSENT)
        bytes_per_sep = 1 if per is _ABSENT else _ssize(per)
        exporter = _exporter(self)
        if _contiguous(self):                    # the octets read where they are, after the separator's length (gh-143195:
            self._exports += 1                   # the view held while that runs)
            try:
                char = _hex_separator(sep)
            finally:
                self._exports -= 1
            return _hexlify(_exporter_octets(exporter, self._start, self._step, self._length), char, bytes_per_sep)
        octets = _exporter_octets(exporter, self._start, self._step, self._length)   # PyBuffer_ToContiguous first
        return _hexlify(octets, _hex_separator(sep), bytes_per_sep)

    def count(self, *args: object, **kwds: object) -> int:
        """Count the number of occurrences of a value."""
        if kwds:
            raise TypeError("memoryview.count() takes no keyword arguments")
        if len(args) != 1:
            raise TypeError("memoryview.count() takes exactly one argument (" + str(len(args)) + " given)")
        value = args[0]
        found = 0
        for item in memoryview.__iter__(self):   # PyObject_GetIter: the view's own iterator
            if item is value or item == value:
                found += 1
        return found

    def index(self, *args: object, **kwds: object) -> int:
        """Return the index of the first occurrence of a value.

Raises ValueError if the value is not present."""
        if kwds:
            raise TypeError("memoryview.index() takes no keyword arguments")
        if len(args) < 1:
            raise TypeError("index expected at least 1 argument, got 0")
        if len(args) > 3:
            raise TypeError("index expected at most 3 arguments, got " + str(len(args)))
        value = args[0]
        start = _slice_index(args[1]) if len(args) > 1 else 0   # slice_index(accept={int}): None refused
        stop = _slice_index(args[2]) if len(args) > 2 else _SSIZE_MAX
        _exporter(self)
        n = self._length
        if start < 0:
            start = max(start + n, 0)
        if stop < 0:
            stop = max(stop + n, 0)
        stop = min(stop, n)
        start = min(start, stop)
        for at in range(start, stop):            # memory_item: the view checked again at each item
            item = _unpack(self, _exporter(self), self._start + at * self._step)
            if item is value or item == value:
                return at
        raise ValueError("memoryview.index(x): x not found")

    def toreadonly(self, *args: object, **kwds: object) -> memoryview:
        """Return a readonly version of the memoryview."""
        if kwds:
            raise TypeError("memoryview.toreadonly() takes no keyword arguments")
        if args:
            raise TypeError("memoryview.toreadonly() takes no arguments (" + str(len(args)) + " given)")
        _exporter(self)
        view = _add_view(self)                   # a new view even of a read-only one, so that release() is its own
        view._readonly = True
        return view

    def cast(self, *args: object, **kwds: object) -> memoryview:
        """Cast a memoryview to a new format or shape."""
        format, shape = _unpack_keywords("cast", ("format", "shape"), 0, 1, 2, 0, args, kwds, _ABSENT)
        if not issubclass(type(format), str):
            raise TypeError("cast() argument 'format' must be str, not " + _arg_type(format))
        _exporter(self)
        if not _contiguous(self):
            raise TypeError("memoryview: casts are restricted to C-contiguous views")
        ndim = 1
        if shape is not _ABSENT:
            if self._length == 0:                # zero_in_shape
                raise TypeError("memoryview: cannot cast view with zeros in shape or strides")
            if not issubclass(type(shape), (list, tuple)):   # CHECK_LIST_OR_TUPLE
                raise TypeError("shape must be a list or a tuple")
            dims = list.__len__(shape) if issubclass(type(shape), list) else tuple.__len__(shape)  # type: ignore[arg-type]
            if dims > 64:
                raise ValueError("memoryview: number of dimensions must not exceed 64")
            ndim = dims
        text = str.encode(_own_data(format), "ascii").decode("ascii")   # PyUnicode_AsASCIIString, read as a C string
        if "\0" in text:
            text = text[:text.index("\0")]
        itemsize = _native_size(text)            # cast_to_1D
        if itemsize < 0:
            raise ValueError("memoryview: destination format must be a native format prefixed with an optional '@'")
        if self._length % itemsize:
            raise TypeError("memoryview: length is not a multiple of itemsize")
        if shape is not _ABSENT:                 # cast_to_ND: copy_shape, element by element
            total = itemsize
            for i in range(ndim):
                x = list.__getitem__(shape, i) if issubclass(type(shape), list) else tuple.__getitem__(shape, i)  # type: ignore[arg-type]
                if not issubclass(type(x), int):
                    raise TypeError("memoryview.cast(): elements of shape must be integers")
                n = _ssize(x)
                if n <= 0:
                    raise ValueError("memoryview.cast(): elements of shape must be integers > 0")
                if n > _SSIZE_MAX // total:
                    raise ValueError("memoryview.cast(): product(shape) > SSIZE_MAX")
                total *= n
            if self._length != total:
                raise TypeError("memoryview: product(shape) * itemsize != buffer size")
        if text[-1:] not in ("B", "b", "c") or len(text) > 2:
            _bella_refuse("[P2+] a memoryview of format '" + text + "' (memoryview.cast to a format of more than one octet, or not of octets)")
        if ndim != 1:
            _bella_refuse("[P2+] a memoryview of " + str(ndim) + " dimensions (memoryview.cast with a shape of other than one dimension)")
        view = _add_view(self)                   # mbuf_add_incomplete_view, then cast_to_1D: one dimension, the items next to each other
        view._format = text
        view._step = 1
        return view

    def __buffer__(self, *args: object) -> memoryview:   # wrap_buffer and memory_getbuf (the count is the runtime's check)
        """Return a buffer object that exposes the underlying memory of the object."""
        flags = _buffer_flags(args[0])
        _exporter(self)
        contiguous = _contiguous(self)
        if flags & 1 and self._readonly:         # PyBUF_WRITABLE
            raise BufferError("memoryview: underlying buffer is not writable")
        fmt = self._format if flags & 4 else None   # without PyBUF_FORMAT the octets are 'B'
        if flags & 0x38 == 0x38 and not contiguous:
            raise BufferError("memoryview: underlying buffer is not C-contiguous")
        if flags & 0x58 == 0x58 and not contiguous:
            raise BufferError("memoryview: underlying buffer is not Fortran contiguous")
        if flags & 0x98 == 0x98 and not contiguous:
            raise BufferError("memoryview: underlying buffer is not contiguous")
        strides = flags & 0x18 == 0x18
        if not strides and not contiguous:
            raise BufferError("memoryview: underlying buffer is not C-contiguous")
        if not flags & 8 and fmt is not None:    # PyBUF_FORMAT without PyBUF_ND
            raise BufferError("memoryview: cannot cast to unsigned bytes if the format flag is present")
        view: memoryview = _bella_new_instance(memoryview)   # _PyMemoryView_FromBufferProc: a new managed buffer, holding this view
        view._exports = 0
        view._hash = -1
        hold = _bella_new_instance(_ManagedBuffer)
        hold._obj = self
        hold._data = self._hold._data  # type: ignore[attr-defined]
        self._exports += 1
        view._hold = hold
        view._start = self._start
        view._step = self._step if strides else 1
        view._length = self._length
        view._readonly = self._readonly
        view._format = "B" if fmt is None else fmt
        view._obj_id = id(self)
        return view

    def __release_buffer__(self, *args: object) -> None:   # wrap_releasebuffer
        """Release the buffer object that exposes the underlying memory of the object."""
        _release_buffer_of(self, args[0])

    @classmethod
    def _from_flags(cls, *args: object, **kwds: object) -> memoryview:   # PyMemoryView_FromObjectAndFlags
        """Create a new memoryview object which references the given object."""
        source, value = _unpack_keywords("_from_flags", ("object", "flags"), 0, 2, 2, 0, args, kwds, _ABSENT)
        n = _number_index(value)                 # the clinic's int: PyLong_AsInt
        if n > 2147483647 or n < -2147483648:
            raise OverflowError("Python int too large to convert to C int")
        if type(source) is memoryview:           # mbuf_add_view: the flags are not asked of a view
            _exporter(source)
            return _add_view(source)
        view: memoryview = _bella_new_instance(memoryview)
        view._exports = 0
        view._hash = -1
        if _fill_from_exporter(view, source, n):
            return view
        if _has_slot(source, "__buffer__"):
            _bella_refuse("[P2+] the buffer protocol of a type other than bytes, bytearray and memoryview (__buffer__)")
        raise TypeError("memoryview: a bytes-like object is required, not '" + _tp_name(source, 200) + "'")

    def tobytes(self, *args: object, **kwds: object) -> bytes:
        """Return the data in the buffer as a byte string.

Order can be {'C', 'F', 'A'}. When order is 'C' or 'F', the data of the
original array is converted to C or Fortran order. For contiguous views,
'A' returns an exact copy of the physical memory. In particular, in-memory
Fortran order is preserved. For non-contiguous views, the data is converted
to C first. order=None is the same as order='C'."""
        if len(args) + len(kwds) > 1:
            raise TypeError("tobytes() takes at most 1 argument (" + str(len(args) + len(kwds)) + " given)")
        for name in kwds:
            if name != "order":
                raise TypeError("tobytes() got an unexpected keyword argument '" + name + "'")
        order = args[0] if args else kwds.get("order")
        chars = b"C"
        if order is not None:                    # the clinic: PyUnicode_AsUTF8AndSize, and no NUL inside
            if not issubclass(type(order), str):
                raise TypeError("tobytes() argument 'order' must be str or None, not " + _arg_type(order))
            chars = str.encode(order, "utf-8")  # type: ignore[arg-type]
            if bytes.__contains__(chars, 0):
                raise ValueError("embedded null character")
        exporter = _exporter(self)
        if not (bytes.__eq__(chars, b"C") or bytes.__eq__(chars, b"F") or bytes.__eq__(chars, b"A")):
            raise ValueError("order must be 'C', 'F' or 'A'")
        return _exporter_octets(exporter, self._start, self._step, self._length)

    def tolist(self, *args: object, **kwds: object) -> list[int]:
        """Return the data in the buffer as a list of elements."""
        if kwds:
            raise TypeError("memoryview.tolist() takes no keyword arguments")
        if args:
            raise TypeError("memoryview.tolist() takes no arguments (" + str(len(args)) + " given)")
        exporter = _exporter(self)
        return [_unpack(self, exporter, self._start + i * self._step) for i in range(self._length)]

    def release(self, *args: object, **kwds: object) -> None:
        """Release the underlying buffer exposed by the memoryview object."""
        if kwds:
            raise TypeError("memoryview.release() takes no keyword arguments")
        if args:
            raise TypeError("memoryview.release() takes no arguments (" + str(len(args)) + " given)")
        _release(self)

    def __enter__(self, *args: object, **kwds: object) -> memoryview:
        if kwds:
            raise TypeError("memoryview.__enter__() takes no keyword arguments")
        if args:
            raise TypeError("memoryview.__enter__() takes no arguments (" + str(len(args)) + " given)")
        _exporter(self)
        return self

    def __exit__(self, *args: object) -> None:   # memory_exit: METH_VARARGS, and release()
        _release(self)

    # ---- as a value ------------------------------------------------------------------------------------------------------
    def __repr__(self) -> str:
        if self._hold is None:
            return "<released memory at " + hex(id(self)) + ">"
        return "<memory at " + hex(id(self)) + ">"

    def __hash__(self) -> int:                   # memory_hash: read-only views alone, after the exporter's own hash
        if self._hash == -1:                     # computed once, and then answered, released or not
            exporter = _exporter(self)
            if not self._readonly:
                raise ValueError("cannot hash writable memoryview object")
            self._exports += 1                   # the view cannot be released while the exporter's hash runs (gh-142664)
            try:
                hash(self._hold._obj)  # type: ignore[attr-defined]  # PyObject_Hash(view->obj)
            finally:
                self._exports -= 1
            self._hash = hash(_exporter_octets(exporter, self._start, self._step, self._length))
        return self._hash

    def __eq__(self, other: object) -> object:   # memory_richcompare
        if self is other:                        # the same object is equal to itself, released or not (its formats are all struct's)
            return True
        if self._hold is None:                   # BASE_INACCESSIBLE: identity
            return False
        if type(other) is memoryview:
            if other._hold is None:  # type: ignore[attr-defined]
                return False
            theirs: tuple[object, str, int, int, int] | None = (other._hold._data, other._format, other._start, other._step,  # type: ignore[attr-defined]
                                                                other._length)  # type: ignore[attr-defined]
        else:
            theirs = _other_side(other)
            if theirs is None:
                return NotImplemented
        if theirs[4] != self._length:            # equiv_shape
            return False
        return _equal_items(self, self._hold._data, theirs)  # type: ignore[attr-defined]

    def __ne__(self, other: object) -> object:
        equal = memoryview.__eq__(self, other)
        return equal if equal is NotImplemented else not equal

    def __lt__(self, other: object) -> object:
        return NotImplemented

    def __le__(self, other: object) -> object:
        return NotImplemented

    def __gt__(self, other: object) -> object:
        return NotImplemented

    def __ge__(self, other: object) -> object:
        return NotImplemented

    def __class_getitem__(cls, item: object) -> object:
        return type(list[int])(cls, item)        # Py_GenericAlias: the type is bootstrap.py's, which runs after this file


class memory_iterator:  # noqa: N801             # memory_iterator: Objects/memoryobject.c, memiterobject
    __slots__ = ("_index", "_seq")

    def __iter__(self) -> memory_iterator:
        return self

    def __next__(self) -> int:                   # memoryiter_next
        seq = self._seq
        if seq is None:
            raise StopIteration
        if self._index < seq._length:
            exporter = _exporter(seq)
            value = _unpack(seq, exporter, seq._start + self._index * seq._step)
            self._index += 1
            return value
        self._seq = None
        raise StopIteration


memoryview.__module__ = "builtins"
memory_iterator.__module__ = "builtins"
