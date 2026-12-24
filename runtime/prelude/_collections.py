"""_collections, in Python, from Modules/_collectionsmodule.c; see itertools.py beside it.

A deque is a list, kept right to left: its leftmost item is at the end of the list, so that a list's death, which
releases its items last to first, releases a deque's left to right as deque_clear does. The cells below `_b_start`
are free, for appends on the right. `_d_state` counts what the C's `state` counts, since an iterator is told apart
from a mutation by it. The C has no number slots here, only sequence ones: `d + x` asks `x.__radd__` before the
deque's `__add__`, which the runtime knows from `ClassObject::sequence_slots`.
"""

__all__ = ["OrderedDict", "_count_elements", "_deque_iterator", "_deque_reverse_iterator", "_tuplegetter", "defaultdict", "deque"]

__name__ = "_collections"
__hidden_classes__ = ["odict_iterator", "odict_keys", "odict_values", "odict_items"]   # types of the builtins that are no names of theirs

try:
    _save_next                                   # noqa: B018  # the unbound tp_iternext for this call
    _number_index                                # noqa: B018  # PyNumber_Index, given by the runtime
    _tp_name                                     # noqa: B018  # Py_TYPE(obj)->tp_name
    _bella_refuse                                # noqa: B018  # a facility phase 1 lacks, where it would run
    _count_element                               # noqa: B018  # _count_elements' fast path: one hash for each key
    _repr_enter                                  # noqa: B018  # Py_ReprEnter: false when it is in there already
    _repr_leave                                  # noqa: B018  # Py_ReprLeave
    _bella_new_instance                          # noqa: B018  # tp_alloc: a type's __new__ makes its instance
    _bella_state_set                             # noqa: B018  # a C function's store into its struct's field (RL-507)
    _bella_state_get                             # noqa: B018  # and its read, where the name is a value
    _unpack_keywords                             # noqa: B018  # _PyArg_UnpackKeywords
    _hash_of                                     # noqa: B018  # PyObject_Hash, once: the C passes the hash on
    _set_hashed                                  # noqa: B018  # the dict's own operations with a hash already taken
    _pop_hashed                                  # noqa: B018
    _dict_index                                  # noqa: B018  # _odict_get_index_raw: the dict's probe, the entry index
    _dict_shape                                  # noqa: B018  # the table's layout and size (od_resize_sentinel)
    _odict_view                                  # noqa: B018  # _PyDictView_New(od, type)
    _view_subtype                                # noqa: B018  # a C subtype of a dict view's type
    _view_dict                                   # noqa: B018  # a view's dv_dict
    _held_once                                   # noqa: B018  # _PyObject_IsUniquelyReferenced of a field's value
    _tuple_set                                   # noqa: B018  # PyTuple_SET_ITEM, on a tuple nothing else holds
    _has_slot                                    # noqa: B018  # a slot of the type, by its own MRO and dicts: the runtime's (RL-644)
    _type_lookup                                 # noqa: B018  # _PyType_Lookup on the object's type: (value, name, absent)
    _raise_as_is                                 # noqa: B018  # a pending error goes on as it is: no context taken (RL-650)
    _repr_text                                   # noqa: B018  # %R: the characters of an object's repr, an exact str (RL-748's class)
    _is_c_type                                   # noqa: B018  # the object's type is CPython's, not a class of the program's
    _type_name                                   # noqa: B018  # _PyType_Name(Py_TYPE(x)): tp_name after its last dot, no attribute of the class (RL-767)
    _class_name                                  # noqa: B018  # _PyType_Name of a class itself
    _class_fullname                              # noqa: B018  # %N: the fully qualified name of a class
except NameError:
    def _parsed_argument_message(prefix: str, value: object) -> str:
        name = "None" if value is None else _tp_name(value)
        return (prefix.encode() + name.encode()[:50]).decode()

    from collections.abc import Callable
    from typing import Any, NoReturn

    def _missing(*args: object) -> Any:
        raise ImportError("this file needs the runtime's primitives")

    _bella_new_instance: Callable[..., Any] = _missing
    _bella_state_set = object.__setattr__
    _bella_state_get = getattr
    _save_next: Callable[[object], Callable[[object], Any]] = _missing
    _number_index: Callable[..., int] = _missing
    _tp_name: Callable[..., str] = _missing
    _eval_builtin: Callable[[str], object] = _missing
    _count_element: Callable[..., None] = _missing
    _repr_enter: Callable[..., bool] = _missing
    _repr_leave: Callable[..., None] = _missing
    _unpack_keywords: Callable[..., Any] = _missing
    _hash_of: Callable[..., int] = _missing
    _set_hashed: Callable[..., None] = _missing
    _pop_hashed: Callable[..., Any] = _missing
    _dict_index: Callable[..., int] = _missing
    _dict_shape: Callable[..., Any] = _missing
    _odict_view: Callable[..., Any] = _missing
    _view_subtype: Callable[..., Any] = _missing
    _view_dict: Callable[..., Any] = _missing
    _held_once: Callable[..., bool] = _missing
    _tuple_set: Callable[..., None] = _missing

    def _bella_refuse(text: str) -> NoReturn:
        raise ImportError(text)
    _has_slot: Callable[..., bool] = _missing
    _type_lookup: Callable[..., object] = _missing
    _raise_as_is: Callable[..., Any] = _missing

    def _repr_text(value: object) -> str:        # a stand-in for CPython's run of this file
        return str.__str__(repr(value))

    def _is_c_type(value: object) -> bool:       # a stand-in for CPython's run of this file
        return type(value).__module__ != "__main__"

    def _type_name(value: object) -> str:        # a stand-in for CPython's run of this file
        return type(value).__name__

    def _class_name(cls: type) -> str:           # a stand-in for CPython's run of this file
        return cls.__name__

    def _class_fullname(cls: type) -> str:       # a stand-in for CPython's run of this file
        return cls.__qualname__ if cls.__module__ in ("builtins", "__main__") else cls.__module__ + "." + cls.__qualname__

_END = object()


def _next_only(it: object) -> object:
    """An iterator the C holds, for a `for` of this file: its __next__ alone is called from here on. A `for` asks its
    operand for an iterator again, which is a second __iter__ call on an iterator of a class of the program's; the C took
    the iterator once (PyObject_GetIter) and calls tp_iternext (RL-765). The item is handed on and not kept: the C has
    let go of it before it asks for the next one, and a loop of this file does the same with `del` (RL-782)."""
    held: list[object] = []
    while True:
        held.append(next(it, _END))  # type: ignore[call-overload]
        if held[0] is _END:
            return
        yield held.pop()


def _tp_iter(iterable: object) -> object:        # PyObject_GetIter, once
    it = iter(iterable)  # type: ignore[call-overload]
    return it if _is_c_type(it) else _next_only(it)

_SSIZE_MAX = 2**63 - 1
_SSIZE_MIN = -(2**63)
_MUTATED = "deque mutated during iteration"


def _ssize(value: object, error: type = OverflowError) -> int:   # PyNumber_AsSsize_t(value, error)
    index = _number_index(value)
    if not _SSIZE_MIN <= index <= _SSIZE_MAX:
        raise error("cannot fit '" + _tp_name(value, 200) + "' into an index-sized integer")
    return index


def _clinic_ssize(value: object) -> int:         # the clinic's Py_ssize_t: PyNumber_Index, PyLong_AsSsize_t
    index = _number_index(value)
    if not _SSIZE_MIN <= index <= _SSIZE_MAX:
        raise OverflowError("Python int too large to convert to C ssize_t")
    return index


def _slice_index(value: object) -> int:          # _PyEval_SliceIndexNotNone: clipped
    if not _has_slot(value, "__index__"):
        raise TypeError("slice indices must be integers or have an __index__ method")
    index = _number_index(value)
    return max(min(index, _SSIZE_MAX), _SSIZE_MIN)


def _same(x: object, y: object) -> bool:         # PyObject_RichCompareBool(x, y, Py_EQ)
    return x is y or bool(x == y)


def _new_receiver(args: tuple[object, ...], owner: type, shown: str) -> None:   # tp_new_wrapper's checks
    if not args:
        raise TypeError(shown + ".__new__(): not enough arguments")
    cls = args[0]
    if not issubclass(type(cls), type):
        raise TypeError(shown + ".__new__(X): X is not a type object (" + _tp_name(cls) + ")")
    if not issubclass(cls, owner):  # type: ignore[arg-type]
        raise TypeError(shown + ".__new__(" + _class_name(cls) + "): " + _class_name(cls) + " is not a subtype of " + shown)  # type: ignore[attr-defined]


def _type_shown(cls: type) -> str:              # tp_name: a type of the builtins is shown without its module
    return _class_fullname(cls)  # type: ignore[no-any-return]


def _receiver(args: tuple[object, ...], cls: type, name: str, shown: str) -> None:   # a method descriptor's
    if not args:
        raise TypeError("unbound method " + shown + "." + name + "() needs an argument")
    if not issubclass(type(args[0]), cls):
        raise TypeError("descriptor '" + name + "' for '" + _type_shown(cls) + "' objects doesn't apply to a '" + _tp_name(args[0], 100) + "' object")


def _noargs(args: tuple[object, ...], kwds: dict[str, object], cls: type, name: str, shown: str) -> None:   # METH_NOARGS
    _receiver(args, cls, name, shown)
    if kwds:
        raise TypeError(shown + "." + name + "() takes no keyword arguments")
    if len(args) != 1:
        raise TypeError(shown + "." + name + "() takes no arguments (" + str(len(args) - 1) + " given)")


def _one(args: tuple[object, ...], kwds: dict[str, object], cls: type, name: str, shown: str) -> object:   # METH_O
    _receiver(args, cls, name, shown)
    if kwds:
        raise TypeError(shown + "." + name + "() takes no keyword arguments")
    if len(args) != 2:
        raise TypeError(shown + "." + name + "() takes exactly one argument (" + str(len(args) - 1) + " given)")
    return args[1]


def _wrapper(args: tuple[object, ...], kwds: dict[str, object], cls: type, name: str, count: int) -> None:   # wrapper_call, check_num_args
    if not args:
        raise TypeError("descriptor '" + name + "' of '" + _type_shown(cls) + "' object needs an argument")
    if not issubclass(type(args[0]), cls):
        raise TypeError("descriptor '" + name + "' requires a '" + _type_shown(cls) + "' object but received a '" + _tp_name(args[0], 100) + "'")
    if kwds:
        raise TypeError("wrapper " + name + "() takes no keyword arguments")
    if len(args) != count + 1:
        raise TypeError("expected " + str(count) + " argument" + ("" if count == 1 else "s") + ", got " + str(len(args) - 1))


# ---- the deque's own operations, on its list

def _d_size(self: object) -> int:
    return len(self._a_items) - self._b_start  # type: ignore[attr-defined]


def _d_at(self: object, index: int) -> object:   # from the left
    return self._a_items[len(self._a_items) - 1 - index]  # type: ignore[attr-defined]


def _d_right_cell(self: object) -> None:         # one free cell below the items
    if self._b_start == 0:  # type: ignore[attr-defined]
        room = max(8, len(self._a_items))  # type: ignore[attr-defined]
        self._a_items[0:0] = [None] * room  # type: ignore[attr-defined]
        self._b_start = room  # type: ignore[attr-defined]


def _d_popright(self: object) -> object:         # deque_pop_impl
    items, start = self._a_items, self._b_start  # type: ignore[attr-defined]
    if start == len(items):
        raise IndexError("pop from an empty deque")
    item = items[start]
    items[start] = None
    self._b_start = start + 1  # type: ignore[attr-defined]
    if self._b_start > 8 and self._b_start * 2 > len(items):  # type: ignore[attr-defined]
        del items[:self._b_start]  # type: ignore[attr-defined]
        self._b_start = 0  # type: ignore[attr-defined]
    self._d_state += 1  # type: ignore[attr-defined]
    return item


def _d_popleft(self: object) -> object:          # deque_popleft_impl
    items = self._a_items  # type: ignore[attr-defined]
    if self._b_start == len(items):  # type: ignore[attr-defined]
        raise IndexError("pop from an empty deque")
    item = items.pop()
    self._d_state += 1  # type: ignore[attr-defined]
    return item


def _d_append(self: object, item: object) -> None:   # deque_append_lock_held
    _d_right_cell(self)
    self._b_start -= 1  # type: ignore[attr-defined]
    self._a_items[self._b_start] = item  # type: ignore[attr-defined]
    if self._c_maxlen >= 0 and _d_size(self) > self._c_maxlen:  # type: ignore[attr-defined]
        _d_popleft(self)
    else:
        self._d_state += 1  # type: ignore[attr-defined]


def _d_appendleft(self: object, item: object) -> None:   # deque_appendleft_lock_held
    self._a_items.append(item)  # type: ignore[attr-defined]
    if self._c_maxlen >= 0 and _d_size(self) > self._c_maxlen:  # type: ignore[attr-defined]
        _d_popright(self)
    else:
        self._d_state += 1  # type: ignore[attr-defined]


def _deque_items(iterable: object) -> object:
    # The deque loops save tp_iternext. _count_elements uses PyIter_Next
    # instead and must continue to read the slot on each turn.
    it = iter(iterable)  # type: ignore[call-overload]
    if _is_c_type(it):
        return it
    return _saved_items(it)


def _saved_items(it: object) -> object:
    pull = _save_next(it)
    held: list[object] = []
    while True:
        try:
            held.append(pull(it))
        except StopIteration:
            return
        yield held.pop()


def _d_extend(self: object, iterable: object) -> None:   # deque_extend_impl
    if iterable is self:
        iterable = list(iterable)  # type: ignore[call-overload]
    it = _deque_items(iterable)
    if self._c_maxlen == 0:  # type: ignore[attr-defined]
        for item in it:                          # consume_iterator
            del item
        return
    for item in it:
        _d_append(self, item)
        del item


def _d_extendleft(self: object, iterable: object) -> None:   # deque_extendleft_impl
    if iterable is self:
        iterable = list(iterable)  # type: ignore[call-overload]
    it = _deque_items(iterable)
    if self._c_maxlen == 0:  # type: ignore[attr-defined]
        for item in it:
            del item
        return
    for item in it:
        _d_appendleft(self, item)
        del item


def _d_clear(self: object) -> None:              # deque_clear: left to right, on a deque already empty
    old = self._a_items  # type: ignore[attr-defined]
    start = self._b_start  # type: ignore[attr-defined]
    self._a_items = []  # type: ignore[attr-defined]
    self._b_start = 0  # type: ignore[attr-defined]
    self._d_state += 1  # type: ignore[attr-defined]
    while len(old) > start:
        del old[-1]


def _d_rotate(self: object, n: int) -> None:     # _deque_rotate
    size = _d_size(self)
    halflen = size >> 1
    if size <= 1:
        return
    if n > halflen or n < -halflen:
        n = n % size if n >= 0 else -(-n % size)  # C's %: the dividend's sign
        if n > halflen:
            n -= size
        elif n < -halflen:
            n += size
    self._d_state += 1  # type: ignore[attr-defined]
    if n == 0:
        return
    start = self._b_start  # type: ignore[attr-defined]
    items = self._a_items  # type: ignore[attr-defined]
    live = items[start:]
    k = n % size                                 # n to the right is k toward the list's front, which is the right
    items[start:] = live[k:] + live[:k]


def _d_copy(self: object) -> object:             # deque_copy_impl
    if type(self) is deque:
        new = deque()
        new._c_maxlen = self._c_maxlen  # type: ignore[attr-defined]
        for index in range(_d_size(self)):
            _d_append(new, _d_at(self, index))
        return new
    if self._c_maxlen < 0:  # type: ignore[attr-defined]
        result = type(self)(self)  # type: ignore[call-arg]
    else:
        result = type(self)(self, self._c_maxlen)  # type: ignore[call-arg, attr-defined]
    if not issubclass(type(result), deque):
        raise TypeError(_tp_name(self, 200) + "() must return a deque, not " + _tp_name(result, 200))
    return result


def _d_delete(self: object, index: int) -> None:   # deque_del_item
    _d_rotate(self, -index)
    item = _d_popleft(self)
    _d_rotate(self, index)
    del item


def _d_compare(v: object, w: object, op: int) -> object:   # deque_richcompare: 0 < 1 <= 2 == 3 != 4 > 5 >=
    if not issubclass(type(v), deque) or not issubclass(type(w), deque):
        return NotImplemented
    vs, ws = _d_size(v), _d_size(w)
    if op == 2:
        if v is w:
            return True
        if vs != ws:
            return False
    if op == 3:
        if v is w:
            return False
        if vs != ws:
            return True
    it1 = iter(v)  # type: ignore[call-overload]
    it2 = iter(w)  # type: ignore[call-overload]
    absent = _d_compare
    while True:
        x = next(it1, absent)
        y = next(it2, absent)
        if x is absent or y is absent:
            break
        if not _same(x, y):
            # PyObject_RichCompareBool(x, y, op) with the operation asked for, == and != too: the pair is compared a second
            # time, and a __ne__ of its own is asked (RL-838). Then x, y and the two iterators go, in that order (RL-837)
            if op == 0:
                answer = bool(x < y)
            elif op == 1:
                answer = bool(x <= y)
            elif op == 2:
                answer = bool(x == y)
            elif op == 3:
                answer = bool(x != y)
            elif op == 4:
                answer = bool(x > y)
            else:
                answer = bool(x >= y)
            del x, y
            del it1
            del it2
            return answer
        del x, y                                 # before the two iterators are asked again
    if op == 0:
        answer = y is not absent
    elif op == 1:
        answer = x is absent
    elif op == 2:
        answer = x is absent and y is absent
    elif op == 3:
        answer = not (x is absent and y is absent)
    elif op == 4:
        answer = x is not absent
    else:
        answer = y is absent
    del x, y
    del it1
    del it2
    return answer


class deque:
    __module__ = "collections"
    __slots__ = ("_a_items", "_b_start", "_c_maxlen", "_d_state", "__weakref__")

    def __new__(*args: object, **kwds: object) -> deque:   # deque_new: the arguments are __init__'s
        _new_receiver(args, deque, "collections.deque")
        cls, args = args[0], args[1:]
        self = _bella_new_instance(cls)
        self._a_items = []
        self._b_start = 0
        self._c_maxlen = -1
        self._d_state = 0
        return self

    def __init__(*args: object, **kwds: object) -> None:   # deque_init_impl([iterable[, maxlen]])
        _wrapper(args[:1], {}, deque, "__init__", 0)
        self = args[0]
        rest = args[1:]
        total = len(rest) + len(kwds)
        if total > 2:
            raise TypeError("deque() takes at most 2 " + ("" if rest else "keyword ") + "arguments (" + str(total) + " given)")
        iterable, maxlen = None, None
        given_iterable = False
        if rest:
            iterable = rest[0]
            given_iterable = True
        if len(rest) > 1:
            maxlen = rest[1]
        for key, value in kwds.items():
            if key == "iterable":
                if rest:
                    raise TypeError("argument for deque() given by name ('iterable') and position (1)")
                iterable = value
                given_iterable = True
            elif key == "maxlen":
                if len(rest) > 1:
                    raise TypeError("argument for deque() given by name ('maxlen') and position (2)")
                maxlen = value
            else:
                raise TypeError("deque() got an unexpected keyword argument '" + key + "'")
        bound = -1
        if maxlen is not None:
            if not issubclass(type(maxlen), int):    # PyLong_AsSsize_t, which takes no __index__
                raise TypeError("an integer is required")
            bound = int.__index__(maxlen)
            if not _SSIZE_MIN <= bound <= _SSIZE_MAX:
                raise OverflowError("Python int too large to convert to C ssize_t")
            if bound < 0:
                raise ValueError("maxlen must be non-negative")
        self._c_maxlen = bound  # type: ignore[attr-defined]
        if _d_size(self) > 0:
            _d_clear(self)
        if given_iterable:
            _d_extend(self, iterable)

    def append(*args: object, **kwds: object) -> None:
        item = _one(args, kwds, deque, "append", "deque")
        _d_append(args[0], item)

    def appendleft(*args: object, **kwds: object) -> None:
        item = _one(args, kwds, deque, "appendleft", "deque")
        _d_appendleft(args[0], item)

    def extend(*args: object, **kwds: object) -> None:
        iterable = _one(args, kwds, deque, "extend", "deque")
        _d_extend(args[0], iterable)

    def extendleft(*args: object, **kwds: object) -> None:
        iterable = _one(args, kwds, deque, "extendleft", "deque")
        _d_extendleft(args[0], iterable)

    def pop(*args: object, **kwds: object) -> object:
        _noargs(args, kwds, deque, "pop", "deque")
        return _d_popright(args[0])

    def popleft(*args: object, **kwds: object) -> object:
        _noargs(args, kwds, deque, "popleft", "deque")
        return _d_popleft(args[0])

    def clear(*args: object, **kwds: object) -> None:
        _noargs(args, kwds, deque, "clear", "deque")
        _d_clear(args[0])

    def copy(*args: object, **kwds: object) -> object:
        _noargs(args, kwds, deque, "copy", "deque")
        return _d_copy(args[0])

    def __copy__(*args: object, **kwds: object) -> object:
        _noargs(args, kwds, deque, "__copy__", "deque")
        return _d_copy(args[0])

    def reverse(*args: object, **kwds: object) -> None:   # no state++: an iterator goes on, in what it now finds
        _noargs(args, kwds, deque, "reverse", "deque")
        self = args[0]
        self._a_items[self._b_start:] = self._a_items[self._b_start:][::-1]  # type: ignore[attr-defined]

    def rotate(*args: object, **kwds: object) -> None:
        _receiver(args, deque, "rotate", "deque")
        if kwds:
            raise TypeError("deque.rotate() takes no keyword arguments")
        if len(args) > 2:
            raise TypeError("rotate expected at most 1 argument, got " + str(len(args) - 1))
        _d_rotate(args[0], _clinic_ssize(args[1]) if len(args) == 2 else 1)

    def count(*args: object, **kwds: object) -> int:
        v = _one(args, kwds, deque, "count", "deque")
        self = args[0]
        state = self._d_state  # type: ignore[attr-defined]
        total = 0
        for index in range(_d_size(self)):
            if _same(_d_at(self, index), v):
                total += 1
            if state != self._d_state:  # type: ignore[attr-defined]
                raise RuntimeError(_MUTATED)
        return total

    def index(*args: object, **kwds: object) -> int:   # deque_index_impl(value, [start, [stop]])
        _receiver(args, deque, "index", "deque")
        if kwds:
            raise TypeError("deque.index() takes no keyword arguments")
        count = len(args) - 1
        if count < 1:
            raise TypeError("index expected at least 1 argument, got " + str(count))
        if count > 3:
            raise TypeError("index expected at most 3 arguments, got " + str(count))
        self, v = args[0], args[1]
        size = _d_size(self)
        start = _slice_index(args[2]) if count > 1 else 0
        stop = _slice_index(args[3]) if count > 2 else _SSIZE_MAX
        state = self._d_state  # type: ignore[attr-defined]
        if start < 0:
            start = max(start + size, 0)
        if stop < 0:
            stop = max(stop + size, 0)
        stop = min(stop, size)
        start = min(start, stop)
        for position in range(start, stop):
            if _same(_d_at(self, position), v):
                return position
            if state != self._d_state:  # type: ignore[attr-defined]
                raise RuntimeError(_MUTATED)
        raise ValueError("deque.index(x): x not in deque")

    def insert(*args: object, **kwds: object) -> None:   # deque_insert_impl
        _receiver(args, deque, "insert", "deque")
        if kwds:
            raise TypeError("deque.insert() takes no keyword arguments")
        if len(args) != 3:
            raise TypeError("insert expected 2 arguments, got " + str(len(args) - 1))
        self, value = args[0], args[2]
        index = _clinic_ssize(args[1])
        size = _d_size(self)
        if self._c_maxlen == size:  # type: ignore[attr-defined]
            raise IndexError("deque already at its maximum size")
        if index >= size:
            _d_append(self, value)
            return
        if index <= -size or index == 0:
            _d_appendleft(self, value)
            return
        _d_rotate(self, -index)
        if index < 0:
            _d_append(self, value)
        else:
            _d_appendleft(self, value)
        _d_rotate(self, index)

    def remove(*args: object, **kwds: object) -> None:   # deque_remove_impl
        value = _one(args, kwds, deque, "remove", "deque")
        self = args[0]
        state = self._d_state  # type: ignore[attr-defined]
        size = _d_size(self)
        for index in range(size):
            found = _same(_d_at(self, index), value)
            if state != self._d_state:  # type: ignore[attr-defined]
                raise IndexError(_MUTATED)
            if found:
                _d_delete(self, index)
                return
        raise ValueError("deque.remove(x): x not in deque")

    def __len__(*args: object, **kwds: object) -> int:
        _wrapper(args, kwds, deque, "__len__", 0)
        return _d_size(args[0])

    def __iter__(*args: object, **kwds: object) -> object:
        _wrapper(args, kwds, deque, "__iter__", 0)
        return _make_iterator(_deque_iterator, args[0])

    def __reversed__(*args: object, **kwds: object) -> object:
        _noargs(args, kwds, deque, "__reversed__", "deque")
        return _make_iterator(_deque_reverse_iterator, args[0])

    def __contains__(*args: object, **kwds: object) -> bool:   # deque_contains_lock_held
        _wrapper(args, kwds, deque, "__contains__", 1)
        self, v = args
        state = self._d_state  # type: ignore[attr-defined]
        for index in range(_d_size(self)):
            found = _same(_d_at(self, index), v)
            if found:
                return True
            if state != self._d_state:  # type: ignore[attr-defined]
                raise RuntimeError(_MUTATED)
        return False

    def __getitem__(*args: object, **kwds: object) -> object:   # wrap_sq_item, deque_item
        _wrapper(args, kwds, deque, "__getitem__", 1)
        self = args[0]
        index = _ssize(args[1])
        if index < 0:
            index += len(self)  # type: ignore[arg-type]
        if not 0 <= index < _d_size(self):
            raise IndexError("deque index out of range")
        return _d_at(self, index)

    def __setitem__(*args: object, **kwds: object) -> None:   # wrap_sq_setitem, deque_ass_item
        _wrapper(args[:1], {}, deque, "__setitem__", 0)
        if kwds:
            raise TypeError("wrapper __setitem__() takes no keyword arguments")
        if len(args) != 3:                       # wrap_sq_setitem: PyArg_UnpackTuple
            raise TypeError("__setitem__ expected 2 arguments, got " + str(len(args) - 1))
        self = args[0]
        index = _ssize(args[1])
        if index < 0:
            index += len(self)  # type: ignore[arg-type]
        if not 0 <= index < _d_size(self):
            raise IndexError("deque index out of range")
        self._a_items[len(self._a_items) - 1 - index] = args[2]  # type: ignore[attr-defined]

    def __delitem__(*args: object, **kwds: object) -> None:   # wrap_sq_delitem
        _wrapper(args, kwds, deque, "__delitem__", 1)
        self = args[0]
        index = _ssize(args[1])
        if index < 0:
            index += len(self)  # type: ignore[arg-type]
        if not 0 <= index < _d_size(self):
            raise IndexError("deque index out of range")
        _d_delete(self, index)

    def __add__(*args: object, **kwds: object) -> object:   # deque_concat_lock_held
        _wrapper(args, kwds, deque, "__add__", 1)
        self, other = args
        if not isinstance(other, deque):         # deque_concat: PyObject_IsInstance, the one test here that asks the object's __class__ (RL-655)
            raise TypeError("can only concatenate deque (not \"" + _tp_name(other, 200) + "\") to deque")
        new = _d_copy(self)
        _d_extend(new, other)
        return new

    def __iadd__(*args: object, **kwds: object) -> object:   # deque_inplace_concat
        _wrapper(args, kwds, deque, "__iadd__", 1)
        _d_extend(args[0], args[1])
        return args[0]

    def __mul__(*args: object, **kwds: object) -> object:   # wrap_indexargfunc, deque_repeat
        _wrapper(args, kwds, deque, "__mul__", 1)
        return _d_repeat(args[0], _ssize(args[1]))

    def __rmul__(*args: object, **kwds: object) -> object:
        _wrapper(args, kwds, deque, "__rmul__", 1)
        return _d_repeat(args[0], _ssize(args[1]))

    def __imul__(*args: object, **kwds: object) -> object:
        _wrapper(args, kwds, deque, "__imul__", 1)
        return _d_inplace_repeat(args[0], _ssize(args[1]))

    def __repr__(*args: object, **kwds: object) -> str:   # deque_repr
        _wrapper(args, kwds, deque, "__repr__", 0)
        self = args[0]
        if not _repr_enter(self):
            return "[...]"
        try:
            aslist = list(self)  # type: ignore[call-overload]
            maxlen = self._c_maxlen  # type: ignore[attr-defined]
            if maxlen >= 0:
                return _type_name(self) + "(" + _repr_text(aslist) + ", maxlen=" + str(maxlen) + ")"
            return _type_name(self) + "(" + _repr_text(aslist) + ")"
        finally:
            _repr_leave(self)

    def __lt__(*args: object, **kwds: object) -> object:
        _wrapper(args, kwds, deque, "__lt__", 1)
        return _d_compare(args[0], args[1], 0)

    def __le__(*args: object, **kwds: object) -> object:
        _wrapper(args, kwds, deque, "__le__", 1)
        return _d_compare(args[0], args[1], 1)

    def __eq__(*args: object, **kwds: object) -> object:
        _wrapper(args, kwds, deque, "__eq__", 1)
        return _d_compare(args[0], args[1], 2)

    def __ne__(*args: object, **kwds: object) -> object:
        _wrapper(args, kwds, deque, "__ne__", 1)
        return _d_compare(args[0], args[1], 3)

    def __gt__(*args: object, **kwds: object) -> object:
        _wrapper(args, kwds, deque, "__gt__", 1)
        return _d_compare(args[0], args[1], 4)

    def __ge__(*args: object, **kwds: object) -> object:
        _wrapper(args, kwds, deque, "__ge__", 1)
        return _d_compare(args[0], args[1], 5)

    __hash__ = None  # type: ignore[assignment]

    def __reduce__(*args: object, **kwds: object) -> object:   # deque___reduce___impl
        _noargs(args, kwds, deque, "__reduce__", "deque")
        self = args[0]
        state = self.__getstate__()  # type: ignore[attr-defined]
        it = iter(self)  # type: ignore[call-overload]
        if self._c_maxlen < 0:  # type: ignore[attr-defined]
            return (type(self), (), state, it)
        return (type(self), ((), self._c_maxlen), state, it)  # type: ignore[attr-defined]

    def __sizeof__(*args: object, **kwds: object) -> int:   # deque_sizeof: the struct and where its items are; the runtime's own sizes
        _noargs(args, kwds, deque, "__sizeof__", "deque")
        self = args[0]
        return object.__sizeof__(self) + list.__sizeof__(self._a_items)  # type: ignore[attr-defined, no-any-return]


def _d_inplace_repeat(self: object, n: int) -> object:   # deque_inplace_repeat_lock_held
    size = _d_size(self)
    if size == 0 or n == 1:
        return self
    if n <= 0:
        _d_clear(self)
        return self
    if size == 1:
        item = _d_at(self, 0)
        maxlen = self._c_maxlen  # type: ignore[attr-defined]
        if maxlen >= 0 and n > maxlen:
            n = maxlen
        if n * size > 2**28:
            _bella_refuse("a deque of more than 2**28 items")
        self._d_state += 1  # type: ignore[attr-defined]
        for _ in range(n - 1):
            _d_right_cell(self)
            self._b_start -= 1  # type: ignore[attr-defined]
            self._a_items[self._b_start] = item  # type: ignore[attr-defined]
        return self
    if size > _SSIZE_MAX // n:
        raise MemoryError
    seq = list(self)  # type: ignore[call-overload]
    maxlen = self._c_maxlen  # type: ignore[attr-defined]
    if maxlen >= 0 and n * size > maxlen:
        n = (maxlen + size - 1) // size
    if n * size > 2**28:
        _bella_refuse("a deque of more than 2**28 items")
    for _ in range(n - 1):
        _d_extend(self, seq)
    return self


def _d_repeat(self: object, n: int) -> object:   # deque_repeat
    return _d_inplace_repeat(_d_copy(self), n)


def _make_iterator(cls: type, target: object) -> object:   # deque_iter, deque___reversed___impl
    it = _bella_new_instance(cls)
    it._a_deque = target  # type: ignore[attr-defined]
    it._b_position = 0  # type: ignore[attr-defined]
    it._c_counter = _d_size(target)  # type: ignore[attr-defined]
    it._d_state = target._d_state  # type: ignore[attr-defined]
    return it


def _iterator_new(cls: type, args: tuple[object, ...]) -> object:   # "O!|n"
    if len(args) < 1:                            # the keywords it is given are no one's business
        raise TypeError("function takes at least 1 argument (0 given)")
    if len(args) > 2:
        raise TypeError("function takes at most 2 arguments (" + str(len(args)) + " given)")
    if not issubclass(type(args[0]), deque):
        raise TypeError(_parsed_argument_message("argument 1 must be collections.deque, not ", args[0]))
    index = _ssize(args[1]) if len(args) == 2 else 0   # "O!|n": the index is converted before the deque is looked at (RL-793)
    it = _make_iterator(cls, args[0])
    for _ in range(index):                       # consume items from the queue
        if it._c_counter == 0 and it._d_state == args[0]._d_state:  # type: ignore[attr-defined]
            break
        it.__next__()  # type: ignore[attr-defined]
    return it


class _deque_iterator:
    __module__ = "collections"
    __slots__ = ("_a_deque", "_b_position", "_c_counter", "_d_state")

    def __new__(*args: object, **kwds: object) -> object:
        _new_receiver(args, _deque_iterator, "collections._deque_iterator")
        cls, args = args[0], args[1:]
        return _iterator_new(cls, args)

    def __iter__(*args: object, **kwds: object) -> object:
        _wrapper(args, kwds, _deque_iterator, "__iter__", 0)
        return args[0]

    def __next__(*args: object, **kwds: object) -> object:   # dequeiter_next
        _wrapper(args, kwds, _deque_iterator, "__next__", 0)
        self = args[0]
        target = self._a_deque  # type: ignore[attr-defined]
        if target._d_state != self._d_state:  # type: ignore[attr-defined]
            self._c_counter = 0  # type: ignore[attr-defined]
            raise RuntimeError(_MUTATED)
        if self._c_counter == 0:  # type: ignore[attr-defined]
            raise StopIteration
        item = _d_at(target, self._b_position)  # type: ignore[attr-defined]
        self._b_position += 1  # type: ignore[attr-defined]
        self._c_counter -= 1  # type: ignore[attr-defined]
        return item

    def __length_hint__(*args: object, **kwds: object) -> int:
        _noargs(args, kwds, _deque_iterator, "__length_hint__", "_deque_iterator")
        return args[0]._c_counter  # type: ignore[attr-defined]

    def __reduce__(*args: object, **kwds: object) -> object:   # dequeiter_reduce
        _noargs(args, kwds, _deque_iterator, "__reduce__", "_deque_iterator")
        self = args[0]
        return (type(self), (self._a_deque, _d_size(self._a_deque) - self._c_counter))  # type: ignore[attr-defined]


class _deque_reverse_iterator:
    __module__ = "collections"
    __slots__ = ("_a_deque", "_b_position", "_c_counter", "_d_state")

    def __new__(*args: object, **kwds: object) -> object:
        _new_receiver(args, _deque_reverse_iterator, "collections._deque_reverse_iterator")
        cls, args = args[0], args[1:]
        return _iterator_new(cls, args)

    def __iter__(*args: object, **kwds: object) -> object:
        _wrapper(args, kwds, _deque_reverse_iterator, "__iter__", 0)
        return args[0]

    def __next__(*args: object, **kwds: object) -> object:   # dequereviter_next
        _wrapper(args, kwds, _deque_reverse_iterator, "__next__", 0)
        self = args[0]
        target = self._a_deque  # type: ignore[attr-defined]
        if self._c_counter == 0:  # type: ignore[attr-defined]
            raise StopIteration
        if target._d_state != self._d_state:  # type: ignore[attr-defined]
            self._c_counter = 0  # type: ignore[attr-defined]
            raise RuntimeError(_MUTATED)
        item = _d_at(target, _d_size(target) - 1 - self._b_position)  # type: ignore[attr-defined]
        self._b_position += 1  # type: ignore[attr-defined]
        self._c_counter -= 1  # type: ignore[attr-defined]
        return item

    def __length_hint__(*args: object, **kwds: object) -> int:
        _noargs(args, kwds, _deque_reverse_iterator, "__length_hint__", "_deque_reverse_iterator")
        return args[0]._c_counter  # type: ignore[attr-defined]

    def __reduce__(*args: object, **kwds: object) -> object:
        _noargs(args, kwds, _deque_reverse_iterator, "__reduce__", "_deque_reverse_iterator")
        self = args[0]
        return (type(self), (self._a_deque, _d_size(self._a_deque) - self._c_counter))  # type: ignore[attr-defined]


# ---- defaultdict

def _factory(self: object) -> object:            # dd->default_factory: the field itself, and None before __init__
    return _bella_state_get(self, "_a_factory", None)


class defaultdict(dict):  # type: ignore[type-arg]
    __module__ = "collections"
    __slots__ = ("_a_factory",)

    def __init__(*args: object, **kwds: object) -> None:   # defdict_init
        _wrapper(args[:1], {}, defaultdict, "__init__", 0)
        self = args[0]
        new_default = None
        rest = args[1:]
        if rest:
            new_default = rest[0]
            if not callable(new_default) and new_default is not None:
                raise TypeError("first argument must be callable or None")
            rest = rest[1:]
        old = _factory(self)
        self._a_factory = new_default  # type: ignore[attr-defined]
        dict.__init__(self, *rest, **kwds)  # type: ignore[arg-type]
        del old

    def __missing__(*args: object, **kwds: object) -> object:   # defdict_missing
        key = _one(args, kwds, defaultdict, "__missing__", "defaultdict")
        self = args[0]
        factory = _factory(self)
        if factory is None:
            raise KeyError((key,)[0])
        value = factory()
        return dict.setdefault(self, key, value)  # type: ignore[arg-type]

    def __repr__(*args: object, **kwds: object) -> str:   # defdict_repr
        _wrapper(args, kwds, defaultdict, "__repr__", 0)
        self = args[0]
        base = dict.__repr__(self)  # type: ignore[arg-type]
        factory = _factory(self)
        if factory is None:
            shown = "None"
        elif not _repr_enter(factory):
            shown = "..."
        else:
            try:
                shown = _repr_text(factory)
            finally:
                _repr_leave(factory)
        return _type_name(self) + "(" + shown + ", " + base + ")"

    def copy(*args: object, **kwds: object) -> object:   # defdict_copy, new_defdict
        _noargs(args, kwds, defaultdict, "copy", "defaultdict")
        return type(args[0])(_factory(args[0]), args[0])  # type: ignore[call-arg]

    def __copy__(*args: object, **kwds: object) -> object:
        _noargs(args, kwds, defaultdict, "__copy__", "defaultdict")
        return type(args[0])(_factory(args[0]), args[0])  # type: ignore[call-arg]

    def __reduce__(*args: object, **kwds: object) -> object:   # defdict_reduce
        _noargs(args, kwds, defaultdict, "__reduce__", "defaultdict")
        self = args[0]
        factory = _factory(self)
        return (type(self), () if factory is None else (factory,), None, None, iter(self.items()))  # type: ignore[attr-defined]

    def __or__(*args: object, **kwds: object) -> object:   # defdict_or
        _wrapper(args, kwds, defaultdict, "__or__", 1)
        return _dd_or(args[0], args[1])

    def __ror__(*args: object, **kwds: object) -> object:
        _wrapper(args, kwds, defaultdict, "__ror__", 1)
        return _dd_or(args[1], args[0])


def _dd_or(left: object, right: object) -> object:
    if issubclass(type(left), defaultdict):
        self, other = left, right
    else:
        self, other = right, left
    if not issubclass(type(other), (dict, frozendict)):   # PyAnyDict_Check (RL-503)
        return NotImplemented
    new = type(self)(_factory(self), left)  # type: ignore[call-arg]
    dict.update(new, right)  # type: ignore[arg-type, call-overload]
    return new


# ---- OrderedDict (Objects/odictobject.c)
#
# What PyODictObject adds to its dict is one field here, `_a_od`, made at the first use (tp_alloc zeroes the C's):
# [nodes, first, last, fast, sentinel, state, next id]. A node is [key, hash, prev, next] under its id in `nodes`, prev and
# next ids (None at an end), so that nothing holds a cycle and the nodes let their keys go before the dict lets its entries
# go, as odict_dealloc frees them first. `fast` is od_fast_nodes, a node id (or None) for each entry index of the dict's
# table, rebuilt (_odict_resize) when the table was; `sentinel` is what od_resize_sentinel and od_fast_nodes_size measure,
# the table's layout and size. Every lookup is the dict's own probe with the key's hash already taken (_dict_index), so a
# key's __hash__ and __eq__ run as often as in the C. `state` counts what od_state counts.

_NODES, _FIRST, _LAST, _FAST, _SENTINEL, _STATE, _NEXT_ID = 0, 1, 2, 3, 4, 5, 6
_KEY, _HASH, _PREV, _NEXT = 0, 1, 2, 3
_ITER_REVERSED, _ITER_KEYS, _ITER_VALUES = 1, 2, 4
_NULL: object = object()                         # the C's NULL where a key may be None
_OD_MUTATED = "OrderedDict mutated during iteration"


def _od(self: object) -> list[Any]:
    fields: list[Any] | None = _bella_state_get(self, "_a_od", None)
    if fields is None:
        fields = [{}, None, None, [], None, 0, 0]
        _bella_state_set(self, "_a_od", fields)
    return fields


def _od_index(self: object, fields: list[Any], key: object, hash: int) -> int:   # _odict_get_index
    shape = _dict_shape(self)
    if fields[_SENTINEL] != shape:              # _odict_resize: the table was rebuilt, so every node is looked up again
        fast: list[Any] = [None] * shape[1]
        nodes = fields[_NODES]
        node = fields[_FIRST]
        while node is not None:
            n = nodes[node]
            fast[_dict_index(self, n[_KEY], n[_HASH])] = node
            node = n[_NEXT]
        fields[_FAST] = fast
        fields[_SENTINEL] = shape
    return _dict_index(self, key, hash)


def _od_find_hash(self: object, fields: list[Any], key: object, hash: int) -> Any:   # _odict_find_node_hash
    index = _od_index(self, fields, key, hash)
    return fields[_FAST][index]


def _od_find(self: object, fields: list[Any], key: object) -> Any:   # _odict_find_node
    return _od_find_hash(self, fields, key, _hash_of(key))


def _od_add_head(fields: list[Any], node: int) -> None:
    nodes = fields[_NODES]
    first = fields[_FIRST]
    nodes[node][_PREV] = None
    nodes[node][_NEXT] = first
    if first is None:
        fields[_LAST] = node
    else:
        nodes[first][_PREV] = node
    fields[_FIRST] = node
    fields[_STATE] += 1


def _od_add_tail(fields: list[Any], node: int) -> None:
    nodes = fields[_NODES]
    last = fields[_LAST]
    nodes[node][_PREV] = last
    nodes[node][_NEXT] = None
    if last is None:
        fields[_FIRST] = node
    else:
        nodes[last][_NEXT] = node
    fields[_LAST] = node
    fields[_STATE] += 1


def _od_remove(fields: list[Any], node: int) -> None:   # _odict_remove_node
    nodes = fields[_NODES]
    n = nodes[node]
    if fields[_FIRST] == node:
        fields[_FIRST] = n[_NEXT]
    elif n[_PREV] is not None:
        nodes[n[_PREV]][_NEXT] = n[_NEXT]
    if fields[_LAST] == node:
        fields[_LAST] = n[_PREV]
    elif n[_NEXT] is not None:
        nodes[n[_NEXT]][_PREV] = n[_PREV]
    n[_PREV] = None
    n[_NEXT] = None
    fields[_STATE] += 1


def _od_add_new_node(self: object, fields: list[Any], key: object, hash: int) -> None:   # _odict_add_new_node: at the end
    index = _od_index(self, fields, key, hash)
    if fields[_FAST][index] is not None:        # we already have a node for the key
        return
    node = fields[_NEXT_ID]
    fields[_NEXT_ID] = node + 1
    fields[_NODES][node] = [key, hash, None, None]
    _od_add_tail(fields, node)
    fields[_FAST][index] = node


def _od_clear_node(self: object, fields: list[Any], node: Any, key: object, hash: int) -> None:   # _odict_clear_node
    if fields[_FIRST] is None:                   # let later code decide if this is a KeyError
        return
    index = _od_index(self, fields, key, hash)
    fast = fields[_FAST]
    if node is None:
        node = fast[index]
    if node is None:
        return
    fast[index] = None
    _od_remove(fields, node)
    fields[_NODES].pop(node)[_KEY] = None        # _odictnode_DEALLOC: the key's count, now


def _od_clear_nodes(fields: list[Any]) -> None:   # _odict_clear_nodes: each node lets its key go, first to last
    fields[_FAST] = []
    fields[_SENTINEL] = None
    nodes = fields[_NODES]
    node = fields[_FIRST]
    fields[_FIRST] = None
    fields[_LAST] = None
    while node is not None:
        n = nodes.pop(node)
        node = n[_NEXT]
        n[_KEY] = None
    nodes.clear()
    fields[_STATE] += 1


def _od_setitem_hashed(self: object, key: object, value: object, hash: int) -> None:   # _PyODict_SetItem_KnownHash_LockHeld
    _set_hashed(self, key, hash, value)
    _od_add_new_node(self, _od(self), key, hash)


def _key_error(key: object) -> BaseException:
    """PyErr_SetObject(PyExc_KeyError, key), as odictobject.c raises a missing key: an instance of KeyError is the exception, a tuple
    its arguments, None no argument; anything else the one argument (review F17 #9). `del od[key]` and `od[key]` go through
    _PyErr_SetKeyError instead, which always wraps."""
    if issubclass(type(key), KeyError):
        return key  # type: ignore[return-value]
    if key is None:
        return KeyError()
    if issubclass(type(key), tuple):
        return KeyError(*tuple.__getitem__(key, slice(None)))
    return KeyError(key)


def _od_setitem(self: object, key: object, value: object) -> None:   # PyODict_SetItem
    _od_setitem_hashed(self, key, value, _hash_of(key))


def _od_delitem(self: object, key: object) -> None:   # PyODict_DelItem
    hash = _hash_of(key)
    _od_clear_node(self, _od(self), None, key, hash)
    if _pop_hashed(self, key, hash, _NULL) is _NULL:   # _PyDict_DelItem_KnownHash_LockHeld
        raise KeyError(key)


def _od_popkey_hash(self: object, key: object, failobj: object, hash: int) -> object:   # _odict_popkey_hash
    fields = _od(self)
    node = _od_find_hash(self, fields, key, hash)
    if node is not None:
        _od_clear_node(self, fields, node, key, hash)   # the node first, then the dict's entry
        value = _pop_hashed(self, key, hash, _NULL)
        return failobj if value is _NULL else value
    if failobj is _NULL:
        raise _key_error(key)
    return failobj


def _od_keys_equal(a: object, b: object) -> bool:   # _odict_keys_equal
    fa, fb = _od(a), _od(b)
    state_a, state_b = fa[_STATE], fb[_STATE]
    node_a, node_b = fa[_FIRST], fb[_FIRST]
    while True:
        if node_a is None and node_b is None:
            return True
        if node_a is None or node_b is None:
            return False
        na, nb = fa[_NODES][node_a], fb[_NODES][node_b]
        res = _same(na[_KEY], nb[_KEY])
        if fa[_STATE] != state_a or fb[_STATE] != state_b:
            raise RuntimeError(_OD_MUTATED)
        if not res:
            return False
        node_a, node_b = na[_NEXT], nb[_NEXT]


def _od_richcompare(v: object, w: object, eq: bool) -> object:   # odict_richcompare_lock_held, == and !=
    if not issubclass(type(v), OrderedDict) or not issubclass(type(w), (dict, frozendict)):
        return NotImplemented
    cmp = dict.__eq__(v, w) if eq else dict.__ne__(v, w)  # type: ignore[arg-type]
    if not issubclass(type(w), OrderedDict):
        return cmp
    if eq and cmp is False:
        return cmp
    if not eq and cmp is True:
        return cmp
    return _od_keys_equal(v, w) == eq


def _od_add_pairs(self: object, pairs: object) -> None:   # mutablemapping_add_pairs
    for pair in pairs:  # type: ignore[attr-defined]
        pair_iterator: object = _NULL
        key: object = _NULL
        value: object = _NULL
        failed: BaseException | None = None
        try:
            pair_iterator = iter(pair)
            key = next(pair_iterator, _NULL)  # type: ignore[call-overload]
            if key is _NULL:
                raise ValueError("need more than 0 values to unpack")
            value = next(pair_iterator, _NULL)  # type: ignore[call-overload]
            if value is _NULL:
                raise ValueError("need more than 1 value to unpack")
            if next(pair_iterator, _NULL) is not _NULL:  # type: ignore[call-overload]
                raise ValueError("too many values to unpack (expected 2)")
            self[key] = value  # type: ignore[index]
        except BaseException as e:
            failed = e
        # "Done:": one way out for a turn that ends well and for one that fails, in the C's order, before the next
        # tp_iternext and with the error pending, not handled (RL-782, RL-818)
        del pair, pair_iterator, key, value
        if failed is not None:
            _raise_as_is(failed)


def _od_update_arg(self: object, arg: object) -> None:   # mutablemapping_update_arg
    if type(arg) is dict:                        # PyAnyDict_CheckExact: its items, listed first (PyDict_Items, a frozendict's too)
        _od_add_pairs(self, dict.items(arg))
        return
    if type(arg) is frozendict:
        _od_add_pairs(self, frozendict.items(arg))
        return
    keys = getattr(arg, "keys", _NULL)
    if keys is not _NULL:
        for key in keys():  # type: ignore[operator]
            self[key] = arg[key]  # type: ignore[index]
            del key
        return
    items = getattr(arg, "items", _NULL)
    if items is not _NULL:
        _od_add_pairs(self, items())  # type: ignore[operator]
        return
    _od_add_pairs(self, arg)


def _od_update(self: object, args: tuple[object, ...], kwds: dict[str, object]) -> None:   # mutablemapping_update
    if len(args) > 1:
        raise TypeError("update() takes at most 1 positional argument (" + str(len(args)) + " given)")
    if args:
        _od_update_arg(self, args[0])
    if kwds:
        _od_add_pairs(self, list(kwds.items()))


def _od_or(left: object, right: object) -> object:   # odict_or
    if issubclass(type(left), OrderedDict):
        cls, other = type(left), right
    else:
        cls, other = type(right), left
    if not issubclass(type(other), (dict, frozendict)):
        return NotImplemented
    new = cls(left)
    _od_update_arg(new, right)
    return new


def _od_dict_copy(self: object) -> dict[Any, Any]:   # PyDict_Copy of one that has an __iter__ of its own: dict_merge's keys() path
    copy: dict[Any, Any] = {}
    for key in list(self.keys()):  # type: ignore[attr-defined]
        copy[key] = self[key]  # type: ignore[index]
    return copy


class OrderedDict(dict):  # type: ignore[type-arg]
    __module__ = "collections"
    __doc__ = "Dictionary that remembers insertion order"
    __slots__ = ("_a_od", "__dict__", "__weakref__")
    __release__ = ("__dict__", "__weakref__", "_a_od")       # odict_dealloc: its dict, the weak references, the nodes

    def __init__(*args: object, **kwds: object) -> None:   # odict_init
        _wrapper(args[:1], {}, OrderedDict, "__init__", 0)
        if len(args) > 2:
            raise TypeError("expected at most 1 argument, got " + str(len(args) - 1))
        _od_update(args[0], args[1:], kwds)

    def __setitem__(*args: object, **kwds: object) -> None:   # odict_mp_ass_sub
        _wrapper(args, kwds, OrderedDict, "__setitem__", 2)
        _od_setitem(args[0], args[1], args[2])

    def __delitem__(*args: object, **kwds: object) -> None:
        _wrapper(args, kwds, OrderedDict, "__delitem__", 1)
        _od_delitem(args[0], args[1])

    def __iter__(*args: object, **kwds: object) -> object:   # odict_iter
        _wrapper(args, kwds, OrderedDict, "__iter__", 0)
        return _odict_iter_new(args[0], _ITER_KEYS)

    def __reversed__(*args: object, **kwds: object) -> object:   # odict_reversed
        _noargs(args, kwds, OrderedDict, "__reversed__", "OrderedDict")
        return _odict_iter_new(args[0], _ITER_KEYS | _ITER_REVERSED)

    def __repr__(*args: object, **kwds: object) -> str:   # odict_repr
        _wrapper(args, kwds, OrderedDict, "__repr__", 0)
        self = args[0]
        if dict.__len__(self) == 0:  # type: ignore[arg-type]
            return _type_name(self) + "()"
        if not _repr_enter(self):
            return "..."
        try:
            return _type_name(self) + "(" + _repr_text(_od_dict_copy(self)) + ")"
        finally:
            _repr_leave(self)

    def __eq__(*args: object, **kwds: object) -> object:  # type: ignore[override]
        _wrapper(args, kwds, OrderedDict, "__eq__", 1)
        return _od_richcompare(args[0], args[1], True)

    def __ne__(*args: object, **kwds: object) -> object:  # type: ignore[override]
        _wrapper(args, kwds, OrderedDict, "__ne__", 1)
        return _od_richcompare(args[0], args[1], False)

    def __lt__(*args: object, **kwds: object) -> object:  # odict_richcompare: only == and !=
        _wrapper(args, kwds, OrderedDict, "__lt__", 1)
        return NotImplemented

    def __le__(*args: object, **kwds: object) -> object:
        _wrapper(args, kwds, OrderedDict, "__le__", 1)
        return NotImplemented

    def __gt__(*args: object, **kwds: object) -> object:
        _wrapper(args, kwds, OrderedDict, "__gt__", 1)
        return NotImplemented

    def __ge__(*args: object, **kwds: object) -> object:
        _wrapper(args, kwds, OrderedDict, "__ge__", 1)
        return NotImplemented

    __hash__ = None  # type: ignore[assignment]

    def __or__(*args: object, **kwds: object) -> object:   # odict_or
        _wrapper(args, kwds, OrderedDict, "__or__", 1)
        return _od_or(args[0], args[1])

    def __ror__(*args: object, **kwds: object) -> object:
        _wrapper(args, kwds, OrderedDict, "__ror__", 1)
        return _od_or(args[1], args[0])

    def __ior__(*args: object, **kwds: object) -> object:   # odict_inplace_or
        _wrapper(args, kwds, OrderedDict, "__ior__", 1)
        _od_update_arg(args[0], args[1])
        return args[0]

    @classmethod
    def fromkeys(*args: object, **kwds: object) -> object:   # OrderedDict_fromkeys_impl: _PyDict_FromKeys, through __setitem__
        cls = args[0]
        seq, value = _unpack_keywords("fromkeys", ("iterable", "value"), 0, 1, 2, 0, args[1:], kwds, _NULL)
        d = cls()  # type: ignore[operator]
        if value is _NULL:
            value = None
        for key in seq:  # type: ignore[attr-defined]
            d[key] = value
            del key                              # _PyDict_FromKeys lets go of the key before the next (RL-807)
        return d

    def __sizeof__(*args: object, **kwds: object) -> int:   # odict_sizeof: the dict's, its nodes and its fast-node table
        _noargs(args, kwds, OrderedDict, "__sizeof__", "OrderedDict")
        self = args[0]
        size: int = dict.__sizeof__(self)  # type: ignore[arg-type]   # the runtime's own sizes (spec section 2)
        fields: list[Any] | None = _bella_state_get(self, "_a_od", None)
        if fields is None:                       # no node made yet
            return size
        nodes: dict[object, list[Any]] = fields[_NODES]
        size += list.__sizeof__(fields) + dict.__sizeof__(nodes) + list.__sizeof__(fields[_FAST])
        for node in dict.values(nodes):
            size += list.__sizeof__(node)
        return size

    def __reduce__(*args: object, **kwds: object) -> object:   # OrderedDict___reduce___impl
        _noargs(args, kwds, OrderedDict, "__reduce__", "OrderedDict")
        self = args[0]
        state = self.__getstate__()             # _PyObject_GetState
        items = self.items()  # type: ignore[attr-defined]
        return (type(self), (), state, None, iter(items))

    def setdefault(*args: object, **kwds: object) -> object:   # OrderedDict_setdefault_impl: skips __missing__
        _receiver(args, OrderedDict, "setdefault", "OrderedDict")
        self = args[0]
        key, default = _unpack_keywords("setdefault", ("key", "default"), 0, 1, 2, 0, args[1:], kwds, _NULL)
        if default is _NULL:
            default = None
        if type(self) is OrderedDict:
            result = dict.get(self, key, _NULL)  # type: ignore[arg-type]
            if result is _NULL:
                _od_setitem(self, key, default)
                result = default
            return result
        if key in self:  # type: ignore[operator]
            return self[key]  # type: ignore[index]
        self[key] = default  # type: ignore[index]
        return default

    def pop(*args: object, **kwds: object) -> object:   # OrderedDict_pop_impl: skips __missing__
        _receiver(args, OrderedDict, "pop", "OrderedDict")
        key, default = _unpack_keywords("pop", ("key", "default"), 0, 1, 2, 0, args[1:], kwds, _NULL)
        return _od_popkey_hash(args[0], key, default, _hash_of(key))

    def popitem(*args: object, **kwds: object) -> object:   # OrderedDict_popitem_impl
        _receiver(args, OrderedDict, "popitem", "OrderedDict")
        self = args[0]
        (last,) = _unpack_keywords("popitem", ("last",), 0, 0, 1, 0, args[1:], kwds, _NULL)
        last = True if last is _NULL else bool(last)
        fields = _od(self)
        if fields[_FIRST] is None:
            raise KeyError("dictionary is empty")
        n = fields[_NODES][fields[_LAST] if last else fields[_FIRST]]
        key = n[_KEY]
        value = _od_popkey_hash(self, key, _NULL, n[_HASH])
        return (key, value)

    def keys(*args: object, **kwds: object) -> object:  # type: ignore[override]
        _noargs(args, kwds, OrderedDict, "keys", "OrderedDict")
        return _odict_view(args[0], odict_keys, 0)

    def values(*args: object, **kwds: object) -> object:  # type: ignore[override]
        _noargs(args, kwds, OrderedDict, "values", "OrderedDict")
        return _odict_view(args[0], odict_values, 1)

    def items(*args: object, **kwds: object) -> object:  # type: ignore[override]
        _noargs(args, kwds, OrderedDict, "items", "OrderedDict")
        return _odict_view(args[0], odict_items, 2)

    def update(*args: object, **kwds: object) -> None:   # mutablemapping_update
        _receiver(args, OrderedDict, "update", "OrderedDict")
        _od_update(args[0], args[1:], kwds)

    def clear(*args: object, **kwds: object) -> None:   # OrderedDict_clear_impl
        _noargs(args, kwds, OrderedDict, "clear", "OrderedDict")
        dict.clear(args[0])  # type: ignore[arg-type]
        _od_clear_nodes(_od(args[0]))

    def copy(*args: object, **kwds: object) -> object:   # OrderedDict_copy_impl
        _noargs(args, kwds, OrderedDict, "copy", "OrderedDict")
        self = args[0]
        exact = type(self) is OrderedDict
        od_copy = OrderedDict() if exact else type(self)()
        fields = _od(self)
        state = fields[_STATE]
        node = fields[_FIRST]
        while node is not None:
            n = fields[_NODES][node]
            key = n[_KEY]
            if exact:
                value = dict.get(self, key, _NULL)  # type: ignore[arg-type]
                if value is _NULL:
                    raise _key_error(key)
                _od_setitem_hashed(od_copy, key, value, n[_HASH])
            else:
                od_copy[key] = self[key]  # type: ignore[index]
            if fields[_STATE] != state:
                raise RuntimeError(_OD_MUTATED)
            node = n[_NEXT]
        return od_copy

    def move_to_end(*args: object, **kwds: object) -> None:   # OrderedDict_move_to_end_impl
        _receiver(args, OrderedDict, "move_to_end", "OrderedDict")
        self = args[0]
        key, last = _unpack_keywords("move_to_end", ("key", "last"), 0, 1, 2, 0, args[1:], kwds, _NULL)
        last = True if last is _NULL else bool(last)
        fields = _od(self)
        if fields[_FIRST] is None:
            raise _key_error(key)
        node = fields[_LAST] if last else fields[_FIRST]
        if key is not fields[_NODES][node][_KEY]:
            node = _od_find(self, fields, key)
            if node is None:
                raise _key_error(key)
            if last:
                if node != fields[_LAST]:
                    _od_remove(fields, node)
                    _od_add_tail(fields, node)
            elif node != fields[_FIRST]:
                _od_remove(fields, node)
                _od_add_head(fields, node)


# the iterator (PyODictIter_Type) and the views (PyODictKeys_Type and the others, the dict's views' C subtypes)

class odict_iterator:
    __module__ = "builtins"
    # odictiter_dealloc's order: the odict, the current key, and an item iterator's own pair (di_result: RL-584)
    __slots__ = ("_a_odict", "_b_current", "_c_size", "_d_state", "_e_kind", "_f_result")

    def __iter__(*args: object, **kwds: object) -> object:
        _wrapper(args, kwds, odict_iterator, "__iter__", 0)
        return args[0]

    def __next__(*args: object, **kwds: object) -> object:   # odictiter_iternext
        _wrapper(args, kwds, odict_iterator, "__next__", 0)
        self = args[0]
        key = _odictiter_nextkey(self)
        if key is _NULL:
            raise StopIteration
        kind = self._e_kind  # type: ignore[attr-defined]
        if not kind & _ITER_VALUES:
            return key
        failed: BaseException | None = None
        value: object = _NULL
        try:
            value = dict.get(self._a_odict, key, _NULL)  # type: ignore[attr-defined]
        except BaseException as e:
            failed = e
        if failed is not None:                   # the lookup's own error: "Py_DECREF(key); goto error", the iterator at its end
            del key                              # with that error pending, not handled (RL-650)
            self._b_current = _NULL  # type: ignore[attr-defined]
            self._a_odict = _NULL  # type: ignore[attr-defined]
            _raise_as_is(failed)
        if value is _NULL:
            self._b_current = _NULL  # type: ignore[attr-defined]
            self._a_odict = _NULL  # type: ignore[attr-defined]
            raise _key_error(key)
        if not kind & _ITER_KEYS:
            return value
        if _held_once(self, "_f_result"):            # not in use: the pair it gave last is given again, the old key and value let go
            result = self._f_result  # type: ignore[attr-defined]
            _tuple_set(result, 0, key)
            _tuple_set(result, 1, value)
            return result
        return (key, value)

    def __reduce__(*args: object, **kwds: object) -> object:   # odictiter_reduce: a copy's items, listed
        _noargs(args, kwds, odict_iterator, "__reduce__", "odict_iterator")
        self = args[0]
        tmp = _bella_new_instance(odict_iterator)
        for name in ("_a_odict", "_b_current", "_c_size", "_d_state", "_e_kind"):
            _bella_state_set(tmp, name, _bella_state_get(self, name))
        if not (self._e_kind & _ITER_KEYS and self._e_kind & _ITER_VALUES):  # type: ignore[attr-defined]
            _bella_state_set(tmp, "_f_result", _NULL)
            listed = list(tmp)
            return (_eval_builtin("iter"), (listed,))
        # The C's copy is the struct's bytes: the two share the one reference to the pair, so the copy finds it not in use,
        # gives it as its first item, and the iterator has it afterwards as a pair the list holds too
        _bella_state_set(tmp, "_f_result", _bella_state_get(self, "_f_result"))
        _bella_state_set(self, "_f_result", _NULL)
        try:
            listed = list(tmp)
        finally:
            _bella_state_set(self, "_f_result", _bella_state_get(tmp, "_f_result"))
        return (_eval_builtin("iter"), (listed,))


def _odict_iter_new(od: object, kind: int) -> object:   # odictiter_new
    it = _bella_new_instance(odict_iterator)
    fields = _od(od)
    node = fields[_LAST] if kind & _ITER_REVERSED else fields[_FIRST]
    it._b_current = _NULL if node is None else fields[_NODES][node][_KEY]
    it._c_size = dict.__len__(od)  # type: ignore[arg-type]   # PyODict_SIZE
    it._d_state = fields[_STATE]
    it._a_odict = od
    it._e_kind = kind
    it._f_result = tuple([None, None]) if kind & _ITER_KEYS and kind & _ITER_VALUES else _NULL   # odictiter_new
    return it


def _odictiter_nextkey(it: Any) -> object:     # odictiter_nextkey_lock_held: the current key is tracked, not the node
    od = it._a_odict
    if od is _NULL:
        return _NULL
    if it._b_current is _NULL:                   # we're already done
        it._a_odict = _NULL
        return _NULL
    fields = _od(od)
    if fields[_STATE] != it._d_state:
        it._a_odict = _NULL
        raise RuntimeError(_OD_MUTATED)
    if it._c_size != dict.__len__(od):
        it._c_size = -1                          # make this state sticky
        raise RuntimeError("OrderedDict changed size during iteration")
    failed: BaseException | None = None
    node = None
    try:
        node = _od_find(od, fields, it._b_current)
    except BaseException as e:
        failed = e
    if failed is not None:                       # the lookup's own error (a key's __hash__): "Py_CLEAR(di->di_current)" with that
        it._b_current = _NULL                    # error pending, not handled, and it goes on as it is (RL-650)
        _raise_as_is(failed)
    if node is None:                             # must have been deleted
        key = it._b_current
        it._b_current = _NULL
        raise _key_error(key)
    key = it._b_current
    n = fields[_NODES][node]
    following = n[_PREV] if it._e_kind & _ITER_REVERSED else n[_NEXT]
    it._b_current = _NULL if following is None else fields[_NODES][following][_KEY]
    return key


def _odict_view_iter(name: str, kind: int) -> Any:
    def __iter__(*args: object, **kwds: object) -> object:   # odictkeys_iter and the others
        _wrapper(args, kwds, _view_types[name], "__iter__", 0)
        return _odict_iter_new(_view_dict(args[0]), kind)

    def __reversed__(*args: object, **kwds: object) -> object:
        _noargs(args, kwds, _view_types[name], "__reversed__", name)
        return _odict_iter_new(_view_dict(args[0]), kind | _ITER_REVERSED)

    return {"__module__": "builtins", "__iter__": __iter__, "__reversed__": __reversed__}


_view_types: dict[str, Any] = {}
odict_keys = _view_subtype("odict_keys", type({}.keys()), _odict_view_iter("odict_keys", _ITER_KEYS))
odict_values = _view_subtype("odict_values", type({}.values()), _odict_view_iter("odict_values", _ITER_VALUES))
odict_items = _view_subtype("odict_items", type({}.items()), _odict_view_iter("odict_items", _ITER_KEYS | _ITER_VALUES))
_view_types.update(odict_keys=odict_keys, odict_values=odict_values, odict_items=odict_items)


# ---- _tuplegetter

class _tuplegetter:
    __module__ = "collections"
    __slots__ = ("_a_index", "_b_doc")

    def __new__(*args: object, **kwds: object) -> _tuplegetter:   # tuplegetter_new_impl(index, doc, /)
        _new_receiver(args, _tuplegetter, "collections._tuplegetter")
        cls, args = args[0], args[1:]
        if kwds:
            raise TypeError("_tuplegetter() takes no keyword arguments")
        if len(args) != 2:
            raise TypeError("_tuplegetter expected 2 arguments, got " + str(len(args)))
        self = _bella_new_instance(cls)
        self._a_index = _clinic_ssize(args[0])
        self._b_doc = args[1]
        return self

    def __get__(*args: object, **kwds: object) -> object:   # tuplegetter_descr_get
        if kwds:
            raise TypeError("wrapper __get__() takes no keyword arguments")
        if len(args) < 2:
            raise TypeError("__get__ expected at least 1 argument, got " + str(max(len(args) - 1, 0)))
        if len(args) > 3:
            raise TypeError("__get__ expected at most 2 arguments, got " + str(len(args) - 1))
        self, obj = args[0], args[1]
        owner = args[2] if len(args) == 3 else None
        if obj is None:
            if owner is None:
                raise TypeError("__get__(None, None) is invalid")
            return self
        index = self._a_index  # type: ignore[attr-defined]
        if not issubclass(type(obj), tuple):
            raise TypeError("descriptor for index '" + str(index) + "' for tuple subclasses doesn't apply to '" + _tp_name(obj) + "' object")
        if not 0 <= index < tuple.__len__(obj):  # type: ignore[arg-type]
            raise IndexError("tuple index out of range")
        return tuple.__getitem__(obj, index)  # type: ignore[arg-type]

    def __set__(*args: object, **kwds: object) -> None:   # tuplegetter_descr_set
        _wrapper(args[:1], {}, _tuplegetter, "__set__", 0)
        if len(args) != 3:
            raise TypeError("__set__ expected 2 arguments, got " + str(len(args) - 1))
        raise AttributeError("can't set attribute")

    def __delete__(*args: object, **kwds: object) -> None:
        _wrapper(args, kwds, _tuplegetter, "__delete__", 1)
        raise AttributeError("can't delete attribute")

    def __reduce__(*args: object, **kwds: object) -> object:   # tuplegetter_reduce
        _noargs(args, kwds, _tuplegetter, "__reduce__", "_tuplegetter")
        self = args[0]
        return (type(self), (self._a_index, self._b_doc))  # type: ignore[attr-defined]

    def __repr__(*args: object, **kwds: object) -> str:   # tuplegetter_repr
        _wrapper(args, kwds, _tuplegetter, "__repr__", 0)
        self = args[0]
        return _type_name(self) + "(" + str(self._a_index) + ", " + _repr_text(self._b_doc) + ")"  # type: ignore[attr-defined]


def _count_elements(*args: object, **kwds: object) -> None:   # _collections__count_elements_impl(mapping, iterable, /)
    if kwds:
        raise TypeError("_collections._count_elements() takes no keyword arguments")
    if len(args) != 2:
        raise TypeError("_count_elements expected 2 arguments, got " + str(len(args)))
    mapping, iterable = args
    it = _tp_iter(iterable)
    cls = type(mapping)

    def of_type(name: str) -> object:            # _PyType_Lookup: the classes' own dicts, no metaclass asked (RL-638, RL-644)
        return _type_lookup(mapping, name, None)
    if issubclass(cls, dict) and of_type("get") is vars(dict)["get"] and of_type("__setitem__") is vars(dict)["__setitem__"]:
        for key in it:
            _count_element(mapping, key)
            del key
        return
    bound_get = mapping.get  # type: ignore[attr-defined]
    for key in it:
        mapping[key] = bound_get(key, 0) + 1  # type: ignore[index]
        del key                                  # Py_DECREF(key) before the next tp_iternext (RL-782)
