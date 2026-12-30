"""D-80. Hold CPython 3.15.2 and Bella to each answer, including every skipped check."""
from pathlib import Path

from pipeline.tests.test_async_define import PY, legs, run

INSTANCE = "TypeError isinstance() arg 2 must be a type, a tuple of types, or a union"
SUBCLASS = "TypeError issubclass() arg 2 must be a class, a tuple of classes, or a union"


def expected(*, bella: bool) -> str:
    lines = []
    for label, error, hook, fn in (("i", INSTANCE, "instance", "isinstance"), ("s", SUBCLASS, "subclass", "issubclass")):
        alias = f"TypeError {fn}() argument 2 cannot be a parameterized generic"
        for name, result in (("empty", "False"), ("base", "False"), ("list", error),
                             ("raises", "bases LookupError bases"), ("absent", error),
                             ("hook", f"{hook} True"), ("alias", alias)):
            if bella and name in ("empty", "base", "raises"):
                result = error
            before = "True" if result == "False" else result
            lines.extend([f"{label}-{name} {result}", f"{label}-{name}-before {before}",
                          f"{label}-{name}-after True", f"{label}-{name}-nested {result}"])
        lines.extend([f"{label}-hook-false {hook} False", f"{label}-union True", f"{label}-union-late True",
                      f"{label}-union-early {alias}", f"{label}-proxy-info {error}"])
    lines.extend(["union TypeError unsupported operand type(s) for |: 'type' and 'Empty'",
                  "proxy class True", "proxy-exact True", "proxy-empty " + (INSTANCE if bella else "class False"),
                  "first-list TypeError issubclass() arg 1 must be a class", "first-raises bases LookupError bases",
                  "first-absent TypeError issubclass() arg 1 must be a class", "first-hook subclass False",
                  "pattern TypeError class pattern must refer to a class",
                  "handler TypeError catching classes that do not inherit from BaseException is not allowed",
                  "register TypeError Invalid first argument to `register()`. empty is not a class or union type."])
    return "\n".join(lines) + "\n"


def test_isinstance_issubclass_class_information(tmp_path: Path) -> None:
    src = tmp_path / "prog.py"
    src.write_text(Path(__file__).with_name("class_information.txt").read_text())
    reference = [*PY, str(src)]
    assert run(reference) == (0, expected(bella=False), "")
    for cmd in [reference, *legs(src)]:
        if cmd != reference:
            # the evaluators call the host's built-in: the difference is the compiled program's alone (D-80)
            assert run(cmd) == (0, expected(bella=len(cmd) == 1), ""), cmd
        # A non-class first argument with tuple bases still stops the compiled program.
        for arg, result in (("empty", "False"), ("base", "True")):
            got = run([*cmd, arg])
            if len(cmd) == 1:
                assert got[0] == 70 and "not a class but has __bases__" in got[2], got
            else:
                assert got == (0, f"first {result}\n", ""), cmd
