#!/usr/bin/env python3
"""Phase 2's benchmark runner: design section 11's gate (A1 of docs/phase2-work-list.md), built as A3.

    python tools/bench.py [--systems cpython,compiled,boxed,nuitka] [--repeat 5] [--only NAME,...] [--bella CHECKOUT]
                          [--nuitka PYTHON] [--out FILE] [--against FILE] [--allow-unpinned]

What is measured. bench/rows.py's seven work rows, each timing its own work inside one process (the best of --repeat runs,
so a start is not in it); a program that does nothing (bench/nothing.py) and the target programs (targets/targets.toml: the six of phase 0
and the async gate's two, which need the loopback interface),
timed as whole processes from the outside (the best of --repeat processes). Every system's output is compared with
CPython's, so a row that runs fast and wrong fails instead of being reported.

The systems. `cpython`: this interpreter running the text, which must be the pin (bella.toml) unless --allow-unpinned.
`compiled`: the binary the checkout at --bella builds (this checkout by default; a worktree of an older commit gives that
commit's times, e.g. the boxed baseline at phase 1's close), exact and typed. `boxed`: the same checkout's build with no typed
path (BELLA_TYPED=off), the gate's clause (iii). Each system's build settings are its own: the caller's BELLA_FIDELITY,
BELLA_ORACLE, BELLA_SYNTAX_WARNINGS and BELLA_TYPED are not passed on, and the report says what each system was built with
(review A59, RL-1212). `nuitka`: Nuitka's standalone build, by the interpreter
--nuitka names (an environment of its own with nuitka and patchelf, outside uv.lock: Nuitka is AGPL-3.0-or-later and a
measuring tool only, never linked into an artefact). Nuitka's times are a reference beside the rows, never a bar (the
author, 2026-12-03). Its builds are kept under build/bench/nuitka by the program's text and Nuitka's version; its standalone
mode wants patchelf, which PyPI has as a wheel. The environment, made once (4.4.1 was current on 2026-12-03, 4.4.3 on 2026-12-16, 4.4.4 on 2026-12-20):

    uv venv --python "$(uv python find --system 3.15.2)" build/nuitka-env
    uv pip install --python build/nuitka-env/bin/python nuitka==4.4.4 patchelf

--out writes the results as JSON, with the machine, its load and the commits; --against compares this run's boxed times
(the compiled ones where boxed was not run) with such a file (the gate's "no slower than at phase 1's close", clause (iii)) and
shows each typed row against its bar (clause (ii): within CPython's time, the integer rows within half). A shared host gives noisy times: the load is recorded
before and after, and a gate claim is measured on a quiet machine.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING, TypedDict

ROOT = Path(__file__).resolve().parents[1]
TARGETS = ROOT / "targets"
sys.path.insert(0, str(TARGETS))

if TYPE_CHECKING:                                # mypy reads targets/ as a namespace package from the root
    from targets import run_targets
else:
    import run_targets

ROWS = ("fib", "loop", "methods", "strings", "dicts", "sort", "json")
SYSTEMS = ("cpython", "compiled", "boxed", "nuitka")
# what a build reads from the environment besides the pins: each system gives its own (BUILT_WITH), the caller's are dropped
BUILD_SETTINGS = ("BELLA_FIDELITY", "BELLA_ORACLE", "BELLA_SYNTAX_WARNINGS", "BELLA_TYPED")
BUILT_WITH = {"compiled": {"BELLA_FIDELITY": "exact", "BELLA_TYPED": "on"}, "boxed": {"BELLA_FIDELITY": "exact", "BELLA_TYPED": "off"}}
INTEGER_ROWS = ("fib", "loop")                   # the gate's integer rows: within half of CPython's time (A1 B)


class Program(TypedDict):
    name: str
    kind: str                    # "row": timed inside; "process": timed from outside
    source: str                  # the program's path
    cwd: str
    argv: list[str]
    packages: list[str]          # a target's vendored packages: Nuitka includes them whole, as Bella compiles the closure


class Run(TypedDict):
    ms: float
    output: str


def programs(repeat: int) -> list[Program]:
    rows = [Program(name=row, kind="row", source=str(ROOT / "bench" / "rows.py"), cwd=str(ROOT / "bench"), argv=[row, str(repeat)],
                    packages=[]) for row in ROWS]
    nothing = [Program(name="nothing", kind="process", source=str(ROOT / "bench" / "nothing.py"), cwd=str(ROOT / "bench"), argv=[],
                       packages=[])]
    targets = [Program(name=name, kind="process", source=str(TARGETS / spec["driver"]), cwd=str(TARGETS), argv=list(spec["argv"]),
                       packages=list(spec["packages"])) for name, spec in run_targets.load_targets().items()]
    return rows + nothing + targets


def environment(extra_path: Path | None = None, built_with: dict[str, str] | None = None) -> dict[str, str]:
    env = {k: v for k, v in run_targets.env_for(0).items() if k not in BUILD_SETTINGS}
    env.update(built_with or {})
    if extra_path is not None:
        env["PATH"] = f"{extra_path}{os.pathsep}{env.get('PATH', '')}"
    return env


def build_compiled(program: Program, bella: Path, system: str = "compiled") -> list[str]:
    driver = bella / "pipeline" / "build.py"
    done = subprocess.run([sys.executable, "-P", str(driver), program["source"]], cwd=program["cwd"],
                          env=environment(built_with=BUILT_WITH[system]), capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise SystemExit(f"bench: the {system} build of {program['name']} failed:\n{done.stderr[-3000:]}")
    return [done.stdout.strip().splitlines()[-1]]


def nuitka_version(nuitka: Path) -> str:
    done = subprocess.run([str(nuitka), "-m", "nuitka", "--version"], capture_output=True, text=True, check=True)
    return done.stdout.splitlines()[0].strip()


def build_nuitka(program: Program, nuitka: Path, version: str) -> list[str]:
    text = Path(program["source"]).read_bytes()
    options = [f"--include-package={package}" for package in program["packages"]]   # mistune finds its plugins by name
    key = hashlib.sha256(text + version.encode() + program["cwd"].encode() + " ".join(options).encode()).hexdigest()[:16]
    stem = Path(program["source"]).stem
    out = ROOT / "build" / "bench" / "nuitka" / f"{stem}-{key}"
    binary = out / f"{stem}.dist" / f"{stem}.bin"
    if not binary.exists():
        shutil.rmtree(out, ignore_errors=True)
        jobs = os.environ.get("BELLA_JOBS") or str(os.cpu_count() or 1)
        done = subprocess.run([str(nuitka), "-m", "nuitka", "--mode=standalone", f"--jobs={jobs}", "--assume-yes-for-downloads",
                               "--remove-output", f"--output-dir={out}", *options, program["source"]], cwd=program["cwd"],
                              env=environment(nuitka.parent), capture_output=True, text=True, check=False)
        if done.returncode != 0 or not binary.exists():
            raise SystemExit(f"bench: Nuitka's build of {program['name']} failed:\n{(done.stdout + done.stderr)[-3000:]}")
    return [str(binary)]


def run(program: Program, command: list[str], repeat: int) -> Run:
    if program["kind"] == "row":
        done = subprocess.run(command + program["argv"], cwd=program["cwd"], env=environment(), capture_output=True,
                              text=True, check=False)
        if done.returncode != 0:
            raise SystemExit(f"bench: {program['name']} exited {done.returncode}:\n{done.stderr[-2000:]}")
        name, ms, result = done.stdout.strip().split("\t")
        return Run(ms=float(ms), output=f"{name}\t{result}\n--- stderr\n{done.stderr}")
    best = float("inf")
    output: str | None = None
    for _ in range(repeat):
        start = time.perf_counter()
        done = subprocess.run(command + program["argv"], cwd=program["cwd"], env=environment(), capture_output=True,
                              text=True, check=False)
        best = min(best, time.perf_counter() - start)
        if done.returncode < 0:
            raise SystemExit(f"bench: {program['name']} ended by signal {-done.returncode}:\n{done.stderr[-2000:]}")
        # a target's status is its own (pycodestyle's 1), compared with CPython's; stderr too; and each run with the first
        this = f"exit {done.returncode}\n{done.stdout}\n--- stderr\n{done.stderr}"
        if output is not None and this != output:
            raise SystemExit(f"bench: {program['name']} printed other output at another run:\n{this[:500]!r}\n{output[:500]!r}")
        output = this
    return Run(ms=round(best * 1000, 2), output=output or "")


def commit(checkout: Path) -> str:
    done = subprocess.run(["git", "-C", str(checkout), "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=False)
    return done.stdout.strip() or "?"


def machine() -> dict[str, object]:
    """The CPU count and the load, not the model or the kernel: the repository is public, and the gate compares ratios to
    CPython's time on the same machine in the same run."""
    return {"cpus": os.cpu_count(), "load_before": [round(x, 2) for x in os.getloadavg()]}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--systems", default="cpython,compiled")
    parser.add_argument("--repeat", type=int, default=5)
    parser.add_argument("--only", default="")
    parser.add_argument("--bella", type=Path, default=ROOT)
    parser.add_argument("--nuitka", type=Path, default=ROOT / "build" / "nuitka-env" / "bin" / "python")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--against", type=Path)
    parser.add_argument("--allow-unpinned", action="store_true")
    args = parser.parse_args(argv)
    args.bella = args.bella.resolve()              # the builds run in each program's directory
    args.nuitka = args.nuitka.absolute()
    systems = [s for s in args.systems.split(",") if s]
    if unknown := [s for s in systems if s not in SYSTEMS]:
        parser.error(f"unknown systems {unknown}; the systems are {', '.join(SYSTEMS)}")
    pinned, current = run_targets.pinned_python(), run_targets.current_python()
    if pinned != current and not args.allow_unpinned:
        parser.error(f"this interpreter is CPython {current}, the pin is {pinned} (--allow-unpinned for a development run)")
    chosen = [p for p in programs(args.repeat) if not args.only or p["name"] in args.only.split(",")]
    version = nuitka_version(args.nuitka) if "nuitka" in systems else ""
    report: dict[str, object] = {
        "date": time.strftime("%Y-%m-%d %H:%M", time.gmtime()), "machine": machine(), "repeat": args.repeat,
        "cpython": current, "authoritative": pinned == current, "bella": commit(args.bella), "nuitka": version,
        "built_with": {system: BUILT_WITH[system] for system in systems if system in BUILT_WITH},
        "caller_settings_dropped": {k: os.environ[k] for k in BUILD_SETTINGS if k in os.environ},
    }
    results: dict[str, dict[str, float]] = {}
    for program in chosen:
        commands = {"cpython": [sys.executable, "-P", program["source"]]}
        for system in ("compiled", "boxed"):
            if system in systems:
                commands[system] = build_compiled(program, args.bella, system)
        if "nuitka" in systems:
            commands["nuitka"] = build_nuitka(program, args.nuitka, version)
        reference = run(program, commands["cpython"], args.repeat)
        results[program["name"]] = {"cpython": reference["ms"]}
        for system in systems:
            if system == "cpython":
                continue
            got = run(program, commands[system], args.repeat)
            if got["output"] != reference["output"] and system == "nuitka":   # a reference: reported untimed, not fatal
                print(f"bench: {program['name']} under Nuitka printed other output than CPython's; not timed", flush=True)
                continue
            if got["output"] != reference["output"]:
                raise SystemExit(f"bench: {program['name']} under {system} printed other output than CPython's:\n"
                                 f"{got['output'][:500]!r}\n{reference['output'][:500]!r}")
            results[program["name"]][system] = got["ms"]
        print(table_row(program["name"], results[program["name"]], systems), flush=True)
    machine_after = report["machine"]
    assert isinstance(machine_after, dict)
    machine_after["load_after"] = [round(x, 2) for x in os.getloadavg()]
    report["results"] = results
    if args.out is not None:
        args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if args.against is not None:
        return against(results, json.loads(args.against.read_text(encoding="utf-8")))
    return 0


def table_row(name: str, times: dict[str, float], systems: list[str]) -> str:
    cells = [f"{name:24s}", f"CPython {times['cpython']:9.2f} ms"]
    for system in systems:
        if system != "cpython" and system in times:
            cells.append(f"{system} {times[system]:9.2f} ms ({times[system] / times['cpython']:5.2f})")
    return "  ".join(cells)


def against(results: dict[str, dict[str, float]], baseline: dict[str, object]) -> int:
    """This run against a baseline's, each as a ratio of the same run's CPython time (so the machine's speed cancels). Clause
    (iii): the boxed build (the compiled one where boxed was not run) against the baseline's compiled build, boxed at phase
    1's close; a ratio above the baseline's is reported. Clause (ii): each row's typed build against its bar. The answer is
    for a reader: a shared host is noisy, and the gate's claim is a quiet machine's run."""
    rows = baseline["results"]
    assert isinstance(rows, dict)
    for name, times in results.items():
        old = rows.get(name)
        boxed = times.get("boxed", times.get("compiled"))
        if isinstance(old, dict) and boxed is not None and "compiled" in old:
            now, then = boxed / times["cpython"], old["compiled"] / old["cpython"]
            which = "boxed" if "boxed" in times else "compiled"
            print(f"{name:24s} {which}/CPython {now:5.2f}, baseline {then:5.2f}{'  SLOWER' if now > then * 1.05 else ''}")
        if name in ROWS and "compiled" in times:
            bar = 0.5 if name in INTEGER_ROWS else 1.0
            ratio = times["compiled"] / times["cpython"]
            print(f"{name:24s} typed/CPython {ratio:5.2f}, bar {bar:4.2f}{'  OVER THE BAR' if ratio > bar else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
