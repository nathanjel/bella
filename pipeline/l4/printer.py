"""The L4 printer: C++ text of an L4 tree, four spaces an indent, as the emitter writes (pipeline/backend/cpp.py). It decides
nothing: what it prints, wf4 (pipeline/l4/wf.py) has checked."""
from __future__ import annotations

from pipeline.l4 import grammar as C


def expr(e: C.CExpr) -> str:
    match e:
        case C.CName(id):
            return id
        case C.CInt(value):
            return str(value)
        case C.CStr(value):
            from pipeline.backend.cpp import c_string   # noqa: PLC0415  # the emitter's escaping; it imports this module
            return c_string(value)
        case C.CCall(fn, args):
            return f"{fn}({', '.join(expr(a) for a in args)})"
        case C.CMethod(obj, name, args):
            return f"{expr(obj)}.{name}({', '.join(expr(a) for a in args)})"
        case C.CBin(op, a, b):
            return f"{_operand(a)} {op} {_operand(b)}"
        case C.CNot(a):
            return f"!{_operand(a)}"
        case C.CAddr(id):
            return f"&{id}"
        case C.CBraced(items):
            return "{" + ", ".join(expr(i) for i in items) + "}"
    raise TypeError(f"no C++ for {e!r}")


def _operand(e: C.CExpr) -> str:
    return f"({expr(e)})" if isinstance(e, C.CBin) else expr(e)


def _step(s: C.CStep | C.CExpr) -> str:
    return f"{s.name} += {s.by}" if isinstance(s, C.CStep) else expr(s)


def stmts(body: tuple[C.CStmt, ...], indent: int) -> list[str]:
    out: list[str] = []
    pad = "    " * indent
    for s in body:
        match s:
            case C.CDecl(ctype, name, init, const):
                out.append(f"{pad}{'const ' if const else ''}{ctype} {name}{'' if init is None else ' = ' + expr(init)};")
            case C.CAssign(target, value):
                out.append(f"{pad}{target} = {expr(value)};")
            case C.CExprStmt(e):
                out.append(f"{pad}{expr(e)};")
            case C.CIf(cond, then, orelse):
                if len(then) == 1 and isinstance(then[0], (C.CGoto, C.CBreak)) and not orelse:
                    out.append(f"{pad}if ({expr(cond)}) {stmts(then, 0)[0]}")
                    continue
                out.append(f"{pad}if ({expr(cond)}) {{")
                out += stmts(then, indent + 1)
                if orelse:
                    out.append(f"{pad}}} else {{")
                    out += stmts(orelse, indent + 1)
                out.append(f"{pad}}}")
            case C.CFor(init, steps, body_):
                head = stmts((init,), 0)[0].rstrip(";")
                out.append(f"{pad}for ({head};; {', '.join(_step(x) for x in steps)}) {{")
                out += stmts(body_, indent + 1)
                out.append(f"{pad}}}")
            case C.CRelease(name):
                out.append(f"{pad}{name}.reset();")      # an rt::Owned (L4's temporaries)
            case C.CBreak():
                out.append(f"{pad}break;")
            case C.CGoto(label):
                out.append(f"{pad}goto {label};")
            case C.CReturn(value):
                out.append(f"{pad}return {expr(value)};")
            case C.CComment(text):
                out.append(f"{pad}// {text}")
            case C.CBlock(body_):
                out.append(f"{pad}{{")
                out += stmts(body_, indent + 1)
                out.append(f"{pad}}}")
            case _:
                raise TypeError(f"no C++ for {s!r}")
    return out
