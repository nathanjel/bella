"""The staging prototype's warning table, also used by eval1 and eval2. Only start-up modules are available here."""
import builtins
from _warnings import warn_explicit

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, NoReturn

# This file also runs at interpreter start-up, without pipeline.host.
# Bind the replay functions and their categories before program code runs.
# before_text still gives the program the live builtins dictionary.
_HOST = vars(builtins).copy()
globals()["__builtins__"] = _HOST
_ABSENT = object()


def fail(filename: str, kind: str, args: tuple[Any, ...], columns: tuple[Any, ...] | None = None) -> NoReturn:
    """The compiler may read the line from the named file. The tokenizer keeps its input line."""
    separate = len(args) == 1 and columns is not None
    if separate and columns is not None:
        line, start, end_line, end = columns
        args = (args[0], (filename, line, start, None, end_line, end))
        columns = None
    if len(args) == 2 and isinstance(args[1], tuple) and len(args[1]) == 6 and (columns or args[1][3] is None):
        _, line, start, text, end_line, end = args[1]
        try:
            with open(filename, "rb") as f:
                encoding = columns[2] if columns else None
                if encoding is None:
                    import tokenize
                    encoding, _ = tokenize.detect_encoding(f.readline)
                    f.seek(0)
                data = f.read().replace(b"\r\n", b"\n").replace(b"\r", b"\n").split(b"\n")
            if line and 0 < line <= len(data) and (line < len(data) or data[-1]):
                raw = data[line - 1] + (b"\n" if line < len(data) else b"")
                text = raw[:999].decode(encoding, "replace")
                if columns:
                    buf = text.encode().split(b"\0")[0] + b"\0"
                    start, end = (len(buf[:i].decode(errors="replace")) if i > 0 else i for i in columns[:2])
            args = (args[0], (filename, line, start, text, end_line, end))
        except (OSError, SyntaxError, UnicodeError, LookupError):
            pass
    exc = _HOST[kind](*args)
    if separate:
        exc.args = args[:1]
    raise exc


def replay(table: tuple[Any, ...], filename: str, module: Any = _ABSENT) -> None:
    for name, message, line, failure, after in table:
        category = _HOST[name]
        try:
            if module is _ABSENT:
                warn_explicit(message, category, filename, line)
            else:
                warn_explicit(message, category, filename, line, module)
        except category:
            pass
        else:
            continue
        replay(after, filename, module)
        fail(filename, *failure)


def before_text(table: tuple[Any, ...], parsed: int, failure: Any, namespace: dict[str, object]) -> None:
    if table or failure:
        dict.setdefault(namespace, "__builtins__", vars(builtins))
        for phase in (table[:parsed], table[parsed:]):
            if phase:
                replay(phase, "<string>", dict.get(namespace, "__name__", _ABSENT))
        if failure:
            fail("<string>", *failure)
