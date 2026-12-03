#!/usr/bin/env python3
"""Build the tests' extension `_bella_mpd` (harness_ext.cpp over runtime/src/decimal_core.hpp and the vendored libmpdec) for
the Python running this script, into build/decimal-harness/. Prints the directory to put on sys.path. Rebuilds only when a
source is newer than the module.

    python3 tools/decimal/build_ext.py
"""
from __future__ import annotations

import subprocess
import sys
import sysconfig
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "build" / "decimal-harness"
LIBMPDEC = ROOT / "runtime" / "vendor" / "mpdecimal-4.0.0"
SOURCES = [ROOT / "tools" / "decimal" / "harness_ext.cpp", ROOT / "runtime" / "src" / "decimal_core.hpp"]
FLAGS = ["-O2", "-fPIC", "-fvisibility=hidden", "-DCONFIG_64", "-DASM", "-DNDEBUG"]


def build() -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    module = OUT / ("_bella_mpd" + sysconfig.get_config_var("EXT_SUFFIX"))
    inputs = [*SOURCES, *LIBMPDEC.glob("*.c"), *LIBMPDEC.glob("*.h")]
    if module.exists() and all(p.stat().st_mtime <= module.stat().st_mtime for p in inputs):
        return OUT
    objects = []
    for c in sorted(LIBMPDEC.glob("*.c")):
        o = OUT / (c.stem + ".o")
        if not o.exists() or o.stat().st_mtime < c.stat().st_mtime:
            subprocess.run(["gcc", *FLAGS, "-w", "-c", str(c), "-o", str(o)], check=True)
        objects.append(str(o))
    include = sysconfig.get_paths()["include"]
    subprocess.run(["g++", "-std=c++26", *FLAGS, "-Wall", "-Wextra", "-I", include, "-shared", "-Wl,-Bsymbolic",
                    str(SOURCES[0]), *objects, "-o", str(module)], check=True)
    return OUT


if __name__ == "__main__":
    print(build())
    sys.exit(0)
