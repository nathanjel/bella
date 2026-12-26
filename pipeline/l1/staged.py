"""Staged texts under eval1 (Gate 0 task 4, step B; docs/staging.md).

The staging dry run records every text a module body hands to exec, eval or compile, keyed
by the function that makes the call (`module:qualname`), the operation and the source as given;
the replay model (pipeline/staging/boot/sitecustomize.py) runs the code CPython compiled from
them. eval1 runs the same texts as L1: each is lowered through the frontend before the program
starts (decision P-1: the whole closure is compiled ahead), in the caller's __future__ context,
with the builtins' preprocessing (eval strips leading spaces and tabs; bytes are decoded by
their PEP 263 declaration). At runtime a call finds its text by the replay's key; a text the
dry run did not record, a refused function's call, and the manifest's [unsupported]
functions stop the program, as in the replay.
"""
from __future__ import annotations

import __future__
import contextlib
import io
import marshal
import sys
import tokenize
import warnings
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from pipeline.l1 import grammar as L
from pipeline.l1.frontend import lower
from pipeline.staging.boot._staged_warnings import before_text, fail, replay
from pipeline.l1.wf import WellFormednessError, check

_FUTURE_MASK = 0x3FE0000
_FEATURES = {name: getattr(__future__, name).compiler_flag for name in __future__.all_feature_names}


def features(flags: int) -> frozenset[str]:
    """The __future__ features a code object's flags carry."""
    return frozenset(name for name, flag in _FEATURES.items() if flags & flag)


def flags_of(names: frozenset[str]) -> int:
    out = 0
    for name in names:
        out |= _FEATURES.get(name, 0)
    return out & _FUTURE_MASK


def source_text(kind: str, source: str | bytes) -> str:
    """What exec, eval or compile compiles: bytes decoded by their declaration (PEP 263), and
    eval's leading spaces and tabs stripped."""
    if isinstance(source, bytes):
        encoding, _ = tokenize.detect_encoding(io.BytesIO(source).readline)
        text = source.decode(encoding)
        if text.startswith("﻿"):
            text = text[1:]
    else:
        text = source
    return text.lstrip(" \t") if kind == "eval" else text


@contextlib.contextmanager
def compilers_own_warnings() -> Iterator[None]:
    """For the span of a host compile, the compiler's own `warnings` module where the host's C looks for the filters
    (`sys.modules`). The launcher gives the program another module object than the compiler's (pipeline/l1/run.py),
    and the texts are lowered at the program's first staged call: a filter set on the compiler's module alone would
    not reach the warnings the host's compiler gives, and they would go to the program, to its recorder if it has one
    (C-8-33). The program's module and the filters' version are left as they are."""
    absent = object()
    held = sys.modules.get("warnings", absent)
    sys.modules["warnings"] = warnings
    try:
        yield
    finally:
        if held is absent:
            sys.modules.pop("warnings", None)
        else:
            sys.modules["warnings"] = held  # type: ignore[assignment]


class Staged:
    def __init__(self, artefacts: list[Path]) -> None:
        self.texts: dict[tuple[str, str, str | bytes], tuple[int, L.Module | str]] = {}
        self.diagnostics: dict[tuple[Any, ...], Any] = {}
        self.parsed: dict[tuple[Any, ...], int] = {}
        self.failures: dict[tuple[Any, ...], Any] = {}
        self.compiled: dict[tuple[Any, ...], tuple[Any, ...]] = {}
        self.code_texts: dict[int, tuple[Any, L.Module | str]] = {}     # id(code) -> (code, lowered)
        self.refused: dict[str, str] = {}
        self.unstaged: dict[str, str] = {}
        self.unsupported: dict[str, set[str]] = {}
        for path in artefacts:
            with open(path, "rb") as f:
                data = marshal.load(f)
            self.diagnostics.update(data["warnings"])
            self.failures.update(data["failures"])
            self.parsed.update(data["parsed"])
            for key, (_code, flags) in data["texts"].items():
                site, kind, source = key
                self.texts[key] = (flags, "" if key in self.failures else self._lower(kind, source, flags))
            for key, outcome in data["compiled"].items():
                self.compiled[key] = outcome
                if outcome[0] == "code":
                    _site, _, source, _filename, mode, flags, *_ = key
                    self.code_texts[id(outcome[1])] = (outcome[1], self._lower(mode, source, flags))
            self.refused.update(data["refused"])
            self.refused.update(data["entry_stops"])
            self.unstaged.update(data["unstaged"])
            for module, functions in data["unsupported"].items():
                self.unsupported.setdefault(module, set()).update(functions)

    @staticmethod
    def _lower(kind: str, source: str | bytes, flags: int) -> L.Module | str:
        """The text as L1, or why it does not lower (a refusal when it is reached)."""
        try:
            with compilers_own_warnings(), warnings.catch_warnings():
                warnings.simplefilter("ignore", SyntaxWarning)   # given at the call
                module = lower(source_text(kind, source), "<string>", mode=kind, inherit_future=features(flags))
            check(module, frozenset({"__file__"}), strict=False)
            return module
        except (L.Unsupported, L.DialectError, SyntaxError, WellFormednessError) as exc:
            return f"{type(exc).__name__}: {exc}"

    def not_staged(self, what: str) -> str:
        """The refusal of a text the dry run did not stage, with where the program's dry run was ended early if it was (its
        module body's effects on the world are refused at build time, review F17 #7: the artefact's "*" row)."""
        confined = self.unstaged.get("*")
        return f"{what}; {confined}" if confined else what

    def compile_outcome(self, key: tuple[Any, ...]) -> tuple[Any, ...] | None:
        if key in self.diagnostics:
            module = key[7]
            replay(self.diagnostics[key], key[3], *(() if module is None else (module,)))
            if self.compiled[key][0] == "raises":
                fail(key[3], *self.compiled[key][1:])
        return self.compiled.get(key)

    def text(self, site: str, kind: str, source: str | bytes, caller_flags: int, namespace: dict[str, object]) -> L.Module:
        if site in self.refused:
            raise L.Refused(self.refused[site])
        entry = self.texts.get((site, kind, source))
        if entry is None:
            raise L.Refused(self.unstaged.get(site) or self.not_staged(f"E-01: {kind} at {site} of a text the dry run did not stage (spec section 8)"))
        flags, lowered = entry
        if flags != caller_flags:
            raise L.Refused(f"E-01: {kind} at {site}: the caller's __future__ flags differ from the staged code's")
        key = (site, kind, source)
        before_text(self.diagnostics.get(key, ()), self.parsed.get(key, 0), self.failures.get(key), namespace)
        if isinstance(lowered, str):
            raise L.Refused(f"{kind} at {site}: the staged text does not lower yet: {lowered}")
        return lowered

    def code(self, code: Any, kind: str, site: str) -> L.Module:
        entry = self.code_texts.get(id(code))
        if entry is None or entry[0] is not code:
            raise L.Refused(f"E-01: {kind} of a code object at {site}")
        if isinstance(entry[1], str):
            raise L.Refused(f"{kind} at {site}: the staged text does not lower yet: {entry[1]}")
        return entry[1]
