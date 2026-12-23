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
from collections.abc import Callable, Iterator
from concurrent.futures import ProcessPoolExecutor
from functools import partial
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


type Job = tuple[str, Path, bytes | None]


def emit(job: Job) -> dict[str, str]:
    group, p, replay = job
    out: dict[str, str] = {}

    def lower(unit: str, refusal: str, make: Callable[[], str]) -> None:
        if unit in out or refusal in out:
            raise ValueError(f"duplicate produced unit {unit}")
        try:
            out[unit] = make()
        except (Unsupported, DialectError, SyntaxError) as exc:
            out[refusal] = f"{type(exc).__name__} {exc}"

    if group == "prelude":
        lower(f"prelude/{p.stem}.cpp", f"refusal/{p.stem}.txt", lambda: build.to_cpp(
            p.read_text(encoding="utf-8"), f"<bella prelude {p.name}>", f"bella::prelude_{p.stem.lstrip('_')}",
            prelude=True, frames=build.bootstrap_frames().get(p.name),
            class_lines=build.bootstrap_class_lines().get(p.name)))
        return out
    if replay is None:
        try:
            warnings = build.compiler_warnings(p.read_bytes(), p.name)
            modules = find_program_modules(p, ("warnings",) if warnings else ())
            typed = oracle.program_types(p, modules)
            own = oracle.own_modules(p, modules)[1:]
        except (Unsupported, DialectError, SyntaxError) as exc:
            return {f"discovery/{p.stem}.txt": f"{type(exc).__name__} {exc}"}
    else:
        inputs = json.loads(replay)
        typed = {ROOT / k: [Typed(*t) for t in v] for k, v in inputs["types"].items()}
        own = [(name, ROOT / path) for name, path in inputs["own"]]
    out[f"inputs/{p.stem}.json"] = json.dumps({
        "types": {str(k.relative_to(ROOT)): [dataclasses.astuple(t) for t in v] for k, v in typed.items()},
        "own": [(name, str(path.relative_to(ROOT))) for name, path in own]})
    lower(f"{group}/{p.stem}.cpp", f"refusal/{p.stem}.txt",
          lambda: build.to_cpp(read_source(p), p.name, "bella::m_main", typed=typed.get(p.resolve())))

    def imported(name: str, path: Path) -> str:
        return build.to_cpp(read_source(path), str(path), namespace_of(name),
                            refuse=build.unsupported_functions(name), typed=typed.get(path))

    for name, path in own:
        lower(f"own/{p.stem}/{name}.cpp", f"refusal/own/{p.stem}/{name}.txt",
              partial(imported, name, path))
    return out


def _results(work: list[Job], results: Iterator[dict[str, str]]) -> Iterator[dict[str, str]]:
    """Even a save needs one outcome per input and per discovered module."""
    for group, p, _ in work:
        result = next(results, None)
        if not result:
            raise ValueError(f"missing result for {p}")
        if f"discovery/{p.stem}.txt" not in result:
            units = [(f"{group}/{p.stem}.cpp", f"refusal/{p.stem}.txt")]
            if group != "prelude":
                record = result.get(f"inputs/{p.stem}.json")
                if record is None:
                    raise ValueError(f"missing inputs for {p}")
                units.extend((f"own/{p.stem}/{name}.cpp", f"refusal/own/{p.stem}/{name}.txt")
                             for name, _ in json.loads(record)["own"])
            for unit, refusal in units:
                if (unit in result) == (refusal in result):
                    raise ValueError(f"missing or duplicate outcome for {unit}")
        yield result
    if next(results, None) is not None:
        raise ValueError("unexpected worker result")


def sources() -> list[tuple[str, list[Path]]]:
    return [("prelude", list(build._prelude_modules())),
            ("example", sorted((ROOT / "pipeline/examples").glob("*.py"))),
            ("case", iter_cases(None))]


def run(saved: ZipFile, action: str, jobs: int) -> int:
    seen: set[str] = set()
    counts: Counter[str] = Counter()
    failures = 0
    start = time.perf_counter()
    names = Counter(saved.namelist())
    for key, count in names.items():
        if count > 1:
            print("duplicate archive member", key)
            return 1
    with ProcessPoolExecutor(jobs, mp_context=multiprocessing.get_context("spawn")) as pool:
        for group, paths in sources():
            work = []
            for p in paths:
                key = f"inputs/{p.stem}.json"
                replay = saved.read(key) if action == "replay" and key in names else None
                work.append((group, p, replay))
            for i, result in enumerate(_results(work, iter(pool.map(emit, work))), 1):
                for key, text in result.items():
                    if key in seen:
                        raise ValueError(f"duplicate produced name {key}")
                    seen.add(key)
                    kind = key.split("/")[0]
                    counts[kind] += 1
                    data = text.encode()
                    counts[kind + "_bytes"] += len(data)
                    if kind == "example" and (ROOT / "pipeline/examples/out" / Path(key).name).read_bytes() != data:
                        print("differs from committed", key)
                        counts["committed_drift"] += 1
                    if kind == "discovery":
                        failures += 1
                    if kind in ("discovery", "refusal"):
                        print(key, text[:170], flush=True)
                    if action == "save":
                        saved.writestr(key, data)
                    elif not compare(saved, key, data):
                        failures += 1
                if i % 25 == 0 or i == len(work):
                    print(group, i, round(time.perf_counter() - start, 2), "s elapsed", dict(counts), flush=True)
    if action != "save":
        for missing in sorted(names.keys() - seen):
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
