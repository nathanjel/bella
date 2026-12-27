"""Refute a boxed operation table against checked L2 and the actual layout.
Only the records and helper vocabulary are shared with the producer.
"""
from __future__ import annotations

from pipeline.l2 import grammar as G
from pipeline.l2.wf import _operands, _statement_lists
from pipeline.l4.layout import Path
from pipeline.l4.operations import Arg, Arguments, Context, H, Row, SlotExit, Table


class InvalidOperation(Exception):
    pass


def _path(p: Path) -> bool:
    return type(p) is tuple and all(type(x) in (str, int) for x in p)


def _same(got: object, expected: Arg) -> bool:
    if type(got) is not Arg or type(got.mode) is not str or type(got.logical) is not int:
        return False
    # The immutable literal must come from this operand. Identity is stricter
    # than equality of bits (including NaN payloads, complex and tuple items).
    if isinstance(expected.key, G.Const):
        return got.key is expected.key and got.mode == expected.mode and got.logical == expected.logical
    return type(got.key) is type(expected.key) and got == expected


def _arguments(got: Arguments, expected: Arguments) -> bool:
    if type(got) is not tuple or len(got) != len(expected):
        return False
    for actual, want in zip(got, expected, strict=True):
        if isinstance(want, Arg):
            if not isinstance(actual, Arg) or not _same(actual, want):
                return False
        elif (type(actual) is not tuple or len(actual) != len(want)
              or not all(_same(x, y) for x, y in zip(actual, want, strict=True))):
            return False
    return True


def _numbers(values: tuple[int, ...]) -> bool:
    return type(values) is tuple and all(type(x) is int for x in values)


_SIMPLE = {G.GetItem: H.GETITEM, G.SetItem: H.SETITEM, G.MapAdd: H.SETITEM, G.DelItem: H.DELITEM,
           G.Iter: H.ITER, G.ListAppend: H.APPEND, G.ListExtend: H.EXTEND, G.SetUpdate: H.SET_UPDATE,
           G.SetAdd: H.SET_ADD, G.DictUpdate: H.UPDATE, G.DictMerge: H.MERGE, G.ListToTuple: H.TO_TUPLE}
_NUMERIC = {"+": "Add", "-": "Sub", "*": "Mul", "**": "Pow", "/": "TrueDiv", "%": "Mod", "//": "FloorDiv"}
_PROTOCOL = {"<<": "LShift", ">>": "RShift", "@": "MatMul", "^": "Xor", "&": "And", "|": "Or"}
_ORDER = {"<=": "Le", ">=": "Ge", "<": "Lt", ">": "Gt", "==": "Eq", "!=": "Ne"}
_OTHER = {"is": "Is", "is-not": "IsNot", "in": "In", "not-in": "NotIn"}
_SITES = (H.METHOD, H.GETATTR, H.SETATTR, H.INTRINSIC, H.MAP_AT)


def _verify(ctx: Context, path: Path, s: G.Stmt, r: Row) -> None:
    layout = ctx.layout

    def need(test: bool, message: str) -> None:
        if not test:
            raise InvalidOperation(f"{ctx.code.qualname} {path}: {message}")

    def read(x: G.Atom | None, mode: str = "read") -> Arg:
        if x is None:
            return Arg("unset")
        if isinstance(x, G.Const):
            return Arg("share" if mode == "move" else "constant", x)
        n = x.n
        if n in layout.truths or n in layout.views:
            need(mode == "read", "transfer without owner")
            if n in layout.truths:
                return Arg("bool", layout.slots[n], n)
            return Arg("view", layout.views[n], n)
        return Arg(mode, layout.slots[n], n)

    machine = isinstance(s, G.Let) and s.t.n in layout.truths
    if isinstance(s, G.Let) and s.t.n not in layout.views:
        n = s.t.n
        need(r.dest is not None and _same(r.dest, Arg("bool" if machine else "slot", layout.slots[n], n)), "destination")
    else:
        need(r.dest is None, "unexpected result")
    need(type(r.helper) is H and type(r.operator) is str, "helper")
    if r.helper in _SITES:
        need(r.site is not None and _path(r.site) and r.site == path, "site")
    else:
        need(r.site is None, "unexpected site")
    need(type(r.callable) is bool and _numbers(r.cleanup), "handover shape")
    o = s.op if isinstance(s, (G.Let, G.Do)) else None
    order: tuple[int, ...] = ()
    if isinstance(o, G.Call):
        order = (1, 0, 2) if o.kw else (1, 0)
    elif isinstance(o, G.MakeFunction):
        order = (4, 0, 1, 2, 3, 5)
    elif isinstance(o, G.Runtime) and o.kw:
        start = 4 if r.helper is H.RUNTIME else 2
        order = (start, start + 1, *range(start))
    need(_numbers(r.order) and r.order == order, "pool discovery")
    if not isinstance(o, (G.Call, G.CallEx)):
        need(r.mask is None and not r.callable and not r.cleanup, "unexpected transfer")
    if not isinstance(o, (G.Compare, G.Binary, G.InPlace)):
        need(not r.operator, "unexpected operator")

    def expect(h: H, *args: Arg | tuple[Arg, ...]) -> None:
        need(r.helper is h and _arguments(r.args, args), f"expected {h.name} with L2 operands")

    entry = ctx.entry
    if entry and entry.end and path in entry.end.paths:
        if type(s) is not G.Let or type(o) is not G.GetItem or type(r.early) is not SlotExit:
            raise InvalidOperation(f"missing sequence exit at {path}")
        expect(H.LIST_END, read(o.obj), read(o.key), Arg("output"))
        exit_row = r.early
        refs = tuple(layout.slots[n] for n in layout.steps[path].unwind)
        need(exit_row.helper is H.SLOT_EXIT and _numbers(exit_row.refs) and exit_row.refs == refs, "slot unwind")
        need(type(exit_row.stack) is tuple and all(type(n) is str for n in exit_row.stack)
             and exit_row.stack == layout.stack and exit_row.fail_frame is (not entry.marked), "exceptional guards")
        return
    need(r.early is None, "uncertified sequence exit")
    if isinstance(s, G.Line):
        expect(H.ENCLOSING if ctx.inlined else H.LINE)
    elif isinstance(s, G.Unpack):
        expect(H.UNPACK, read(s.value, "unpack"), Arg("star", s.star), tuple(read(t, "slot") for t in s.targets))
    elif isinstance(s, G.Release):
        if s.t.n in layout.views or s.t.n in layout.truths:
            expect(H.OMIT)
        else:
            expect(H.HELD if s.held else H.RESET, read(s.t, "slot"))
    elif isinstance(o, G.Load) or isinstance(s, (G.Store, G.Delete)):
        tail: tuple[Arg, ...]
        if isinstance(s, G.Store):
            ref, action = s.ref, 1
            tail = (read(s.value, "move"),)
        elif isinstance(s, G.Delete):
            ref, action, tail = s.ref, 2, ()
        else:
            assert isinstance(o, G.Load)
            ref, action, tail = o.ref, 0, ()
        nme = ref.id
        local, text = Arg("local", nme), Arg("text", nme)
        name, ns, module = Arg("intern", nme), Arg("namespace"), Arg("module")
        if isinstance(o, G.Load) and isinstance(s, G.Let) and s.t.n in layout.views:
            need(layout.views[s.t.n] == nme and o.view, "view")
            if o.bound:
                expect(H.OMIT)
            else:
                expect(H.BOUND, local, text)
        elif isinstance(o, G.Load) and o.bound:
            expect(H.SHARE, Arg("get", nme))
        elif ref.kind == "local":
            expect((H.FAST, H.STORE, H.DELETE)[action], local, *(tail or (text,)))
        elif ref.kind in ("cell", "free"):
            is_free = ref.kind == "free" and (ctx.frame is ctx.code or nme in ctx.frame.freevars)
            flag = Arg("true") if is_free else Arg("false")
            expect((H.DEREF, H.STORE_DEREF, H.DEL_DEREF)[action], local, *(tail or (text, flag)))
        elif ref.kind == "classdict":
            mapping = ns if ref.mapping == "locals" else Arg("contents", "__classdict__")
            if ref.then == "global":
                expect(H.CLASS, mapping, module, name)
            else:
                expect(H.CLASS_FREE, mapping, name, local, text)
        elif ref.kind == "global":
            expect((H.GLOBAL, H.STORE_GLOBAL, H.DEL_GLOBAL)[action], module, Arg("cell", nme) if ctx.cells else name, *tail)
        elif (ctx.code.kind == "module" and ctx.cells) or (not action and ref.mapping == "module"):
            expect((H.MODULE, H.STORE_MODULE, H.DEL_MODULE)[action], module, Arg("cell", nme) if ctx.cells else name, *tail)
        elif action:
            expect(H.STORE_NAME if tail else H.DEL_NAME, ns, name, *tail)
        else:
            expect(H.NAME, ns, module, name)
    elif type(o) in _SIMPLE:
        assert o is not None
        expect(_SIMPLE[type(o)], *map(read, _operands(o)))
    elif isinstance(o, G.Copy):
        expect(H.BOOL if machine else H.SHARE, read(o.a))
    elif isinstance(o, G.CellOf):
        expect(H.SHARE, Arg("get", o.ref.id))
    elif isinstance(o, G.Locals):
        expect(H.SHARE, Arg("namespace"))
    elif isinstance(o, G.Builtin):
        expect(H.BUILTIN, Arg("text", o.name))
    elif isinstance(o, (G.Binary, G.InPlace)):
        op = o.op.removesuffix("=")
        need(r.operator == (_NUMERIC | _PROTOCOL)[op], "binary operator")
        pair = (H.BINARY, H.INPLACE) if op in _PROTOCOL else (H.ARITH, H.IARITH)
        expect(pair[int(isinstance(o, G.InPlace))], read(o.a), read(o.b))
    elif isinstance(o, G.Unary):
        expect({"+": H.POS, "~": H.INVERT, "-": H.NEG}[o.op], read(o.a))
    elif isinstance(o, G.Compare):
        op = o.op.replace(" ", "-")
        if ctx.identity and o.op in ("is", "is-not"):
            need(not r.operator, "identity operator")
            expect(H.IS_NOT if op == "is-not" else H.IS, read(o.a), read(o.b))
        else:
            need(r.operator == (_ORDER | _OTHER)[op], "comparison")
            expect(H.ORDER if op in _ORDER else H.COMPARE, read(o.a), read(o.b))
    elif isinstance(o, (G.Truth, G.Not)):
        x = read(o.a)
        if isinstance(o, G.Not):
            pair = (H.BOX_NOT, H.NOT) if x.mode == "bool" else (H.BOX_NOT_OBJ, H.NOT_OBJ)
            expect(pair[int(machine)], x)
        elif machine and isinstance(o.a, G.Const) and type(o.a.value) is bool:
            expect(H.BOOL, Arg("true") if o.a.value else Arg("false"))
        elif x.mode == "bool":
            expect(H.BOOL if machine else H.BOX, x)
        else:
            expect(H.TEST if machine else H.TRUTH, x)
    elif isinstance(o, (G.Call, G.CallEx)):
        need(type(r.mask) is int and r.mask >= 0 and r.callable == (-1 in o.moved), "callable or mask")
        need(layout.moves[path] == o.moved, "layout moves")
        handed = 0
        for pos in o.moved:
            if pos >= 0:
                handed |= 1 << pos
        need(r.mask == handed and handed.bit_count() + r.callable == len(o.moved), "mask bits")
        need(r.cleanup == tuple(sorted(o.moved, reverse=True)), "unclaimed cleanup")

        def given(i: int, v: G.Atom | None) -> Arg:
            return read(v, "hand" if i in o.moved else "read")

        if isinstance(o, G.CallEx):
            expect(H.EX, read(o.func), given(0, o.args), given(1, o.kwargs))
        else:
            callee = given(-1, o.func)
            values = tuple(given(i, v) for i, v in enumerate(o.args))
            if o.kw:
                values += tuple(given(i, v) for i, (_, v) in enumerate(o.kw, len(values)))
                expect(H.KW_METHOD if o.method else H.KW_MOVING if o.moved else H.KW,
                       callee, values, tuple(Arg("intern", k) for k, _ in o.kw))
            else:
                expect(H.METHOD_CALL if o.method else H.MOVING if o.moved else H.INVOKE, callee, values)
    elif isinstance(o, (G.GetAttr, G.SetAttr, G.DelAttr)):
        field = o.name in ctx.state
        name = Arg("intern", o.name)
        if isinstance(o, G.GetAttr) and o.method:
            expect(H.STATE_METHOD if field else H.METHOD, read(o.obj, "slot"), name)
        elif isinstance(o, G.GetAttr):
            expect(H.STATE_GET if field else H.GETATTR, read(o.obj), name)
        elif isinstance(o, G.DelAttr):
            expect(H.STATE_DEL if field else H.DELATTR, read(o.obj), name)
        else:
            expect(H.STATE_SET if field else H.SETATTR, read(o.obj), name, read(o.value))
    elif isinstance(o, (G.BuildList, G.BuildSet, G.BuildTuple)):
        build = H.LIST if isinstance(o, G.BuildList) else H.TUPLE
        if isinstance(o, G.BuildSet):
            build = H.FOLDED if o.folded else H.SET
        expect(build, tuple(map(read, o.items)))
    elif isinstance(o, G.BuildMap):
        shape = bool(o.keys) and all(isinstance(k, G.Const) and type(k.value) is str for k in o.keys)
        expect(H.MAP_AT if shape and len(set(o.keys)) == len(o.keys) else H.MAP,
               tuple(map(read, o.keys)), tuple(map(read, o.values)))
    elif isinstance(o, G.Runtime):
        items = tuple(map(read, o.args))
        extra = (tuple(Arg("intern", k) for k, _ in o.kw), tuple(read(v) for _, v in o.kw)) if o.kw else ()
        if o.name == "async_special" and len(items) == 2 and not extra:
            expect(H.ASYNC_SPECIAL, *items)
        elif o.name == "make_cell" and not items and not extra:
            expect(H.MAKE_CELL)
        elif o.name == "load_deref" and len(items) == 2 and not extra:
            cell, source_name = o.args
            if not isinstance(cell, G.Temp) or not isinstance(source_name, G.Const) or type(source_name.value) is not str:
                raise InvalidOperation(f"invalid private cell read at {path}")
            expect(H.DEREF, read(cell, "slot"), Arg("text", source_name.value), Arg("false"))
        elif o.name == "async_iter" and len(items) == 1 and not extra:
            expect(H.ASYNC_ITER, read(o.args[0], "move"))
        elif o.name == "exception_traceback" and len(items) == 1 and not extra:
            expect(H.TRACEBACK, *items)
        elif o.name == "slice" and len(items) == 3 and not extra:
            expect(H.SLICE, *items)
        elif o.name == "prep_reraise_star" and len(items) == 2 and not extra:
            expect(H.STAR, Arg("handler"), *items)
        elif o.name in ("class_module", "import_from", "import_name", "setup_annotations", "import_star"):
            space = "namespace" if ctx.code.kind in {"classbody", "module"} else "unset"
            expect(H.RUNTIME, Arg("text", o.name), Arg(space), Arg("module"), items, *extra)
        else:
            expect(H.INTRINSIC, Arg("text", o.name), items, *extra)
    elif isinstance(o, G.ForNext):
        expect(H.NEXT, read(o.it))
    elif isinstance(o, G.CallInlined):
        expect(H.INLINED, Arg("entry", id(o.code)), Arg("module"), read(o.it, "move"), *map(read, o.closure))
    elif isinstance(o, G.MakeFunction):
        expect(H.FUNCTION, Arg("function", id(o.code)), Arg("module"), read(o.defaults), read(o.kwdefaults),
               tuple(map(read, o.closure)), read(o.annotate))
    else:
        raise InvalidOperation(f"unmatched source at {path}")


def check(ctx: Context, table: Table) -> None:
    if (type(table) is not Table or not _path(table.code_path) or table.code_path != ctx.layout.code_path
            or type(table.rows) is not dict or type(table.index) is not dict
            or not all(_path(p) for p in table.rows)
            or not all(type(k) is int and _path(p) for k, p in table.index.items())):
        raise InvalidOperation("table shape")
    seen = 0
    for body in _statement_lists(ctx.code.body):
        if not body:
            continue
        prefix = ctx.layout.index[id(body)]
        line = None
        for i, s in enumerate(body):
            if isinstance(s, G.Line):
                line = s.n
            elif (not isinstance(s, (G.Store, G.Delete, G.Release, G.Unpack, G.Let, G.Do))
                  or isinstance(s, (G.Let, G.Do)) and isinstance(s.op, (G.Yield, G.YieldFrom, G.Await))):
                line = None
                continue
            path = (*prefix, i)
            r = table.rows.get(path)
            if type(r) is not Row or table.index.get(id(s)) != path:
                raise InvalidOperation(f"missing or misplaced occurrence {ctx.code.qualname} {path}")
            if type(r.line) is not type(line) or r.line != line:
                raise InvalidOperation(f"line at {path}")
            if not _numbers(r.releases):
                raise InvalidOperation(f"release sequence at {path}")
            count = 0
            if not isinstance(s, G.Release):
                for j in range(i + 1, len(body)):
                    drop = body[j]
                    if not isinstance(drop, G.Release):
                        break
                    if count >= len(r.releases) or r.releases[count] != drop.t.n:
                        raise InvalidOperation(f"release order at {path}")
                    count += 1
            if count != len(r.releases):
                raise InvalidOperation(f"extra releases at {path}")
            _verify(ctx, path, s, r)
            seen += 1
    if seen != len(table.rows) or seen != len(table.index):
        raise InvalidOperation("extra operations")
