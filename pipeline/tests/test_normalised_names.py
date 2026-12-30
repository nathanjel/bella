"""Names accepted as identifiers before NFKC, including keywords after it."""

import keyword
import tempfile
from pathlib import Path

import pytest

from pipeline.l1.frontend import lower
from pipeline.tests.test_special_lookup import run

HERE = Path(__file__).resolve().parent
FORMS, EXTRA = (HERE / "normalised_names.txt").read_text(encoding="utf-8").split("# additional\n")
ADDITIONAL, COLLISION = EXTRA.split("# g36\n")
NAMES = ("if", "for", "class", "None", "True", "match", "type", "case", "_", "len")


def _wide(name: str) -> str:
    # FULLWIDTH LOW LINE cannot start an identifier. Plain _ is a wildcard in a pattern.
    return "_" if name == "_" else "".join(chr(ord(c) + 0xFEE0) for c in name)


def _program() -> str:
    rows = []
    for block in FORMS.split("# ")[1:]:
        label, template = block.split("\n", 1)
        for name in NAMES:
            source = template.replace("NAME", _wide(name)).replace("KEY", name)
            if name in ("None", "True") and label != "kwargs":
                # Both evaluators enter the same parser. 3.15.2 rejects these even
                # as parameters or attributes, before a host translation is made.
                with pytest.raises(ValueError):
                    compile(source, "<row>", "exec")
                with pytest.raises(ValueError):
                    lower(source, "<row>")
                continue
            if label == "capture" and name == "_":
                source = "_ = 0\n" + source
            rows.append(f"print('{label}', '{name}', end=' ')\n{source}")
    assert len(rows) == 154
    # Exercise every other keyword as both a host local and a factory identifier.
    for name in (*keyword.kwlist, *keyword.softkwlist):
        if name not in NAMES and name != "False":
            token = _wide(name)
            rows.append(f"def f({token}): return {token}\ntype {token} = int\nprint(f({token}={token}.__name__))\n")
    return "".join(rows) + ADDITIONAL


def test_normalised_names() -> None:
    with tempfile.TemporaryDirectory() as folder:
        program = Path(folder) / "names.py"
        program.write_text(_program(), encoding="utf-8")
        want = run(program, 0)
        for level in (1, 2):
            assert run(program, level) == want
        # A235 g36. L2 installs the real closure for STRING as well as VALUE.
        program.write_text(COLLISION, encoding="utf-8")
        assert run(program, 2) == run(program, 0)


if __name__ == "__main__":
    test_normalised_names()
