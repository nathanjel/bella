"""Compare executed requests to live scanner sites, including known misses (A132 and A136)."""

import json
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytest

from tools import closure
from tools.tests.closure_cases import Case, additional_probes, cases, neighbours, reductions

MANIFEST = closure.Manifest.load(closure.REPO / "manifest.toml")
HOOK = Path(__file__).with_name("closure_hook.py")
CASES = cases() + neighbours() + reductions() + additional_probes()
CHUNK = 32
type Site = tuple[int, str]

# Compare exact sets, including the package prefix. A fixed miss must leave
# this table, and a new miss in a listed program must still fail.
# Another module writes the fact, cache or exports.
WINDOWS = {(45, "asyncio"), (45, "asyncio.windows_events")}
EXPECTED: dict[str, tuple[set[Site], str]] = {
    "star-getattr-side": ({(3, "math")}, "the sibling's __getattr__ writes sys.platform"),
    "min-g1effect": ({(3, "math")}, "the sibling writes sys.platform during import"),
    "cross-platform": ({(2, "math")}, "the driver writes sys.platform"),
    "cross-impl": ({(2, "math")}, "the driver writes sys.implementation.name"),
    "cross-omitted": ({(3, "math")}, "the driver supplies nt before the probe"),
    "cross-flag": ({(4, "math")}, "the driver supplies nt before flag inference"),
    "cross-star": ({(3, "math")}, "the driver substitutes asyncio.peer"),
    "installed-cache-attempt": (WINDOWS, "the driver substitutes asyncio.threads"),
    "installed-cache-ok": (WINDOWS, "the driver substitutes threads and windows_events"),
}


# Review inputs with one same-module reflective write or a value carried
# through an alias. The line numbers are part of the oracle, independent of
# the source generator and of the scanner.
REFLECTION = "reflective write in the same module"
ALIAS = "alias the scanner does not follow"
for fact in ("platform", "os"):
    for form, line, reason in (
        ("parameter", 4, ALIAS),
        ("unpacked", 5, ALIAS),
        ("setter_alias", 4, ALIAS),
        ("setter_unpack", 3, REFLECTION),
        ("dunder", 3, REFLECTION),
        ("dictalias", 4, ALIAS),
        ("update", 3, REFLECTION),
        ("item", 3, REFLECTION),
        ("comprehension", 3, ALIAS),
        ("inner_import", 7, ALIAS),
        ("match", 4, ALIAS),
        ("rebind-globals", 5, REFLECTION),
    ):
        for scope, offset in (("top", 0), ("class", 1), ("function", 1), ("loop", 1), ("guarded", 2)):
            EXPECTED[f"{fact}-{form}-{scope}"] = ({(line + offset, "math")}, reason)

for tag, line in {
    "min-g1": 3, "min-setter": 3,
    "G2-41": 3, "G2-42": 4, "G2-43": 4, "G2-44": 4, "G2-45": 4, "G2-46": 4, "G2-47": 4,
    "namespace": 4, "namespace-star": 3, "namespace-membership": 5, "dict": 4, "self-alias": 3,
    "G1-0": 3, "G1-1": 3, "G1-2": 3, "G1-3": 3, "G1-4": 3, "G1-5": 3,
    "G1-8": 3, "G1-9": 7, "G1-12": 7, "G1-13": 6, "G1-14": 3, "G1-19": 3, "G1-21": 3,
}.items():
    EXPECTED[tag] = ({(line, "math")}, REFLECTION)

for tag, line in {
    "G2-40": 4, "G11-24": 2, "plain": 6, "plain-global": 9, "namespace-alias": 4, "fresh-plain": 6,
    "G1-6": 5, "G1-7": 4, "G1-11": 8, "G1-15": 4, "G1-16": 4, "G1-17": 4, "G1-18": 4,
}.items():
    EXPECTED[tag] = ({(line, "math")}, ALIAS)

for tag, line in {
    "G7-08": 5, "G7-13": 4, "G7-20": 6, "G7-21": 5, "G7-22": 4, "G7-24": 5, "G7-26": 7,
    "G7-28": 10, "G7-30": 5,
}.items():
    EXPECTED[tag] = ({(line, "sys")}, ALIAS)

for tag, line in {
    "G7-17": 4, "G7-18": 5, "G7-19": 5, "G7-23": 5, "G7-29": 5, "G7-31": 4, "G7-32": 4,
    "G7-33": 4, "G7-34": 5,
}.items():
    EXPECTED[tag] = ({(line, "sys")}, REFLECTION)


def _write(root: Path, case: Case) -> tuple[str, Path]:
    root.mkdir()
    if case.real:
        name, path = "asyncio", closure.STDLIB_DIR / "asyncio" / "__init__.py"
    elif case.peer is None:
        name = "victim" if case.driver else "ntpath"
        path = root / f"{name}.py"
    else:
        name = "asyncio"
        if case.tag == "star-unpinned" or case.tag.startswith(("scope-other", "scope-wrongname")):
            name = "otherpkg"
        package = root / ("asyncio" if case.tag.startswith("scope-wrongname") else name)
        package.mkdir()
        path = package / "__init__.py"
        if case.tag.startswith("scope-child"):
            name = "asyncio.child"
            path.write_text("")
            path = package / "child.py"
        (package / "peer.py").write_text(case.peer + "\n")
        if case.tag.startswith("exports-"):
            (package / "leaf.py").write_text(
                "names=('x',)\n__all__=('__all__', 'x')\nx=True\ndef publish(d): d['__all__']=names\n"
            )
    if not case.real:
        path.write_text(case.code)
    if case.driver:
        (root / "driver.py").write_text(case.driver + "\n")
    return name, path


def _check(root: Path, case: Case) -> str | None:
    name, path = _write(root, case)
    platform = MANIFEST.platform
    if case.impl:
        platform = replace(platform, facts=platform.facts | {"sys.implementation.name": "cpython"})
    omitted = MANIFEST.omissions["ntpath"] if name in ("victim", "ntpath") else set()
    substitute = case.peer is not None and not case.tag.startswith("scope-offpath")
    with patch.object(closure, "STDLIB_DIR", root if substitute else closure.STDLIB_DIR):
        scan = closure.scan_module(name, str(path), platform, omitted=omitted)
    proc = subprocess.run(
        [sys.executable, "-B", "-P", "-s", HOOK, path, name, root, "driver" if case.driver else ""],
        env=os.environ | {"PYTHONHASHSEED": "0"},
        text=True,
        capture_output=True,
        timeout=30,
    )
    assert proc.returncode == 0, (case.tag, proc.stderr)
    events, status = json.loads(proc.stdout)
    # Two __cached__ controls and bare __annotations__ raise before importing.
    if not events and status != "ok":
        assert status == "NameError" and case.tag in ("G6-02", "G6-03", "G11-36"), (case.tag, status)
    # The replacement probes must also reach the supplied importer.
    if "lambda *a: 1" in case.code:
        assert {"nt", "math"} <= {target for _, target in events}, case.tag
    live = {(e.line, e.target) for e in scan.edges if e.cls != closure.DEAD}
    missing = {(line, target) for line, target in events} - live
    expected, reason = EXPECTED.get(case.tag, (set(), ""))
    if missing != expected or status not in {
        "ok",
        "ImportError",
        "ModuleNotFoundError",
        "NameError",
        "TypeError",
        "AttributeError",
    }:
        return (
            f"{root.name} {case.tag} ({status}) missed {sorted(missing)}, "
            f"expected {sorted(expected)} {reason}\n{case.code}"
        )
    return None


@pytest.mark.parametrize("start", range(0, len(CASES), CHUNK))
def test_executed_imports_are_live(tmp_path: Path, start: int) -> None:
    assert sys.implementation.name == "cpython" and sys.version.split()[0] == MANIFEST.python
    assert len(CASES) == 2061 + 385 + 30 + 53
    tags = {case.tag for case in CASES}
    assert len(tags) == len(CASES)
    assert EXPECTED.keys() <= tags
    failures = []
    for i, case in enumerate(CASES[start : start + CHUNK], start):
        failure = _check(tmp_path / f"{i:04d}", case)
        if failure:
            failures.append(failure)
    assert not failures, "\n".join(failures)
