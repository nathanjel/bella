#!/usr/bin/env python3
"""CPython's own test_decimal with runtime/prelude/_decimal.py standing for the C module (the author's permission,
2026-12-03): the tests' C side is the prelude as fill_in_python leaves it (harness.load_prelude), the P side CPython's
_pydecimal. The pinned interpreter ships no `test` package, so the directory given holds the 3.15.2 tree's `test`
(a link to its Lib/test); it goes last on the path, so the rest of the standard library is the interpreter's own.

    python3 -I tools/decimal/run_test_decimal.py DIR [unittest arguments: -k pattern, a test name, ...]

What differs between a Python stand-in and a C type under CPython (sizes, a C function's introspection) shows here and
is no defect of the prelude; tools/decimal/harness.py's probes and the compiled cases settle those. The run of 2026-12-03
(731 tests, 9 skipped as under CPython) fails these alone, each checked compiled (docs/DECISIONS.md): CWhitebox's
test_c_immutable_types (4) and CContextAPItests' test__clamp and CheckAttributes' test_context_attributes (a Python class is
mutable and shows its slots), CCoverage's test_implicit_context (`pow(10, 2, Decimal(7))` needs the C type's nb_power, which a
Python class lacks; compiled, case C-7-106), and SignatureTest's two (inspect.signature of a built-in: E-01, and built-in
functions' __text_signature__, which the runtime does not have yet).
"""
from __future__ import annotations

import importlib.abc
import importlib.machinery
import sys
import types
import unittest
from pathlib import Path
from typing import TYPE_CHECKING

sys.path.insert(0, str(Path(__file__).resolve().parent))

if TYPE_CHECKING:                                # mypy reads this directory as the package tools.decimal
    from tools.decimal import harness
else:
    import harness


class PreludeFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """`_decimal` is the prelude, made anew at each import (import_fresh_module drops it from sys.modules first)."""

    def find_spec(self, fullname: str, path: object = None, target: object = None) -> importlib.machinery.ModuleSpec | None:
        if fullname != "_decimal":
            return None
        return importlib.machinery.ModuleSpec(fullname, self, origin=str(harness.PRELUDE))

    def create_module(self, spec: importlib.machinery.ModuleSpec) -> types.ModuleType:
        return harness.load_prelude()

    def exec_module(self, module: types.ModuleType) -> None:
        return None


def main(argv: list[str]) -> int:
    if not argv or not (Path(argv[0]) / "test" / "test_decimal.py").is_file():
        print(__doc__)
        return 2
    sys.path.append(str(Path(argv[0]).resolve()))
    sys.modules.pop("_decimal", None)
    sys.modules.pop("decimal", None)
    sys.meta_path.insert(0, PreludeFinder())
    import decimal
    assert type(decimal.Decimal).__name__ == "type" and decimal.Decimal.__module__ == "decimal"
    assert "_bella_mpd" in sys.modules, "the prelude did not stand for _decimal"
    result = unittest.main(module="test.test_decimal", argv=["test_decimal", *argv[1:]], exit=False, verbosity=2)
    return 0 if result.result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
