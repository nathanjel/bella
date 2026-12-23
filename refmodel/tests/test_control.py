"""When a comparison feeds a branch the rich result lives through the truth hook."""
import subprocess
import sys
from pathlib import Path


def test_truth_order() -> None:
    p = Path(__file__).resolve().parents[2] / "pipeline/tests/control.txt"
    output = subprocess.check_output([sys.executable, "-P", "-s", str(p)], text=True)
    assert output.count("less 3 4\ndrop 4\ndrop 3\ntruth\nanswer\n") == 2
    assert output.count("contains\ntruth\nanswer\ndrop 0\n") == 4
    assert output.count("end\n") == 5
