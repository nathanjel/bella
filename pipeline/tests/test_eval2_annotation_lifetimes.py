"""An annotation can outlive its module. Its code must not keep the namespace alive after it dies."""
from __future__ import annotations

import gc
import os
from pathlib import Path
import subprocess
import sys
import weakref

from pipeline.l2.eval2 import Interpreter

HERE = Path(__file__).resolve().parent
ENTRIES = {
    "function": "def f(arg: token): pass\nentry = f.__annotate__\ndel f",
    "method": "class C:\n    def f(self, arg: token): pass\nentry = C.f.__annotate__\ndel C",
    "cls": "class C:\n    arg: token\nentry = C.__annotate__\ndel C",
    "module": "arg: token\nentry = __annotate__",
    "lazy_alias": "type A = token\nentry = A.evaluate_value\ndel A",
    "lazy_bound": "def f[T: token](): pass\nentry = f.__type_params__[0].evaluate_bound\ndel f",
    "lazy_constraints": "def f[T: (token, int)](): pass\nentry = f.__type_params__[0].evaluate_constraints\ndel f",
    "lazy_default": "def f[T = token](): pass\nentry = f.__type_params__[0].evaluate_default\ndel f",
}


def test_eval2_annotation_lifetimes(tmp_path: Path) -> None:
    for name, body in ENTRIES.items():
        (tmp_path / f"{name}.py").write_text(f"class Marker: pass\nmarker = Marker()\ntoken = 42\n{body}\n", encoding="utf-8")
    source = (HERE / "eval2_annotation_lifetimes.txt").read_text(encoding="utf-8")
    (tmp_path / "main.py").write_text(source.replace("NAMES", repr(tuple(ENTRIES))), encoding="utf-8")

    def run(*args: str) -> tuple[int, str, str]:
        result = subprocess.run([sys.executable, "-P", "-s", *args, "main.py"], cwd=tmp_path, capture_output=True,
                                env=dict(os.environ, PYTHONHASHSEED="0", PYTHONPATH=str(tmp_path)), text=True, timeout=120)
        return result.returncode, result.stdout, result.stderr

    reference = run()
    assert reference[0] == 0 and not reference[2], reference
    assert len(reference[1].splitlines()) == len(ENTRIES) * 5 + 2
    assert run(str(HERE.parent / "l2/run.py")) == reference


def test_prelude_annotations_release_interpreter() -> None:
    interp = Interpreter()
    interp.load_runtime()
    ref = weakref.ref(interp)
    del interp
    gc.collect()
    assert ref() is None
