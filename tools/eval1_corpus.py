#!/usr/bin/env python3
"""The conformance corpus under eval1 (Gate 0 task 4): a regression guard while L1 grows.

    python tools/eval1_corpus.py            check: every case of the baseline passes
    python tools/eval1_corpus.py --update   write the baseline from this run
    python tools/eval1_corpus.py --level 2  the same through L2 and eval2 (conformance/eval2-baseline.txt)
    python tools/eval1_corpus.py --level c  compiled through L2 into C++ (conformance/evalc-baseline.txt)

Runs `conformance/harness.py check` with pipeline/l1/run.py as the runner (the standard library
the host's, the program's own modules eval1's). The baseline, conformance/eval1-baseline.txt,
lists the cases that pass; a listed case that fails is a regression and fails the check; a case
that passes and is not listed is reported, to be added with --update. --update writes only from
a complete run, one with a result for every case of the corpus: a harness that stopped early
would otherwise become the baseline (review 2026-11-02, A7). The compiled level's baseline is the
exact build's: with BELLA_FIDELITY=lean in the environment the cases are built lean (pipeline/build.py
reads it), the summary says so, and --update is refused. The same holds for BELLA_SYNTAX_WARNINGS=off,
under which no case gives the compiler's warnings of its own text (C-8-19 fails there, by design).

At level 2 the run is also the census of the oracle's types (phase 2's C1; the author's answer A to point 4, 2026-12-09): eval2's
checking mode in its report form (BELLA_CHECK_TYPES=report) lists each place where a value falls outside the type mypy claims for
its expression (pipeline/typevocab.py `admits`), into the file BELLA_TYPES_REPORT names, not the program's stderr. The
places are held to conformance/types-baseline.txt: a new one fails the check, until it is fixed (a type carried to the wrong
value) or recorded with --update as a claim that does not hold (an ignore, a stub, a descriptor); one gone is reported.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "conformance" / "eval1-baseline.txt"
CASES = ROOT / "conformance" / "cases"
TYPES_BASELINE = ROOT / "conformance" / "types-baseline.txt"


def baseline_path(level: int | str) -> Path:
    return BASELINE if level == 1 else ROOT / "conformance" / f"eval{level}-baseline.txt"


def fidelity(level: int | str) -> str:
    """Which build the compiled level runs: pipeline/build.py reads BELLA_FIDELITY when the harness starts it (an empty
    value is none). The evaluators have no such choice."""
    return (os.environ.get("BELLA_FIDELITY") or "exact") if level == "c" else "exact"


def syntax_warnings(level: int | str) -> str:
    """Whether the compiled level's programs give the compiler's warnings of their text at each start: pipeline/build.py
    reads BELLA_SYNTAX_WARNINGS as it reads the fidelity (an empty value is none)."""
    return (os.environ.get("BELLA_SYNTAX_WARNINGS") or "on") if level == "c" else "on"


def prebuild() -> None:
    """Compile each case before the harness runs it: a closure takes longer than a case's time limit the first time. The
    first case builds alone with every job (the runtime library is every build's first need, and takes them all); the rest
    build a few at once, the jobs (BELLA_JOBS, else the CPUs) shared among them so that no more compilers run than before,
    each unit made by one build while the others that need it wait for it (pipeline/build.py, _UnitLock): a build's own
    work in Python, lowering and staging, no longer waits for the one before. A case that does not build fails when the
    harness runs it, with the build's own words."""
    cases = [case for case in sorted(CASES.glob("*.py")) if case.name[0] in "CX"]
    jobs = max(1, int(os.environ.get("BELLA_JOBS") or os.cpu_count() or 1))
    workers = max(1, min(4, jobs // 2))
    shared = {**os.environ, "BELLA_JOBS": str(max(1, jobs // workers))}

    def one(case: Path, env: dict[str, str] | None = None) -> None:
        subprocess.run([sys.executable, str(ROOT / "pipeline" / "build.py"), case.name], capture_output=True, check=False, cwd=CASES,
                       env=env)

    if cases:
        one(cases[0])
    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(lambda case: one(case, shared), cases[1:]))


def run(level: int | str = 1, census: Path | None = None) -> dict[str, bool]:
    """`census`: at level 2, the file eval2's checking mode writes its places into (BELLA_TYPES_REPORT)."""
    if level == "c":
        prebuild()
    script = ROOT / "pipeline" / "build.py" if level == "c" else ROOT / "pipeline" / f"l{level}" / "run.py"
    runner = f"{sys.executable} {script} {'--run ' if level == 'c' else ''}{{case}}"
    env = dict(os.environ)
    if census is not None:
        env.update(BELLA_CHECK_TYPES="report", BELLA_TYPES_REPORT=str(census))
    proc = subprocess.run([sys.executable, str(ROOT / "conformance" / "harness.py"), "check", "--runner", runner],
                          capture_output=True, text=True, check=False, cwd=ROOT, env=env)
    results: dict[str, bool] = {}
    for line in proc.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] in ("PASS", "FAIL"):
            results[parts[1]] = parts[0] == "PASS"
    if not results:
        raise SystemExit(f"eval1-corpus: the harness reported nothing\n{proc.stdout}\n{proc.stderr}")
    return results


def main(argv: list[str]) -> int:
    given = argv[argv.index("--level") + 1] if "--level" in argv else "1"
    level: int | str = given if given == "c" else int(given)
    BASELINE = baseline_path(level)  # noqa: N806
    which = fidelity(level)
    if which not in ("exact", "lean"):           # pipeline/build.py's FIDELITIES: every case would fail where it is built
        print(f"eval{level}-corpus: BELLA_FIDELITY is {which!r}, and a build is exact or lean; nothing was run")
        return 2
    if which != "exact" and "--update" in argv:  # before the run: a lean build's results are not the baseline's to hold
        print(f"eval{level}-corpus: BELLA_FIDELITY is {which}, and {BASELINE.name} is the exact build's; the baseline is unchanged "
              f"(unset the variable to write it)")
        return 2
    warns = syntax_warnings(level)
    if warns not in ("on", "off"):               # pipeline/build.py's SYNTAX_WARNINGS
        print(f"eval{level}-corpus: BELLA_SYNTAX_WARNINGS is {warns!r}, and it is on or off; nothing was run")
        return 2
    if warns != "on" and "--update" in argv:
        print(f"eval{level}-corpus: BELLA_SYNTAX_WARNINGS is {warns}, and {BASELINE.name} is that of builds that warn; the baseline "
              f"is unchanged (unset the variable to write it)")
        return 2
    with tempfile.TemporaryDirectory() as tmp:
        census = Path(tmp, "census") if level == 2 else None
        if census is not None:
            census.touch()
        results = run(level, census)
        places = sorted(set(census.read_text(encoding="utf-8").splitlines())) if census is not None else []
    passing = sorted(name for name, ok in results.items() if ok)
    if "--update" in argv:
        missing = sorted(p.name for p in CASES.glob("*.py") if p.name[0] in "CX" and p.name not in results)  # the harness's cases
        if missing:
            print(f"eval1-corpus: the run is incomplete, no result for {len(missing)} cases "
                  f"({', '.join(missing[:5])}{', ...' if len(missing) > 5 else ''}); the baseline is unchanged")
            return 1
        BASELINE.write_text("".join(f"{name}\n" for name in passing), encoding="utf-8")
        print(f"eval1-corpus: baseline written, {len(passing)} of {len(results)} cases")
        if level == 2:
            TYPES_BASELINE.write_text("".join(f"{p}\n" for p in places), encoding="utf-8")
            print(f"eval2-corpus: the types' census written, {len(places)} places")
        return 0
    baseline = [line.strip() for line in BASELINE.read_text(encoding="utf-8").splitlines() if line.strip()]
    regressed = [name for name in baseline if not results.get(name, False)]
    new = [name for name in passing if name not in baseline]
    for name in regressed:
        print(f"REGRESSED {name}")
    for name in new:
        print(f"NEW PASS  {name}  (python tools/eval1_corpus.py --update)")
    said = "" if which == "exact" else f" [{which} build, against the exact build's baseline]"
    said += "" if warns == "on" else " [built with --syntax-warnings=off, against the baseline of builds that warn]"
    print(f"eval{level}-corpus{said}: {len(passing)} of {len(results)} cases pass under eval{level}; baseline {len(baseline)}")
    if level != 2:
        return 1 if regressed else 0
    recorded = {line for line in TYPES_BASELINE.read_text(encoding="utf-8").splitlines() if line}
    arrived = [p for p in places if p not in recorded]
    for place in arrived:
        print(f"NEW TYPE PLACE  {place}")
    gone = sorted(recorded - set(places))
    for place in gone:
        print(f"TYPE PLACE GONE {place}  (python tools/eval1_corpus.py --level 2 --update)")
    print(f"eval2-corpus: the oracle's types fail to hold at {len(places)} places; census {len(recorded)}"
          + (f", {len(arrived)} new" if arrived else ""))
    return 1 if regressed or arrived else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
