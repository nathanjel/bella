"""A test run that inherited SIGINT ignored gives the interrupt back to the programs its tests start (conftest.py).

A shell without job control starts a background job with SIGINT ignored; CPython then leaves the signal alone, and so
does every program started from it. The probe below is such a process: it finds the signal ignored, loads the
repository's conftest.py as pytest does at its start, and starts a program that interrupts itself."""
import signal
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

PROGRAM = r"""
import os, signal, time
try:
    os.kill(os.getpid(), signal.SIGINT)
    time.sleep(10)
    print("ignored")
except KeyboardInterrupt:
    print("interrupted")
"""

PROBE = r"""
import signal, subprocess, sys
program = sys.argv[1]
def started() -> str:
    return subprocess.run([sys.executable, "-P", "-c", program], capture_output=True, text=True, timeout=60).stdout.strip()
print("inherited ignored:", signal.getsignal(signal.SIGINT) is signal.SIG_IGN)
if sys.argv[2] == "with":
    import conftest  # the repository's: the directory the probe runs in
    print("the run's own handler:", signal.getsignal(signal.SIGINT) is signal.default_int_handler)
print("a program it starts:", started())
"""


def probe(how: str) -> list[str]:
    # preexec_fn: the probe's disposition is set between fork and exec, as a shell sets a background job's
    done = subprocess.run([sys.executable, "-c", PROBE, PROGRAM, how], cwd=ROOT, capture_output=True, text=True,  # noqa: PLW1509
                          timeout=120, check=False, preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_IGN))
    assert done.returncode == 0, done.stderr
    return done.stdout.splitlines()


def test_cpython_leaves_an_ignored_interrupt_alone() -> None:
    """The premise: without the repair the program a run starts ignores its own interrupt."""
    assert probe("without") == ["inherited ignored: True", "a program it starts: ignored"]


def test_the_run_takes_the_interrupt_again() -> None:
    assert probe("with") == ["inherited ignored: True", "the run's own handler: True", "a program it starts: interrupted"]


def test_this_run_has_the_handler() -> None:
    """Whatever started this run, by now the interrupt is CPython's to take (a worker of pytest-xdist is started by the
    run's own process, after conftest.py was loaded there)."""
    assert signal.getsignal(signal.SIGINT) is not signal.SIG_IGN


if __name__ == "__main__":
    test_cpython_leaves_an_ignored_interrupt_alone()
    test_the_run_takes_the_interrupt_again()
    print("ok")
