"""L3, as the integer-loop slice needs it (phase 2; the author's order of 2026-12-09, docs/DECISIONS.md; docs/typed-slice.md).

A typed body of one code object: what runs when the values it was written for are what its guards ask, beside the boxed body
L2 gives (the C++ of both is one function: a guard that fails jumps to the boxed body's matching point). L3 says, for every
temporary, how its value is held:

* `int`: an exact int (its class is int itself) as the runtime holds any int, a tagged immediate or a big int: an `Obj` the
  frame's local or a `Ref` holds. Its operations are int's own, called without dispatch.
* `i64`: a machine int, which a range certificate (validation/certificates.py) has proved fits; its operations are the machine's.
* `bool`: a C++ bool, what a comparison of exact ints gives (COMPARE_OP then TO_BOOL) and an `if` tests.
* `obj`: any object, held by a `Ref` (a call's result, a global, an attribute, a local of a program's class): its operations
  are the protocol's, with the immediates' path first (rt::add_fast), and it is released where L2 releases it, as a finaliser
  could see. A frame local's value is a view instead (an `Obj`, no count), as CPython 3.15's LOAD_FAST_BORROW, unless the load
  is `held` (LoadLocal).
* `meth`: what LOAD_ATTR's method form found for a call that follows (the methods row, Question 87): the function of a method
  the receiver's class has, when the site's entry says so (entered directly at the call), else what the generic load gave.

The frame's locals stay what they are in the boxed body, `Ref` slots, and a typed body keeps them current at every store, so a
traceback, a signal handler or the boxed body after a guard sees what CPython's frame would. What L3 holds grows with what the
slice needs (the author: minimal L3 by need; ownership, escape and the other facts come with the passes that produce them).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from validation.certificates import RangeCertificate

REPS = ("int", "i64", "bool", "obj", "meth")


@dataclass(frozen=True)
class T:
    """A typed temporary: L2's number, and how its value is held."""
    n: int
    rep: str


@dataclass(frozen=True)
class IntConst:
    value: int                                   # within the tagged immediate's range


@dataclass(frozen=True)
class Counter:
    """The machine value of a range loop's variable (`var`) in the loop's body."""
    var: str


@dataclass(frozen=True)
class NoneConst:
    """None (immortal): rep obj."""


@dataclass(frozen=True)
class ObjConst:
    """A str constant: the module's own object, the one the boxed body uses (CPython's co_consts entry), rep obj."""
    value: str


Atom = T | IntConst | Counter | NoneConst | ObjConst


# ---- operations ----

@dataclass(frozen=True)
class LoadLocal:
    """A frame local's exact int (rep int), or a new reference to any object it holds (rep obj); `checked`: it may be unbound
    here, so the load raises UnboundLocalError as L2's. An unchecked load is a view (an `Obj` the local's own reference keeps, as
    CPython 3.15's LOAD_FAST_BORROW is) unless `held`, when the temporary takes a count of its own: the local is stored before
    the temporary's last use (RL-1235), or the temporary is a method load's receiver or a call's callable, which L4 hands on."""
    name: str
    checked: bool
    rep: str = "int"
    held: bool = False


@dataclass(frozen=True)
class Mod:
    """i64 % a nonzero literal: Python's floor modulo on machine ints (rt::py_mod), under `cert`."""
    a: Atom
    divisor: int
    cert: RangeCertificate


@dataclass(frozen=True)
class AddInt:
    """An exact int plus an i64: int's own add, the immediates' when they fit (rt::int_add_i64); rep int."""
    a: Atom
    b: Atom


@dataclass(frozen=True)
class Box:
    """An i64 as an exact int (a tagged immediate: the certificate proved it fits); rep int."""
    a: Atom


@dataclass(frozen=True)
class LoadGlobal:
    """LOAD_GLOBAL, as L2 loads it; rep obj."""
    name: str


@dataclass(frozen=True)
class Arith:
    """a + b or a - b (`op`), the immediates' path first and else the protocol's (BINARY_OP, the in-place form for `inplace`):
    rep int when both operands are exact ints (int's operations give exact ints), else obj."""
    op: str
    a: Atom
    b: Atom
    inplace: bool = False


@dataclass(frozen=True)
class Compare:
    """Two exact ints compared (< <= == != > >=): rep bool."""
    op: str
    a: Atom
    b: Atom


@dataclass(frozen=True)
class Call:
    """A call of `func` (a global's value) with positional arguments, as L2's: when `direct` names a function of this unit
    with a typed body and its guard holds (the value is a function of that code), the function's body is entered directly;
    otherwise the call is the generic one (invoke). Rep obj."""
    func: Atom
    args: tuple[Atom, ...]
    direct: str | None
    moved: tuple[int, ...] = ()                  # L2's: the places the call takes over (-1 the callable), the generic path's
    # a class of the unit called (CALL_ALLOC_AND_ENTER_INIT): its global name, whose __init__'s body is entered directly with the
    # instance made when the class's entry names that function (rt::init_function); the arguments stay the call's until it
    # returns, as the generic call keeps them (D-45)
    init: str | None = None
    # in a loop region or a typed body, CPython's specialised call made directly where its guard holds: "str", str of one
    # argument (CALL_STR_1); "builtin", a built-in's (CALL_BUILTIN_O, CALL_BUILTIN_FAST); the generic call otherwise
    builtin: str | None = None


@dataclass(frozen=True)
class Copy:
    a: Atom


@dataclass(frozen=True)
class GetAttr:
    """`obj.name` (LOAD_ATTR) at a site of its own: a promoted field of a program's class's object read where the site's entry
    says, else getattr at the site (rt::attr_at); rep obj."""
    obj: Atom
    name: str


@dataclass(frozen=True)
class LoadMethod:
    """LOAD_ATTR's method form for the call that follows (L2's GetAttr.method), at the load's place: `direct` names the method
    of the receiver's class (the oracle's type) a call may enter directly, when the site's entry finds a function of its code
    (rt::method_at); otherwise the generic load (load_method), which may empty the receiver. Rep meth."""
    recv: T
    name: str
    direct: tuple[str, str] | None
    # in a loop region or a typed body, `o.append(x)` (CALL_LIST_APPEND): an exact list's append made with no method load, the
    # generic load and call otherwise
    list_append: bool = False


@dataclass(frozen=True)
class CallMethod:
    """The call after LoadMethod (L2's Call.method): the method's body entered directly with the receiver first when the load
    found the function, else the generic call of what it gave (invoke_method_moving). `args` begins with the receiver. Rep obj."""
    method: T
    args: tuple[Atom, ...]
    moved: tuple[int, ...] = ()


Op = LoadLocal | Mod | AddInt | Box | LoadGlobal | Arith | Compare | Call | Copy | GetAttr | LoadMethod | CallMethod


# ---- statements ----

@dataclass(frozen=True)
class Line:
    n: int


@dataclass(frozen=True)
class Let:
    t: T
    op: Op


@dataclass(frozen=True)
class SetLocal:
    """A frame local takes an exact int (STORE_FAST)."""
    name: str
    value: Atom


@dataclass(frozen=True)
class Return:
    value: Atom


@dataclass(frozen=True)
class RangeLoop:
    """`for var in range(start, stop, step)` with range the builtin: the global `range_name` is loaded as L2 loads it, and the
    loop runs typed when it is the builtin range and the arguments are immediates (`start`, `stop` an exact int's atom; `step` a
    nonzero literal), else the boxed body runs from `deopt`, the statement after the load there, with the value loaded given to
    the load's temporary (`range_temp`, L2's): the global is read once, as CPython's LOAD_GLOBAL is, so a namespace key whose
    `__eq__` a lookup runs sees one lookup. The variable takes each value (a tagged immediate: `cert` proved the counter fits);
    a signal is looked for at each turn, as the boxed loop's."""
    var: str
    range_name: str
    prelude: tuple[Stmt, ...]                    # the arguments' loads, after range's and before the guard, as L2 orders them
    start: Atom
    stop: Atom
    step: int
    body: tuple[Stmt, ...]
    deopt: int
    cert: RangeCertificate
    line: int
    range_temp: int


@dataclass(frozen=True)
class EnterGuard:
    """At the typed body's start: each named parameter is an exact int, else the boxed body runs from its start."""
    params: tuple[str, ...]


@dataclass(frozen=True)
class If:
    cond: Atom                                   # a bool
    then: tuple[Stmt, ...]
    orelse: tuple[Stmt, ...] = ()


@dataclass(frozen=True)
class Declare:
    """A temporary declared before it is assigned (`into`), owned (a Ref): one both branches of the next If assign, or a
    method load's, declared before its object's so that it outlives it on unwinding (RL-1208)."""
    t: T


@dataclass(frozen=True)
class Release:
    """L2's release of an owned temporary, where L2 has it."""
    t: T


@dataclass(frozen=True)
class SetAttr:
    """`obj.name = value` (STORE_ATTR) at a site of its own: into the promoted field the site's entry names, else setattr."""
    obj: Atom
    name: str
    value: Atom


@dataclass(frozen=True)
class SetItem:
    """`obj[key] = value` (L2's SetItem), the generic store (STORE_SUBSCR, rt::setitem), as the boxed body makes it."""
    obj: Atom
    key: Atom
    value: Atom


Stmt = Line | Let | SetLocal | Return | RangeLoop | EnterGuard | If | Declare | Release | SetAttr | SetItem


@dataclass(frozen=True)
class TypedBody:
    """A code object's typed body: its statements, and the boxed body's statements (indexes into the L2 body) a guard may
    resume at."""
    qualname: str
    body: tuple[Stmt, ...]
    resumes: frozenset[int] = field(default_factory=frozenset)
    certificates: tuple[RangeCertificate, ...] = ()
    handed_temps: frozenset[int] = field(default_factory=frozenset)   # the boxed body's temporaries a guard gives a value


@dataclass(frozen=True)
class Region:
    """A loop region (C3's, Question 87's 2 A; the author's B on Question 89): a `for v in range(...)` at the top level of a
    function with no typed body, lowered typed by itself. It stands in for the boxed statements from `start`, the index in
    the L2 body of the load of the global `range`, to `end`, the loop's own; when its guard does not hold, the boxed body
    runs from `start + 1` with the value it loaded. Every local but the loop's variable is an object's, read and stored in
    the frame's own slot; the variable is a machine counter under the loop's certificate, stored at each turn."""
    start: int
    end: int
    loop: RangeLoop
    certificates: tuple[RangeCertificate, ...] = ()
    handed_temps: frozenset[int] = field(default_factory=frozenset)   # the boxed body's temporaries the guard gives a value
