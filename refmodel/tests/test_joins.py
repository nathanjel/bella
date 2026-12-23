"""One global lookup even when the object fails the range guard."""
import subprocess
import sys
from pathlib import Path


def test_range_miss() -> None:
    p = Path(__file__).resolve().parents[2] / "pipeline/tests/joins.txt"
    # The miss hands the owner to the boxed slot and resumes with the arguments.
    events = ["lookup", "call 2", "0", "1"]
    assert subprocess.check_output([sys.executable, "-P", "-s", str(p)], text=True).splitlines() == events
