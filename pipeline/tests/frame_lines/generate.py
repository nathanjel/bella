"""Generate one short module per batch. A row is a site, scope, bit and outcome."""
import signal
from collections.abc import Iterator
from itertools import product
from pathlib import Path
from textwrap import indent

HEADER = Path(__file__).with_name("observers.txt")
SCOPES = ("function", "generator", "coroutine", "module")


def layouts(terms: str) -> Iterator[str]:
    """Place operands on up to three lines, including a split before the first."""
    parts = terms.split("|")
    for breaks in product(range(3), repeat=len(parts)):
        if not 1 <= sum(breaks) <= 2:
            continue
        yield "".join(("\n    " * n if n else " " if i else "") + p
                      for i, (n, p) in enumerate(zip(breaks, parts, strict=True)))


def sites() -> Iterator[tuple[str, str]]:
    for name, expr in (("conditional", "x if|b else|3"), ("and", "b and|3"), ("or", "b or|3"),
                       ("chain", "b <|x <|9")):
        for i, arg in enumerate(layouts(expr)):
            yield f"{name}_{i}", f"see({arg})"
            yield f"not{name}_{i}", f"see(not ({arg}))"
    for name, wrapper in {
        "nested": "see(({} ) if bit else (x if\n    b else 3))",
        "nestedbool": "see(({} ) and b or 3)",
        "match": "match x:\n    case _ if see({}): pass\n    case _: see()",
        "if": "if see({}): see()\nelse: see()",
        "while": "while see({}): break\nelse: see()",
        "assert": "assert see({})",
        "comprehension": "[see() for item in [1] if see({})]",
        "lambda": "(lambda: see({}))()",
        "default": "def inner(arg=see({})): pass",
        "star": "see(*({} ,))",
        "keyword": "see(key={})",
        "field": 'f"""{see(%s)}"""',
        "subscript": "box[{}].prop",
        "attribute": "(box[{}]\n    .prop.prop)",
        "try": "try:\n    see({})\nfinally:\n    see()",
        "signal": "send_signal({})",
        "pause": "PAUSE({})",
    }.items():
        terms = f"sig if|b else|{int(signal.SIGUSR1)}" if name == "signal" else "x if|b else|3"
        for i, arg in enumerate(layouts(terms)):
            yield f"{name}_{i}", wrapper % arg if name == "field" else wrapper.format(arg)
    for name, expr in (("fold", "x if\n    b else 1 + 2"), ("reverse", "3 if\n    b else x"),
                       ("inner", "x if b else (x if\n    b else 3)"), ("else", "x if\n    b else\n    x"),
                       ("short", "(b and\n    x) or 3"), ("decided", "(b or\n    x) and 3")):
        yield name, f"see({expr})"


def batches() -> list[list[tuple[str, str]]]:
    rows = list(sites())
    # With a short circuit the returned value can be the probe b itself. Pass it
    # by keyword too, so see can distinguish this call from the truth callback.
    more = [(f"{op}name_{i}", f"see(key={arg})")
            for op in ("and", "or") for i, arg in enumerate(layouts(f"b {op}|x"))]
    more.extend((f"test_{i}", f"if ({arg}): see()\nelse: see()")
                for i, arg in enumerate(layouts("b if|bit else|b")))
    more.extend((f"loop_{i}", f"while ({arg}): break\nelse: see()")
                for i, arg in enumerate(layouts("b if|bit else|b")))
    rows.extend(more)
    return [rows[i::9] for i in range(9)]


def program(batch: list[tuple[str, str]]) -> str:
    src = HEADER.read_text(encoding="utf-8") + "\nsig = signal.SIGUSR1\n"
    rows = []
    dispatch = ""
    for name, body in batch:
        for scope in SCOPES:
            pause = "PAUSE" in body
            if pause and scope in ("function", "module"):
                continue
            key = f"{name}_{scope}"
            if scope == "module":
                dispatch += f"elif key == '{key}':\n" + indent(body, "    ") + "\n"
                continue
            prefix = "async " if scope == "coroutine" else ""
            src += f"{prefix}def {key}(b, x):\n"
            if scope == "generator":
                src += "    yield None\n"
            if scope == "coroutine":
                src += "    await Wait(None)\n"
            rows.append((key, src.count("\n"), scope, pause))
            op = "yield " if scope == "generator" else "await Wait"
            src += indent(body.replace("PAUSE", op), "    ") + "\n"
    table = [f"('{key}', {base}, '{scope}', {pause}, {key})" for key, base, scope, pause in rows]
    # The table occupies one line so the module markers are known before inserting it.
    head = """for key, base, scope, pause, fn in TABLE:
    for bit in (False, True):
        for problem in (("normal", "truth", "throw", "close") if pause else ("normal", "truth", "call")):
            events = []
            try:
                if scope == "function":
                    fn(b, x)
                elif scope != "module":
                    drive(fn(b, x))
"""
    for i, line in enumerate(dispatch.splitlines()):
        if line.startswith("elif"):
            key = line.split("'")[1]
            base = src.count("\n") + head.count("\n") + i + 1
            table.append(f"('{key}', {base}, 'module', False, None)")
    return src + head.replace("TABLE", "[" + ", ".join(table) + "]") + indent(dispatch, " " * 16) + """\
            except (LookupError, AssertionError, StopIteration) as error:
                events.append((type(error).__name__, lines(error.__traceback__), lines(sys.exc_info()[2])))
            print(key, bit, problem, events)
"""


def exits() -> str:
    """Truth before the join, and the implicit class store after it (A221)."""
    src = HEADER.with_name("exits.txt").read_text(encoding="utf-8")
    tests = []
    for inner, outer in product(("and", "or"), repeat=2):
        for i, expr in enumerate((f"(\n b {inner} b {inner} b) {outer} x",
                                  f"((\n b {inner} b) {outer} b) {inner} x")):
            name = f"{inner}_{outer}_{i}"
            tests.append(name)
            src += f"def {name}():\n    return ({expr})\n"
    src += """def negated():
    return not ((
        b and b) or b)

for bit in (False, True):
    for fn in (""" + ", ".join(tests) + """, negated):
        with warnings.catch_warnings(record=True) as bag:
            warnings.simplefilter("always")
            fn()
        print(fn.__name__, bit, [w.lineno - fn.__code__.co_firstlineno for w in bag])

for bit in (False, True):
    b = bit
    for other in (False, True):
"""
    bodies = [
        "(x if\n b else\n 3)", "(3 if\n b else\n x)", "(3 if\n b else\n 4)",
        "(x if\n b else (3 if\n other else 4))",
        "(b and\n 3)", "(b or\n 3)", "try:\n    pass\nfinally:\n    (b or\n     3)",
        "assert (b if\n other else True), 2",
        "if (b if\n other else False): pass", "while (b if\n other else False): break",
        "match x:\n    case _ if (b if\n        other else False): pass",
        "for item in (1,):\n    if bit: break\n    continue\nelse:\n    pass",
        "if (b and\n other): pass", "assert (b or\n other)", "if not (\n b): pass",
        "if ((b if\n other else False) and\n x): pass",
        "for i in (0,):\n    try:\n        if b: break\n    finally:\n        (b and\n         3)\nelse:\n    pass",
    ]
    for i, body in enumerate(bodies):
        src += f"        try:\n            class C{i}(metaclass=Meta):\n" + indent(body, " " * 16)
        src += f"""
        except LookupError as exc:
            tb = exc.__traceback__
            print({i}, bit, other, tb.tb_next.tb_lineno - tb.tb_lineno)
        except AssertionError:
            print({i}, bit, other, "assert")
"""
    return src
