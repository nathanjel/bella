"""Section 4 and section 11. Keep even the negative decisions visible and tested."""

import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

SIZE_RULE = "D-66"  # the sizes of section 2
ROOT = Path(__file__).resolve().parents[2]
REGISTER: dict[str, dict[str, str]] = tomllib.loads((ROOT / "docs/deviations.toml").read_text())["deviations"]


@dataclass(frozen=True)
class Rule:
    lint: Literal["yes", "partial", "no", "exclusion"]
    pattern: str
    message: str = ""
    ruff: str = ""

    @property
    def verdict(self) -> str:
        if self.lint == "no" and self.message:
            return "partial syntax check"
        if self.lint == "no":
            return "cannot be linted"
        return "implemented now" if self.message else "needs types"


RULES = {
    "E-01": Rule("exclusion", "Compiler names, eval/exec/compile in main guards or unreferenced functions, local dataclasses",
                 "Bella refuses runtime source text that the dry run did not stage.", "S102, S307 (calls only)"),
    "E-02": Rule("exclusion", "Compiler frame, dis and CodeType uses, bytecode attributes on __code__",
                 "Bella excludes frame and bytecode introspection."),
    "E-03": Rule("exclusion", "Compiler tracing, profiling and debugger names and imports",
                 "Bella excludes interpreter instrumentation.", "T100 (pdb)"),
    "E-04": Rule("exclusion", "Compiler import hooks and reload, sys.meta_path writes, reimport after deleting a runtime module",
                 "Bella excludes import-system customisation."),
    "E-05": Rule("exclusion", "Compiler gc and sys internals, ctypes.pythonapi and py_object",
                 "Bella excludes dependence on CPython internals."),
    "E-06": Rule("exclusion", "Frontend module __builtins__ bindings, writes to builtin type attributes or module builtins",
                 "Bella excludes changing a module's __builtins__ or attributes of built-in types."),
    "E-07": Rule("exclusion", "Compiler calls of types.FunctionType",
                 "Bella excludes creating a function from a code object."),
    "E-08": Rule("exclusion", "Compiler doctest, code, timeit, pydoc imports and codeop names",
                 "Bella excludes these runtime compilation facilities."),
    "D-01": Rule("yes", "Builtin id call",
                 "id() returns the runtime's own number and may reuse it differently from CPython."),
    "D-02": Rule("yes", "Output of object.__repr__ or repr of object() or a plain local class, inherited methods need types",
                 "The address after 'at 0x' in a default repr differs from CPython's."),
    "D-03": Rule("partial", "is/is not with a literal or simple immutable declaration, excluding singleton literals",
                 "Identity between equal immutable values may differ from CPython in either direction.", "F632 (literals)"),
    "D-04": Rule("partial", "gc.collect/get_count/get_stats/garbage in output, direct self-cycle with __del__",
                 "Cycle collection timing, finaliser order, counts and gc.garbage are the runtime's own."),
    "D-05": Rule("yes", "Set order in output, except singletons and two seed-independent constants",
                 "Set order in output can depend on the hash seed or object identity."),
    "D-06": Rule("yes", "Import of traceback or a name from it",
                 "Release tracebacks omit the source line and the marks beneath it."),
    "D-07": Rule("no", "Finaliser order and live references at exit"),
    "D-08": Rule("partial", "str(exc) or exc.args[0] in a built-in handler, also repr(exc) or exc.args in output in broad handlers",
                 "Runtime-generated wording of built-in exceptions may differ from CPython."),
    "D-09": Rule("yes", "__debug__ read",
                 "Assertions are active by default and CPython's optimisation switches do not set __debug__."),
    "D-10": Rule("yes", "return, break or continue leaving finally (CPython compiler warning)",
                 "Leaving finally this way is a compile-time error in Bella and a warning in CPython.", "B012, SIM107 (subset)"),
    "D-11": Rule("yes", "breakpoint or the sys breakpoint hooks called",
                 "The default breakpoint hook warns and continues without entering a debugger.", "T100"),
    "D-12": Rule("yes", "Module __file__ read",
                 "__file__ is the source path recorded at build time and may be absent on the running machine."),
    "D-13": Rule("no", "String indexing cost only"),
    "D-14": Rule("no", "Seeding compatibility is a conformance clause"),
    "D-15": Rule("yes", "Literal encoding='locale' or positional equivalent in open or TextIOWrapper",
                 "Bella always enables UTF-8 mode and treats the locale encoding as UTF-8."),
    "D-16": Rule("yes", "Implementation name and cache attributes, python_implementation and cache_from_source",
                 "The implementation is Bella and has no bytecode cache."),
    "D-17": Rule("partial", "sys.setrecursionlimit or a RecursionError handler",
                 "The depth reached with a recursion limit may differ from CPython."),
    "D-18": Rule("yes", "Writes to sys.path including list mutation",
                 "sys.path reflects the build and writes cannot add modules outside the closed world."),
    "D-19": Rule("partial", "Weak reference to a runtime module, its member or a code object",
                 "Runtime modules, their functions and compiled code objects live to the end of the process."),
    "D-20": Rule("partial", "Missing hashlib and archive names, format lists and literal codecs outside the manifest",
                 "Phase 1 omits some of CPython's hashlib functions, archive formats and codecs."),
    "D-21": Rule("yes", "sys.executable read",
                 "sys.executable names the compiled program, so launching it starts the program again."),
    "D-24": Rule("yes", "Lean build installing a signal handler other than ignore or default",
                 "Lean builds omit generated signal checks and give a handler None for its frame."),
    "D-25": Rule("partial", "Exact build with a handler and all/any/tuple/list/set over one generator expression",
                 "A signal handler can run at a different point in this generator expression than in CPython."),
    "D-26": Rule("no", "Timeout during handlers and undefined CPython result"),
    "D-27": Rule("no", "Whether a warning is shown without warnings in the closure"),
    "D-28": Rule("no", "Whether an exception goes uncaught and how it is displayed"),
    "D-29": Rule("yes", "Main text producing a SyntaxWarning with --syntax-warnings=off",
                 "This build suppresses CPython's startup SyntaxWarning.", "F631, F632 (subsets)"),
    "D-30": Rule("yes", "sys.modules subscript, membership or get for a literal module without an explicit import",
                 "sys.modules at startup holds only the modules the runtime itself imported."),
    "D-31": Rule("yes", "marshal.dump/dumps without a literal version at most two",
                 "At version 3 and above marshal bytes and length can differ with reference counts and identities."),
    "D-32": Rule("no", "Stale decoder ratio after seek"),
    "D-33": Rule("partial", "Bootstrap lock names from importlib._bootstrap or _frozen_importlib",
                 "The closed import system takes no locks and omits CPython's lock machinery."),
    "D-34": Rule("partial", "Import machinery function __code__/__globals__ or a direct call of a stopped function",
                 "The closed import system changes function bodies and refuses some operations by name."),
    "D-35": Rule("yes", "Write or deletion of builtins.__import__ including setattr and namespace writes",
                 "A replacement __import__ may see different calls from modules CPython writes in C."),
    "D-36": Rule("no", "References held by runtime modules at exit"),
    "D-37": Rule("no", "Allocation size at failure"),
    "D-38": Rule("yes", "Module namespace entry written under __class__ or __dict__",
                 "Bella gives the module type's answer even when CPython's specialised read gives the entry."),
    "D-39": Rule("partial", "Call unpacking a dict display with a non-string literal key",
                 "Bella rejects non-string keywords even at calls where CPython passes the mapping through."),
    "D-40": Rule("no", "Last comprehension variable lifetimes"),
    "D-41": Rule("yes", "string.templatelib.Template called with **",
                 "Bella accepts an empty keyword mapping here while CPython raises TypeError."),
    "D-42": Rule("no", "Sequence repetition size at a specialised call"),
    "D-43": Rule("no", "Lifetime of equal items in a set display, of a comprehension's key and value when a hash raises"),
    "D-44": Rule("no", "Descriptor error at a specialised super read"),
    "D-45": Rule("no", "Temporary argument lifetime in __init__"),
    "D-46": Rule("no", "Lifetime during a specialised attribute store"),
    "D-47": Rule("no", "Assignment of a nonempty set to __abstractmethods__",
                 "After this assignment specialised CPython calls can still make instances. Bella raises TypeError."),
    "D-49": Rule("partial", "mro defined on a visible metaclass",
                 "Special methods changed on a class added by mro() can take effect where CPython keeps old behaviour."),
    "D-50": Rule("no", "Lifetime during a specialised subscript store"),
    "D-51": Rule("no", "Group lifetime during except* splitting"),
    "D-52": Rule("no", "Subject lifetime at a match arm's first instruction"),
    "D-53": Rule("no", "Whether a static attribute name has already been hashed"),
    "D-54": Rule("no", "Lifetime at an instruction without a line"),
    "D-55": Rule("no", "Chain length and available native stack"),
    "D-56": Rule("no", "Mutation history during namespace copy iteration"),
    "D-57": Rule("no", "Arithmetic on two visible NaNs",
                 "With two NaNs the sign and payload of the result can differ from CPython's."),
    "D-58": Rule("no", "Dictionary mutation during key equality and allocator reuse"),
    "D-59": Rule("no", "Item method written or deleted inside __index__",
                 "Changing the receiver's item method during index conversion can change which method runs."),
    "D-60": Rule("no", "Receiver or key lifetime in a specialised read"),
    "D-61": Rule("no", "A codec call's input resized or released by code the call runs"),
    "D-62": Rule("no", "A view of a bytearray taken while its initialiser reads an iterable"),
    "D-63": Rule("no", "Lifetime of the items and attributes a match pattern takes apart"),
    "D-64": Rule("yes", "Set display of three or more constants iterated into output",
                 "A set written as a display of constants is walked in an order CPython itself changes between runs."),
    "D-65": Rule("no", "The exception a finaliser finds being handled while a handler is left"),
    SIZE_RULE: Rule("yes", "Calls to sys.getsizeof or __sizeof__",
                    "sys.getsizeof and __sizeof__ report the compiled program's own sizes."),
    "D-69": Rule("no", "Lifetime of a slice's two bounds in an augmented assignment whose right side raises"),
    "D-67": Rule("yes", "A lambda whose body yields",
                 "A StopIteration that leaves this lambda's generator stays one in CPython; a compiled program raises RuntimeError, as for def."),
    "D-68": Rule("yes", "A comprehension target that is a variable of an enclosing function, captured inside the comprehension",
                 "After this comprehension CPython reads its last value from the enclosing function's variable; a compiled program reads the variable."),
}
