"""RL-1424. Compare the public fields of the emitted Code initializers with the host."""
from __future__ import annotations

import json
from pathlib import Path
from types import CodeType
from typing import Any

from pipeline import build


def test_genexpr_code() -> None:
    source = Path(__file__).with_name("genexpr_code.txt").read_text()
    filename = "genexpr_code.py"
    host = compile(source, filename, "exec", dont_inherit=True)
    ns: dict[str, Any] = {}
    exec(host, ns)  # noqa: S102 -- CPython reference
    cpp = build.to_cpp(source, filename, "bella::m_main")
    # These ASCII fixtures contain only quoted identifiers, integers, booleans,
    # null docstrings and vectors in the record initializers.
    records = []
    for line in cpp.splitlines():
        if line.startswith("static const rt::Code "):
            fields = line[line.index("{"):-1].replace("{", "[").replace("}", "]").replace("nullptr", "null")
            records.append(json.loads(fields))
    assert not any(isinstance(c, CodeType) and c.co_name in ("<listcomp>", "<setcomp>", "<dictcomp>")
                   for c in host.co_consts)
    assert sum(not row[11] and row[15] for row in records) == 3  # inlined helpers have no public code
    visible = [row for row in records if row[11] and row[0] not in ("<module>", "C", "capture")]
    for code, row in zip(ns["codes"], visible, strict=True):
        assert row[:7] == [code.co_name, code.co_qualname, code.co_filename, code.co_firstlineno,
                           code.co_argcount, code.co_posonlyargcount, code.co_kwonlyargcount]
        assert len(row[9]) == code.co_nlocals
        assert tuple(row[9]) == code.co_varnames
        assert tuple(row[12]) == code.co_cellvars
        assert tuple(row[13]) == code.co_freevars
        assert row[14] == code.co_flags
