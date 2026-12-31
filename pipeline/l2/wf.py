"""wf2: well-formedness of L2 (docs/l2.md section 4).

Two modes. Before the `lifetimes` pass (`lifetimes=False`), L2 has no releases yet, and the check
is that every temporary is assigned on every path before it is used. After it, the check is the
release discipline: a temporary is live from its `Let` until exactly one `Release` or consumer
(`Store`, `Return`, `Raise`, an `If` test, an `Unpack` source) on every path; it is never used
or assigned while dead or live respectively; the paths that meet (after an `If`, at a loop's
`Continue` and the end of its body, at a `Try`'s end) agree on what is live; a `Loop` releases
what it `holds` when it is left; and what is live when a `Return` or `Raise` leaves the code is
only what the enclosing loops hold. Exceptions need nothing written: the live temporaries die
newest first, by the semantics.

Both modes check the names: a `local`, `cell` or `free` reference is in its code object's slot
table, `name` is used only in a module or class body, `CellOf` takes a cell or free variable, a
closure matches the nested code's free variables, `Break` and `Continue` are inside a loop, and
every type is "object" (phase 1).

And the views (`Load.view`, the pass `views`): a load marked as taking no reference is a fast local's, its temporary is
used only where an operation reads its operand, and the load, the uses and the release stand in one statement list with
no statement between them that could store the local, branch or leave (`_Checker.views`). A bound mark has a separate
proof, backwards from the load to the stores or parameters that supply it (`_Checker.bound`).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from pipeline.host import __builtins__ as __builtins__, is_dataclass
from pipeline.l2 import grammar as G
from pipeline.l2.resolve import moved_on_use
from pipeline.typevocab import parse, subtype, well_formed
from pipeline.typevocab import admits as type_admits


class WellFormednessError(Exception):
    pass


def _operands(o: G.Op) -> list[G.Atom]:
    out: list[G.Atom] = []
    for name in o.__dataclass_fields__:
        v = getattr(o, name)
        if isinstance(v, (G.Temp, G.Const)):
            out.append(v)
        elif isinstance(v, tuple):
            for x in v:
                if isinstance(x, (G.Temp, G.Const)):
                    out.append(x)
                elif isinstance(x, tuple) and len(x) == 2 and isinstance(x[1], (G.Temp, G.Const)):
                    out.append(x[1])
    return out


def _transfers(call: G.Call | G.CallEx) -> list[G.Temp]:
    """One distinct position and one owner per bit of rt::Handed. The callable travels separately."""
    if isinstance(call, G.Call):
        given: list[G.Atom | None] = [*call.args, *(v for _, v in call.kw)]
    else:
        given = [call.args, call.kwargs]
    if type(call.moved) is not tuple or any(type(i) is not int for i in call.moved):
        raise WellFormednessError("call: malformed moved positions")
    if len(set(call.moved)) != len(call.moved):
        raise WellFormednessError("call: repeated moved position")
    numbers = [g.n for g in (call.func, *given) if isinstance(g, G.Temp)]
    owners = []
    for i in call.moved:
        if i == -1 and isinstance(call, G.Call):
            moved: G.Atom | None = call.func
        else:
            moved = given[i] if 0 <= i < min(64, len(given)) else None
        if not isinstance(moved, G.Temp) or numbers.count(moved.n) != 1:
            raise WellFormednessError(f"call: place {i} is moved but is no temporary given once within the mask")
        owners.append(moved)
    return owners


@dataclass
class _Loop:
    holds: frozenset[int]
    entry: frozenset[int]
    breaks: list[set[int] | None] = field(default_factory=list)
    continues: list[set[int]] = field(default_factory=list)
    ends: list[set[int]] = field(default_factory=list)


@dataclass
class _Final:
    """A `try` with a `finally` being checked: the live sets of the paths that leave it early."""
    loop_depth: int
    exits: list[set[int]] = field(default_factory=list)


# The places of an operation that may hold a view (`Load.view`): an operand the operation reads and takes nothing from. Its
# own table, not the pass's (pipeline/l2/views.py): a view anywhere else is refused.
_VIEW_PLACES: dict[type, tuple[str, ...]] = {
    G.Binary: ("a", "b"), G.InPlace: ("a", "b"), G.Unary: ("a",), G.Not: ("a",), G.Truth: ("a",), G.Compare: ("a", "b"),
    G.Copy: ("a",), G.GetAttr: ("obj",), G.SetAttr: ("obj", "value"), G.DelAttr: ("obj",), G.GetItem: ("obj", "key"),
    G.SetItem: ("obj", "key", "value"), G.DelItem: ("obj", "key"),
}
_NO_VIEW_SPANS = (G.CallInlined, G.Runtime, G.Locals, G.Yield, G.YieldFrom, G.Await)


def _statement_lists(body: tuple[G.Stmt, ...]) -> list[tuple[G.Stmt, ...]]:
    """Every statement list of a code object as it is written, the code objects inside left out: the view check goes by
    list, where the release discipline goes by path (a `try`'s body and its `else` are one path and two lists)."""
    found = [body]
    for s in body:
        match s:
            case G.If(_, inner, orelse) | G.IfEnd(_, inner, orelse):
                found += _statement_lists(inner) + _statement_lists(orelse)
            case G.Loop(inner, _, orelse):
                found += _statement_lists(inner) + _statement_lists(orelse)
            case G.Try(inner, handlers, orelse, finalbody):
                found += _statement_lists(inner) + _statement_lists(orelse) + _statement_lists(finalbody)
                for handler in handlers:
                    found += _statement_lists(handler.match) + _statement_lists(handler.body)
    return found


def _mentions(node: object, counts: dict[int, int]) -> None:
    """How often each temporary stands in statements as they are written, the code objects inside left out. By text, not
    by path: the release discipline walks the paths, and a place no path reaches (a loop's `else` where nothing ends the
    loop) is none of its concern, while a view's temporary may stand nowhere but in its span (review A77)."""
    if isinstance(node, G.Temp):
        if type(node.n) is not int or node.n <= 0:
            raise WellFormednessError(f"invalid temporary number {node.n!r}")
        counts[node.n] = counts.get(node.n, 0) + 1
    elif isinstance(node, tuple):
        for x in node:
            _mentions(x, counts)
    elif is_dataclass(node) and not isinstance(node, (type, G.Code, G.Const)):
        for name in node.__dataclass_fields__:
            _mentions(getattr(node, name), counts)


@dataclass(frozen=True)
class _Need:
    """Backward proof of Load.bound. These names must have a binding on entry to the block.
    A demand that crossed a deletion can no longer be met, even by a store before that deletion."""
    names: frozenset[str] = frozenset()
    deleted: frozenset[str] = frozenset()

    def __or__(self, other: _Need) -> _Need:
        if not other.names and not other.deleted:
            return self
        return _Need(self.names | other.names, self.deleted | other.deleted)

    def store(self, name: str) -> _Need:
        return _Need(self.names - {name}, self.deleted)

    def delete(self, name: str) -> _Need:
        return _Need(self.names - {name}, self.deleted | (self.names & {name}))

    def unwind(self, body: tuple[G.Stmt, ...], hidden: frozenset[str]) -> _Need:
        """A handler cannot inherit a hidden binding across the region that clears it."""
        wanted = self.names & hidden
        if not wanted:
            return self
        lost = frozenset(s.ref.id for block in _statement_lists(body) for s in block
                         if isinstance(s, G.Store) and s.ref.id in wanted)
        return _Need(self.names - lost, self.deleted | lost)


type _Destinations = dict[type[G.Stmt], _Need]


def _may_delete(body: tuple[G.Stmt, ...], names: frozenset[str], hidden: frozenset[str]) -> bool:
    for block in _statement_lists(body):
        for s in block:
            if isinstance(s, (G.Let, G.Do)) and isinstance(s.op, G.Load):
                if s.op.ref.id in names and moved_on_use(s.op.ref.id, hidden):
                    return True
            if isinstance(s, G.Store) and s.ref.id in hidden and s.ref.id in names:
                return True  # explicit clear or unwinding a nested region
            if isinstance(s, G.Delete) and s.ref.id in names:
                return True
            if isinstance(s, G.Try) and any(h.name and h.name.id in names for h in s.handlers):
                return True
    return False


def _needed(body: tuple[G.Stmt, ...], after: _Need, exits: _Destinations, hidden: frozenset[str]) -> _Need:
    """Follow each marked read to a store or the parameters. A transfer takes its destination's
    demands alone. An exception can leave before or after any statement, including a deletion."""
    error = exits[G.Raise]
    need = after | error
    for s in reversed(body):
        match s:
            case G.Let(_, G.Load(r, bound=marked)) | G.Do(G.Load(r, bound=marked)):
                if r.kind == "local" and moved_on_use(r.id, hidden):
                    need = need.delete(r.id)  # a later demand cannot cross even an unmarked move
                if marked:
                    need |= _Need(frozenset({r.id}))
            case G.Store(r, G.Const(None)) if r.kind == "local" and r.id in hidden:
                need = need.delete(r.id)
            case G.Store(r) if r.kind == "local":
                need = need.store(r.id)
            case G.Delete(r) if r.kind == "local":
                need = need.delete(r.id)
            case G.Break() | G.EndLoop() | G.Continue() | G.Return() | G.Raise():
                need = exits.get(type(s), _Need())
            case G.If() | G.IfEnd():
                need = _needed(s.body, need, exits, hidden) | _needed(s.orelse, need, exits, hidden)
            case G.Loop():
                targets = {**exits, G.Break: need, G.EndLoop: _needed(s.orelse, need, exits, hidden)}
                # First find what this turn needs. Sending those same demands around a
                # backedge can only discover a deletion. A store discharges a demand,
                # and a demand that reaches the head unchanged was already there.
                targets[G.Continue] = _Need()
                need = _needed(s.body, _Need(), targets, hidden)
                if need.names and _may_delete(s.body, need.names, hidden):
                    targets[G.Continue] = need
                    need = _needed(s.body, need, targets, hidden)
            case G.Try():
                # Trace each continuation through its own copy of the finally. A requirement
                # (even a failed one) goes back only along paths taking that continuation.
                outer = exits
                if s.finalbody:
                    copies = {n: _needed(s.finalbody, n, exits, hidden) for n in {need, *exits.values()}}
                    need = copies[need]
                    outer = {dest: copies[n] for dest, n in exits.items()}
                    # A generator's exceptional finally row clears the entire protected
                    # region, including the handlers and else. Normal exits keep their slots.
                    protected = s.body + s.orelse + tuple(st for h in s.handlers for st in (*h.match, *h.body))
                    outer[G.Raise] = outer[G.Raise].unwind(protected, hidden)
                success = _needed(s.orelse, need, outer, hidden)
                unmatched = outer[G.Raise]
                for h in reversed(s.handlers):
                    if h.name and h.name.kind == "local":
                        name = h.name.id
                        cleanup = {dest: n.delete(name) for dest, n in outer.items()}
                        caught = _needed(h.body, need.delete(name), cleanup, hidden).store(name)
                    else:
                        caught = _needed(h.body, need, outer, hidden)
                    unmatched = _needed(h.match, caught | unmatched, outer, hidden)
                unmatched = unmatched.unwind(s.body, hidden)
                need = _needed(s.body, success, {**outer, G.Raise: unmatched}, hidden)
        need |= error
    return need


class _Checker:
    def __init__(self, lifetimes: bool) -> None:
        self.lifetimes = lifetimes
        self.errors: list[str] = []
        self.finals: list[_Final] = []
        self.types: list[dict[int, str]] = []   # each code object's temporaries' types, as their Lets give them (C1)

    def leave(self, live: set[int], loop_depth: int | None) -> None:
        """A path leaves the enclosing `try` statements whose `finally` it runs: every one for a
        return or a raise (loop_depth None), those inside the loop it leaves for a break,
        continue or loop end."""
        for f in self.finals:
            if loop_depth is None or f.loop_depth == loop_depth:
                f.exits.append(set(live))

    def fail(self, code: G.Code, msg: str) -> None:
        self.errors.append(f"{code.qualname}: {msg}")

    # ---- names -------------------------------------------------------------------------------

    def ref(self, code: G.Code, r: G.NameRef) -> None:
        if r.kind not in G.NAME_KINDS:
            self.fail(code, f"unknown name kind {r.kind!r} for {r.id!r}")
        elif r.kind == "local" and r.id not in code.varnames:
            self.fail(code, f"local {r.id!r} is not in varnames")
        elif r.kind == "cell" and r.id not in code.cellvars:
            self.fail(code, f"cell {r.id!r} is not in cellvars")
        elif r.kind == "free" and r.id not in code.freevars:
            self.fail(code, f"free {r.id!r} is not in freevars")
        elif r.kind == "name" and code.kind not in ("module", "classbody") and r.mapping != "module":
            self.fail(code, f"name {r.id!r} (LOAD_NAME) outside a module or class body")
        elif r.kind == "classdict" and (r.then not in ("global", "free") or r.mapping not in ("locals", "__classdict__")):
            self.fail(code, f"classdict {r.id!r} needs then= global|free and mapping= locals|__classdict__")
        if not well_formed(r.type):
            self.fail(code, f"{r.id!r} has type {r.type!r}, which is no type of the vocabulary (pipeline/typevocab.py)")

    # ---- temporaries -------------------------------------------------------------------------

    def use(self, code: G.Code, live: set[int], a: G.Atom | None) -> None:
        if isinstance(a, G.Temp):
            if a.type != G.OBJECT and self.types and self.types[-1].get(a.n, a.type) != a.type:
                self.fail(code, f"t{a.n} has type {a.type!r} here and {self.types[-1][a.n]!r} where it is assigned")
            if a.n not in live:
                self.fail(code, f"t{a.n} used where it is not live")

    def consume(self, code: G.Code, live: set[int], a: G.Atom | None) -> None:
        self.use(code, live, a)
        if self.lifetimes and isinstance(a, G.Temp):
            live.discard(a.n)

    def define(self, code: G.Code, live: set[int], t: G.Temp) -> None:
        if self.lifetimes and t.n in live:
            self.fail(code, f"t{t.n} assigned while it is still live")
        live.add(t.n)
        if not well_formed(t.type):
            self.fail(code, f"t{t.n} has type {t.type!r}, which is no type of the vocabulary (pipeline/typevocab.py)")
        elif self.types:
            known = self.types[-1].setdefault(t.n, t.type)
            if known != t.type:
                self.fail(code, f"t{t.n} is assigned as {t.type!r} and as {known!r}")

    # ---- types (phase 2's C1) ----------------------------------------------------------------

    def result_type(self, code: G.Code, t: G.Temp, o: G.Op) -> None:
        """A temporary's type agrees with what its operation is known to give: a class some operations always make, a name's
        type at the load the temporary holds."""
        if t.type == G.OBJECT:
            return
        made = {G.Not: "bool", G.Truth: "bool", G.BuildList: "list", G.BuildTuple: "tuple", G.ListToTuple: "tuple",
                G.BuildMap: "dict", G.MakeFunction: "function", G.CallInlined: None}.get(type(o))
        if isinstance(o, G.Compare) and o.op in ("is", "is-not", "in", "not-in"):
            made = "bool"
        elif isinstance(o, G.BuildSet):
            made = "set"                         # folded too: an empty set updated from the frozenset constant
        head = parse(t.type)[0]
        if made is not None and not (head == made or (made == "bool" and head in ("int", "float"))):
            self.fail(code, f"t{t.n} has type {t.type!r}, but {type(o).__name__} makes a {made}")
        elif isinstance(o, G.BuildTuple) and head == "tuple":
            args = parse(t.type)[1]
            fixed = () if args == ("()",) else None if len(args) == 2 and args[1] == "..." else args
            if fixed is not None and len(fixed) != len(o.items):
                self.fail(code, f"t{t.n} has type {t.type!r}, but the tuple made has {len(o.items)} items")
        elif isinstance(o, G.Load) and o.ref.type not in (G.OBJECT, t.type) and not subtype(o.ref.type, t.type):
            # a name narrowed below the temporary's type (an arm of `w if c else Node()` where `w` is a Sub) is within it
            self.fail(code, f"t{t.n} has type {t.type!r}, but it loads {o.ref.id!r} of type {o.ref.type!r}")

    def stored_type(self, code: G.Code, r: G.NameRef, v: G.Atom) -> None:
        """A value stored to a name with a type is within it."""
        if r.type == G.OBJECT:
            return
        if isinstance(v, G.Const) and not type_admits(r.type, v.value):
            self.fail(code, f"{r.id!r} has type {r.type!r}, but is given the constant {v.value!r}")
        elif isinstance(v, G.Temp) and v.type != G.OBJECT and not subtype(v.type, r.type):
            self.fail(code, f"{r.id!r} has type {r.type!r}, but is given t{v.n} of type {v.type!r}")

    def transfers(self, code: G.Code, call: G.Call | G.CallEx) -> list[G.Temp]:
        if type(call.moved) is tuple and not call.moved:
            return []
        try:
            return _transfers(call)
        except WellFormednessError as exc:
            self.fail(code, str(exc))
            return []

    def op(self, code: G.Code, live: set[int], o: G.Op) -> None:
        if isinstance(o, G.Await) and o.mode not in ("await", "enter", "exit", "anext"):
            self.fail(code, "unknown await mode")
        if isinstance(o, G.Await) and code.kind not in ("coroutine", "async generator"):
            self.fail(code, "await outside a coroutine")
        if isinstance(o, G.Yield) and code.kind == "coroutine":
            self.fail(code, "yield inside coroutine")
        if isinstance(o, G.YieldFrom) and code.kind in ("coroutine", "async generator"):
            self.fail(code, "yield from inside async function")
        if isinstance(o, (G.Load, G.CellOf)):
            self.ref(code, o.ref)
            if isinstance(o, G.CellOf) and o.ref.kind not in ("cell", "free"):
                self.fail(code, f"cell_of {o.ref.id!r}: a {o.ref.kind} variable has no cell")
        for a in _operands(o):
            self.use(code, live, a)
        if isinstance(o, G.Yield) and self.lifetimes and isinstance(o.value, G.Temp):
            live.discard(o.value.n)        # YIELD_VALUE hands the value to the caller at the suspension
        if isinstance(o, (G.Call, G.CallEx)):
            owners = self.transfers(code, o)
            if self.lifetimes:
                for owner in owners:
                    live.discard(owner.n)
        if isinstance(o, G.MakeFunction):
            if len(o.closure) != len(o.code.freevars):
                self.fail(code, f"make_function {o.code.qualname}: {len(o.closure)} cells for freevars {list(o.code.freevars)}")
            self.code(o.code)
        if isinstance(o, G.CallInlined):
            if len(o.closure) != len(o.code.freevars):
                self.fail(code, f"call_inlined {o.code.qualname}: {len(o.closure)} cells for freevars {list(o.code.freevars)}")
            if not dict(o.code.meta).get("inlined", False) or len(o.code.params) != 1 or o.code.kind != "function":
                self.fail(code, f"call_inlined {o.code.qualname}: not an inlined comprehension's code of one parameter")
            if not isinstance(o.it, G.Temp) or any(isinstance(c, G.Temp) and c.n == o.it.n for c in o.closure):
                self.fail(code, "call_inlined: the iterator is no temporary of its own")
            elif self.lifetimes:
                live.discard(o.it.n)       # the comprehension takes it over, as its parameter
            self.code(o.code)

    # ---- definite assignment ------------------------------------------------------------------

    def bound(self, code: G.Code) -> None:
        """Check eligibility in the text, then derive the binding obligations backwards."""
        names = dict(code.meta).get("hidden")
        hidden = names if isinstance(names, frozenset) else frozenset()
        marked = False
        for body in _statement_lists(code.body):
            for s in body:
                if isinstance(s, (G.Let, G.Do)) and isinstance(s.op, G.Load) and s.op.bound:
                    marked = True
                    r = s.op.ref
                    synthetic = code.kind in ("module", "classbody") and r.id in hidden
                    if ((code.kind not in ("function", "lambda", "generator") and not synthetic)
                            or r.kind != "local" or r.id not in code.varnames
                            or r.id in code.cellvars or r.id in code.freevars):
                        self.fail(code, f"bound mark on {r.id!r}: not a fast local of the program")
                if isinstance(s, G.Loop) and s.orelse and not G.leaves_by(s.body, G.EndLoop):
                    # No path visits this list in either the release check or the backward proof.
                    for block in _statement_lists(s.orelse):
                        for st in block:
                            if isinstance(st, (G.Let, G.Do)):
                                if isinstance(st.op, G.Load) and st.op.bound:
                                    self.fail(code, f"bound mark on {st.op.ref.id!r} in unreachable loop else")
                                elif isinstance(st.op, (G.Call, G.CallEx)):
                                    self.transfers(code, st.op)
                                elif isinstance(st.op, (G.MakeFunction, G.CallInlined)):
                                    self.code(st.op.code)
        if marked:
            need = _needed(code.body, _Need(), {G.Raise: _Need(), G.Return: _Need()}, hidden)
            for name in sorted(need.deleted | (need.names - {p.name for p in code.params})):
                self.fail(code, f"bound mark on {name!r}: a read can follow a deletion or miss its assignment")

    # ---- views (the pass `views`; review A76) ---------------------------------------------------

    def views(self, code: G.Code, written: dict[int, int] | None = None) -> None:
        """Each load marked a view keeps the four rules: a fast local of a function's own (by the slot tables, not by the
        reference's kind alone: a captured parameter is in `varnames` and in `cellvars`, and its value is in the cell); the
        load, each use and the one release in one statement list, with only plain statements between; each use an operand
        that is read and nothing taken from; and no other assignment of the temporary, which stands nowhere in the code
        but in that span, a place no path reaches included."""
        every = _statement_lists(code.body)
        assigned: dict[int, int] = {}
        for body in every:
            for s in body:
                if isinstance(s, G.Let):
                    assigned[s.t.n] = assigned.get(s.t.n, 0) + 1
                elif isinstance(s, G.Unpack):
                    for target in s.targets:
                        assigned[target.n] = assigned.get(target.n, 0) + 1
        hidden = dict(code.meta).get("hidden", frozenset())
        for body in every:
            for i, s in enumerate(body):
                if isinstance(s, G.Do) and isinstance(s.op, G.Load) and s.op.view:
                    self.fail(code, f"view of {s.op.ref.id!r}: a load with no temporary is no view")
                if not (isinstance(s, G.Let) and isinstance(s.op, G.Load) and s.op.view):
                    continue
                r, n = s.op.ref, s.t.n
                what = f"view t{n} of {r.id!r}"
                if code.kind not in ("function", "lambda"):
                    self.fail(code, f"{what}: no view in the code of a {code.kind}")
                if r.kind != "local" or r.id not in code.varnames or r.id in code.cellvars or r.id in code.freevars:
                    self.fail(code, f"{what}: not a fast local (a {r.kind} reference; in varnames {r.id in code.varnames}, "
                                    f"cellvars {r.id in code.cellvars}, freevars {r.id in code.freevars})")
                if isinstance(hidden, frozenset) and r.id in hidden:
                    self.fail(code, f"{what}: one of the frontend's own names")
                if assigned.get(n, 0) != 1:
                    self.fail(code, f"{what}: the temporary is assigned {assigned.get(n, 0)} times")
                end = self.view_span(code, what, body, i, n)
                if end is not None:
                    if written is None:
                        written = {}
                        _mentions(code.body, written)
                    inside: dict[int, int] = {}
                    _mentions(body[i:end + 1], inside)
                    if written.get(n, 0) != inside.get(n, 0):
                        self.fail(code, f"{what}: the temporary also stands outside the span of its load "
                                        f"({written.get(n, 0) - inside.get(n, 0)} places)")

    def view_span(self, code: G.Code, what: str, body: tuple[G.Stmt, ...], i: int, n: int) -> int | None:
        """The place of the view's release in the list of its load, or None where the span breaks a rule."""
        for at, later in enumerate(body[i + 1:], i + 1):
            match later:
                case G.Release(t, held) if t.n == n:
                    if held:
                        self.fail(code, f"{what}: its release says a container holds it")
                        return None
                    return at
                case G.Release() | G.Line():
                    pass
                case G.Let(_, o) | G.Do(o):
                    if isinstance(o, _NO_VIEW_SPANS):
                        self.fail(code, f"{what}: its span holds a {type(o).__name__}")
                        return None
                    places = _VIEW_PLACES.get(type(o), ())
                    if isinstance(o, G.GetAttr) and o.method:
                        places = ()
                    read = [getattr(o, place) for place in places]
                    taken = sum(1 for a in _operands(o) if isinstance(a, G.Temp) and a.n == n)
                    if taken != sum(1 for a in read if isinstance(a, G.Temp) and a.n == n):
                        self.fail(code, f"{what}: used by {type(o).__name__} in a place that may keep or take it")
                        return None
                case _:
                    self.fail(code, f"{what}: its span holds a {type(later).__name__}")
                    return None
        self.fail(code, f"{what}: no release in the statement list of its load")
        return None

    # ---- statements --------------------------------------------------------------------------

    def block(self, code: G.Code, body: tuple[G.Stmt, ...], live: set[int], loops: list[_Loop]) -> set[int] | None:
        """The live set after the block, or None when the block does not fall through."""
        state: set[int] | None = set(live)
        before: G.Stmt | None = None       # the last statement that is no release
        store_order: list[int] = []
        for s in body:
            if state is None:
                self.fail(code, f"unreachable statement {type(s).__name__}")
                return None
            if not isinstance(s, G.Release):
                before = s
                if self.lifetimes and isinstance(s, G.Do) and isinstance(s.op, (G.SetAttr, G.SetItem)):
                    # STORE_ATTR and STORE_SUBSCR pop the owner (and key above it) before
                    # the stored value. The exception edge pops by decreasing number.
                    op = s.op
                    stack = [op.value, op.obj]
                    if isinstance(op, G.SetItem):
                        stack.append(op.key)
                    store_order = [a.n for a in stack if isinstance(a, G.Temp)]
                    if store_order != sorted(store_order):
                        self.fail(code, "store unwind: value must be below owner and key")
                elif store_order:
                    store_order = []
            else:
                if store_order and store_order.pop() != s.t.n:
                    self.fail(code, "store release: expected key, owner, then value")
                if s.held:
                    self.held(code, s.t, before, state)
            state = self.stmt(code, s, state, loops)
        return state

    def held(self, code: G.Code, t: G.Temp, before: G.Stmt | None, live: set[int]) -> None:
        """A release that says a container holds the object: the operation right before put it there, in a list, a tuple or a
        dict under a key of its own, and the container's own temporary is another and still live. A wrong one would hide a
        cycle from the collector, which nothing else here would show."""
        container: G.Atom | None = None
        items: tuple[G.Atom, ...] = ()
        match before:
            case G.Let(made, G.BuildList(given) | G.BuildTuple(given)):
                container, items = made, given
            case G.Let(made, G.BuildMap(keys, given)):
                texts = {k.value for k in keys if isinstance(k, G.Const) and type(k.value) is str}
                if len(texts) == len(keys):
                    container, items = made, given
            case G.Do(G.ListAppend(target, value)):
                container, items = target, (value,)
        if not any(isinstance(i, G.Temp) and i.n == t.n for i in items):
            self.fail(code, f"release t{t.n}: held by no container of the operation before it")
        elif not isinstance(container, G.Temp) or container.n == t.n or container.n not in live:
            self.fail(code, f"release t{t.n}: the container that holds it is held by no live temporary of its own")

    def merge(self, code: G.Code, what: str, states: list[set[int] | None]) -> set[int] | None:
        reached = [s for s in states if s is not None]
        if not reached:
            return None
        if not self.lifetimes:
            out = set(reached[0])
            for s in reached[1:]:
                out &= s
            return out
        first = reached[0]
        for s in reached[1:]:
            if s != first:
                self.fail(code, f"{what}: paths meet with different live temporaries "
                                f"({sorted(first)} against {sorted(s)})")
        return set(first)

    def leaving(self, code: G.Code, live: set[int], loops: list[_Loop], what: str) -> None:
        if not self.lifetimes:
            return
        held: set[int] = set()
        for lp in loops:
            held |= lp.holds
        if live - held:
            self.fail(code, f"{what} leaves t{', t'.join(map(str, sorted(live - held)))} unreleased")

    def stmt(self, code: G.Code, s: G.Stmt, live: set[int], loops: list[_Loop]) -> set[int] | None:
        match s:
            case G.Let(t, o):
                self.op(code, live, o)
                self.define(code, live, t)
                self.result_type(code, t, o)
                return live
            case G.Do(o):
                self.op(code, live, o)
                return live
            case G.Unpack(targets, value):
                self.consume(code, live, value)
                for t in reversed(targets):      # the first target's value is the uppermost (UNPACK_SEQUENCE): the newest
                    self.define(code, live, t)
                return live
            case G.Store(r, v):
                self.ref(code, r)
                self.stored_type(code, r, v)
                self.consume(code, live, v)
                return live
            case G.Delete(r):
                self.ref(code, r)
                return live
            case G.Release(t):
                self.use(code, live, t)
                live.discard(t.n)
                if not self.lifetimes:
                    live.add(t.n)          # before the lifetimes pass a release is only a use
                return live
            case G.If(t, body, orelse):
                self.consume(code, live, t)
                return self.merge(code, "if", [self.block(code, body, live, loops), self.block(code, orelse, live, loops)])
            case G.IfEnd(t, body, orelse):
                self.use(code, live, t)
                ended = set(live)
                if self.lifetimes:
                    ended.discard(t.n)     # the end marker: nothing to release
                return self.merge(code, "if is_end", [self.block(code, body, ended, loops), self.block(code, orelse, live, loops)])
            case G.Loop(body, holds, orelse):
                for held in holds:
                    self.use(code, live, held)
                lp = _Loop(frozenset(x.n for x in holds), frozenset(live))
                end = self.block(code, body, set(live), [*loops, lp])
                if self.lifetimes:
                    for st in [*lp.continues, *([end] if end is not None else [])]:
                        if st != set(lp.entry):
                            self.fail(code, f"loop: an iteration ends with {sorted(st)} live, it began with {sorted(lp.entry)}")
                exits: list[set[int] | None] = []
                loop_end = self.merge(code, "loop end", list(lp.ends))
                if loop_end is not None:
                    if self.lifetimes:
                        loop_end -= lp.holds
                    else:
                        loop_end |= lp.entry
                    exits.append(self.block(code, orelse, loop_end, loops))
                for b in lp.breaks:
                    if b is not None:
                        exits.append((b - lp.holds) if self.lifetimes else (b | lp.entry))
                return self.merge(code, "after loop", exits)
            case G.Break():
                if not loops:
                    self.fail(code, "break outside a loop")
                    return None
                loops[-1].breaks.append(set(live))
                self.leave(live, len(loops))
                return None
            case G.EndLoop():
                if not loops:
                    self.fail(code, "end of loop outside a loop")
                    return None
                loops[-1].ends.append(set(live))
                self.leave(live, len(loops))
                return None
            case G.Continue():
                if not loops:
                    self.fail(code, "continue outside a loop")
                    return None
                loops[-1].continues.append(set(live))
                self.leave(live, len(loops))
                return None
            case G.Return(v):
                if code.kind == "async generator" and not (isinstance(v, G.Const) and v.value is None):
                    self.fail(code, "valued return in async generator")
                self.consume(code, live, v)
                self.leaving(code, live, loops, "return")
                self.leave(live, None)
                return None
            case G.Raise(exc, cause, _):
                self.consume(code, live, exc)
                self.consume(code, live, cause)
                self.leaving(code, live, loops, "raise")
                self.leave(live, None)
                return None
            case G.Try(body, handlers, orelse, finalbody):
                entry = set(live)
                final = _Final(len(loops))
                if finalbody:
                    self.finals.append(final)
                # the body and its `else` are one path and two regions, each of which an emitter gives its own temporaries:
                # none lives from the body's end into the `else` (review A80; the lowering makes none, and the two were
                # walked here as one list, which passed one)
                tried = self.block(code, body, entry, loops)
                if tried is None:
                    if orelse:
                        self.fail(code, f"unreachable statement {type(orelse[0]).__name__}")
                    ends: list[set[int] | None] = [None]
                else:
                    if self.lifetimes and tried != entry:
                        self.fail(code, f"try: its body ends with {sorted(tried)} live, it began with {sorted(entry)}")
                    ends = [self.block(code, orelse, tried, loops)]
                for handler in handlers:
                    matched = self.block(code, handler.match, entry, loops)
                    if matched is None:
                        continue
                    if handler.type is not None:
                        self.consume(code, matched, handler.type)
                    if handler.name is not None:
                        self.ref(code, handler.name)
                    ends.append(self.block(code, handler.body, matched, loops))
                if self.lifetimes:
                    for path_end in ends:
                        if path_end is not None and path_end != entry:
                            self.fail(code, f"try: a path ends with {sorted(path_end)} live, it began with {sorted(entry)}")
                after = self.merge(code, "after try", ends)
                if finalbody:
                    self.finals.pop()
                    # the finally block runs on every path: normal, exceptional (the temporaries made
                    # in the try die first) and early ones (what a return consumed is gone), so it
                    # may use only what all of them hold (review 2026-11-02, A8-11)
                    start = set(entry)
                    for ex in final.exits:
                        start &= ex
                    fin = self.block(code, finalbody, start, loops)
                    if self.lifetimes and fin is not None and fin != start:
                        self.fail(code, f"finally: ends with {sorted(fin)} live, began with {sorted(start)}")
                    if fin is None:
                        return None
                return after
            case G.Line():
                return live
        self.fail(code, f"unknown statement {s!r}")
        return live

    def _check_tree(self, code: G.Code) -> dict[int, int]:
        """Plans key statements and operations by identity. Count written sites, including unreachable
        blocks, once each, independently of how often the control-flow checks visit them."""
        seen: set[int] = set()
        # Check the tuples as written, even in a loop else that flow never reaches.
        written: dict[int, int] = {}
        _mentions(code.body, written)
        for block in _statement_lists(code.body):
            # The argument expressions may have branches and method calls of their
            # own. Both ends of this pair stand in the same list. Only the load
            # and the matching call may mention the callable, anywhere in the code.
            methods: dict[int, G.Temp] = {}
            for s in block:
                if id(s) in seen:
                    self.fail(code, f"shared statement {type(s).__name__}")
                seen.add(id(s))
                if isinstance(s, (G.Let, G.Do)):
                    if id(s.op) in seen:
                        self.fail(code, f"shared operation {type(s.op).__name__}")
                    seen.add(id(s.op))
                if isinstance(s, (G.Let, G.Do)) and isinstance(s.op, (G.GetAttr, G.Call)):
                    op = s.op
                    method: object = op.method
                    if type(method) is not bool:
                        self.fail(code, "invalid method mark")
                    elif op.method and isinstance(op, G.GetAttr):
                        if not isinstance(s, G.Let) or not isinstance(op.obj, G.Temp) or written[s.t.n] != 2:
                            self.fail(code, "method load needs a receiver and a callable of its own")
                        else:
                            methods[s.t.n] = op.obj
                    elif op.method and isinstance(op, G.Call):
                        if (not isinstance(op.func, G.Temp) or not op.args
                                or not isinstance(op.args[0], G.Temp) or methods.pop(op.func.n, None) != op.args[0]):
                            self.fail(code, "method call without its load and receiver")
                elif isinstance(s, (G.Let, G.Do)) and isinstance(s.op, G.Load):
                    for mark in ("view", "bound"):
                        if type(getattr(s.op, mark)) is not bool:
                            self.fail(code, f"invalid {mark} mark")
                elif isinstance(s, G.Loop):
                    held = {t.n for t in s.holds} if type(s.holds) is tuple else set()
                    if type(s.holds) is not tuple or len(held) != len(s.holds):
                        self.fail(code, "loop: invalid or repeated hold")
                    if held and any(isinstance(st, G.Release) and st.t.n in held
                                    for inner in _statement_lists(s.body) for st in inner):
                        self.fail(code, "explicit release of a loop hold")
                elif isinstance(s, G.Unpack):
                    # docs/l2.md section 2, RL-1333. The first target is uppermost.
                    if (type(s.targets) is not tuple
                            or any(a.n <= b.n for a, b in zip(s.targets, s.targets[1:], strict=False))):
                        self.fail(code, "unpack: targets must have distinct descending numbers")
                    if type(s.star) is not int or not -1 <= s.star < len(s.targets):
                        self.fail(code, f"unpack: invalid star index {s.star!r}")
                elif isinstance(s, G.Try):
                    # Equal source clauses are legal. Reusing the same node would give
                    # its match and body two positions in the printer's identity index.
                    previous = len(seen)
                    seen.update(map(id, s.handlers))
                    if type(s.handlers) is not tuple or len(seen) != previous + len(s.handlers):
                        self.fail(code, "try: invalid or shared handler")
                    if any(h.type is None for h in s.handlers[:-1]):
                        self.fail(code, "try: bare handler must be last")
                    if any(h.type is None and h.match for h in s.handlers):
                        self.fail(code, "try: bare handler has a match program")
            if methods:
                self.fail(code, "method load without its call")
        return written

    def code(self, code: G.Code) -> None:
        written = self._check_tree(code)
        if code.kind not in G.CODE_KINDS:
            self.fail(code, f"unknown code kind {code.kind!r}")
        for group in (code.varnames, code.cellvars, code.freevars):
            if len(set(group)) != len(group):
                self.fail(code, f"a slot table repeats a name: {list(group)}")
        params = [p.name for p in code.params]
        if list(code.varnames[: len(params)]) != params and not set(params) <= set(code.cellvars):
            # a parameter captured by an inner scope is both a varname and a cell (CPython's
            # co_varnames keeps it); otherwise varnames starts with the parameters
            missing = [p for p in params if p not in code.varnames]
            if missing:
                self.fail(code, f"parameters {missing} are not in varnames")
        self.types.append({})
        try:
            end = self.block(code, code.body, set(), [])
        finally:
            self.types.pop()
        if end is not None and self.lifetimes and end:
            self.fail(code, f"the code ends with t{', t'.join(map(str, sorted(end)))} unreleased")
        self.views(code, written)
        self.bound(code)


def check(m: G.Module, lifetimes: bool = True) -> None:
    """Raise WellFormednessError on any violated L2 invariant."""
    c = _Checker(lifetimes)
    if m.code.kind != "module":
        c.fail(m.code, f"a module's code has kind {m.code.kind!r}")
    c.code(m.code)
    if c.errors:
        raise WellFormednessError("\n".join(c.errors))
