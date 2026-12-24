"""Check the repository's case declarations and target drivers with all syntax checks.

Each case finding needs a declaration in the header, a side file or the table below.
Declarations describe what a case is about. Many entries leave no syntactic trace,
so a known ID needs no matching finding. Drivers must be clean.
"""

import re
import sys
import tokenize
from pathlib import Path

from . import Finding, file_error, lint
from .rules import ROOT, RULES

EXTRA_DECLARATIONS = (
    ("C-7-101_inspect_source.py", "D-12", "the case measures its own header"),
)


def sidecar_ids(directory: Path) -> dict[str, set[str]]:
    ids: dict[str, set[str]] = {}
    for path in directory.glob("*.D-*.json"):
        stem, code = path.stem.rsplit(".", 1)
        ids.setdefault(stem, set()).add(code)
    return ids


def discrepancies(source: str, findings: list[Finding], sidecars: set[str]) -> list[Finding]:
    """One declaration covers all sites of that rule in the file. An allowance diagnostic always fails."""
    declared = {code: (1, 1) for code in sidecars}
    for number, line in enumerate(source.splitlines()[:12], 1):
        if line.startswith(("# spec:", "# status:", "# expect:", "# deviation:")):
            for match in re.finditer(r"\b[DE]-\d+\b", line):
                declared[match[0]] = (number, match.start() + 1)
    problems = [f for f in findings if f.id not in declared or f.allowance_error]
    for code in declared.keys() - RULES.keys():
        problems.append(Finding(*declared[code], code, "Unknown rule ID."))
    return sorted(problems)


def check_programs(root: Path) -> int:
    case_dir = root / "conformance/cases"
    cases = sorted(case_dir.rglob("*.py"))
    drivers = sorted((root / "targets/drivers").glob("*.py"))
    sidecars = sidecar_ids(root / "conformance/expected")
    if not cases or not drivers:
        print("bella-lint requires conformance cases and target drivers", file=sys.stderr)
        return 2
    status = 0
    for paths, check_header in ((cases, True), (drivers, False)):
        for path in paths:
            name = str(path.relative_to(root))
            try:
                with tokenize.open(path) as f:
                    source = f.read()
                findings = lint(source, str(path))
            except (SyntaxError, UnicodeError, OSError) as exc:
                print(file_error(exc).format(name))
                status = 2
                continue
            if check_header:
                declared = sidecars.pop(path.stem, set()) if path.parent == case_dir else set()
                declared.update(code for case, code, _ in EXTRA_DECLARATIONS if path == case_dir / case)
                findings = discrepancies(source, findings, declared)
            for finding in findings:
                print(finding.format(name))
                status = max(status, 1)
    for stem, codes in sorted(sidecars.items()):
        for code in sorted(codes):
            print(Finding(1, 1, code, "No case for this side file.").format(f"conformance/expected/{stem}.{code}.json"))
            status = max(status, 1)
    print(f"bella-lint checked {len(cases)} case files and {len(drivers)} drivers")
    return status


if __name__ == "__main__":
    sys.exit(check_programs(ROOT))
