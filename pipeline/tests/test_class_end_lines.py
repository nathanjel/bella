"""D-54, A225. The implicit class store after a discarded choice, seen by __prepare__'s mapping."""
from pathlib import Path
from textwrap import indent

import pytest

from pipeline.tests.test_async_define import PY, legs, run

# Lines relative to the class statement. Each pair is (CPython, compiled and eval2).
# The first two paths take b=False and True. The third takes the opposite arm
# (in particular, break instead of exhaustion). In one, b itself selects the arm.
# The final number is the common line of an assignment or pass appended to the body.
type Pair = tuple[int | None, int]
LINES: dict[str, tuple[tuple[Pair, ...], int]] = {
    "one": (((None, 2), (1, 1)), 3),
    "branch": (((None, 2), (None, 2), (1, 1)), 3),
    "branchcall": (((None, 4), (None, 2), (1, 1)), 5),
    "withbranch": (((None, 3), (None, 3), (2, 2)), 4),
    "match": (((None, 3), (None, 3), (2, 2)), 4),
    "forelse": (((None, 5), (None, 3), (2, 2)), 6),
    "whileelse": (((None, 4), (None, 2), (1, 1)), 5),
    "breakwith": (((None, 6), (None, 4), (2, 2)), 7),
    "breakmatch": (((None, 6), (None, 4), (3, 3)), 7),
    "continue": (((None, 6), (None, 4), (2, 2)), 7),
    # The reduction has a bare continue. Also keep the try/finally from the grid.
    "continue-finally": (((None, 9), (None, 7), (6, 6)), 10),
}
ENDINGS = {"choice": "", "assign": "\nanswer = 42", "pass": "\npass"}


def paths(name: str) -> list[tuple[bool, bool]]:
    other = name in ("continue", "continue-finally")
    rows = [(False, other), (True, other)]
    if name != "one":
        rows.append((False, not other))
    return rows


def program() -> str:
    text = Path(__file__).with_name("class_end_lines.txt").read_text()
    header, rest = text.split("# template\n")
    template, *bodies = rest.split("# body ")
    parts = [header]
    for block in bodies:
        name, body = block.rstrip().split("\n", 1)
        for mode, tail in ENDINGS.items():
            rows = [(f"{name} {mode}", b, other, plain)
                    for b, other in paths(name) for plain in (False, True)]
            suite = indent(body + tail, " " * 12)
            loop = template.replace("[]", repr(rows))
            parts.append(loop.replace("            pass  # insert body", suite))
    return "".join(parts)


def output(side: int, *, eval1: bool = False) -> tuple[int, str, str]:
    lines = []
    for name, (choices, positioned) in LINES.items():
        for mode in ENDINGS:
            for (b, other), pair in zip(paths(name), choices, strict=True):
                key = f"{name} {mode} {b} {other}"
                line = pair[side] if mode == "choice" else positioned
                lines.append(f"{key} False {'block' if eval1 else line}")
                lines.append(f"{key} True ()")
    return 0, "\n".join(lines) + "\n", ""


def test_class_end_lines(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BELLA_ORACLE", "off")
    source = tmp_path / "prog.py"
    source.write_text(program())
    assert run([*PY, str(source)]) == output(0)
    first, second, compiled = legs(source)
    assert run(first) == output(1, eval1=True)
    assert run(second) == output(1)
    assert run(compiled) == output(1)
