"""python -m tools.bella_lint [options] file.py ..."""

import argparse
import os
import re
import subprocess
import sys
import tokenize
from pathlib import Path

from . import Finding, lint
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


def main() -> int:
    parser = argparse.ArgumentParser(prog="bella-lint", description=__doc__)
    parser.add_argument("--explain", choices=RULES.keys(), metavar="ID")
    for option in ("--select", "--ignore"):
        parser.add_argument(option, action="append", default=[], metavar="ID[,ID...]")
    parser.add_argument("--strict-types", action="store_true", help="also check the dialect contract with mypy")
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
        return 0
    if not args.files:
        parser.error("provide a Python file or --explain ID")

    def codes(options: list[str]) -> set[str]:
        ids = {code.strip() for opt in options for code in opt.split(",")}
        if unknown := ids - RULES.keys():
            parser.error("unknown rule " + ", ".join(sorted(unknown)))
        return ids

    select, ignore = codes(args.select), frozenset(codes(args.ignore))
    status = 0
    groups: dict[bool, list[str]] = {False: [], True: []}
    for path in args.files:
        try:
            with tokenize.open(path) as f:
                results = lint(f.read(), path, lean=args.fidelity == "lean", syntax_warnings_off=args.syntax_warnings == "off",
                               select=select or None, ignore=ignore)
        except (SyntaxError, UnicodeError, OSError) as exc:
            line, col, message = (exc.lineno or 1, exc.offset or 1, exc.msg) if isinstance(exc, SyntaxError) else (1, 1, str(exc))
            print(Finding(line, col, type(exc).__name__, message).format(path))
            status = 2
            continue
        for result in results:
            print(result.format(path))
            status = max(status, 1)
        groups[Path(path).resolve().parent == ROOT / "targets/drivers"].append(path)
    if args.strict_types:
        for drivers, files in groups.items():
            if files:
                status = max(status, strict(files, drivers))
    return status


if __name__ == "__main__":
    sys.exit(main())
