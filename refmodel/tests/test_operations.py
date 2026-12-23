"""CALL, CALL_KW, CALL_FUNCTION_EX and a failing lookup after deletion."""
import subprocess
import sys
from pathlib import Path


def test_boxed_calls() -> None:
    p = Path(__file__).resolve().parents[2] / "pipeline/tests/operations.txt"
    output = subprocess.check_output([sys.executable, "-P", "-s", str(p)], text=True)
    assert output.splitlines() == ["9 14 40 True True -1.0", "3 14 [8]", "missing"]
