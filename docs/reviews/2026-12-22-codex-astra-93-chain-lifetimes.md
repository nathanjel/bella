# Question 103 · expression lifetimes at f3b9aae

**3,377 of 3,644 cases agreed on all three paths.** I found seven differences in release order. Four affect both compiled code and L2 (#2, #4, #6 and #7), and three affected only L2 (#1, #3 and #5). None reversed a chain's left and middle operands relative to one another.

I compared CPython 3.15.2, L2 and the compiled programs. Section 2 of the dialect specification (line 29) requires synchronous finalisation in CPython's order off cycles. Paths to C sources below are relative to `val/cpython-src/tree/Python-3.15.2/`. Output blocks show stdout. Unless indicated, stderr was empty and exit status was 0. Each test expression has its own source site and runs once.

## 1. L2 drops a `for` loop's iterator before a failing comparison's operands

The first part of `reduced.py` reproduces this. The object labelled iterator is the unvisited element kept alive by the iterator.

```python
class Recording:
    def __init__(self, name: str) -> None:
        self.name = name
    def __del__(self) -> None:
        print(self.name)
    def __lt__(self, other: object) -> bool:
        del self, other
        raise ValueError

try:
    for item in [None, Recording("iterator")]:
        print(Recording("left") < Recording("middle") < 0)
except ValueError:
    print("caught")
```

CPython and compiled

```
left
middle
iterator
caught
```

L2

```
iterator
left
middle
caught
```

`Python/codegen.c:3678–3688` puts a copy of the middle below the left. The comparison releases its operands (`Python/bytecodes.c:3232–3255`), then exception unwinding pops the surviving middle and only then the iterator (6485–6512). In `pipeline/l2/eval2.py:763–776` the loop's own finally clears its holds first. The enclosing try clears expression temporaries later (811–821, 636–639). The numbers from `pipeline/l2/lower.py:563–586` put left and middle in the right relative order but the iterator bypasses that ordering. In `structures.py` rows 94–97 the iterator itself prints. Even when the traceback retains both operands, the iterator precedes the call's earlier argument and callable in L2.

## 2. Sequence patterns drop wildcard elements in reverse order

Use the first two methods of Recording above with the second part of `reduced.py`.

```python
match (Recording("first"), 1 < 2 < 3, Recording("last")):
    case (_, True, _):
        print("matched")
```

CPython

```
first
last
matched
```

Compiled and L2

```
last
first
matched
```

The disassembly shows UNPACK_SEQUENCE, POP_TOP, the identity test, then POP_TOP. `Python/codegen.c:6485–6538` chooses unpacking for this pattern. `Python/bytecodes.c:2057–2067` and `Python/ceval.c:2358–2410` put the first item on top. Bella's `pipeline/l1/frontend.py:1805–1834` builds an items container and reads individual subscripts. L2 uses `unpack_iterable` (`pipeline/l2/eval2.py:1146–1147`). The container keeps the wildcard values together until cleanup, when they die back to front. Both deaths precede the body, so the difference concerns their order, outside D-52's line attribution. See also `structures.py` rows 63–65.

Compiled `reduced.py` and `structures.py` reproduce #2. See `reduced-t.cpp:205–216`. The emitted `structures-t.cpp:11334–11345` unpacks, reads just element 1 and clears the whole subject and items container. The compiled loop rows in #1 agree with CPython.

## 3. L2 enters `finally` with the failed `else` or `except` expression still live

The reductions in `cleanup.py` use Recording from #1. They cover #3, the caller case in #4 and #5.

```python
try:
    try:
        pass
    except TypeError:
        pass
    else:
        print(Recording("left") < Recording("middle") < 0)
    finally:
        print("finally")
except ValueError:
    print("caught")
```

CPython and compiled

```
left
middle
finally
caught
```

L2

```
finally
left
middle
caught
```

`Python/codegen.c:2373–2402` places the whole try/except inside the protected region. `Python/bytecodes.c:6485–6512` pops the failed expression before entering the cleanup. In `pipeline/l2/eval2.py:811–824` the inner unwind covers only the try body. Lines 825–859 emit handlers and else directly before finally. The enclosing unwind clears their temporaries too late. In `control.py` 24–27 and 31–34 this also moves the callable and earlier argument past finally, even if the traceback keeps the operands.

## 4. A cancelled return survives into the handler

### The caller handles the exception

```python
def returning() -> Recording:
    try:
        return Recording("return")
    finally:
        print(Recording("left") < Recording("middle") < 0)
try:
    returning()
except ValueError:
    print("caught")
```

CPython and compiled

```
left
middle
return
caught
```

L2

```
left
middle
caught
return
```

`Python/codegen.c:2262–2298` preserves the return value on the stack through cleanup. A failed cleanup unwinds that stack (`Python/bytecodes.c:6493–6511`). `pipeline/l2/eval2.py:787–794` copies the value to a local ending in `ret`. The frame cleanup (592–609, 636–639) clears numbered temporaries and synthetic names, leaving that extra reference in the traceback. See `control.py` 38–41.

### A handler within the returning function

`closing.py` uses Dropping with the same three methods as Recording in #1. The pending return stays alive even when the handler runs in the same frame and there is no need to retain that frame after the call.

```python
def interrupted() -> object:
    try:
        try:
            return Dropping("return")
        finally:
            print(Dropping("left") < Dropping("middle") < 0)
    except ValueError:
        print("caught")
    return None

interrupted()
```

CPython

```
left
middle
return
caught
```

Compiled and L2

```
left
middle
caught
return
```

The same test can suspend while computing the middle.

```python
from collections.abc import Generator

def suspend() -> Generator[None, Dropping, object]:
    try:
        try:
            return Dropping("return")
        finally:
            print(Dropping("left") < (yield) < 0)
    except ValueError:
        print("caught")
    return None

stream = suspend()
next(stream)
try:
    stream.throw(ValueError)
except StopIteration:
    print("stop")
```

CPython

```
left
return
caught
stop
```

Compiled and L2

```
left
caught
return
stop
```

See also `Python/codegen.c:572–586` for the return preserved under the finally body and `pipeline/l2/eval2.py:787–794,811–824` for the surviving return local.

In the generator, `pipeline/backend/cpp.py:768–769` reserves a slot for `ret`. The handler clears numbered temporaries and synthetic names (805–816, 848–857). In `closing-t.cpp:34732,34867–34921`, slot 0 for `ret` survives while these temporaries clear. Rows 18–19 of the same program also show the return dying after an outer finally on close and throw during delegation.

### What keeps the return alive in compiled code

`unwind.py` row 112 runs the same-function reduction above with event recording. CPython prints

```
112 dropa +return +a +b <a -a -b -return caught ok
```

Compiled and L2 print

```
112 dropa +return +a +b <a -a -b caught -return ok
```

`pipeline/backend/cpp.py:727–728,1491–1495,1581–1615` declares a function-wide `Ref ret` and transfers the return value there before jumping to the cleanup. In `unwind-t.cpp:30171,30184–30185,30216–30246,30258–30267` the comparison throws past the pending return. The catch runs with `ret` still owning the object. This explains why a handler in the caller agrees in compiled code but one inside the function does not. It also delays the death past a surrounding `__exit__` (row 24) and past an enclosing finally (row 17).

## 5. L2's failed comprehension keeps its item beyond the handler's entry

```python
try:
    print([1 for item in [Recording("item")] if Recording("left") < Recording("middle") < 0])
except ValueError:
    print("caught")
```

CPython and compiled

```
left
middle
item
caught
```

L2

```
left
middle
caught
item
```

`Python/codegen.c:4913–4953` restores the shadowed local before reraising. L2 calls a host helper (`pipeline/l2/eval2.py:694–703`). Its frame unwind (592–609) clears temporaries and hidden variables but leaves the ordinary item local in the traceback. There is only one loop variable and no returned result here. D-40 describes order among last values and relative to the result on return. Here the helper has already unwound when the caller catches the error, and the item still lives. See `control.py` 59–62, 66–69, 73–76, 80–83 and 101–104.

Compiled `cleanup.py` and all 119 compiled `control.py` rows agree with CPython. The three reductions in `cleanup.py` isolate L2 differences.

## 6. Failed subscript target releases unpacked values backwards

End of `held.py`, with Dropping as above.

```python
data: dict[bool,Dropping] = {}
try:
    data[Dropping("left") < Dropping("middle") < 0], other = [Dropping("first"), Dropping("last")]
except ValueError:
    print("caught")
```

CPython

```
left
middle
first
last
caught
```

Compiled and L2

```
left
middle
last
first
caught
```

Disassembly gives BUILD_LIST and UNPACK_SEQUENCE before evaluating the first target's key. `Python/codegen.c:3524–3539` visits targets in order, `Python/bytecodes.c:2057–2067` and `Python/ceval.c:2380–2401` put the first value on top. The stack pops first before last after the key fails (`Python/bytecodes.c:6505–6512`). `pipeline/l2/lower.py:380–394` numbers unpacked temporaries in target order, making first the lowest. `pipeline/l2/eval2.py:729–735,636–639` assigns them in that order and unwinds them highest first. The chain itself releases left before middle correctly. Tuple and list sources both show the problem (`held.py` rows 115–118 and 143–146).

Compiled `held-t.cpp:3770–3789` assigns first to t3 and last to t4. They are declared in that order, so t4 dies first. See `pipeline/backend/cpp.py:1429–1439,2148–2156`. The operand slots t7 and t6 correctly unwind left before middle.

## 7. A failed match guard inside a loop gives three different release orders

End of `subjects.py`. Use Dropping from #4 (the methods of Recording in #1).

```python
def identity(value: object) -> object:
    return value

try:
    for item in (None, Dropping("iterator")):
        match identity(Dropping("subject")):
            case Dropping() if Dropping("left") < Dropping("middle") < 0:
                pass
            case None:
                pass
except ValueError:
    print("caught")
```

CPython

```
left
middle
subject
iterator
caught
```

Compiled

```
left
middle
iterator
subject
caught
```

L2

```
iterator
left
middle
subject
caught
```

`Python/codegen.c:2149–2176` puts the iterator below the loop body. The next case needs the subject, so the first pattern uses a copy (6596–6612). The guard runs with the original subject above the iterator (6634–6646), then the exception pops the stack in reverse (`Python/bytecodes.c:6505–6512`). The guard never reaches a case body.

The subject is a synthetic local in `pipeline/l1/frontend.py:1698–1723`. The compiled try destroys its temporary slots, including the iterator, before its catch clears synthetic locals (`pipeline/backend/cpp.py:1627–1634`). See `subjects-t.cpp:2352–2376,2400–2406,2464–2469`. In L2 the loop finally clears the iterator before even the comparison operands (#1). This holds for 24 generated rows with scalar, sequence or mapping subjects and for the reduction.

### Decorators and chained assignment values also outlive the iterator in compiled code

`held.py` 10, 66, 94 and 108 show the same ordering as #7. The comparison fails while evaluating a later decorator or a subscript key in a chained assignment. The earlier decorator or the assignment value is still live.

| Row | CPython | Compiled | L2 |
| --- | --- | --- | --- |
| 10 | `+i +x +f +p +a +b <a -a -b -p -f -x -i ValueError` | `+i +x +f +p +a +b <a -a -b -p -f -i -x ValueError` | `+i +x +f +p +a +b <a -i -a -b -p -f -x ValueError` |
| 94 | `+i +q +x +a +b <a -a -b -x -q -i ValueError` | `+i +q +x +a +b <a -a -b -x -i -q ValueError` | `+i +q +x +a +b <a -i -a -b -x -q ValueError` |

`Python/codegen.c:1023–1034,1494,3115–3127` leaves earlier decorators and the copied value on the stack. `pipeline/l1/frontend.py:1567–1575,2544–2559` saves them in synthetic locals. `pipeline/backend/cpp.py:694–710` emits the StackValues guard before the temporary slots. In `held-t.cpp:7211–7226,20525–20538` this puts the iterator's destruction before the guard drops the earlier decorator (`x`) or assignment value (`q`).


`stack.py` reduces both cases. Add this method to Recording in #1 and run the two statements below.

```python
    def __call__(self, arg:object) -> Recording:
        return self

data: dict[bool, Recording] = {}
try:
    for item in (None, Recording("iterator")):
        data[Recording("left") < Recording("middle") < 0] = other = Recording("value")
except ValueError:
    print("caught")

try:
    for item in (None, Recording("iterator")):
        @Recording("decorator")
        @Recording("left")(Recording("a") < Recording("b") < 0)
        def record() -> None:
            pass
except ValueError:
    print("caught")
```

| CPython | Compiled | L2 |
| --- | --- | --- |
| left | left | iterator |
| middle | middle | left |
| value | iterator | middle |
| iterator | value | value |
| caught | caught | caught |
| a | a | iterator |
| b | b | a |
| left | left | b |
| decorator | iterator | left |
| iterator | decorator | decorator |
| caught | caught | caught |

`stack-t.cpp:144–164,185–187,215–238,268–271` shows t5 holding the iterator inside the try and the catch dropping `_val17` or `_dec20` afterwards.

## What agreed and what I did not reach

The first, middle and last operands themselves unwound in the expected relative order in the cases I ran. I found no repeat of the RL-1297 reversal, including when a middle came from a branch, a method whose class lost the method during argument evaluation, or a suspended expression. The differences above involve other values on the same stack or in the surrounding statement. I did not run an earlier revision to date them.

I ran 26 programs, including the small follow-up reductions. Each execution used `PYTHONHASHSEED=0` and a ten-second timeout. I used `.venv/bin/python -P -s` for CPython, `.venv/bin/python pipeline/l2/run.py` for L2, and `.venv/bin/python val/wbuild.py t` followed by the emitted binary. All 78 final executions exited 0 with empty stderr. Each row represents one source case, including one case per multiline reduction. The counts include reductions and overlapping contexts. Random selection used seeds 932615 and 8823. `totals.py` checks the saved byte streams, statuses and diffs.

| Programs and areas | Cases | Compiled differences | L2 differences | Both agree with CPython |
| --- | ---: | ---: | ---: | ---: |
| `middle` · conditional, boolean, walrus, read, method, display and star call | 113 | 0 | 0 | 113 |
| `mixed` · membership, identity, rich comparisons, aliases, names and constants | 198 | 0 | 0 | 198 |
| `nested` · inner chains in operands | 208 | 0 | 0 | 208 |
| `live` · rebinding a live operand | 140 | 0 | 0 | 140 |
| `methods` · receiver and method lifetimes | 112 | 0 | 0 | 112 |
| `answers` · rich results, truth exceptions and operand aliases | 221 | 0 | 0 | 221 |
| `around` · functions, arguments, displays, binary operations, slices and stores | 175 | 0 | 0 | 175 |
| `packing` · positional and keyword unpacking | 180 | 0 | 0 | 180 |
| `formats` · f-strings and displays | 160 | 0 | 0 | 160 |
| `weak` · weakref callbacks interleaved with finalisers | 135 | 0 | 0 | 135 |
| `structures` · return, raise from, assert messages, defaults, decorators, class, lambda, match, with and for | 105 | 3 | 9 | 96 |
| `control` · while with break, continue and else, try clauses, comprehensions | 119 | 0 | 32 | 87 |
| `comps` · comprehension conditions, elements, nested loops, generator expressions | 114 | 0 | 39 | 75 |
| `resume` · yield, yield from, send, throw and close | 117 | 0 | 6 | 111 |
| `closing` · suspension during cleanup and cancelled returns | 119 | 13 | 24 | 95 |
| `unwind` · return through nested handlers, loops and context managers | 113 | 40 | 60 | 53 |
| `subjects` · match subjects and guards, including inside for | 127 | 25 | 25 | 102 |
| `held` · decorators, defaults, assignment and subscript targets | 197 | 33 | 65 | 132 |
| `numeric` · annotated int and float functions | 288 | 0 | 0 | 288 |
| `ordinary1`, `ordinary2` · no chain, 250 rows raising ValueError | 360 | 0 | 0 | 360 |
| `finalizers`, `finalizers2` · no chain, one raising finaliser per row, recorded via unraisablehook | 336 | 0 | 0 | 336 |
| `reduced`, `cleanup`, `stack` · standalone reductions | 7 | 3 | 7 | 0 |
| **Total** | **3,644** | **117** | **267** | **3,377** |

Every compiled difference occurred on a row where L2 differed too. In 64 of those 117 rows the three outputs were all distinct. In 150 rows only L2 differed from CPython. No case needed a later execution of the same expression to show a difference. I did not test warmed-up sites, cyclic collection or interpreter shutdown.

For numeric conditions I checked `numeric-t.cpp:7080–7095,23964–23979`. Both legs call `order_here`, with the machine comparisons for two small integers or two float words in `runtime/include/bella/runtime.hpp:1737–1744` under the program's `-O1` (`pipeline/build.py:219`). These rows reached the guarded comparisons in ordinary emitted bodies. I did not obtain a separate L3 typed body for the chain. `pipeline/l3/lower.py:193–202` admits only exact integers for that comparison path.
