"""The resolver's result for a name, shared by eval1 and the L2 grammar.

Keep it independent so that resolving a closure in L1 doesn't initialise
all of L2's operation and statement classes.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from pipeline.host import __builtins__ as __builtins__

OBJECT = "object"

NAME_KINDS = ("local", "cell", "free", "global", "name", "classdict")


@dataclass(frozen=True)
class NameRef:
    """How a name is reached, as CPython's compiler decides it.

    * local: LOAD_FAST / STORE_FAST, a slot of the frame (`co_varnames`).
    * cell: LOAD_DEREF on the frame's own cell (`co_cellvars`): a local some inner scope captures.
    * free: LOAD_DEREF on a cell of the closure (`co_freevars`).
    * global: LOAD_GLOBAL / STORE_GLOBAL: the module's namespace, then builtins.
    * name: LOAD_NAME / STORE_NAME: the frame's namespace mapping (a class body's, or the module's
      globals at module level), then globals, then builtins. With `mapping` "module" it is a load in
      a comprehension inlined into the module's code (PEP 709): the module frame's mapping, which is
      the locals a text was run with (exec, eval) and the globals otherwise.
    * classdict: LOAD_FROM_DICT_OR_GLOBALS / LOAD_FROM_DICT_OR_DEREF: a mapping first, then
      `then` ("global" or "free"). `mapping` says which: "locals" (a class body reading a free
      variable of its function) or "__classdict__" (an annotation or type-parameter scope in a
      class, through the `__classdict__` cell).
    """
    kind: str
    id: str
    then: str = ""
    mapping: str = ""
    type: str = field(default=OBJECT, compare=False)
