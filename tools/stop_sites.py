"""Compare the stop inventory with the diagnostic expressions in Bella's sources."""
from __future__ import annotations

import ast
import csv
import json
import re
import tomllib
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple


class Site(NamedTuple):
    name: str
    template: str


def template(text: str) -> str:
    return re.sub(r"\{[^{}]*\}", "{}", text)


def expression(node: ast.expr, constants: dict[str, str]) -> str:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        return constants.get(node.id, "{}")
    if isinstance(node, ast.JoinedStr):
        return "".join(expression(v, constants) for v in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return expression(node.left, constants) + expression(node.right, constants)
    return "{}"


# These Unsupported raises guard intermediate shapes, the host prologue and
# stdlib substitutions. A new diagnostic must be reviewed even in these passes.
INTERNAL = {
    "pattern {} (line {})", "unexpected generator expression prologue",
    "f-string part {}", "t-string part {}", "several assignment targets must be desugared first",
    "annotations must be desugared first (line {})", "imports must be desugared first (line {})",
    "type aliases must be desugared first (line {})", "statement {} (line {})",
    "decorators must be desugared first", "type parameters must be desugared first ({}, line {})",
    "type parameters must be desugared first (class {}, line {})",
    "class bodies must be made explicit first (desugar-class-body)",
    "assignment target {} (line {})", "constant of type {}",
    "chained comparison must be desugared first", "walrus outside a desugared comparison",
    "expression {} (line {})", "{}: {} does not repeat CPython's signature",
    "{}: no function of CPython's for {}", "{}: no class of CPython's for {}",
}


def python_sites(path: Path) -> Iterator[tuple[int, str, str]]:
    source = path.read_text()
    if not any(key in source for key in ("refuse", "Unsupported", "DialectError", "CheckerRefusal", "bound nowhere")):
        return
    tree = ast.parse(source)
    constants = {n.targets[0].id: n.value.value for n in tree.body
                 if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
                 and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str)}
    parents = {child: n for n in ast.walk(tree) for child in ast.iter_child_nodes(n)}

    def scope(node: ast.AST) -> str:
        names = []
        while node in parents:
            node = parents[node]
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
                names.append(node.name)
        return ".".join(reversed(names)) or "<module>"

    # Resolve each call to the shared builtins visitor, async intrinsic and
    # prelude factories separately. A new factory argument is a new message.
    callers: dict[str, list[ast.Call]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name | ast.Attribute):
            key = node.func.id if isinstance(node.func, ast.Name) else node.func.attr
            if key in {"refuse", "_refuse", "_bella_refuse", "Unsupported", "DialectError", "CheckerRefusal",
                       "_async_stop", "Constant", "append", "_unwritten", "_absent", "_collector", "_object_graph"}:
                callers.setdefault(ast.unparse(node.func), []).append(node)
    for name, calls in callers.items():
        for call in calls:
            if not call.args:
                continue
            text = expression(call.args[0], constants)
            owner = scope(call)
            if name in {"_refuse", "_bella_refuse", "_bella.refuse"}:
                if path.name == "posix.py":
                    text += " (CPython has it; the runtime does not yet)"
                factory = owner.partition(".")[0]
                if (path.name, factory) in {("binascii.py", "_unwritten"), ("posix.py", "_absent"),
                                           ("gc.py", "_collector"), ("gc.py", "_object_graph")}:
                    for caller in callers.get(factory, []):
                        args = [expression(arg, constants) for arg in caller.args]
                        yield caller.lineno, owner, text.format(*args)
                    continue
            elif name in {"L.Unsupported", "Unsupported", "L.DialectError", "DialectError", "CheckerRefusal"}:
                if not isinstance(parents[call], ast.Raise) or text in INTERNAL:
                    continue
                if owner.endswith(".refuse"):
                    for caller in callers.get("self.refuse", []):
                        yield caller.lineno, scope(caller), text.replace("{}", expression(caller.args[1], constants), 1)
                    continue
                if name == "CheckerRefusal":
                    text = text.partition(":\n")[0]
            elif name == "ast.Constant" and owner == "_async_stop" and isinstance(call.args[0], ast.JoinedStr):
                for caller in callers.get(owner, []):
                    yield caller.lineno, scope(caller), text.replace("{}", expression(caller.args[0], constants), 1)
                continue
            elif path.name == "wf.py" and name == "self.errors.append" and "bound nowhere" in text:
                text = text.removeprefix("line {}: ").removesuffix(" (NameError at compile time)")
            else:
                continue
            yield call.lineno, owner, text


# The runtime uses ordinary narrow literals, adjacent literals and +. Only
# top-level operands contribute fixed text (e.g. absent_why("code", "replace")
# is one substitution, not two parts of the diagnostic).
STRING = r'"(?:\\.|[^"\\])*"'
FUNCTION = re.compile(
    r"^(?:(?=\S)(?:\[\[[\w:, ]+\]\]\s+)?[\w:<>,*& ]+?\s+|    (?=[A-Z]))"
    r"([\w:]+)\((?:[^;{}]|\{\})*\)\s*(?:const\s*)?\{", re.M)


def cpp_text(expr: str, constants: dict[str, str]) -> str:
    depth = start = 0
    pieces = []
    for token in re.finditer(STRING + r"|[()+]", expr + "+"):
        match token[0]:
            case "(":
                depth += 1
            case ")":
                depth -= 1
            case "+" if depth == 0:
                part = expr[start:token.start()].strip()
                start = token.end()
                if part.startswith("std::string(") and part.endswith(")"):
                    part = part[len("std::string("):-1].strip()
                if re.fullmatch(rf"(?:{STRING}\s*)+", part):
                    pieces.append(ast.literal_eval(f"({part})"))
                else:
                    pieces.append("{}.{} ({})" if part.startswith("absent_name(") else constants.get(part, "{}"))
    if depth or not pieces:
        raise ValueError(f"unrecognised diagnostic expression {expr!r}")
    return "".join(pieces)


def socket_operations(source: str) -> set[str]:
    """Arguments to deferred(), including the family and address checks."""
    operations = set(re.findall(r'\b(?:deferred|require_family|destination)\([^;{}]*?"(\w+)"\s*\)', source))
    # receive() checks the family only if it was asked for the sender.
    for flag, first, second in re.findall(r'\bname\s*=\s*(\w+)\s*\?\s*"(\w+)"\s*:\s*"(\w+)"', source):
        if flag in {"Ex", "Into"}:
            operations.update((first, second))
        elif flag == "from":
            operations.add(first)
    return operations


def path_reasons(source: str) -> Iterator[str]:
    """The two path-search lambdas take either a reason or a reason and a file."""
    for reason in re.findall(rf"\bstop\(\s*((?:{STRING}\s*)+)\)", source):
        yield cpp_text(reason, {})
    located = re.findall(rf"EntryHit::(?:Other|Portion),\s*\w+,\s*({STRING})", source)
    for args in re.findall(r"\bstop_at\(([^;]+)\);", source):
        located.extend(re.findall(rf"(?:{STRING}\s*)+", args))
    for reason in located:
        yield cpp_text(reason, {}) + ", '{}'"


def cpp_sites(path: Path) -> Iterator[tuple[int, str, str]]:
    source = path.read_text()
    if not any(key in source for key in ("NotImplemented", "no_memory_or_stop", "debug_refuse")):
        return
    # Mask comments without moving offsets or eating // inside a literal.
    source = re.sub(STRING + r"|//[^\n]*|/\*(?s:.*?)\*/",
                    lambda m: m[0] if m[0].startswith('"') else re.sub(r"[^\n]", " ", m[0]), source)
    functions = list(FUNCTION.finditer(source))
    direct = r"(?:throw|return)\s+(?:bella::)?NotImplemented"
    calls = direct + "|debug_refuse|no_memory_or_stop"
    if path.name == "staged.cpp":
        calls += "|not_staged|refused"
    pattern = rf"\b({calls})\s*\(((?:{STRING}|[^;\"{{}}])*)\)\s*;"
    matches = list(re.finditer(pattern, source))
    # Fail closed if a new spelling of a throw evades expression extraction.
    starts = {m.start() for m in matches}
    for stop in re.finditer(rf"\b{direct}\b", source):
        if stop.start() not in starts:
            raise ValueError(f"{path.name}: unrecognised {stop[0]} expression")
    for match in matches:
        function = next((f for f in reversed(functions) if f.start() <= match.start()), None)
        owner = function[1] if function else "<global>"
        call, arg = match.groups()
        if call == "no_memory_or_stop" and path.suffix == ".hpp":
            continue  # declaration
        if call == "no_memory_or_stop":
            arg = arg.rpartition(",")[2]
        if call == "refused" and (arg == "r->message" or owner == "not_staged"):
            continue  # manifest or the not_staged caller supplies the message
        context = source[function.start() if function else 0:match.start()]
        constants = {m[1]: ast.literal_eval(m[2]) for m in re.finditer(
            rf'\b(?:constexpr auto|const char\*)\s+(\w+)\s*=\s*({STRING})\s*;', context)}
        line = source.count("\n", 0, match.start()) + 1
        text = cpp_text(arg, constants)
        yield line, owner, text
        if path.name == "socket.cpp" and owner == "deferred":
            for operation in socket_operations(source):
                yield line, owner, text.format(operation)
        if path.name == "imports.cpp" and owner == "search_changed_path":
            for reason in path_reasons(source):
                yield line, owner, text.format("{}", reason)


def source_sites(root: Path) -> Iterator[tuple[Path, int, Site]]:
    files = [*(root / "runtime/src").glob("*.cpp"), *(root / "runtime/include").rglob("*.hpp"),
             *(root / "runtime/prelude").glob("*.py"), *(root / "runtime/shims").glob("*.py"),
             *(root / "pipeline/l1").glob("*.py"), root / "pipeline/oracle.py", root / "pipeline/build.py"]
    for path in sorted(files):
        if not path.exists() or path.name in {"eval1.py", "run.py"}:
            continue  # evaluator limits
        file = path.relative_to(root)
        counts: Counter[Site] = Counter()
        for line, owner, message in sorted(python_sites(path) if path.suffix == ".py" else cpp_sites(path)):
            if file == Path("pipeline/l1/modules.py") and owner.partition(".")[0] == "eval1_loader":
                continue  # the loader executes imported bodies under the evaluator
            if path.name == "int.hpp" and message in {
                "BigInt: value outside the 63-bit immediate range",
                "BigInt: {} left the 63-bit immediate range", "int ** negative exponent returns float",
            }:
                continue  # immediate arithmetic signals for the differential driver
            site = Site(f"{file}:{owner}", message)
            counts[site] += 1
            if counts[site] > 1:
                site = Site(f"{site.name}#{counts[site]}", message)
            yield file, line, site


def configured_sites(root: Path) -> Iterator[Site]:
    manifest = root / "manifest.toml"
    if manifest.exists():
        data = tomllib.loads(manifest.read_text())
        for table in ("entry_stops", "unstaged", "refused"):
            for key, message in data[table].items():
                yield Site(f"manifest.toml:{table}.{key}", message)
    build = root / "pipeline/build.py"
    if not build.exists():
        return
    lock = json.loads((root / "closure.lock.json").read_text())
    for func in ast.parse(build.read_text()).body:
        if not isinstance(func, ast.FunctionDef):
            continue
        if func.name == "unsupported_functions":
            for node in ast.walk(func):
                if isinstance(node, ast.Call) and ast.unparse(node.func) == "refused.setdefault":
                    pattern = expression(node.args[1], {})
                    for module, functions in lock["unsupported_functions"].items():
                        for name in functions:
                            yield Site("pipeline/build.py:unsupported_functions", pattern.format(module, name))
        if func.name == "main":
            for handler in ast.walk(func):
                if isinstance(handler, ast.ExceptHandler) and handler.type and "SyntaxError" in ast.unparse(handler.type):
                    yield Site("pipeline/build.py:main", "{}")  # the host supplies the exception text


def dispatch_sites(root: Path) -> Iterator[Site]:
    """The message keyed by each native exclusion, before any store prefix."""
    for filename, table in (("call.cpp", "ABSENT_BY_ENTRY"), ("imports.cpp", "EXCLUDED_MODULES")):
        path = Path("runtime/src") / filename
        if not (root / path).exists():
            continue
        source = (root / path).read_text()
        entries = re.search(rf"\b{table}\[\]\s*=\s*\{{(.*?)\}};", source, re.S)
        if not entries:
            continue
        reasons = {m[1]: cpp_text(m[2], {}) for m in re.finditer(
            rf"constexpr\s+std::string_view\s+(\w+)\s*=\s*((?:{STRING}\s*)+);", source)}
        for key, reason in re.findall(r'\{\s*"([^"]+)"\s*,\s*(\w+)\s*\}', entries[1]):
            if table == "EXCLUDED_MODULES":
                subject = f"importing '{key}'"
            elif key == "function:__new__":
                subject = "creating an instance of the built-in type 'function'"
            else:
                subject = key.replace(":", ".")
            yield Site(f"{path}:{table}", f"{subject} ({reasons[reason]})")


def assertion_files(root: Path) -> Iterator[str]:
    """Find stop assertions, including expected tuples and parameterised checks."""
    for path in sorted((root / "pipeline/tests").glob("test_*.py")):
        # Evaluator or replay, and a tolerated outcome.
        if path.name in {"test_eval_cleanup.py", "test_evaluator_warnings.py", "test_staging.py",
                         "test_type_attribute_stores.py"}:
            continue
        source = path.read_text()
        if not re.search(r"\b70\b|bella: not implemented", source):
            continue
        for node in ast.walk(ast.parse(source)):
            # A bare 70 is also common arithmetic test data.
            if isinstance(node, ast.Compare) and any(isinstance(op, ast.Eq) for op in node.ops):
                if not any(isinstance(c, ast.Constant) and c.value == 70 for c in ast.walk(node)):
                    continue
            elif isinstance(node, ast.Constant) and isinstance(node.value, str | bytes):
                text = node.value.decode(errors="replace") if isinstance(node.value, bytes) else node.value
                if not text.startswith("bella: not implemented"):
                    continue
            else:
                continue
            yield str(path.relative_to(root))
            break


def differences(root: Path, rows: list[dict[str, str]]) -> list[str]:
    locations = {site: f" ({path}:{line})" for path, line, site in source_sites(root)}
    found = set(locations)
    found.update(configured_sites(root))
    found.update(dispatch_sites(root))
    recorded: set[Site] = set()
    errors = []
    for row in rows:
        text = row.get("template") or template(row["message"])
        if row.get("template") and not re.fullmatch(".*".join(map(re.escape, text.split("{}"))), row["message"]):
            errors.append(f"message does not fit {text}: {row['message']}")
        for name in row.get("via", "").split():
            if name.endswith((":ABSENT_BY_ENTRY", ":EXCLUDED_MODULES")):
                recorded.add(Site(name, row["message"].removeprefix("a store to ")))
            if name in {"runtime/src/core.cpp:no_memory_or_stop", "runtime/src/gc.cpp:refuse_debugging",
                        "runtime/src/staged.cpp:refused"}:
                recorded.add(Site(name, "{}"))
        for name in row["site"].split():
            recorded.add(Site(name, text))
            if name in {"runtime/src/socket.cpp:deferred", "runtime/src/imports.cpp:search_changed_path"}:
                recorded.add(Site(name, template(row["message"])))
    for site in sorted(found - recorded):
        errors.append(f"missing: {site.name} {site.template}{locations.get(site, '')}")
    for site in sorted(recorded - found):
        errors.append(f"gone: {site.name} {site.template}")
    witnesses = " ".join(row.get("witness", "") for row in rows)
    for path in assertion_files(root):
        if path not in witnesses:
            errors.append(f"missing witness: {path}")
    return errors


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    with (root / "docs/conformance/stops.tsv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter="\t", quoting=csv.QUOTE_NONE))
    errors = differences(root, rows)
    for error in errors:
        print(error)
    raise SystemExit(int(bool(errors)))
