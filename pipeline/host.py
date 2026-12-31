"""Host operations used while a program owns the interpreter's builtins.

On the pin MAKE_FUNCTION takes its builtins from the defining globals.
Evaluator modules import our __builtins__ before defining helpers,
so this covers nested functions, class methods and generator expressions too.
Program globals keep the live module or its dict. Never swap that dict while
running a helper: a descriptor, warning hook or finalizer can re-enter Python.
"""
from __future__ import annotations

import builtins
from collections import deque
from collections.abc import Iterator
import dataclasses as _dataclasses
from functools import cache
import importlib.util
import inspect
import os
from types import FunctionType, ModuleType
from typing import TYPE_CHECKING, Any

BUILTINS = vars(builtins).copy()
globals()["__builtins__"] = BUILTINS


def _private(name: str, **dependencies: ModuleType) -> ModuleType:
    """Load a pinned library helper with our builtins, outside sys.modules.

    Even a function copied from ast would still call helpers (including
    visitor methods) with the library's globals. Resolve its local imports
    here too, before a closure program gets its own library modules.
    """
    spec = importlib.util.find_spec(name)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)

    def use_host(name: str, *args: Any, **kwargs: Any) -> ModuleType:
        if name in dependencies:
            return dependencies[name]
        if name == "_ast_unparse":
            return unparser()
        return __import__(name, *args, **kwargs)

    vars(module)["__builtins__"] = dict(BUILTINS, __import__=use_host)
    # Keep the loader's normal bytecode cache and validation even though
    # this copy never goes in sys.modules.
    spec.loader.exec_module(module)
    return module


@cache
def unparser() -> ModuleType:
    """Keep ast.unparse's lazy import private. Only L2 needs it for type texts."""
    return _private("_ast_unparse", ast=ast, contextlib=contextlib, enum=_private("enum"))


def _functions(source: ModuleType, *names: str) -> ModuleType:
    """Bind library functions but keep their module's sentinel identities
    (notably dataclasses' field kinds and MISSING)."""
    module = ModuleType(source.__name__)
    namespace = vars(module)
    namespace.update(vars(source), __builtins__=BUILTINS)
    for name in names:
        fn = namespace[name]
        namespace[name] = FunctionType(fn.__code__, namespace, name, fn.__defaults__, fn.__closure__)
        namespace[name].__kwdefaults__ = fn.__kwdefaults__
    return module


def walk(tree: ast.AST) -> Iterator[ast.AST]:
    """Lib/ast.py's breadth-first order, with deque already bound."""
    todo = deque([tree])
    while todo:
        node = todo.popleft()
        todo.extend(ast.iter_child_nodes(node))
        yield node


if TYPE_CHECKING:
    import ast as ast
    import contextlib as contextlib
    import dis as dis
    import dataclasses as dataclasses
    from dataclasses import replace as replace, is_dataclass as is_dataclass
    from pipeline.staging import annotate_rt as annotate_rt
    from pathlib import Path as Path
else:
    dataclasses = _functions(_dataclasses, "fields", "is_dataclass", "_is_dataclass_instance", "replace", "_replace")
    replace, is_dataclass = dataclasses.replace, dataclasses.is_dataclass
    contextlib = _private("contextlib")
    # This includes parse itself: compile flags, feature_version, optimize
    # and module are exactly Lib/ast.py's, with compile from BUILTINS.
    # Leave dump's formatter lazy, as it is in Lib/ast.py.
    ast = _private("ast", inspect=_functions(inspect, "cleandoc"))
    ast._splitlines_no_ff("")  # populate get_source_segment's lazy regular expression
    ast.walk = walk
    dis = _private("dis")
    annotate_rt = _private("pipeline.staging.annotate_rt")
    # Path.resolve uses os.path, and parents inherits Sequence.__iter__
    # (whose stopping condition is the host IndexError).
    _os = ModuleType("os")
    vars(_os).update(vars(os))
    _os.path = _private(os.path.__name__)
    _paths = _private("pathlib", os=_os, **{os.path.__name__: _os.path})
    _parents = _paths._PathParents
    _parents.__iter__ = FunctionType(_parents.__iter__.__code__, globals())
    Path = _paths.Path
