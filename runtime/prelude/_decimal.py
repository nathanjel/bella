"""_decimal, in Python (Modules/_decimal/_decimal.c) over libmpdec 4.0.0 itself (runtime/src/decimal.cpp over decimal_core.hpp,
runtime/vendor/mpdecimal-4.0.0; licence entry L-11): Decimal, Context and its signal dicts, the signals and conditions, the
current context in a context variable, localcontext's manager, IEEEContext and the constants. A Decimal holds its mpd_t packed
in bytes (flags, exponent, digits, the allocation it had, the words); libmpdec's calls run in C++ on packed numbers and packed
contexts. Which call, in what order, which status reaches which context and every message are the C module's, here."""

__all__ = ["getcontext", "setcontext", "localcontext", "IEEEContext", "__getattr__", "Decimal", "Context", "DecimalTuple",
           "DecimalException", "Clamped", "Rounded", "Inexact", "Subnormal", "Underflow", "Overflow", "DivisionByZero",
           "FloatOperation", "InvalidOperation", "ConversionSyntax", "DivisionImpossible", "DivisionUndefined", "InvalidContext",
           "DefaultContext", "HAVE_CONTEXTVAR", "HAVE_THREADS", "BasicContext", "ExtendedContext", "MAX_PREC", "MAX_EMAX",
           "MIN_EMIN", "MIN_ETINY", "IEEE_CONTEXT_MAX_BITS", "ROUND_UP", "ROUND_DOWN", "ROUND_CEILING", "ROUND_FLOOR",
           "ROUND_HALF_UP", "ROUND_HALF_DOWN", "ROUND_HALF_EVEN", "ROUND_05UP", "SPEC_VERSION", "__libmpdec_version__"]

__name__ = "_decimal"

__hidden_classes__ = ["SignalDictMixin", "ContextManager"]   # decimal.SignalDictMixin and decimal.ContextManager: no names of it
__python_classes__ = ["DecimalTuple"]            # collections.namedtuple's class, in CPython too: exported as it is, no C type

try:
    _bella_new_instance                          # noqa: B018  # tp_alloc: this type's __new__ makes its instance
    _bella_refuse                                # noqa: B018  # a facility phase 1 lacks, where it would run
    _tp_name                                     # noqa: B018  # Py_TYPE(o)->tp_name
    _number_index                                # noqa: B018  # PyNumber_Index
    _unpack_keywords                             # noqa: B018  # _PyArg_UnpackKeywords
    _warn                                        # noqa: B018  # PyErr_WarnEx(category, message, 1): a message and the category's name
    _repr_text                                   # noqa: B018  # %R: the characters of an object's repr, an exact str (RL-748's class)
    _mpd                                         # noqa: B018  # decimal.cpp: libmpdec's calls on packed numbers, by number
    _context_var_type                            # noqa: B018  # Python/context.c's ContextVar, which CPython's C has without an import
except NameError:
    def _arg_type(value: object) -> str:
        return "None" if value is None else _tp_name(value).encode()[:50].decode("utf-8", "ignore")

    from collections.abc import Callable
    from typing import Any

    def _missing(*args: object) -> Any:
        raise ImportError("this file needs the runtime's primitives")

    _import_module_attr: Callable[[str, str], Any] = _missing

    _bella_new_instance = object.__new__
    _bella_refuse: Callable[..., Any] = _missing
    _unpack_keywords: Callable[..., Any] = _missing
    _warn: Callable[..., Any] = _missing
    _mpd: Callable[..., Any] = _missing

    def _tp_name(o: object) -> str:
        return type(o).__name__

    def _number_index(o: object) -> int:
        import operator
        return operator.index(o)

    def _repr_text(value: object) -> str:        # a stand-in for CPython's run of this file
        return str.__str__(repr(value))

    def _context_var_type() -> Any:
        from _contextvars import ContextVar
        return ContextVar


# ---- libmpdec's numbers (mpdecimal.h) and decimal_core.hpp's operations --------------------------------------------------

_CLAMPED = 0x1
_CONVERSION_SYNTAX = 0x2
_DIVISION_BY_ZERO = 0x4
_DIVISION_IMPOSSIBLE = 0x8
_DIVISION_UNDEFINED = 0x10
_FPU_ERROR = 0x20
_INEXACT = 0x40
_INVALID_CONTEXT = 0x80
_INVALID_OPERATION = 0x100
_MALLOC_ERROR = 0x200
_FLOAT_OPERATION = 0x400                         # MPD_Not_implemented, which _decimal.c names MPD_Float_operation
_OVERFLOW = 0x800
_ROUNDED = 0x1000
_SUBNORMAL = 0x2000
_UNDERFLOW = 0x4000
_IEEE_INVALID = (_CONVERSION_SYNTAX | _DIVISION_IMPOSSIBLE | _DIVISION_UNDEFINED | _FPU_ERROR | _INVALID_CONTEXT
                 | _INVALID_OPERATION | _MALLOC_ERROR)

_NEG = 1                                         # a packed number's first byte: the mpd_t's flags
_INF = 2
_NAN = 4
_SNAN = 8
_SPECIAL = _INF | _NAN | _SNAN

_HALF_EVEN = 6
_ROUND_DOWN_ = 1
_ROUND_CEILING_ = 2
_ROUND_FLOOR_ = 3

_SSIZE_MIN = -(2**63)
_SSIZE_MAX = 2**63 - 1

_FROM_TEXT = 1
_FROM_TEXT_EXACT = 2
_FROM_INT = 3
_FROM_INT_EXACT = 4
_FROM_FLOAT_EXACT = 5
_FROM_FLOAT = 6
_COPY = 7
_APPLY = 8
_SPECIAL_VALUE = 9
_MINUS = 20
_PLUS = 21
_ABS = 22
_EXP = 23
_LN = 24
_LOG10 = 25
_NEXT_MINUS = 26
_NEXT_PLUS = 27
_REDUCE = 28
_SQRT = 29
_INVERT = 30
_LOGB = 31
_ROUND_TO_INT = 32
_ROUND_TO_INTX = 33
_ADD = 40
_SUB = 41
_MUL = 42
_DIV = 43
_REM = 44
_DIVINT = 45
_COMPARE = 46
_COMPARE_SIGNAL = 47
_MAX = 48
_MAX_MAG = 49
_MIN = 50
_MIN_MAG = 51
_NEXT_TOWARD = 52
_REM_NEAR = 53
_AND = 54
_OR = 55
_XOR = 56
_ROTATE = 57
_SCALEB = 58
_SHIFT = 59
_QUANTIZE = 60
_POW = 61
_FMA = 70
_POWMOD = 71
_DIVMOD = 72
_COPY_SIGN = 73
_COPY_ABS = 74
_COPY_NEGATE = 75
_COMPARE_TOTAL = 76
_COMPARE_TOTAL_MAG = 77
_CMP = 78
_SAME_QUANTUM = 79
_IS_NORMAL = 80
_IS_SUBNORMAL = 81
_NUMBER_CLASS = 82
_ROUND_DIGITS = 83
_TO_INT = 84
_COEFFICIENT = 85
_COEFF_DIGITS = 86
_TO_SCI = 87
_TO_ENG = 88
_FORMAT = 89
_HASH = 90
_VERSION = 91

_FORMAT_FALLBACK = 1                             # decimal_core.hpp's FormatCode
_FORMAT_BAD_OVERRIDE = 2
_FORMAT_LIMITS = 3
_FORMAT_BAD_LOCALE = 4
_FORMAT_BAD_CHAR = 5

_EQ = 2                                          # the rich comparisons' numbers (object.h)
_NE = 3
_LT = 0
_LE = 1
_GT = 4
_GE = 5

_ABSENT: object = object()

MAX_PREC = 999999999999999999
MAX_EMAX = 999999999999999999
MIN_EMIN = -999999999999999999
MIN_ETINY = MIN_EMIN - (MAX_PREC - 1)
IEEE_CONTEXT_MAX_BITS = 512
ROUND_UP = "ROUND_UP"
ROUND_DOWN = "ROUND_DOWN"
ROUND_CEILING = "ROUND_CEILING"
ROUND_FLOOR = "ROUND_FLOOR"
ROUND_HALF_UP = "ROUND_HALF_UP"
ROUND_HALF_DOWN = "ROUND_HALF_DOWN"
ROUND_HALF_EVEN = "ROUND_HALF_EVEN"
ROUND_05UP = "ROUND_05UP"
SPEC_VERSION = "1.70"
__libmpdec_version__ = _mpd(_VERSION)
HAVE_CONTEXTVAR = True
HAVE_THREADS = True

# state->round_map: mpd_round_string without ROUND_TRUNC (_PY_DEC_ROUND_GUARD), interned
_ROUND_MAP = (ROUND_UP, ROUND_DOWN, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, ROUND_HALF_DOWN, ROUND_HALF_EVEN, ROUND_05UP)
_ROUND_STRINGS = _ROUND_MAP + ("ROUND_TRUNC",)   # mpd_round_string, which context_repr and __reduce__ print

_INVALID_ROUNDING = """valid values for rounding are:
  [ROUND_CEILING, ROUND_FLOOR, ROUND_UP, ROUND_DOWN,
   ROUND_HALF_UP, ROUND_HALF_DOWN, ROUND_HALF_EVEN,
   ROUND_05UP]"""
_INVALID_SIGNALS = """valid values for signals are:
  [InvalidOperation, FloatOperation, DivisionByZero,
   Overflow, Underflow, Subnormal, Inexact, Rounded,
   Clamped]"""
_INVALID_SIGNALDICT = "invalid signal dict"

# dec_signal_string: the names mpd_lsnprint_signals prints, by bit
_SIGNAL_STRINGS = ("Clamped", "InvalidOperation", "DivisionByZero", "InvalidOperation", "InvalidOperation", "InvalidOperation",
                   "Inexact", "InvalidOperation", "InvalidOperation", "InvalidOperation", "FloatOperation", "Overflow", "Rounded",
                   "Subnormal", "Underflow")
_SIGNAL_FQNAMES = ("decimal.InvalidOperation", "decimal.FloatOperation", "decimal.DivisionByZero", "decimal.Overflow",
                   "decimal.Underflow", "decimal.Subnormal", "decimal.Inexact", "decimal.Rounded", "decimal.Clamped")


def _pack_context(prec: int, emax: int, emin: int, rnd: int, clamp: int) -> bytes:   # decimal_core.hpp's context_of
    return (prec.to_bytes(8, "little", signed=True) + emax.to_bytes(8, "little", signed=True)
            + emin.to_bytes(8, "little", signed=True) + rnd.to_bytes(4, "little", signed=True)
            + clamp.to_bytes(4, "little", signed=True))


_MAXCTX = _pack_context(MAX_PREC, MAX_EMAX, MIN_EMIN, _HALF_EVEN, 0)   # mpd_maxcontext
_ROUND_BYTES = tuple(r.to_bytes(4, "little", signed=True) for r in range(9))
_ZERO_EXP = bytes(8)


def _with_round(c: bytes, rnd: int) -> bytes:   # a working context: the context with another rounding
    return c[:24] + _ROUND_BYTES[rnd] + c[28:]


# ---- the signals and the conditions (PyErr_NewException, in _decimal_exec's order) -------------------------------------------

class DecimalException(ArithmeticError):
    pass


class Clamped(DecimalException):
    pass


class Rounded(DecimalException):
    pass


class Inexact(DecimalException):
    pass


class Subnormal(DecimalException):
    pass


class Underflow(Inexact, Rounded, Subnormal):
    pass


class Overflow(Inexact, Rounded):
    pass


class DivisionByZero(DecimalException, ZeroDivisionError):
    pass


class FloatOperation(DecimalException, TypeError):
    pass


class InvalidOperation(DecimalException):
    pass


class ConversionSyntax(InvalidOperation):
    pass


class DivisionImpossible(InvalidOperation):
    pass


class DivisionUndefined(InvalidOperation, ZeroDivisionError):
    pass


class InvalidContext(InvalidOperation):
    pass


for _c in (DecimalException, Clamped, Rounded, Inexact, Subnormal, Underflow, Overflow, DivisionByZero, FloatOperation,
           InvalidOperation, ConversionSyntax, DivisionImpossible, DivisionUndefined, InvalidContext):
    _c.__module__ = "decimal"
del _c

# signal_map and cond_map: the exceptions with their libmpdec flags, in the C's order (state->SignalTuple is _SIGNALS)
_SIGNALS = (InvalidOperation, FloatOperation, DivisionByZero, Overflow, Underflow, Subnormal, Inexact, Rounded, Clamped)
_SIGNAL_FLAGS = (_IEEE_INVALID, _FLOAT_OPERATION, _DIVISION_BY_ZERO, _OVERFLOW, _UNDERFLOW, _SUBNORMAL, _INEXACT, _ROUNDED,
                 _CLAMPED)
_CONDITIONS = (InvalidOperation, ConversionSyntax, DivisionImpossible, DivisionUndefined, InvalidContext)
_CONDITION_FLAGS = (_INVALID_OPERATION, _CONVERSION_SYNTAX, _DIVISION_IMPOSSIBLE, _DIVISION_UNDEFINED, _INVALID_CONTEXT)


def _flags_as_exception(flags: int) -> type:
    for ex, flag in zip(_SIGNALS, _SIGNAL_FLAGS, strict=True):
        if flags & flag:
            return ex
    raise RuntimeError("internal error in flags_as_exception")


def _exception_as_flag(ex: object) -> int:       # KeyError for anything but a signal (the C's identity test)
    for signal, flag in zip(_SIGNALS, _SIGNAL_FLAGS, strict=True):
        if signal is ex:
            return flag
    raise KeyError(_INVALID_SIGNALS)


def _flags_as_list(flags: int) -> list[type]:
    out: list[type] = []
    for ex, flag in zip(_CONDITIONS, _CONDITION_FLAGS, strict=True):
        if flags & flag:
            out.append(ex)
    for ex, flag in zip(_SIGNALS[1:], _SIGNAL_FLAGS[1:], strict=True):
        if flags & flag:
            out.append(ex)
    return out


def _signals_as_list(flags: int) -> list[type]:
    return [ex for ex, flag in zip(_SIGNALS, _SIGNAL_FLAGS, strict=True) if flags & flag]


def _list_as_flags(value: list[object]) -> int:  # the list's own items, as PyList_GetItem reads them
    flags = 0
    for j in range(list.__len__(value)):
        flags |= _exception_as_flag(list.__getitem__(value, j))
    return flags


def _any_dict_size(value: object) -> int:
    if issubclass(type(value), dict):
        return dict.__len__(value)  # type: ignore[arg-type]
    return frozendict.__len__(value)  # type: ignore[arg-type, name-defined]  # noqa: F821


def _any_dict_get(value: object, key: object) -> object:   # PyDict_GetItemWithError: the dict's own lookup
    if issubclass(type(value), dict):
        return dict.get(value, key, _ABSENT)  # type: ignore[arg-type]
    return frozendict.get(value, key, _ABSENT)  # type: ignore[name-defined]  # noqa: F821


def _is_any_dict(value: object) -> bool:         # PyAnyDict_Check
    return issubclass(type(value), dict) or issubclass(type(value), frozendict)  # type: ignore[name-defined]  # noqa: F821


def _dict_flags(value: object) -> int | None:    # dict_as_flags on a dict: None where the C says DEC_INVALID_SIGNALS
    if _any_dict_size(value) != 9:
        return None
    flags = 0
    for ex, flag in zip(_SIGNALS, _SIGNAL_FLAGS, strict=True):
        b = _any_dict_get(value, ex)
        if b is _ABSENT:
            return None
        if b:
            flags |= flag
    return flags


def _dict_as_flags(value: object) -> int:
    if not _is_any_dict(value):
        raise TypeError("argument must be a signal dict")
    flags = _dict_flags(value)
    if flags is None:
        raise KeyError(_INVALID_SIGNALDICT)
    return flags


def _signals_text(flags: int) -> str:            # mpd_lsnprint_signals with dec_signal_string
    parts: list[str] = []
    ieee_done = False
    for j in range(15):
        f = flags & (1 << j)
        if f:
            if f & _IEEE_INVALID:
                if ieee_done:
                    continue
                ieee_done = True
            parts.append(_SIGNAL_STRINGS[j])
    return "[" + ", ".join(parts) + "]"


def _addstatus(ctx: Context, status: int) -> None:   # dec_addstatus: the flags, and the first trapped signal raised
    cell = ctx._sc
    cell[0] |= status
    if status & (ctx._tc[0] | _MALLOC_ERROR):
        if status & _MALLOC_ERROR:
            raise MemoryError
        trapped = ctx._tc[0] & status
        raise _flags_as_exception(trapped)(_flags_as_list(trapped))


def _getround(value: object) -> int:
    if issubclass(type(value), str):
        for i, s in enumerate(_ROUND_MAP):
            if value is s:
                return i
        for i, s in enumerate(_ROUND_MAP):
            if str.__eq__(value, s):  # type: ignore[arg-type]
                return i
    raise TypeError(_INVALID_ROUNDING)


def _as_ssize(value: object) -> int:             # PyLong_AsSsize_t: an int's own value, no __index__
    if not issubclass(type(value), int):
        raise TypeError("an integer is required")
    v = int.__index__(value)  # type: ignore[arg-type]
    if v < _SSIZE_MIN or v > _SSIZE_MAX:
        raise OverflowError("Python int too large to convert to C ssize_t")
    return v


def _as_long(value: object) -> int:              # PyLong_AsLong on an int
    v = int.__index__(value)  # type: ignore[arg-type]
    if v < _SSIZE_MIN or v > _SSIZE_MAX:
        raise OverflowError("Python int too large to convert to C long")
    return v


# ---- the clinic's and the method tables' argument rules -------------------------------------------------------------------

def _noargs(qualname: str, args: tuple[object, ...], kwds: dict[str, object]) -> None:   # METH_NOARGS
    if kwds:
        raise TypeError(qualname + "() takes no keyword arguments")
    if args:
        raise TypeError(qualname + "() takes no arguments (" + str(len(args)) + " given)")


def _one(qualname: str, args: tuple[object, ...], kwds: dict[str, object]) -> object:   # METH_O
    if kwds:
        raise TypeError(qualname + "() takes no keyword arguments")
    if len(args) != 1:
        raise TypeError(qualname + "() takes exactly one argument (" + str(len(args)) + " given)")
    return args[0]


def _no_parameters(fname: str, args: tuple[object, ...], kwds: dict[str, object]) -> None:   # a defining_class method, no others
    if args or kwds:
        raise TypeError(fname + "() takes no arguments")


def _positional(qualname: str, fname: str, least: int, most: int, args: tuple[object, ...], kwds: dict[str, object]) -> None:
    if kwds:                                     # METH_FASTCALL: _PyArg_CheckPositional
        raise TypeError(qualname + "() takes no keyword arguments")
    n = len(args)
    if n < least:
        raise TypeError(fname + " expected " + ("" if least == most else "at least ") + str(least) + " argument"
                        + ("" if least == 1 else "s") + ", got " + str(n))
    if n > most:
        raise TypeError(fname + " expected " + ("" if least == most else "at most ") + str(most) + " argument"
                        + ("" if most == 1 else "s") + ", got " + str(n))


_X = ("",)
_XY = ("", "")
_XYZ = ("", "", "")
_CONTEXT = ("context",)
_OTHER_CONTEXT = ("other", "context")
_ROUNDING_CONTEXT = ("rounding", "context")


def _x(fname: str, args: tuple[object, ...], kwds: dict[str, object]) -> object:   # (x, /)
    return _unpack_keywords(fname, _X, 1, 1, 1, 0, args, kwds, _ABSENT)[0]


def _xy(fname: str, args: tuple[object, ...], kwds: dict[str, object]) -> list[object]:   # (x, y, /)
    return _unpack_keywords(fname, _XY, 2, 2, 2, 0, args, kwds, _ABSENT)  # type: ignore[no-any-return]


def _context_arg(fname: str, args: tuple[object, ...], kwds: dict[str, object]) -> object:   # (context=None)
    return _unpack_keywords(fname, _CONTEXT, 0, 0, 1, 0, args, kwds, None)[0]


def _other_context(fname: str, args: tuple[object, ...], kwds: dict[str, object]) -> list[object]:   # (other, context=None)
    return _unpack_keywords(fname, _OTHER_CONTEXT, 0, 1, 2, 0, args, kwds, None)  # type: ignore[no-any-return]


# ---- the signal dicts --------------------------------------------------------------------------------------------------------

def _sd_null(w: object) -> bool:
    """SdFlagAddr(w) == NULL in signaldict_richcompare, which reads the word after the other operand's header whatever its
    type (CPython's bug gh-158063, open): a signal dict's pointer, the size of a dict, a list, a tuple, a str, a bytes or a
    bytearray, an int's tag (never zero), a float's or a complex's first double. Any other object's memory is no value a
    program could know, None's included (the read goes past it, to whatever the pinned binary's linker put there): that
    comparison stops (the author's B, 2026-12-03)."""
    t = type(w)
    if issubclass(t, SignalDictMixin):
        return w._cell is None  # type: ignore[attr-defined]
    if issubclass(t, dict):
        return dict.__len__(w) == 0  # type: ignore[arg-type]
    if issubclass(t, frozendict):  # type: ignore[name-defined]  # noqa: F821
        return frozendict.__len__(w) == 0  # type: ignore[name-defined]  # noqa: F821
    for base in (list, tuple, str, bytes, bytearray):
        if issubclass(t, base):
            return base.__len__(w) == 0  # type: ignore[attr-defined, no-any-return]
    if issubclass(t, int):
        return False
    if issubclass(t, float):
        return float.hex(float.__float__(w)) == "0x0.0p+0"  # type: ignore[arg-type]
    if issubclass(t, complex):
        return float.hex(complex.__complex__(w).real) == "0x0.0p+0"  # type: ignore[arg-type]
    _bella_refuse("comparing a decimal signal dict with a '" + _tp_name(w) + "' object (CPython's signaldict_richcompare "
                  "reads that object's memory as a signal dict's)")
    return False


def _sd_richcompare(v: SignalDictMixin, w: object, op: int) -> object:
    if v._cell is None or _sd_null(w):
        raise ValueError(_INVALID_SIGNALDICT)
    if op == _EQ or op == _NE:
        if type(w) is SignalDict:
            return (v._cell[0] == w._cell[0]) ^ (op == _NE)  # type: ignore[attr-defined]
        if _is_any_dict(w):
            flags = _dict_flags(w)
            if flags is not None:
                return (v._cell[0] == flags) ^ (op == _NE)
    return NotImplemented


class SignalDictMixin:
    __slots__ = ("_cell",)                       # the context's traps or status, a list of one int; None for no context
    __module__ = "decimal"

    def __alloc__(self) -> None:
        self._cell = None

    def __init__(self, *args: object, **kwds: object) -> None:   # signaldict_init
        self._cell = None

    def __repr__(self) -> str:
        cell = self._cell
        if cell is None:
            raise ValueError(_INVALID_SIGNALDICT)
        bits = cell[0]
        parts = ["<class '" + name + "'>:" + ("True" if bits & flag else "False") for name, flag in zip(_SIGNAL_FQNAMES, _SIGNAL_FLAGS, strict=True)]
        return "{" + ", ".join(parts) + "}"

    __hash__ = None  # type: ignore[assignment]

    def __lt__(self, other: object) -> object:
        return _sd_richcompare(self, other, _LT)

    def __le__(self, other: object) -> object:
        return _sd_richcompare(self, other, _LE)

    def __eq__(self, other: object) -> object:  # type: ignore[override]
        return _sd_richcompare(self, other, _EQ)

    def __ne__(self, other: object) -> object:  # type: ignore[override]
        return _sd_richcompare(self, other, _NE)

    def __gt__(self, other: object) -> object:
        return _sd_richcompare(self, other, _GT)

    def __ge__(self, other: object) -> object:
        return _sd_richcompare(self, other, _GE)

    def __iter__(self) -> object:
        if self._cell is None:
            raise ValueError(_INVALID_SIGNALDICT)
        return tuple.__iter__(_SIGNALS)

    def __len__(self) -> int:
        if self._cell is None:
            raise ValueError(_INVALID_SIGNALDICT)
        return 9

    def __getitem__(self, key: object) -> bool:
        cell = self._cell
        if cell is None:
            raise ValueError(_INVALID_SIGNALDICT)
        return bool(cell[0] & _exception_as_flag(key))

    def __setitem__(self, key: object, value: object) -> None:
        cell = self._cell
        if cell is None:
            raise ValueError(_INVALID_SIGNALDICT)
        flag = _exception_as_flag(key)
        if value:
            cell[0] |= flag
        else:
            cell[0] &= ~flag

    def __delitem__(self, key: object) -> None:
        if self._cell is None:
            raise ValueError(_INVALID_SIGNALDICT)
        raise ValueError("signal keys cannot be deleted")

    def copy(self, *args: object, **kwds: object) -> dict[type, bool]:
        _noargs("SignalDictMixin.copy", args, kwds)
        cell = self._cell
        if cell is None:
            raise ValueError(_INVALID_SIGNALDICT)
        return {ex: bool(cell[0] & flag) for ex, flag in zip(_SIGNALS, _SIGNAL_FLAGS, strict=True)}


class _SignalDicts:                              # context_clear's part: a dying context leaves its signal dicts with no flags
    __bella_dealloc__ = True                     # its __del__ is C dealloc code: the collection's finaliser pass leaves it (RL-908)
    __slots__ = ("_a_traps", "_b_flags")

    def __del__(self) -> None:
        self._a_traps._cell = None
        self._b_flags._cell = None


# ---- the context --------------------------------------------------------------------------------------------------------------

_templates: list[Context | None] = [None, None, None]   # state->default_, basic_ and extended_context_template


def _context_va(context: object) -> Context:     # CONTEXT_CHECK_VA
    if context is None:
        return _current()
    if not issubclass(type(context), Context):
        raise TypeError("optional argument must be a context")
    return context  # type: ignore[return-value]


def _refresh(ctx: Context) -> None:              # the packed mpd_context_t the operations are given
    ctx._c = _pack_context(ctx._prec, ctx._emax, ctx._emin, ctx._round, ctx._clamp)


def _set_prec(ctx: Context, value: object) -> None:
    x = _as_ssize(value)
    if x <= 0 or x > MAX_PREC:
        raise ValueError("valid range for prec is [1, MAX_PREC]")
    ctx._prec = x
    _refresh(ctx)


def _set_emin(ctx: Context, value: object) -> None:
    x = _as_ssize(value)
    if x > 0 or x < MIN_EMIN:
        raise ValueError("valid range for Emin is [MIN_EMIN, 0]")
    ctx._emin = x
    _refresh(ctx)


def _set_emax(ctx: Context, value: object) -> None:
    x = _as_ssize(value)
    if x < 0 or x > MAX_EMAX:
        raise ValueError("valid range for Emax is [0, MAX_EMAX]")
    ctx._emax = x
    _refresh(ctx)


def _set_round(ctx: Context, value: object) -> None:
    ctx._round = _getround(value)
    _refresh(ctx)


def _set_capitals(ctx: Context, value: object) -> None:
    x = _as_ssize(value)
    if x != 0 and x != 1:
        raise ValueError("valid values for capitals are 0 or 1")
    ctx._caps = x


def _set_clamp(ctx: Context, value: object) -> None:
    x = _as_ssize(value)
    if x != 0 and x != 1:                        # BOUNDS_CHECK makes a value out of an int's range INT_MAX: refused alike
        raise ValueError("valid values for clamp are 0 or 1")
    ctx._clamp = x
    _refresh(ctx)


def _signal_dict_bits(value: object) -> int:     # SdFlags(value) of an exact SignalDict
    cell = value._cell  # type: ignore[attr-defined]
    if cell is None:
        # CPython's bug gh-161389, fixed after 3.15.2 (a ValueError from 3.15.3): the stop stays until the pin moves to a
        # release with the fix, and that release's answer is recorded then (the author's A, 2026-12-03)
        _bella_refuse("a decimal signal dict with no context given to a context's traps or flags (CPython's "
                      "context_settraps_dict and context_setstatus_dict read through its null pointer)")
    return cell[0]  # type: ignore[no-any-return]


def _set_traps_dict(ctx: Context, value: object) -> None:
    ctx._tc[0] = _signal_dict_bits(value) if type(value) is SignalDict else _dict_as_flags(value)


def _set_status_dict(ctx: Context, value: object) -> None:
    ctx._sc[0] = _signal_dict_bits(value) if type(value) is SignalDict else _dict_as_flags(value)


def _setattrs(ctx: Context, prec: object, rounding: object, emin: object, emax: object, capitals: object, clamp: object,
              status: object, traps: object) -> None:   # context_setattrs
    if prec is not None:
        _set_prec(ctx, prec)
    if rounding is not None:
        _set_round(ctx, rounding)
    if emin is not None:
        _set_emin(ctx, emin)
    if emax is not None:
        _set_emax(ctx, emax)
    if capitals is not None:
        _set_capitals(ctx, capitals)
    if clamp is not None:
        _set_clamp(ctx, clamp)
    if traps is not None:
        if issubclass(type(traps), list):
            ctx._tc[0] = _list_as_flags(traps)  # type: ignore[arg-type]
        else:
            _set_traps_dict(ctx, traps)
    if status is not None:
        if issubclass(type(status), list):
            ctx._sc[0] = _list_as_flags(status)  # type: ignore[arg-type]
        else:
            _set_status_dict(ctx, status)


def _context_copy(v: Context) -> Context:        # context_copy: a Context, whatever v's class
    copy = Context()
    copy._prec = v._prec
    copy._emax = v._emax
    copy._emin = v._emin
    copy._round = v._round
    copy._clamp = v._clamp
    copy._tc[0] = v._tc[0]
    copy._sc[0] = v._sc[0]
    copy._caps = v._caps
    copy._c = v._c
    return copy


_INIT_NAMES = ("prec", "rounding", "Emin", "Emax", "capitals", "clamp", "flags", "traps")


class Context:
    __slots__ = ("_prec", "_emax", "_emin", "_round", "_clamp", "_caps", "_tc", "_sc", "_traps_dict", "_flags_dict", "_end",
                 "_c")
    __untraversed__ = ("_prec", "_emax", "_emin", "_round", "_clamp", "_caps", "_tc", "_sc", "_end", "_c")   # context_traverse:
    # the two signal dicts

    def __new__(cls, *args: object, **kwds: object) -> Context:   # context_new: the arguments are __init__'s
        self = _bella_new_instance(cls)
        traps = SignalDict()
        flags = SignalDict()
        t = _templates[0]
        if t is not None:
            self._prec, self._emax, self._emin, self._round, self._clamp = t._prec, t._emax, t._emin, t._round, t._clamp
            self._tc = [t._tc[0]]
            self._sc = [t._sc[0]]
            self._c = t._c
        else:                                    # dflt_ctx
            self._prec, self._emax, self._emin, self._round, self._clamp = 28, 999999, -999999, _HALF_EVEN, 0
            self._tc = [_IEEE_INVALID | _DIVISION_BY_ZERO | _OVERFLOW]
            self._sc = [0]
            _refresh(self)
        traps._cell = self._tc
        flags._cell = self._sc
        self._traps_dict = traps
        self._flags_dict = flags
        self._caps = 1
        end = _bella_new_instance(_SignalDicts)
        end._a_traps = traps
        end._b_flags = flags
        self._end = end
        return self  # type: ignore[no-any-return]

    def __repr__(self) -> str:
        return ("Context(prec=" + str(self._prec) + ", rounding=" + _ROUND_STRINGS[self._round] + ", Emin=" + str(self._emin)
                + ", Emax=" + str(self._emax) + ", capitals=" + str(self._caps) + ", clamp=" + str(self._clamp) + ", flags="
                + _signals_text(self._sc[0]) + ", traps=" + _signals_text(self._tc[0]) + ")")

    def __getattribute__(self, name: str) -> object:   # context_getattr
        if issubclass(type(name), str):
            if str.__eq__(name, "traps"):
                return self._traps_dict
            if str.__eq__(name, "flags"):
                return self._flags_dict
        return object.__getattribute__(self, name)

    def __setattr__(self, name: str, value: object) -> None:   # context_setattr
        if issubclass(type(name), str):
            if str.__eq__(name, "traps"):
                _set_traps_dict(self, value)
                return
            if str.__eq__(name, "flags"):
                _set_status_dict(self, value)
                return
        object.__setattr__(self, name, value)

    def __delattr__(self, name: str) -> None:
        raise AttributeError("context attributes cannot be deleted")

    def __init__(self, *args: object, **kwds: object) -> None:   # context_init
        prec, rounding, emin, emax, capitals, clamp, status, traps = _unpack_keywords(
            "Context", _INIT_NAMES, 0, 0, 8, 0, args, kwds, None)
        _setattrs(self, prec, rounding, emin, emax, capitals, clamp, status, traps)

    # unary arithmetic
    def abs(self, *args: object, **kwds: object) -> Decimal:
        """Return the absolute value of x."""
        return _ctx_unary(_ABS, self, _x("abs", args, kwds))

    def exp(self, *args: object, **kwds: object) -> Decimal:
        """Return e ** x."""
        return _ctx_unary(_EXP, self, _x("exp", args, kwds))

    def ln(self, *args: object, **kwds: object) -> Decimal:
        """Return the natural (base e) logarithm of x."""
        return _ctx_unary(_LN, self, _x("ln", args, kwds))

    def log10(self, *args: object, **kwds: object) -> Decimal:
        """Return the base 10 logarithm of x."""
        return _ctx_unary(_LOG10, self, _x("log10", args, kwds))

    def minus(self, *args: object, **kwds: object) -> Decimal:
        """Minus corresponds to unary prefix minus in Python.

This operation applies the context to the result."""
        return _ctx_unary(_MINUS, self, _x("minus", args, kwds))

    def next_minus(self, *args: object, **kwds: object) -> Decimal:
        """Return the largest representable number smaller than x."""
        return _ctx_unary(_NEXT_MINUS, self, _x("next_minus", args, kwds))

    def next_plus(self, *args: object, **kwds: object) -> Decimal:
        """Return the smallest representable number larger than x."""
        return _ctx_unary(_NEXT_PLUS, self, _x("next_plus", args, kwds))

    def normalize(self, *args: object, **kwds: object) -> Decimal:
        """Reduce x to its simplest form. Alias for reduce(x)."""
        return _ctx_unary(_REDUCE, self, _x("normalize", args, kwds))

    def plus(self, *args: object, **kwds: object) -> Decimal:
        """Plus corresponds to the unary prefix plus operator in Python.

This operation applies the context to the result."""
        return _ctx_unary(_PLUS, self, _x("plus", args, kwds))

    def to_integral(self, *args: object, **kwds: object) -> Decimal:
        """Identical to to_integral_value(x)."""
        return _ctx_unary(_ROUND_TO_INT, self, _x("to_integral", args, kwds))

    def to_integral_exact(self, *args: object, **kwds: object) -> Decimal:
        """Round to an integer. Signal if the result is rounded or inexact."""
        return _ctx_unary(_ROUND_TO_INTX, self, _x("to_integral_exact", args, kwds))

    def to_integral_value(self, *args: object, **kwds: object) -> Decimal:
        """Round to an integer."""
        return _ctx_unary(_ROUND_TO_INT, self, _x("to_integral_value", args, kwds))

    def sqrt(self, *args: object, **kwds: object) -> Decimal:
        """Square root of a non-negative number to context precision."""
        return _ctx_unary(_SQRT, self, _x("sqrt", args, kwds))

    # binary arithmetic
    def add(self, *args: object, **kwds: object) -> Decimal:
        """Return the sum of x and y."""
        return _ctx_binary(_ADD, self, *_xy("add", args, kwds))

    def compare(self, *args: object, **kwds: object) -> Decimal:
        """Compare x and y numerically."""
        return _ctx_binary(_COMPARE, self, *_xy("compare", args, kwds))

    def compare_signal(self, *args: object, **kwds: object) -> Decimal:
        """Compare x and y numerically.  All NaNs signal."""
        return _ctx_binary(_COMPARE_SIGNAL, self, *_xy("compare_signal", args, kwds))

    def divide(self, *args: object, **kwds: object) -> Decimal:
        """Return x divided by y."""
        return _ctx_binary(_DIV, self, *_xy("divide", args, kwds))

    def divide_int(self, *args: object, **kwds: object) -> Decimal:
        """Return x divided by y, truncated to an integer."""
        return _ctx_binary(_DIVINT, self, *_xy("divide_int", args, kwds))

    def divmod(self, *args: object, **kwds: object) -> tuple[Decimal, Decimal]:
        """Return quotient and remainder of the division x / y."""
        _positional("Context.divmod", "divmod", 2, 2, args, kwds)
        a = _convert_raise(args[0], self)
        b = _convert_raise(args[1], self)
        status, q, r = _mpd(_DIVMOD, self._c, a._m, b._m)
        q_dec = _dec(q)
        r_dec = _dec(r)
        if status:
            _addstatus(self, status)
        return q_dec, r_dec

    def max(self, *args: object, **kwds: object) -> Decimal:
        """Compare the values numerically and return the maximum."""
        return _ctx_binary(_MAX, self, *_xy("max", args, kwds))

    def max_mag(self, *args: object, **kwds: object) -> Decimal:
        """Compare the values numerically with their sign ignored."""
        return _ctx_binary(_MAX_MAG, self, *_xy("max_mag", args, kwds))

    def min(self, *args: object, **kwds: object) -> Decimal:
        """Compare the values numerically and return the minimum."""
        return _ctx_binary(_MIN, self, *_xy("min", args, kwds))

    def min_mag(self, *args: object, **kwds: object) -> Decimal:
        """Compare the values numerically with their sign ignored."""
        return _ctx_binary(_MIN_MAG, self, *_xy("min_mag", args, kwds))

    def multiply(self, *args: object, **kwds: object) -> Decimal:
        """Return the product of x and y."""
        return _ctx_binary(_MUL, self, *_xy("multiply", args, kwds))

    def next_toward(self, *args: object, **kwds: object) -> Decimal:
        """Return the number closest to x, in the direction towards y."""
        return _ctx_binary(_NEXT_TOWARD, self, *_xy("next_toward", args, kwds))

    def quantize(self, *args: object, **kwds: object) -> Decimal:
        """Return a value equal to x (rounded), having the exponent of y."""
        return _ctx_binary(_QUANTIZE, self, *_xy("quantize", args, kwds))

    def remainder(self, *args: object, **kwds: object) -> Decimal:
        """Return the remainder from integer division.

The sign of the result, if non-zero, is the same as that of the
original dividend."""
        return _ctx_binary(_REM, self, *_xy("remainder", args, kwds))

    def remainder_near(self, *args: object, **kwds: object) -> Decimal:
        """Return x - y * n.

Here n is the integer nearest the exact value of x / y (if the
result is 0 then its sign will be the sign of x)."""
        return _ctx_binary(_REM_NEAR, self, *_xy("remainder_near", args, kwds))

    def subtract(self, *args: object, **kwds: object) -> Decimal:
        """Return the difference between x and y."""
        return _ctx_binary(_SUB, self, *_xy("subtract", args, kwds))

    def power(self, *args: object, **kwds: object) -> Decimal:
        """Compute a**b.

If 'a' is negative, then 'b' must be integral. The result will be
inexact unless 'a' is integral and the result is finite and can be
expressed exactly in 'precision' digits.  In the Python version the
result is always correctly rounded, in the C version the result is
almost always correctly rounded.

If modulo is given, compute (a**b) % modulo. The following
restrictions hold:

    * all three arguments must be integral
    * 'b' must be nonnegative
    * at least one of 'a' or 'b' must be nonzero
    * modulo must be nonzero and less than 10**prec in absolute
      value"""
        base, exp, mod = _unpack_keywords("power", ("a", "b", "modulo"), 0, 2, 3, 0, args, kwds, None)
        a = _convert_raise(base, self)
        b = _convert_raise(exp, self)
        if mod is not None:
            c = _convert_raise(mod, self)
            status, r = _mpd(_POWMOD, self._c, a._m, b._m, c._m)
        else:
            status, r = _mpd(_POW, self._c, a._m, b._m)
        result = _dec(r)
        if status:
            _addstatus(self, status)
        return result

    def fma(self, *args: object, **kwds: object) -> Decimal:
        """Return x multiplied by y, plus z."""
        x, y, z = _unpack_keywords("fma", _XYZ, 3, 3, 3, 0, args, kwds, _ABSENT)
        a = _convert_raise(x, self)
        b = _convert_raise(y, self)
        c = _convert_raise(z, self)
        status, r = _mpd(_FMA, self._c, a._m, b._m, c._m)
        result = _dec(r)
        if status:
            _addstatus(self, status)
        return result

    def Etiny(self, *args: object, **kwds: object) -> int:  # noqa: N802
        """Return a value equal to Emin - prec + 1.

This is the minimum exponent value for subnormal results.  When
underflow occurs, the exponent is set to Etiny."""
        _noargs("Context.Etiny", args, kwds)
        return self._emin - (self._prec - 1)  # type: ignore[no-any-return]

    def Etop(self, *args: object, **kwds: object) -> int:  # noqa: N802
        """Return a value equal to Emax - prec + 1.

This is the maximum exponent if the _clamp field of the context is
set to 1 (IEEE clamp mode).  Etop() must not be negative."""
        _noargs("Context.Etop", args, kwds)
        return self._emax - (self._prec - 1)  # type: ignore[no-any-return]

    def radix(self, *args: object, **kwds: object) -> Decimal:
        """Return 10."""
        _no_parameters("radix", args, kwds)
        return _dec(_TEN)

    # boolean functions
    def is_canonical(self, *args: object, **kwds: object) -> bool:
        """Return True if x is canonical, False otherwise."""
        x = _x("is_canonical", args, kwds)
        if not issubclass(type(x), Decimal):
            raise TypeError("argument must be a Decimal")
        return True

    def is_finite(self, *args: object, **kwds: object) -> bool:
        """Return True if x is finite, False otherwise."""
        return not (_convert_raise(_x("is_finite", args, kwds), self)._m[0] & _SPECIAL)

    def is_infinite(self, *args: object, **kwds: object) -> bool:
        """Return True if x is infinite, False otherwise."""
        return bool(_convert_raise(_x("is_infinite", args, kwds), self)._m[0] & _INF)

    def is_nan(self, *args: object, **kwds: object) -> bool:
        """Return True if x is a qNaN or sNaN, False otherwise."""
        return bool(_convert_raise(_x("is_nan", args, kwds), self)._m[0] & (_NAN | _SNAN))

    def is_normal(self, *args: object, **kwds: object) -> bool:
        """Return True if x is a normal number, False otherwise."""
        a = _convert_raise(_x("is_normal", args, kwds), self)
        return bool(_mpd(_IS_NORMAL, self._c, a._m))

    def is_qnan(self, *args: object, **kwds: object) -> bool:
        """Return True if x is a quiet NaN, False otherwise."""
        return bool(_convert_raise(_x("is_qnan", args, kwds), self)._m[0] & _NAN)

    def is_signed(self, *args: object, **kwds: object) -> bool:
        """Return True if x is negative, False otherwise."""
        return bool(_convert_raise(_x("is_signed", args, kwds), self)._m[0] & _NEG)

    def is_snan(self, *args: object, **kwds: object) -> bool:
        """Return True if x is a signaling NaN, False otherwise."""
        return bool(_convert_raise(_x("is_snan", args, kwds), self)._m[0] & _SNAN)

    def is_subnormal(self, *args: object, **kwds: object) -> bool:
        """Return True if x is subnormal, False otherwise."""
        a = _convert_raise(_x("is_subnormal", args, kwds), self)
        return bool(_mpd(_IS_SUBNORMAL, self._c, a._m))

    def is_zero(self, *args: object, **kwds: object) -> bool:
        """Return True if x is a zero, False otherwise."""
        return _is_zero(_convert_raise(_x("is_zero", args, kwds), self)._m)

    # functions with a single decimal argument
    def _apply(self, *args: object, **kwds: object) -> Decimal:
        """Apply self to Decimal x."""
        a = _convert_raise(_x("_apply", args, kwds), self)
        return _dec_apply(a, self)

    def canonical(self, *args: object, **kwds: object) -> Decimal:
        """Return a new instance of x."""
        x = _x("canonical", args, kwds)
        if not issubclass(type(x), Decimal):
            raise TypeError("argument must be a Decimal")
        return x  # type: ignore[return-value]

    def copy_abs(self, *args: object, **kwds: object) -> Decimal:
        """Return a copy of x with the sign set to 0."""
        a = _convert_raise(_x("copy_abs", args, kwds), self)
        status, r = _mpd(_COPY_ABS, a._m)
        result = _dec(r)
        if status:
            _addstatus(self, status)
        return result

    def copy_decimal(self, *args: object, **kwds: object) -> Decimal:
        """Return a copy of Decimal x."""
        return _convert_raise(_x("copy_decimal", args, kwds), self)

    def copy_negate(self, *args: object, **kwds: object) -> Decimal:
        """Return a copy of x with the sign inverted."""
        a = _convert_raise(_x("copy_negate", args, kwds), self)
        status, r = _mpd(_COPY_NEGATE, a._m)
        result = _dec(r)
        if status:
            _addstatus(self, status)
        return result

    def logb(self, *args: object, **kwds: object) -> Decimal:
        """Return the exponent of the magnitude of the operand's MSD."""
        return _ctx_unary(_LOGB, self, _x("logb", args, kwds))

    def logical_invert(self, *args: object, **kwds: object) -> Decimal:
        """Invert all the digits in the operand.

The operand must be a logical number.

    >>> ExtendedContext.logical_invert(Decimal('0'))
    Decimal('111111111')
    >>> ExtendedContext.logical_invert(Decimal('1'))
    Decimal('111111110')
    >>> ExtendedContext.logical_invert(Decimal('111111111'))
    Decimal('0')
    >>> ExtendedContext.logical_invert(Decimal('101010101'))
    Decimal('10101010')
    >>> ExtendedContext.logical_invert(1101)
    Decimal('111110010')"""
        return _ctx_unary(_INVERT, self, _x("logical_invert", args, kwds))

    def number_class(self, *args: object, **kwds: object) -> str:
        """Return an indication of the class of x."""
        a = _convert_raise(_x("number_class", args, kwds), self)
        return _mpd(_NUMBER_CLASS, self._c, a._m)  # type: ignore[no-any-return]

    def to_sci_string(self, *args: object, **kwds: object) -> str:
        """Convert a number to a string using scientific notation."""
        a = _convert_raise(_x("to_sci_string", args, kwds), self)
        return _mpd(_TO_SCI, a._m, self._caps)  # type: ignore[no-any-return]

    def to_eng_string(self, *args: object, **kwds: object) -> str:
        """Convert a number to a string, using engineering notation."""
        a = _convert_raise(_x("to_eng_string", args, kwds), self)
        return _mpd(_TO_ENG, a._m, self._caps)  # type: ignore[no-any-return]

    # functions with two decimal arguments
    def compare_total(self, *args: object, **kwds: object) -> Decimal:
        """Compare x and y using their abstract representation."""
        x, y = _xy("compare_total", args, kwds)
        a = _convert_raise(x, self)
        b = _convert_raise(y, self)
        return _dec(_mpd(_COMPARE_TOTAL, a._m, b._m))

    def compare_total_mag(self, *args: object, **kwds: object) -> Decimal:
        """Compare x and y using their abstract representation, ignoring sign."""
        x, y = _xy("compare_total_mag", args, kwds)
        a = _convert_raise(x, self)
        b = _convert_raise(y, self)
        return _dec(_mpd(_COMPARE_TOTAL_MAG, a._m, b._m))

    def copy_sign(self, *args: object, **kwds: object) -> Decimal:
        """Copy the sign from y to x."""
        x, y = _xy("copy_sign", args, kwds)
        a = _convert_raise(x, self)
        b = _convert_raise(y, self)
        status, r = _mpd(_COPY_SIGN, a._m, b._m)
        result = _dec(r)
        if status:
            _addstatus(self, status)
        return result

    def logical_and(self, *args: object, **kwds: object) -> Decimal:
        """Applies the logical operation 'and' between each operand's digits.

The operands must be both logical numbers.

    >>> ExtendedContext.logical_and(Decimal('0'), Decimal('0'))
    Decimal('0')
    >>> ExtendedContext.logical_and(Decimal('0'), Decimal('1'))
    Decimal('0')
    >>> ExtendedContext.logical_and(Decimal('1'), Decimal('0'))
    Decimal('0')
    >>> ExtendedContext.logical_and(Decimal('1'), Decimal('1'))
    Decimal('1')
    >>> ExtendedContext.logical_and(Decimal('1100'), Decimal('1010'))
    Decimal('1000')
    >>> ExtendedContext.logical_and(Decimal('1111'), Decimal('10'))
    Decimal('10')
    >>> ExtendedContext.logical_and(110, 1101)
    Decimal('100')
    >>> ExtendedContext.logical_and(Decimal(110), 1101)
    Decimal('100')
    >>> ExtendedContext.logical_and(110, Decimal(1101))
    Decimal('100')"""
        return _ctx_binary(_AND, self, *_xy("logical_and", args, kwds))

    def logical_or(self, *args: object, **kwds: object) -> Decimal:
        """Applies the logical operation 'or' between each operand's digits.

The operands must be both logical numbers.

    >>> ExtendedContext.logical_or(Decimal('0'), Decimal('0'))
    Decimal('0')
    >>> ExtendedContext.logical_or(Decimal('0'), Decimal('1'))
    Decimal('1')
    >>> ExtendedContext.logical_or(Decimal('1'), Decimal('0'))
    Decimal('1')
    >>> ExtendedContext.logical_or(Decimal('1'), Decimal('1'))
    Decimal('1')
    >>> ExtendedContext.logical_or(Decimal('1100'), Decimal('1010'))
    Decimal('1110')
    >>> ExtendedContext.logical_or(Decimal('1110'), Decimal('10'))
    Decimal('1110')
    >>> ExtendedContext.logical_or(110, 1101)
    Decimal('1111')
    >>> ExtendedContext.logical_or(Decimal(110), 1101)
    Decimal('1111')
    >>> ExtendedContext.logical_or(110, Decimal(1101))
    Decimal('1111')"""
        return _ctx_binary(_OR, self, *_xy("logical_or", args, kwds))

    def logical_xor(self, *args: object, **kwds: object) -> Decimal:
        """Applies the logical operation 'xor' between each operand's digits.

The operands must be both logical numbers.

    >>> ExtendedContext.logical_xor(Decimal('0'), Decimal('0'))
    Decimal('0')
    >>> ExtendedContext.logical_xor(Decimal('0'), Decimal('1'))
    Decimal('1')
    >>> ExtendedContext.logical_xor(Decimal('1'), Decimal('0'))
    Decimal('1')
    >>> ExtendedContext.logical_xor(Decimal('1'), Decimal('1'))
    Decimal('0')
    >>> ExtendedContext.logical_xor(Decimal('1100'), Decimal('1010'))
    Decimal('110')
    >>> ExtendedContext.logical_xor(Decimal('1111'), Decimal('10'))
    Decimal('1101')
    >>> ExtendedContext.logical_xor(110, 1101)
    Decimal('1011')
    >>> ExtendedContext.logical_xor(Decimal(110), 1101)
    Decimal('1011')
    >>> ExtendedContext.logical_xor(110, Decimal(1101))
    Decimal('1011')"""
        return _ctx_binary(_XOR, self, *_xy("logical_xor", args, kwds))

    def rotate(self, *args: object, **kwds: object) -> Decimal:
        """Return a copy of x, rotated by y places."""
        return _ctx_binary(_ROTATE, self, *_xy("rotate", args, kwds))

    def same_quantum(self, *args: object, **kwds: object) -> bool:
        """Return True if the two operands have the same exponent."""
        x, y = _xy("same_quantum", args, kwds)
        a = _convert_raise(x, self)
        b = _convert_raise(y, self)
        return bool(_mpd(_SAME_QUANTUM, a._m, b._m))

    def scaleb(self, *args: object, **kwds: object) -> Decimal:
        """Return the first operand after adding the second value to its exp."""
        return _ctx_binary(_SCALEB, self, *_xy("scaleb", args, kwds))

    def shift(self, *args: object, **kwds: object) -> Decimal:
        """Return a copy of x, shifted by y places."""
        return _ctx_binary(_SHIFT, self, *_xy("shift", args, kwds))

    # setting the context's values
    def clear_flags(self, *args: object, **kwds: object) -> None:
        """Reset all flags to False."""
        _noargs("Context.clear_flags", args, kwds)
        self._sc[0] = 0

    def clear_traps(self, *args: object, **kwds: object) -> None:
        """Set all traps to False."""
        _noargs("Context.clear_traps", args, kwds)
        self._tc[0] = 0

    # miscellaneous
    def __copy__(self, *args: object, **kwds: object) -> Context:
        _no_parameters("__copy__", args, kwds)
        return _context_copy(self)

    def __reduce__(self, *args: object, **kwds: object) -> tuple[object, ...]:
        _no_parameters("__reduce__", args, kwds)
        flags = _signals_as_list(self._sc[0])
        traps = _signals_as_list(self._tc[0])
        return (type(self), (self._prec, _ROUND_STRINGS[self._round], self._emin, self._emax, self._caps, self._clamp, flags,
                             traps))

    def copy(self, *args: object, **kwds: object) -> Context:
        """Return a duplicate of the context."""
        _no_parameters("copy", args, kwds)
        return _context_copy(self)

    def create_decimal(self, *args: object, **kwds: object) -> Decimal:
        """Create a new Decimal instance from num, using self as the context.

Unlike the Decimal constructor, this function observes the context
limits."""
        _positional("Context.create_decimal", "create_decimal", 0, 1, args, kwds)
        return _from_object(args[0] if args else _ABSENT, self)

    def create_decimal_from_float(self, *args: object, **kwds: object) -> Decimal:
        """Create a new Decimal instance from float f.

Unlike the Decimal.from_float() class method, this function observes
the context limits."""
        return _from_float(Decimal, _x("create_decimal_from_float", args, kwds), self)

    @property
    def prec(self) -> int:
        return self._prec  # type: ignore[no-any-return]

    @prec.setter
    def prec(self, value: object) -> None:
        _set_prec(self, value)

    @property
    def Emax(self) -> int:  # noqa: N802
        return self._emax  # type: ignore[no-any-return]

    @Emax.setter
    def Emax(self, value: object) -> None:  # noqa: N802
        _set_emax(self, value)

    @property
    def Emin(self) -> int:  # noqa: N802
        return self._emin  # type: ignore[no-any-return]

    @Emin.setter
    def Emin(self, value: object) -> None:  # noqa: N802
        _set_emin(self, value)

    @property
    def rounding(self) -> str:
        return _ROUND_MAP[self._round]

    @rounding.setter
    def rounding(self, value: object) -> None:
        _set_round(self, value)

    @property
    def capitals(self) -> int:
        return self._caps  # type: ignore[no-any-return]

    @capitals.setter
    def capitals(self, value: object) -> None:
        _set_capitals(self, value)

    @property
    def clamp(self) -> int:
        return self._clamp  # type: ignore[no-any-return]

    @clamp.setter
    def clamp(self, value: object) -> None:
        _set_clamp(self, value)


def _ctx_unary(op: int, ctx: Context, x: object) -> Decimal:   # DecCtx_UnaryFunc
    a = _convert_raise(x, ctx)
    status, r = _mpd(op, ctx._c, a._m)
    result = _dec(r)
    if status:
        _addstatus(ctx, status)
    return result


def _ctx_binary(op: int, ctx: Context, x: object, y: object) -> Decimal:   # DecCtx_BinaryFunc
    a = _convert_raise(x, ctx)
    b = _convert_raise(y, ctx)
    status, r = _mpd(op, ctx._c, a._m, b._m)
    result = _dec(r)
    if status:
        _addstatus(ctx, status)
    return result


# ---- the current context: a context variable (WITH_DECIMAL_CONTEXTVAR) ------------------------------------------------------

_current_var = _context_var_type()("decimal_context")


def _current() -> Context:                       # current_context: a copy of the default context on the first use
    ctx = _current_var.get(_ABSENT)
    if ctx is _ABSENT:
        ctx = _context_copy(_templates[0])  # type: ignore[arg-type]
        ctx._sc[0] = 0
        _current_var.set(ctx)
    return ctx  # type: ignore[no-any-return]


def _set_current(v: object) -> None:             # PyDec_SetCurrentContext
    if not issubclass(type(v), Context):
        raise TypeError("argument must be a context")
    if v is _templates[0] or v is _templates[1] or v is _templates[2]:   # a template is set as a copy, as decimal.py does
        v = _context_copy(v)  # type: ignore[arg-type]
        v._sc[0] = 0  # type: ignore[attr-defined]
    _current_var.set(v)


def getcontext(*args: object, **kwds: object) -> Context:
    """Get the current default context."""
    _noargs("_decimal.getcontext", args, kwds)
    return _current()


def setcontext(*args: object, **kwds: object) -> None:
    """Set a new default context."""
    _set_current(_one("_decimal.setcontext", args, kwds))


_LOCALCONTEXT_NAMES = ("ctx", "prec", "rounding", "Emin", "Emax", "capitals", "clamp", "flags", "traps")


def localcontext(*args: object, **kwds: object) -> ContextManager:
    """Return a context manager for a copy of the supplied context.

That will set the default context to a copy of ctx on entry to the
with-statement and restore the previous default context when exiting
the with-statement. If no context is specified, a copy of the current
default context is used."""
    local, prec, rounding, emin, emax, capitals, clamp, flags, traps = _unpack_keywords(
        "localcontext", _LOCALCONTEXT_NAMES, 0, 0, 1, 0, args, kwds, None)
    global_ = _current()
    if local is None:
        local = global_
    elif not issubclass(type(local), Context):
        raise TypeError("optional argument must be a context")
    local_copy = _context_copy(local)
    _setattrs(local_copy, prec, rounding, emin, emax, capitals, clamp, flags, traps)
    self = _bella_new_instance(ContextManager)
    self._local = local_copy
    self._global = global_
    return self  # type: ignore[no-any-return]


class ContextManager:
    __slots__ = ("_local", "_global")
    __module__ = "decimal"

    def __enter__(self, *args: object, **kwds: object) -> Context:   # ctxmanager_set_local
        _noargs("ContextManager.__enter__", args, kwds)
        _set_current(self._local)
        return self._local  # type: ignore[no-any-return]

    def __exit__(self, *args: object, **kwds: object) -> None:   # ctxmanager_restore_global (METH_VARARGS)
        if kwds:
            raise TypeError("ContextManager.__exit__() takes no keyword arguments")
        _set_current(self._global)


def IEEEContext(*args: object, **kwds: object) -> Context:  # noqa: N802
    """Return a context, initialized as one of the IEEE interchange formats.

The argument must be a multiple of 32 and less than
IEEE_CONTEXT_MAX_BITS."""
    bits = _one("_decimal.IEEEContext", args, kwds)
    b = _number_index(bits)
    if b < _SSIZE_MIN or b > _SSIZE_MAX:
        raise OverflowError("Python int too large to convert to C ssize_t")
    if b <= 0 or b > 2147483647 or b > IEEE_CONTEXT_MAX_BITS or b % 32:   # mpd_ieee_context's own test after the C's
        raise ValueError("argument must be a multiple of 32, with a maximum of " + str(IEEE_CONTEXT_MAX_BITS))
    context = Context()
    context._prec = 9 * (b // 32) - 2
    context._emax = 3 * (1 << (b // 16 + 3))
    context._emin = 1 - context._emax
    context._round = _HALF_EVEN
    context._tc[0] = 0
    context._sc[0] = 0
    context._clamp = 1
    _refresh(context)
    return context


def __getattr__(*args: object, **kwds: object) -> object:
    """Module __getattr__"""
    # decimal_getattr (METH_VARARGS, PyArg_UnpackTuple): the deprecated __version__, and for any other name the module's error
    if kwds:
        raise TypeError("__getattr__() takes no keyword arguments")
    if len(args) != 1:
        raise TypeError("__getattr__ expected 1 argument, got " + str(len(args)))
    name = args[0]
    if issubclass(type(name), str) and str.__eq__(name, "__version__"):  # type: ignore[arg-type]
        _warn("'__version__' is deprecated and slated for removal in Python 3.20", "DeprecationWarning")
        return SPEC_VERSION
    raise AttributeError("module 'decimal' has no attribute " + _repr_text(name))


# ---- Decimal: making one --------------------------------------------------------------------------------------------------------

def _new(cls: type, m: bytes) -> Decimal:        # PyDecType_New, and the result's mpd_t
    d = _bella_new_instance(cls)
    d._m = m
    d._h = -1
    return d  # type: ignore[no-any-return]


def _dec(m: bytes) -> Decimal:                   # dec_alloc
    d = _bella_new_instance(Decimal)
    d._m = m
    d._h = -1
    return d  # type: ignore[no-any-return]


def _is_zero(m: bytes) -> bool:                  # mpd_iszero: a finite number whose most significant word is zero
    return not (m[0] & _SPECIAL) and not any(m[-8:])


def _numeric_as_ascii(u: object, strip_ws: bool, ignore_underscores: bool) -> str:
    """numeric_as_ascii: ASCII characters as they are, any Unicode space a space, any Unicode digit its ASCII digit; any
    other character (NUL among them) makes the text empty, which libmpdec rejects."""
    s = str.__str__(u)  # type: ignore[arg-type]
    j = 0
    n = len(s)
    if strip_ws:
        while n > 0 and s[n - 1].isspace():
            n -= 1
        while j < n and s[j].isspace():
            j += 1
    t = s[j:n]
    if t.isascii():
        if ignore_underscores:
            t = t.replace("_", "")
        return "" if "\x00" in t else t
    out: list[str] = []
    for ch in t:
        if ignore_underscores and ch == "_":
            continue
        o = ord(ch)
        if 0 < o <= 127:
            out.append(ch)
        elif ch.isspace():
            out.append(" ")
        elif ch.isdecimal():
            out.append(chr(48 + int(ch)))
        else:
            return ""
    return "".join(out)


def _from_text(cls: type, s: str, ctx: Context) -> Decimal:   # PyDecType_FromCString
    status, m = _mpd(_FROM_TEXT, ctx._c, s)
    d = _new(cls, m)
    if status:
        _addstatus(ctx, status)
    return d


def _from_text_exact(cls: type, s: str, ctx: Context) -> Decimal:   # PyDecType_FromCStringExact
    status, m = _mpd(_FROM_TEXT_EXACT, s)
    d = _new(cls, m)
    if status:
        _addstatus(ctx, status)
    return d


def _from_long(cls: type, v: object, ctx: Context) -> Decimal:   # PyDecType_FromLong
    if not issubclass(type(v), int):
        raise TypeError("argument must be an integer")
    status, m = _mpd(_FROM_INT, ctx._c, v)
    d = _new(cls, m)
    if status:
        _addstatus(ctx, status)
    return d


def _from_long_exact(cls: type, v: object, ctx: Context) -> Decimal:   # PyDecType_FromLongExact
    if not issubclass(type(v), int):
        raise TypeError("argument must be an integer")
    status, m = _mpd(_FROM_INT_EXACT, v)
    d = _new(cls, m)
    if status:
        _addstatus(ctx, status)
    return d


_POS_INF = float("inf")


def _float_parts(v: object) -> tuple[float, int]:   # the double and its sign (copysign), from a float's own value
    x = float.__float__(v)  # type: ignore[arg-type]
    return x, 1 if float.hex(x)[0] == "-" else 0


def _from_float_exact(cls: type, v: object, ctx: Context) -> Decimal:   # PyDecType_FromFloatExact
    if issubclass(type(v), int):
        return _from_long_exact(cls, v, ctx)
    if not issubclass(type(v), float):
        raise TypeError("argument must be int or float")
    x, sign = _float_parts(v)
    if x != x:                                   # decimal.py calls repr(float(+-nan)), which always gives a positive result
        return _new(cls, _mpd(_SPECIAL_VALUE, 0, _NAN))
    if x == _POS_INF or x == -_POS_INF:
        return _new(cls, _mpd(_SPECIAL_VALUE, sign, _INF))
    n, d = float.as_integer_ratio(float.__abs__(x))
    k = d.bit_length() - 1
    status, m = _mpd(_FROM_FLOAT_EXACT, n, k, sign)
    if status:                                   # MPD_Malloc_error alone: PyErr_NoMemory, the flags untouched
        raise MemoryError
    return _new(cls, m)


def _from_float(cls: type, v: object, ctx: Context) -> Decimal:   # PyDecType_FromFloat: exact, then the context's finalising
    if issubclass(type(v), int):
        return _dec_apply(_from_long_exact(Decimal, v, ctx), ctx)   # the exact int, then mpd_qfinalize (its class: Decimal)
    if not issubclass(type(v), float):
        raise TypeError("argument must be int or float")
    x, sign = _float_parts(v)
    if x != x:
        return _new(cls, _mpd(_SPECIAL_VALUE, 0, _NAN))
    if x == _POS_INF or x == -_POS_INF:
        return _new(cls, _mpd(_SPECIAL_VALUE, sign, _INF))
    n, d = float.as_integer_ratio(float.__abs__(x))
    status, m = _mpd(_FROM_FLOAT, ctx._c, n, d.bit_length() - 1, sign)
    result = _new(cls, m)
    if status:
        _addstatus(ctx, status)
    return result


def _from_decimal_exact(cls: type, v: Decimal, ctx: Context) -> Decimal:   # PyDecType_FromDecimalExact
    if cls is Decimal and type(v) is Decimal:
        return v
    status, m = _mpd(_COPY, v._m)
    d = _new(cls, m)
    if status:
        _addstatus(ctx, status)
    return d


def _sequence_as_tuple(v: object, ex: type, message: str) -> tuple[object, ...]:
    if issubclass(type(v), tuple):
        return tuple.__getitem__(v, slice(None))  # type: ignore[arg-type, no-any-return]
    if issubclass(type(v), list):
        return tuple(list.__getitem__(v, slice(None)))  # type: ignore[arg-type]
    raise ex(message)


def _dectuple_as_str(t: tuple[object, ...]) -> str:   # dectuple_as_str
    if len(t) != 3:
        raise ValueError("argument must be a sequence of length 3")
    tmp = t[0]
    if not issubclass(type(tmp), int):
        raise ValueError("sign must be an integer with the value 0 or 1")
    sign = _as_long(tmp)
    if sign != 0 and sign != 1:
        raise ValueError("sign must be an integer with the value 0 or 1")
    head = "-" if sign else "+"
    special = False
    is_infinite = False
    exp = 0
    tmp = t[2]
    if issubclass(type(tmp), str):
        special = True
        if str.__eq__(tmp, "F"):  # type: ignore[arg-type]
            head += "Inf"
            is_infinite = True
        elif str.__eq__(tmp, "n"):  # type: ignore[arg-type]
            head += "NaN"
        elif str.__eq__(tmp, "N"):  # type: ignore[arg-type]
            head += "sNaN"
        else:
            raise ValueError("string argument in the third position must be 'F', 'n' or 'N'")
    else:
        if not issubclass(type(tmp), int):
            raise ValueError("exponent must be an integer")
        exp = _as_ssize(tmp)
    digits = _sequence_as_tuple(t[1], ValueError, "coefficient must be a tuple of digits")
    out = [head]
    if not digits and not special:
        out.append("0")                          # an empty tuple: a zero coefficient, except for a special number
    for tmp in digits:
        if not issubclass(type(tmp), int):
            raise ValueError("coefficient must be a tuple of digits")
        digit = _as_long(tmp)
        if digit < 0 or digit > 9:
            raise ValueError("coefficient must be a tuple of digits")
        if is_infinite:                          # accept but ignore any well-formed coefficient, as decimal.py does
            continue
        out.append(chr(48 + digit))
    if not special:
        out.append("E" + str(exp))
    return "".join(out)


def _from_object_exact(cls: type, v: object, ctx: Context) -> Decimal:   # PyDecType_FromObjectExact
    if v is _ABSENT:
        status, m = _mpd(_FROM_INT_EXACT, 0)
        return _new(cls, m)
    t = type(v)
    if issubclass(t, Decimal):
        return _from_decimal_exact(cls, v, ctx)  # type: ignore[arg-type]
    if issubclass(t, str):
        return _from_text_exact(cls, _numeric_as_ascii(v, True, True), ctx)
    if issubclass(t, int):
        return _from_long_exact(cls, v, ctx)
    if issubclass(t, tuple) or issubclass(t, list):
        return _from_text_exact(cls, _dectuple_as_str(_sequence_as_tuple(v, TypeError, "argument must be a tuple or list")),
                                ctx)
    if issubclass(t, float):
        _addstatus(ctx, _FLOAT_OPERATION)
        return _from_float_exact(cls, v, ctx)
    raise TypeError("conversion from " + _tp_name(v) + " to Decimal is not supported")


def _dec_apply(v: Decimal, ctx: Context) -> Decimal:   # dec_apply
    status, m = _mpd(_APPLY, ctx._c, v._m)
    result = _dec(m)
    if status:
        _addstatus(ctx, status)
    return result


def _digits_of(m: bytes) -> int:
    return int.from_bytes(m[9:17], "little", signed=True)


def _exp_of(m: bytes) -> int:
    return int.from_bytes(m[1:9], "little", signed=True)


def _from_object(v: object, ctx: Context) -> Decimal:   # PyDec_FromObject: create_decimal
    if v is _ABSENT:
        status, m = _mpd(_FROM_INT, ctx._c, 0)
        return _dec(m)
    t = type(v)
    if issubclass(t, Decimal):
        m = v._m  # type: ignore[attr-defined]
        if m[0] & (_NAN | _SNAN) and _digits_of(m) > ctx._prec - ctx._clamp:   # too many NaN payload digits
            _addstatus(ctx, _CONVERSION_SYNTAX)
            return _dec(_mpd(_SPECIAL_VALUE, 0, _NAN))
        return _dec_apply(v, ctx)  # type: ignore[arg-type]
    if issubclass(t, str):
        return _from_text(Decimal, _numeric_as_ascii(v, False, False), ctx)
    if issubclass(t, int):
        return _from_long(Decimal, v, ctx)
    if issubclass(t, tuple) or issubclass(t, list):
        return _from_text(Decimal, _dectuple_as_str(_sequence_as_tuple(v, TypeError, "argument must be a tuple or list")), ctx)
    if issubclass(t, float):
        _addstatus(ctx, _FLOAT_OPERATION)
        return _from_float(Decimal, v, ctx)
    raise TypeError("conversion from " + _tp_name(v) + " to Decimal is not supported")


def _convert(v: object, ctx: Context) -> object:   # convert_op(NOT_IMPL)
    t = type(v)
    if issubclass(t, Decimal):
        return v
    if issubclass(t, int):
        return _from_long_exact(Decimal, v, ctx)
    return NotImplemented


def _convert_raise(v: object, ctx: Context) -> Decimal:   # convert_op(TYPE_ERR)
    t = type(v)
    if issubclass(t, Decimal):
        return v  # type: ignore[return-value]
    if issubclass(t, int):
        return _from_long_exact(Decimal, v, ctx)
    raise TypeError("conversion from " + _tp_name(v) + " to Decimal is not supported")


# ---- Decimal: the number protocol and the comparisons -------------------------------------------------------------------------

def _number_unary(op: int, v: Decimal) -> Decimal:   # Dec_UnaryNumberMethod
    ctx = _current()
    status, r = _mpd(op, ctx._c, v._m)
    result = _dec(r)
    if status:
        _addstatus(ctx, status)
    return result


def _number_binary(op: int, v: object, w: object) -> object:   # Dec_BinaryNumberMethod
    ctx = _current()
    a = _convert(v, ctx)
    if a is NotImplemented:
        return a
    b = _convert(w, ctx)
    if b is NotImplemented:
        return b
    status, r = _mpd(op, ctx._c, a._m, b._m)  # type: ignore[attr-defined]
    result = _dec(r)
    if status:
        _addstatus(ctx, status)
    return result


def _number_divmod(v: object, w: object) -> object:   # nm_mpd_qdivmod
    ctx = _current()
    a = _convert(v, ctx)
    if a is NotImplemented:
        return a
    b = _convert(w, ctx)
    if b is NotImplemented:
        return b
    status, q, r = _mpd(_DIVMOD, ctx._c, a._m, b._m)  # type: ignore[attr-defined]
    q_dec = _dec(q)
    r_dec = _dec(r)
    if status:
        _addstatus(ctx, status)
    return q_dec, r_dec


def _number_power(base: object, exp: object, mod: object) -> object:   # nm_mpd_qpow
    ctx = _current()
    a = _convert(base, ctx)
    if a is NotImplemented:
        return a
    b = _convert(exp, ctx)
    if b is NotImplemented:
        return b
    if mod is not None:
        c = _convert(mod, ctx)
        if c is NotImplemented:
            return c
        status, r = _mpd(_POWMOD, ctx._c, a._m, b._m, c._m)  # type: ignore[attr-defined]
    else:
        status, r = _mpd(_POW, ctx._c, a._m, b._m)  # type: ignore[attr-defined]
    result = _dec(r)
    if status:
        _addstatus(ctx, status)
    return result


def _multiply_by_denominator(v: Decimal, r: object, ctx: Context) -> Decimal:
    """multiply_by_denominator: v's coefficient times r's denominator under the maximum context, at v's exponent: for
    mpd_qcmp only, which takes a number out of the bounds."""
    denom = _from_long_exact(Decimal, r.denominator, ctx)  # type: ignore[attr-defined]
    m = v._m
    status, product = _mpd(_MUL, _MAXCTX, m[:1] + _ZERO_EXP + m[9:], denom._m)
    if status:
        raise ValueError("exact conversion for comparison failed")
    return _dec(product[:1] + m[1:9] + product[9:])


def _convert_op_cmp(v: Decimal, w: object, op: int, ctx: Context) -> object:   # convert_op_cmp: (vcmp, wcmp) or NotImplemented
    t = type(w)
    if issubclass(t, Decimal):
        return v, w
    if issubclass(t, int):
        return v, _from_long_exact(Decimal, w, ctx)
    if issubclass(t, float):
        if op != _EQ and op != _NE:
            _addstatus(ctx, _FLOAT_OPERATION)
        ctx._sc[0] |= _FLOAT_OPERATION
        return v, _from_float_exact(Decimal, w, ctx)
    if issubclass(t, complex) and (op == _EQ or op == _NE):
        z = complex.__complex__(w)  # type: ignore[arg-type]
        if z.imag == 0.0:
            ctx._sc[0] |= _FLOAT_OPERATION
            return v, _from_float_exact(Decimal, float(z.real), ctx)
        return NotImplemented
    if isinstance(w, _Rational):
        wcmp = _from_long_exact(Decimal, w.numerator, ctx)  # type: ignore[attr-defined]
        if not (v._m[0] & _SPECIAL):
            return _multiply_by_denominator(v, w, ctx), wcmp
        return v, wcmp
    return NotImplemented


def _richcompare(v: Decimal, w: object, op: int) -> object:   # dec_richcompare
    ctx = _current()
    conv = _convert_op_cmp(v, w, op, ctx)
    if conv is NotImplemented:
        return conv
    a, b = conv  # type: ignore[misc]
    a_issnan = a._m[0] & _SNAN
    b_issnan = b._m[0] & _SNAN
    status, r = _mpd(_CMP, a._m, b._m)
    if r == 2:                                   # unordered: sNaNs, or op in {le, ge, lt, gt}, always signal
        if a_issnan or b_issnan or (op != _EQ and op != _NE):
            _addstatus(ctx, status)
        return op == _NE
    if op == _EQ:
        return r == 0
    if op == _NE:
        return r != 0
    if op == _LE:
        return r <= 0
    if op == _GE:
        return r >= 0
    if op == _LT:
        return r == -1
    return r == 1


def _as_long_rounded(dec: Decimal, ctx: Context, rnd: int) -> int:   # dec_as_long
    flags = dec._m[0]
    if flags & _SPECIAL:
        if flags & (_NAN | _SNAN):
            raise ValueError("cannot convert NaN to integer")
        raise OverflowError("cannot convert Infinity to integer")
    status, v = _mpd(_TO_INT, _with_round(ctx._c, rnd), dec._m)
    if status:
        _addstatus(ctx, status)
    if v is None:                                # the export of what a failed rounding left: PyErr_NoMemory
        raise MemoryError
    return v  # type: ignore[no-any-return]


def _dec_str(dec: Decimal) -> str:               # dec_str: the current context's capitals
    return _mpd(_TO_SCI, dec._m, _current()._caps)  # type: ignore[no-any-return]


def _as_float(dec: Decimal) -> float:            # PyDec_AsFloat
    flags = dec._m[0]
    if flags & (_NAN | _SNAN):
        if flags & _SNAN:
            raise ValueError("cannot convert signaling NaN to float")
        s = "-nan" if flags & _NEG else "nan"
    else:
        s = _dec_str(dec)
    return float(s)


def _gcd(a: int, b: int) -> int:                 # _PyLong_GCD
    a = -a if a < 0 else a
    b = -b if b < 0 else b
    while b:
        a, b = b, a % b
    return a


_py_decimal: list[object] = []                   # state->PyDecimal: _pydecimal.Decimal, imported at the first need


def _pydec_format(dec: Decimal, ctx: Context, fmt: str) -> str:   # pydec_format
    if not _py_decimal:
        _py_decimal.append(_import_module_attr("_pydecimal", "Decimal"))
    pydec = _py_decimal[0](_dec_str(dec))  # type: ignore[operator]
    failed = False
    try:
        return pydec.__format__(fmt, ctx)  # type: ignore[no-any-return]
    except ValueError:
        failed = True                            # do not confuse users with the _pydecimal exception
    if failed:
        raise ValueError("invalid format string")
    return ""


def _override_item(override: dict[object, object], key: str) -> bytes | None:   # dict_get_item_string
    value = dict.get(override, key, _ABSENT)
    if value is _ABSENT:
        return None
    if not issubclass(type(value), str):
        raise TypeError("bad argument type for built-in operation")
    return str.encode(value, "utf-8")  # type: ignore[arg-type]


_TEN = _mpd(_FROM_INT_EXACT, 10)[1]              # _dec_settriple(MPD_POS, 10, 0)
_ZERO = _mpd(_FROM_INT_EXACT, 0)[1]              # _dec_settriple(MPD_POS, 0, 0)


class Decimal:
    __slots__ = ("_m", "_h")                     # the packed mpd_t, and the hash (-1 until it is asked)

    def __new__(cls, *args: object, **kwds: object) -> Decimal:   # dec_new
        value, context = _unpack_keywords("Decimal", ("value", "context"), 0, 0, 2, 0, args, kwds, _ABSENT)
        return _from_object_exact(cls, value, _context_va(None if context is _ABSENT else context))

    def __repr__(self) -> str:
        return "Decimal('" + _mpd(_TO_SCI, self._m, _current()._caps) + "')"

    def __hash__(self) -> int:
        h = self._h
        if h == -1:
            flags = self._m[0]
            if flags & _SPECIAL:
                if flags & _SNAN:
                    raise TypeError("Cannot hash a signaling NaN value")
                if flags & _NAN:
                    h = object.__hash__(self)
                else:
                    h = -314159 if flags & _NEG else 314159
            else:
                h = _mpd(_HASH, self._m)
            self._h = h
        return h  # type: ignore[no-any-return]

    def __str__(self) -> str:
        return _dec_str(self)

    def __lt__(self, other: object) -> object:
        return _richcompare(self, other, _LT)

    def __le__(self, other: object) -> object:
        return _richcompare(self, other, _LE)

    def __eq__(self, other: object) -> object:  # type: ignore[override]
        return _richcompare(self, other, _EQ)

    def __ne__(self, other: object) -> object:  # type: ignore[override]
        return _richcompare(self, other, _NE)

    def __gt__(self, other: object) -> object:
        return _richcompare(self, other, _GT)

    def __ge__(self, other: object) -> object:
        return _richcompare(self, other, _GE)

    def __add__(self, other: object) -> object:
        return _number_binary(_ADD, self, other)

    def __radd__(self, other: object) -> object:
        return _number_binary(_ADD, other, self)

    def __sub__(self, other: object) -> object:
        return _number_binary(_SUB, self, other)

    def __rsub__(self, other: object) -> object:
        return _number_binary(_SUB, other, self)

    def __mul__(self, other: object) -> object:
        return _number_binary(_MUL, self, other)

    def __rmul__(self, other: object) -> object:
        return _number_binary(_MUL, other, self)

    def __mod__(self, other: object) -> object:
        return _number_binary(_REM, self, other)

    def __rmod__(self, other: object) -> object:
        return _number_binary(_REM, other, self)

    def __divmod__(self, other: object) -> object:
        return _number_divmod(self, other)

    def __rdivmod__(self, other: object) -> object:
        return _number_divmod(other, self)

    def __pow__(self, other: object, mod: object = None) -> object:
        return _number_power(self, other, mod)

    def __rpow__(self, other: object, mod: object = None) -> object:
        return _number_power(other, self, mod)

    def __neg__(self) -> Decimal:
        return _number_unary(_MINUS, self)

    def __pos__(self) -> Decimal:
        return _number_unary(_PLUS, self)

    def __abs__(self) -> Decimal:
        return _number_unary(_ABS, self)

    def __bool__(self) -> bool:
        return not _is_zero(self._m)

    def __int__(self) -> int:
        return _as_long_rounded(self, _current(), _ROUND_DOWN_)

    def __float__(self) -> float:
        return _as_float(self)

    def __floordiv__(self, other: object) -> object:
        return _number_binary(_DIVINT, self, other)

    def __rfloordiv__(self, other: object) -> object:
        return _number_binary(_DIVINT, other, self)

    def __truediv__(self, other: object) -> object:
        return _number_binary(_DIV, self, other)

    def __rtruediv__(self, other: object) -> object:
        return _number_binary(_DIV, other, self)

    # unary arithmetic, optional context
    def exp(self, *args: object, **kwds: object) -> Decimal:
        """Return the value of the (natural) exponential function e**x.

The function always uses the ROUND_HALF_EVEN mode and the result is
correctly rounded."""
        return _unary_va(_EXP, self, _context_arg("exp", args, kwds))

    def ln(self, *args: object, **kwds: object) -> Decimal:
        """Return the natural (base e) logarithm of the operand.

The function always uses the ROUND_HALF_EVEN mode and the result is
correctly rounded."""
        return _unary_va(_LN, self, _context_arg("ln", args, kwds))

    def log10(self, *args: object, **kwds: object) -> Decimal:
        """Return the base ten logarithm of the operand.

The function always uses the ROUND_HALF_EVEN mode and the result is
correctly rounded."""
        return _unary_va(_LOG10, self, _context_arg("log10", args, kwds))

    def next_minus(self, *args: object, **kwds: object) -> Decimal:
        """Returns the largest representable number smaller than itself."""
        return _unary_va(_NEXT_MINUS, self, _context_arg("next_minus", args, kwds))

    def next_plus(self, *args: object, **kwds: object) -> Decimal:
        """Returns the smallest representable number larger than itself."""
        return _unary_va(_NEXT_PLUS, self, _context_arg("next_plus", args, kwds))

    def normalize(self, *args: object, **kwds: object) -> Decimal:
        """Normalize the number by stripping trailing 0s

This also change anything equal to 0 to 0e0.  Used for producing
canonical values for members of an equivalence class.  For example,
Decimal('32.100') and Decimal('0.321000e+2') both normalize to
the equivalent value Decimal('32.1')."""
        return _unary_va(_REDUCE, self, _context_arg("normalize", args, kwds))

    def to_integral(self, *args: object, **kwds: object) -> Decimal:
        """Identical to the to_integral_value() method.

The to_integral() name has been kept for compatibility with older
versions."""
        return _to_integral(_ROUND_TO_INT, self, "to_integral", args, kwds)

    def to_integral_exact(self, *args: object, **kwds: object) -> Decimal:
        """Round to the nearest integer.

This method signals Inexact or Rounded as appropriate if rounding
occurs.  The rounding mode is determined by the rounding parameter
if given, else by the given context.  If neither parameter is given,
then the rounding mode of the current default context is used."""
        return _to_integral(_ROUND_TO_INTX, self, "to_integral_exact", args, kwds)

    def to_integral_value(self, *args: object, **kwds: object) -> Decimal:
        """Round to the nearest integer without signaling Inexact or Rounded.

The rounding mode is determined by the rounding parameter if given,
else by the given context. If neither parameter is given, then the
rounding mode of the current default context is used."""
        return _to_integral(_ROUND_TO_INT, self, "to_integral_value", args, kwds)

    def sqrt(self, *args: object, **kwds: object) -> Decimal:
        """Return the square root of the argument to full precision.

The result is correctly rounded using the ROUND_HALF_EVEN rounding
mode."""
        return _unary_va(_SQRT, self, _context_arg("sqrt", args, kwds))

    # binary arithmetic, optional context
    def compare(self, *args: object, **kwds: object) -> Decimal:
        """Compare self to other.

Return a decimal value:

    a or b is a NaN ==> Decimal('NaN')
    a < b           ==> Decimal('-1')
    a == b          ==> Decimal('0')
    a > b           ==> Decimal('1')"""
        return _binary_va(_COMPARE, self, *_other_context("compare", args, kwds))

    def compare_signal(self, *args: object, **kwds: object) -> Decimal:
        """Identical to compare, except that all NaNs signal."""
        return _binary_va(_COMPARE_SIGNAL, self, *_other_context("compare_signal", args, kwds))

    def max(self, *args: object, **kwds: object) -> Decimal:
        """Maximum of self and other.

If one operand is a quiet NaN and the other is numeric, the numeric
operand is returned."""
        return _binary_va(_MAX, self, *_other_context("max", args, kwds))

    def max_mag(self, *args: object, **kwds: object) -> Decimal:
        """As the max() method, but compares the absolute values of the operands."""
        return _binary_va(_MAX_MAG, self, *_other_context("max_mag", args, kwds))

    def min(self, *args: object, **kwds: object) -> Decimal:
        """Minimum of self and other.

If one operand is a quiet NaN and the other is numeric, the numeric
operand is returned."""
        return _binary_va(_MIN, self, *_other_context("min", args, kwds))

    def min_mag(self, *args: object, **kwds: object) -> Decimal:
        """As the min() method, but compares the absolute values of the operands."""
        return _binary_va(_MIN_MAG, self, *_other_context("min_mag", args, kwds))

    def next_toward(self, *args: object, **kwds: object) -> Decimal:
        """Returns the number closest to self, in the direction towards other.

If the two operands are unequal, return the number closest to the
first operand in the direction of the second operand.  If both
operands are numerically equal, return a copy of the first operand
with the sign set to be the same as the sign of the second operand."""
        return _binary_va(_NEXT_TOWARD, self, *_other_context("next_toward", args, kwds))

    def quantize(self, *args: object, **kwds: object) -> Decimal:
        """Quantize *self* so its exponent is the same as that of *exp*.

Return a value equal to *self* after rounding, with the exponent
of *exp*.

    >>> Decimal('1.41421356').quantize(Decimal('1.000'))
    Decimal('1.414')

Unlike other operations, if the length of the coefficient after the
quantize operation would be greater than precision, then an
InvalidOperation is signaled.  This guarantees that, unless there
is an error condition, the quantized exponent is always equal to
that of the right-hand operand.

Also unlike other operations, quantize never signals Underflow, even
if the result is subnormal and inexact.

If the exponent of the second operand is larger than that of the
first, then rounding may be necessary.  In this case, the rounding
mode is determined by the rounding argument if given, else by the
given context argument; if neither argument is given, the rounding
mode of the current thread's context is used."""
        w, rounding, context = _unpack_keywords("quantize", ("exp", "rounding", "context"), 0, 1, 3, 0, args, kwds, None)
        ctx = _context_va(context)
        c = ctx._c
        if rounding is not None:
            c = _with_round(c, _getround(rounding))
        b = _convert_raise(w, ctx)
        status, r = _mpd(_QUANTIZE, c, self._m, b._m)
        result = _dec(r)
        if status:
            _addstatus(ctx, status)
        return result

    def remainder_near(self, *args: object, **kwds: object) -> Decimal:
        """Return the remainder from dividing self by other.

This differs from self % other in that the sign of the remainder is
chosen so as to minimize its absolute value. More precisely, the
return value is self - n * other where n is the integer nearest to
the exact value of self / other, and if two integers are equally
near then the even one is chosen.

If the result is zero then its sign will be the sign of self."""
        return _binary_va(_REM_NEAR, self, *_other_context("remainder_near", args, kwds))

    # ternary arithmetic, optional context
    def fma(self, *args: object, **kwds: object) -> Decimal:
        """Fused multiply-add.

Return self*other+third with no rounding of the intermediate product
self*other.

    >>> Decimal(2).fma(3, 5)
    Decimal('11')"""
        other, third, context = _unpack_keywords("fma", ("other", "third", "context"), 0, 2, 3, 0, args, kwds, None)
        ctx = _context_va(context)
        b = _convert_raise(other, ctx)
        c = _convert_raise(third, ctx)
        status, r = _mpd(_FMA, ctx._c, self._m, b._m, c._m)
        result = _dec(r)
        if status:
            _addstatus(ctx, status)
        return result

    # boolean functions, no context
    def is_canonical(self, *args: object, **kwds: object) -> bool:
        """Return True if the argument is canonical and False otherwise.

Currently, a Decimal instance is always canonical, so this operation
always returns True."""
        _noargs("Decimal.is_canonical", args, kwds)
        return True

    def is_finite(self, *args: object, **kwds: object) -> bool:
        """Return True if the argument is a finite number, and False otherwise."""
        _noargs("Decimal.is_finite", args, kwds)
        return not (self._m[0] & _SPECIAL)

    def is_infinite(self, *args: object, **kwds: object) -> bool:
        """Return True if the argument is infinite, and False otherwise."""
        _noargs("Decimal.is_infinite", args, kwds)
        return bool(self._m[0] & _INF)

    def is_nan(self, *args: object, **kwds: object) -> bool:
        """Return True if the argument is a (quiet or signaling) NaN, else False."""
        _noargs("Decimal.is_nan", args, kwds)
        return bool(self._m[0] & (_NAN | _SNAN))

    def is_qnan(self, *args: object, **kwds: object) -> bool:
        """Return True if the argument is a quiet NaN, and False otherwise."""
        _noargs("Decimal.is_qnan", args, kwds)
        return bool(self._m[0] & _NAN)

    def is_snan(self, *args: object, **kwds: object) -> bool:
        """Return True if the argument is a signaling NaN and False otherwise."""
        _noargs("Decimal.is_snan", args, kwds)
        return bool(self._m[0] & _SNAN)

    def is_signed(self, *args: object, **kwds: object) -> bool:
        """Return True if the argument has a negative sign and False otherwise.

Note that both zeros and NaNs can carry signs."""
        _noargs("Decimal.is_signed", args, kwds)
        return bool(self._m[0] & _NEG)

    def is_zero(self, *args: object, **kwds: object) -> bool:
        """Return True if the argument is a zero and False otherwise."""
        _noargs("Decimal.is_zero", args, kwds)
        return _is_zero(self._m)

    # boolean functions, optional context
    def is_normal(self, *args: object, **kwds: object) -> bool:
        """Return True if the argument is a normal number and False otherwise.

Normal number is a finite nonzero number, which is not subnormal."""
        ctx = _context_va(_context_arg("is_normal", args, kwds))
        return bool(_mpd(_IS_NORMAL, ctx._c, self._m))

    def is_subnormal(self, *args: object, **kwds: object) -> bool:
        """Return True if the argument is subnormal, and False otherwise.

A number is subnormal if it is non-zero, finite, and has an adjusted
exponent less than Emin."""
        ctx = _context_va(_context_arg("is_subnormal", args, kwds))
        return bool(_mpd(_IS_SUBNORMAL, ctx._c, self._m))

    # no arguments
    def adjusted(self, *args: object, **kwds: object) -> int:
        """Return the adjusted exponent (exp + digits - 1) of the number."""
        _noargs("Decimal.adjusted", args, kwds)
        m = self._m
        if m[0] & _SPECIAL:
            return 0
        return _exp_of(m) + _digits_of(m) - 1

    def canonical(self, *args: object, **kwds: object) -> Decimal:
        """Return the canonical encoding of the argument.

Currently, the encoding of a Decimal instance is always canonical,
so this operation returns its argument unchanged."""
        _noargs("Decimal.canonical", args, kwds)
        return self

    def conjugate(self, *args: object, **kwds: object) -> Decimal:
        """Return self."""
        _noargs("Decimal.conjugate", args, kwds)
        return self

    def radix(self, *args: object, **kwds: object) -> Decimal:
        """Return Decimal(10).

This is the radix (base) in which the Decimal class does all its
arithmetic. Included for compatibility with the specification."""
        _no_parameters("radix", args, kwds)
        return _dec(_TEN)

    def copy_abs(self, *args: object, **kwds: object) -> Decimal:
        """Return the absolute value of the argument.

This operation is unaffected by context and is quiet: no flags are
changed and no rounding is performed."""
        _no_parameters("copy_abs", args, kwds)
        status, r = _mpd(_COPY_ABS, self._m)
        if status & _MALLOC_ERROR:
            raise MemoryError
        return _dec(r)

    def copy_negate(self, *args: object, **kwds: object) -> Decimal:
        """Return the negation of the argument.

This operation is unaffected by context and is quiet: no flags are
changed and no rounding is performed."""
        _no_parameters("copy_negate", args, kwds)
        status, r = _mpd(_COPY_NEGATE, self._m)
        if status & _MALLOC_ERROR:
            raise MemoryError
        return _dec(r)

    # unary functions, optional context
    def logb(self, *args: object, **kwds: object) -> Decimal:
        """Return the adjusted exponent of the operand as a Decimal instance.

If the operand is a zero, then Decimal('-Infinity') is returned and
the DivisionByZero condition is raised.  If the operand is an
infinity then Decimal('Infinity') is returned."""
        return _unary_va(_LOGB, self, _context_arg("logb", args, kwds))

    def logical_invert(self, *args: object, **kwds: object) -> Decimal:
        """Invert all its digits.

The self must be logical number."""
        return _unary_va(_INVERT, self, _context_arg("logical_invert", args, kwds))

    def number_class(self, *args: object, **kwds: object) -> str:
        """Return a string describing the class of the operand.

The returned value is one of the following ten strings:

    * '-Infinity', indicating that the operand is negative infinity.
    * '-Normal', indicating that the operand is a negative normal
      number.
    * '-Subnormal', indicating that the operand is negative and
      subnormal.
    * '-Zero', indicating that the operand is a negative zero.
    * '+Zero', indicating that the operand is a positive zero.
    * '+Subnormal', indicating that the operand is positive and
      subnormal.
    * '+Normal', indicating that the operand is a positive normal
      number.
    * '+Infinity', indicating that the operand is positive infinity.
    * 'NaN', indicating that the operand is a quiet NaN (Not a
      Number).
    * 'sNaN', indicating that the operand is a signaling NaN."""
        ctx = _context_va(_context_arg("number_class", args, kwds))
        return _mpd(_NUMBER_CLASS, ctx._c, self._m)  # type: ignore[no-any-return]

    def to_eng_string(self, *args: object, **kwds: object) -> str:
        """Convert to an engineering-type string.

Engineering notation has an exponent which is a multiple of 3, so
there are up to 3 digits left of the decimal place.  For example,
Decimal('123E+1') is converted to Decimal('1.23E+3').

The value of context.capitals determines whether the exponent sign
is lower or upper case.  Otherwise, the context does not affect the
operation."""
        ctx = _context_va(_context_arg("to_eng_string", args, kwds))
        return _mpd(_TO_ENG, self._m, ctx._caps)  # type: ignore[no-any-return]

    # binary functions, optional context for conversion errors
    def compare_total(self, *args: object, **kwds: object) -> Decimal:
        """Compare two operands using their abstract representation.

Similar to the compare() method, but the result gives a total
ordering on Decimal instances.  Two Decimal instances with the same
numeric value but different representations compare unequal in this
ordering:

    >>> Decimal('12.0').compare_total(Decimal('12'))
    Decimal('-1')

Quiet and signaling NaNs are also included in the total ordering.
The result of this function is Decimal('0') if both operands have
the same representation, Decimal('-1') if the first operand is lower
in the total order than the second, and Decimal('1') if the first
operand is higher in the total order than the second operand.  See
the specification for details of the total order.

This operation is unaffected by context and is quiet: no flags are
changed and no rounding is performed.  As an exception, the C
version may raise InvalidOperation if the second operand cannot be
converted exactly."""
        other, context = _other_context("compare_total", args, kwds)
        ctx = _context_va(context)
        b = _convert_raise(other, ctx)
        return _dec(_mpd(_COMPARE_TOTAL, self._m, b._m))

    def compare_total_mag(self, *args: object, **kwds: object) -> Decimal:
        """As compare_total(), but ignores the sign of each operand.

x.compare_total_mag(y) is equivalent to
x.copy_abs().compare_total(y.copy_abs()).

This operation is unaffected by context and is quiet: no flags are
changed and no rounding is performed. As an exception, the C version
may raise InvalidOperation if the second operand cannot be converted
exactly."""
        other, context = _other_context("compare_total_mag", args, kwds)
        ctx = _context_va(context)
        b = _convert_raise(other, ctx)
        return _dec(_mpd(_COMPARE_TOTAL_MAG, self._m, b._m))

    def copy_sign(self, *args: object, **kwds: object) -> Decimal:
        """Return a copy of *self* with the sign of *other*.

For example:

    >>> Decimal('2.3').copy_sign(Decimal('-1.5'))
    Decimal('-2.3')

This operation is unaffected by context and is quiet: no flags are
changed and no rounding is performed. As an exception, the C version
may raise InvalidOperation if the second operand cannot be converted
exactly."""
        other, context = _other_context("copy_sign", args, kwds)
        ctx = _context_va(context)
        b = _convert_raise(other, ctx)
        status, r = _mpd(_COPY_SIGN, self._m, b._m)
        result = _dec(r)
        if status:
            _addstatus(ctx, status)
        return result

    def same_quantum(self, *args: object, **kwds: object) -> bool:
        """Test whether self and other have the same exponent or both are NaN.

This operation is unaffected by context and is quiet: no flags are
changed and no rounding is performed. As an exception, the C version
may raise InvalidOperation if the second operand cannot be converted
exactly."""
        other, context = _other_context("same_quantum", args, kwds)
        ctx = _context_va(context)
        b = _convert_raise(other, ctx)
        return bool(_mpd(_SAME_QUANTUM, self._m, b._m))

    # binary functions, optional context
    def logical_and(self, *args: object, **kwds: object) -> Decimal:
        """Applies an 'and' operation between self and other's digits.

Both self and other must be logical numbers."""
        return _binary_va(_AND, self, *_other_context("logical_and", args, kwds))

    def logical_or(self, *args: object, **kwds: object) -> Decimal:
        """Applies an 'or' operation between self and other's digits.

Both self and other must be logical numbers."""
        return _binary_va(_OR, self, *_other_context("logical_or", args, kwds))

    def logical_xor(self, *args: object, **kwds: object) -> Decimal:
        """Applies an 'xor' operation between self and other's digits.

Both self and other must be logical numbers."""
        return _binary_va(_XOR, self, *_other_context("logical_xor", args, kwds))

    def rotate(self, *args: object, **kwds: object) -> Decimal:
        """Returns a rotated copy of self's digits, value-of-other times.

The second operand must be an integer in the range -precision
through precision.  The absolute value of the second operand gives
the number of places to rotate.  If the second operand is positive
then rotation is to the left; otherwise rotation is to the right.
The coefficient of the first operand is padded on the left with
zeros to length precision if necessary.  The sign and exponent of
the first operand are unchanged."""
        return _binary_va(_ROTATE, self, *_other_context("rotate", args, kwds))

    def scaleb(self, *args: object, **kwds: object) -> Decimal:
        """Return the first operand with the exponent adjusted the second.

Equivalently, return the first operand multiplied by 10**other. The
second operand must be an integer."""
        return _binary_va(_SCALEB, self, *_other_context("scaleb", args, kwds))

    def shift(self, *args: object, **kwds: object) -> Decimal:
        """Returns a shifted copy of self's digits, value-of-other times.

The second operand must be an integer in the range -precision
through precision.  The absolute value of the second operand gives
the number of places to shift.  If the second operand is positive,
then the shift is to the left; otherwise the shift is to the right.
Digits shifted into the coefficient are zeros.  The sign and
exponent of the first operand are unchanged."""
        return _binary_va(_SHIFT, self, *_other_context("shift", args, kwds))

    @classmethod
    def from_float(cls, *args: object, **kwds: object) -> Decimal:
        """Class method that converts a float to a decimal number, exactly.

Since 0.1 is not exactly representable in binary floating point,
Decimal.from_float(0.1) is not the same as Decimal('0.1').

    >>> Decimal.from_float(0.1)
    Decimal('0.1000000000000000055511151231257827021181583404541015625')
    >>> Decimal.from_float(float('nan'))
    Decimal('NaN')
    >>> Decimal.from_float(float('inf'))
    Decimal('Infinity')
    >>> Decimal.from_float(float('-inf'))
    Decimal('-Infinity')"""
        f = _x("from_float", args, kwds)
        result = _from_float_exact(Decimal, f, _current())
        if cls is not Decimal:
            return cls(result)  # type: ignore[call-arg]
        return result

    def from_number(cls, *args: object, **kwds: object) -> Decimal:
        number = _x("from_number", args, kwds)
        ctx = _current()
        t = type(number)
        if issubclass(t, Decimal):
            result = _from_decimal_exact(Decimal, number, ctx)  # type: ignore[arg-type]
        elif issubclass(t, int):
            result = _from_long_exact(Decimal, number, ctx)
        elif issubclass(t, float):
            _addstatus(ctx, _FLOAT_OPERATION)
            result = _from_float_exact(Decimal, number, ctx)
        else:
            raise TypeError("conversion from " + _tp_name(number) + " to Decimal is not supported")
        if cls is not Decimal:
            return cls(result)  # type: ignore[call-arg]
        return result

    from_number.__doc__ = """Class method that converts a real number to a decimal number, exactly.

    >>> Decimal.from_number(314)              # int
    Decimal('314')
    >>> Decimal.from_number(0.1)              # float
    Decimal('0.1000000000000000055511151231257827021181583404541015625')
    >>> Decimal.from_number(Decimal('3.14'))  # another decimal instance
    Decimal('3.14')"""   # every line after the first indented: a docstring's dedent would change it (tools/decimal/docstrings.py)
    from_number = classmethod(from_number)  # type: ignore[assignment]

    def as_tuple(self, *args: object, **kwds: object) -> object:
        """Return a tuple representation of the number."""
        _no_parameters("as_tuple", args, kwds)
        m = self._m
        flags = m[0]
        sign = flags & _NEG
        if flags & _INF:
            expt: object = "F"
            coeff: tuple[int, ...] = (0,)        # decimal.py has non-compliant infinity payloads
        else:
            if flags & (_NAN | _SNAN):
                expt = "n" if flags & _NAN else "N"
            else:
                expt = _exp_of(m)
            text = _mpd(_COEFF_DIGITS, m)
            coeff = () if text is None else tuple(ord(ch) - 48 for ch in text)
        return DecimalTuple(sign, coeff, expt)

    def as_integer_ratio(self, *args: object, **kwds: object) -> tuple[int, int]:
        """Return a pair of integers whose ratio is exactly equal to the original.

The ratio is in lowest terms and with a positive denominator.
Raise OverflowError on infinities and a ValueError on NaNs."""
        _no_parameters("as_integer_ratio", args, kwds)
        m = self._m
        if m[0] & _SPECIAL:
            if m[0] & (_NAN | _SNAN):
                raise ValueError("cannot convert NaN to integer ratio")
            raise OverflowError("cannot convert Infinity to integer ratio")
        _current()
        exp = 0 if _is_zero(m) else _exp_of(m)
        numerator: int = _mpd(_COEFFICIENT, m)
        exponent = 10 ** (-exp if exp < 0 else exp)
        if exp >= 0:
            return numerator * exponent, 1
        tmp = _gcd(numerator, exponent)
        return numerator // tmp, exponent // tmp

    def __copy__(self, *args: object, **kwds: object) -> Decimal:
        _noargs("Decimal.__copy__", args, kwds)
        return self

    def __deepcopy__(self, *args: object, **kwds: object) -> Decimal:
        _one("Decimal.__deepcopy__", args, kwds)
        return self

    def __format__(self, *args: object, **kwds: object) -> str:
        """Formats the Decimal according to format_spec."""
        fmtarg, override = _unpack_keywords("__format__", _XY, 2, 1, 2, 0, args, kwds, _ABSENT)
        if not issubclass(type(fmtarg), str):
            raise TypeError("__format__() argument 1 must be str, not " + _arg_type(fmtarg))
        ctx = _current()
        fmt = str.encode(fmtarg, "utf-8")  # type: ignore[arg-type]
        if fmt and fmt[-1] == 0x4E:
            _warn("Format specifier 'N' is deprecated and slated for removal in Python 3.18", "DeprecationWarning")
        nul = 1 if fmt and fmt[0] == 0 else 0
        if override is _ABSENT:
            code, out = _mpd(_FORMAT, ctx._c, self._m, fmt, ctx._caps, nul, 0, None, None, None)
        else:
            code, out = _mpd(_FORMAT, ctx._c, self._m, fmt, ctx._caps, nul, 2, None, None, None)   # the parse alone
            if code != _FORMAT_FALLBACK:
                if not issubclass(type(override), dict):
                    raise TypeError("optional argument must be a dict")
                dot = _override_item(override, "decimal_point")  # type: ignore[arg-type]
                sep = _override_item(override, "thousands_sep")  # type: ignore[arg-type]
                grouping = _override_item(override, "grouping")  # type: ignore[arg-type]
                code, out = _mpd(_FORMAT, ctx._c, self._m, fmt, ctx._caps, nul, 1, dot, sep, grouping)
        if code == _FORMAT_FALLBACK:
            return _pydec_format(self, ctx, fmtarg)  # type: ignore[arg-type]
        if code == _FORMAT_BAD_OVERRIDE:
            raise ValueError("invalid override dict")
        if code == _FORMAT_LIMITS:
            raise ValueError("format specification exceeds internal limits of _decimal")
        if code == _FORMAT_BAD_LOCALE:
            raise ValueError("invalid decimal point or unsupported combination of LC_CTYPE and LC_NUMERIC")
        if code == _FORMAT_BAD_CHAR:              # a wide character from the locale that is no UTF-8 one
            if out > 0x10FFFF:
                raise ValueError("character U+" + format(out, "x") + " is not in range [U+0000; U+10ffff]")
            str.encode(chr(out), "utf-8")
        return bytes.decode(out, "utf-8")  # type: ignore[no-any-return]

    def __reduce__(self, *args: object, **kwds: object) -> tuple[object, ...]:
        """Return state information for pickling."""
        _noargs("Decimal.__reduce__", args, kwds)
        return (type(self), (_dec_str(self),))

    def __round__(self, *args: object, **kwds: object) -> object:
        """Return the Integral closest to self, rounding half toward even."""
        (ndigits,) = _unpack_keywords("__round__", _X, 1, 0, 1, 0, args, kwds, _ABSENT)
        ctx = _current()
        if ndigits is not _ABSENT:
            if not issubclass(type(ndigits), int):
                raise TypeError("optional arg must be an integer")
            y = _as_ssize(ndigits)
            status, r = _mpd(_ROUND_DIGITS, ctx._c, self._m, y)
            result = _dec(r)
            if status:
                _addstatus(ctx, status)
            return result
        return _as_long_rounded(self, ctx, _HALF_EVEN)

    def __ceil__(self, *args: object, **kwds: object) -> int:
        """Return the ceiling as an Integral."""
        _no_parameters("__ceil__", args, kwds)
        return _as_long_rounded(self, _current(), _ROUND_CEILING_)

    def __floor__(self, *args: object, **kwds: object) -> int:
        """Return the floor as an Integral."""
        _no_parameters("__floor__", args, kwds)
        return _as_long_rounded(self, _current(), _ROUND_FLOOR_)

    def __trunc__(self, *args: object, **kwds: object) -> int:
        """Return the Integral closest to x between 0 and x."""
        _no_parameters("__trunc__", args, kwds)
        return _as_long_rounded(self, _current(), _ROUND_DOWN_)

    def __complex__(self, *args: object, **kwds: object) -> complex:
        """Convert this value to exact type complex."""
        _noargs("Decimal.__complex__", args, kwds)
        return complex(_as_float(self), 0.0)

    def __sizeof__(self, *args: object, **kwds: object) -> int:   # the object and its packed number: the runtime's own sizes
        """Returns size in memory, in bytes"""
        _noargs("Decimal.__sizeof__", args, kwds)
        return object.__sizeof__(self) + bytes.__sizeof__(self._m)  # type: ignore[no-any-return]

    @property
    def real(self) -> Decimal:
        return self

    @property
    def imag(self) -> Decimal:
        return _dec(_ZERO)


def _unary_va(op: int, self: Decimal, context: object) -> Decimal:   # Dec_UnaryFuncVA
    ctx = _context_va(context)
    status, r = _mpd(op, ctx._c, self._m)
    result = _dec(r)
    if status:
        _addstatus(ctx, status)
    return result


def _binary_va(op: int, self: Decimal, other: object, context: object) -> Decimal:   # Dec_BinaryFuncVA
    ctx = _context_va(context)
    b = _convert_raise(other, ctx)
    status, r = _mpd(op, ctx._c, self._m, b._m)
    result = _dec(r)
    if status:
        _addstatus(ctx, status)
    return result


def _to_integral(op: int, self: Decimal, fname: str, args: tuple[object, ...], kwds: dict[str, object]) -> Decimal:
    rounding, context = _unpack_keywords(fname, _ROUNDING_CONTEXT, 0, 0, 2, 0, args, kwds, None)
    ctx = _context_va(context)
    c = ctx._c
    if rounding is not None:
        c = _with_round(c, _getround(rounding))
    status, r = _mpd(op, c, self._m)
    result = _dec(r)
    if status:
        _addstatus(ctx, status)
    return result


# ---- the module's other objects, in _decimal_exec's order ----------------------------------------------------------------------

import numbers as _numbers  # noqa: E402

_numbers.Number.register(Decimal)
_Rational = _numbers.Rational

import collections as _collections  # noqa: E402

DecimalTuple = _collections.namedtuple("DecimalTuple", "sign digits exponent")
if not any(klass is type for klass in type.__dict__["__mro__"].__get__(type(DecimalTuple))):   # PyType_Check, by identity
    raise TypeError("type is expected from namedtuple call")
DecimalTuple.__module__ = "decimal"

import collections.abc as _collections_abc  # noqa: E402

SignalDict = type("SignalDict", (SignalDictMixin, _collections_abc.MutableMapping), {"__module__": "abc"})   # type_new names the
# module of the frame it runs in, ABCMeta.__new__'s

DefaultContext = Context()
_templates[0] = DefaultContext
BasicContext = Context()
BasicContext._prec = 9                           # init_basic_context: dflt_ctx with its changes
BasicContext._emax = 999999
BasicContext._emin = -999999
BasicContext._tc[0] = _IEEE_INVALID | _DIVISION_BY_ZERO | _OVERFLOW | _UNDERFLOW | _CLAMPED
BasicContext._sc[0] = 0
BasicContext._round = 4
BasicContext._clamp = 0
BasicContext._caps = 1
_refresh(BasicContext)
_templates[1] = BasicContext
ExtendedContext = Context()
ExtendedContext._prec = 9                        # init_extended_context
ExtendedContext._emax = 999999
ExtendedContext._emin = -999999
ExtendedContext._tc[0] = 0
ExtendedContext._sc[0] = 0
ExtendedContext._round = _HALF_EVEN
ExtendedContext._clamp = 0
ExtendedContext._caps = 1
_refresh(ExtendedContext)
_templates[2] = ExtendedContext
