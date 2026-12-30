"""targets/run_targets.py checks only against an authoritative recording on the pin (review
2026-11-01, astra-low-04 A4-4). Each test copies one target's recording to a temporary directory."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shlex
import shutil
import signal
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("run_targets", ROOT / "targets" / "run_targets.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@contextmanager
def _recording(meta: dict[str, object] | None) -> Iterator[ModuleType]:
    rt = _load()
    with tempfile.TemporaryDirectory() as tmp:
        for ext in ("out", "err", "json"):
            shutil.copy(rt.EXPECTED / f"cli_easy_slugs.{ext}", Path(tmp, f"cli_easy_slugs.{ext}"))
        if meta is not None:
            Path(tmp, "cli_easy_slugs.json").write_text(json.dumps(meta), encoding="utf-8")
        vars(rt)["EXPECTED"] = Path(tmp)   # point the runner at the copy
        yield rt


def _check(rt: ModuleType, allow_unpinned: bool = False) -> int:
    args = argparse.Namespace(runner=None, verbose=False, allow_unpinned=allow_unpinned, target=["cli_easy_slugs"])
    return int(rt.check(args))


def test_an_authoritative_recording_on_the_pin_passes() -> None:
    with _recording(None) as rt:
        assert _check(rt) == 0


def test_a_development_recording_is_not_an_oracle() -> None:
    with _recording({"exit": 0, "python": "0.0.0", "authoritative": False}) as rt:
        assert _check(rt) == 1
        assert _check(rt, allow_unpinned=True) == 0          # an explicit development comparison


def test_a_recording_for_another_pin_is_not_an_oracle() -> None:
    with _recording({"exit": 0, "python": "3.14.8", "authoritative": True}) as rt:
        assert _check(rt) == 1


def test_async_gate_checks_both_runner_seeds() -> None:
    rt = _load()
    calls: list[tuple[str, int]] = []

    def recorded(name: str, spec: object, runner: str, seed: int, phase1: bool) -> dict[str, object]:
        calls.append((name, seed))
        return {"stdout": (rt.EXPECTED / f"{name}.out").read_bytes(), "stderr": b"", "exit": 0}

    vars(rt)["run_one"] = recorded
    names = ["async_easy_orders", "async_tricky_echo"]
    args = argparse.Namespace(runner="runner", verbose=False, allow_unpinned=False, target=names)
    assert rt.check(args) == 0
    assert sorted(calls) == [(name, seed) for name in names for seed in (0, 1)]


@contextmanager
def _children_reaped() -> Iterator[None]:
    """An inherited SIGCHLD that is ignored makes the kernel discard a child's status, and a recorded exit of 1 then reads
    as 0 (review A218). The default disposition for the duration, the earlier one after it."""
    previous = signal.getsignal(signal.SIGCHLD)
    changed = False
    if previous is not None and previous != signal.SIG_DFL:
        signal.signal(signal.SIGCHLD, signal.SIG_DFL)
        changed = True
    try:
        yield
    finally:
        if changed:
            signal.signal(signal.SIGCHLD, previous)


def test_default_plans_reach_the_child() -> None:
    """A212-07. Run the real CLI plans with small recording-backed drivers."""
    rt = _load()
    phase1 = {"cli_easy_slugs", "data_easy_sales", "service_easy_tokens"}
    both = {"async_easy_orders", "async_tricky_echo"}
    names = ["cli_easy_slugs", "cli_tricky_check", "data_easy_sales", "data_tricky_toml",
             "service_easy_tokens", "service_tricky_markdown", "async_easy_orders", "async_tricky_echo"]
    specs = rt.load_targets()
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, BELLA_JOBS="1", BELLA_SIMULATE_BLOCK=""):
        folder = Path(tmp)
        shutil.copy(rt.HERE / "targets.toml", folder)
        vars(rt)["HERE"] = folder
        (folder / "drivers").mkdir()
        for name in names:
            (folder / specs[name]["driver"]).write_text(f"""
import json, os, sys
from pathlib import Path

blocked = os.environ.get("BELLA_SIMULATE_BLOCK", "")
if blocked:
    assert all(sys.modules.get(key, True) is None for key in blocked.split(","))
with open("calls", "a", encoding="utf-8") as log:
    print(json.dumps([sys.argv, os.environ["PYTHONHASHSEED"], bool(blocked)]), file=log)
base = Path({str(rt.EXPECTED)!r}) / {name!r}
sys.stdout.buffer.write(base.with_suffix(".out").read_bytes())
sys.stderr.buffer.write(base.with_suffix(".err").read_bytes())
sys.exit(json.loads(base.with_suffix(".json").read_bytes())["exit"])
""", encoding="utf-8")
        for custom in (False, True):
            args = ["check"]
            if custom:
                args += ["--runner", shlex.quote(sys.executable) + " -P {driver} {name} {argv}"]
            log = folder / "calls"
            log.write_text("", encoding="utf-8")
            with _children_reaped():
                assert rt.main(args) == 0
            expected = []
            for name in names:
                argv = [specs[name]["driver"], *([name] if custom else []), *specs[name]["argv"]]
                expected.append([argv, "0", False])
                if not custom or name in both:
                    expected.append([argv, "1", False])
                if not custom and name in phase1:
                    expected.append([argv, "0", True])
            assert [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] == expected


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
