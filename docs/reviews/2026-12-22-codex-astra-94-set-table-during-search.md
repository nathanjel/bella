# Set lookup during mutation at f3b9aae

Nine observed differences are grouped below by the operation that exposes them. Findings 5 and 6 concern the table count itself. Both are cases of address reuse without an intervening empty set. Finding 7 changes which key a subsequent comparison can pop. The remaining findings concern lookup callers, frozensets and finalizer order.

All C line numbers refer to the local CPython 3.15.2 tree. All examples ran with hash seed 0, with the default allocator and again with `PYTHONMALLOC=malloc`. I built the programs using `.venv/bin/python val/wbuild.py r` and ran each binary twice. The per-run timeout was ten seconds. `run.sh` records stdout, stderr and status separately. The examples below omit the compiler input directive `# mypy: ignore-errors`.

## 1. Failed intersection finalizes the current key before the partial result

`interror.py` (both CPython runs and both binary runs exit 0 with empty stderr, as for the other examples unless stated).

```python
class Recording:
    def __init__(self, value):
        self.value = value
    def __hash__(self):
        return self.value
    def __eq__(self, other):
        return self.value == other
    def __del__(self):
        print(self.value)

class Raising:
    def __hash__(self):
        return 2
    def __eq__(self, other):
        left.clear()
        right.clear()
        del other
        raise ValueError

left = {1, Raising()}
right = {Recording(1), Recording(2)}
try:
    left & right
except ValueError:
    print("caught")
```

CPython prints

```text
1
2
caught
```

Bella prints

```text
2
1
caught
```

In CPython 3.15.2 `Objects/setobject.c:1733–1750`, the result owns the first key and the loop holds the second. The failing comparison clears both sets and drops its argument. On error CPython decrefs the result first, then the current key. In `runtime/src/set.cpp:301–318`, unwinding destroys the local key in `each_entry` before the result in its caller `intersection`. That reverses the finalizers.

## 2. Failed subtraction also reverses the two finalizers

`differror.py`

```python
class Recording:
    def __init__(self, value):
        self.value = value
    def __hash__(self):
        return self.value
    def __eq__(self, other):
        return self.value == other
    def __del__(self):
        print(self.value)

class Raising:
    def __hash__(self):
        return 2
    def __eq__(self, other):
        left.clear()
        right.clear()
        del other
        raise ValueError

left = {Raising()}
right = {Recording(1), Recording(2)}
try:
    right - left
except ValueError:
    print("caught")
```

CPython prints

```text
1
2
caught
```

Bella prints

```text
2
1
caught
```

CPython's `Objects/setobject.c:2099–2102,2124–2144` builds a partial difference from the left operand, releases that result on a lookup error and then releases the current key. In `runtime/src/set.cpp:301–308,359–373`, the current key again belongs to the inner loop and the partial result to the outer function. The first key here entered the result because it was absent from the searched set.

## 3. Comparing two already hashed frozensets runs an extra mutating comparison

`cached.py`

```python
class Clearing:
    def __hash__(self):
        return 0
    def __eq__(self, other):
        target.clear()
        return False

a = frozenset([0, 1])
b = frozenset([Clearing(), 2])
hash(a)
hash(b)
target = {1}
print(a == b, len(target))
```

CPython prints

```text
False 1
```

Bella prints

```text
False 0
```

This is the frozenset search case. The mutable set is the side effect of the lookup. CPython stores the aggregate hash in `Objects/setobject.c:1015–1026`. At lines 2489–2497 the unequal cached hashes rule out equality before subset testing. Bella computes the hash without saving it (`runtime/src/core.cpp:993–1006`, `runtime/include/bella/object.hpp:2290–2304`). Its length check in `runtime/src/set.cpp:450–456` leads straight to `issubset` (404–408) and the collision at hash zero clears the set.

## 4. A failed lookup during iteration releases the key before its iterator

`itererror.py`

```python
class Recording:
    def __hash__(self):
        return 0
    def __del__(self):
        print("key")

class Producing:
    def __iter__(self):
        return self
    def __next__(self):
        return Recording()
    def __del__(self):
        print("iterator")

class Source:
    def __iter__(self):
        return Producing()

class Raising:
    def __hash__(self):
        return 0
    def __eq__(self, other):
        target.clear()
        del other
        raise ValueError

for method in ["update", "difference_update", "intersection"]:
    target = {Raising()}
    try:
        getattr(target, method)(Source())
    except ValueError:
        print(method)
```

CPython prints

```text
iterator
key
update
iterator
key
difference_update
iterator
key
intersection
```

Bella prints

```text
key
iterator
update
key
iterator
difference_update
key
iterator
intersection
```

The comparison clears the searched set and drops its reference to the argument before raising. On this path CPython releases the iterator first in `Objects/setobject.c:1231–1237` (update), 2013–2019 (difference update) and 1786–1790 (intersection, where the partial result also goes before the key). Bella releases each loop variable before its enclosing iterator in `runtime/src/set.cpp:276–277,347–349,325–333`. Here the two finalizers expose that order even with no previous successful match.

## 5. Two intersections can keep a successful match without ever emptying the set

Reduced to `twice.py`

```python
class Swapping:
    first = True
    def __hash__(self):
        return 0
    def __eq__(self, other):
        print("eq")
        if self.first:
            self.first = False
            target.intersection_update(other_set)
            target.intersection_update(other_set)
            return True
        return False

target = {Swapping(), 1, 2, 3, 4}
other_set = set(target)
print(0 in target)
```

CPython prints

```text
eq
True
```

Bella prints

```text
eq
eq
False
```


In `rebuild.py`, row `5 swap 2 True in`, both CPython runs printed

```text
5 swap 2 True in True 5 ['k', 1, 2, 3, 4] ['eq']
```

Both Bella runs printed

```text
5 swap 2 True in False 5 ['k', 1, 2, 3, 4] ['eq', 'eq']
```

The two body swaps both leave five elements. CPython's `Objects/setobject.c:1829–1838,1856–1862,1519–1540,1566–1567,734–753` installs the intersection's table and frees the old table with the temporary. The second intersection can get the original address. The single comparison and its accepted answer imply the same table address and same key at the slot at lines 153–162. Bella increments the count twice in `runtime/src/set.cpp:410–416,439–442`. For a heap table, lines 62–63 and 79–83 force a restart even if the second replacement restores every entry. This extends the address reuse mechanism of RL-1327 to a set that stays full throughout. The two CPython allocators agreed on this row. Address reuse is inferred from control flow, not measured by printing addresses.

## 6. Repeated dummy cleanup can lose a match while the set stays nonempty

Reduced to `trim.py`

```python
class Shrinking:
    first = True
    def __hash__(self):
        return 0
    def __eq__(self, other):
        print("eq")
        if self.first:
            self.first = False
            for i in range(2):
                target.difference_update(range(1,9))
                target.update(range(1,9))
            return True
        return False

target = {Shrinking()}
target.update(range(1,13))
print(0 in target)
```

CPython prints

```text
eq
True
```

Bella prints

```text
eq
eq
False
```


In the reduction, each pass removes eight of thirteen elements. Eight dummies exceed the threshold of seven for 32 slots. Five survivors give a resize target of twenty and therefore another 32-slot table. The second pass can reclaim the first table’s address.

In `rebuild.py`, row `47 trim 4 True in`, the result was True with one comparison on both CPython runs and False with two on both Bella runs. The callback never removes the stored key. There are at least 25 elements throughout. Removing and reinserting a range repeatedly can leave enough dummies to trigger a rebuild during `difference_update`. CPython's `Objects/setobject.c:2025–2028,484–562` and Bella's `runtime/src/set.cpp:350–351,33–42` rebuild the table. The same address versus count test as in finding 5 then decides the result.

## 7. Clearing during comparison resets where the next pop starts

`finger.py`

```python
class Refilling:
    def __hash__(self):
        return 2
    def __eq__(self, other):
        target.clear()
        target.update([0, 1])
        return False

target = {0, Refilling()}
target.pop()
print(2 in target, target.pop())
```

CPython prints

```text
False 1
```

Bella prints

```text
False 0
```

The first pop removes 0 and leaves the cursor at slot 1. In `Objects/setobject.c:914–933` CPython starts the next pop at the saved cursor masked to the new table. Neither `set_clear_internal` (646–690) nor `set_empty_to_minsize` (634–643) resets it. Bella explicitly zeroes `finger` in `runtime/src/set.cpp:292–298`, so its next pop (628–638) begins at 0. Both lookups correctly miss after the entry changes. The final set is {0} on CPython and {1} on Bella. This uses only the embedded eight slots.

The same difference affected the lookup itself in fixed-seed `scatter.py` rows 145 and 4097. An initial pop advanced the cursor before the first comparison called `__init__`. The next comparison popped key 501 on CPython and the original stored key on Bella, changing the remaining comparisons and contents. Both initializers call the clear routine for a nonempty table (C lines 2770–2774 and Bella lines 591–596).

In `popstate.py`, 1,127 rows differed for each of clear, reinitialization, self-subtraction and self-XOR. Both self operations go through clear (C lines 1976–1977, 2210–2219, 2298–2300 and 2378–2387, Bella lines 337–338, 381–382 and 435–446). All 2,912 controls using a body swap or individual removals agreed.

## 8. Exact frozenset membership misses the same key on a second hash

`identity.py`

```python
class Counting:
    count = 0
    def __hash__(self):
        self.count += 1
        target.add(self.count)
        return self.count * 8

target = set()
key = Counting()
frozen = frozenset([key])
print(key in frozen, len(target))
```

CPython prints

```text
True 2
```

Bella prints

```text
False 2
```

This requires a key that changes its hash, deliberately outside the usual stable-hash convention. Its two hash calls also mutate a set. Hashes 8 and 16 start in the same slot of an eight-slot table. In `Objects/setobject.c:414–425,172–185` CPython selects the exact-frozenset comparison and tests identity before comparing the saved hash. In `runtime/src/set.cpp:198–208,67–83,46–47` the shared lookup requires a matching hash before reaching identity. The mutable-set path in CPython also tests the hash first (142–148).

## 9. A set display whose collision raises finalizes the untried element first

`displayerror.py`

```python
class Recording:
    def __init__(self, value):
        self.value = value
    def __hash__(self):
        return 0
    def __eq__(self, other):
        target.clear()
        del self, other
        raise ValueError
    def __del__(self):
        print(self.value)

target = {1}
try:
    {Recording(1), Recording(2), Recording(3)}
except ValueError:
    print(len(target))
```

CPython prints

```text
2
3
1
0
```

Bella prints

```text
3
2
1
0
```

No element has compared equal here, so D-43's duplicate case does not apply. In CPython `Python/bytecodes.c:2547–2569` transfers items in source order. The failing addition releases item 2 (`Objects/setobject.c:286–295,332–334,372`), then the interpreter closes the remaining item 3 before releasing the partial set holding item 1. In `runtime/src/set.cpp:575–579`, the builder borrows the items. The caller still owns all three in `displayerror-r.cpp:86–99`, and the temporary variables unwind in reverse order. The mutating comparison cleared the other set in both runs.

## Frozenset checks inside an active mutable-set lookup

`nestedfrozen.py` puts findings 3 and 8 inside the stored element's comparison in `0 in target`. Here are the operation, outer answer, surviving length and events. CPython printed

```text
eq True 1 ['outer', False]
ne True 1 ['outer', True]
identity False 21 [8, 'outer', 16, True, 'outer']
```

Bella printed

```text
eq False 0 ['outer', 'clear', False]
ne False 0 ['outer', 'clear', True]
identity False 21 [8, 'outer', 16, False, 'outer']
```

In the first two rows, the extra inner comparison clears the outer table. The outer lookup restarts and misses. In the last row, the second hash grows the outer set on both sides, so both repeat the outer comparison. Only the inner membership answer differs.

## Differential coverage

The table counts independent input rows in the sweeps. Agreement means identical output across both CPython allocators and both compiled runs. Rows include controls where the operation short-circuits, copies stored hashes, rejects the other type, or reaches no callback. The small reproductions and the three nested checks above are separate from these counts.

| Program | Inputs | Agreed | What was exercised |
|---|---:|---:|---|
| `probe.py` | 10,800 | 10,800 | Membership, addition, discard and removal with two colliding keys, first or second comparison or both, ten mutations |
| `relations.py` | 27,216 | 27,216 | Equality and ordering in both directions, subset, superset and disjointness |
| `algebra.py` | 45,696 | 45,696 | Four binary operators, their augmented forms and the eight methods, including keys-view intersection |
| `rehash.py` | 24,570 | 24,570 | The same comparisons and algebra with mutation when a hash is requested |
| `lifetime.py` | 8,960 | 8,960 | Dropping the outer reference, method and operator operands, set and frozenset subclasses, element and container deaths |
| `finalize.py` | 10,080 | 10,080 | Mutation from key, neighbor or comparison-result finalizers, truth conversion and errors |
| `weak.py` | 324 | 324 | The third probing loop via ABC negative-cache lookup, clearing or growing the cache or raising in metaclass equality |
| `dummies.py` | 4,608 | 4,608 | Reuse of remembered dummy slots, a replacement key, small-table rebuilds and growth |
| `rebuild.py` | 3,680 | 2,731 | One to four intersections, trims or refills |
| `popstate.py` | 8,736 | 4,228 | Pop before, during and after a lookup, including shrinking and clearing |
| `construct.py` | 7,920 | 7,617 | Set and frozenset construction, copy, displays, comprehensions, iteration, initialization and update |
| `scatter.py` | 6,000 | 5,998 | Seed 9403152, equal hashes mixed with distinct hashes colliding in low bits, two successive actions, exceptions and reflected equality |
| `retry.py` | 5,472 | 5,472 | A hashable set subclass as key, mutation before TypeError in hash or equality and a possible retry with the key's current frozen hash |
| **Total** | **164,062** | **158,300** | **13 sweeps** |

Of the remaining 5,762 rows, 5,284 showed findings. These comprise 572 body swaps, seven dummy cleanups, 4,558 pop-cursor differences and 147 failed displays. The other findings were isolated with targeted programs. I excluded 111 rows where the two CPython allocators disagreed, 259 more explicit large clear-and-refill rows where they agreed but Bella restarted (RL-1327), and 108 duplicate display cases (D-43). Both allocators can return the same answer even in the known refill class.

There were 23 successfully built programs including the nine reproductions and `nestedfrozen.py`. All 92 executions exited 0 with empty stderr. No binary changed stdout between runs. `audit.py` checks the saved results. The first attempt to build `probe.py` stopped at type checking before I added the input directive.

## Limits

The sizes include 0 through 22 and selected larger sets up to several hundred, with growth at five and nineteen insertions, shrinking and repeated replacements. The relation and algebra matrices use a set or subclass against a set, frozenset, dict, keys view or list. The size, mutation and operation combinations are sampled across programs. I did not exhaust every combination, allocator history, hash pattern or depth of reentrant mutation. The ABC check exercises the negative cache. I did not separately exercise the registry and positive cache. A new exact set under construction in a display or comprehension was not directly accessible to the callback. Those cases changed a reachable set or source during construction. Direct mutation of a partially populated destination was exercised through initialization and update.
