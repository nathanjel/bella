"""_locale, in Python over the C library's locale calls in posix.cpp (Modules/_localemodule.c); see posix.py beside it.

What the C library gives as text arrives decoded as CPython decodes it (PyUnicode_DecodeLocale: by LC_CTYPE as it stands,
strictly), LC_CTYPE made the locale of the text's own category where the C does that (localeconv, nl_langinfo).

The process locale is what the runtime set at the start as CPython's start does: LC_CTYPE from the environment, coerced to C.UTF-8
when that is the C locale (PEP 538), the other categories C. Phase 1 is the C and UTF-8 locales (manifest: the rest of locale is
[P2+]); a program may still set another, and what the C library answers for it is what it gets.
"""

__all__ = ["_DATE_FMT", "ABDAY_1", "ABDAY_2", "ABDAY_3", "ABDAY_4", "ABDAY_5", "ABDAY_6", "ABDAY_7", "ABMON_1", "ABMON_10", "ABMON_11", "ABMON_12", "ABMON_2", "ABMON_3", "ABMON_4", "ABMON_5", "ABMON_6", "ABMON_7", "ABMON_8", "ABMON_9", "ALT_DIGITS", "AM_STR", "CHAR_MAX", "CODESET", "CRNCYSTR", "DAY_1", "DAY_2", "DAY_3", "DAY_4", "DAY_5", "DAY_6", "DAY_7", "D_FMT", "D_T_FMT", "ERA", "ERA_D_FMT", "ERA_D_T_FMT", "ERA_T_FMT", "Error", "LC_ALL", "LC_COLLATE", "LC_CTYPE", "LC_MESSAGES", "LC_MONETARY", "LC_NUMERIC", "LC_TIME", "MON_1", "MON_10", "MON_11", "MON_12", "MON_2", "MON_3", "MON_4", "MON_5", "MON_6", "MON_7", "MON_8", "MON_9", "NOEXPR", "PM_STR", "RADIXCHAR", "THOUSEP", "T_FMT", "T_FMT_AMPM", "YESEXPR", "bind_textdomain_codeset", "bindtextdomain", "dcgettext", "dgettext", "getencoding", "gettext", "localeconv", "nl_langinfo", "setlocale", "strcoll", "strxfrm", "textdomain"]

__name__ = "_locale"

try:
    _number_index                                # noqa: B018  # PyNumber_Index
    _tp_name                                     # noqa: B018  # Py_TYPE(obj)->tp_name
    _sys                                         # noqa: B018  # the system calls, by name
    _lookup_special                              # noqa: B018  # _PyObject_LookupSpecial: the bound method in a tuple, or ()
    _buffer_bytes                                # noqa: B018  # a bytes's or bytearray's octets as an exact bytes: the runtime's (RL-698)
    _type_name                                   # noqa: B018  # _PyType_Name(Py_TYPE(x)): tp_name after its last dot, no attribute of the class (RL-767)
except NameError:
    def _arg_type(value: object) -> str:
        return "None" if value is None else _tp_name(value).encode()[:50].decode("utf-8", "ignore")

    from collections.abc import Callable
    from typing import Any

    def _missing(*args: object) -> Any:
        raise ImportError("this file needs the runtime's primitives")

    _number_index: Callable[..., int] = _missing
    _tp_name: Callable[..., str] = _missing
    _sys: Callable[..., Any] = _missing
    _lookup_special: Callable[..., tuple[Any, ...]] = _missing
    _buffer_bytes: Callable[..., bytes] = _missing

    def _type_name(value: object, limit: int | None = None) -> str:        # a stand-in for CPython's run of this file
        name = type(value).__name__
        return name.encode()[:limit].decode("utf-8", "ignore")

ABDAY_1 = 131072
ABDAY_2 = 131073
ABDAY_3 = 131074
ABDAY_4 = 131075
ABDAY_5 = 131076
ABDAY_6 = 131077
ABDAY_7 = 131078
ABMON_1 = 131086
ABMON_10 = 131095
ABMON_11 = 131096
ABMON_12 = 131097
ABMON_2 = 131087
ABMON_3 = 131088
ABMON_4 = 131089
ABMON_5 = 131090
ABMON_6 = 131091
ABMON_7 = 131092
ABMON_8 = 131093
ABMON_9 = 131094
ALT_DIGITS = 131119
AM_STR = 131110
CHAR_MAX = 127
CODESET = 14
CRNCYSTR = 262159
DAY_1 = 131079
DAY_2 = 131080
DAY_3 = 131081
DAY_4 = 131082
DAY_5 = 131083
DAY_6 = 131084
DAY_7 = 131085
D_FMT = 131113
D_T_FMT = 131112
ERA = 131116
ERA_D_FMT = 131118
ERA_D_T_FMT = 131120
ERA_T_FMT = 131121
LC_ALL = 6
LC_COLLATE = 3
LC_CTYPE = 0
LC_MESSAGES = 5
LC_MONETARY = 4
LC_NUMERIC = 1
LC_TIME = 2
MON_1 = 131098
MON_10 = 131107
MON_11 = 131108
MON_12 = 131109
MON_2 = 131099
MON_3 = 131100
MON_4 = 131101
MON_5 = 131102
MON_6 = 131103
MON_7 = 131104
MON_8 = 131105
MON_9 = 131106
NOEXPR = 327681
PM_STR = 131111
RADIXCHAR = 65536
THOUSEP = 65537
T_FMT = 131114
T_FMT_AMPM = 131115
YESEXPR = 327680
_DATE_FMT = 131180

_LANGINFO = frozenset((ABDAY_1, ABDAY_2, ABDAY_3, ABDAY_4, ABDAY_5, ABDAY_6, ABDAY_7, ABMON_1, ABMON_10, ABMON_11, ABMON_12, ABMON_2, ABMON_3, ABMON_4, ABMON_5, ABMON_6, ABMON_7, ABMON_8, ABMON_9, ALT_DIGITS, AM_STR, CODESET, CRNCYSTR, DAY_1, DAY_2, DAY_3, DAY_4, DAY_5, DAY_6, DAY_7, D_FMT, D_T_FMT, ERA, ERA_D_FMT, ERA_D_T_FMT, ERA_T_FMT, MON_1, MON_10, MON_11, MON_12, MON_2, MON_3, MON_4, MON_5, MON_6, MON_7, MON_8, MON_9, NOEXPR, PM_STR, RADIXCHAR, THOUSEP, T_FMT, T_FMT_AMPM, YESEXPR, _DATE_FMT))


class Error(Exception):
    pass


Error.__module__ = "locale"


def _positional(name: str, args: tuple[object, ...], kwds: dict[str, object], low: int, high: int) -> int:   # METH_FASTCALL, _PyArg_CheckPositional
    if kwds:
        raise TypeError("_locale." + name + "() takes no keyword arguments")
    n = len(args)
    if n < low:
        raise TypeError(name + " expected " + ("" if low == high else "at least ") + str(low) + " argument" + ("" if low == 1 else "s") + ", got " + str(n))
    if n > high:
        raise TypeError(name + " expected " + ("" if low == high else "at most ") + str(high) + " argument" + ("" if high == 1 else "s") + ", got " + str(n))
    return n


def _one(name: str, args: tuple[object, ...], kwds: dict[str, object]) -> object:   # METH_O
    if kwds:
        raise TypeError("_locale." + name + "() takes no keyword arguments")
    if len(args) != 1:
        raise TypeError("_locale." + name + "() takes exactly one argument (" + str(len(args)) + " given)")
    return args[0]


def _noargs(name: str, args: tuple[object, ...], kwds: dict[str, object]) -> None:   # METH_NOARGS
    if kwds:
        raise TypeError("_locale." + name + "() takes no keyword arguments")
    if args:
        raise TypeError("_locale." + name + "() takes no arguments (" + str(len(args)) + " given)")


def _c_string(value: object, what: str) -> bytes:   # the clinic's str: the C string as UTF-8 (PyUnicode_AsUTF8AndSize, strict), no null inside
    if not issubclass(type(value), str):
        raise TypeError(what + " must be str, not " + _arg_type(value))
    encoded = str.encode(value, "utf-8")
    if 0 in encoded:
        raise ValueError("embedded null character")
    return encoded


def _c_string_or_none(value: object, what: str) -> bytes | None:   # str(accept={str, NoneType})
    if value is None:
        return None
    if not issubclass(type(value), str):
        raise TypeError(what + " must be str or None, not " + _arg_type(value))
    return _c_string(value, what)


_CATEGORY = {RADIXCHAR: LC_NUMERIC, THOUSEP: LC_NUMERIC, YESEXPR: LC_MESSAGES, NOEXPR: LC_MESSAGES, CRNCYSTR: LC_MONETARY,
             CODESET: LC_CTYPE}                  # langinfo_constants: the category of an item's text; LC_TIME for the others


def _from_errno(result: object) -> object:       # a NULL from the C library: PyErr_SetFromErrno(PyExc_OSError)
    if issubclass(type(result), int):
        code = -result  # type: ignore[operator]
        if code == 4:                            # EINTR: run pending handlers first, as in posix._fail
            _sys("check")
        raise OSError(code, _sys("strerror", code) if code else "Error")
    return result


def _int(value: object) -> int:                  # PyLong_AsInt, as the clinic's int converter
    out = _number_index(value)
    if out > 2**31 - 1 or out < -(2**31):
        raise OverflowError("Python int too large to convert to C int")
    return out


def setlocale(*args: object, **kwds: object) -> str:
    n = _positional("setlocale", args, kwds, 1, 2)
    category = _int(args[0])
    locale = _c_string_or_none(args[1], "setlocale() argument 2") if n > 1 else None
    result = _sys("setlocale", category, locale)
    if result is None:
        raise Error("unsupported locale setting" if locale is not None else "locale query failed")
    return result  # type: ignore[no-any-return]


def localeconv(*args: object, **kwds: object) -> dict[str, object]:
    _noargs("localeconv", args, kwds)
    return dict(_sys("localeconv"))


def strcoll(*args: object, **kwds: object) -> int:
    _positional("strcoll", args, kwds, 2, 2)
    if not issubclass(type(args[0]), str):
        raise TypeError("strcoll() argument 1 must be str, not " + _arg_type(args[0]))
    if not issubclass(type(args[1]), str):
        raise TypeError("strcoll() argument 2 must be str, not " + _arg_type(args[1]))
    for s in args:                               # PyUnicode_AsWideCharString: no NUL in a C wide string
        if "\0" in str.__str__(s):  # type: ignore[arg-type]
            raise ValueError("embedded null character")
    return _sys("strcoll", str.__str__(args[0]), str.__str__(args[1]))  # type: ignore[no-any-return]


def strxfrm(*args: object, **kwds: object) -> str:
    string = _one("strxfrm", args, kwds)
    if not issubclass(type(string), str):
        raise TypeError("strxfrm() argument must be str, not " + _arg_type(string))
    if str.__contains__(string, "\0"):
        raise ValueError("embedded null character")
    return _sys("strxfrm", str.__str__(string))  # type: ignore[no-any-return]


def nl_langinfo(*args: object, **kwds: object) -> str:
    key = _int(_one("nl_langinfo", args, kwds))
    if key not in _LANGINFO:
        raise ValueError("unsupported langinfo constant")
    return _sys("nl_langinfo", key, _CATEGORY.get(key, LC_TIME))  # type: ignore[no-any-return]


def getencoding(*args: object, **kwds: object) -> str:
    _noargs("getencoding", args, kwds)
    return _sys("getencoding")  # type: ignore[no-any-return]


def gettext(*args: object, **kwds: object) -> str:
    msg = _one("gettext", args, kwds)
    return _sys("gettext", None, _c_string(msg, "gettext() argument"), None)  # type: ignore[no-any-return]


def dgettext(*args: object, **kwds: object) -> str:
    _positional("dgettext", args, kwds, 2, 2)
    domain = _c_string_or_none(args[0], "dgettext() argument 1")
    return _sys("gettext", domain, _c_string(args[1], "dgettext() argument 2"), None)  # type: ignore[no-any-return]


def dcgettext(*args: object, **kwds: object) -> str:
    _positional("dcgettext", args, kwds, 3, 3)
    domain = _c_string_or_none(args[0], "dcgettext() argument 1")
    msg = _c_string(args[1], "dcgettext() argument 2")
    return _sys("gettext", domain, msg, _int(args[2]))  # type: ignore[no-any-return]


def textdomain(*args: object, **kwds: object) -> str:
    domain = _one("textdomain", args, kwds)
    return _from_errno(_sys("textdomain", _c_string_or_none(domain, "textdomain() argument")))  # type: ignore[return-value]


def bindtextdomain(*args: object, **kwds: object) -> object:
    _positional("bindtextdomain", args, kwds, 2, 2)
    domain = _c_string(args[0], "bindtextdomain() argument 1")
    if not domain:
        raise Error("domain must be a non-empty string")
    dirname = args[1]
    if dirname is not None:                      # PyUnicode_FSConverter: a path, as the file system encodes it
        if not issubclass(type(dirname), (str, bytes)):
            try:                                 # PyOS_FSPath: the type's method, bound (RL-635); none where the binding
                fspath = _lookup_special(dirname, "__fspath__")   # raised and where it is None (RL-648, RL-649)
            except BaseException:
                fspath = ()
            if not fspath or fspath[0] is None:
                raise TypeError("expected str, bytes or os.PathLike object, not " + _type_name(dirname, 200))
            dirname = fspath[0]()
            if not issubclass(type(dirname), (str, bytes)):
                raise TypeError("expected " + _type_name(args[1], 200) + ".__fspath__() to return str or bytes, not " + _type_name(dirname, 200))
        dirname = str.encode(dirname, "utf-8", "surrogateescape") if issubclass(type(dirname), str) else _buffer_bytes(dirname)
        if 0 in dirname:
            raise ValueError("embedded null byte")
    return _from_errno(_sys("bindtextdomain", domain, dirname))


def bind_textdomain_codeset(*args: object, **kwds: object) -> object:
    _positional("bind_textdomain_codeset", args, kwds, 2, 2)
    domain = _c_string(args[0], "bind_textdomain_codeset() argument 1")
    codeset = _c_string_or_none(args[1], "bind_textdomain_codeset() argument 2")
    return _sys("bind_textdomain_codeset", domain, codeset)
