#!/usr/bin/env python3
"""The _decimal prelude (runtime/prelude/_decimal.py) against CPython's C module, in one CPython process: the prelude runs
over the tests' extension _bella_mpd (tools/decimal/harness_ext.cpp: decimal_core.hpp and the vendored libmpdec), with
stand-ins for the runtime's primitives, and every observation is made on both and compared.

    python3 -I tools/decimal/harness.py probes                 the probe expressions below: results, messages, warnings
    python3 -I tools/decimal/harness.py dectest DIR [FILE...]  the operations of the .decTest files in DIR (read as data)
    python3 -I tools/decimal/harness.py case CASE EXPECTED     a conformance case with decimal over the prelude, against its
                                                               recorded stdout

Run it under the pinned CPython (3.15.2): the C module it compares with is that interpreter's. Exit 1 on any difference.
"""
from __future__ import annotations

import builtins
import contextlib
import contextvars
import io
import json
import operator
import re
import runpy
import sys
import types
import warnings
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Any

ROOT = Path(__file__).resolve().parents[2]
PRELUDE = ROOT / "runtime" / "prelude" / "_decimal.py"
sys.path.insert(0, str(Path(__file__).resolve().parent))

if TYPE_CHECKING:                                # mypy reads this directory as the package tools.decimal
    from tools.decimal import build_ext
else:
    import build_ext


class Refused(BaseException):
    """_bella_refuse: the compiled program would stop here (exit 70)."""


def unpack_keywords(fname: str, names: tuple[str, ...], posonly: int, minpos: int, maxpos: int, minkw: int,
                    args: tuple[object, ...], kwds: dict[str, object], absent: object) -> list[object]:
    """runtime/src/imports.cpp's i_unpack_keywords (_PyArg_UnpackKeywords), line for line."""
    nargs, nkwargs, maxargs = len(args), len(kwds), len(names)
    reqlimit = maxpos + minkw if minkw else minpos
    minposonly = min(posonly, minpos)

    def plural(n: int) -> str:
        return "" if n == 1 else "s"

    if nargs + nkwargs > maxargs:
        raise TypeError(f"{fname}() takes at most {maxargs} {'keyword ' if nargs == 0 else ''}argument{plural(maxargs)} "
                        f"({nargs + nkwargs} given)")
    if nargs > maxpos:
        if maxpos == 0:
            raise TypeError(f"{fname}() takes no positional arguments")
        raise TypeError(f"{fname}() takes {'at most ' if minpos < maxpos else 'exactly '}{maxpos} positional "
                        f"argument{plural(maxpos)} ({nargs} given)")
    if nargs < minposonly:
        raise TypeError(f"{fname}() takes {'at least ' if minposonly < maxpos else 'exactly '}{minposonly} positional "
                        f"argument{plural(minposonly)} ({nargs} given)")
    buf: list[object] = [absent] * maxargs
    buf[:nargs] = args
    left = nkwargs
    missing = object()
    for i in range(max(nargs, posonly), maxargs):
        current: object = missing
        if left:
            current = kwds.get(names[i], missing)
        elif i >= reqlimit:
            break
        if current is not missing:
            buf[i] = current
            left -= 1
        elif i < minpos or maxpos <= i < reqlimit:
            raise TypeError(f"{fname}() missing required argument '{names[i]}' (pos {i + 1})")
    if left > 0:
        for i in range(posonly, nargs):
            if names[i] in kwds:
                raise TypeError(f"argument for {fname}() given by name ('{names[i]}') and position ({i + 1})")
        known = list(names[posonly:])
        for keyword in kwds:
            if keyword in known:
                continue
            raise TypeError(f"{fname}() got an unexpected keyword argument '{keyword}'")
        raise TypeError(f"invalid keyword argument for {fname}()")
    return buf


def load_prelude() -> types.ModuleType:
    """The prelude as fill_in_python leaves it: run in a namespace of its own with the primitives, its classes named as
    C types of module decimal."""
    sys.path.insert(0, str(build_ext.build()))
    import _bella_mpd  # type: ignore[import-not-found]  # built just above

    prelude_classes: set[type] = set()

    def new_instance(cls: type) -> object:      # tp_alloc, with the class's __alloc__ as the runtime runs it
        o: object = object.__new__(cls)
        alloc = getattr(cls, "__alloc__", None)
        if alloc is not None:
            alloc(o)
        return o

    def tp_name(o: object) -> str:
        t = type(o)
        for c in t.__mro__:
            if c in prelude_classes:
                return "decimal." + t.__name__ if c is t else t.__name__
        if t.__flags__ & (1 << 9) or t.__module__ == "builtins":   # a heap type's tp_name is its bare name
            return t.__name__
        return t.__module__ + "." + t.__qualname__

    def refuse(message: str) -> None:
        raise Refused(message)

    def warn(message: str, category: str) -> None:
        warnings.warn(message, getattr(builtins, category), stacklevel=3)

    ns: dict[str, Any] = {"__name__": "_decimal"}
    ns.update(_bella_new_instance=new_instance, _bella_refuse=refuse, _tp_name=tp_name, _number_index=operator.index,
              _unpack_keywords=unpack_keywords, _warn=warn, _repr_text=repr, _mpd=_bella_mpd.mpd,
              _context_var_type=lambda: contextvars.ContextVar)
    exec(compile(PRELUDE.read_text(), str(PRELUDE), "exec"), ns)   # noqa: S102  # the prelude, as fill_in_python runs it
    for name in ("Decimal", "Context", "SignalDictMixin", "ContextManager"):
        cls = ns[name]
        cls.__module__ = "decimal"
        prelude_classes.add(cls)
    for name in ("Decimal", "Context"):          # tp_new_wrapper's checks, which the runtime makes for a C type's __new__
        ns[name].__new__ = staticmethod(checked_new(ns[name], ns[name].__new__))
    ns["SignalDictMixin"].__new__ = staticmethod(checked_new(ns["SignalDictMixin"], lambda cls, *a, **k: new_instance(cls)))

    def no_instances(cls: type, *args: object, **kwds: object) -> object:
        raise TypeError("cannot create 'decimal.ContextManager' instances")

    ns["ContextManager"].__new__ = staticmethod(no_instances)   # Py_TPFLAGS_DISALLOW_INSTANTIATION
    m = types.ModuleType("_decimal")             # fill_in_python: the module has the names of __all__, in that order
    del m.__dict__["__doc__"]
    for name in ns["__all__"]:
        setattr(m, name, ns[name])
    m.__doc__ = "C decimal arithmetic module"
    return m


def checked_new(owner: type, new: Callable[..., object]) -> Callable[..., object]:
    def __new__(*args: object, **kwds: object) -> object:   # noqa: N807
        if not args:
            raise TypeError(f"decimal.{owner.__name__}.__new__(): not enough arguments")
        cls = args[0]
        if not isinstance(cls, type):
            raise TypeError(f"decimal.{owner.__name__}.__new__(X): X is not a type object ({type(cls).__name__})")
        if not issubclass(cls, owner):
            raise TypeError(f"decimal.{owner.__name__}.__new__({cls.__name__}): {cls.__name__} is not a subtype of "
                            f"decimal.{owner.__name__}")
        return new(*args, **kwds)
    return __new__


# ---- observations --------------------------------------------------------------------------------------------------------

def shown(value: object) -> str:
    """A value as both sides can show it: classes by name, a signal's argument as its classes' names."""
    if isinstance(value, type):
        return f"<class {value.__module__}.{value.__qualname__}>"
    if isinstance(value, BaseException):
        args = value.args
        if args and isinstance(args[0], list) and all(isinstance(a, type) for a in args[0]):
            return f"{type(value).__name__}{[a.__name__ for a in args[0]]}"
        return f"{type(value).__name__}: {value}"
    if isinstance(value, (list, tuple)):
        inner = ", ".join(shown(v) for v in value)
        return f"{type(value).__name__}[{inner}]"
    if isinstance(value, dict):
        return "{" + ", ".join(f"{shown(k)}: {shown(v)}" for k, v in value.items()) + "}"
    return repr(value)


ADDRESS = re.compile(r" at 0x[0-9a-f]+")
OWN_NAMES = re.compile(r"'decimal\.(Decimal|Context|ContextManager|SignalDictMixin)'")


def observe(f: Callable[[], object]) -> str:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            out = "-> " + shown(f())
        except Refused as e:
            out = "REFUSED " + str(e)
        except Exception as e:                   # noqa: BLE001  # the observation is the exception
            out = "!! " + shown(e)
    for w in caught:
        out += f" [{w.category.__name__}: {w.message}]"
    return OWN_NAMES.sub(r"'\1'", ADDRESS.sub(" at 0x?", out))   # CPython names a Python class by its bare name


# The probes: expressions over D (Decimal), C (Context), M (the module), S (the signals in signal_map order) and fresh()
# (a new Context with no traps). Each runs on both sides in a new namespace.
PROBES = r"""
D()
D('1.30') + D('1.2')
D('  12_3.4_5\n')
D('١٢٣')
D('1\x00')
D('abc')
D(' nan123 ')
D('-sNaN')
D('Inf')
D((0, (1, 2, 3), -2))
D([1, [1, 2, 3], -2])
D((1, (), 'F'))
D((0, (), 5))
D((0, (1, 2), 'n'))
D((0, (1, 2), 'N'))
D((0, (1, 2), 'x'))
D((2, (1,), 0))
D(('0', (1,), 0))
D((0, (10,), 0))
D((0, 1, 0))
D((0, (1,)))
D((0, (1,), 2**70))
D((2**70, (1,), 0))
D((0, (1, 2**70), 0))
D(1.1)
D(-0.0)
D(float('nan'))
D(float('-inf'))
D(2**200)
D(-7)
D(True)
D(3+4j)
D(None)
D(b'1')
D('1', None)
D('1', 5)
D(value='2', context=fresh())
D('1', context=None, x=1)
D('1', 2, 3)
D(D('5.00'))
D.from_float(0.1)
D.from_float(5)
D.from_float('x')
D.from_number(2.5)
D.from_number(D('7'))
D.from_number('3')
D('1.5').as_integer_ratio()
D('-0.0025').as_integer_ratio()
D('12E3').as_integer_ratio()
D('0E-5').as_integer_ratio()
D('nan').as_integer_ratio()
D('-inf').as_integer_ratio()
D('123.456').as_tuple()
D('-inf').as_tuple()
D('nan12').as_tuple()
D('-snan').as_tuple()
D('0E+3').as_tuple()
D('NaN').as_tuple()
D('1.5').adjusted()
D('inf').adjusted()
D('2.5').__round__()
D('3.5').__round__()
D('3.14159').__round__(2)
D('3.14159').__round__(-1)
D('3.14159').__round__(1.0)
D('3.14159').__round__(2**70)
D('nan').__round__()
D('inf').__round__()
D('1E+30').__round__(-40)
int(D('-7.9'))
int(D('nan'))
int(D('-inf'))
int(D('1E+50'))
float(D('1.1'))
float(D('-nan'))
float(D('snan'))
float(D('-0'))
complex(D('2.5'))
D('2.5').__ceil__()
D('-2.5').__floor__()
D('-2.5').__trunc__()
D('2.5').__ceil__(1)
hash(D('1.5')) == hash(1.5)
hash(D(10**30)) == hash(10**30)
hash(D('inf'))
hash(D('-inf'))
hash(D('snan'))
hash(D('-0'))
hash(D('1E+1000'))
hash(D('1E-1000'))
bool(D('0E+5'))
bool(D('nan'))
D('1') == 1.0
D('1') < 1.5
D('1') == 1+0j
D('1') == 1+1j
D('nan') == D('nan')
D('nan') < D('1')
D('snan') == D('1')
D('1') == fractions.Fraction(1, 3)
D('0.5') == fractions.Fraction(1, 2)
D('0.5') < fractions.Fraction(2, 3)
D('inf') > fractions.Fraction(2, 3)
D('1') == '1'
D('1') < '1'
D(1) / D(3)
D(1) / 0
D(0) / 0
D(1) // 0
D(7) % D(-3)
divmod(D(7), D(-3))
divmod(D(7), 0)
divmod(7, D(2))
D(2) ** D('0.5')
pow(D(3), 4, 5)
pow(D(3), 4, 5.0)
pow(D(3), 4.0)
D(2) ** 1000000000000
D(10) ** -1000000000
-D('1.000')
+D('1.0000000000000000000000000000001')
abs(D('-0'))
D(1) + 1.5
1 + D(1)
D(1) + 'x'
D('1.23456789').quantize(D('0.01'))
D('1.23456789').quantize(D('0.01'), rounding='ROUND_UP')
D('1.23456789').quantize(D('0.01'), rounding='ROUND_TRUNC')
D('1.23456789').quantize(D('0.01'), rounding=1)
D('1.23456789').quantize('0.01')
D('1.23456789').quantize(D('1E+30'))
D('2.5').to_integral()
D('2.5').to_integral_exact(rounding='ROUND_HALF_UP')
D('2.5').to_integral_value(context=fresh())
D('2.5').to_integral_value('ROUND_UP', None, 3)
D(2).sqrt()
D(-2).sqrt()
D(2).exp()
D(2).ln()
D(0).ln()
D(100).log10()
D(12).logb()
D(0).logb()
D('1E-999999').next_minus()
D(5).next_plus(context=fresh())
D(5).next_toward(6)
D('1.200').normalize()
D('0E+5').normalize()
D(1).compare(2)
D('nan').compare_signal(2)
D(1).compare_total(D('1.0'))
D(-1).compare_total_mag(D('1.0'))
D(3).copy_sign(D(-1))
D(3).copy_abs()
D(3).copy_negate()
D(3).copy_negate(1)
D(3).max(D('nan'))
D(3).min_mag(-4)
D(3).max_mag(D(-4))
D(3).min(D(-4), context=fresh())
D(10).remainder_near(3)
D(1100).logical_and(D(1010))
D(1100).logical_or(1010)
D(1100).logical_xor(D(1010))
D(1100).logical_invert()
D(12).logical_and(D(2))
D(123).rotate(2)
D(123).shift(-1)
D(123).scaleb(5)
D(123).same_quantum(D('1.0'))
D(2).fma(3, 4)
D(2).fma(3, 'x')
D(2).fma(third=4, other=3)
D(2).is_normal()
D('1E-999999').is_subnormal()
D(2).is_canonical()
D(2).is_finite(), D('inf').is_infinite(), D('nan').is_nan(), D('nan').is_qnan(), D('snan').is_snan()
D(-2).is_signed(), D(0).is_zero()
D(2).is_zero(1)
D(2).number_class()
D('-inf').number_class()
D('-0').number_class()
D('1E-1000000').number_class()
D(2).radix()
D(2).radix(1)
D(2).canonical()
D(2).conjugate()
D(2).real
D(2).imag
D('123E+4').to_eng_string()
D('123E+4').to_eng_string(fresh())
str(D('1E+5')), repr(D('-1E-10')), str(D('1E-7'))
format(D('1234567.891'), ',.2f')
format(D('1234567.891'), '_.2f')
format(D('-0.001'), 'z.1f')
format(D('1.5'), '.3%')
format(D('1.5'), 'e')
format(D('1.5'), '>10')
format(D('1.5'), '\x00<10')
format(D('1.5'), '¤^10')
format(D('1.5'), 'N')
format(D('1.5'), 'n')
format(D('1.5'), 'x')
format(D('1.5'), 'q')
format(D('nan'), 'f')
format(D('1.5'), '.99999999999999999999f')
D('1234.5').__format__(',f', {'thousands_sep': '.', 'decimal_point': ',', 'grouping': '\3'})
D('1234.5').__format__('f', {'decimal_point': 1})
D('1234.5').__format__('f', [])
D('1234.5').__format__('f', None)
D('1234.5').__format__(5)
D('1234.5').__format__('n', {'decimal_point': 'xx'})
D('1.5').__format__()
D(1).__reduce__()
D(1).__copy__(), D(1).__deepcopy__({})
D(1).__deepcopy__()
copy.copy(D(5)) is not None
D('5').__sizeof__() > 0
D.__new__(int)
type(D(1)).__name__, type(D(1)).__module__
C()
C(prec=5)
C(5, 'ROUND_UP', -10, 10, 0, 1, [], [M.Inexact])
C(prec=0)
C(prec=10**18)
C(prec=2**63)
C(prec='5')
C(prec=5.0)
C(prec=True)
C(Emin=1)
C(Emax=-1)
C(capitals=2)
C(clamp=2)
C(clamp=2**40)
C(rounding='x')
C(rounding=None)
C(flags=[M.Inexact, 'x'])
C(traps={M.Inexact: True})
C(traps={s: True for s in S})
C(traps={s: 1 for s in S[:-1]} | {M.Clamped: 0})
C(traps=5)
C(traps=frozendict({s: True for s in S}))
C(x=1)
C(1, 2, 3, 4, 5, 6, 7, 8, 9)
fresh().Etiny(), fresh().Etop()
fresh().Etiny(1)
fresh().Etop(x=1)
repr(C(flags=[M.Inexact, M.InvalidOperation, M.DivisionByZero, M.Clamped]))
(c := fresh(), setattr(c, 'prec', 3), c.prec)[2]
(c := fresh(), setattr(c, 'rounding', 'ROUND_05UP'), c.rounding)[2]
(c := fresh(), setattr(c, 'rounding', 5), c.rounding)[2]
(c := fresh(), setattr(c, 'Emax', 10), c.Emax)[2]
(c := fresh(), setattr(c, 'Emin', 10), c.Emin)[2]
(c := fresh(), setattr(c, 'other', 10))
(c := fresh(), delattr(c, 'prec'))
(c := fresh(), delattr(c, 'nothing'))
(c := fresh(), setattr(c, 'traps', {s: False for s in S}), c.traps)[2]
(c := fresh(), setattr(c, 'flags', {}), c.flags)[2]
(c := fresh(), setattr(c, 'flags', []))
(c := fresh(), d := C(), setattr(c, 'traps', d.traps), c.traps)[3]
(c := fresh(), c.traps[M.Inexact])[1]
(c := fresh(), c.traps.__setitem__(M.Inexact, 1), c.traps[M.Inexact])[2]
(c := fresh(), c.traps.__setitem__(M.ConversionSyntax, 1))
(c := fresh(), c.traps.__delitem__(M.Inexact))
(c := fresh(), len(c.traps), list(c.traps))
(c := fresh(), c.traps.copy())[1]
(c := fresh(), c.traps.copy(1))
(c := fresh(), c.flags == {s: False for s in S})[1]
(c := fresh(), c.flags == {})[1]
(c := fresh(), c.flags == [])[1]
(c := fresh(), c.flags == [1])[1]
(c := fresh(), c.flags == 5)[1]
(c := fresh(), c.flags == 0.0)[1]
(c := fresh(), c.flags == 1.5)[1]
(c := fresh(), c.flags == None)[1]
(c := fresh(), c.flags != C().flags)[1]
(c := fresh(), c.flags == c.flags)[1]
(c := fresh(), c.flags < c.flags)[1]
(c := fresh(), c.flags < {})[1]
(c := fresh(), hash(c.flags))
(c := fresh(), dict(c.traps.items()))[1]
(c := fresh(), c.traps.get(M.Inexact), M.Inexact in c.traps, c.traps.keys())[1]
type(fresh().traps).__name__, type(fresh().traps).__module__, type(fresh().traps).__mro__[1:]
type(fresh().traps)()
(t := type(fresh().traps)(), repr(t))
(t := type(fresh().traps)(), len(t))
(t := type(fresh().traps)(), t == {})
(t := type(fresh().traps)(), t == {s: False for s in S})
(t := type(fresh().traps)(), fresh().flags == t)
fresh().clear_flags(), fresh().clear_traps()
fresh().clear_flags(1)
(c := fresh(), c.copy(), c.__copy__())[1:]
fresh().copy(1)
C().__reduce__()
(c := C(flags=[M.Inexact]), c.__reduce__())[1]
copy.copy(C(prec=7))
(c := fresh(), c.create_decimal('1.23456789E+1000000'), sorted(k.__name__ for k, v in c.flags.items() if v))[1:]
(c := C(prec=3), c.create_decimal('1.23456'), c.flags[M.Inexact])[1:]
(c := C(prec=3), c.create_decimal(D('nan123456')), c.flags[M.InvalidOperation])
(c := C(prec=3, traps=[]), c.create_decimal(D('nan123456')), c.flags[M.InvalidOperation])[1:]
(c := C(prec=3, traps=[]), c.create_decimal(D('nan123')))[1]
C(prec=3, clamp=1, traps=[]).create_decimal(D('nan123'))
C(prec=3).create_decimal(1234567)
C(prec=3).create_decimal(1.1)
C(prec=3, traps=[M.FloatOperation]).create_decimal(1.1)
C(prec=3).create_decimal((0, (1, 2, 3, 4), 0))
C(prec=3).create_decimal(' 1.5 ')
C(prec=3).create_decimal('1_5')
C(prec=3).create_decimal()
C(prec=3).create_decimal(1, 2)
C(prec=3).create_decimal(num=1)
C(prec=3).create_decimal(object())
C(prec=3).create_decimal_from_float(0.1)
C(prec=3).create_decimal_from_float(12345)
C(prec=3).create_decimal_from_float('x')
fresh().abs(-1), fresh().add(1, 2), fresh().subtract(1, 2), fresh().multiply(3, 4), fresh().divide(1, 3)
fresh().abs()
fresh().abs(1, 2)
fresh().abs(x=1)
fresh().add(1)
fresh().add(1.5, 2)
fresh().divide(1, 0)
fresh().divmod(7, 2)
fresh().divmod(7)
fresh().divmod(7, 2, 1)
fresh().divmod(7, x=2)
fresh().divide_int(7, 2), fresh().remainder(7, 2), fresh().remainder_near(7, 2)
fresh().power(2, 10), fresh().power(2, 10, 7), fresh().power(a=2, b=3), fresh().power(2, b=3, modulo=5)
fresh().power(2, 10, 'x')
fresh().power(2)
fresh().fma(2, 3, 4)
fresh().fma(2, 3)
fresh().exp(1), fresh().ln(2), fresh().log10(3), fresh().sqrt(2), fresh().logb(7)
fresh().minus(1), fresh().plus(D('1.0000000000000000000000000000001')), fresh().next_minus(1), fresh().next_plus(1)
fresh().normalize(D('1.00')), fresh().to_integral(D('2.5')), fresh().to_integral_exact(D('2.5')), fresh().to_integral_value(D('3.5'))
fresh().compare(1, 2), fresh().compare_signal(1, 2), fresh().compare_total(1, 2), fresh().compare_total_mag(1, -2)
fresh().max(1, 2), fresh().max_mag(1, -2), fresh().min(1, 2), fresh().min_mag(1, -2), fresh().next_toward(1, 2)
fresh().quantize(D('1.2345'), D('0.01')), fresh().same_quantum(1, 2), fresh().scaleb(1, 2), fresh().shift(1, 2), fresh().rotate(1, 2)
fresh().logical_and(1, 1), fresh().logical_or(1, 0), fresh().logical_xor(1, 1), fresh().logical_invert(0)
fresh().copy_abs(-1), fresh().copy_negate(1), fresh().copy_sign(1, -2), fresh().copy_decimal(5), fresh()._apply(D('1.23'))
fresh().is_canonical(D(1)), fresh().canonical(D(1))
fresh().is_canonical(1)
fresh().canonical(1)
fresh().is_finite(1), fresh().is_infinite(1), fresh().is_nan(1), fresh().is_normal(1), fresh().is_qnan(1)
fresh().is_signed(-1), fresh().is_snan(1), fresh().is_subnormal(1), fresh().is_zero(0)
fresh().is_zero('0')
fresh().number_class(1), fresh().to_sci_string(D('1E+5')), fresh().to_eng_string(D('1E+5')), fresh().radix()
(c := fresh(), setattr(c, 'capitals', 0), c.to_sci_string(D('1E+5')))[2]
fresh().radix(1)
M.getcontext() is M.getcontext()
M.getcontext(1)
M.setcontext()
M.setcontext(5)
(M.setcontext(M.DefaultContext), M.getcontext() is M.DefaultContext)
(M.setcontext(M.BasicContext), M.getcontext() is M.BasicContext, M.getcontext())
(c := C(prec=5), M.setcontext(c), M.getcontext() is c)
M.localcontext(5)
M.localcontext(prec=0)
M.localcontext(x=1)
M.localcontext(fresh(), 1)
(m := M.localcontext(prec=3), type(m).__name__, type(m).__module__)
(m := M.localcontext(prec=3), type(m)())
(m := M.localcontext(prec=3), m.__enter__(1))
(m := M.localcontext(prec=3), m.__exit__(a=1))
(m := M.localcontext(prec=3), m.__enter__().prec, M.getcontext().prec, m.__exit__(None, None, None), M.getcontext().prec)
(m := M.localcontext(prec=3), m.__exit__(1, 2, 3, 4, 5))
M.IEEEContext(64)
M.IEEEContext(512)
M.IEEEContext(544)
M.IEEEContext(48)
M.IEEEContext(0)
M.IEEEContext(-32)
M.IEEEContext(2**63)
M.IEEEContext(64.0)
M.IEEEContext('64')
M.IEEEContext()
M.IEEEContext(bits=64)
M.__getattr__('x')
M.__getattr__('__version__')
M.__getattr__()
M.__getattr__('a', 'b')
M.__getattr__(name='x')
M.__getattr__(5)
M.MAX_PREC, M.MAX_EMAX, M.MIN_EMIN, M.MIN_ETINY, M.IEEE_CONTEXT_MAX_BITS, M.SPEC_VERSION, M.__libmpdec_version__
M.HAVE_CONTEXTVAR, M.HAVE_THREADS
[k for k in vars(M) if not k.startswith('__') or k in ('__getattr__', '__libmpdec_version__')]
M.DefaultContext, M.BasicContext, M.ExtendedContext
[c.__name__ for c in M.Underflow.__mro__], [c.__name__ for c in M.DivisionUndefined.__mro__], [c.__name__ for c in M.FloatOperation.__mro__]
M.DecimalTuple, M.DecimalTuple._fields, M.DecimalTuple.__module__
[k for k in vars(type(fresh().traps))]
[k for k in vars(M.DecimalTuple)]
M.Decimal.__name__, M.Decimal.__qualname__, M.Context.__module__
isinstance(D(1), numbers.Number), isinstance(D(1), numbers.Real)
(c := C(traps=[M.Inexact]), c.divide(1, 3))
(c := C(traps=[M.Inexact, M.Rounded]), c.divide(1, 3))
(c := C(traps=list(S)), c.divide(0, 0))
(c := C(traps=list(S)), c.divide(1, 0))
(c := C(traps=list(S)), c.create_decimal('x'))
(c := C(traps=list(S)), c.multiply(D('1E+999999'), 10))
(c := C(traps=list(S)), c.multiply(D('1E-999999'), D('0.1')))
(c := C(traps=list(S), clamp=1), c.create_decimal(D('1E+999999')))
(c := C(traps=list(S)), c.quantize(D(1), D('1E-1000')))
(c := C(traps=list(S)), c.ln(-1))
(c := C(traps=list(S)), c.divide_int(D('1E+100'), 1))
(c := C(traps=list(S)), c.remainder(1, 0))
(c := C(traps=[M.FloatOperation]), M.setcontext(c), D(1.5))
(c := C(traps=[M.FloatOperation]), M.setcontext(c), D(1) < 1.5)
(c := C(traps=[M.FloatOperation]), M.setcontext(c), D(1) == 1.5, c.flags[M.FloatOperation])[3:]
(c := C(traps=[]), M.setcontext(c), D('nan') < 1, c.flags[M.InvalidOperation])[2:]
(c := C(), M.setcontext(c), D('nan') < 1)
(c := C(), M.setcontext(c), D('snan') == 1)
(c := C(), M.setcontext(c), int(D('1E+999999') * 10))
(c := C(), M.setcontext(c), str(D(1) / 7))
(c := C(prec=50), M.setcontext(c), str(D(1) / 7))
(c := C(capitals=0), M.setcontext(c), str(D('1E+5')), repr(D('-inf')))
(c := C(traps=[]), M.setcontext(c), D(2) ** D(2**70), c.flags)
(c := C(traps=[]), M.setcontext(c), D(10) ** -10000000, c.flags)
"""


def probe_namespace(module: Any) -> dict[str, object]:
    import copy
    import fractions
    import numbers
    signals = (module.InvalidOperation, module.FloatOperation, module.DivisionByZero, module.Overflow, module.Underflow,
               module.Subnormal, module.Inexact, module.Rounded, module.Clamped)

    def fresh() -> object:
        return module.Context(traps=[])

    return {"D": module.Decimal, "C": module.Context, "M": module, "S": signals, "fresh": fresh, "copy": copy,
            "fractions": fractions, "numbers": numbers, "frozendict": getattr(builtins, "frozendict", dict)}


def evaluator(line: str, ns: dict[str, object]) -> Callable[[], object]:
    return lambda: eval(line, ns)                # noqa: S307  # the harness's own expressions


def run_probes(c_module: Any, prelude: Any) -> int:
    import _pydecimal                            # CPython's message for '0' * a huge int changes once the interpreter has
    for _ in range(8):                           # specialized the multiplication: warm _pydecimal's format path up first
        with contextlib.suppress(OverflowError):
            format(_pydecimal.Decimal("1.5"), ".99999999999999999999f")
    differences = 0
    count = 0
    for line in PROBES.strip().splitlines():
        count += 1
        results = []
        for module in (c_module, prelude):
            module.setcontext(module.Context())
            ns = probe_namespace(module)
            results.append(observe(evaluator(line, ns)))
        if results[0] != results[1]:
            differences += 1
            print(f"DIFF  {line}\n   C: {results[0]}\n   P: {results[1]}")
    print(f"probes: {count}, differences: {differences}")
    return differences


# ---- the .decTest files: the operations of the specification's tests, on both -----------------------------------------------

OPERATIONS = {
    "abs": "abs", "add": "add", "and": "logical_and", "apply": "_apply", "canonical": "canonical", "class": "number_class",
    "compare": "compare", "comparesig": "compare_signal", "comparetotal": "compare_total", "comparetotmag": "compare_total_mag",
    "copy": "copy_decimal", "copyabs": "copy_abs", "copynegate": "copy_negate", "copysign": "copy_sign", "divide": "divide",
    "divideint": "divide_int", "exp": "exp", "fma": "fma", "invert": "logical_invert", "iscanonical": "is_canonical",
    "isfinite": "is_finite", "isinfinite": "is_infinite", "isnan": "is_nan", "isnormal": "is_normal", "isqnan": "is_qnan",
    "issigned": "is_signed", "issnan": "is_snan", "issubnormal": "is_subnormal", "iszero": "is_zero", "ln": "ln",
    "log10": "log10", "logb": "logb", "max": "max", "maxmag": "max_mag", "min": "min", "minmag": "min_mag", "minus": "minus",
    "multiply": "multiply", "nextminus": "next_minus", "nextplus": "next_plus", "nexttoward": "next_toward",
    "or": "logical_or", "plus": "plus", "power": "power", "quantize": "quantize", "reduce": "normalize",
    "remainder": "remainder", "remaindernear": "remainder_near", "rotate": "rotate", "samequantum": "same_quantum",
    "scaleb": "scaleb", "shift": "shift", "squareroot": "sqrt", "subtract": "subtract", "toeng": "to_eng_string",
    "tosci": "to_sci_string", "tointegral": "to_integral_value", "tointegralx": "to_integral_exact", "xor": "logical_xor",
}
ROUNDINGS = {"ceiling": "ROUND_CEILING", "down": "ROUND_DOWN", "floor": "ROUND_FLOOR", "half_down": "ROUND_HALF_DOWN",
             "half_even": "ROUND_HALF_EVEN", "half_up": "ROUND_HALF_UP", "up": "ROUND_UP", "05up": "ROUND_05UP"}


def tokens(line: str) -> list[str]:
    """A test line's words: a quoted word keeps its spaces, and a doubled quote inside it is one quote."""
    out: list[str] = []
    i, n = 0, len(line)
    while i < n:
        ch = line[i]
        if ch.isspace():
            i += 1
            continue
        if ch in "'\"":
            j = i + 1
            word = []
            while j < n:
                if line[j] == ch:
                    if j + 1 < n and line[j + 1] == ch:
                        word.append(ch)
                        j += 2
                        continue
                    break
                word.append(line[j])
                j += 1
            out.append("".join(word))
            i = j + 1
            continue
        if line.startswith("--", i):
            break
        j = i
        while j < n and not line[j].isspace():
            j += 1
        out.append(line[i:j])
        i = j
    return out


def dectest_lines(path: Path) -> Iterator[str]:   # a file's own lines: an included file runs as a file of its own
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        words = tokens(raw)
        if words and words[0].lower() == "dectest:":
            continue
        yield raw


def one_test(module: Any, settings: dict[str, str], op: str, operands: list[str], trapped: bool) -> str:
    def run() -> object:
        ctx = module.Context(prec=int(settings.get("precision", "9")),
                             rounding=ROUNDINGS[settings.get("rounding", "half_up")],
                             Emax=int(settings.get("maxexponent", "999")), Emin=int(settings.get("minexponent", "-999")),
                             clamp=int(settings.get("clamp", "0")), traps=[], flags=[])
        args = [module.Decimal(v) for v in operands]
        if trapped:
            for s in (module.InvalidOperation, module.FloatOperation, module.DivisionByZero, module.Overflow,
                      module.Underflow, module.Subnormal, module.Inexact, module.Rounded, module.Clamped):
                ctx.traps[s] = True
        result = getattr(ctx, OPERATIONS[op])(*args)
        flags = [s.__name__ for s, v in ctx.flags.items() if v]
        return (str(result) if isinstance(result, module.Decimal) else result, flags, repr(ctx))

    return observe(run)


def run_dectests(c_module: Any, prelude: Any, directory: Path, names: list[str]) -> int:
    files = [directory / (n if n.endswith(".decTest") else n + ".decTest") for n in names] if names else sorted(
        directory.glob("*.decTest"))
    differences = 0
    count = 0
    skipped = 0
    for path in files:
        settings: dict[str, str] = {}
        for raw in dectest_lines(path):
            words = tokens(raw)
            if not words:
                continue
            if words[0].endswith(":"):
                settings[words[0][:-1].lower()] = words[1].lower() if len(words) > 1 else ""
                continue
            if "->" not in words or len(words) < 3:
                continue
            arrow = words.index("->")
            op = words[1].lower()
            operands = words[2:arrow]
            if op not in OPERATIONS or any("#" in v for v in operands) or settings.get("extended", "1") != "1":
                skipped += 1
                continue
            if int(settings.get("precision", "9")) > 999999999999999999:
                skipped += 1
                continue
            for trapped in (False, True):
                count += 1
                for module in (c_module, prelude):
                    module.setcontext(module.Context())
                a = one_test(c_module, settings, op, operands, trapped)
                b = one_test(prelude, settings, op, operands, trapped)
                if a != b:
                    differences += 1
                    if differences <= 40:
                        print(f"DIFF  {path.name}: {raw.strip()} (traps {'on' if trapped else 'off'})\n   C: {a}\n   P: {b}")
    print(f"dectest: {count} runs ({skipped} lines skipped), differences: {differences}")
    return differences


# ---- a conformance case with decimal over the prelude ------------------------------------------------------------------------

def run_case(prelude: Any, case: Path, expected: Path) -> int:
    for name in ("decimal", "fractions", "statistics", "_pydecimal"):
        sys.modules.pop(name, None)
    sys.modules["_decimal"] = prelude
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        try:
            runpy.run_path(str(case), run_name="__main__")
        except SystemExit:
            pass
    want = json.loads(expected.read_text())["stdout"]
    got = out.getvalue()
    if got == want:
        print(f"case {case.name}: stdout matches ({len(want.splitlines())} lines)")
        return 0
    want_lines, got_lines = want.splitlines(), got.splitlines()
    shown_count = 0
    for i in range(max(len(want_lines), len(got_lines))):
        w = want_lines[i] if i < len(want_lines) else "<none>"
        g = got_lines[i] if i < len(got_lines) else "<none>"
        if w != g:
            print(f"line {i + 1}\n  want: {w}\n  got:  {g}")
            shown_count += 1
            if shown_count >= 40:
                break
    print(f"case {case.name}: stdout differs")
    return 1


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in ("probes", "dectest", "case"):
        print(__doc__)
        return 2
    prelude = load_prelude()
    if argv[0] == "case":
        return run_case(prelude, Path(argv[1]), Path(argv[2]))
    import _decimal as c_module
    if argv[0] == "probes":
        return 1 if run_probes(c_module, prelude) else 0
    return 1 if run_dectests(c_module, prelude, Path(argv[1]), argv[2:]) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
