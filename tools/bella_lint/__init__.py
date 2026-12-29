"""Lint a module without importing it, running it or doing a staging dry run."""

import ast
import io
import re
import tokenize
import warnings
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from pipeline.exclusions import BUILT_IN, excluded_uses
from pipeline.l1.frontend import _BuiltinsBinding

from .checks import Checks
from .rules import RULES


@dataclass(frozen=True, order=True)
class Finding:
    line: int
    col: int
    id: str
    message: str
    allowance_error: bool = False
    target: str = ""  # Distinguish D-68 findings for different names at one comprehension.

    def format(self, filename: str) -> str:
        return f"{filename}:{self.line}:{self.col}: {self.id}: {self.message}"


def file_error(exc: SyntaxError | UnicodeError | OSError) -> Finding:
    if isinstance(exc, SyntaxError):
        return Finding(exc.lineno or 1, exc.offset or 1, type(exc).__name__, exc.msg)
    return Finding(1, 1, type(exc).__name__, str(exc))


def lint(source: str, filename: str, *, lean: bool = False, syntax_warnings_off: bool = False,
         select: set[str] | None = None, ignore: frozenset[str] = frozenset()) -> list[Finding]:
    """Report one-based character columns. SyntaxError is left to the command-line driver."""
    selected = (RULES.keys() if select is None else select) - ignore
    lines = source.split("\n")
    found: set[Finding] = set()
    directory = Path(filename).parent

    @cache
    def library(module: str) -> bool:
        # Without the build's closure, respect local modules beside the input.
        top = module.partition(".")[0]
        return top in BUILT_IN or not ((directory / f"{top}.py").is_file()
                                       or (directory / top / "__init__.py").is_file())

    def report(line: int, offset: int, code: str, message: str = "", target: str = "") -> None:
        if code in selected:
            col = 1 + len(lines[line - 1].encode()[:offset].decode())
            found.add(Finding(line, col, code, message or RULES[code].message, target=target))

    def emit(node: ast.AST, code: str, message: str = "", target: str = "") -> None:
        assert isinstance(node, (ast.stmt, ast.expr, ast.alias, ast.keyword, ast.excepthandler, ast.pattern))
        report(node.lineno, node.col_offset, code, message, target)

    class Builtins(_BuiltinsBinding):
        def refuse(self, node: ast.AST, how: str) -> None:
            emit(node, "E-06")

    # ast.parse accepts e.g. 'return' at module scope. Ask the pinned compiler too.
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", SyntaxWarning)
        compile(source, filename, "exec", dont_inherit=True, optimize=0)
        diagnostics = list(caught)
        warnings.simplefilter("ignore", SyntaxWarning)
        tree = ast.parse(source, filename)
        for use in excluded_uses(source, filename, library, library):
            if use.stops:
                report(use.line, use.col, use.id, f"Bella excludes {use.what}.")
            else:
                report(use.line, use.col, use.id, f"{use.what} raises ModuleNotFoundError in Bella.")

    for warning in diagnostics:
        if warning.category is not SyntaxWarning:
            continue
        if syntax_warnings_off:
            report(warning.lineno, 0, "D-29")
        if re.fullmatch("'(return|break|continue)' in a 'finally' block", str(warning.message)):
            for node in ast.walk(tree):
                if isinstance(node, (ast.Return, ast.Break, ast.Continue)) and node.lineno == warning.lineno:
                    emit(node, "D-10")

    Builtins().visit(tree)
    Checks(tree, library, emit, lean).run(tree, source)

    allowed: set[tuple[int, str]] = set()
    unused = []
    with warnings.catch_warnings():
        # 3.15's tokenizer also warns on invalid escapes before an f-string field.
        warnings.simplefilter("ignore", SyntaxWarning)
        comments = [t for t in tokenize.generate_tokens(io.StringIO(source).readline) if t.type == tokenize.COMMENT]
    for token in comments:
        match = re.fullmatch(r"#\s*bella:\s*allow\s+([DE]-\d+)\s*", token.string)
        if match:
            code = match[1]
            line, col = token.start
            if code not in RULES:
                unused.append(Finding(line, col + 1, code, "Unknown bella allow id.", allowance_error=True))
            elif code in selected:
                allowed.add((line, code))
                if not any(f.line == line and f.id == code for f in found):
                    unused.append(Finding(line, col + 1, code, "Unused bella allow comment.", allowance_error=True))
    return sorted([f for f in found if (f.line, f.id) not in allowed] + unused)
