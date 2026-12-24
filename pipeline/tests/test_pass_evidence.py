"""The final round's D2: every registered pass's status past "stated" names its evidence, and each piece of it exists: a test
module, a conformance case by its clause id, or a make target.

Run under pytest or directly: python3 -m pipeline.tests.test_pass_evidence
"""
from __future__ import annotations

import re
from pathlib import Path

import pipeline.backend.sequence_end  # noqa: F401  # registers sequence-end
import pipeline.l1.frontend  # noqa: F401  # registers the L0 passes and to-l1
import pipeline.l2.bound  # noqa: F401  # registers bound
import pipeline.l2.lifetimes  # noqa: F401  # registers lifetimes
import pipeline.l2.lower  # noqa: F401  # registers to-anf
import pipeline.l2.views  # noqa: F401  # registers views
import pipeline.l3.lower  # noqa: F401  # registers typed-bodies
import pipeline.l4.unit  # noqa: F401  # registers unit
import pipeline.l4.control  # noqa: F401  # registers control
import pipeline.l4.joins  # noqa: F401  # registers joins
import pipeline.l4.operations  # noqa: F401  # registers operations
import pipeline.l4.layout  # noqa: F401  # registers layout
import pipeline.l4.lower  # noqa: F401  # registers typed-cpp
from pipeline.passes.spec import REGISTRY

ROOT = Path(__file__).resolve().parents[2]


def test_every_pass_names_evidence_that_exists() -> None:
    targets = set(re.findall(r"^([A-Za-z0-9_-]+):", (ROOT / "Makefile").read_text(encoding="utf-8"), re.MULTILINE))
    cases = {p.name.split("_", 1)[0] for p in (ROOT / "conformance" / "cases").glob("C-*.py")}
    wrong = []
    assert len(REGISTRY) >= 22, len(REGISTRY)
    for name, registered in sorted(REGISTRY.items()):
        spec = registered.spec
        wrong += [f"{name}: {problem}" for problem in spec.complete()]
        for item in spec.evidence:
            if item.startswith("make "):
                ok = item[5:] in targets
            elif item.startswith("conformance/cases/"):
                ok = item.removeprefix("conformance/cases/") in cases
            else:
                ok = (ROOT / item).is_file()
            if not ok:
                wrong.append(f"{name}: no such evidence: {item}")
    assert not wrong, "\n".join(wrong)


if __name__ == "__main__":
    test_every_pass_names_evidence_that_exists()
    print("ok")
