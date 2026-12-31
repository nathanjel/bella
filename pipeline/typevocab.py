"""The L2 type vocabulary (phase 2's C1; `docs/DECISIONS.md`, 2026-12-09): what a type is, which types are well formed, and what
a value of each may be. The oracle (`pipeline/oracle.py`) writes these types from mypy's; `wf2` checks they are well formed;
`eval2`'s checking mode (`BELLA_CHECK_TYPES=1`) checks each value against its temporary's type.

A type is an upper bound (`docs/l2.md` section 8, decision 3): `int` admits a `bool` and a subclass of either; `float` admits
an `int` too, as PEP 484's numeric promotion lets a checked program pass one (mypy applies it); `bytes` is `bytes` alone, mypy's
strict mode having no promotion of `bytearray` or `memoryview`. A container's type bounds its items as they are when the value
is checked. `object` admits everything and is what a node without a type has.

A class of the program's own modules is `module.Class` (the main program's module `__main__`; pipeline/oracle.py's
`_program_class` says which classes): it admits an instance of the class or of a class that derives from it, found along the
value's class's MRO by each class's module and qualified name, read through `type`'s own descriptors, so no metaclass of the
program's runs. wf2 does not hold one program class below another (mypy did), as it holds containers leniently."""
from __future__ import annotations

from sys import int_info
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from typing import cast

from pipeline.host import __builtins__ as __builtins__, ast
from pipeline.quiet import quiet_compile

OBJECT = "object"
ATTRIBUTE = "bella_type"                         # the ast node's attribute that carries its type through the frontend's passes
SCALARS = frozenset({"int", "float", "str", "bytes", "bool", "NoneType"})
CHECKED_ITEMS = 64                               # the checking mode looks at a container's first items only


def type_of(node: object) -> str:
    """The type an ast node carries: what the oracle gave it, else `object`."""
    return str(getattr(node, ATTRIBUTE, OBJECT))


# Checking a value in a loop can otherwise repeat the same host parse and
# warnings context millions of times (C-3-95).
def parse(t: str) -> tuple[str, tuple[str, ...]]:
    """A type's head and its arguments' texts (`dict[str, list[int]]` -> ("dict", ("str", "list[int]"))); raises ValueError for
    a text that is no type of the vocabulary's grammar."""
    # An audit hook can change the digit limit during parsing. Cache only
    # texts too short to reach even the minimum limit, including conversion
    # of hexadecimal integers to decimal by ast.unparse (16 < 10**2).
    if len(t) > int_info.str_digits_check_threshold // 2:
        return _parse.__wrapped__(t)
    return _parse(t)


@lru_cache
def _parse(t: str) -> tuple[str, tuple[str, ...]]:
    try:
        with quiet_compile():
            node = ast.parse(t, mode="eval").body
    except SyntaxError:
        raise ValueError(f"not a type: {t!r}") from None
    if isinstance(node, ast.Name):
        return node.id, ()
    if isinstance(node, ast.Attribute) and _dotted(node):
        return ast.unparse(node), ()                # a program's class: module.Class
    if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name):
        if isinstance(node.slice, ast.Tuple) and not node.slice.elts:
            return node.value.id, ("()",)        # tuple[()]: the empty tuple's type
        items = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
        return node.value.id, tuple(ast.unparse(i) for i in items)
    raise ValueError(f"not a type: {t!r}")


def _dotted(node: ast.expr) -> bool:
    """A dotted name of two parts or more (`pkg.mod.Class`)."""
    while isinstance(node, ast.Attribute):
        node = node.value
    return isinstance(node, ast.Name)


def program_class(t: str) -> bool:
    """Whether a type is a class of the program's own modules (`module.Class`)."""
    try:
        return "." in parse(t)[0]
    except ValueError:
        return False


def well_formed(t: str) -> bool:
    """A type of the vocabulary: `object`, a scalar, a class of the program's own modules, or a container of them with its
    number of arguments."""
    try:
        head, args = parse(t)
    except ValueError:
        return False
    if head == OBJECT or head in SCALARS or "." in head:
        return not args
    if head in ("list", "set"):
        return len(args) == 1 and well_formed(args[0])
    if head == "dict":
        return len(args) == 2 and all(well_formed(a) for a in args)
    if head == "tuple":
        if args == ("()",):
            return True
        if len(args) == 2 and args[1] == "...":
            return well_formed(args[0])
        return bool(args) and all(a != "..." and well_formed(a) for a in args)
    return False


_PROMOTED = frozenset({("bool", "int"), ("bool", "float"), ("int", "float")})


def _tuple_items(args: tuple[str, ...]) -> tuple[tuple[str, ...], bool]:
    """A tuple type's items and whether it is `tuple[T, ...]` (its one item then T)."""
    if args == ("()",):
        return (), False
    if len(args) == 2 and args[1] == "...":
        return (args[0],), True
    return args, False


def subtype(a: str, b: str) -> bool:
    """Whether every value type `a` admits is admitted by `b`, as far as wf2 checks it: the promotions `bool` < `int` < `float`,
    containers by their items (leniently covariant: what mypy accepted, wf2 does not hold to invariance), a fixed tuple below
    `tuple[T, ...]` when its items are below T."""
    if b == OBJECT or a == b:
        return True
    if a == OBJECT:
        return False
    ha, aa = parse(a)
    hb, ab = parse(b)
    if "." in ha or "." in hb:                   # program classes by their names: one below another is mypy's to hold
        return "." in ha and "." in hb
    if ha in SCALARS or hb in SCALARS:
        return (ha, hb) in _PROMOTED
    if ha != hb:
        return False
    if ha != "tuple":
        return len(aa) == len(ab) and all(subtype(x, y) for x, y in zip(aa, ab, strict=True))
    (ia, va), (ib, vb) = _tuple_items(aa), _tuple_items(ab)
    if vb:
        return all(subtype(x, ib[0]) for x in ia)
    return not va and len(ia) == len(ib) and all(subtype(x, y) for x, y in zip(ia, ib, strict=True))


def admits(t: str, value: object) -> bool:
    """Whether a value may have this type: its class within the bound, a container's first items within theirs. Runs none of the
    program's code (eval2's checking mode calls it on the program's values): classes by `type()`, items by the built-in types' own
    methods, whatever a subclass overrides."""
    head, args = parse(t)
    if head == OBJECT:
        return True
    cls = type(value)
    if "." in head:
        return head in _class_names(cls)
    if head == "NoneType":
        return value is None
    if head == "bool":
        return cls is bool
    if head == "int":
        return issubclass(cls, int)
    if head == "float":
        return issubclass(cls, (int, float))
    if head == "str":
        return issubclass(cls, str)
    if head == "bytes":
        return issubclass(cls, bytes)
    if head == "list":
        return issubclass(cls, list) and all(admits(args[0], v) for v in list.__getitem__(cast("list[object]", value), slice(0, CHECKED_ITEMS)))
    if head == "set":
        return issubclass(cls, set) and all(admits(args[0], v)
                                            for _, v in zip(range(CHECKED_ITEMS), set.__iter__(cast("set[object]", value)), strict=False))
    if head == "dict":
        if not issubclass(cls, dict):            # before dict's own items(): a frozendict is no dict
            return False
        pairs = dict.items(cast("dict[object, object]", value))
        return all(admits(args[0], k) and admits(args[1], v) for _, (k, v) in zip(range(CHECKED_ITEMS), pairs, strict=False))
    if head == "tuple":
        if not issubclass(cls, tuple):
            return False
        items, variadic = _tuple_items(args)
        held = tuple.__getitem__(cast("tuple[object, ...]", value), slice(0, None))
        if variadic:
            return all(admits(items[0], v) for v in held[:CHECKED_ITEMS])
        return len(held) == len(items) and all(admits(a, v) for a, v in zip(items, held, strict=True))
    raise ValueError(f"not a type of the vocabulary: {t!r}")


_MRO = type.__dict__["__mro__"]
_QUALNAME = type.__dict__["__qualname__"]
_MODULE = type.__dict__["__module__"]


def _class_names(cls: type) -> set[str]:
    """The `module.Qualname` of each class along `cls`'s MRO, read through `type`'s own descriptors (a metaclass's attributes,
    `__instancecheck__` among them, are the program's code)."""
    out: set[str] = set()
    for c in _MRO.__get__(cls):
        module, qualname = _MODULE.__get__(c), _QUALNAME.__get__(c)
        if isinstance(module, str) and isinstance(qualname, str):
            out.add(f"{module}.{qualname}")
    return out


@dataclass(frozen=True)
class Typed:
    """One expression mypy typed: what it is (`kind`, `detail`: its operator, name or constant), where it starts and ends, its type."""
    kind: str
    detail: str
    line: int
    column: int
    end_line: int
    end_column: int
    type: str


# ---- matching mypy's tree to the ast (the oracle's types, pipeline/oracle.py) ----

_BINOPS = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.MatMult: "@", ast.Div: "/", ast.FloorDiv: "//", ast.Mod: "%", ast.Pow: "**",
           ast.LShift: "<<", ast.RShift: ">>", ast.BitOr: "|", ast.BitXor: "^", ast.BitAnd: "&"}
_UNARY = {ast.USub: "-", ast.UAdd: "+", ast.Invert: "~", ast.Not: "not"}
_PLAIN = {ast.Call: "CallExpr", ast.Compare: "ComparisonExpr", ast.Subscript: "IndexExpr", ast.Tuple: "TupleExpr", ast.List: "ListExpr",
          ast.Set: "SetExpr", ast.Dict: "DictExpr", ast.ListComp: "ListComprehension", ast.SetComp: "SetComprehension",
          ast.DictComp: "DictionaryComprehension", ast.GeneratorExp: "GeneratorExpr", ast.Lambda: "LambdaExpr", ast.IfExp: "ConditionalExpr",
          ast.Starred: "StarExpr", ast.NamedExpr: "AssignmentExpr", ast.Await: "AwaitExpr", ast.Yield: "YieldExpr",
          ast.YieldFrom: "YieldFromExpr", ast.Slice: "SliceExpr"}


def ast_key(node: ast.expr) -> tuple[str, str] | None:
    """The kind and detail mypy's node for this ast node has, or None for one mypy makes no node of its own for."""
    if isinstance(node, ast.Name):
        return "NameExpr", node.id
    if isinstance(node, ast.Attribute):
        return "MemberExpr", node.attr
    if isinstance(node, ast.BinOp):
        return "OpExpr", _BINOPS[type(node.op)]
    if isinstance(node, ast.BoolOp):
        return "OpExpr", "and" if isinstance(node.op, ast.And) else "or"
    if isinstance(node, ast.UnaryOp):
        return "UnaryExpr", _UNARY[type(node.op)]
    if isinstance(node, ast.Constant):
        v = node.value
        if v is None or isinstance(v, bool):
            return "NameExpr", repr(v)
        if v is Ellipsis:
            return "EllipsisExpr", ""
        kind = {int: "IntExpr", float: "FloatExpr", complex: "ComplexExpr", str: "StrExpr", bytes: "BytesExpr"}.get(type(v))
        return (kind, "") if kind is not None else None
    kind = _PLAIN.get(type(node))
    return (kind, "") if kind is not None else None


def mypy_start(node: ast.expr) -> tuple[int, int]:
    """Where mypy's node for an ast expression starts: the ast's start, except for a binary operator, which mypy starts at its
    left operand's own start, inside the parentheses the ast's start includes (`(y + 1) * z` starts at `y`; measured on mypy 2.4.1;
    and/or, comparisons, conditionals, calls, attributes and subscripts start as the ast's)."""
    while isinstance(node, ast.BinOp):
        node = node.left
    return node.lineno, node.col_offset


def attach(tree: ast.AST, typed: Iterable[Typed]) -> int:
    """Gives each ast expression mypy typed its type (the `bella_type` attribute), matched by kind, detail and start, nodes that
    share all three in the order of their ends; a group whose two sides differ in size is left untyped. The number attached."""
    theirs: dict[tuple[str, str, int, int], list[Typed]] = defaultdict(list)
    for t in typed:
        theirs[(t.kind, t.detail, t.line, t.column)].append(t)
    ours: dict[tuple[str, str, int, int], list[ast.expr]] = defaultdict(list)
    for node in ast.walk(tree):
        if isinstance(node, ast.expr) and hasattr(node, "lineno"):
            made = ast_key(node)
            if made is not None:
                ours[(*made, *mypy_start(node))].append(node)
    attached = 0
    for key, nodes in ours.items():
        mine = theirs.get(key, [])
        if len(mine) != len(nodes):
            continue
        nodes.sort(key=lambda n: (n.end_lineno or 0, n.end_col_offset or 0))
        mine.sort(key=lambda t: (t.end_line, t.end_column))
        for node, t in zip(nodes, mine, strict=True):
            if t.type != OBJECT:
                setattr(node, ATTRIBUTE, t.type)
                attached += 1
    return attached
