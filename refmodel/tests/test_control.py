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


def test_double_publication() -> None:
    """The first product fits. The second leaves the word. Division fails on the next turn."""
    program = """def f(a, b):
    for i in range(3):
        try:
            a = a * 2.0
            b = b * b
            a = a / b
        except ZeroDivisionError:
            print("caught", i, locals()["a"].hex(), locals()["b"].hex())
            break
        print(i, locals()["a"].hex(), locals()["b"].hex())
        b = 0.0

f(1.0, 2.0 ** 200)
"""
    output = subprocess.check_output([sys.executable, "-P", "-s", "-c", program], text=True)
    assert output.splitlines() == ["0 0x1.0000000000000p-399 0x1.0000000000000p+400",
                                   "caught 1 0x1.0000000000000p-398 0x0.0p+0"]
