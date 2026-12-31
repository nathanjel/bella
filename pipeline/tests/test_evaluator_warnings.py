"""A155, RL-1567 and RL-1570. Observe the accelerator in fresh processes, including with no warnings module."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().with_name("evaluator_warnings")
type Result = tuple[int, str, str]


def program(name: str) -> str:
    return (HERE / f"{name}.txt").read_text(encoding="utf-8")


def runs(folder: Path, text: str, *flags: str) -> tuple[Result, Result, Result]:
    for helper in ("h", "h_parser", "h_dual", "h_sub", "h_mixed", "helper_is", "conformance"):
        (folder / f"{helper}.py").write_text(program(helper), encoding="utf-8")
    source = folder / "prog.py"
    source.write_text(text, encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(folder), PYTHONHASHSEED="0", PYTHONDONTWRITEBYTECODE="1")
    for option in ("PYTHONWARNINGS", "BELLA_ORACLE", "BELLA_SIMULATE_BLOCK", "BELLA_EVAL1_TRACEBACK"):
        env.pop(option, None)

    def run(*args: str) -> Result:
        p = subprocess.run([sys.executable, *flags, *args, str(source)], cwd=folder, env=env, encoding="utf-8", capture_output=True, timeout=120)
        return p.returncode, p.stdout, p.stderr

    return run("-P", "-s"), run(str(HERE.parents[1] / "l1/run.py")), run(str(HERE.parents[1] / "l2/run.py"))


@pytest.mark.parametrize("name", ["early", "plain", "parser", "startup", "native", "pinned", "exception", "onlystage", "untaken",
                                  "codec", "codecprime", "staged", "clean", "onlydefault", "context",
                                  "meta", "errhook", "path2", "sigprobe", "final", "collect", "corowarn", "threadlater",
                                  "copiedlater", "generator", "changew", "gone", "relative", "extra", "newprime", "regen", "live", "saved", "mutate"])
def test_program_warnings(name: str, tmp_path: Path) -> None:
    ref, first, second = runs(tmp_path, program(name))
    assert ref[0] == 0
    if name == "staged":
        assert ref[1].endswith("records 2\n")
    assert first == ref
    assert second == ref


@pytest.mark.parametrize("name", ["imported", "dup", "dup_error", "l2", "built", "initial_float"])
def test_parser_only(name: str, tmp_path: Path) -> None:
    """2026-11-21, C-8-19. Main and imports give the parser's warnings once. RL-1570 covers imports.

    initial_float is an older evaluator limit. The only code-generator pass on the main program
    is quiet too, losing a real SyntaxWarning before the first statement.
    """
    ref, first, second = runs(tmp_path, program(name))
    assert ref[0] == 0
    if name == "imported":
        parser, generator, count = ref[1].splitlines(keepends=True)
        assert parser.endswith(" h_dual.py 2\n") and generator.endswith(" h_dual.py 1\n")
        assert count == "records 2 True\n" and not ref[2]
        want = (0, parser + "records 1 True\n", "")
    elif name == "dup":
        assert ref == (0, "[('h_sub.py', 1)]\n", "")
        want = (0, "[]\n", "")
    else:
        file, line = {"built": ("h_sub", 1), "initial_float": ("prog", 2), "l2": ("helper_is", 1), "dup_error": ("h_sub", 1)}[name]
        header, echo, rest = ref[2].split("\n", 2)
        path = tmp_path / f"{file}.py"
        assert header.startswith(f"{path}:{line}: SyntaxWarning: ")
        assert echo == "  " + path.read_text().splitlines()[line - 1]
        want = (0, ref[1], rest)
    assert first == want
    assert second == want


def test_audit_hook(tmp_path: Path) -> None:
    """The staged parse runs the hook inside the compiler's context. It must prime the program's private once registry."""
    ref, first, second = runs(tmp_path, program("once"))
    after = "a:2: UserWarning: after\n"
    assert ref == (0, "{'version': 1, ('inner', <class 'UserWarning'>): True, ('after', <class 'UserWarning'>): True} {}\n",
                   "a:1: UserWarning: inner\n" + after)
    # L1 already recurses entering a Python audit hook (bind_arguments reads the function's audited defaults).
    assert first == (1, "", "Traceback (most recent call last):\n")
    assert second == ref


def test_factory_audit(tmp_path: Path) -> None:
    """Only L2 compiles a generated factory. The hook sees the real warnings module and once registry."""
    ref, first, second = runs(tmp_path, program("audit2"))
    after = "a:2: UserWarning: after\n"
    assert ref == (0, "{} {'version': 1, ('after', <class 'UserWarning'>): True}\n", after)
    assert first == (1, "", "Traceback (most recent call last):\n")
    assert second == (0, "same True\n{'version': 1, ('inner', <class 'UserWarning'>): True, ('after', <class 'UserWarning'>): True} {}\n",
                      "a:1: UserWarning: inner\n" + after)


@pytest.mark.parametrize("action", ["default", "always", "once", "ignore", "error"])
@pytest.mark.parametrize("event", ["pass", 'eval("None is (1+1)")', 'import os\neval("0")\nif "BELLA_SIMULATE_BLOCK" in os.environ:\n    eval("1 is 1")'])
@pytest.mark.parametrize("first_category", ["SyntaxWarning", "UserWarning"])
def test_filters_after_removal(action: str, event: str, first_category: str, tmp_path: Path) -> None:
    """A155 matrix. Vary the first warning after deletion, since showing one may import warnings and mask the loss."""
    other = "UserWarning" if first_category == "SyntaxWarning" else "SyntaxWarning"
    text = program("filters").replace("ACTION", repr(action)).replace("EVENT", event)
    ref, first, second = runs(tmp_path, text.replace("FIRST", first_category).replace("SECOND", other))
    assert ref[0] == 0
    assert first == ref
    assert second == ref


@pytest.mark.parametrize("action", ["default", "once", "ignore", "error"])
def test_private_fallbacks(action: str, tmp_path: Path) -> None:
    """The accelerator may already hold three private objects when L2 compiles a folded literal beside is."""
    ref, first, second = runs(tmp_path, program("private").replace("ACTION", repr(action)))
    assert ref[0] == 0
    assert first == ref
    assert second == ref


def test_reset_on_error() -> None:
    from _warnings import _warnings_context  # type: ignore[attr-defined]

    from pipeline.quiet import quiet_compile

    previous = _warnings_context.get(None)
    with pytest.raises(SyntaxError), quiet_compile():
        context = _warnings_context.get()
        try:
            with quiet_compile():
                assert _warnings_context.get()._filters is not context._filters
                compile("(", "<broken>", "eval")
        finally:
            assert _warnings_context.get() is context
    assert _warnings_context.get(None) is previous


@pytest.mark.parametrize("expr", ["1[0]", '"a"["s"]', "[1][1.0]", "(1,)[1.0]", "(1)(2)", "(1,2)(3)", "1 is 1", "1 is not 1.0"])
def test_import_probes(expr: str, tmp_path: Path) -> None:
    """A155 generated.py. The real source warns once. A filter naming the fold probe must never prevent import."""
    helper = tmp_path / "h_fold.py"
    helper.write_text(program("h_sub").replace("None[0]", expr), encoding="utf-8")
    ref, first, second = runs(tmp_path, program("dup_error").replace("h_sub", "h_fold"))
    assert ref[:2] == (0, "ok\n")
    header, echo = ref[2].splitlines()
    assert header.startswith(f"{helper}:1: SyntaxWarning: ") and echo == "  " + helper.read_text().strip()
    assert first == (0, "ok\n", "")
    assert second == first


@pytest.mark.parametrize(("name", "option"), [
    ("clean", "warn_default_encoding"), ("encoding", "warn_default_encoding"),
    ("threadlater", "thread_inherit_context=1"),
    ("aware", "context_aware_warnings=1"), ("errhook", "context_aware_warnings=1"),
    ("mutate", "context_aware_warnings=1"), ("saved", "context_aware_warnings=1"),
])
def test_host_option(name: str, option: str, tmp_path: Path) -> None:
    ref, first, second = runs(tmp_path, program(name), "-X", option)
    assert ref[0] == 0
    assert first == second == ref


@pytest.mark.parametrize("name", ["prof", "mon", "wrap"])
def test_observed_compiles(name: str, tmp_path: Path) -> None:
    ref, first, second = runs(tmp_path, program(name))

    def observed(count: int) -> Result:
        after = "" if name == "wrap" else "x:2: UserWarning: after\n"
        return 0, "compile\n" * count, "x:1: UserWarning: callback\n" * count + after

    if name == "wrap":
        assert first == second == ref == observed(1)
        return
    # The evaluators have extra host compiles. Every callback's warning must survive.
    assert ref == observed(1)
    assert first == observed(2)
    assert second == observed(4)


@pytest.mark.parametrize("name", ["where", "metawarn"])
def test_warn_caller(name: str, tmp_path: Path) -> None:
    """L1 attributes both calls to its own call site, so default deduplication coalesces them."""
    ref, first, second = runs(tmp_path, program(name))
    assert ref[0] == 0 and second == ref
    source = HERE.parents[1] / "l1/eval1.py"
    line = "return fn(*args) if kwargs is None else fn(*args, **kwargs)"
    number = source.read_text(encoding="utf-8").splitlines().index("        " + line) + 1
    if name == "where":
        assert ref[1].startswith("prog.py 3\nprog.py 4\n")
        assert first == (0, f"eval1.py {number}\n{{'version': 1, ('u', <class 'UserWarning'>, {number}): True}}\n", "")
    else:
        assert first == (0, ref[1], f"{source}:{number}: UserWarning: hook\n  {line}\nx:2: UserWarning: after\n")


def test_nested_parser(tmp_path: Path) -> None:
    """Older limit. An import inside a staged parse still inherits the outer SyntaxWarning filter."""
    ref, first, second = runs(tmp_path, program("inner"))
    assert ref[0:2] == (0, "lookup\n") and "h_parser.py:1: SyntaxWarning:" in ref[2]
    assert first == second == (0, ref[1], "x:2: UserWarning: after\n")


def test_import_parser_error(tmp_path: Path) -> None:
    """ModuleSystem.lowered still refuses the import whose parser error CPython lets the program catch."""
    ref, first, second = runs(tmp_path, program("caught"))
    assert ref == (0, "SyntaxError\n", "")
    with pytest.raises(SyntaxError) as error:
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            compile(program("h_dual"), "h_dual.py", "exec")
    assert first == second == (70, "", f"bella: refused: h_dual.py: SyntaxError: {error.value}\n")


def test_type_parse_digit_limit() -> None:
    from pipeline.typevocab import parse

    text = "list[" + "9" * 650 + "]"
    limit = sys.get_int_max_str_digits()
    try:
        sys.set_int_max_str_digits(1000)
        high = parse(text)
        sys.set_int_max_str_digits(640)
        with pytest.raises(ValueError):
            parse(text)
        sys.set_int_max_str_digits(1000)
        assert parse(text) == high
    finally:
        sys.set_int_max_str_digits(limit)


@pytest.mark.parametrize("aware", [0, 1])
@pytest.mark.parametrize("name", ["leak", "monitor_set", "saved_interrupt", "leak21", "leak2", "errleak", "trace"])
def test_interrupt_compiler_only_events(name: str, aware: int, tmp_path: Path) -> None:
    """Only the evaluators have these trace events. An interruption must leave both later warnings intact."""
    import inspect

    from pipeline.quiet import quiet_compile

    lines, start = inspect.getsourcelines(quiet_compile)

    def site(statement: str) -> int:
        return next(i for i, line in enumerate(lines, start) if line.strip() == statement)

    # Target the very next line, including a try's NOP if one intervenes before yield.
    text = program(name).replace("AFTER_SET", str(site("token = _warnings_context.set(context)") + 1))
    text = text.replace("f_lineno==19", f"f_lineno=={site('yield')}")
    text = text.replace("f_lineno==21", f"f_lineno=={site('_warnings_context.reset(token)')}")
    text = text.replace("YIELD", str(site("yield"))).replace("DISARM", str(site("context.owner = None")))
    if name not in ("monitor_set", "saved_interrupt"):
        text += 'warnings.warn_explicit("syntax", SyntaxWarning, "x", 3)\n'
    ref, first, second = runs(tmp_path, text, "-X", f"context_aware_warnings={aware}")
    if name == "saved_interrupt":
        assert ref == (0, "", "x:9: SyntaxWarning: later\n")
        assert first == second == (0, "caught\n", ref[2])
    elif name == "trace":
        assert ref == (0, "", "x:2: UserWarning: after\nx:3: SyntaxWarning: syntax\n")
        for count, got in enumerate((first, second), 1):
            assert got == (0, "trace\n" * count, "x:1: UserWarning: callback\n" * count + ref[2])
    else:
        user = "" if name == "monitor_set" else "x:1: UserWarning: after\n"
        assert ref == (0, "", user + "x:3: SyntaxWarning: syntax\n")
        assert first == second == (0, "caught\n", ref[2])


@pytest.mark.parametrize("action", ["always", "default", "module", "once", "ignore", "error"])
@pytest.mark.parametrize("aware", [0, 1])
def test_callback_filter_actions(action: str, aware: int, tmp_path: Path) -> None:
    """A callback can change the active filters, including those owned by catch_warnings."""
    text = program("actions").replace("ACTION", repr(action))
    ref, first, second = runs(tmp_path, text, "-X", f"context_aware_warnings={aware}")
    assert ref[0] == 0
    assert first == second == ref


@pytest.mark.parametrize("name", ["warnlater", "unused_error"])
def test_dry_run_limits(name: str, tmp_path: Path) -> None:
    """Older refusals when the dry run encounters an error filter that the reference does not reach at that site."""
    ref, first, second = runs(tmp_path, program(name))
    assert first == second
    if name == "unused_error":
        assert ref == (0, "done\n", "")
        assert first == (70, "", "bella: refused: E-01: eval at __main__:<module> of a text the dry run did not stage (spec section 8)\n")
    else:
        assert ref == (0, "caught\n", "")
        status, out, err = first
        assert (status, out) == (70, "")
        assert 'scan.py"' in err and 'h_dual.py", line 2' in err and "SyntaxError:" in err
        assert err.endswith(f"bella: refused: the program's dry run failed: bella: the dry run failed (--entry {tmp_path / 'prog.py'})\n")


@pytest.mark.parametrize("aware", [0, 1])
@pytest.mark.parametrize("name", ["iterate", "iterhook", "missing", "enter_min", "exit_min", "enter1", "exit1"])
def test_filter_lookup_and_crossing_catches(name: str, aware: int, tmp_path: Path) -> None:
    ref, first, second = runs(tmp_path, program(name), "-X", f"context_aware_warnings={aware}")
    assert ref[0] == 0
    assert first == second == ref


@pytest.mark.parametrize("flag", ["-b", "-bb"])
@pytest.mark.parametrize("keys", ['{"a": _, b"a": _}', '{0: _, b"": _}'])
def test_bytes_warning(flag: str, keys: str, tmp_path: Path) -> None:
    """The two collisions trigger bytes_richcompare's string and integer diagnostics."""
    ref, first, second = runs(tmp_path, program("skipbytes").replace("KEYS", keys), flag)
    assert ref == (0, "ok\n", "")
    assert first == second == ref


@pytest.mark.parametrize("flag", ["-b", "-bb"])
def test_bytes_callback(flag: str, tmp_path: Path) -> None:
    ref, first, second = runs(tmp_path, program("bytes_callback"), flag)
    assert ref == first == second == (0, "['BytesWarning']\n", "")


def test_codec_path(tmp_path: Path) -> None:
    """Only a cold dry run supplies BELLA_SIMULATE_BLOCK. Compare its entire ordered list to the isolated harness."""
    from pipeline.staging.run import phase1_blocked

    (tmp_path / "sitecustomize.py").write_text(program("codec_startup"), encoding="utf-8")
    ref, first, second = runs(tmp_path, program("codec_path").replace("EXPECTED", repr(phase1_blocked())))
    assert ref == first == second == (0, "0\n", "")


@pytest.mark.parametrize("literal", ["9" * 650, "0x" + "f" * 539], ids=["read", "unparse"])
def test_digit_reentry(literal: str, tmp_path: Path) -> None:
    """The audit hook runs in the host, including on L1. Decimal conversion also occurs in ast.unparse."""
    text = repr(f"list[{literal}]")
    (tmp_path / "sitecustomize.py").write_text(program("digit_hook").replace("TEXT", text), encoding="utf-8")
    source = program("digit_reentry").replace("TEXT", text).replace("ROOT", repr(str(HERE.parents[2])))
    ref, first, second = runs(tmp_path, source)
    assert ref == first == second == (0, "650\nrejected\n", "")
