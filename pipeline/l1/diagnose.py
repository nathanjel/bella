"""The evaluator launcher's file parser. Run only under the pin with -I -S.

Importing _ctypes itself can reserve a file descriptor for libffi. Keep that
state in this process, along with a private import path and module cache.
"""
import ctypes
import marshal
import os
import sys

_fopen = ctypes.pythonapi["Py_fopen"]
_fopen.argtypes = [ctypes.py_object, ctypes.c_char_p]
_fopen.restype = ctypes.c_void_p
_parse = ctypes.pythonapi["PyRun_FileEx"]
_parse.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int,
                   ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int]
_parse.restype = ctypes.py_object


def diagnose(path: str) -> None:
    """Py_file_input, closeit=1, NULL globals and locals. Even if the source
    now parses, run_eval_code_obj rejects NULL globals before PyEval_EvalCode.
    """
    filename = os.fsencode(path)
    try:
        _parse(_fopen(path, b"rb"), filename, 257, None, None, 1)
    except (SyntaxError, UnicodeDecodeError, SystemError) as exc:
        marshal.dump((type(exc).__name__, exc.args), sys.stdout.buffer)
        return
    raise AssertionError("PyRun_FileEx accepted NULL globals")


if __name__ == "__main__":
    diagnose(sys.argv[1])
