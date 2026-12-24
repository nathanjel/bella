"""reversed and callable_iterator, in Python (Objects/enumobject.c, Objects/iterobject.c); the iterating builtins' functions
and the types enumerate, zip, map and filter are C++ (runtime/src/iterating.cpp: D13, D14).

A module of its own because a class with a __new__ needs staticmethod in the builtins, which
builtins.py puts there only when it has finished. It runs as `builtins` too, and CPython runs it in
runtime/tests/test_prelude.py against the builtins it stands for.
"""

__all__ = ["reversed"]                           # min, max, sum, any, all, enumerate, zip, map, filter: C++ (iterating.cpp)
__intrinsics__ = ["_callable_iterator"]
__hidden_classes__ = ["callable_iterator"]       # a type of the builtins that is no name of theirs


try:
    _lookup_special                              # noqa: B018  # _PyObject_LookupSpecial, given by the compiled runtime
    _sequence_check                              # noqa: B018  # PySequence_Check
    _tp_name                                     # noqa: B018  # Py_TYPE(obj)->tp_name
    _bella_new_instance                          # noqa: B018  # tp_alloc: this type's __new__ makes its instance
    _type_name                                   # noqa: B018  # _PyType_Name(Py_TYPE(x)): tp_name after its last dot, no attribute of the class (RL-767)
except NameError:
    _bella_new_instance = object.__new__

    def _sequence_check(obj: object) -> bool:
        return not isinstance(obj, dict) and hasattr(type(obj), "__getitem__")

    def _tp_name(obj: object, limit: int | None = None) -> str:
        t = type(obj)
        name = t.__name__ if t.__module__ in ("builtins", "__main__") else t.__module__ + "." + t.__name__
        return name.encode()[:limit].decode("utf-8", "ignore")

    def _lookup_special(obj: object, name: str) -> tuple[object, ...]:
        """Run by CPython (runtime/tests/test_prelude.py): the bound special method in a tuple, or ()."""
        for c in type(obj).__mro__:
            if name in vars(c):
                found = vars(c)[name]
                get = getattr(type(found), "__get__", None)
                return (found if get is None else get(found, obj, type(obj)),)
        return ()

    def _type_name(value: object) -> str:        # a stand-in for CPython's run of this file
        return type(value).__name__

try:
    _raise_as_is                                 # noqa: B018  # a pending error sent on as it is, after work done with no handler open
    _tp_init_is                                  # noqa: B018  # type->tp_init == base->tp_init
except NameError:                                # CPython's run of this file

    def _raise_as_is(exc: BaseException) -> None:
        raise exc

    def _tp_init_is(cls: type, base: type) -> bool:
        return cls.__init__ is base.__init__     # type: ignore[misc]


class callable_iterator:                         # iter(callable, sentinel): Objects/iterobject.c, calliterobject
    __slots__ = ("_callable", "_sentinel")

    def __iter__(self) -> object:
        return self

    def __next__(self) -> object:                # calliter_iternext
        if self._callable is None:
            raise StopIteration
        stopped = False
        try:
            result = self._callable()
        except StopIteration:                    # PyErr_Clear: what it carried goes, and next() raises a new one
            stopped = True
        # A recursive step can clear both fields. The callable distinguishes this from a None sentinel.
        if not stopped and self._callable is not None and self._sentinel is not result and not self._sentinel == result:
            return result
        self._callable = None
        self._sentinel = None
        if not stopped:
            del result                          # Py_XDECREF(result) before the caller sees the end
        raise StopIteration

    def __reduce__(self, *args: object, **kwds: object) -> object:   # calliter_reduce
        _no_arguments("callable_iterator.__reduce__", args, kwds)
        if self._callable is not None:         # exhausted: both are gone (None stands for C's NULL here, and a sentinel may be None)
            return (iter, (self._callable, self._sentinel))
        return (iter, ((),))


_SSIZE_MAX = 9223372036854775807                 # PY_SSIZE_T_MAX


def _no_arguments(name: str, args: tuple[object, ...], kwds: dict[str, object]) -> None:
    """A METH_NOARGS method's check."""
    if kwds:
        raise TypeError(name + "() takes no keyword arguments")
    if args:
        raise TypeError(name + "() takes no arguments (" + str(len(args)) + " given)")


def _one_argument(name: str, args: tuple[object, ...], kwds: dict[str, object]) -> object:
    """A METH_O method's check, and its argument."""
    if kwds:
        raise TypeError(name + "() takes no keyword arguments")
    if len(args) != 1:
        raise TypeError(name + "() takes exactly one argument (" + str(len(args)) + " given)")
    return args[0]


def _callable_iterator(function: object, sentinel: object) -> object:
    if not callable(function):
        raise TypeError("iter(v, w): v must be callable")
    made = _bella_new_instance(callable_iterator)
    made._callable = function
    made._sentinel = sentinel
    return made


class reversed:
    """Return a reverse iterator over the values of the given sequence."""

    __slots__ = ("_index", "_seq")

    def __new__(cls, *args: object, **kwds: object) -> object:   # reversed_new_impl
        if kwds and (cls is reversed or _tp_init_is(cls, reversed)):   # the exact type, or a class that has its tp_init (RL-845)
            raise TypeError("reversed() takes no keyword arguments")
        if len(args) != 1:
            raise TypeError("reversed expected 1 argument, got " + str(len(args)))
        seq = args[0]
        found = _lookup_special(seq, "__reversed__")
        if found:
            if found[0] is None:
                raise TypeError("'" + _tp_name(seq, 200) + "' object is not reversible")
            return found[0]()  # type: ignore[operator]
        if not _sequence_check(seq):
            raise TypeError("'" + _tp_name(seq, 200) + "' object is not reversible")
        self = _bella_new_instance(cls)
        self._index = len(seq) - 1  # type: ignore[arg-type]
        self._seq = seq
        return self

    def __iter__(self) -> object:
        return self

    def __next__(self) -> object:                # reversed_next
        index = self._index
        if index >= 0:
            failed: BaseException | None = None
            try:
                item = self._seq[index]  # type: ignore[index]
            except BaseException as e:
                failed = e
            if failed is not None:
                # an IndexError or a StopIteration is cleared, anything else stays pending; then the sequence is let go of,
                # with no handler open either way (RL-847). PyErr_ExceptionMatches asks the type (RL-464)
                if issubclass(type(failed), (IndexError, StopIteration)):
                    failed = None
                self._index = -1
                self._seq = None
                if failed is not None:
                    _raise_as_is(failed)
                raise StopIteration
            self._index = index - 1
            return item
        self._index = -1
        self._seq = None
        raise StopIteration

    def __length_hint__(self, *args: object, **kwds: object) -> int:   # reversed_len: the sequence's length is asked while an index stands
        _no_arguments("reversed.__length_hint__", args, kwds)
        index = self._index                     # reversed_len saves it before __len__ can step this iterator
        if index == -1:
            return 0
        size = len(self._seq)  # type: ignore[arg-type]
        position = index + 1
        return 0 if size < position else position

    def __reduce__(self, *args: object, **kwds: object) -> object:   # reversed_reduce
        _no_arguments("reversed.__reduce__", args, kwds)
        if self._index != -1:
            return (type(self), (self._seq,), self._index)
        return (type(self), ((),))

    def __setstate__(self, *args: object, **kwds: object) -> None:   # reversed_setstate: PyLong_AsSsize_t, clipped to the sequence as it is now
        given = _one_argument("reversed.__setstate__", args, kwds)
        if not issubclass(type(given), int):
            raise TypeError("an integer is required")
        state = int.__index__(given)             # the int's own value, whatever a subclass's __int__ or comparisons say (RL-462)
        if not -_SSIZE_MAX - 1 <= state <= _SSIZE_MAX:
            raise OverflowError("Python int too large to convert to C ssize_t")
        if self._index != -1:                    # an exhausted one stays so
            size = len(self._seq)  # type: ignore[arg-type]
            self._index = -1 if state < -1 else size - 1 if state > size - 1 else state
