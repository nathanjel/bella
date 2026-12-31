"""Warnings from the compiler's own host compiles (RL-1567, RL-1570)."""
from _thread import get_ident
import _warnings
import sys
from _warnings import _warnings_context  # type: ignore[attr-defined]  # pinned CPython 3.15.2 accelerator
from collections.abc import Iterator
from typing import Any, SupportsIndex

from pipeline.host import __builtins__ as __builtins__, contextlib

# Capture before the program can rebind builtins. The parser's DeprecationWarning
# for an invalid escape applies only to feature versions before 3.12.
# Under -b, codegen's set of mapping pattern keys can compare bytes to
# str or int. This warning uses the calling module, so a program callback
# can still issue its own BytesWarning during the parse.
_IGNORE: list[tuple[str, None, type[Warning], str | None, int]] = [("ignore", None, SyntaxWarning, None, 0)]
if sys.flags.bytes_warning:
    _IGNORE.append(("ignore", None, BytesWarning, "pipeline.l1.frontend", 0))


class _ContextFilters(list[Any]):
    """The accelerator reads list slots directly. With context-aware warnings,
    _py_warnings._add_filter and resetwarnings also use this property to
    *write* filters. Route their operations to the actual program list.
    """
    def __init__(self, filters: list[Any]) -> None:
        super().__init__(list.__add__(_IGNORE, filters))
        self.filters = filters

    def remove(self, item: Any) -> None:
        self.filters.remove(item)

    def insert(self, index: SupportsIndex, item: Any) -> None:
        self.filters.insert(index, item)

    def __contains__(self, item: object) -> bool:
        return item in self.filters

    def append(self, item: Any) -> None:
        self.filters.append(item)

    def __delitem__(self, key: Any) -> None:
        del self.filters[key]


class _CompileContext:
    def __init__(self, previous: Any) -> None:
        self.previous: Any = previous.previous if isinstance(previous, _CompileContext) else previous
        self.owner: int | None = get_ident()

    @property
    def _filters(self) -> list[Any]:
        # Python/_warnings.c:get_filter searches *only* this list, even
        # on a miss. A callback can change the filters during a parse.
        if self.previous is not None:
            filters: list[Any] = self.previous._filters
        else:
            try:
                filters = sys.modules.get("warnings").filters  # type: ignore[union-attr]
            except AttributeError:
                filters = _warnings.filters
        # A thread can inherit the Context, or the program can save a copy.
        if self.owner != get_ident() or not isinstance(filters, list):
            return filters
        # C reads the raw slots, even on a list subclass. Neither iterate
        # the program's list nor dispatch to its __radd__.
        if sys.flags.context_aware_warnings:
            return _ContextFilters(filters)
        return list.__add__(_IGNORE, filters)

    @property
    def log(self) -> Any:
        # _py_warnings._showwarnmsg_impl uses the context for recording too.
        return getattr(self.previous, "log", None)

    def _record_warning(self, message: Any) -> None:
        self.previous._record_warning(message)

    def copy(self) -> Any:
        # A callback entering catch_warnings gets a copy of the program's filters.
        if self.previous is not None:
            return self.previous.copy()
        import _py_warnings  # type: ignore[import-not-found]
        return _py_warnings._global_context.copy()


@contextlib.contextmanager
def quiet_compile() -> Iterator[None]:
    """Suppress host compiler warnings without mutating filters, their version or the C fallback caches.

    Stay in the caller's Context so callback writes and ContextVar tokens survive.
    A trace can interrupt the finally itself. A profile hook can even raise on
    c_return from set, after the write but before Python receives the token.
    """
    previous = _warnings_context.get(None)
    context = _CompileContext(previous)
    token = None
    try:
        try:
            token = _warnings_context.set(context)
            yield
        finally:
            context.owner = None
            # A context-aware catch may have entered or exited in a callback.
            if token is not None and _warnings_context.get(None) is context:
                _warnings_context.reset(token)
    except BaseException:
        # A trace can interrupt the disarm itself, leaving saved copies active.
        context.owner = None
        if _warnings_context.get(None) is context:
            if token is not None:
                _warnings_context.reset(token)
            else:
                # A lost token cannot unset an originally absent binding. C
                # treats None as absent. Context-aware Python code needs the
                # global context in that case, as after catch_warnings exits.
                if previous is None and sys.flags.context_aware_warnings:
                    import _py_warnings
                    previous = _py_warnings._global_context
                _warnings_context.set(previous)
        raise
