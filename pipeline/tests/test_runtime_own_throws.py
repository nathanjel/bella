"""Private misses and clean iterator ends, including the neighbours that must still run Python."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from pipeline.build import build

HERE = Path(__file__).with_name("runtime_own_throws")
ITERATORS = (
    "reversed(Sequence())",
    "it.pairwise([])",
    "it.pairwise([1, 2, 3])",
    "it.filterfalse(bool, it.chain([None, 0]))",
    "csv.reader(['a,b', 'c,d'])",
    "iter(iter([None, 1, 0]).__next__, 0)",
    "iter(iter([1]).__next__, 0)",
    "it.product('ab')",
    "it.product([])",
    "it.product()",
    "it.permutations('ab')",
    "it.permutations('', 1)",
    "it.permutations('', 0)",
    "it.chain([], [None], [1])",
    "it.chain.from_iterable([[], [2]])",
    "it.groupby('aab')",
    "next(it.groupby('aab'))[1]",
    *(f"{fn}(OrderedDict(a=1, b=2){view})" for fn in ("iter", "reversed") for view in ("", ".keys()", ".values()", ".items()")),
)
SUBCLASSES = {"pairwise": "[1, 2]", "filterfalse": "bool, [None]",
              "product": "'ab'", "permutations": "'ab'", "chain": "[1]", "groupby": "'ab'"}


def program(name: str) -> str:
    src = (HERE / f"{name}.txt").read_text(encoding="utf-8")
    if name == "iterators":
        rows = [f"exercise({i}, lambda: {expr})" for i, expr in enumerate(ITERATORS)]
        for base, args in SUBCLASSES.items():
            rows.append(f"""
class Sub_{base}(it.{base}):
    def __next__(self):
        print("override", "{base}", type(sys.exception()).__name__)
        raise StopIteration("payload")

exercise("{base}", lambda: Sub_{base}({args}))
print("base", clean(it.{base}.__next__(Sub_{base}({args}))))
""")
        src += "\n".join(rows)
    return src


@pytest.mark.parametrize("name", ["state", "getters", "translate", "star", "iterators", "namespace", "file"])
def test_runtime_own_throws(name: str, tmp_path: Path) -> None:
    if shutil.which("g++") is None:
        pytest.skip("needs g++")
    source = tmp_path / "prog.py"
    source.write_text(program(name), encoding="utf-8")
    env = dict(os.environ, PYTHONHASHSEED="0")
    want = subprocess.run([sys.executable, "-P", "-s", str(source)], cwd=tmp_path, env=env, capture_output=True, check=True)
    got = subprocess.run([str(build(source, source.name, notes=False))], cwd=tmp_path, env=env, capture_output=True, check=True)
    assert want.stdout and (want.stdout, want.stderr) == (got.stdout, got.stderr)
