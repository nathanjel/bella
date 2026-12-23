# A110 release order review

Worktree 4165cb0f. The reference is CPython 3.15.2. Each row starts at its ROW marker. Files with suffixes .ref, .cc and .l2 contain stdout, with .err and .status alongside.

The C paths below refer to the local CPython source at a local copy of CPython 3.15.2's source, checked against Include/patchlevel.h. In output tables each comma separates lines. The small programs are in reduced.py, truth.py, final.py and forward.py. Their stderr was empty and their status was 0 on all three legs.

## 1. A mapping capture overwrites its fast local too late

```python
class Recording(dict):
    def __del__(self):
        print(self["a"])

def capture():
    x = Recording(a=1)
    match Recording(a=2):
        case {"a": x}:
            pass

capture()
```

| Row | CPython | Compiled and L2 |
|---|---|---|
| reduced 1 | 1, 2 | 2, 1 |

In the reference disassembly the instructions after UNPACK_SEQUENCE are STORE_FAST x, POP_TOP, POP_TOP. Python/codegen.c:5961–5978,6297–6303,6325–6327,6624–6632 emits the capture rotation, pops and stores. Python/flowgraph.c:2181–2184,2212–2263 exchanges same-line pops and fast stores. Thus the old x dies before the subject. In pipeline/l1/frontend.py:1712–1722,1739–1749 the subject drop always precedes the single capture store. Even the plan in pipeline/l1/captures.py:178–193 computes the order among stores only. See reduced-c.cpp:629–635. In pat.py 103,105–107 the weak callback for the old x moves with it.

## 2. A mapping keeps discarded results of get together

```python
class Recording(dict):
    def __del__(self):
        print(self["a"])

class Returning(dict):
    def get(self, key, default):
        return Recording(a=key)

match Returning(a=1,b=2):
    case {"a": _, "b": _}:
        pass
```

| Row | CPython | Compiled and L2 |
|---|---|---|
| reduced 2 | a, b | b, a |
| reduced 4, earlier case with a capture | a, old, b | old, a, b |

Python/codegen.c:6287–6303 and Python/bytecodes.c:2057–2064 unpack MATCH_KEYS results. Each wildcard can release its own item (Python/codegen.c:5964–5966). In pipeline/l1/frontend.py:1855–1863 the values tuple from runtime/prelude/match.py:51–68 survives the subpatterns. Lines 1726–1734 clear it before the last subject, or after the stores for an earlier case. Dropping that tuple releases its items backwards (runtime/src/core.cpp:377). In pat.py 109–114 this also moves the first finaliser and callback past the second comparison. These are objects created by a mapping's get, with no sequence or class pattern.

## 3. A failed mapping alternative retains its value into the next comparison

```python
class Comparing:
    def __del__(self):
        print("del")
    def __eq__(self, value):
        print("eq")
        return False

class Providing(dict):
    def get(self,key,default):
        return Comparing()

match Providing(a=0):
    case {"a": 0} | {"a": 1}:
        pass
```

| Row | CPython | Compiled and L2 |
|---|---|---|
| reduced 3 | eq, del, eq, del | eq, eq, del, del |

Python/codegen.c:6352–6363,6421–6427 gives each alternative its own failure cleanup, after unpacking at 6297. In pipeline/l1/frontend.py:1787–1794 only the success flag separates the alternatives. Both sets of mapping temporaries (1855–1863) survive until the whole case succeeds or fails (1728–1735). In reduced-c.cpp:293–346 the second lookup runs before the first result is cleared at 388. One key per alternative suffices. In more1.py 182 even the key returned by a property lives across the next lookup. CPython drops that key and runs its callback before the next get. See also pat.py 115–120 and 139–144.

## 4. Failing slice read or operation reverses the two bounds

```python
class Bound:
    def __init__(self, value):
        self.value = value
    def __del__(self):
        print(self.value)

class Raising:
    def __getitem__(self, key):
        del self, key
        raise ValueError

try:
    Raising()[Bound(1):Bound(2)] += 0
except ValueError:
    print("caught")
```

For the operation failure replace the getter body with `return 0`, use `/= 0` and catch ZeroDivisionError (reduced 6).

| Row | CPython | Compiled and L2 |
|---|---|---|
| reduced 5 and 6, each | 2, 1, caught | 1, 2, caught |

The right operand is a constant. The read can fail before reaching it, or the operation can fail after evaluating it. These paths share the mechanism behind the known failing RHS. Python/codegen.c:5597–5603,5624–5640 keeps separate start and stop under the copies for BINARY_SLICE until STORE_SLICE. Python/bytecodes.c:6505–6511 pops stop first on exception. In pipeline/l1/frontend.py:2950–2952 and pipeline/l2/lower.py:441–453 the key is one slice throughout (reduced-c.cpp:436–443). Its destructor in runtime/src/core.cpp:449–454 releases start before stop. The read with its arguments still in the traceback agrees, since the slice then outlives the stack copies. See store2.py 354–356,360–362 and store3.py 450–452,456–458.

### The bounds also die in reverse order on close

```python
class Bound:
    def __init__(self,n):
        self.n=n
    def __del__(self):
        print(self.n)

class Reading:
    def __getitem__(self,k):
        return 0

def updating():
    Reading()[Bound(1):Bound(2)] += (yield)

g=updating()
next(g)
g.close()
print("closed")
```

| Row | CPython | Compiled and L2 |
|---|---|---|
| final 1 | 2, 1, closed | 1, 2, closed |

In advanced.py 26–28 and 30, the compiled program reverses both finaliser and callback pairs on close, throw, abandonment and eventual release of a saved traceback. The normal send through the operation agrees (29). CPython Objects/genobject.c:500–510,167–174 and Python/frame.c:93–103,116–126 clear the suspended stack top down, stop before start. Bella also walks backwards (pipeline/backend/cpp.py:929–937, runtime/src/generator.cpp:22–35, runtime/src/core.cpp:1734–1749). But advanced-c.cpp:6559–6564 shows a single slice survives at suspension. There is no separate stop slot left to clear first.

## 5. A final literal pattern keeps its subject through the truth test

```python
class Answer:
    def __del__(self):
        print("answer")

class Comparing:
    def __eq__(self, value):
        return Answer()
    def __del__(self):
        print("subject")

match Comparing():
    case 1:
        print("body")
```

| Row | CPython | Compiled and L2 |
|---|---|---|
| truth 1 | subject, answer, body | answer, subject, body |

Python/codegen.c:6551–6554 consumes the subject in the comparison. Even with the truth test combined, Python/bytecodes.c:3237–3243 decrements the operands before testing and releasing the result. In pipeline/l1/frontend.py:1716–1722,1735–1737,1777–1779 MatchValue uses a load of the saved subject. Its slot survives until the true arm or failure cleanup (truth-c.cpp:98–108,123). In more0.py 1,3,6 the subject's weak callback also moves past the comparison result’s truth test and death, even when the truth test raises.

## 6. Throwing into yield from delays the delegate's death until the outer resume ends

```python
class Watching:
    def __iter__(self):
        return self
    def __next__(self):
        return 0
    def __del__(self):
        print("iterator")

def catching():
    try:
        yield from Watching()
    except ValueError:
        print("caught")
        yield 1

g=catching()
next(g)
g.throw(ValueError)
g.close()
```

| Row | CPython and L2 | Compiled |
|---|---|---|
| forward 6 and 7 | iterator, caught | caught, iterator |
| forward 8, throw(GeneratorExit) | iterator, finally | finally, iterator |
| forward 9, weak callback on an inner generator | gone, caught | caught, gone |
| final 48, ordered pairs between pause and raised | del it, weak it, del a, weak a | del a, weak a, del it, weak it |

In forward.py 1 an explicit list iterator with no throw method also gives `del, caught` on CPython and L2, `caught, del` compiled. In final.py 47–54 the delegate survives the release of the suspended statement's values, even two context managers' exits in 50. Rows 4,7,8,10 also show this when the iterator defines a throwing throw method, with or without deleting its parameters.

Objects/genobject.c:651–668,697–711,719–725 releases the lookup's extra iterator reference and any bound method before re-entering the generator. Python/bytecodes.c:1960–1977,6505–6511 then unwinds the stack from the top, delegate first. In runtime/src/generator.cpp:217–232,242–264 the owning C++ locals yf and sometimes meth survive the call to throw_current. Clearing g->delegate in gen_raise_pending (408–422) therefore leaves a live reference throughout the outer resume.

## 7. A list or tuple survives the end of yield from

```python
class Recording:
    def __del__(self):
        print("del")

def finishing():
    yield from [Recording()]
    print("after")

for item in finishing():
    del item
```

| Row | CPython and L2 | Compiled |
|---|---|---|
| forward 2, list, and 4, tuple | del, after | after, del |
| forward 3, close inside try/finally | del, finally | finally, del |
| forward 5, throw caught and another yield | del, caught, back | caught, back, del |
| forward 10, explicit iter on the list | del, after | del, after |

Normal exhaustion suffices, independently of finding 6. Python/ceval.c:1131–1138 leaves the iterable and an index on the stack. Python/codegen.c:499–513 and Python/bytecodes.c:428–434 release the receiver at END_SEND. Bella holds both an iterator and the original container in runtime/src/generator.cpp:424–429. The exhaustion path at 451–456 clears delegate alone, as does pending exception handling at 408–414. The reference in delegate_shown lasts to frame cleanup at 35–39 here. See forward-c.cpp:676–695 for the step followed by the print.

## Evaluator only, known retained traceback case

In final.py 2 the reference and compiled outputs are `closed, 1, released`. L2 prints `1, closed, released`. This also accounts for the early stack releases in advanced.py rows divisible by five except 45. Row 30 additionally shows finding 4 on both Bella legs.

```python
class Recording:
    def __del__(self):
        print(1)

saved=[]
def retaining():
    try:
        raise KeyError
    except KeyError as e:
        saved.append(e)
    for i in [0,Recording()]:
        yield

g=retaining()
next(g)
g.close()
print("closed")
saved.clear()
print("released")
```

CPython Python/frame.c:116–126 and runtime/src/generator.cpp:22–35 hand the stack to the retained frame. The evaluator emits host yields and explicit cleanup on the exception edge (pipeline/l2/eval2.py:552–554,618–626,660–678). L2 releases the loop iterator before close returns.

## Agreement and limits

I ran 26 programs on CPython 3.15.2, compiled Bella at 4165cb0f and L2, with a ten-second timeout per execution, PYTHONHASHSEED=0 and BELLA_ORACLE=off. Builds went through val/wbuild.py. All 78 executions exited 0 with empty stderr. Numbered rows include reductions and controls. "Exact" counts identical stdout on all three legs before applying exclusions. The exit text after END was compared separately and matched in all eight files. Of the 212 differing rows, 40 were cycle order, 17 were sequence patterns, 19 differed only on L2 and 136 reproduced the seven findings in compiled Bella. The counts include repeated manifestations of each finding.

| Files | Rows | Exact | Other rows |
|---|---:|---:|---|
| loops0–1 | 120 | 110 | 10 cycles |
| holds0–1 | 120 | 110 | 10 cycles |
| pending0–1 | 120 | 110 | 10 cycles |
| delegate0–1 | 120 | 108 | 10 cycles and delegate0 rows 6–7 from finding 6 |
| advanced | 100 | 78 | 4 slice rows, 18 evaluator only |
| final | 70 | 56 | 1 slice, 12 delegate throws, 1 evaluator only |
| forward | 10 | 1 | 5 delegate throws and 4 list or tuple cases |
| expr | 96 | 96 | |
| default | 115 | 115 | |
| store0–3 | 496 | 484 | 12 from finding 4 |
| pat, more0–1 | 498 | 392 | 89 pattern differences, 17 excluded sequence rows |
| with0–2, extra | 360 | 360 | |
| reduced, truth | 7 | 0 | 7 reproductions |
| **Total** | **2,232** | **2,020** | |

The generator sweeps use 40 statement shapes with 12 separate sites each. They cover all three-loop combinations of for and while, nested managers, guard suspension with and without a later substantive case, chained stores, decorators, pending returns and loop transfers through finally, plain iterators, generator expressions and two levels of delegation. Each has parameters, a deleted and rebound local, a cell and a captured parameter. The actions were close before first resume, close at the target, close there after a preliminary yield, deletion, uncaught throw, caught throw returning or yielding, catching GeneratorExit and returning or yielding, exhaustion, a cycle collected explicitly, and keeping the generator alive until exit. Additional rows cover suspension in later assignment targets, held tracebacks, comprehensions, and throwing through an enclosing statement. D-04 covers the cycle differences. I excluded the sequence item releases in pat 157–174 and more1 241,243,246 as requested under D-63.

All 304 normal augmented stores and all 64 store failures matched, as did 60 of 64 read failures and 56 of 64 operation failures. The tests used all 13 operators inside and outside generators. Every target had both traceback policies. The default and header rows printed the first yield and exercised send, close, throw and deletion, including positional and keyword-only defaults, lambda defaults, bases, metaclass, other keywords and unpacking. The manager rows covered normal exit, return, break, continue, exceptions, truth tests, nested and comma-separated managers, held and unheld managers, descriptor lookup, and exceptions with retained or deleted arguments.

### Limits

I sampled combinations. I did not cross every failure mode with every operator and target, every pattern with every guard and ownership choice, or every suspension point with every exit. The separate generator-expression sweep used up to three clauses and nested list, set, dict and generator forms. Eager comprehensions were tested at the enclosing generator's suspension points and through iterators. I did not attempt unbounded nesting. The runs establish the observed orders for these cases only.

