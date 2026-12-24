"""Question 109. Compare every turn including misses inside an expression and at entry."""
import os
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

from pipeline.build import build

VALUES = ("0.0", "-0.0", "5e-324", "2.2e-308", "1.7976931348623157e308", "float('inf')", "-float('inf')",
          "float('nan')", "0.1", "1e16", "-1.0", "0.5",
          *(f"{sign}float.fromhex('{v}')" for sign in ("", "-") for v in (
              "0x1.fffffffffffffp-256", "0x1p-255", "0x1.0000000000001p-255", "0x1.fffffffffffffp+256", "0x1p+257")))
ARITH = ("+", "-", "*", "/")
ORDER = ("==", "!=", "<", ">", "<=", ">=")
ACTIONS = (*(f"z = z {op} y" for op in ARITH), *(f"z {op}= y" for op in ARITH),
           "z = -z", "z = abs(z)", "z = (z * y) + (z - y)",
           "if z >= 0.0:\n    z = z ** 0.5", "if z >= 0.0:\n    z **= 0.5",
           *(f"if z {op} y:\n    print('taken')\n    z = y" for op in ORDER))


def program_text() -> str:
    lines = []
    for tag, action in enumerate(ACTIONS):
        lines.extend(["z = x", "saved = 0.0", "for i in range(2):", "    try:", "        saved = z * 1.0"])
        lines.extend("        " + line for line in action.splitlines())
        lines.extend(["    except (ZeroDivisionError, OverflowError) as e:", "        print(type(e).__name__)",
                      f"    trace({tag}, i, x, y, z, saved)"])
    template = Path(__file__).with_name("double_locals.txt").read_text()
    return template.replace("INPUTS", "(" + ", ".join(VALUES) + ")").replace("ACTION", "\n    ".join(lines))


def test_double_locals(tmp_path: Path) -> None:
    program = tmp_path / "prog.py"
    program.write_text(program_text())
    env = dict(os.environ, PYTHONHASHSEED="0")
    expected = subprocess.check_output([sys.executable, "-P", "-s", str(program)], cwd=tmp_path, env=env)
    assert sum(line.split()[0].isdigit() and len(line.split()) == 6 for line in expected.splitlines()) == (
        len(VALUES)**2 * len(ACTIONS) * 2)
    if shutil.which("g++"):
        for setting in ("off", "on"):
            with patch.dict(os.environ, BELLA_DOUBLE_LOCALS=setting, BELLA_ORACLE="on", BELLA_CHECK_LAYOUT="on"):
                binary = build(program, program.name, notes=False, keep=program.with_suffix(".cpp"))
            actual = subprocess.check_output([str(binary)], cwd=tmp_path, env=env)
            assert actual == expected
            text = program.with_suffix(".cpp").read_text()
            enabled = setting == "on" and os.environ.get("BELLA_FLOAT_WORDS") != "off"
            assert ("Obj::float_fits(" in text) == enabled
            if enabled:
                assert "rt::is_builtin_abs(" in text and "std::fabs(" in text
                assert text.count("rt::pow_plain(") == 2
                assert text.count("!= 0.0 && Obj::float_fits(") >= 2
                for op in ORDER:
                    assert f" {op} f_dt" in text
