"""Every test's compiled programs are removed when it ends.

A test builds its programs in a temporary directory, and each binary under build/compiled is tens of megabytes; the
directory goes when the test ends but the binary stayed, and over a thousand of them filled the CI runner's disk on the
night of 2026-12-05. pipeline/build.py writes what it builds for a program outside the repository to the file named by
BELLA_BUILD_NOTES (_note_scratch), which this fixture gives each test and reads after it: the binary's directory and the
program's note. The repository's programs (the corpus, the targets) keep theirs, for the next leg to reuse; the shared
units and the runtime stay. A module's or session's fixture is set up before this one, so what it builds is kept as before.

And an interrupt the run inherited ignored is taken again. A shell without job control starts a background job with
SIGINT ignored (`make check &` in a script), CPython installs its handler only where it finds the signal at its default,
and what is ignored stays ignored across exec: every program such a run's tests start, CPython's own included, would
ignore the interrupt its test sends it (pipeline/tests/test_asyncio_runner.py::test_sigint waited out its limit so on
2026-12-30). The run's own process takes CPython's handler below; a program it starts then finds the signal at its
default, since exec resets a signal that is caught. SIGQUIT and SIGHUP stay as inherited: the tests that send them set
their programs' dispositions themselves (pipeline/tests/test_signals.py, `_dispositions`), and a run under nohup is
meant to outlive its terminal."""
import os
import shutil
import signal
import tempfile
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

BUILD = Path(__file__).resolve().parent / "build" / "compiled"
# the test suite's ad-hoc programs are no dialect programs: their builds have no types and the checker refuses none of them (the
# author's answer of 2026-12-09 for C1, "Test-only switch"; pipeline/oracle.py); a test of the oracle clears it
os.environ.setdefault("BELLA_ORACLE", "off")

if threading.current_thread() is threading.main_thread() and signal.getsignal(signal.SIGINT) is signal.SIG_IGN:
    signal.signal(signal.SIGINT, signal.default_int_handler)   # see the module's last paragraph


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
