"""L3, as the integer-loop slice needs it (phase 2; the author's order of 2026-12-09, docs/DECISIONS.md; docs/typed-slice.md).

A typed body of one code object: what runs when the values it was written for are what its guards ask, beside the boxed body
L2 gives (the C++ of both is one function: a guard that fails jumps to the boxed body's matching point). L3 says, for every
temporary, how its value is held:

* `int`: an exact int (its class is int itself) as the runtime holds any int, a tagged immediate or a big int: an `Obj` the
  frame's local or a `Ref` holds. Its operations are int's own, called without dispatch.
* `i64`: a machine int, which a range certificate (validation/certificates.py) has proved fits; its operations are the machine's.

The frame's locals stay what they are in the boxed body, `Ref` slots, and a typed body keeps them current at every store, so a
traceback, a signal handler or the boxed body after a guard sees what CPython's frame would. What L3 holds grows with what the
slice needs (the author: minimal L3 by need; ownership, escape and the other facts come with the passes that produce them).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from validation.certificates import RangeCertificate

REPS = ("int", "i64")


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


Atom = T | IntConst | Counter


# ---- operations ----

@dataclass(frozen=True)
class LoadLocal:
    """A frame local's exact int (rep int); `checked`: it may be unbound here, so the load raises UnboundLocalError as L2's."""
    name: str
    checked: bool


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


Op = LoadLocal | Mod | AddInt | Box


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
    nonzero literal), else the boxed body runs from `deopt` (the loop's first statement there). The variable takes each value
    (a tagged immediate: `cert` proved the counter fits); a signal is looked for at each turn, as the boxed loop's."""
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


@dataclass(frozen=True)
class EnterGuard:
    """At the typed body's start: each named parameter is an exact int, else the boxed body runs from its start."""
    params: tuple[str, ...]


Stmt = Line | Let | SetLocal | Return | RangeLoop | EnterGuard


@dataclass(frozen=True)
class TypedBody:
    """A code object's typed body: its statements, and the boxed body's statements (indexes into the L2 body) a guard may
    resume at."""
    qualname: str
    body: tuple[Stmt, ...]
    resumes: frozenset[int] = field(default_factory=frozenset)
    certificates: tuple[RangeCertificate, ...] = ()
