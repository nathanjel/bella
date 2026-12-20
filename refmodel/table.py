"""An ordinary dict's table, as CPython 3.15.2's Objects/dictobject.c keeps it: its size, its kind and the places of its entries, deleted
ones included. What a program can see of it: where a walk goes on after the dict changed under it, how many keys a lookup
compares on a collision of full hashes, and under CPython ``__sizeof__``, by which the tests check this transcription.

A table is a str table (``DICT_KEYS_UNICODE``) until its first key that is no exact str, and a general one from then on, until
``clear``. The header's ``DictObject`` is written from this (step D of Question 95; D-48 ended with it). An object's ``__dict__``
that shares its class's keys is ``objects.RefDict``'s; where it ends sharing it becomes one of these (``from_split``)."""
from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from typing import Any

MINSIZE = 8
SPLIT_SIZE = 64                                  # a class's shared keys (NEXT_LOG2_SHARED_KEYS_MAX_SIZE)
MAX_PRESIZE = 1 << 17


def usable_fraction(size: int) -> int:
    return (size << 1) // 3


def keysize(minsize: int) -> int:
    """calculate_log2_keysize: the smallest power of two at least minsize, and 8."""
    size = MINSIZE
    while size < minsize:
        size <<= 1
    return size


def estimate(n: int) -> int:
    """estimate_log2_keysize: the table n entries fit without another."""
    return keysize((n * 3 + 1) // 2)


def exact(key: Any) -> bool:
    return type(key) is str


EMPTY, DUMMY = -1, -2                            # DKIX_EMPTY, DKIX_DUMMY


def places(hash_: int, size: int) -> Iterator[int]:
    """The index slots a lookup of this hash goes through, without end (do_lookup, find_empty_slot: PERTURB_SHIFT 5)."""
    mask, perturb = size - 1, hash_ & (1 << 64) - 1
    i = perturb & mask
    while True:
        yield i
        perturb >>= 5
        i = (i * 5 + perturb + 1) & mask


class RefTable:
    """``entries``: [key, value], or None where one was deleted; ``size``: the index slots, 0 for ``Py_EMPTY_KEYS``; ``usable``: the
    entries it takes before the next resize; ``general``: its kind; ``slots``: the index, each slot an entry's place, EMPTY or DUMMY;
    ``made``: which table this is, another after every resize."""

    def __init__(self) -> None:
        self.entries: list[list[Any] | None] = []
        self.size = 0
        self.usable = 0
        self.used = 0
        self.general = False
        self.slots: list[int] = []
        self.made = 0

    # ---- how a table is made ----
    @classmethod
    def from_items(cls, pairs: Iterable[tuple[Any, Any]]) -> RefTable:
        """_PyDict_FromItems (a display of at most fifteen pairs, keyword arguments): more than five pairs, a table for that many,
        general when any key is no exact str."""
        pairs = list(pairs)
        t = cls()
        if len(pairs) > usable_fraction(MINSIZE):
            t._new(MAX_PRESIZE if len(pairs) > usable_fraction(MAX_PRESIZE) else estimate(len(pairs)), not all(exact(k) for k, _ in pairs))
        for k, v in pairs:
            t.store(k, v)
        return t

    @classmethod
    def from_split(cls, items: Iterable[tuple[Any, Any]], size: int = 0, general: bool = False) -> RefTable:
        """dictresize of a split table: for an insert it cannot take (size 0: insertion_resize), or popitem (SPLIT_SIZE)."""
        t = cls()
        t.entries = [[k, v] for k, v in items]
        t.used = len(t.entries)
        t._resize(size or keysize(t.used * 3), general)
        return t

    @classmethod
    def from_keys(cls, keys: RefTable | Iterable[Any], value: Any, *, of_set: bool = False) -> RefTable:
        """dict.fromkeys of an exact dict (dict_dict_fromkeys), of an exact set (dict_set_fromkeys), of anything else."""
        t = cls()
        if isinstance(keys, RefTable):
            t._resize(max(estimate(keys.used), 1), keys.general)
            keys = [k for k, _ in keys.items()]
        elif of_set:
            keys = list(keys)
            t._resize(max(estimate(len(keys)), 1), True)
        for k in keys:
            t.store(k, value)
        return t

    def _new(self, size: int, general: bool) -> None:
        self.size, self.usable, self.general = size, usable_fraction(size), general
        self.slots = [EMPTY] * size
        self.made += 1

    def _resize(self, size: int, general: bool) -> None:
        """dictresize: another table, the deleted entries' places gone; a general table stays one."""
        self.entries = [e for e in self.entries if e is not None]
        self._new(size, self.general or general)
        self.usable -= self.used
        for ix, e in enumerate(self.entries):    # build_indices
            assert e is not None
            self.slots[self._free(hash(e[0]))] = ix

    def _free(self, hash_: int) -> int:
        """find_empty_slot: the first slot on the way that holds no entry, an empty one or a deleted entry's."""
        return next(i for i in places(hash_, self.size) if self.slots[i] < 0)

    # ---- the operations ----
    def find(self, key: Any) -> int:
        """_Py_dict_lookup: the entry's place, or -1. Each entry of the key's hash on the way is compared, the table's key first; one
        whose __eq__ gave the dict another table, or took the entry's key, has the lookup start again (DKIX_KEY_CHANGED)."""
        if self.size == 0:
            return EMPTY
        made, hash_ = self.made, hash(key)
        for i in places(hash_, self.size):
            if (ix := self.slots[i]) == EMPTY:
                return EMPTY
            if ix == DUMMY:
                continue
            entry = self.entries[ix]
            assert entry is not None
            start = entry[0]
            if start is key:
                return ix
            if hash(start) != hash_:
                continue
            equal = bool(start == key)
            if self.made != made or self.slots[i] != ix or (now := self.entries[ix]) is None or now[0] is not start:
                return self.find(key)
            if equal:
                return ix
        raise AssertionError("a lookup ends at an empty slot")

    def store(self, key: Any, value: Any) -> None:
        """insertdict."""
        if (ix := self.find(key)) >= 0:
            entry = self.entries[ix]
            assert entry is not None
            entry[1] = value
        else:
            self._insert(key, value)

    def _insert(self, key: Any, value: Any) -> None:
        """insert_to_emptydict, insert_combined_dict: a key the lookup did not find."""
        if self.size == 0:
            self._new(MINSIZE, not exact(key))
        else:
            if not self.general and not exact(key):
                self._resize(keysize(self.used * 3), True)
            if self.usable <= 0:
                self._resize(keysize(self.used * 3), False)
        self.slots[self._free(hash(key))] = len(self.entries)   # looked for now: a comparison may have filled a slot, or freed one
        self.entries.append([key, value])
        self.usable -= 1
        self.used += 1

    def setdefault(self, key: Any, value: Any) -> Any:
        if (ix := self.find(key)) < 0:
            self._insert(key, value)
            return value
        entry = self.entries[ix]
        assert entry is not None
        return entry[1]

    def delete(self, key: Any) -> Any:
        """delitem_common: the place stays, and its room is not given back."""
        ix = self.find(key)
        if ix < 0:
            raise KeyError(key)
        entry = self.entries[ix]
        assert entry is not None
        self.slots[self.slots.index(ix)] = DUMMY
        self.entries[ix] = None
        self.used -= 1
        return entry[1]

    def popitem(self) -> tuple[Any, Any]:
        """dict_popitem: the entries end before the one taken; the room is not given back."""
        while self.entries[-1] is None:
            self.entries.pop()
        self.slots[self.slots.index(len(self.entries) - 1)] = DUMMY
        entry = self.entries.pop()
        assert entry is not None
        self.used -= 1
        return entry[0], entry[1]

    def clear(self) -> None:
        made = self.made
        self.__init__()  # type: ignore[misc]
        self.made = made + 1

    def copy(self) -> RefTable:
        """copy_lock_held: cloned when at most a third of its entries' places are deleted ones, else merged into a new dict."""
        t = RefTable()
        if self.used and self.used >= len(self.entries) * 2 // 3:
            t._clone(self)
        else:
            t.update(self)
        return t

    def _clone(self, other: RefTable) -> None:
        self.entries = [None if e is None else list(e) for e in other.entries]
        self.size, self.usable, self.used, self.general = other.size, other.usable, other.used, other.general
        self.slots = list(other.slots)
        self.made += 1

    def update(self, other: RefTable) -> None:
        """dict_dict_merge: an empty dict takes a clean table as it is; otherwise one resize where the whole would not fit, general
        when the other is, then each entry in turn."""
        if other is self or other.used == 0:
            return
        if self.used == 0 and other.used == len(other.entries) and (other.size == MINSIZE or usable_fraction(other.size // 2) < other.used):
            self._clone(other)
            return
        if usable_fraction(self.size) < other.used:
            self._resize(estimate(self.used + other.used), other.general)
        for k, v in other.items():
            self.store(k, v)

    # ---- what it holds ----
    def items(self) -> list[tuple[Any, Any]]:
        return [(e[0], e[1]) for e in self.entries if e is not None]

    def next_(self, pos: int) -> tuple[int, Any, Any] | None:
        """_PyDict_Next: the first entry at `pos` or after it, deleted places passed over, and the place after it."""
        for ix in range(pos, len(self.entries)):
            if (e := self.entries[ix]) is not None:
                return ix + 1, e[0], e[1]
        return None

    def sizeof(self) -> int:
        """dict.__sizeof__ less an empty dict's: the keys object, its index and its entries (_PyDict_KeysSize)."""
        if self.size == 0:
            return 0
        width = 1 if self.size < 1 << 8 else 2 if self.size < 1 << 16 else 4
        return KEYS_HEADER + self.size * width + usable_fraction(self.size) * (24 if self.general else 16)


KEYS_HEADER = 32                                 # sizeof(PyDictKeysObject) without its arrays, checked by the tests


class RefShared:
    """A class's shared keys (DICT_KEYS_SPLIT): exact strs at 64 slots, in the order they came; none is ever deleted."""

    def __init__(self, names: Iterable[str] = ()) -> None:
        self.names: list[str] = []
        self.slots = [EMPTY] * SPLIT_SIZE
        for name in names:
            self.note(name)

    def note(self, name: str) -> None:
        self.slots[next(i for i in places(hash(name), SPLIT_SIZE) if self.slots[i] < 0)] = len(self.names)
        self.names.append(name)

    def find(self, key: Any, shares: Callable[[], bool] = lambda: True) -> int:
        """unicodekeys_lookup_generic, a key that is no exact str: the class's names are compared at the slots on its way, whether the
        object has a value under them or not, and the first that is equal is the one, value or none. A slot may come twice before an
        empty one, and is compared again. -2 (the lookup starts again): after a comparison the dict shares these keys no more."""
        hash_ = hash(key)
        for i in places(hash_, SPLIT_SIZE):
            if (ix := self.slots[i]) == EMPTY:
                return EMPTY
            if hash(self.names[ix]) == hash_:
                equal = bool(self.names[ix] == key)
                if not shares():
                    return DUMMY
                if equal:
                    return ix
        raise AssertionError("a lookup ends at an empty slot")
