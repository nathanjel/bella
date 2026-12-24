# Review of df9646e83d, iteration by __getitem__

Programs and captured results are under `val/a114/`. Row numbers are local to each program.

CPython line references are relative to `val/cpython-src/tree/Python-3.15.2/`. For the validator results run `PYTHONPATH=. timeout 10 .venv/bin/python -B val/a114/checker.py` from the worktree root. The transcript is `checker.out`.

## 1. One certified subscript also changes a protected occurrence

`alias.py` is the unmodified source. The defect requires altered L2. I have no evidence the current lowerer creates this sharing.

```python
class Lookup:
    data = []
    def __getitem__(self, i):
        if i:
            return self.data[i]
        try:
            return self.data[i]
        except IndexError:
            return 9

print(list(Lookup()))
```

In `checker.py:alias`, start with lifetime-checked L2 before view marking. Give the two mutually exclusive blocks the same temporary numbers by copying the first block, retaining each block's line. With separate statement objects this passes wf2 and emits one `list_end`. Now change **only** the protected `Let(GetItem)` to the identical object from the first block. The L2 still passes wf2. The selector returns a one-tail certificate, the validator accepts it, and emission writes **two** calls. See `distinct.cpp` and `shared.cpp:131–156`. The latter returns from inside the protected block before reaching its catch.

`validation/sequence_end.py:23–30,49–50,54–59` proves there exists an unprotected occurrence. It never checks every occurrence of the certified object. `pipeline/backend/sequence_end.py:14–18,45–49` finds the first arm, and `pipeline/backend/cpp.py:754–759,1584–1592` uses object identity for the whole function. The lifetimes rule at `pipeline/l2/wf.py:262–275` allows the same temporary number on disjoint paths. CPython's `Objects/listobject.c:3712–3722,696–702` raises at index 0 and `Python/bytecodes.c:6485–6495,6518–6525` transfers control to the handler. Index 1 is the unprotected miss that ends iteration (`Objects/iterobject.c:70–81`).

## 2. A store or unpack passes as the certified return

These are three separate inputs to `checker.py`. Each passes wf2.

```python
def read(self, i):
    x = self.data[i]
    print(7)
    return x
```

Replace `print(7)` with `del self` for the second input. For the third use

```python
def read(self, i):
    x, = self.data[i]
    return x
```

In each case use the real item, receiver and parameter definitions. Set `Tail.result` to the statement immediately following the two releases. The selector returns no certificate for any of the three. The checker prints `True` for all three planted certificates (respectively `Store`, `Store`, `Unpack`). The annotation says `G.Return`, but `validation/sequence_end.py:14,49–50` checks only identity and `.value`. Both other statements also have that field (`pipeline/l2/grammar.py:382–400,463–464`). A store can release an old value and an unpack can run arbitrary iteration code.

This is a false certificate of the structural condition in `docs/emitter.md:188–194`. I found no output difference from this forgery alone. The producer starts from an actual return (`pipeline/backend/sequence_end.py:18–28`). Even with the forged certificate a successful subscript falls through and a miss would already skip these statements in CPython (`Objects/listobject.c:696–702`, `Python/bytecodes.c:6492–6504`).

## 3. A finaliser already sees the sequence iterator as exhausted

A reduced example from `change.py` row 15 and `short.py` row 1 reads only the length of the reduction tuple.

```python
class Ticket:
    def __del__(self):
        print(len(cursor.__reduce__()))

class Queue:
    data = []
    def __getitem__(self, i):
        local = Ticket()
        return self.data[i]

cursor = iter(Queue())
print(next(cursor, None))
```

This changes values a loop can read. In `end.py` row 1 the local has a reference to the queue. Its finaliser adds 42 to the empty list and calls `next(cursor, "closed")`. CPython prints `again 42`. Bella with the entry enabled prints `again closed`. Both print `end None` and `after None` for the two outer calls. In row 5 the finaliser is on an explicitly raised subclass of IndexError. It gets `signal 7` on CPython and `signal None` compiled.

CPython `Objects/iterobject.c:70–81` clears the exception before clearing the sequence pointer and dropping its reference. The traceback can then release the method's locals (`Python/errors.c:59–66,549–559`, `Objects/exceptions.c:124–146`, `Objects/frameobject.c:1940–1951`). The index is still 0, and a reduction includes the sequence and index (`Objects/iterobject.c:109–122`). In Bella `runtime/src/ops.cpp:2339–2342,2410–2423`, both returns evaluate `finish()` first. It clears the sequence and decrements its count while either the output or the caught error still owns the traceback. The local held by that traceback runs its finaliser after the iterator has closed (`runtime/src/core.cpp:1753–1769,1787–1796`, `runtime/src/ops.cpp:2552–2566`). See `end-on.cpp:733–761` for the actual selected call. There is no reference cycle here.

In `change.py` rows 14–15 the local reads the iterator's length hint and reduction respectively. CPython prints `14 (None, 0) [4]` and `15 (None, 2) [3]`. Bella with the entry enabled prints `14 (None, 0) [0]` and `15 (None, 2) [2]`. The numbers in brackets are the finaliser's observations. The reads after the outer step agree.

## 4. Deleting the metaclass's method makes an existing iterator call __class_getitem__

`extra.py` row 10 and `short.py` row 3 use a class as the sequence.

```python
class Books(type):
    def __getitem__(cls, i):
        return cls.data[i]

class Library(metaclass=Books):
    data = [1]
    def __class_getitem__(cls, i):
        return 2

p = iter(Library)
print(next(p))
del Books.__getitem__
try:
    print(next(p))
except TypeError:
    print("TypeError")
```

CPython gives `1` then `TypeError`. The enabled build gives `1` then `2`. The index logged by the replacement in `extra.py` is 1.

CPython `Objects/iterobject.c:70` uses `PySequence_GetItem`. Its check of the current type's sequence slot in `Objects/abstract.c:1847–1867` gives TypeError once the slot is gone. While present, the slot used `__getitem__` (`Objects/typeobject.c:10748–10757`). Bella `runtime/src/ops.cpp:2410–2416,2103–2112` uses the ordinary subscript lookup for the iterator too. The fresh lookup correctly finds no method. The subsequent class subscription fallback still runs. This is observable even when the new method would never end iteration, so the test uses two individual steps.

## 5. A length hint changes when __len__ steps the iterator to its end

`short.py` row 2 reduces `hints.py` row 5.

```python
class Sheet:
    data = []
    def __getitem__(self, i):
        return self.data[i]
    def __len__(self):
        next(it, None)
        return 10

it = iter(Sheet())
print(it.__length_hint__())
```

CPython prints `10`. The enabled build prints `0`. In CPython `Objects/iterobject.c:86–105`, the test for an attached sequence is before the length call. After the call it subtracts the current index, still 0, from 10. Bella `runtime/src/ops.cpp:2530–2548` tests the sequence a second time after the call. The inner step closed the iterator, so the second test selects zero. This also happens without any finaliser. The next hint is zero on both sides.

### Three-way results for 3–5

All four reductions in `short.py` completed with status 0 and empty stderr on all three runs. The unnumbered first line is from the local finaliser. The number in the second column of row 1 is the outer result.

| Observation | CPython 3.15.2 | Bella on | Bella off |
|---|---|---|---|
| 1, reduction length then outer result | `3`, `None` | `2`, `None` | `2`, `None` |
| 2, length hint | `10` | `0` | `0` |
| 3, two steps | `1`, `TypeError` | `1`, `2` | `1`, `2` |
| 4, finalisers then outer result | `error`, `object`, `None` | `object`, `error`, `None` | `object`, `error`, `None` |

Row 4 isolates the existing catch in finding 3. Deleting the parameter leaves the iterator as the final owner of the sequence when the error reaches it.

```python
class Last(IndexError):
    def __del__(self):
        print("error")

class Log:
    def __getitem__(self, i):
        del self
        raise Last()
    def __del__(self):
        print("object")

print(next(iter(Log()), None))
```

The two compiled runs of `end.py` agree. In `more.py` row 18 the same two finalisers also read the reduction length. CPython gives `[('exception', 3), ('object', 2)]` and both builds give `[('object', 2), ('exception', 2)]`. In rows 20 and 21 both `operator.length_hint` and the direct method give `(10, 0)` on CPython and `(0, 0)` on both builds, for the first and subsequent hints. These three differences in behaviour are present with the switch off.

## Verification of the shared statement in finding 1

I compiled the example both as written and after applying the L2 change from `checker.py`. All six runs had empty stderr and status 0.

| Input | CPython | Bella on | Bella off |
|---|---|---|---|
| `alias.py`, ordinary lowering | `[9]` | `[9]` | `[9]` |
| `planted.py`, same Python source, shared L2 statement in the builds | `[9]` | `[]` | `[9]` |

`plant.py` and `check_off.py` apply the change only to `planted.py`, before the compiler's lifetime check at `pipeline/build.py:283–292`. See `plant-on.log` and `plant-off.log`. At index 0 the enabled build returns at `planted-on.cpp:148–151` inside the try, ahead of the handler at lines 156–166. The disabled build uses ordinary subscripts at `planted-off.cpp:127,140`. This is the only difference between the two switch settings in this run. It requires the changed L2.

## Runtime and certificate checks that agreed

**Method selection.** I found no case where the second entry was taken for a different function. Each step creates its own output (`runtime/src/ops.cpp:2410–2418`). The special lookup reads the type again, holds the function across replacement and consults that function's code only in the unbound compiled-function arm (`runtime/src/types.cpp:630–652`). A descriptor's result goes to ordinary invocation. Compare CPython `Objects/typeobject.c:3038–3069,3156–3171,10748–10757`. Finding 4 occurs after lookup fails. It never uses a stale second entry. Direct subscription passes no output (`runtime/src/ops.cpp:2115`). A nested step that ends while the outer step still returns a value gave `(7, 'again') ['nested', 2]` in all three runs of `more.py` row 16.

**List and frame.** In `runtime/include/bella/runtime.hpp:1694–1718` the bounds check and read for an immediate integer on an exact list have no intervening call to program code. Other keys use the ordinary conversion path. The temporary and conversion tests in `change.py` rows 1–13 agreed, including two sequences sharing a list. A miss takes the same context from the handled exception without pushing a handler (`runtime/src/core.cpp:1480–1522,1569–1589`). The current line is still the subscript's. The marked guard misses its normal return mark, or the emitter calls `failing()` on the guards present (`end-on.cpp:753–760,1049–1056`, `extra-on.cpp:3095–3101`). Both exits return the recursion count, restore the caller, record the frame and give its locals to the retained frame object (`runtime/include/bella/runtime.hpp:1025–1029,1094–1103,1132–1139,1154–1162`, `runtime/src/core.cpp:1682–1696,1726–1740,1779–1796`). Compare CPython `Python/bytecodes.c:6473–6503,6549–6556`. I found no missing frame record by reading. The swallowed error's own traceback is inaccessible here. Saved earlier tracebacks, the visible direct calls, outer handlers, exceptional finally, subsequent exception context and RecursionError agreed. Finding 3 concerns the time the iterator releases the completed error.

**A return inside a match case is eligible.** CPython copies the subject for earlier cases and pops it on success before entering the body. The last tested pattern consumes the subject. A trailing wildcard is handled separately (`Python/codegen.c:6596–6609,6625–6667`). Bella lowers this to ordinary branches. It deletes the earlier case's saved subject or clears the last one's slot, and keeps any capture in the program's local (`pipeline/l1/frontend.py:1680–1739`). See `extra-on.cpp:3087–3101,3214–3229,3713–3736`. The remaining synthetic slots get exceptional cleanup. In `extra.py` rows 1–9 an uncaptured temporary died before the case body. In row 6 the captured value died after the body marker and before the older local. In `more.py` row 19 the subject died before the end marker and the two real locals survived until the saved traceback was released. All three runs agreed.

**Remaining records.** Run `PYTHONPATH=. timeout 10 .venv/bin/python -B val/a114/regions.py` for `regions.out`. Of 22 additional checks on lifetime-checked L2, seven were accepted and fifteen rejected. The accepted records cover six ordinary case paths and one separate unprotected return in a function with a protected return. The certificate is per occurrence, so another path can return independently. Adding the distinct protected item was rejected in either order. The other rejections cover a different item, protected cases, a case containing a try, following calls, a generator, a keyword-only key and a key held in a cell. I found no additional inconsistent record accepted.

## Comparison totals and limits

I ran each program with `PYTHONHASHSEED=0` and a ten-second timeout. `compare.sh` records stdout, stderr and status separately, with CPython 3.15.2 invoked using `-P -s`. `results.py` compares the builds directly and lists the emitted entries and calls in `results.out`. Only `typed.py` used the type checker for the program. It passed strict mypy. The regex driver has no selected method in its own module. The enabled library unit `build/compiled/lowered/bella_mod_re_0_1parser-fdee6df4848ec5fd.cpp:1660–1694` has the second entry and list call in `SubPattern.__getitem__`.

| Ordinary source rows | Completed | Agreed with CPython | Differing rows in both builds |
|---|---:|---:|---|
| `methods.py`, `dispatch.py` | 60 | 60 | |
| `consumers.py`, `copyit.py` | 44 | 44 | |
| `change.py` | 16 | 14 | 14, 15 |
| `end.py` | 7 | 5 | 1, 5 |
| `errors.py`, `extract.py` | 20 | 20 | |
| `hints.py` | 12 | 11 | 5 |
| `regex.py` | 20 | 20 | |
| `suspended.py` | 1 | 1 | |
| `extra.py` through row 11 | 11 | 10 | 10 |
| `more.py` resumes at row 13 | 15 | 12 | 18, 20, 21 |
| `typed.py`, ordinary `alias.py` | 5 | 5 | |
| **Total** | **211** | **202** | **9** |

The four repeated reductions in `short.py` and the changed L2 in `planted.py` are counted separately above. Both builds agreed byte for byte on every ordinary input, including stderr and exit status. All completed programs exited 0 with empty stderr apart from the following named stops. Both builds stopped with status 70 on changing the bases in `extra.py` row 12, the coroutine in `suspended.py` row 2 and the async generator run separately in `future.py` row 3. Those three rows have no completed comparison. The generator in row 1 returned a generator object on all sides. I did not force a native stack segment change or directly observe the traceback of an error consumed by the iterator.
