"""Every test's compiled programs are removed when it ends.

A test builds its programs in a temporary directory, and each binary under build/compiled is tens of megabytes; the
directory goes when the test ends but the binary stayed, and over a thousand of them filled the CI runner's disk on the
night of 2026-12-05. pipeline/build.py writes what it builds for a program outside the repository to the file named by
BELLA_BUILD_NOTES (_note_scratch), which this fixture gives each test and reads after it: the binary's directory and the
program's note. The repository's programs (the corpus, the targets) keep theirs, for the next leg to reuse; the shared
units and the runtime stay. A module's or session's fixture is set up before this one, so what it builds is kept as before."""
import os
import shutil
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest

BUILD = Path(__file__).resolve().parent / "build" / "compiled"
# the test suite's ad-hoc programs are no dialect programs: their builds have no types and the checker refuses none of them (the
# author's answer of 2026-12-09 for C1, "Test-only switch"; pipeline/oracle.py); a test of the oracle clears it
os.environ.setdefault("BELLA_ORACLE", "off")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """BELLA_TEST_SHARD=k/n keeps the k-th of n parts of the test files (whole files, in the order of their paths), so
    that CI can run the suite as n jobs side by side: a hosted runner ends a job after six hours, and the whole suite on
    its four cores had come within minutes of that (2026-12-24). Every file is in exactly one part; without the variable
    nothing is deselected."""
    shard = os.environ.get("BELLA_TEST_SHARD")
    if not shard:
        return
    k, n = (int(x) for x in shard.split("/"))
    if not 1 <= k <= n:
        raise pytest.UsageError(f"BELLA_TEST_SHARD={shard}: want k/n with 1 <= k <= n")
    part = {path: i % n for i, path in enumerate(sorted({item.path for item in items}))}
    dropped = [item for item in items if part[item.path] != k - 1]
    if dropped:
        config.hook.pytest_deselected(items=dropped)
        items[:] = [item for item in items if part[item.path] == k - 1]


@pytest.fixture(autouse=True)
def _scratch_binaries(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    fd, notes = tempfile.mkstemp(prefix="bella-build-notes-")
    os.close(fd)
    monkeypatch.setenv("BELLA_BUILD_NOTES", notes)
    try:
        yield
    finally:
        for line in set(Path(notes).read_text(encoding="utf-8").split()):
            parts = Path(line).parts
            if not parts or any(p in (".", "..") for p in parts) or Path(line).is_absolute() or parts[0].startswith("runtime-") \
                    or parts[0] in ("units", "lowered", "entries"):
                continue                         # only what _note_scratch writes: a binary's directory, a note under last/
            target = BUILD / line
            if target.is_dir():
                shutil.rmtree(target, ignore_errors=True)
            else:
                target.unlink(missing_ok=True)
        os.unlink(notes)
