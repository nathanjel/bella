# A91 differential review at ad7bebc

I compared CPython 3.15.2 and Bella at `ad7bebc` with `PYTHONHASHSEED=0`. The programs, emitted C++, binaries, output, errors, statuses and diffs are beside this report. CPython source references are relative to the archived `Python-3.15.2/` tree extracted here. Bella references are relative to the repository root.

I built each program with `.venv/bin/python val/wbuild.py r val/a91/NAME.py`. The `check` script runs the reference with `.venv/bin/python -P -s` and the compiled binary with the same hash seed. For large sizes, `isolated` runs each side once per row with `ulimit -v 16777216` and `timeout 10`. Use that script for `repeat`, `giant_hint`, `width`, `shift`, `exported`, `failed_init`, `unpack` and `position`. Its first argument is the program stem and its second is the row count. The row number in the logs is supplied by the script. The reductions below omit the type-checker directive.

I found **16 observable differences**. Some share a cause. The missing initial clear in bytearray initialization affects both self-input and failed counts. Building an intermediate list in int.from_bytes affects both hint lookup and the first exception. All 25 programs exited with status zero and empty stderr on both sides. The programs catch the exceptions shown below.

## Reinitializing a bytearray from itself retains its old contents

```python
target = bytearray(b'x')
target.__init__(target)
print(target)
```

CPython 3.15.2 prints

```text
bytearray(b'')
```

Bella prints

```text
bytearray(b'x')
```

CPython clears the receiver at `Objects/bytearrayobject.c:995–999` before reading the buffer at 1079–1097. Bella checks whether it could resize at `runtime/src/bytes.cpp:2141` but leaves the bytes in place. At 2173–2177 it copies those same bytes back. This is the first case in `basics.py`.

## A failing iterator leaves the wrong bytes in a bytearray

```python
target = bytearray(b'x')
def raising():
    yield 65
    raise ValueError
try:
    target.__init__(raising())
except ValueError:
    print(target)
```

CPython 3.15.2 prints

```text
bytearray(b'A')
```

Bella prints

```text
bytearray(b'x')
```

CPython clears first, then appends to the receiver as it goes (`Objects/bytearrayobject.c:995–999, 1129–1181`). Bella builds a separate string and replaces the contents only on success (`runtime/src/bytes.cpp:2141–2147, 2186–2197`). In `visible.py`, callbacks see the old bytes throughout and an append by the iterator is lost on success. The separate reductions in `empty.py` cover both a nonempty target and one that starts empty.

## isdisjoint skips a set subclass's iterator

```python
class YieldingSet(set):
    def __iter__(self):
        yield set()
try:
    print({1}.isdisjoint(YieldingSet()))
except TypeError:
    print('TypeError')
```

CPython 3.15.2 prints

```text
TypeError
```

Bella prints

```text
True
```

CPython uses stored entries only for an exact set or frozenset here. Otherwise it iterates and calls `set_contains_key`, which rejects the yielded set (`Objects/setobject.c:1924–1957, 612–622`). Bella's `Kind::Set` branch includes subclasses and checks their underlying table instead (`runtime/src/set.cpp:676–685`). See `basics.py`.

## A TypeError binding `__length_hint__` disappears

```python
class Raising:
    def __iter__(self):
        return iter([1])
    @property
    def __length_hint__(self):
        raise TypeError("lookup")
try:
    print(list(Raising()))
except TypeError:
    print('TypeError')
```

CPython 3.15.2 prints

```text
TypeError
```

Bella prints

```text
[1]
```

CPython propagates descriptor lookup errors at `Objects/abstract.c:113–119`. Only a TypeError from calling the bound method supplies the default at 120–128. Bella catches TypeError around the combined lookup and call (`runtime/src/ops.cpp:2919–2926`), so list construction proceeds. The seven differences in `special.py` cover list construction, reinitialization, extension, starred display, sorted, bytes and bytearray.extend. See `basics.py` for the reduction.

## A same-size table replacement changes the answer to set membership

```python
class Replacing:
    first = True
    def __hash__(self):
        return hash(frozenset())
    def __eq__(self, other):
        if self.first:
            self.first = False
            target.intersection_update(target.copy())
            return True
        return False

target = set(range(5))
target.add(Replacing())
print(set() in target)
```

CPython 3.15.2 prints

```text
False
```

Bella prints

```text
True
```

CPython compares the table pointer as well as the slot after equality runs and retries if either changed (`Objects/setobject.c:153–162, 421–426`). The intersection swaps in a separate table of the same size (`1512–1541, 1850–1861`). The second comparison returns False. Bella swaps tables too (`runtime/src/set.cpp:396–400, 644–648`), but its lookup checks only the size and the key at that slot (lines 63–74, called at 195). It accepts the first True. In `mutation.py` this also changes the comparison count in removal, discard and other lookups. For a false comparison in add, the same retry difference appears at `Objects/setobject.c:286–295` and `runtime/src/set.cpp:119–124`. D-58 concerns a dictionary whose old address might be reused. Here both set tables exist at the swap. See `replace.py`.

## Starred unpacking ignores a hint that fits the new list

```python
import sys
class Counting:
    def __iter__(self):
        return self
    def __next__(self):
        if hasattr(self, 'done'):
            raise StopIteration
        self.done = True
        return 1
    def __length_hint__(self):
        return sys.maxsize

if __name__ == '__main__':
    try:
        first, *rest = Counting()
        print(rest)
    except MemoryError:
        print("MemoryError")
```

CPython 3.15.2 prints

```text
MemoryError
```

Bella prints

```text
[]
```

CPython makes a fresh list for the remaining iterator (`Python/ceval.c:2430`, `Objects/abstract.c:2081–2098`). The overflow check sees zero existing items and preallocation fails before another next call (`Objects/listobject.c:1309–1326, 219–243`). Bella has already put the first item in the vector passed to `make_room` (`runtime/src/ops.cpp:2637–2648`). At lines 1075–1078 adding that item to the hint would overflow, so Bella ignores the hint and reads on. Rows 49, 64, 65 and 67 of `giant_hint.py` show this with one or two leading targets. The result is successful unpacking instead of MemoryError. See `unpack.py`.

## A list subclass assigned to its own slice is iterated

```python
class Yielding(list):
    def __iter__(self):
        return iter([3,4])

target = Yielding([1,2])
target[:] = target
print(target)
```

CPython 3.15.2 prints

```text
[1, 2]
```

Bella prints

```text
[3, 4]
```

CPython copies the list storage directly for self-assignment (`Objects/listobject.c:3845–3854`). Bella makes a separate list and extends it with the original (`runtime/src/ops.cpp:2118–2123`). Since the new list is distinct, the self-extension shortcut at 2980 does not apply and line 2991 calls the override. See `subclasses.py`.

## Dictionary views ignore a set subclass's length

```python
class Sized(set):
    def __len__(self):
        print('len')
        return 2
    def __iter__(self):
        yield set()

print({1:0}.keys() == Sized([1]))
try:
    print({1:0}.keys().isdisjoint(Sized()))
except TypeError:
    print('TypeError')
```

CPython 3.15.2 prints

```text
len
False
len
True
```

Bella prints

```text
True
TypeError
```

CPython calls PyObject_Size on the other operand for comparisons and isdisjoint (`Objects/dictobject.c:6520–6536, 6918–6938`). Bella reads the underlying table count directly (`runtime/src/set.cpp:522–532, 542–548`). That changes both equality and which side gets iterated. The compiled disjointness check tries the unhashable set against the keys view. CPython tries 1 against the empty set subclass. See `subclasses.py`.

## A huge in-place bytearray repeat masks BufferError

```python
if __name__ == '__main__':
    target = bytearray(b'x')
    view = memoryview(target)
    try:
        target *= 2**60
    except Exception as error:
        print(type(error).__name__, target)
```

CPython 3.15.2 prints

```text
BufferError bytearray(b'x')
```

Bella prints

```text
MemoryError bytearray(b'x')
```

CPython checks the product, then calls the resize routine, which checks for exports before allocating (`Objects/bytearrayobject.c:483–490, 287–293`). Bella reserves a temporary first and only checks for a live export when copying back (`runtime/src/bytes.cpp:2717–2736`). The allocation fails first. Both leave the target intact. Rows 12–15 of `width.py` reproduce it. See `exported.py`.

## int.from_bytes asks the iterator for the hint instead of its source

```python
class Raising:
    def __iter__(self):
        return iter([1])
    def __length_hint__(self):
        raise ValueError

try:
    print(int.from_bytes(Raising()))
except ValueError:
    print("ValueError")
```

CPython 3.15.2 prints

```text
ValueError
```

Bella prints

```text
1
```

CPython takes the iterable through PyObject_Bytes (`Objects/longobject.c:6487–6496`, `Objects/object.c:871–899`). It gets an iterator, then asks the original argument for a hint (`Objects/bytesobject.c:3148–3154, 3063–3074`). Bella calls list on the iterator at `runtime/src/bigint.cpp:748–762, 772`. That asks for a second iterator and for its hint (`runtime/src/ops.cpp:2991–2994`). A distinct iterable’s exception is lost. In `width.py` rows 156–161, the same path returns 1 for a huge `__len__` where CPython raises MemoryError or OverflowError. See `from_bytes.py`.

## A failed bytearray count leaves the old contents intact

```python
if __name__ == '__main__':
    target = bytearray(b'x')
    try:
        target.__init__(2**60)
    except MemoryError:
        print(target)
```

CPython 3.15.2 prints

```text
bytearray(b'')
```

Bella prints

```text
bytearray(b'x')
```

CPython empties the bytearray before converting the count and resizing (`Objects/bytearrayobject.c:995–999, 1058–1076`). Bella checks resizability but keeps the contents until assignment (`runtime/src/bytes.cpp:2141–2147, 2157–2170`). This shares the missing initial clear with self-initialization. It matters even if count conversion fails, as in rows 10 and 11 of `width.py`. See `failed_init.py`.

## int.from_bytes reads past an invalid byte

```python
def raising():
    yield 256
    raise RuntimeError
try:
    int.from_bytes(raising())
except Exception as error:
    print(type(error).__name__)
```

CPython 3.15.2 prints

```text
ValueError
```

Bella prints

```text
RuntimeError
```

CPython converts and range-checks each item before fetching the next (`Objects/longobject.c:6487–6496`, `Objects/object.c:899`, `Objects/bytesobject.c:3148–3154, 3080–3104`). Bella materializes the entire iterator at `runtime/src/bigint.cpp:758–760` before converting any item. The later exception wins. See `consumption.py`.

## bytearray.extend runs an iterator finalizer after committing the bytes

```python
target = bytearray()
class Producing:
    def __iter__(self):
        return Finishing()
class Finishing:
    done = False
    def __next__(self):
        if self.done:
            raise StopIteration
        self.done = True
        return 65
    def __del__(self):
        target.append(66)

target.extend(Producing())
print(target)
```

CPython 3.15.2 prints

```text
bytearray(b'BA')
```

Bella prints

```text
bytearray(b'AB')
```

CPython drops the iterator before it appends the temporary buffer (`Objects/bytearrayobject.c:2322–2338`). Bella holds the local iterator reference through the append (`runtime/src/bytes.cpp:2315–2334`). This changes both the length seen by the finalizer and the final order of the bytes. See `consumption.py` and the baextend rows in `finish.py`.

## An iterator advanced by `__len__` leaves a stale hint

```python
import sys
class Advancing:
    def __getitem__(self,index):
        if index > 1:
            raise IndexError
        return index
    def __len__(self):
        next(it)
        return sys.maxsize

if __name__ == '__main__':
    it = iter(Advancing())
    target = [9]
    try:
        target.extend(it)
        print(target)
    except MemoryError:
        print("MemoryError", target)
```

CPython 3.15.2 prints

```text
MemoryError [9]
```

Bella prints

```text
[9, 1]
```

CPython subtracts the sequence iterator’s position after asking the sequence for its length (`Objects/iterobject.c:86–101`). The result is sys.maxsize minus one. Added to one existing item, it fits in a signed size and leads to MemoryError (`Objects/listobject.c:1309–1332`). Bella saves the position before calling `__len__` (`runtime/src/ops.cpp:2899–2907`). The stale zero gives a hint of sys.maxsize. The sum would overflow, so `make_room` at 1075–1078 ignores the hint and the target grows. See `position.py`.

## bytearray.extend replaces an exception from a str subclass’s iterator

```python
class Raising(str):
    def __iter__(self):
        yield 1
        raise TypeError("next")
try:
    bytearray().extend(Raising())
except TypeError as error:
    print(error)
```

CPython 3.15.2 prints

```text
next
```

Bella prints

```text
expected iterable of integers; got: 'str'
```

CPython rewords a TypeError only when converting a yielded item. A failure from PyIter_Next survives unchanged (`Objects/bytearrayobject.c:2286–2297, 2322–2326`). Bella catches TypeError around the whole loop at `runtime/src/bytes.cpp:2325–2330, 2068`, including calls to the iterator. This is the Text row for next and mode 2 in `byte_sources.py`. See `text_iterator.py`.

## An exported empty bytearray accepts reinitialization from an empty list

```python
target = bytearray()
view = memoryview(target)
try:
    target.__init__([])
    print("ok")
except BufferError:
    print("BufferError")
view.release()
```

CPython 3.15.2 prints

```text
BufferError
```

Bella prints

```text
ok
```

CPython rejects any export before looking at the source (`Objects/bytearrayobject.c:991–999`). Bella checks for exports only when the size would change (`runtime/src/bytes.cpp:2133–2142, 2193–2195`). Both checks see zero as the current and requested size, so neither rejects the operation. See `empty.py`.

## What agreed

Fourteen sweeps produced 16,347 paired rows. The table counts exact stdout matches. The 568 unequal rows include six covered by D-37 in `giant_hint.py` (43, 45, 59, 61, 75 and 77), leaving 562 rows exhibiting the differences above. Eleven additional programs contributed 19 targeted checks, counted separately to avoid inflating the sweep totals. Each of the two view checks in `subclasses.py` counts its callback output and result together.

| Program | Coverage | Rows | Agreed |
|---|---|---:|---:|
| `neighbours.py` | Set methods, operator.contains, dictionary operations and views, collisions, exceptional and unusual hashes | 1,080 | 1,080 |
| `views.py` | Set algebra including -=, &= and ^=, dictionary views, collections.abc.Set, hashable sets whose hash later fails | 3,990 | 3,780 |
| `mutation.py` | Equality and hash callbacks clearing, removing, replacing, growing, shrinking or swapping tables | 2,304 | 2,235 |
| `keys_life.py` | Temporary keys, exceptions and message finalizers, comparison and formatting errors | 175 | 175 |
| `key_changes.py` | Keys mutating themselves during hashing and comparison, dictionary operations, views and set retries | 2,280 | 2,280 |
| `order.py` | Changing lengths, fallback hints, old sequence protocol, starred targets and displays, sorted, map, zip, reversed, dict.items and generators | 3,240 | 3,240 |
| `special.py` | Descriptors, metaclasses and subclasses of built-ins across list, tuple and byte consumers | 800 | 793 |
| `visible.py` | Aliasing, reinitialization, slices, partial failure and callback appends to lists and bytearrays | 784 | 686 |
| `finish.py` | Iterator and item finalization, tuple buffer boundary, early and late failures | 528 | 438 |
| `byte_sources.py` | Byte conversion, callbacks and failure order across constructors, extension, slice assignment and int.from_bytes | 280 | 212 |
| `giant_hint.py` | Huge self-iterator hints, starred targets, list growth, slices and byte consumers | 112 | 102 |
| `repeat.py` | Sequence repetition in both orders, direct methods, in-place state and empty targets | 360 | 360 |
| `width.py` | Widths, precisions, index objects, shifts, exports, integer conversions and resize failures | 180 | 164 |
| `shift.py` | In-place shifts around the 30-bit digit limit, positive and negative multi-digit inputs | 234 | 234 |
| **Total** | | **16,347** | **15,779** |

All the `views.py` differences involved the set subclass with overrides. The in-place operators and the collections.abc.Set rows agreed. All 69 differences in `mutation.py` involved table swaps. Clear, removal and growth agreed. In `visible.py` all 392 list rows agreed, including changes seen through an alias after partial failure. The bytearray self-input control runs under all 49 callback settings, which do not affect that control. The counts describe executions and include these repetitions. All list and tuple rows in `finish.py` agreed, including failures on either side of the eight-item tuple buffer. The shift sweep agreed on the exception class, message and original value. The repeat sweep agreed on all recorded outcomes and alias contents.

## What I did not reach

I did not exhaust combinations of nested callbacks, alternate table layouts, every formatting flag or every integer digit boundary. I used finite sources for the large hints. I did not run an unbounded iterator, a self-feeding list iterator or a case requiring a large allocation to succeed. The report covers the three requested mechanisms only.
