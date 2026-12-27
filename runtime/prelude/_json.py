"""_json (Modules/_json.c): the scanner and the encoder the json package takes from it, with the C's rules and messages. The module's
types are here, in Python: make_scanner is the Scanner type, called by the decoder as scan_once(string, idx); make_encoder is the
Encoder type, called by JSONEncoder.encode as _iterencode(obj, level) and answering a one-element tuple. Their walks, the escapes and
scanstring are the runtime's C++ (runtime/src/json.cpp), which recurses as the C does and checks the stack where it does (Question 70's
cost item): a key read twice in one document is one object there (the memo), and a failing item adds the C's notes."""

__all__ = ["encode_basestring", "encode_basestring_ascii", "make_encoder", "make_scanner", "scanstring"]

__name__ = "_json"

try:
    _bella_new_instance                          # noqa: B018  # tp_alloc: this type's __new__ makes its instance
    _number_index                                # noqa: B018  # PyNumber_Index
    _tp_name                                     # noqa: B018  # Py_TYPE(obj)->tp_name
    _sequence_repeat                             # noqa: B018  # PySequence_Repeat
    _json_escape                                 # noqa: B018  # (s, ascii): ascii_escape_unicode, escape_unicode
    _json_scanstring                             # noqa: B018  # (s, end, strict, raise_errmsg): scanstring_unicode's (str, end)
    _json_scan                                   # noqa: B018  # (s, idx, the scanner's fields, raise_errmsg): scanner_call's (value, end)
    _json_encode                                 # noqa: B018  # (obj, the encoder's fields, fast, indent cache): encoder_call's text
except NameError:
    def _arg_type(value: object) -> str:
        return "None" if value is None else _tp_name(value).encode()[:50].decode("utf-8", "ignore")

    def _parsed_argument_message(prefix: str, value: object) -> str:
        name = "None" if value is None else _tp_name(value)
        return (prefix.encode() + name.encode()[:50]).decode()

    import operator
    from collections.abc import Callable
    from typing import Any

    def _missing(*args: object) -> Any:
        raise ImportError("this file needs the runtime's primitives")

    _import_module_attr: Callable[[str, str], Any] = _missing

    _raise_exception_object: Callable[[object, object], None] = _missing   # PyErr_SetObject

    _bella_new_instance = object.__new__
    _number_index = operator.index

    def _tp_name(obj: object, limit: int | None = None) -> str:
        t = type(obj)
        name = t.__name__ if t.__module__ in ("builtins", "__main__") else t.__module__ + "." + t.__name__
        return name.encode()[:limit].decode("utf-8", "ignore")

    def _sequence_repeat(value: object, count: int) -> object:   # a stand-in for CPython's run of this file
        return value * count  # type: ignore[operator]

    _json_escape: Callable[..., Any] = _missing
    _json_scanstring: Callable[..., Any] = _missing
    _json_scan: Callable[..., Any] = _missing
    _json_encode: Callable[..., Any] = _missing


class _Absent:
    pass


_ABSENT = _Absent()


def _ssize(value: object) -> int:                # the clinic's Py_ssize_t converter: an index that a C ssize_t holds (A14 #8)
    n = _number_index(value)
    if n < -(2**63) or n >= 2**63:
        raise OverflowError("Python int too large to convert to C ssize_t")
    return n


def _parse_args(name: str, args: tuple[object, ...], kwds: dict[str, object], names: tuple[str, ...], required: int) -> list[object]:
    """PyArg_ParseTupleAndKeywords with a keyword list: the values in order, _ABSENT for an optional one not given."""
    if len(args) + len(kwds) > len(names):
        raise TypeError(name + "() takes at most " + str(len(names)) + " argument" + ("" if len(names) == 1 else "s") + " (" + str(len(args) + len(kwds)) + " given)")
    values: list[object] = list(args)
    for i in range(len(args), len(names)):
        key = names[i]
        if key in kwds:
            values.append(kwds[key])
        elif i < required:
            raise TypeError(name + "() missing required argument '" + key + "' (pos " + str(i + 1) + ")")
        else:
            values.append(_ABSENT)
    for i in range(len(args)):
        if names[i] in kwds:
            raise TypeError("argument for " + name + "() given by name ('" + names[i] + "') and position (" + str(i + 1) + ")")
    for key in kwds:
        if key not in names:
            raise TypeError("'" + key + "' is an invalid keyword argument for " + name + "()")
    return values


def _raise_errmsg(msg: str, s: str, end: int) -> None:   # raise_errmsg: json.decoder.JSONDecodeError
    cls = _import_module_attr("json.decoder", "JSONDecodeError")
    _raise_exception_object(cls, cls(msg, s, end))


def scanstring(*args: object, **kwds: object) -> tuple[str, int]:
    """Scan the string s for a JSON string.

End is the index of the character in s after the quote that started the
JSON string. Unescapes all valid JSON string escape sequences and raises
ValueError on attempt to decode an invalid string. If strict is False
then literal control characters are allowed in the string.

Returns a tuple of the decoded string and the index of the character in
s after the end quote."""
    if kwds:
        raise TypeError("_json.scanstring() takes no keyword arguments")
    if len(args) < 2:
        raise TypeError("scanstring expected at least 2 arguments, got " + str(len(args)))
    if len(args) > 3:
        raise TypeError("scanstring expected at most 3 arguments, got " + str(len(args)))
    pystr = args[0]
    if not issubclass(type(pystr), str):
        raise TypeError("scanstring() argument 1 must be str, not " + _arg_type(pystr))
    end = _ssize(args[1])
    strict = True if len(args) < 3 else bool(args[2])
    return _json_scanstring(pystr, end, strict, _raise_errmsg)   # type: ignore[no-any-return]


def encode_basestring_ascii(*args: object, **kwds: object) -> str:
    """Return an ASCII-only JSON representation of a Python string"""
    if kwds:
        raise TypeError("_json.encode_basestring_ascii() takes no keyword arguments")
    if len(args) != 1:
        raise TypeError("_json.encode_basestring_ascii() takes exactly one argument (" + str(len(args)) + " given)")
    pystr = args[0]
    if not issubclass(type(pystr), str):
        raise TypeError("encode_basestring_ascii() argument must be str, not " + _arg_type(pystr))
    return _json_escape(pystr, True)   # type: ignore[no-any-return]


def encode_basestring(*args: object, **kwds: object) -> str:
    """Return a JSON representation of a Python string"""
    if kwds:
        raise TypeError("_json.encode_basestring() takes no keyword arguments")
    if len(args) != 1:
        raise TypeError("_json.encode_basestring() takes exactly one argument (" + str(len(args)) + " given)")
    pystr = args[0]
    if not issubclass(type(pystr), str):
        raise TypeError("encode_basestring() argument must be str, not " + _arg_type(pystr))
    return _json_escape(pystr, False)   # type: ignore[no-any-return]


class Scanner:
    """JSON scanner object"""

    __slots__ = ("_strict", "_object_hook", "_object_pairs_hook", "_array_hook", "_parse_float", "_parse_int", "_parse_constant")

    def __new__(cls, *args: object, **kwds: object) -> Scanner:   # scanner_new
        (ctx,) = _parse_args("make_scanner", args, kwds, ("context",), 1)
        self: Scanner = _bella_new_instance(cls)
        self._strict = bool(getattr(ctx, "strict"))  # noqa: B009
        self._object_hook = getattr(ctx, "object_hook")  # noqa: B009
        self._object_pairs_hook = getattr(ctx, "object_pairs_hook")  # noqa: B009
        self._array_hook = getattr(ctx, "array_hook")  # noqa: B009
        self._parse_float = getattr(ctx, "parse_float")  # noqa: B009
        self._parse_int = getattr(ctx, "parse_int")  # noqa: B009
        self._parse_constant = getattr(ctx, "parse_constant")  # noqa: B009
        return self

    @property
    def strict(self) -> bool:
        return self._strict

    @property
    def object_hook(self) -> object:
        return self._object_hook

    @property
    def object_pairs_hook(self) -> object:
        return self._object_pairs_hook

    @property
    def array_hook(self) -> object:
        return self._array_hook

    @property
    def parse_float(self) -> object:
        return self._parse_float

    @property
    def parse_int(self) -> object:
        return self._parse_int

    @property
    def parse_constant(self) -> object:
        return self._parse_constant

    def __call__(self, *args: object, **kwds: object) -> tuple[object, int]:   # scanner_call
        pystr, idx = _parse_args("scan_once", args, kwds, ("string", "idx"), 2)
        index = _ssize(idx)                      # "On:scan_once": the index is converted with the arguments, before the test
        if not issubclass(type(pystr), str):
            raise TypeError("first argument must be a string, not " + _tp_name(pystr, 80))
        return _json_scan(pystr, index, self._strict, self._object_hook, self._object_pairs_hook,   # type: ignore[no-any-return]
                          self._array_hook, self._parse_float, self._parse_int, self._parse_constant, _raise_errmsg)


make_scanner = Scanner


class Encoder:
    """Encoder(markers, default, encoder, indent, key_separator, item_separator, sort_keys, skipkeys, allow_nan)"""

    __slots__ = ("_markers", "_defaultfn", "_encoder", "_indent", "_key_separator", "_item_separator", "_sort_keys", "_skipkeys", "_allow_nan",
                 "_fast_encode")

    def __new__(cls, *args: object, **kwds: object) -> Encoder:   # encoder_new: "OOOOUUppp:make_encoder"
        markers, defaultfn, encoder, indent, key_separator, item_separator, sort_keys, skipkeys, allow_nan = _parse_args(
            "make_encoder", args, kwds,
            ("markers", "default", "encoder", "indent", "key_separator", "item_separator", "sort_keys", "skipkeys", "allow_nan"), 9)
        if not issubclass(type(key_separator), str):
            raise TypeError(_parsed_argument_message("make_encoder() argument 5 must be str, not ", key_separator))
        if not issubclass(type(item_separator), str):
            raise TypeError(_parsed_argument_message("make_encoder() argument 6 must be str, not ", item_separator))
        sorting, skipping, allowing = bool(sort_keys), bool(skipkeys), bool(allow_nan)   # "ppp": converted with the arguments
        if markers is not None and not issubclass(type(markers), dict):
            raise TypeError("make_encoder() argument 1 must be dict or None, not " + _tp_name(markers, 200))
        self: Encoder = _bella_new_instance(cls)
        self._markers = markers
        self._defaultfn = defaultfn
        self._encoder = encoder
        self._indent = indent
        self._key_separator = key_separator
        self._item_separator = item_separator
        self._sort_keys = sorting
        self._skipkeys = skipping
        self._allow_nan = allowing
        self._fast_encode = 1 if encoder is encode_basestring_ascii else 2 if encoder is encode_basestring else 0   # write_escaped_*
        return self

    @property
    def markers(self) -> object:
        return self._markers

    @property
    def default(self) -> object:
        return self._defaultfn

    @property
    def encoder(self) -> object:
        return self._encoder

    @property
    def indent(self) -> object:
        return self._indent

    @property
    def key_separator(self) -> object:
        return self._key_separator

    @property
    def item_separator(self) -> object:
        return self._item_separator

    @property
    def sort_keys(self) -> bool:
        return self._sort_keys

    @property
    def skipkeys(self) -> bool:
        return self._skipkeys

    def __call__(self, *args: object, **kwds: object) -> tuple[str]:   # encoder_call: "On:_iterencode"
        obj, level = _parse_args("_iterencode", args, kwds, ("obj", "_current_indent_level"), 2)
        indent_level = _ssize(level)
        cache: list[str] | None = None
        if self._indent is not None:             # create_indent_cache: the newline at the level given, then levels from 0
            newline_indent = "\n"
            if indent_level:
                newline_indent = _concat(newline_indent, _sequence_repeat(self._indent, indent_level))   # PyUnicode_AppendAndDel of PySequence_Repeat (RL-856)
            cache = [newline_indent]
        return (_json_encode(obj, self._markers, self._defaultfn, self._encoder, self._indent, self._key_separator,   # type: ignore[no-any-return]
                             self._item_separator, self._sort_keys, self._skipkeys, self._allow_nan, self._fast_encode, cache),)


def _concat(left: str, right: object) -> str:   # PyUnicode_Concat: the two texts, never a subclass's __add__ or __radd__ (review F17 #12)
    if not issubclass(type(right), str):
        raise TypeError('can only concatenate str (not "' + _tp_name(right, 200) + '") to str')
    return str.__add__(str.__str__(left), str.__str__(right))


make_encoder = Encoder
