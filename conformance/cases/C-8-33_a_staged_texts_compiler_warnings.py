# clause: C-8-33
# spec: section 8 (staging contract)
# status: P1
# source: Python/pythonrun.c (pyrun_string, Py_CompileStringObject), Python/errors.c (_PyErr_EmitSyntaxWarning),
#         Parser/string_parser.c (warn_invalid_escape_sequence), Python/_warnings.c (warn_explicit)
"""The compiler warns on each compile, even of the same text at the same site. It gives no registry.
Only 'once' remembers an earlier compile. A filter may make a warning a SyntaxError instead."""
# ruff: noqa: S102, S307
import warnings
from typing import Literal

Action = Literal["default", "always", "once", "ignore", "error"]
actions: tuple[Action, ...] = ("default", "always", "once", "ignore", "error")
modes: tuple[Literal["exec", "eval", "single"], ...] = ("exec", "eval", "single")
expression = "1 is 1"
both = "result = 1 is 1\nword = '\\q'"
broken = "word = '\\q'\nif"


def elsewhere() -> None:
    print("other site", eval(expression, globals()))


def error(exc: SyntaxError) -> None:
    print(type(exc).__name__, exc.msg, exc.lineno, exc.offset, exc.end_lineno, exc.end_offset, exc.filename, repr(exc.text))


for action in actions:
    namespace: dict[str, object] = {"__name__": "made"}
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter(action)
        print(action)
        for _turn in range(2):
            try:
                print("eval", eval(expression, globals()))
            except SyntaxError as exc:
                error(exc)
            print("records so far", len(seen))
        try:
            elsewhere()
        except SyntaxError as exc:
            error(exc)
        try:
            exec(both, namespace)
        except SyntaxError as exc:
            error(exc)
        print("ran", "result" in namespace, "registry", "__warningregistry__" in namespace)
        for mode in modes:
            try:
                code = compile(b"\n(1 is 1, 2 is not 3)", "name.py", mode)
                print("compiled", mode, code.co_filename)
            except SyntaxError as exc:
                error(exc)
        for text in (both, broken):
            try:
                exec(compile(text, "name.py", "exec", module="owner"), namespace)
            except SyntaxError as exc:
                error(exc)
        try:
            exec("exec('nested = 5 is 5')", namespace)
        except SyntaxError as exc:
            error(exc)
        print("nested", namespace.get("nested"))
        for item in seen:
            print(item.category.__name__, str(item.message), item.filename, item.lineno, item.module)

with warnings.catch_warnings(record=True) as records:
    warnings.simplefilter("always")
    warnings.simplefilter("error", DeprecationWarning)
    exec(both, {})
    warnings.filterwarnings("error", category=SyntaxWarning, lineno=1)
    try:
        exec(both, {})
    except SyntaxError as exc:
        error(exc)
    for record in records:
        print(record.category.__name__, str(record.message), record.filename, record.lineno, record.module)
