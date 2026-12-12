"""L4, as the integer-loop slice needs it (phase 2; docs/typed-slice.md): the C++ of a typed body as a tree, checked (wf4,
pipeline/l4/wf.py) before a line of it is printed (pipeline/l4/printer.py, which holds no logic of its own).

It covers what a typed body writes: declarations with a C++ type, assignments, calls into the runtime by name, `if`, a counted
`for`, `break`, `goto` to the boxed body, `return`, comments. The boxed body around it is still written by the emitter
(pipeline/backend/cpp.py); its port onto L4 comes later (the author's order of 2026-12-09).
"""
from __future__ import annotations

from dataclasses import dataclass

CTYPES = ("std::int64_t", "Obj", "Ref", "rt::Owned", "bool", "rt::Site*", "rt::PyFunction*")


@dataclass(frozen=True)
class CName:
    id: str


@dataclass(frozen=True)
class CInt:
    value: int


@dataclass(frozen=True)
class CStr:
    value: str                                   # printed as a C string literal


@dataclass(frozen=True)
class CCall:
    fn: str
    args: tuple[CExpr, ...] = ()


@dataclass(frozen=True)
class CMethod:
    obj: CExpr
    name: str
    args: tuple[CExpr, ...] = ()


@dataclass(frozen=True)
class CBin:
    op: str                                      # < > || && ==
    a: CExpr
    b: CExpr


@dataclass(frozen=True)
class CNot:
    a: CExpr


@dataclass(frozen=True)
class CAddr:
    """`&name`: a name of the unit (a code object's record)."""
    id: str


@dataclass(frozen=True)
class CBraced:
    """`{a, b}`: an initializer list (invoke's arguments)."""
    items: tuple[CExpr, ...]


CExpr = CName | CInt | CStr | CCall | CMethod | CBin | CNot | CAddr | CBraced


@dataclass(frozen=True)
class CDecl:
    ctype: str
    name: str
    init: CExpr | None = None
    const: bool = False


@dataclass(frozen=True)
class CAssign:
    target: str
    value: CExpr


@dataclass(frozen=True)
class CExprStmt:
    e: CExpr


@dataclass(frozen=True)
class CIf:
    cond: CExpr
    then: tuple[CStmt, ...]
    orelse: tuple[CStmt, ...] = ()


@dataclass(frozen=True)
class CFor:
    """`for (init;; steps) { body }`: the condition is the body's own `if (...) break;`, where the boxed loop tests its end."""
    init: CDecl
    steps: tuple[CStep | CExpr, ...]
    body: tuple[CStmt, ...]


@dataclass(frozen=True)
class CStep:
    """`name += by` as a for's step."""
    name: str
    by: int


@dataclass(frozen=True)
class CRelease:
    """`name = Ref{};`: a reference let go where CPython's stack lets it go."""
    name: str


@dataclass(frozen=True)
class CBreak:
    pass


@dataclass(frozen=True)
class CGoto:
    label: str


@dataclass(frozen=True)
class CReturn:
    value: CExpr


@dataclass(frozen=True)
class CComment:
    text: str


@dataclass(frozen=True)
class CBlock:
    body: tuple[CStmt, ...]


CStmt = CDecl | CAssign | CRelease | CExprStmt | CIf | CFor | CBreak | CGoto | CReturn | CComment | CBlock
