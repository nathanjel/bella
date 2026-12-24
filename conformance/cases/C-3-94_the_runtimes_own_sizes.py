# clause: C-3-94
# spec: section 2 (`sys.getsizeof` values and the sizes they are made from: the compiled program's own); Question 35: A (D-66)
# status: P1
# source: Python/sysmodule.c (_PySys_GetSizeOf, sys_getsizeof), Objects/typeobject.c (object___sizeof___impl,
#         type___sizeof___impl), the __sizeof__ of list, dict, set, frozenset, frozendict, str, int, bytearray, code, frame,
#         generator, itertools' four, deque, OrderedDict, BytesIO, the buffered streams and struct.Struct (a frame's, a
#         coroutine's and an async generator's are only there: frame introspection is E-02's, running a coroutine [P2+])
"""The sizes are the compiled program's own, so no number is shown and no two sizes are compared: what is shown holds on both
sides. Every object has a size: its `__sizeof__` and `sys.getsizeof` are ints above 0, the second at least the first. A
class's own `__sizeof__` is where `getsizeof` starts; a negative value is a ValueError, a value that is no int a TypeError,
one past a C size an OverflowError; a TypeError (a `__sizeof__` that is None, or one that takes an argument) gives the
default when one is given, and any other error passes through. The types that have a `__sizeof__` of their own have it,
each takes no argument and refuses an object of another type."""
import collections
import io
import itertools
import struct
import sys
import types
import weakref
from collections.abc import Callable, Generator


class Plain:
    pass


class Slotted:
    __slots__ = ("a", "b")


class Text(str):
    pass


class Items(list[int]):
    pass


class Number(int):
    pass


def gen() -> Generator[int]:
    yield 1


OBJECTS: list[tuple[str, object]] = [
    ("[]", []), ("[1, 2, 3]", [1, 2, 3]), ("list(range(100))", list(range(100))), ("{}", {}),
    ("dict of 50", {i: i for i in range(50)}), ("set()", set()), ("{1, 2}", {1, 2}), ("frozenset()", frozenset()),
    ("frozendict", frozendict(a=1)), ("''", ""), ("'ab'", "ab"), ("'é' * 10", "é" * 10), ("'\\U0001f600'", "\U0001f600"),  # noqa: F821
    ("b''", b""), ("b'abc'", b"abc"), ("bytearray(10)", bytearray(10)), ("0", 0), ("5", 5), ("10 ** 30", 10 ** 30),
    ("-10 ** 30", -10 ** 30), ("True", True), ("None", None), ("1.5", 1.5), ("1j", 1j), ("()", ()), ("(1, 2)", (1, 2)),
    ("range(10)", range(10)), ("slice(1)", slice(1)), ("type", type), ("int", int), ("Plain", Plain), ("Plain()", Plain()),
    ("Slotted()", Slotted()), ("Text('ab')", Text("ab")), ("Items([1])", Items([1])), ("Number(10 ** 30)", Number(10 ** 30)),
    ("a function", gen), ("a lambda", lambda: 0), ("a module", sys), ("a generator", gen()), ("a code object", gen.__code__), ("iter([])", iter([])),
    ("{}.keys()", {}.keys()), ("a bound method", [].append), ("property()", property()), ("memoryview(b'ab')", memoryview(b"ab")),
    ("BytesIO(b'x')", io.BytesIO(b"x")), ("StringIO()", io.StringIO()), ("deque([1])", collections.deque([1])),
    ("OrderedDict(a=1)", collections.OrderedDict(a=1)), ("combinations", itertools.combinations("ab", 1)),
    ("combinations_with_replacement", itertools.combinations_with_replacement("ab", 1)),
    ("permutations", itertools.permutations("ab")), ("product", itertools.product("ab", repeat=2)),
    ("Struct('i')", struct.Struct("i")), ("BufferedReader", io.BufferedReader(io.BytesIO(b"x"))),
    ("BufferedWriter", io.BufferedWriter(io.BytesIO())), ("BufferedRandom", io.BufferedRandom(io.BytesIO())),  # type: ignore[arg-type]
    ("weakref.ref(Plain)", weakref.ref(Plain)), ("Exception()", Exception()), ("NotImplemented", NotImplemented),
]
for label, value in OBJECTS:
    own = type(value).__sizeof__(value)                 # the special method, as getsizeof looks it up
    whole = sys.getsizeof(value)
    print(label, type(own).__name__, type(whole).__name__, own > 0, whole >= own)


def outcome(run: Callable[[], object]) -> str:
    try:
        return "gives " + type(run()).__name__
    except Exception as e:
        return type(e).__name__


class Sized:
    def __sizeof__(self) -> int:
        return 100


class Flag:
    def __sizeof__(self) -> bool:
        return True


class Subclassed:
    def __sizeof__(self) -> int:
        return Number(7)


class Negative:
    def __sizeof__(self) -> int:
        return -1


class Fractional:
    def __sizeof__(self) -> float:  # type: ignore[override]
        return 1.5


class Textual:
    def __sizeof__(self) -> str:  # type: ignore[override]
        return "5"


class Huge:
    def __sizeof__(self) -> int:
        return 2 ** 64


class Absent:
    __sizeof__ = None  # type: ignore[assignment]


class Taking:
    def __sizeof__(self, extra: int) -> int:  # type: ignore[override]
        return extra


class Failing:
    def __sizeof__(self) -> int:
        raise KeyError("size")


class Grown(list[int]):
    def __sizeof__(self) -> int:
        return super().__sizeof__() + 1000


print("program's", sys.getsizeof(Sized()) >= 100, sys.getsizeof(Flag()) >= 1, sys.getsizeof(Subclassed()) >= 7,
      sys.getsizeof(Grown()) >= 1000, type(sys.getsizeof(Subclassed())).__name__)
def shown(run: Callable[[], object]) -> str:
    try:
        return repr(run())
    except Exception as e:
        return type(e).__name__


def program_row(made: object) -> None:
    print(type(made).__name__, outcome(lambda: sys.getsizeof(made)), shown(lambda: sys.getsizeof(made, -1)))


for cls in (Negative, Fractional, Textual, Huge, Absent, Taking, Failing):
    program_row(cls())
print("arguments", outcome(lambda: sys.getsizeof()), outcome(lambda: sys.getsizeof(1, 2, 3)),  # type: ignore[call-arg]
      outcome(lambda: sys.getsizeof(object=[])), outcome(lambda: sys.getsizeof([], default=0)),  # type: ignore[call-arg]
      outcome(lambda: sys.getsizeof([], 0)), outcome(lambda: sys.getsizeof([], nothing=0)))  # type: ignore[call-arg]

TYPES: list[tuple[type, object]] = [
    (object, Plain()), (int, 10 ** 30), (str, "ab"), (list, [1]), (dict, {1: 2}), (set, {1}), (frozenset, frozenset([1])),
    (frozendict, frozendict(a=1)), (bytearray, bytearray(b"ab")), (type, Plain), (types.CodeType, gen.__code__),  # noqa: F821
    (types.GeneratorType, gen()), (itertools.combinations, itertools.combinations("ab", 1)),
    (itertools.combinations_with_replacement, itertools.combinations_with_replacement("ab", 1)),
    (itertools.permutations, itertools.permutations("ab")), (itertools.product, itertools.product("ab")),
    (collections.deque, collections.deque()), (collections.OrderedDict, collections.OrderedDict()),
    (io.BytesIO, io.BytesIO()), (io.BufferedReader, io.BufferedReader(io.BytesIO())),
    (io.BufferedWriter, io.BufferedWriter(io.BytesIO())), (io.BufferedRandom, io.BufferedRandom(io.BytesIO())),  # type: ignore[arg-type]
    (struct.Struct, struct.Struct("i")),
]
def type_row(t: type, instance: object) -> None:
    method = t.__dict__["__sizeof__"]
    other: object = object() if t is not object else 1
    print(t.__name__, "__sizeof__" in t.__dict__, outcome(lambda: method(instance)), outcome(lambda: method(instance, 1)),
          outcome(lambda: method()), outcome(lambda: method(instance, x=1)), outcome(lambda: method(other)),
          outcome(lambda: method(True)))


for t, instance in TYPES:
    type_row(t, instance)
print("without instances here", [t.__name__ for t in (types.FrameType, types.CoroutineType, types.AsyncGeneratorType)
                                 if "__sizeof__" in t.__dict__])
print("own of others", [t.__name__ for t in (tuple, bytes, float, complex, bool, range, slice, memoryview) if "__sizeof__" in t.__dict__])
print("int's of a bool", outcome(lambda: int.__sizeof__(True)), outcome(lambda: list.__sizeof__(Items())),
      outcome(lambda: str.__sizeof__(Text("x"))))
