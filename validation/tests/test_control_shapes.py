"""Plan nested generators under the same checks as a checked lowering."""
from collections.abc import Iterator
from random import Random
from textwrap import indent
from unittest.mock import patch

from pipeline import build


def _expression(rng: Random) -> str:
    """Each inner element reads the targets of every enclosing comprehension."""
    names = "abc"[:rng.choice((2, 3))]
    expr = " + ".join(("x", *names))
    for name in reversed(names):
        kind = rng.choice(("()", "()", "[]", "{}", "dict"))
        if kind == "dict":
            expr = f"{name}: {expr}"
            kind = "{}"
        guard = rng.choice(("", f" if {name}", f" if {name} != x"))
        expr = f"{kind[0]}{expr} for {name} in xs{guard}{kind[1]}"
    return expr


def _body(rng: Random, depth: int, in_finally: bool = False) -> str:
    if depth == 0:
        value = rng.choice(("x", "xs", _expression(rng)))
        suspend = rng.choice(("yield ", "yield from ")) + value
        forms = ["{}", "sent = ({})", "if ({}):\n    yield x", "use(x, ({}))"]
        if not in_finally:
            forms.append("return ({})")
        return rng.choice(forms).format(suspend)
    kind = rng.choice(("loop", "handler", "protected", "finally", "with", "function"))
    inner = _body(rng, depth - 1, kind != "function" and (in_finally or kind == "finally"))
    suite = indent(inner, "    ")
    if kind == "loop":
        return f"for i{depth} in xs:\n{suite}\nelse:\n    yield x"
    if kind == "handler":
        return f"try:\n    yield x\nexcept LookupError as err{depth}:\n{suite}"
    if kind == "protected":
        return f"try:\n{suite}\nexcept ValueError:\n    yield x\nfinally:\n    yield from xs"
    if kind == "finally":
        start = "yield x" if in_finally else rng.choice(("return x", "yield x"))
        return f"try:\n    {start}\nfinally:\n{suite}"
    if kind == "with":
        return f"with cm as obj{depth}:\n{suite}"
    return f"def g{depth}():\n{suite}\nyield from g{depth}()"


def programs(count: int) -> Iterator[str]:
    """Generate a repeatable prefix of the sweep, counting distinct modules."""
    rng = Random(63)
    seen: set[str] = set()
    while len(seen) < count:
        body = _body(rng, rng.choice((2, 3)))
        source = "def f(xs, cm):\n    for x in xs:\n" + indent(body, "        ") + "\n"
        if source not in seen:
            seen.add(source)
            yield source


def test_control_shapes() -> None:
    with patch.dict("os.environ", BELLA_CHECK_LAYOUT="on"):
        for source in programs(32):
            try:
                build.to_cpp(source, "shape.py", "bella::m_main")
            except Exception as exc:
                exc.add_note(source)
                raise
