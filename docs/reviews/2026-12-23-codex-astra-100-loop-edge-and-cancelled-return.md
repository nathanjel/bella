# A100 — Finalisation across exception boundaries

**The two orders under review both fail when a suspended generator closes without an active handler.** Findings 7 and 8 show the common cause. The runtime clears the frame directly and skips the generated cleanup. This reverses an outer iterator and a cancelled return, or an iterator and values held by the body. The differences also occur on abandonment. L2 agrees with CPython in those cases.

Findings 1–6 are additional order differences shared by the compiler and evaluator. They reproduce without needing the combination of loop unwinding and a pending return. This review compares the current tree with CPython 3.15.2 and does not establish when the differences first appeared.

Of the 160 compiled rows with ordering differences, 54 involve direct generator close and 106 also differ in L2. The six remaining stdout differences involve a diagnostic marker only.

Runs use the pinned interpreter, seed 0, and a ten-second limit per execution. Each numbered row has its own source site. H marks entry to a handler. A minus sign marks finalisation.

## 1. A failing augmented subscript store releases the result before the key and container

The loop exposed this in `stores.py` rows 15–21, including the handler inside the body in row 21. It reduces to `aug.py` without the iterator. Keeping the three arguments alive in the traceback instead hides the difference (rows 22–28).

```python
class Recording:
    def __init__(self, name):
        self.name = name
    def __del__(self):
        print(self.name)
    def __getitem__(self, key):
        return 0
    def __radd__(self, left):
        return self
    def __setitem__(self, key, value):
        del self, key, value
        raise ValueError

try:
    Recording("box")[Recording("key")] += Recording("value")
except ValueError:
    print("handler")
```

CPython prints

```text
key
box
value
handler
```

Compiled Bella and L2 print

```text
value
key
box
handler
```

All three exit 0 with empty stderr. In the pinned CPython tree, `Python/codegen.c:5643–5645` swaps the result underneath both operands. `Python/generated_cases.c.h:12042–12064` closes subscript, container and value before testing the store error. In Bella, `pipeline/l2/lower.py:436–444` creates the result last. The store-specific order in `pipeline/l2/lifetimes.py:78–86` works on success. A raise skips those releases. The generic unwind in `pipeline/l2/eval2.py:662–665` clears the newest temporary first, which is the result. The emitter declares temporary slots in ascending order (`pipeline/backend/cpp.py:1088–1099`), so C++ unwinds the result slot first. The emitted code in `aug-run.cpp` shows this at lines 85–100.

## 2. A mapping pattern keeps the selected item past the rest of the dictionary

In `patterns.py` rows 113–126, the final pattern before a raising guard selects the first of two values. Even a wildcard for that value suffices. The reduced program is `wild.py`. The original class subpattern is in `mapping.py`.

```python
class Recording:
    def __init__(self, name):
        self.name = name
    def __del__(self):
        print(self.name)

try:
    match {"x": Recording("x"), "y": Recording("y")}:
        case {"x": _} if 1/0:
            pass
except ZeroDivisionError:
    print("handler")
```

CPython prints

```text
x
y
handler
```

Compiled Bella and L2 print

```text
y
x
handler
```

All three exit 0 with empty stderr. Discarding the same dictionary alone prints x then y under CPython and L2 (`controlmap.py`). CPython's `Python/codegen.c:6287–6303,6325–6328` unpacks and consumes the matched values before popping the keys and subject. Bella's `pipeline/l1/frontend.py:1838–1852` keeps the result of `match_keys` in a temporary. Lines 1714–1723 and 1748–1757 clear the last subject before clearing the case temporaries. The extra reference to x survives the dictionary. This involves a mapping, with no sequence pattern. The emitted code in `reduced-run.cpp` shows this at lines 188–197.

## 3. The last class pattern keeps its subject during a raising comparison

Reduced from `attributes.py` row 1 to `classmatch.py`.

```python
class Recording:
    def __init__(self, name):
        self.name = name
    def __del__(self):
        print(self.name)
    @property
    def item(self):
        return Recording("item")
    def __eq__(self, other):
        del self
        raise ValueError

try:
    match Recording("subject"):
        case Recording(item=1):
            pass
except ValueError:
    print("handler")
```

CPython prints

```text
subject
item
handler
```

Compiled Bella and L2 print

```text
item
subject
handler
```

All three exit 0 with empty stderr. `Python/generated_cases.c.h:10318–10340,10361–10368` consumes the subject inside MATCH_CLASS. Only then does `Python/codegen.c:6171–6195` unpack the attributes and try the subpatterns. In `pipeline/l1/frontend.py:1788–1795` the comparison is part of the test before the success path at 1714–1723. Subject release there is too late. Unwinding instead clears the newer attribute tuple first (`pipeline/l2/eval2.py:667–675,830–845`). When a later non-default case needs the subject, both keep it through the comparison (row 2). The emitted code in `reduced-run.cpp` shows this at lines 271–293 and 314–317.

## 4. A class pattern releases fresh attributes in reverse order

The subject dies at the right point in this example. The two attributes reverse even with no comparison, before a raising guard. See `twoattrs.py` and `attributes.py` rows 19–30.

```python
class Recording:
    def __init__(self, name):
        self.name = name
    def __del__(self):
        print(self.name)
    @property
    def a(self):
        return Recording("a")
    @property
    def b(self):
        return Recording("b")

try:
    match Recording("subject"):
        case Recording(a=_, b=_) if 1/0:
            pass
except ZeroDivisionError:
    print("handler")
```

CPython prints

```text
subject
a
b
handler
```

Compiled Bella and L2 print

```text
subject
b
a
handler
```

All three exit 0 with empty stderr. `Python/codegen.c:6178–6195` consumes the class attributes individually and pops each wildcard in order. `pipeline/l1/frontend.py:1788–1795` skips wildcard subpatterns while holding all the attributes together. Lines 1714–1723 clear that temporary as a whole. This is a class pattern with two property results, distinct from D-63's sequence patterns. The emitted code in `reduced-run.cpp` shows this at lines 362–372.

## 5. On normal exit the discarded answer from `__exit__` dies before the manager

This is the exception-free path in `answers.py` rows 5–8, 29–32, 53–56 and 77–80. It also happens when a return is on its way out. Reduced to `answer.py`.

```python
class Recording:
    def __init__(self, name):
        self.name = name
    def __del__(self):
        print(self.name)
    def __enter__(self):
        pass
    def __exit__(self, typ, val, tb):
        return Recording("answer")

with Recording("manager"):
    pass
```

CPython prints

```text
manager
answer
```

Compiled Bella and L2 print

```text
answer
manager
```

All three exit 0 with empty stderr. `Python/codegen.c:483–489,5382–5387` emits CALL followed by POP_TOP. CALL consumes the last reference to the manager before POP_TOP discards the result. In `pipeline/l1/frontend.py:1948–1952,1967–1972` the saved bound exit method survives the discarded call result until an enclosing finally clears it. The exceptional path instead tests the answer with the exit method still held on both sides. The emitted code in `reduced-run.cpp` shows this at lines 575–577 and 589–592.

## 6. A dictionary comprehension releases the value first when hashing its key fails

In `partial.py` rows 21–30 this happens before the iterator closes and the partially built dictionary dies. The one-element comprehension `mapadd.py` suffices. This uses MAP_ADD in a comprehension, with no display or duplicate.

```python
class Recording:
    def __init__(self, name):
        self.name = name
    def __del__(self):
        print(self.name)
    def __hash__(self):
        del self
        raise ValueError

try:
    {Recording("key"): Recording("value") for x in [0]}
except ValueError:
    print("handler")
```

CPython prints

```text
key
value
handler
```

Compiled Bella and L2 print

```text
value
key
handler
```

All three exit 0 with empty stderr. `Python/codegen.c:4666` emits MAP_ADD. `Python/generated_cases.c.h:10278–10294` transfers both references into `_PyDict_SetItem_Take2`. On hash failure `Objects/dictobject.c:2749–2756,2763–2769` decrefs key then value. Bella creates the key before the value (`pipeline/l1/frontend.py:2266–2268`, `pipeline/l2/lower.py:650–651`). L2's operation calls an ordinary store (`pipeline/l2/eval2.py:547–548`, `pipeline/l1/eval1.py:1980–1982`), leaving both temporaries to unwind newest first (`pipeline/l2/eval2.py:662–665`). The emitter uses an ordinary store too (`pipeline/backend/cpp.py:1983–1984`), so the C++ locals unwind in reverse declaration order. The emitted code in `mapadd-run.cpp` shows this at lines 199 and 213–221.

## 7. Compiled generator close releases the outer iterator before the cancelled return

In `cancel0.py` rows 3–4, 15–16, 19–20, 31–32, 35–36 and 47–48, explicit close and abandonment diverge. For example, CPython and L2 print `3 gen0-0-close pause -T -k -R -i out`. Compiled Bella prints `3 gen0-0-close pause -T -k -i -R out`. The same reversal moves the weak-reference callback in `ignored.py` rows 5, 17, 29, 41, 53 and 65. For example, CPython and L2 print `5 del0-4 pause -R wR -i out` and compiled Bella prints `5 del0-4 pause -i -R wR out`. The two values created inside `finally` still die first. Sending or throwing into the same shape agrees.

CPython's `Python/codegen.c:552–558,572–584,2290` keeps the return on top while emitting the finally, before popping the loop iterator. On the direct close path `Objects/genobject.c:499–510,167–173` clears the suspended frame. `Python/frame.c:93–102,126` walks down from its stack pointer, reaching the return before the iterator.

In Bella, `pipeline/backend/cpp.py:784–788` allocates the return slot before the iterator slot. In `cancel0-run.cpp:4082–4086,4115,4133–4137`, ret is slot 2, the outer iterator is slot 6, and the active handler is 0. The emitted exception path would use the order in `pipeline/backend/cpp.py:833–835,872–882`. But `runtime/src/generator.cpp:379–383` takes the direct close path for a non-delegating generator with handler 0. It bypasses that code and line 35 clears the slots in reverse allocation order. Abandonment calls the same close at lines 522–531.

This reduces to `closing.py`. The two relevant slots are 1 and 5 in `closing-run.cpp:165–174,189,207–211`. Line 269 would clear ret on an escaping exception. There is no inner loop or handler.

```python
class Recording:
    def __init__(self, name):
        self.name = name
    def __del__(self):
        print(self.name)

def returning():
    for item in [0, Recording("iterator")]:
        try:
            return Recording("return")
        finally:
            yield

stream = returning()
next(stream)
stream.close()
```

CPython and L2 print

```text
return
iterator
```

Compiled Bella prints

```text
iterator
return
```

All three exit 0 with empty stderr. The 48 rows in `cancel1.py`, with a surrounding handler in the generator, agree on both Bella paths.

## 8. Compiled generator close releases the iterator before a suspended match subject, assignment value or decorator

The same direct close path also bypasses the other change under review. There is no return in `escape.py` row 3. CPython and L2 print `3 escape0-0-close pause -T wT -S wS -i out`. Compiled Bella prints `3 escape0-0-close pause -T wT -i -S wS out`. Both the subject's finaliser and its weak-reference callback move past the iterator.

In the first 64 rows of `escape.py`, all 32 closes and abandonments differ. They cover a match guard, the second key in a chained assignment, and the second decorator expression for a function or class. All 32 sends and throws agree. Rows 11–12, 27–28, 43–44 and 59–60 show both findings 7 and 8 at once. Four further rows (75–76 and 91–92) differ only on finding 7. These 36 differing rows are counted once each.

`Python/codegen.c:2149–2157,6603–6615,6636–6645` keeps the iterator beneath the subject needed for the later case. The direct close in `Objects/genobject.c:499–510,167–173` drops from the top of that stack (`Python/frame.c:93–102,126`). Bella's generator allocates synthetic locals before expression temporaries (`pipeline/backend/cpp.py:784–788,1093–1097`). In `escape-run.cpp:7908–7913,7954,7967` the subject has slot 1 and the iterator slot 6. The emitter explicitly clears the subject first at lines 8074–8075 (`pipeline/backend/cpp.py:1527–1531,833–835`). With no handler, `runtime/src/generator.cpp:379–383,35` goes straight to clearing slots in descending order instead.

The reduction in `hidden.py` needs the second non-default case so the subject is still alive at the yield. The relevant slots and skipped releases are in `hidden-run.cpp:166–171,207,220,311–312`.

```python
class Recording:
    def __init__(self, name):
        self.name = name
    def __del__(self):
        print(self.name)

def matching():
    for item in [0, Recording("iterator")]:
        match Recording("subject"):
            case _ if (yield):
                pass
            case 1:
                pass

stream = matching()
next(stream)
stream.close()
```

CPython and L2 print

```text
subject
iterator
```

Compiled Bella prints

```text
iterator
subject
```

All three exit 0 with empty stderr.

## Agreement and coverage

I compared stdout, stderr and status with `PYTHONHASHSEED=0`, using `.venv/bin/python -P -s` as the reference and `.venv/bin/python pipeline/l2/run.py` for L2. The rows use a deterministic product of cases, without random sampling. A split input has the same header and numbered rows as the original. Lowercase suffixes a and b identify successive halves where needed to fit the timeout. A w prefix marks a weak-reference callback. Findings 2–5 run consecutively in the single compiled program `reduced.py`. The counts exclude reductions, split copies and inputs that did not execute. I built untyped programs with `BELLA_ORACLE=off .venv/bin/python val/wbuild.py run` followed by the source path, then ran the binary with the same seed.

| Files | Area | Rows | Compiled agreed | Compiled differed | L2 agreed | L2 differed |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| triple | Three nested for loops, while and three managers | 108 | 108 | 0 | — | — |
| three, mixed | Three iterators, while, loop else, handlers, finally, jumps, managers, nested statements | 204 | 204 | 0 | 204 | 0 |
| returns, cancel0, cancel1, ignored, again | Returns through finally, handlers inside and outside, generators resumed again, throwing finalisers | 356 | 338 | 18 | 356 | 0 |
| iterator0, iterator1 | List, iterator, generator, generator expression, zip, enumerate, shared references and raising next or finaliser | 192 | 192 | 0 | 192 | 0 |
| stores | Chained and augmented assignments, unpacking, deletion, with targets | 98 | 91 | 7 | 91 | 7 |
| decorators, imports | Def and class decorator evaluation and application, failed imports | 94 | 94 | 0 | 94 | 0 |
| patterns | Class, mapping and star patterns, attribute failures and guards | 140 | 126 | 14 | 126 | 14 |
| attributes | Class subpatterns and fresh properties | 72 | 15 | 57 | 15 | 57 |
| answers | Single and multiple managers, exit answers, raising truth tests | 96 | 80 | 16 | 80 | 16 |
| paused0, paused1 | Suspended expressions and pending returns, send, throw, close and abandonment | 128 | 126 | 2 | 126 | 2 |
| partial | List, set and dict comprehensions, nested and interrupted iteration | 100 | 90 | 10 | 90 | 10 |
| normal0, normal1 | Exception-free control rows | 288 | 288 | 0 | 288 | 0 |
| normal2 | Exceptions handled inside the loop | 144 | 144 | 0 | 144 | 0 |
| escape | Suspensions without an enclosing handler, including return cancellation | 96 | 60 | 36 | 96 | 0 |
| **Total** | | **2,116** | **1,956** | **160** | **1,902** | **106** |

Compiled Bella ran 2,116 rows and L2 ran 2,008. All completed batches exited 0. Six stdout rows in `attributes.py` (37, 39, 41, 44, 46, 48) moved only a diagnostic marker relative to the deaths. They count as agreement on the requested order. The stderr diffs for `cancel0` and `cancel1` concern addresses and traceback rendering for ignored close failures. All other completed batches had empty stderr.

## Limits

I did not test every cross-product of scope, nesting and resumption. A yield in a comprehension body is unavailable in this syntax. I tested suspension around comprehensions and in the outer iterable.

The most deeply nested `triple.py` input and the intermediate `depth.py` variant hit the host's static block limit in the evaluator, even in smaller files. The 108 rows in `three.py` retain the three iterators and use one manager. `mixed.py` covers the combinations with while and handlers. D-10 excludes a literal return inside an outer finally. I tested an outer finally falling through and a surrounding handler returning another object. A raising finaliser alone goes to the unraisable hook. The rows distinguish that case from a separate failure that actually cancels the return.

The original `paused0.py` and `paused1.py` batches did not build. In rows 21–28 the only yield in a generator was in a class base or a function default. The emitted C++ assigned a throw expression to a Ref. I used `paused0retry.py` and `paused1retry.py` for the compiled comparisons, adding an unreachable yield to those eight functions per file. CPython and L2 each reproduced their original output on the retries. The counts include each row once.
