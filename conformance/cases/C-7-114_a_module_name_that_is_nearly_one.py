# clause: C-7-114
# spec: sections 7 and 8 (sys.excepthook, uncaught exceptions), D-28
# status: P1
# source: RL-493, RL-495, Lib/traceback.py and Python/pythonrun.c (_PyErr_Display)
# deviation: D-28
"""A missing name near json gets a suggestion on CPython. When the formatter itself
fails on an integer name, the original exception still reaches standard error."""
import sys

try:
    import jsn  # type: ignore[import-not-found]  # noqa: F401
except ModuleNotFoundError as missing:
    print(type(missing).__name__, missing.name)
    sys.excepthook(type(missing), missing, missing.__traceback__)

raise ModuleNotFoundError("integer name", name=42)  # type: ignore[arg-type]
