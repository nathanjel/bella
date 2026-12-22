# Typed truth, identity, membership and repetition at 7f57999

**Five observable differences, identical in all three builds.** One concerns exceptional cleanup in a comparison chain. Four concern the shared set lookup path. I found no difference attributable to switching on machine truths or in-place identity and string membership, and no mismatch in the 1,114 repetition cases. The reduced examples below give stdout for CPython and for every Bella build. All runs exited 0 with empty stderr.

Differential runs use CPython 3.15.2 and three builds of each input. Tags are `on` (defaults), `nt` (BELLA_TRUTHS=off), and `ni` (BELLA_IS_IN=off). The runner is `run.sh`. The supplied CPython source directory was partial. C paths below are relative to `val/a90/Python-3.15.2/`, extracted from the local `val/cpython-src/archive/Python-3.15.2.tar.xz`.

## A failed membership inside a chain reverses the two finalizers

In `chains.py`, row `5 0 2 0` makes A and B, calls B's containment method, then asks its result for a truth that raises. CPython prints `5 0 2 0 ValueError AB@?abH!F`. Each binary prints `5 0 2 0 ValueError AB@?baH!F`. Lowercase letters mark finalizers, H the handler, ! the decision's finalizer. There are 60 such different rows, including invalid bool results.

CPython `Python/codegen.c:2004–2015` puts the retained middle operand **below** the left one with SWAP and COPY. `Python/bytecodes.c:3335–3346` leaves all three entries on error. `Python/generated_cases.c.h:13120–13137` pops them from the top. The first pop leaves the middle alive, the second kills the left and the third kills the middle.

Bella's `pipeline/l1/frontend.py:1883–1902` binds the middle operand once in the right side of the first comparison. `pipeline/backend/cpp.py:1045–1057` declares the temporaries in slot order. See `chains-on.cpp:1316,1522–1535`. The left is t1 and the middle t2. The membership window declines this pair. When `runtime/src/ops.cpp:764–765,912` throws, the explicit release of t1 is skipped. C++ destroys t2 first. The retained middle reference beneath the left on CPython's stack has no counterpart in the unwind order.

The reduced test `order.py` needs no user-defined containment or truth method. The cast leaves a non-container in the middle.

```python
from typing import cast
from collections.abc import Container

class Recording:
    def __init__(self, label: str) -> None:
        self.label = label
    def __del__(self) -> None:
        print(self.label)

def check() -> None:
    if Recording("left") in cast(Container[object], Recording("middle")) is None:
        print("hit")

try:
    check()
except TypeError:
    print("caught")
```

| CPython stdout | Bella stdout |
| --- | --- |
| left | middle |
| middle | left |
| caught | caught |

The TypeError here comes from `Objects/abstract.c:2240–2249,2149–2159` and `runtime/src/ops.cpp:766–772`. See `order-on.cpp:349–374` for the throwing call at 366, the skipped release at 367 and the read of the middle at 373 that would have followed a successful search. The `Ref` destructor at `runtime/include/bella/object.hpp:515–517` drops each reference. These objects are acyclic.

## A mutable set needle reaches equality as a frozenset and a hit becomes a miss

`setkeys.py:1–10`

```python
class Recording:
    def __hash__(self) -> int:
        return hash(frozenset())
    def __eq__(self, other: object) -> bool:
        print(type(other).__name__)
        return isinstance(other, set)

empty: set[int] = set()
if empty in {Recording()}:
    print("hit")
```

CPython prints `set` then `hit`. Bella prints `frozenset` twice, with no hit.

In `Objects/setobject.c:2545–2564`, CPython computes the hash of the unhashable set as if frozen but searches with the **original key**. Lines 144–162 compare the stored object to that key. In `setkeys-on.cpp:141–148` the exact-string test declines and `rt::compare` goes through `runtime/src/ops.cpp:911,748` to `runtime/src/set.cpp:181–182`. There `with_set_key` (138–146) substitutes a fresh frozenset for the key itself. That changes the argument at lines 51–53 and reverses the equality result. The failed search visits slot zero twice for this hash (lines 10–12,57–78). This is a changed membership answer, independent of set iteration order.

## A frozenset subclass's hash error disappears

`setkeys.py:12–19`

```python
class RaisingHash(frozenset[int]):
    def __hash__(self) -> int:
        raise TypeError

try:
    print(RaisingHash() in {frozenset()})
except TypeError:
    print("hash error")
```

CPython prints `hash error`. Bella prints `True`.

`Objects/setobject.c:2549–2555,346–358` propagates a TypeError for this key. `PySet_Check` at `Include/setobject.h:36–38` covers set and its subclasses only. Bella's test at `runtime/src/set.cpp:142` accepts all of `Kind::Set`, including frozen instances (82–84). Lines 144–146 retry with a plain frozenset, losing the exception. This membership is used as a value at `setkeys-on.cpp:178` and goes directly to the shared comparison path.

## A TypeError from equality causes a second comparison

`setkeys.py:21–31`

```python
class RaisingEquality:
    def __hash__(self) -> int:
        return hash(frozenset())
    def __eq__(self, other: object) -> bool:
        print("compare")
        raise TypeError

try:
    print(frozenset() in {RaisingEquality()})
except TypeError:
    print("comparison error")
```

CPython prints `compare` then `comparison error`. Bella prints `compare`, `compare`, `comparison error`.

Here the plain frozenset hashes successfully. CPython's fallback ends before the lookup in `Objects/setobject.c:2549–2563`. Lines 155–158 propagate the comparison error. In Bella, `setkeys-on.cpp:219` calls `rt::compare`. The try block at `runtime/src/set.cpp:139–143` includes the callback from line 182, hence the lookup at 70 and equality at 52. The TypeError triggers a second lookup at line 146, running the user's method twice. All three set differences are in code unchanged between the parent of 39ed05d and 7f57999.

## Set membership formats a discarded hash exception and runs user code

`changes.py:56–69`

```python
class RecordingMessage:
    def __str__(self) -> str:
        print("message")
        return "error"

class Raising(set[int]):
    pass

def raising_hash(self: Raising) -> int:
    raise TypeError(RecordingMessage())

setattr(Raising, "__hash__", raising_hash)
container: set[object] = {frozenset()}
print(Raising() in container)
```

CPython prints `True` alone. Bella prints `message` then `True`. The extra line is printed by the program's own `__str__`. The program never reads an exception message.

CPython `Objects/setobject.c:2549–2563` clears the mutable set's hash TypeError directly and computes the fallback hash. The formatting in `set_unhashable_type` (346–358) is skipped. In `changes-ni.cpp:349`, membership as a value calls `rt::compare`. At `runtime/src/set.cpp:140,181–182` the first lookup already uses `set_key_hash`. That calls `container_hash` in `runtime/src/core.cpp:1321–1329,1335`, which converts the exception to text at 1326 before the outer catch in `set.cpp:141–146` can discard it.

## What the binaries exercised

I used `PYTHONHASHSEED=0 .venv/bin/python -P -s` for the reference and the same hash seed for the binaries. The runner compares stdout, stderr and status separately. The shared wrapper was updated during the run, and interrupted builds were retried. For the `changes-ni` invocation I started the same `val/wbuild.py` via `runpy` with multiprocessing set to `fork` because the sandbox blocked the forkserver socket. The wrapper still controls the shared slot and compiler. All nine sources passed a separate `mypy --strict` check.

* At `truth-on.cpp:1211–1228`, the calls and their releases surround `truth_here` and assignments between machine bools. Lines 1191 and 1392 show negation in a condition and the boxed result of a negation used as a value. Compare `truth-nt.cpp:1251–1280` for `truth_ref` and `test`.
* `members-on.cpp:2209–2411` has the two membership windows, two membership values via `compare`, two identity branches and two boxed identity values. `members-nt.cpp:2250–2475` uses branch flags. `members-ni.cpp:2189–2385` uses `compare` for all eight. `lifetimes-on.cpp:1149–1213,1282,1448–1452` covers temporaries inside loops and cleanup.
* The string tests have exact operands accepted by `runtime/include/bella/runtime.hpp:1743–1747` under the program's `-O1` (`pipeline/build.py:219–220`). See `text-on.cpp:888–908,1459–1486` for both release shapes, `text-nt.cpp:1463–1495` for the flags, and `text-ni.cpp:1415–1438` for the ordinary comparisons. The subclass and non-string rows test the fallback.
* `blocks-on.cpp:1423,1437,1446,1845,1851`, `blocks-nt.cpp:1454,1471,1480,1879,1885` and `blocks-ni.cpp:1411,1425,1434,1833,1839` show ordinary, reflected and in-place multiplication. For a list or tuple, `runtime/include/bella/runtime.hpp:1567–1622` takes the general operation, reaching `runtime/src/ops.cpp:392–395,270–325,259–265`. Nonempty multi-copy rows reach the reference additions and block copies. The switches leave repetition enabled. Compare `Objects/listobject.c:841–880,1102–1139` and `Objects/tupleobject.c:611–655`.
* The failing chain takes the ordinary membership call at `chains-nt.cpp:1561` and `chains-ni.cpp:1526`. The reduction does so at `order-nt.cpp:365` and `order-ni.cpp:363`. The string window in the default build declines before taking the same path. The chain rewrite and slot declaration order predate the steps. The first step changes which temporaries are bools at `pipeline/backend/cpp.py:1050–1051` but the operand slots are still owning references. The four set examples use the same set lookup code with both switches off individually.

## Agreement and limits

I reran all 36 processes independently and checked their output and status against the saved files. For every input, the three compiled stdout streams were byte-for-byte identical. The table counts input cases once, including the reduced tests. `order.py` prints three lines for one case and `setkeys.py` prints multiple lines across three cases. The extra line in `changes.py` belongs to the last case.

| Program | Cases | Agreed with CPython in all builds | Coverage |
| --- | ---: | ---: | --- |
| `truth.py` | 8,640 | 8,640 | If, while, conditional expression, filters, assert, not, nested and/or, alternating truth, bool before length, invalid results, negative and overflowing lengths, raising calls |
| `chains.py` | 2,592 | 2,532 | Non-bool equality and ordering results, repeated truth, branches and values, mixed identity and membership chains, short circuit and lifetime traces. The differences split evenly between ValueError and TypeError |
| `members.py` | 2,380 | 2,380 | Eight operations per row across list, tuple, set, frozenset, dict, keys, values, items, str, bytes, range, custom containment, iteration and indexing, str override and invalid container. Includes shared and distinct NaNs, collisions, exceptions, mutation, and failing operand calls |
| `text.py` | 1,088 | 1,088 | 576 string pairs and 512 generated rows with seed 937. NUL, combining marks, lone and adjacent surrogates, non-BMP characters, subclasses, filters, loops and a generator |
| `lifetimes.py` | 432 | 432 | Finalizers and weakref callbacks around conditions and values, loop transfers, returns, handlers and finally |
| `blocks.py` | 970 | 970 | 960 list, tuple and subclass rows with ordinary, reflected and in-place repetition, zero, negative, bool, index protocol and oversized counts, repeated references, partial deletion and callbacks. Ten self-containing list rows explicitly break the cycle |
| `changes.py` | 145 | 144 | 144 cases of list mutation or failure during index conversion after numeric dispatch declines, plus the discarded hash exception |
| `order.py` | 1 | 0 | Reduced chain failure |
| `setkeys.py` | 3 | 0 | Reduced set lookup cases |
| **Total** | **16,251** | **16,186** | **65 differing cases** |

I did not allocate multi-billion-element results to test the limits of reference counts. Oversized counts exercised rejection before the copy. The switches provide no separate implementation of repetition to compare against the block copy. I did not measure cycle collection or use the identity of equal immediates as evidence. The comparisons cover the printed observations and exception classes, without a survey of exception message wording.
