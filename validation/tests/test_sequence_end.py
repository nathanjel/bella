"""A114. Plant certificates and overlapping occurrences in lowered, lifetime-checked functions."""
from __future__ import annotations

from collections.abc import Iterator
from copy import deepcopy
from dataclasses import replace
from textwrap import indent
from typing import Any

import pytest

from pipeline.l4 import unit
from pipeline.backend.sequence_end import sequence_end
from pipeline.l2 import grammar as G
from pipeline.l2 import wf
from pipeline.tests.test_getitem_iteration import _program
from pipeline.tests.test_views import _function, _l2
from validation.sequence_end import SequenceEnd, StatementPath, Tail, check_sequence_end

RETURN = "return self.data[i]"
CASE = "match token():\n    case Token():\n        " + RETURN


def _lower(body: str, args: str = "self, i") -> G.Code:
    module = _l2(f"def read({args}):\n{indent(body, '    ')}\n", False)
    wf.check(module)
    return _function(module, "read")


def _records(parent: G.Code | G.Stmt | G.Handler, prefix: StatementPath = ()) -> Iterator[Tail]:
    """Plant from actual blocks, including the ones selection never enters."""
    for name in ("body", "orelse", "finalbody", "match"):
        block: tuple[G.Stmt, ...] = getattr(parent, name, ())
        for i, stmt in enumerate(block):
            path = (*prefix, (name, i))
            if isinstance(stmt, G.Let) and isinstance(stmt.op, G.GetItem):
                data, key = [s for s in block[:i] if isinstance(s, G.Let)][-2:]
                following: Any = block[i + 3]
                yield Tail(stmt, data, key, following, path)
            if isinstance(stmt, (G.If, G.IfEnd, G.Loop, G.Try)):
                yield from _records(stmt, path)
            if isinstance(stmt, G.Try):
                for j, handler in enumerate(stmt.handlers):
                    yield from _records(handler, (*path, ("handlers", j)))


@pytest.mark.parametrize("body", ["x = self.data[i]\nprint(7)\nreturn x", "x = self.data[i]\ndel self\nreturn x",
                                  "x, = self.data[i]\nreturn x"])
def test_other_consumers(body: str) -> None:
    code = _lower(body)
    assert sequence_end(code) is None
    forged, = _records(code)
    assert isinstance(forged.result, (G.Store, G.Unpack))
    assert not check_sequence_end(code, SequenceEnd(code.qualname, (forged,)))


def test_exact_types() -> None:
    class Derived(SequenceEnd):
        pass

    class Arm(Tail):
        pass

    class Item(G.GetItem):
        pass

    class Result(G.Return):
        pass

    class Name(str):
        def __eq__(self, value: object) -> bool:
            pytest.fail("comparison before type check")

    code = _lower(RETURN)
    cert = sequence_end(code)
    assert cert and check_sequence_end(code, cert)
    t, = cert.tails
    bad: Any
    for bad in (Derived(cert.function, cert.tails), replace(cert, function=Name(cert.function)),
                replace(cert, tails=[t]), replace(cert, tails="x"), replace(cert, tails=(None,))):
        assert not check_sequence_end(code, bad)
    for bad in (Arm(**vars(t)), replace(t, path="body"), replace(t, path=(("body", True),)),
                replace(t, path=(("body", -4),)), replace(t, path=(("body", 0),))):
        assert not check_sequence_end(code, replace(cert, tails=(bad,)))
    for field in ("item", "receiver", "parameter", "result"):
        for bad in (None, replace(getattr(t, field))):
            assert not check_sequence_end(code, replace(cert, tails=(replace(t, **{field: bad}),)))

    assert isinstance(t.item.op, G.GetItem)
    for forged in (replace(t, item=replace(t.item, op=Item(**vars(t.item.op)))),
                   replace(t, result=Result(t.result.value))):
        body = tuple(forged.item if s is t.item else forged.result if s is t.result else s for s in code.body)
        assert not check_sequence_end(replace(code, body=body), replace(cert, tails=(forged,)))

    # The certificate and tree agree on the very same nodes, but the temporary has a bool number.
    assert isinstance(t.receiver.op, G.GetAttr) and isinstance(t.receiver.op.obj, G.Temp)
    for bad in (False, True):
        temp = G.Temp(bad)
        item = replace(t.item, op=G.GetItem(temp, t.parameter.t))
        receiver = replace(t.receiver, t=temp)
        body = tuple(item if s is t.item else receiver if s is t.receiver else
                     G.Release(temp) if isinstance(s, G.Release) and s.t == t.receiver.t else s for s in code.body)
        forged = replace(t, item=item, receiver=receiver)
        assert not check_sequence_end(replace(code, body=body), replace(cert, tails=(forged,)))


@pytest.mark.parametrize("body", [
    CASE + "\n    case 3: return 7", CASE.replace("Token():", "Token() as value:"),
    CASE.replace("Token():", "Token() if ready():"), "match token():\n    case 3: return 7\n    case _: " + RETURN,
    "match i:\n    case 0:\n" + indent(CASE, "        "), "try: ready()\nexcept Exception: return 7\n" + CASE,
])
def test_ordinary(body: str) -> None:
    code = _lower(body)
    cert = sequence_end(code)
    assert cert and len(cert.tails) == 1 and check_sequence_end(code, cert)


@pytest.mark.parametrize("body", [
    "try:\n" + indent(CASE, "    ") + "\nexcept IndexError: return 7",
    *(prefix + ":\n" + indent(CASE, "    ") for prefix in ("with self", "while i", "for j in self.data",
      "try: ready()\nexcept ValueError", "try: ready()\nexcept ValueError: return 7\nelse")),
    "match token():\n    case Token():\n        try: " + RETURN + "\n        finally: done()",
    "x = self.data[i]\nnotify()\nreturn x", "return convert(self.data[i])", "yield 1\n" + CASE,
    "def use(): return i\n" + RETURN, "j = i\nreturn self.data[j]", "return data[i]",
])
def test_refused(body: str) -> None:
    code = _lower(body)
    assert sequence_end(code) is None
    forged, = _records(code)
    assert not check_sequence_end(code, SequenceEnd(code.qualname, (forged,)))


def test_parameters_and_arms() -> None:
    keyword = _lower("return self.data[j]", "self, i, *, j=0")
    assert sequence_end(keyword) is None
    assert not check_sequence_end(keyword, SequenceEnd(keyword.qualname, tuple(_records(keyword))))
    mixed = _lower("if i:\n    " + RETURN + "\ntry:\n    " + RETURN + "\nexcept IndexError: return 9")
    plain, protected = _records(mixed)
    assert check_sequence_end(mixed, SequenceEnd(mixed.qualname, (plain,)))
    for pair in ((plain, protected), (protected, plain), (replace(plain, item=protected.item),)):
        assert not check_sequence_end(mixed, SequenceEnd(mixed.qualname, pair))
    code = _lower("if i:\n    " + RETURN + "\n" + RETURN)
    cert = sequence_end(code)
    assert cert
    first, second = cert.tails
    assert check_sequence_end(code, replace(cert, tails=(first,)))
    for field in vars(first):
        wrong = replace(first, **{field: getattr(second, field)})
        assert not check_sequence_end(code, replace(cert, tails=(wrong,)))
    for kind in ("generator", "coroutine", "async generator"):
        assert not check_sequence_end(replace(code, kind=kind), cert)


def _plant(module: G.Module, share: str) -> G.Module:
    def rewrite(c: G.Code) -> G.Code:
        if c.qualname != "Lookup.__getitem__":
            return replace(c, body=tuple(
                replace(s, op=replace(s.op, code=rewrite(s.op.code)))
                if isinstance(s, G.Let) and isinstance(s.op, G.MakeFunction) else s for s in c.body))
        branch = next(s for s in c.body if isinstance(s, G.If))
        protection = next(s for s in c.body if isinstance(s, G.Try))
        arm = list(deepcopy(branch.body))
        arm[0] = protection.body[0]
        item = branch.body[-4]
        assert isinstance(item, G.Let)
        if share == "statement":
            arm[-4] = item
        elif share == "operation":
            arm[-4] = replace(item)
        return replace(c, body=tuple(replace(s, body=tuple(arm)) if s is protection else s for s in c.body))
    return replace(module, code=rewrite(module.code))


def test_occurrences(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BELLA_SEQ_END", "on")
    module = _l2(_program("alias"), False)
    separate = _plant(module, "")
    wf.check(separate)
    assert unit.emit_module(separate, "bella::m_main", "alias.py").count("rt::list_end(") == 1
    for share in ("statement", "operation"):
        planted = _plant(module, share)
        for lifetimes in (False, True):
            with pytest.raises(wf.WellFormednessError, match=f"shared {share}"):
                wf.check(planted, lifetimes=lifetimes)

    shared = _plant(module, "statement")
    code = _function(shared, "Lookup.__getitem__")
    cert = sequence_end(replace(code, body=code.body[:-1]))
    assert cert and not check_sequence_end(code, cert)
    assert sequence_end(code) is None
    # Even bypassing both checks, the protected occurrence cannot inherit the mark.
    monkeypatch.setattr(unit, "sequence_end", lambda c: cert if c is code else None)
    assert unit.emit_module(shared, "bella::m_main", "alias.py").count("rt::list_end(") == 1


def test_shared_sites_in_all_blocks() -> None:
    # Walk the written tree, including unreachable loop else and both lists of each handler.
    # A Do can share an operation with a Let even when no statement is shared.
    stmt = G.Do(G.Copy(G.Const(7)))
    other = replace(stmt, op=replace(stmt.op))
    code = _lower(RETURN)
    for site, reason in ((stmt, "statement"), (replace(stmt), "operation"),
                         (G.Let(G.Temp(1), stmt.op), "operation"), (other, "")):
        for branch in (G.If(G.Temp(2), (site,)), G.If(G.Temp(2), (), (site,)),
                       G.IfEnd(G.Temp(2), (site,)), G.IfEnd(G.Temp(2), (), (site,)),
                       G.Loop((site,)), G.Loop((G.Break(),), (), (site,)),
                       G.Try((site,)), G.Try((), orelse=(site,)), G.Try((), finalbody=(site,)),
                       G.Try((), (G.Handler((site,), G.Temp(2), None, ()),)),
                       G.Try((), (G.Handler((), None, None, (site,)),))):
            check = wf._Checker(True)
            check._check_tree(replace(code, body=(stmt, branch)))
            if reason:
                assert any(f"shared {reason}" in message for message in check.errors)
            else:
                assert not check.errors


@pytest.mark.parametrize("test", ["i", "i > 0", "i is None", "i in (1, 2)"])
def test_folded_branches(test: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BELLA_SEQ_END", "on")
    body = f"if {test}:\n    if i:\n        {RETURN}\n    else:\n        {RETURN}\nelse:\n    {RETURN}"
    source = "def read(self, i):\n" + indent(body, "    ") + "\n"
    code = _lower(body)
    cert = sequence_end(code)
    assert cert and len(cert.tails) == 3 and check_sequence_end(code, cert)
    assert {t.path for t in cert.tails} == {t.path for t in _records(code)}
    assert unit.emit_module(_l2(source), "bella::m_main", "read.py").count("rt::list_end(") == 3
