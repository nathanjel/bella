"""Run a program through the frontend, wf1, to-anf, wf2 and eval2, as `python program.py` would.

    python pipeline/l2/run.py [--modules program|closure] [--lock LOCK] program.py [args...]

The same runner as pipeline/l1/run.py (its docstring has the conventions: refusals exit 70, an
uncaught exception exits 1 with its last line), with the program and the modules the module
system runs lowered on to L2 and run by eval2.
"""
import sys

STARTUP = list(sys.modules)     # what CPython imported before this script's first line

import os  # noqa: E402

if __name__ == "__main__":
    os.environ.setdefault("PYTHONHASHSEED", "0")
    # Do not resolve even the launcher's pathlib through PYTHONPATH.
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
    sys.path.insert(0, root)
    try:
        import pipeline.l1.run as run1
    finally:
        sys.path.pop(0)
    raise SystemExit(run1.main(sys.argv[1:], level=2, startup=STARTUP))
