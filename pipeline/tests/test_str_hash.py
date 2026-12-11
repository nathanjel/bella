"""A str's and a bytes object's hash is CPython's siphash13 of its units under any fixed seed: every length up to five
blocks, each of the three widths, compiled against CPython (the round inlined, 2026-12-11; the dicts row)."""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline.build import build

PROGRAM = """\
texts = []
for n in range(41):
    texts.append("k" * n)
    texts.append("".join(chr(0x61 + (i * 7) % 26) for i in range(n)))
    texts.append("\\xe9" * n)
    texts.append("\\u0101b" * n)
    texts.append("\\U0001f600a" * n)
for t in texts:
    print(len(t), hash(t), hash(t.encode("utf-8", "surrogatepass")))
print(hash(memoryview(b"abcdefghij")), hash(b"abcdefghijklmnopq"[3:]))
"""


def test_str_and_bytes_hashes_are_cpythons_under_three_seeds() -> None:
    if shutil.which("g++") is None:
        return
    with tempfile.TemporaryDirectory() as tmp:
        main = Path(tmp, "prog.py")
        main.write_text(PROGRAM, encoding="utf-8")
        exe = str(build(main, str(main)))
        for seed in ("0", "1", "4294967295"):
            env = dict(os.environ, PYTHONHASHSEED=seed)
            ours = subprocess.run([exe], capture_output=True, text=True, check=False, env=env, cwd=tmp)
            ref = subprocess.run([sys.executable, "prog.py"], capture_output=True, text=True, check=False, env=env, cwd=tmp)
            assert ours.returncode == 0, ours
            assert ours.stdout == ref.stdout, seed
