"""Review F48, RL-1081: the deviation register has two copies, the spec's section 11 (its table, and the paragraphs that add
an entry below it) and `docs/deviations.toml`, and nothing kept them in step. Each entry is in both, with the same status
(the first word of the table's status column: accepted, decided, pending) and the same lint answer (the first word of
its last column: yes, partial, no). An entry the spec adds in a paragraph (`D-nn, ...` after "Added ...") is checked for
being there only, since its status and lint are in its words; one it says ended, and not back, is in neither copy.

Run under pytest or directly: python3 -m pipeline.tests.test_register_copies
"""
from __future__ import annotations

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# where the two copies differ until the author's words change the spec's (Question 75's draft): D-08's status says lint
# flags such uses where it can see the exception's type, and its lint column says No; D-35's row, added with Question 74,
# has no status cell, so its lint answer stands in the status column
KNOWN: dict[str, tuple[str, str]] = {"D-08 lint": ("no", "yes"), "D-35 status": ("yes", "decided")}


def spec_entries() -> tuple[dict[str, tuple[str, str]], set[str]]:
    text = (ROOT / "docs" / "dialect-spec.md").read_text(encoding="utf-8")
    section = text.split("\n## 11. Deviation register\n", 1)[1].split("\n## ", 1)[0]
    rows: dict[str, tuple[str, str]] = {}
    for line in section.splitlines():
        if line.startswith("| D-"):
            cells = [cell.strip() for cell in line.strip("|").split(" | ")]
            status = re.match(r"\w+", cells[2])
            lint = re.match(r"\w+", cells[-1])
            assert status and lint, line[:80]
            rows[cells[0]] = (status.group(0).lower(), lint.group(0).lower())
    added = {m.group(1) for m in re.finditer(r"^(?:Added [^\n]*?: (D-\d\d),[^\n]*)$", section, re.MULTILINE)
             if " ended " not in m.group(0) or " and back" in m.group(0)}   # an entry ended and not back is in neither copy
    return rows, added


def test_the_two_copies_agree() -> None:
    rows, added = spec_entries()
    data = tomllib.loads((ROOT / "docs" / "deviations.toml").read_text(encoding="utf-8"))["deviations"]
    assert len(rows) >= 30 and added, (len(rows), added)
    assert set(data) == set(rows) | added, sorted(set(data) ^ (set(rows) | added))
    found: dict[str, tuple[str, str]] = {}
    for key, (status, lint) in rows.items():
        if data[key]["status"] != status:
            found[key + " status"] = (status, data[key]["status"])
        if data[key]["lint"] != lint:
            found[key + " lint"] = (lint, data[key]["lint"])
    assert found == KNOWN, found


if __name__ == "__main__":
    test_the_two_copies_agree()
    print("ok")
