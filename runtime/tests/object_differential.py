#!/usr/bin/env python3
"""runtime/include/bella/object.hpp against CPython and the reference model, in lockstep.

    python3 runtime/tests/object_differential.py --cxx g++ --std c++26 --iterations 3000 [--seed N]

TODO task 3's done-when: "the C++ object model passes the same stateful test through a thin
Python binding". The oracle's random programs (refmodel/oracle.py) run three ways at once: on the
reference model, on CPython's classes, and on the header through runtime/tests/object_binding.cpp
(built here, loaded with ctypes). After every operation the header's outcome and the deaths it
logged must equal CPython's, and after every operation every attribute of every object is read
through the header's inline caches and compared with CPython. The header runs in its checking
mode: a cached read is compared with the generic lookup, and an object dying while an entry a live
class still validates names it, or a cached read of a dead borrowed `found`, stops the run.
"""
from __future__ import annotations

import argparse
import ast
import ctypes
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from refmodel.oracle import Mismatch, World  # noqa: E402


def compile_binding(cxx: str, std: str, out: Path, sanitize: bool = False) -> None:
    src = ROOT / "runtime" / "tests" / "object_binding.cpp"
    flags = ["-fsanitize=address,undefined", "-fno-omit-frame-pointer"] if sanitize else []
    subprocess.run([cxx, f"-std={std}", "-O1", "-g", "-shared", "-fPIC", "-Wall", "-Wextra", *flags,
                    f"-I{ROOT / 'runtime' / 'include'}", str(src), "-o", str(out)], check=True)


def build(cxx: str, std: str, out: Path, sanitize: bool = False) -> ctypes.CDLL:
    compile_binding(cxx, std, out, sanitize)
    lib = ctypes.CDLL(str(out))
    lib.bw_new.argtypes = [ctypes.c_int]
    lib.bw_new.restype = ctypes.c_void_p
    lib.bw_free.argtypes = [ctypes.c_void_p]
    for fn in (lib.bw_apply, lib.bw_sweep, lib.bw_deaths):
        fn.restype = ctypes.c_char_p
    lib.bw_apply.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.bw_sweep.argtypes = [ctypes.c_void_p]
    lib.bw_deaths.argtypes = [ctypes.c_void_p]
    lib.bw_hits.argtypes = [ctypes.c_void_p]
    lib.bw_hits.restype = ctypes.c_ulonglong
    lib.bw_store_hits.argtypes = [ctypes.c_void_p]
    lib.bw_store_hits.restype = ctypes.c_ulonglong
    lib.bw_init_hits.argtypes = [ctypes.c_void_p]
    lib.bw_init_hits.restype = ctypes.c_ulonglong
    return lib


def encode(op: tuple[Any, ...]) -> str:
    def value(v: Any) -> str:
        if isinstance(v, tuple) and v[0] == "O":
            return f"o:{v[1]}"                # ("O", 3): one of the program's objects
        if isinstance(v, tuple):
            return f"t:{v[1][1:]}"            # ("T", "t5")
        return f"i:{v}"
    kind, *args = op

    def key(k: Any) -> str:
        return f"S:{k[1]}" if isinstance(k, tuple) else f"k:{k}" if isinstance(k, int) else f"n:{k}"

    if kind in ("ns_store", "ns_iter_store"):
        return f"{kind} {args[0]} {args[1]} {value(args[2])}"
    if kind in ("ns_set", "ns_setdefault"):
        return f"{kind} {args[0]} {key(args[1])} {value(args[2])}"
    if kind == "ns_del":
        return f"ns_del {args[0]} {key(args[1])}"
    if kind == "ns_update":
        return f"ns_update {args[0]} {','.join(key(k) for k in args[1])} {','.join(value(v) for v in args[2])}"
    if kind == "ring":                        # classes, name, extra, tags, weaks, reviver, hold
        classes, name, extra, tags, weaks, reviver, hold = args
        listed = ",".join(str(c) for c in classes)
        tagged = ",".join(t[1][1:] for t in tags) or "-"
        weak = ",".join("N" if w is None else ("T" if w else "F") for w in weaks) or "-"
        return f"ring {listed} {name} {extra} {tagged} {weak} {reviver or '-'} {'-' if hold is None else hold}"
    if kind == "get":
        return f"get {args[0]} {args[1]} {int(args[2])}"
    if kind == "store_run":
        return f"store_run {args[0]} {args[1]} {','.join(str(v) for v in args[2])}"
    if kind == "attribute_run":
        return f"attribute_run {args[0]} {args[1]} {args[3]} " + " ".join(f"{n} {'-' if v is None else value(v)}" for n, v in args[2])
    if kind == "table":                       # each step: its name, then a walk's step or a shared start's two numbers, then its keys
        plain = {"walk": 1, "shared": 2}
        return "table " + " ".join(f"{w} {' '.join(str(a) if i < plain.get(w, 0) or a == 'popitem' else key(a) for i, a in enumerate(rest))}".strip()
                                   for w, *rest in args[0])
    if kind == "construct":
        return f"construct {args[0]} {','.join(str(v) for v in args[1])}"
    if kind in ("set", "set_class_attr"):
        return f"{kind} {args[0]} {args[1]} {value(args[2])}"
    if kind == "finaliser":
        return f"finaliser {args[0]} {args[1]} {args[2]} {args[3]} {value(args[4])}"
    if kind == "revive":
        return f"revive {args[0]} {args[1]} {value(args[2])}"
    if kind == "del_dict":
        probe = "- - - -" if args[4] is None else f"{args[4][0]} {value(args[4][1])} {args[4][2]} {value(args[4][3])}"
        return f"del_dict {args[0]} {args[1]} {args[2]} {value(args[3])} {probe}"
    if kind == "probe":
        n1, n2, *tags = args[2]
        return f"probe {args[0]} {int(args[1])} {n1} {n2} " + " ".join(value(t) for t in tags)
    if kind == "replace_dict":
        return f"replace_dict {args[0]} {-1 if args[1] is None else args[1]}"
    if kind == "install_descriptor":
        return f"install_descriptor {args[0]} {args[1]} {int(args[2])}"
    return " ".join(str(x) for x in (kind, *args))


def answer(raw: bytes) -> Any:
    text = raw.decode()
    if text.startswith("MODEL ERROR"):
        raise Mismatch(f"object.hpp: {text}")
    return ast.literal_eval(text)


# Worlds that once failed, run first with cycles whatever the seed. RL-20 in a collection (2026-11-29): the world's end
# collects a cycle of B's objects with A and B, A cleared first; B had left A's list of subclasses, so A's new version did
# not reach it, and B's entry for A's descriptor was valid as the descriptor died (refmodel test_cases, rl_20). RL-1243
# (2026-12-19): the same for A's finaliser, B's entry for it made by the collection itself, as it asked the class of B's object
REGRESSIONS: list[list[tuple[Any, ...]]] = [
    [("install_descriptor", 0, "z", False), ("set", 1, "x", ("O", 3)), ("set", 3, "s", ("O", 1))],
    [("set", 2, "t", ("O", 0)), ("set", 2, "z", ("O", 2)), ("collect", 0), ("finaliser", 0, "give", 0, "attr", ("T", "t8"))],
    # RL-1244 (2026-12-19): the first object gives A's keys their order; the second stores the other way round and has its dict
    # asked for; the names it lacks find the keys full, and its values still go in the keys' order
    [("attribute_run", 0, 0, (("x", ("T", "t901")), ("y", ("T", "t902"))), "drop"),
     ("attribute_run", 0, 30, (("y", ("T", "t903")), ("x", ("T", "t904")), ("=", None), ("k", None), ("w", None), ("s", None)), "drop")],
    # Cloning into an empty namespace fills its own cells, including a builtin's shadow.
    # A str subclass in the next clone makes it general, even across a subsequent clear.
    [("ns_new", 0), ("ns_read", 0, 3), ("ns_clear", 0), ("ns_update", 0, ("b", "abs", "a"), (7, 8, 9)),
     ("ns_read", 0, 3), ("ns_delete", 0, 3), ("ns_read", 0, 3), ("ns_clear", 0),
     ("ns_update", 0, ("a", ("S", "abs")), (10, 11)), ("ns_read", 0, 3),
     ("ns_clear", 0), ("ns_update", 0, ("abs",), (12,)), ("ns_read", 0, 3)],
]


def run(lib: ctypes.CDLL, iterations: int, seed: int, ops_per_world: int = 60, cycles: bool = False) -> tuple[int, int, int, int, int, int]:
    """Returns (worlds, operations, deaths compared, cache hits in the header, store sites' hits in it, class calls' hits). With `cycles`, the worlds make cycles and
    collect them (refmodel World(cycles=True)): a collection's deaths are compared as a multiset (D-04)."""
    rng = random.Random(seed)
    worlds = ops = deaths = hits = store_hits = init_hits = 0
    fixed = list(REGRESSIONS) if cycles else []
    while ops < iterations or fixed:
        world = World(cycles=cycles, namespaces=True)
        cpp = lib.bw_new(1)
        worlds += 1
        script = fixed.pop(0) if fixed else None
        try:
            for step in range(ops_per_world if script is None else len(script)):
                op = world.random_op(rng) if script is None else script[step]
                world.apply(op)                           # the model against CPython
                assert world.last is not None
                real = world.last[1]
                if real == ("value", "D-49"):             # neither the model nor CPython did it (World.d49): nor does the header
                    ops += 1
                    continue
                got = answer(lib.bw_apply(cpp, encode(op).encode()))
                if got != real:
                    raise Mismatch(f"{op}: object.hpp {got!r} != cpython {real!r}\nlog:\n" + "\n".join(map(repr, world.log)))
                died = answer(lib.bw_deaths(cpp))
                if op[0] == "collect":
                    died.sort(key=repr)
                if died != world.last_deaths:
                    raise Mismatch(f"{op}: deaths in object.hpp {died} != in cpython {world.last_deaths}\nlog:\n"
                                   + "\n".join(map(repr, world.log)))
                deaths += len(died)
                world.sweep()
                swept = answer(lib.bw_sweep(cpp))
                real_sweep = world.real_sweep()
                if swept != real_sweep:
                    bad = next(i for i, (a, b) in enumerate(zip(swept, real_sweep, strict=True)) if a != b)
                    raise Mismatch(f"after {op}: object.hpp read {swept[bad]!r}, cpython {real_sweep[bad]!r} "
                                   f"(object {bad // 10}, name {bad % 10})\nlog:\n" + "\n".join(map(repr, world.log)))
                ops += 1
            hits += lib.bw_hits(cpp)
            store_hits += lib.bw_store_hits(cpp)
            init_hits += lib.bw_init_hits(cpp)
        finally:
            lib.bw_free(cpp)
            world.close()
    return worlds, ops, deaths, hits, store_hits, init_hits


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cxx", default="g++")
    ap.add_argument("--std", default="c++26")
    ap.add_argument("--iterations", type=int, default=3000)
    ap.add_argument("--seed", type=int, default=20261102)
    ap.add_argument("--sanitize", action="store_true", help="the header under AddressSanitizer and UBSan")
    ap.add_argument("--cycles", action="store_true", help="worlds that make cycles and collect them (the cycle collector)")
    args = ap.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        if args.sanitize and not os.environ.get("BELLA_ASAN_CHILD"):
            # ASan must be loaded before the interpreter: build, find the runtime the library links
            # (on some distributions libasan.so is a linker script), and run again with it preloaded
            out = Path(tmp) / "libbella_object_binding.so"
            compile_binding(args.cxx, args.std, out, sanitize=True)
            ldd = subprocess.run(["ldd", str(out)], capture_output=True, text=True, check=True).stdout
            def linked(name: str) -> str:
                return next(line.split("=>")[1].split()[0] for line in ldd.splitlines() if name in line)
            # libstdc++ too: the interpreter does not load it, and ASan's __cxa_throw interceptor
            # needs the real one when it starts (some GCC releases fail a CHECK without it)
            preload = f"{linked('libasan')} {linked('libstdc++')}"
            env = dict(os.environ, LD_PRELOAD=preload, ASAN_OPTIONS="detect_leaks=0:verify_asan_link_order=0", BELLA_ASAN_CHILD="1")
            return subprocess.run([sys.executable, *sys.argv], env=env, check=False).returncode
        lib = build(args.cxx, args.std, Path(tmp) / "libbella_object_binding.so", args.sanitize)
        try:
            worlds, ops, deaths, hits, store_hits, init_hits = run(lib, args.iterations, args.seed, cycles=args.cycles)
        except Mismatch as exc:
            print(f"MISMATCH (seed {args.seed}):\n{exc}", file=sys.stderr)
            return 1
    print(f"object.hpp{' with cycles' if args.cycles else ''}: {ops} operations over {worlds} worlds, seed {args.seed}: header == model == CPython; "
          f"{deaths} deaths in CPython's order; {hits} inline cache hits, {store_hits} store site hits, {init_hits} class call hits")
    return 0


if __name__ == "__main__":
    sys.exit(main())
