# clause: C-3-97
# spec: section 3
# status: P1
# source: Objects/rangeobject.c (range_bool, range_new), Objects/classobject.c (method_descr_get), Objects/typeobject.c
#         (type_get_type_params, type_set_type_params, check_set_special_type_attr, type_get_text_signature,
#         _PyType_GetTextSignatureFromInternalDoc, type_new_set_doc), Objects/typeobject.c (super_getattro),
#         Python/traceback.c (tb_dir, tb_new), Modules/_operator.c (text_signature), Modules/_io/_iomodule.c, Python/Python-ast.c
"""Names the runtime lacked that a program can reach plainly (the final round's E2): `range.__bool__` and `range.__new__`,
`method.__get__`, `type.__type_params__` (a class's own, never inherited, set as any value, and the words when it cannot be
set or deleted) and `type.__text_signature__` (a built-in type's, and a class's from the docstring it was made with, by its
current name), `super.__getattribute__`, `traceback.__dir__` and `traceback.__new__`'s arguments, the `__weakref__` of
`io.UnsupportedOperation`, `struct.error` and the `ast` node classes that have it, and the `__text_signature__` of `operator`'s three
getters and of their instances."""
import ast
import io
import operator
import types
from collections.abc import Callable


def show(label: str, f: Callable[[], object]) -> None:
    try:
        print(label, f())
    except Exception as e:  # noqa: BLE001  # the row shows what any raise is
        print(label, type(e).__name__)


def kind(owner: type, name: str) -> str:
    return type(owner.__dict__[name]).__name__ if name in owner.__dict__ else "absent"


# ---- range
show("range.__bool__", lambda: (kind(range, "__bool__"), range.__bool__(range(0)), range(3).__bool__(), repr(range.__bool__)))  # type: ignore[attr-defined]
show("range.__bool__(range(1), 2)", lambda: range.__bool__(range(1), 2))  # type: ignore[attr-defined]
show("range.__new__", lambda: (kind(range, "__new__"), range.__new__(range, 3), range.__new__(range, 1, 9, 2), range.__new__.__self__ is range))  # type: ignore[attr-defined]
show("range.__new__(range)", lambda: range.__new__(range))  # type: ignore[call-overload]
show("range.__new__(int, 3)", lambda: range.__new__(int, 3))  # type: ignore[type-var]
show("range.__new__(range, 3, x=1)", lambda: range.__new__(range, 3, x=1))  # type: ignore[call-overload]


# ---- method.__get__
class A:
    def f(self) -> int:
        return 1


bound = A().f
show("method.__get__", lambda: (kind(types.MethodType, "__get__"), bound.__get__(5) is bound, bound.__get__(None, A) is bound))
show("method.__get__(None, None)", lambda: bound.__get__(None, None))
show("method.__get__()", lambda: bound.__get__())  # type: ignore[call-arg]


# ---- type.__type_params__
class G[T]:
    pass


class H(G[int]):
    pass


class Plain:
    pass


show("type.__type_params__", lambda: (kind(type, "__type_params__"), type.__type_params__, int.__type_params__, len(G.__type_params__),
                                      H.__type_params__, Plain.__type_params__, "__type_params__" in Plain.__dict__))


def set_params(target: type, value: object) -> object:
    target.__type_params__ = value  # type: ignore[assignment]  # the row: any value
    return target.__type_params__


show("Plain.__type_params__ = 5", lambda: (set_params(Plain, 5), Plain.__dict__["__type_params__"]))
show("int.__type_params__ = ()", lambda: set_params(int, ()))


def del_params(target: type) -> None:
    del target.__type_params__


show("del Plain.__type_params__", lambda: del_params(Plain))
show("del int.__type_params__", lambda: del_params(int))


# ---- type.__text_signature__
class Signed:
    "Signed(a, b=1, /)\n--\n\nA docstring with a signature."


def renamed() -> object:
    cls = type("Before", (), {"__doc__": "Before(x)\n--\n\n"})
    first = cls.__text_signature__
    cls.__name__ = "After"
    return first, cls.__text_signature__


def redoc() -> object:
    cls = type("R", (), {"__doc__": "R(q)\n--\n\n"})
    cls.__doc__ = "R(z, w)\n--\n\n"
    return cls.__text_signature__, cls.__doc__


class S(str):
    pass


show("type.__text_signature__", lambda: (kind(type, "__text_signature__"), Signed.__text_signature__, Plain.__text_signature__))
show("of built-in types", lambda: (int.__text_signature__, list.__text_signature__, object.__text_signature__, zip.__text_signature__,
                                   types.SimpleNamespace.__text_signature__, types.MethodType.__text_signature__, type.__text_signature__))
show("renamed", renamed)
show("a docstring set later", redoc)
show("dotted and odd", lambda: (type("a.b", (), {"__doc__": "b(z)\n--\n\n"}).__text_signature__,
                                type("D", (), {"__doc__": "D(a, b)\n--\n\x00rest"}).__text_signature__,
                                type("E", (), {"__doc__": "E(a)\n\n)\n--\n\n"}).__text_signature__,
                                type("F", (), {"__doc__": S("F(q)\n--\n\n")}).__text_signature__,
                                type("N", (), {"__doc__": None}).__text_signature__))
show("a docstring with a lone surrogate", lambda: type("U", (), {"__doc__": "U(a)\ud800"}))
show("type.__text_signature__ is read-only", lambda: setattr(Signed, "__text_signature__", "(x)"))


# ---- super.__getattribute__
class Base:
    def who(self) -> str:
        return "base"


class Child(Base):
    def who(self) -> str:
        return "child"

    def parent(self) -> object:
        s = super()
        return s.__getattribute__("who")(), kind(super, "__getattribute__")

    def wrong(self) -> object:
        return super().__getattribute__(5)  # type: ignore[arg-type]

    def missing(self) -> object:
        return super().__getattribute__("nothing")


show("super.__getattribute__", lambda: Child().parent())
show("super.__getattribute__(5)", lambda: Child().wrong())
show("super.__getattribute__('nothing')", lambda: Child().missing())
show("super.__getattribute__()", lambda: super(Child, Child()).__getattribute__())  # type: ignore[call-arg]


# ---- traceback
def caught() -> types.TracebackType:
    try:
        raise ValueError("v")
    except ValueError as e:
        assert e.__traceback__ is not None
        return e.__traceback__


tb = caught()
T = types.TracebackType
show("traceback.__dir__", lambda: (kind(T, "__dir__"), tb.__dir__(), dir(tb)))
show("traceback.__new__", lambda: kind(T, "__new__"))
show("T()", lambda: T())  # type: ignore[call-arg]
show("T(None, 1, 0, 1, 2)", lambda: T(None, 1, 0, 1, 2))  # type: ignore[call-arg, arg-type]
show("T(None, 1, 0)", lambda: T(None, 1, 0))  # type: ignore[call-arg]
show("T(None, 5, 0, 1)", lambda: T(None, 5, 0, 1))  # type: ignore[arg-type]
show("T(None, tb_next=None, tb_frame=5, tb_lasti=0)", lambda: T(None, tb_next=None, tb_frame=5, tb_lasti=0))  # type: ignore[call-arg, misc, arg-type]
show("T.__new__(int, None, 5, 0, 1)", lambda: T.__new__(int, None, 5, 0, 1))  # type: ignore[type-var, arg-type]

# ---- __weakref__
show("UnsupportedOperation.__weakref__", lambda: (kind(io.UnsupportedOperation, "__weakref__"), repr(io.UnsupportedOperation.__dict__["__weakref__"])))
show("the ast classes", lambda: [(c.__name__, kind(c, "__weakref__")) for c in (ast.AST, ast.expr, ast.Name, ast.stmt, ast.alias, ast.arg, ast.operator, ast.Add)])
show("struct.error and zlib.error", lambda: (kind(__import__("struct").error, "__weakref__"), kind(__import__("zlib").error, "__weakref__")))
show("an UnsupportedOperation is weakly referenced", lambda: __import__("weakref").ref(io.UnsupportedOperation("x"))() is None)

# ---- operator's getters
getters: list[object] = [operator.attrgetter("a"), operator.itemgetter(1), operator.methodcaller("m")]
show("operator's getters", lambda: [(type(g).__name__, kind(type(g), "__text_signature__"), type(g).__text_signature__, g.__text_signature__) for g in getters])  # type: ignore[attr-defined]
