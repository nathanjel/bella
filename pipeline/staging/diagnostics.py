"""A staged compile's warnings and its outcome independently of the dry run's filters (RL-414)."""
from __future__ import annotations

import ast
import io
import re
import sys
import tokenize
import warnings
from collections.abc import Callable
from typing import Any, BinaryIO

# The program may replace the warnings module or its hooks. Once its module bodies have finished, restore the
# tool's own machinery for the probes. Like the dry run's standard streams, these are private to the subprocess.
_warning_hooks = vars(warnings).copy()


def restore_recorder() -> None:
    sys.modules["warnings"] = warnings
    vars(warnings).update(_warning_hooks)
    # Reimporting warnings redirects _py_warnings._wm, used by simplefilter and showwarning.
    warnings._set_module(warnings)  # type: ignore[attr-defined]


# The class, args and, for a parser error that reads a source file, the two byte offsets it uses on that line.
# PyErr_RangedSyntaxLocationObject sets four fields separately on an exception with only one argument.
type Failure = tuple[str, tuple[Any, ...], tuple[int, int, str | None] | tuple[int | None, ...] | None]
type Table = tuple[tuple[str, str, int, Failure, Table], ...]


def _parser_encoding(source: str | bytes) -> str | None:
    """_PyTokenizer_FromUTF8 sets utf-8. _PyTokenizer_FromString leaves the encoding unset without a BOM or
    cookie, in which case _PyErr_ProgramDecodedTextObject asks the named file for its own encoding."""
    if isinstance(source, str) or source.startswith(b"\xef\xbb\xbf"):
        return "utf-8"
    encoding, lines = tokenize.detect_encoding(io.BytesIO(source).readline)
    return encoding if any(re.match(rb"^[ \t\f]*#.*?coding[:=][ \t]*[-\w.]+", line) for line in lines) else None


def recorded(source: str | bytes, filename: str, mode: str, flags: int, optimize: int, feature_version: int,
             compiler: Callable[..., Any] = compile, scratch: BinaryIO | None = None) -> tuple[tuple[Any, ...], Table]:
    """Compile under 'always', then have the host turn each warning in turn into an error. Raising the warning at
    showwarning lets even identical warnings on the same line be told apart. The compiler supplies the exception's
    own words, range and text. A parser error can still be followed by tokenizer warnings of the rest of the text
    (_PyPegen_tokenize_full_source_to_check_for_errors), with their own error outcomes."""
    def run(errors: tuple[int, ...], path: str) -> tuple[tuple[Any, ...], list[tuple[str, str, int]]]:
        seen: list[tuple[str, str, int]] = []

        def show(message: Warning | str, category: type[Warning], filename: str, lineno: int, *args: Any, **kw: Any) -> None:
            seen.append((category.__name__, str(message), lineno))
            if len(seen) - 1 in errors:
                assert isinstance(message, Warning)
                raise message

        with warnings.catch_warnings(module=warnings):
            warnings.simplefilter("always")
            warnings.showwarning = show
            try:
                code = compiler(source, path, mode, flags, True, optimize, _feature_version=feature_version)
            except Exception as exc:
                if isinstance(exc, SyntaxError) and len(exc.args) == 1 and exc.lineno is not None:
                    return ("raises", type(exc).__name__, exc.args, (exc.lineno, exc.offset, exc.end_lineno, exc.end_offset)), seen
                return ("raises", type(exc).__name__, exc.args), seen
            return ("code", code), seen

    def failure(errors: tuple[int, ...], outcome: tuple[Any, ...]) -> Failure:
        """Ask for the error without a file first. The code generator then gives None for text. For an exec
        parser error CPython tries the named file before the string, converting byte offsets against whichever
        line it finds. A second probe on an ASCII line gives those offsets even for a non-ASCII text, and tells
        these errors from the tokenizer's (which always use the string). err_programtext takes at most 999 bytes."""
        if len(outcome) == 4:
            return outcome[1], outcome[2], outcome[3]
        kind, args = outcome[1:]
        columns = None
        if len(args) == 2 and isinstance(args[1], tuple) and len(args[1]) == 6:
            _, line, start, text, end_line, end = args[1]
            args = (args[0], (filename, line, start, text, end_line, end))
            if mode == "exec" and scratch is not None and text is not None and line and line > 0:
                marker = ("#" if text != "#" * 999 else "!") * 999
                scratch.seek(0)
                scratch.write(b"\n" * (line - 1) + marker.encode())
                scratch.flush()
                probe, _ = run(errors, scratch.name)
                if probe[0] == "raises" and probe[1] == kind and probe[2][1][3] == marker:
                    columns = probe[2][1][2], probe[2][1][5], _parser_encoding(source)
        return kind, args, columns

    missing = scratch.name + "/source" if scratch is not None else filename

    def rows(seen: list[tuple[str, str, int]], errors: tuple[int, ...]) -> Table:
        result = []
        for index in range(errors[-1] + 1 if errors else 0, len(seen)):
            selected = (*errors, index)
            outcome, trace = run(selected, missing)
            if trace[:index + 1] != seen[:index + 1] or outcome[0] != "raises":
                raise RuntimeError(f"{filename}: the compiler's warning {index + 1} could not be reproduced as an error")
            result.append((*seen[index], failure(selected, outcome), rows(trace, selected)))
        return tuple(result)

    outcome, seen = run((), filename)
    if seen and outcome[0] == "raises":
        outcome = ("raises", *failure((), run((), missing)[0]))
    return outcome, rows(seen, ())


def parser_count(source: str | bytes, mode: str, flags: int, compiler: Callable[..., Any]) -> int:
    """pyrun_string and run_mod take __name__ separately. The AST-only compile gives just the parser's prefix."""
    with warnings.catch_warnings(module=warnings, record=True) as seen:
        warnings.simplefilter("always")
        try:
            compiler(source, "<string>", mode, flags | ast.PyCF_ONLY_AST, True)
        except SyntaxError:
            pass
    return len(seen)
