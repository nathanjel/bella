"""Fresh C++ text only. Run at repo root with PYTHONHASHSEED=0. No object or executable builds."""
from __future__ import annotations

import argparse
import dataclasses
import difflib
import json
import multiprocessing
import os
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from conformance.harness import iter_cases  # noqa: E402
from pipeline import build, oracle  # noqa: E402
from pipeline.closed_world import find_program_modules, namespace_of, read_source  # noqa: E402
from pipeline.l1.grammar import DialectError, Unsupported  # noqa: E402
from pipeline.typevocab import Typed  # noqa: E402


def compare(saved: ZipFile, key: str, current: bytes) -> bool:
    if key not in saved.namelist():
        print("added", key)
        return False
    old = saved.read(key)
    if old == current:
        return True
    print("changed", key)
    diff = difflib.unified_diff(old.decode().splitlines(), current.decode().splitlines(), n=2)
    for _, line in zip(range(20), diff, strict=False):
        print(line)
    return False


def emit(job: tuple[str, Path, bytes | None]) -> dict[str, str]:
    group, p, replay = job
    if group == "prelude":
        return {f"prelude/{p.stem}.cpp": build.to_cpp(
            p.read_text(encoding="utf-8"), f"<bella prelude {p.name}>", f"bella::prelude_{p.stem.lstrip('_')}",
            prelude=True, frames=build.bootstrap_frames().get(p.name),
            class_lines=build.bootstrap_class_lines().get(p.name))}
    out: dict[str, str] = {}
    try:
        if replay is None:
            warnings = build.compiler_warnings(p.read_bytes(), p.name)
            modules = find_program_modules(p, ("warnings",) if warnings else ())
            typed = oracle.program_types(p, modules)
            own = oracle.own_modules(p, modules)[1:]
        else:
            inputs = json.loads(replay)
            typed = {ROOT / k: [Typed(*t) for t in v] for k, v in inputs["types"].items()}
            own = [(name, ROOT / path) for name, path in inputs["own"]]
        out[f"inputs/{p.stem}.json"] = json.dumps({
            "types": {str(k.relative_to(ROOT)): [dataclasses.astuple(t) for t in v] for k, v in typed.items()},
            "own": [(name, str(path.relative_to(ROOT))) for name, path in own]})
        out[f"{group}/{p.stem}.cpp"] = build.to_cpp(read_source(p), p.name, "bella::m_main", typed=typed.get(p.resolve()))
        for name, path in own:
            out[f"own/{p.stem}/{name}.cpp"] = build.to_cpp(
                read_source(path), str(path), namespace_of(name),
                refuse=build.unsupported_functions(name), typed=typed.get(path))
    except (Unsupported, DialectError, SyntaxError) as exc:
        out[f"refusal/{p.stem}.txt"] = f"{type(exc).__name__} {exc}"
    return out


def sources() -> list[tuple[str, list[Path]]]:
    return [("prelude", list(build._prelude_modules())),
            ("example", sorted((ROOT / "pipeline/examples").glob("*.py"))),
            ("case", iter_cases(None))]


def run(saved: ZipFile, action: str, jobs: int) -> int:
    seen: set[str] = set()
    counts: Counter[str] = Counter()
    failures = 0
    start = time.perf_counter()
    keys = set(saved.namelist())
    with ProcessPoolExecutor(jobs, mp_context=multiprocessing.get_context("spawn")) as pool:
        for group, paths in sources():
            work = []
            for p in paths:
                key = f"inputs/{p.stem}.json"
                replay = saved.read(key) if action == "replay" and key in keys else None
                work.append((group, p, replay))
            for i, result in enumerate(pool.map(emit, work), 1):
                for key, text in result.items():
                    assert key not in seen
                    seen.add(key)
                    kind = key.split("/")[0]
                    counts[kind] += 1
                    data = text.encode()
                    counts[kind + "_bytes"] += len(data)
                    if kind == "example" and (ROOT / "pipeline/examples/out" / Path(key).name).read_bytes() != data:
                        print("differs from committed", key)
                        counts["committed_drift"] += 1
                    if kind == "refusal":
                        print(key, text[:170], flush=True)
                    if action == "save":
                        saved.writestr(key, data)
                    elif not compare(saved, key, data):
                        failures += 1
                if i % 25 == 0 or i == len(work):
                    print(group, i, round(time.perf_counter() - start, 2), "s elapsed", dict(counts), flush=True)
    if action != "save":
        for missing in sorted(set(saved.namelist()) - seen):
            print("removed", missing)
            failures += 1
    print(f"{len(seen)} entries, {failures} archive differences, {time.perf_counter() - start:.2f} s")
    return int(bool(failures))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("save", "check", "replay"))
    parser.add_argument("archive", type=Path)
    args = parser.parse_args(argv)
    jobs = max(1, int(os.environ.get("BELLA_JOBS") or os.cpu_count() or 1))
    with ZipFile(args.archive, "x" if args.action == "save" else "r", compression=ZIP_DEFLATED) as archive:
        return run(archive, args.action, jobs)


if __name__ == "__main__":
    sys.exit(main())
