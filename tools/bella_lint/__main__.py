"""python -m tools.bella_lint [options] file.py ..."""

import argparse
import os
import re
import subprocess
import sys
import tokenize
import tomllib
from functools import cache
from pathlib import Path

from . import Finding, file_error, lint
from .rules import REGISTER, ROOT, RULES


def strict(files: list[str], drivers: bool) -> int:
    env = os.environ.copy()
    flags = ["--strict", "--warn-unreachable", "--disallow-any-explicit", "--python-version", "3.15",
             "--show-column-numbers", "--show-error-codes", "--no-color-output", "--no-error-summary"]
    if drivers:
        flags.append("--follow-imports=silent")
        env["MYPYPATH"] = str(ROOT / "targets/vendor")
    result = subprocess.run([sys.executable, "-m", "mypy", *flags, "--", *files],
                            env=env, text=True, capture_output=True)
    for line in result.stdout.splitlines():
        match = re.fullmatch(r"(.+?):(\d+)(?::(\d+))?: (?:error|note|warning): (.*?)(?:  \[([\w-]+)\])?", line)
        if match:
            path, row, col, message, code = match.groups()
            rule = f"mypy[{code}]" if code else "mypy"
            print(Finding(int(row), int(col or 1), rule, message).format(path))
        else:
            print(line)
    if result.stderr:
        print(result.stderr, file=sys.stderr, end="")
    return result.returncode


def policy(directory: Path) -> tuple[set[str] | None, frozenset[str], bool]:
    """Like closed_world.program_policy, stop at the nearest bella.toml even if it omits this table."""
    for parent in (directory, *directory.parents):
        path = parent / "bella.toml"
        if not path.is_file():
            continue
        try:
            table = tomllib.loads(path.read_text(encoding="utf-8")).get("lint", {})
        except (ValueError, OSError) as exc:
            raise ValueError(f"{path}: {exc}") from exc
        if not isinstance(table, dict) or not isinstance(table.get("strict_types", False), bool):
            raise ValueError(f"{path}: expected a [lint] table with an optional boolean strict_types")
        if unknown := table.keys() - {"select", "ignore", "strict_types"}:
            raise ValueError(f"{path}: unknown [lint] setting {', '.join(sorted(unknown))}")
        for key in ("select", "ignore"):
            values = table.get(key, [])
            if not isinstance(values, list) or not all(isinstance(v, str) and v in RULES for v in values):
                raise ValueError(f"{path}: [lint] {key} must be a list of known rule IDs, got {values!r}")
        return (set(table["select"]) if "select" in table else None,
                frozenset(table.get("ignore", [])), table.get("strict_types", False))
    return None, frozenset(), False


def main() -> int:
    parser = argparse.ArgumentParser(prog="bella-lint", description=__doc__)
    parser.add_argument("--explain", choices=sorted(RULES.keys() | REGISTER.keys()), metavar="ID")
    for option in ("--select", "--ignore"):
        parser.add_argument(option, action="append", metavar="ID[,ID...]")
    parser.add_argument("--strict-types", action=argparse.BooleanOptionalAction, help="also check the dialect contract with mypy")
    parser.add_argument("--fidelity", choices=("exact", "lean"), default="exact")
    parser.add_argument("--syntax-warnings", choices=("on", "off"), default="on")
    parser.add_argument("files", nargs="*")
    args = parser.parse_args()
    if args.explain:
        code = args.explain
        print(code)
        if code in REGISTER:
            for field in ("summary", "observable", "note"):
                if value := REGISTER[code].get(field):
                    print(value)
        else:
            print(RULES[code].message)
        if code == "D-78":
            print("The check looks for __enter__/__exit__ and __aenter__/__aexit__ bindings in a class body. "
                  "Assignments and decorators can install descriptors. It checks for a missing partner only with "
                  "known bases. It cannot see methods installed after the class statement or by a metaclass, "
                  "or the methods on an instance of an imported class.")
        if code == "D-33":
            print("Imports by a str subclass are not checked yet. They need the typed increment (also E-04).")
        if code in RULES and RULES[code].lint == "no" and RULES[code].message:
            print("Partial syntax check only.", RULES[code].pattern)
        return 0
    if not args.files:
        parser.error("provide a Python file or --explain ID")

    def codes(options: list[str]) -> set[str]:
        ids = {code.strip() for opt in options for code in opt.split(",")}
        if unknown := ids - RULES.keys():
            parser.error("unknown rule " + ", ".join(sorted(unknown)))
        return ids

    select = codes(args.select) if args.select else None
    ignore = frozenset(codes(args.ignore)) if args.ignore else None
    defaults = cache(policy)
    status = 0
    groups: dict[bool, list[str]] = {False: [], True: []}
    for path in args.files:
        directory = Path(path).resolve().parent
        try:
            chosen, skipped, typed = defaults(directory)
        except ValueError as exc:
            parser.error(str(exc))
        if select is not None:
            chosen = select
            skipped = skipped - select
        if ignore is not None:
            skipped = ignore
        try:
            with tokenize.open(path) as f:
                results = lint(f.read(), path, lean=args.fidelity == "lean", syntax_warnings_off=args.syntax_warnings == "off",
                               select=chosen, ignore=skipped)
        except (SyntaxError, UnicodeError, OSError) as exc:
            print(file_error(exc).format(path))
            status = 2
            continue
        for result in results:
            print(result.format(path))
            status = max(status, 1)
        if args.strict_types is not None:
            typed = args.strict_types
        if typed:
            groups[directory == ROOT / "targets/drivers"].append(path)
    for drivers, files in groups.items():
        if files:
            status = max(status, strict(files, drivers))
    return status


if __name__ == "__main__":
    sys.exit(main())
