"""Trial deletion across repeated edges, live roots and cycles, with and without resurrection.

Check callback order and what a finaliser sees. D-04 leaves counts to the runtime, so compare
exact totals for isolated dict/list rings, and only the shape of get_count. The automatic run
allocates over 300 MiB of cyclic list storage. Bound each child's peak RSS on Linux.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from pipeline.build import build

HERE = Path(__file__).with_name("collector_cost")
EDGES = {
    "self": "x", "list": "[x, x]", "tuple": "(x, x)", "dict": "{x: x}", "set": "{x}",
    "frozen": "frozenset([x])", "box": "Box([x])", "table": "Table(k=x)",
    "method": "x.method", "cell": "lambda: x", "defaults": "lambda arg=x: arg",
    "kwdefaults": "lambda *, arg=x: arg", "attribute": "configure(x)",
    "class": 'type("Ring", (), {"value": x})', "generator": "gen(x)", "frame": "caught(x)",
    "weak": "weakref.ref(anchor, lambda ref: x)", "property": "property(lambda _: x)",
    "super": "super(Node, x)", "slice": "slice(x)", "view": "{0: x}.items()",
    "iterator": "iter([x])", "zip": "zip([x])", "enumerate": "enumerate([x])",
    "map": "map(str, [x])", "filter": "filter(None, [x])",
    "wide": "[x] * 65537", "mixed": "([x], {x: x}, x.method, (lambda: x), [x] * 3)",
}


def _rings() -> str:
    template = (HERE / "rings.txt").read_text()
    factories = "\n".join(f"def edge_{name}(x):\n    return {expr}\n" for name, expr in EDGES.items())
    cases = "\n    ".join(f'run("{name}", edge_{name})' for name in EDGES)
    return template.replace("# factories", factories).replace("# cases", cases)


# A fresh parent has just this one child. Its peak excludes the compiler and
# the pytest worker's other children. On Linux ru_maxrss is in KiB.
BOUND = """
import resource
import subprocess
import sys
result = subprocess.run(sys.argv[1:])
peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
if peak >= 192 * 1024:
    sys.exit(f"cycle loop used {peak} KiB")
sys.exit(result.returncode)
"""


def _run(command: list[str], folder: Path, bounded: bool) -> tuple[bytes, bytes]:
    env = {**os.environ, "PYTHONHASHSEED": "0"}
    if bounded and sys.platform == "linux":
        command = [sys.executable, "-P", "-s", "-c", BOUND, *command]
    done = subprocess.run(command, cwd=folder, env=env, stdin=subprocess.DEVNULL,
                          capture_output=True, timeout=300)
    assert done.returncode == 0, (command, done.stdout[-300:], done.stderr[-500:])
    return done.stdout, done.stderr


@pytest.mark.skipif(shutil.which("g++") is None, reason="requires g++")
@pytest.mark.parametrize("name", ["rings", "automatic"])
def test_collector_cost(name: str) -> None:
    with tempfile.TemporaryDirectory(prefix="bella-collector-") as directory:
        folder = Path(directory)
        program = folder / "prog.py"
        program.write_text(_rings() if name == "rings" else (HERE / "automatic.txt").read_text())
        bounded = name == "automatic"
        want = _run([sys.executable, "-P", "-s", "prog.py"], folder, bounded)
        assert want[0] and not want[1], want
        binary = build(program, program.name, notes=False)
        assert _run([str(binary)], folder, bounded) == want
