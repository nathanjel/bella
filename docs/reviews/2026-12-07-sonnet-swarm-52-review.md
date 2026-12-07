# Bella review S52 (phase 2's first steps, `a5b1f65..55e12aa`): a swarm of Sonnet reviewers

- **Date:** 2026-12-07
- **Reviewer:** seven `claude-sonnet-5-5` agents, one per area outside io, each independent of the others and of the agy run beside them (G52)
- **Scope:** the steps of `a5b1f65..55e12aa` outside `_io` and `print`: the iterator types (D14), the builtins in C++ (D13) and the preludes' shared `**kwds` (D10), comprehensions (D12's B, D7), a module's globals in cells (B2, D1), sorting and str (D6, D3, D2), calls and classes (D8, D9), decimal (B1) and re (D11); in a worktree of its own at `55e12aa` (`bella-r52`)
- **Reference interpreter:** CPython 3.15.2 (the worktree's `.venv/bin/python`), its C source read from the 3.15.2 tarball

The author chose the round's shape on 2026-12-07 (option C): agy narrowly on the io area, in one five-hour quota window (G52), and this
swarm for the rest of the range. Each agent was told the spec's exclusions and deviations, to build only through the worktree's
two-slot runner (`r52-bella`), to report only what it reproduced on both sides, and to write its report as it went. The reports
below are as the agents wrote them (`r52/<area>/R52-sonnet-<area>.md` in the worktree), one section per area, their headings one
level down. Tag S52 in the review log, where every finding has its reproduction and verdict. Probe paths (`r52/...`) are the
worktree's and do not outlive it.


## Area `iterators`

## R52 sonnet review: iterators (76a7ba6, D14)

### Findings

#### F1. `del obj.__class__` raises AttributeError instead of TypeError (generic; seen on enumerate/zip/map/filter and subclasses)
- Commit/file: not D14-specific; the `__class__` getset's delete path (runtime/src/types.cpp:344/366 and ops.cpp:1453 produce "attribute '__class__' of 'object' objects is not writable" / "cannot delete attribute ..."), reached for the D14 types as for every type.
- Program (r52/iterators/q1/prog.py):
```
class C: pass
for o in (C(), [], enumerate("a")):
    try: del o.__class__
    except BaseException as e: print(type(e).__name__, e)
```
- CPython 3.15.2: `TypeError can't delete __class__ attribute` for every object (plain instance, list, enumerate, subclass instance, int, generator, function, and `del C.__class__` on a class).
- Compiled: `AttributeError cannot delete attribute '__class__' of 'object' objects` (instances of classes: C, EW, object()) or `AttributeError attribute '__class__' of 'object' objects is not writable` (list, enumerate, int, generator, function; `... of 'type' objects ...` for a class).
- Same exception type differs (TypeError vs AttributeError), so `except TypeError` code diverges. Assignment `o.__class__ = X` stops by name, so only deletion is affected.

#### F2. Truth value of a subclass of enumerate/zip/map/filter ignores its `__bool__` and `__len__`
- Commit/file: 76a7ba6 (D14); `truth()` in runtime/src/ops.cpp:844: the switch has no case for Kind::Enumerate/Zip/Map/Filter (the new Extensible kinds), so they reach `default: return true` instead of `truth_by_methods(v)` (list/tuple/str/set/dict subclasses and Kind::Instance do ask their class). The same `default` hits D15's IOBase kind: confirmed with class S(io.StringIO) / io.BytesIO / io.RawIOBase / io.TextIOBase whose `__len__` is ignored by bool()/not/if (p14.py rows, 3 per base; `__len__` is not called, CPython calls it).
- Program (r52/iterators/q2/prog.py, shortened):
```
class B(zip):
    def __bool__(self): print("  __bool__"); return False
class L(enumerate):
    def __len__(self): print("  __len__"); return 0
b, l = B("ab"), L("ab")
print(bool(b), "yes" if b else "no", not b, bool(l), "yes" if l else "no", [1 for _ in range(1) if l])
print(b and 1, b or 2, any([b]), len(list(filter(None, [b, l]))))
```
- CPython 3.15.2: prints `__bool__`/`__len__` at each truth test; `False no True False no []`; `<B object> 2 False 0`.
- Compiled: no `__bool__`/`__len__` call anywhere; `True yes False True yes [1]`; `1 <B object> True 2`.
- Same for all four bases, for `__bool__` and for `__len__` (also `bool()` with a `__len__` returning -1 should raise `ValueError: __len__() should return >= 0`; compiled gives True). Controls (list, object, int subclasses) agree. Also affects `if`, `while`, `and`/`or`, `not`, `any`/`all` and `filter(None, ...)`.


#### F3. A chain of ~85,000 nested enumerate/zip/filter iterators crashes (SIGSEGV) where CPython still completes (low severity: threshold difference)
- Commit/file: 76a7ba6; the native iternext recursion in runtime/src/iterating.cpp / ops.cpp (`iternext` -> `own_iternext` -> enum_next -> inner iternext ...) has no stack check (the segmented-stack prologue guards only shown functions, class bodies, generator resumes). About 790 bytes of stack per nesting level on the 64 MiB main stack.
- Program (r52/iterators/q3/prog.py; run as `prog enumerate 100000`):
```
import sys
n = int(sys.argv[2]); it = iter([1])
for i in range(n): it = enumerate(it)
t = next(it); print("next ok"); del t, it; print("freed")
```
- CPython 3.15.2 (8 MiB C stack): `next ok` / `freed` up to about 103,000 levels for enumerate (100,000: ok; zip ok at 150,000; filter ok at 100,000); beyond that CPython itself segfaults (150,000 enumerate).
- Compiled: at 100,000 (enumerate, zip, filter) the program dies with SIGSEGV (exit 139) after "built"; the threshold for enumerate is about 85,000. map: both crash by 100,000 (CPython between 60,000 and 100,000), no difference found there.
- Note: both implementations crash past a depth, so this is a lower threshold, not a missing guard CPython has; reported because the compiled program ends abnormally on a depth CPython handles. Chains of 60,000 agree (p5.py); 400,000-long chains held through `__dict__` attributes or cycles collect and free fine (p15.py).

### Areas probed that agreed
- p1.py: how each of enumerate/zip/map/filter ends (StopIteration with value from inner, KeyError, default, generator return values, StopIteration subclasses, function raising StopIteration), arg errors and keyword messages for all four, strict zip/map, enumerate start (big ints, __index__, None).
- p2.py: subclasses of all four with __init__/__new__/own __next__/__iter__, __slots__, dict/weakref presence, type attributes (flags, dictoffset, dir, docs, signatures, __new__ cross-type), direct slot calls. Only sys.getsizeof differs (spec: unobservable).
- p3.py: release orders (zip/map/filter/enumerate with __del__ iterators and items, on break/exhaustion/del), result tuple reuse, __reduce__/__setstate__/copy/deepcopy for four types plus subclasses with dict/slots (pickle stops by name, not used). Identical but addresses.
- p4.py: result tuple held by 20 kinds of holders, reentrancy (iterator calls next() on the zip/enumerate/map/filter running it), call order of inner __iter__/__next__, lazy start, strict ordering, __getitem__ sequences, same iterator repeated. Identical.
- p5.py: deep nesting (60,000 deep chains, 300,000 deep dealloc, subclass chains, user-iterator chains, recursion through __next__ and functions). Identical except a generator chain of 1500 (CPython unchecked frames; D-17 covers it).
- p6.py: subclasses overriding __next__/__iter__ consumed by ~45 consumers (list, tuple, sorted, sum, dict, join, star-calls, yield from, islice, heapq.merge, deque, unpack...), live patching of __next__/__iter__ on subclasses, __getattr__, metaclass __call__, __init_subclass__, multiple inheritance/layout conflicts. Identical (stops by name: __getattribute__ override, __class__ assignment).
- p7.py: construction-error release orders, mid-iteration error release, subclass dealloc order (dict/slots/native/__del__), resurrection, __del__ raising, weakref callbacks, cycles via gc, exit-time objects. Only gc.collect() counts (D-04) and the order of objects alive at exit (deviations list) differ.
- p8.py: strict-mode clearing of StopIteration (value dropped), strict check-loop consumption and error orders (zip and map, 2-3 iterables), argument evaluation order vs __iter__ calls, many iterables (malloc path), map/zip argument release orders on call/error, filter None/bool fast path with __bool__/__len__, enumerate start conversions (__index__, subclasses, overflow past Py_ssize_t, negative), reduce at overflow, long-path tuple reuse. Identical.
- p9.py: __context__/__cause__ of errors from strict checks and inner iterators (also inside an except block), exception state seen by __del__ during error paths, generators inside the four (close/finalisation order, GeneratorExit, throw, running generator), KeyboardInterrupt/GeneratorExit/SystemExit/StopAsyncIteration/BaseException through iterators and next(default), re-raised StopIteration instances, StopIteration subclasses with own __init__/value. Identical.
- p10.py: ~390 rows of the types' descriptors and slots (__new__/__init__/__next__/__iter__/__reduce__/__setstate__ unbound with wrong receivers and arities, __reduce_ex__ protocols, hash/eq/ordering/len/getitem, type dict keys, ABC checks, getattr/setattr/delattr errors, subclass __dict__/__weakref__ getsets, weakref/proxy/WeakKeyDictionary/WeakSet of subclass instances, copy/deepcopy). Only F1 differs (del obj.__class__).
- p11.py: keyword/star argument passing (** with non-str keys, duplicates, mappings), 70,000-iterable zip/map (incl. strict short/long), 2e6-turn loops, infinite iterators, start past Py_ssize_t, unpack/dict/set/sorted/max/min/join/in consumers with errors. Identical (stop by name: str subclass as keyword name).
- p12.py: identity-of-result-tuple patterns (~60 consumer shapes x 5 constructors). Bella never reuses less than CPython; counts differ only by allocator address recycling (id() excluded).
- p13.py: super().__init__/__new__ interplay on subclasses of the four (excess-argument rules, __new__ returning other types), __len__/__length_hint__ consulted by list/tuple/extend/bytes/deque/sorted/set/dict/join/star/slice assign (list(sub) preallocation, bad values), user iterators' __length_hint__, __eq__/__hash__/__repr__/__iter__/__next__ overrides consumed by ~30 consumers. Only F2 (truth value) differs.
- p14.py: 118 dunder methods (arithmetic, rich comparison, __index__/__int__/__float__, __format__/__str__/__repr__, __contains__/__getitem__/__call__, __enter__, __copy__/__deepcopy__, __fspath__, ABC isinstance checks, %-formatting, ...) defined on subclasses of enumerate/zip/map/filter, list, io.StringIO/BytesIO/RawIOBase/TextIOBase. All agree except truth via __len__ (F2).
- p15.py: 400,000-long chains of subclass instances (via attribute and via inner iterator, with and without a back-edge cycle) collected/freed with and without __del__; 50,000-deep nested enumerate/zip results; repr/hash/eq/lt of a 3,000-deep tuple. Identical.


## Area `builtins`

## R52 builtins review (min/max/sum/any/all in C++, shared empty **kwds) -- sonnet

Worktree bella-r52 at 55e12aa. Programs are in this directory (run.sh NAME runs CPython 3.15.2 and the compiled
program and diffs them). Result: one finding, exotic (a keyword argument whose name is not a str); no difference found
in min, max, sum, any, all or in the shared empty **kwds of the preludes.

### Findings

#### F1. A `**` mapping with a non-str key is refused at the call for four prelude callables whose CPython originals take it (exotic)

Implicates: runtime/src/call.cpp `bind` (line ~299, "keywords must be strings") reached for a prelude function with `**kwds`;
the preludes runtime/prelude/_collections.py (OrderedDict), _functools.py (partial), _operator.py (methodcaller), and
`str.format`. Not from D10 (the check is older), found while probing D10's `**kwds`. Not covered by a D-xx or E-xx.

Minimal program (nonstrkw.py has 70 rows):

    import collections, functools, operator
    K = {1: 2}
    for label, f in [
        ("OrderedDict", lambda: collections.OrderedDict(**K)),
        ("OrderedDict.update", lambda: collections.OrderedDict().update(**K)),
        ("str.format", lambda: "{}".format(0, **K)),
        ("partial", lambda: functools.partial(len, **K).keywords),
        ("methodcaller", lambda: operator.methodcaller("x", **K).__reduce__()),
        ("subclass of OrderedDict", lambda: type("OD", (collections.OrderedDict,), {})(**K)),
    ]:
        try: print(label, "->", f())
        except BaseException as e: print(label, "!!", type(e).__name__, e)

CPython 3.15.2:

    OrderedDict -> OrderedDict({1: 2})
    OrderedDict.update -> None   (the dict then holds {1: 2})
    str.format -> '0'
    partial -> {1: 2}
    methodcaller -> (functools.partial(<class 'operator.methodcaller'>, 'x', 1=2), ())
    subclass of OrderedDict -> OD({1: 2})

Compiled:

    every row: !! TypeError keywords must be strings  (OrderedDict.update included: nothing is stored)

Also: `partial(dict, **{1: 2})()` gives {1: 2} on CPython, TypeError compiled; `OrderedDict.__init__(od, **{5: 6})` leaves od
empty compiled, {5: 6} on CPython. (The reverse class of case, a type whose CPython tp_new rejects the key with another
text, e.g. `object(**{1:2})`, `OSError(**{1:2})`, `contextvars.Token(**{1:2})`, differs only in the exception's message,
and for Token in its class, RuntimeError vs TypeError; the same cause.) Count of real use: none expected (a non-str key
through ** into these callables); by class it is "a C callable that takes its keywords as a dict (tp_new/tp_init/METH_VARARGS|
METH_KEYWORDS) is given a prelude with **kwds, whose bind rejects non-str keys".

### Observed but not reported (covered or stops)

- Argument-error wording of many built-in/prelude functions differs from CPython (struct.pack "pack()" vs "_struct.pack()",
  bytes.maketrans, slice(), getattr(), pow(x=1), round(x=1), int.from_bytes(x=1), cmp_to_key(x=1), type(1, x=1),
  types.MethodType, hmac.compare_digest ("_operator." vs "_hashlib."), "Value after ** must be a mapping" with/without the
  function's name): message text only, D-08 (kwsweep.py, 4,700 calls over 46 modules, all outcome kinds equal bar F1).
  The two cases where the *kind* of error text depends on the order of the parser's checks (a missing required argument
  reported before an unexpected keyword) are the same wording class.
- hashlib objects' class names (HASH vs md5), no OpenSSL: deviations.toml.
- Stops met and left out: `builtin_function_or_method.__text_signature__` (so `inspect.signature(min)`), importing
  pickle, a str subclass as a keyword's name, sys._getframe, threads, _strptime, charmap codecs, code()/function() creation.

### Areas probed that agreed (compiled == CPython 3.15.2)

- minmax1: argument and keyword errors for min/max (count, default with several positionals, unexpected keyword with and
  without "Did you mean", 3+ keywords, non-str key, key=None, key not callable, **{} forms), empty iterables with and
  without default, ties (first wins for min and for max), NaN in every position, key returning, mixed types and the order
  of the operands in the error ("'<' not supported between instances of 'str' and 'int'"), iterators raising/ending with
  StopIteration(value), __getitem__ sequences, bad __iter__, generators (including RuntimeError from StopIteration).
- minmax2: release order of items and key values (__del__ prints) for min/max over positional arguments, lists,
  generators, user iterators, on success, on a key error, a comparison error, an error in __next__, and with default;
  comparison returning an object whose __bool__ raises/prints; NotImplemented and subclass priority (A/B reflected
  order); int/float subclasses overriding __lt__/__gt__; key call counts and order; list/tuple/str subclasses overriding
  __iter__; default object lifetime.
- sum1, sum2: every stage of builtin_sum_impl: empty, start (None, bool, float, -0.0, complex, str/bytes/bytearray and
  subclasses refused with CPython's order after iter()), keyword/positional forms, int to float to complex transitions,
  Neumaier compensation (1e100 cases, 1e-16 tails, subnormals), -0.0 and +0.0 sign survival, inf/-inf/NaN, overflow of
  finite sums to inf, int overflow past +-2**63 (start and items), huge ints into the float stage (OverflowError and the
  release of item then iterator), Fraction/Decimal/complex items, list/tuple concatenation without in-place add,
  subclasses of int/float/complex with __add__/__radd__ in each stage and as start, objects with __radd__ raising,
  tracked objects' release order on success and on errors from __next__/__add__/PyLong_AsDouble, generators with finally,
  sequence-protocol iterables, __float__/__index__/__complex__ not used, identity of returned start/items.
- sumrand: 3,500 random sums (mixed floats incl. NaN/inf/-0.0/subnormals, ints near 2**53/2**63/2**120, complex, bool,
  random start) and 2,500 random min/max/max-key/any/all over mixed numbers, with a fixed xorshift seed: identical.
- boundary: 137,776 lines: all pairs of ints at +-2**k+d (k from 0 to 100, d -2..2) through sum() in seven forms and
  min/max against floats; round-half-even of big ints into floats at 130 shifts: identical.
- anyall: any/all argument errors, truthiness (__bool__ returning int/str, raising, __len__ negative/huge/str/raising,
  __bool__ before __len__), release order, iterator errors and StopIteration value, sequence protocol, generators with
  finally, dict/str/bytes/range/map/set; introspection of min/max/sum/any/all (repr, __module__, __qualname__, __self__,
  __doc__, copy/deepcopy identity, __reduce__, hash/eq, dir, callable, inspect predicates); use through map, sorted key,
  functools.partial, class attributes; rebinding builtins.min/max/sum/any/all, deleting them, restoring them, shadowing
  by a module global and by a deleted one at the same call site (rebind.py too, plus exec namespaces and
  `__builtins__` dicts); RecursionError through key, __add__, __bool__, __lt__.
- iters: min/max/sum/any/all over zip, map (one and two iterators, strict), filter, enumerate, reversed, dict views, sets,
  StringIO/BytesIO lines, itertools objects, deque, bytearray, memoryview, range; mutation of the list/dict/set/deque/
  bytearray while iterating (from __lt__, key, __radd__, __bool__); iterators shared and left half consumed.
- frames: exceptions' __context__/__cause__ from errors raised inside min/sum/any/max([]); SystemExit,
  KeyboardInterrupt, GeneratorExit raised in a key function; warnings.warn(stacklevel=2) from __lt__/__bool__/__radd__/__add__
  reports the caller's line of min/sum/any; an uncaught max([]) at the end (exit status 1, last line).
- wide: min/max with 300,000 starred positionals, 40 positionals with key, sum/any/all over 300,000 items, duplicate
  keywords through **, Mapping and keys()/__getitem__ objects after ** (access order), ** of non-mappings, "Did you
  mean" suggestions for 30 misspellings of key/default/start (including the distance limits), the `iterable=`
  keyword of sum.
- kwds, kwsweep: D10's shared empty **kwds: objects made without keywords share no dict (SimpleNamespace, partial,
  methodcaller, lru_cache, OrderedDict, defaultdict, Counter, ChainMap, UserDict, StringIO, BytesIO, Random, local,
  JSONEncoder, WeakSet, namedtuple ...), callbacks (partial, methodcaller, operator.call, starmap, map, reduce, sorted
  key, atexit) that mutate the **kwargs they receive see a fresh {} each time, partial.keywords and its __reduce__/
  __setstate__, subclasses forwarding **kw, lru_cache return values; and a 4,700-call sweep (every callable of 46
  modules and every method of their classes, called as f(), f(x=1), f(1, x=1), f(**{1: 2}) in ONE process so a
  poisoned shared dict would show up later): no difference except F1 and message wording.


## Area `comprehensions`

## R52 comprehensions review (Sonnet), worktree bella-r52 @ 55e12aa

Programs: /home/nathan/workspaces/nth/bella-r52/r52/comprehensions/p1.py .. (outputs pN.cpy / pN.bel / pN.diff)

### F1. A discarded comprehension (expression statement) lets go of its loop variable's last value before the result, CPython after

Implicated: e091e60 (D12), pipeline/l2/lower.py CallInlined / the comprehension's own variables (a comprehension's
loop variable is the comprehension code's variable, gone when its code returns; in CPython 3.12+ (PEP 709) the
comprehension is inlined, the loop variable is a fast local of the enclosing function (or module) and is restored
by `STORE_FAST x` AFTER the statement's `POP_TOP` of the list).
Observable: with a statement `[x for x in it]` (result not used), the list is freed first (its items from the last
to the first, except the one `x` still holds), then x is restored and the last item goes. Compiled: the last item goes
first (with x), then the list's others. Same for `{x.n: x ...}`-free cases; for the tuple form `[(x, 1) for x in it]`,
`[x for x in it]` in a `with` block, a pre-existing `x` (`x = T("pre")`), and at module level.

```python
class T:
    def __init__(self, n): self.n = n
    def __del__(self): print("  del", self.n)
def f():
    [x for x in (T(1), T(2), T(3))]
    print("after")
f()
```
CPython: del 2, del 1, del 3, after.  Compiled: del 3, del 2, del 1, after.
(p4.py d1, d10, d12, d20, D30 and p5.py MIN show it with an iterator that reports its end too.)
Not affected: list kept or consumed by a call (`len([..])`), where CPython restores x before the call.

### F2. The error of a comprehension's outermost iterable ("not iterable") is reported at the comprehension's first line, CPython reports the iterable's line

Implicated: e091e60 (D12; the GET_ITER of the outermost iterable is made in the enclosing code where the
`CallInlined` is lowered: pipeline/l2/lower.py, position of the call = the comprehension) -- the inner `for` clauses'
iterables (inside the comprehension's code) have the right line (p7.py a6 agrees). Also the same for list, set and dict
comprehensions, in functions, module bodies and class bodies. (A `for` statement whose iterable is on the line after
`for ... \` has the same kind of difference, pre-existing, not comprehension-specific: p8.py b7, CPython 56, compiled 55.)

```python
import traceback
def f():
    return [          # line 3
        y
        for y in 3    # line 5
    ]
try: f()
except TypeError as e:
    print([t.lineno for t in traceback.extract_tb(e.__traceback__)])
```
CPython: `[7, 5]` (module line 7, then f at the `for y in 3` line 5).
Compiled: `[7, 3]` (the `return [` line). (Exact numbers observed with p8.py b1: tb_lineno 16 vs 14.)
Evidence p8.py rows b1 (list), b2 (set), b3 (dict), b4 (iterable on its own line: CPython 35, compiled 32),
b10 (CPython 75, compiled 73), b14, and module level (CPython 113, compiled 111), class body (CPython [118,121],
compiled [118,119]); p7.py a7 (CPython 85, compiled 83), a10 (109 vs 108).

### F3. (generic, not comprehension-specific) an attribute access on a continuation line is reported at the line of the expression's start

`x\n.nope` : CPython's tb_lineno is the `.nope` line, compiled the `x` line (p8.py b11: 82 vs 81, b12 inside a
comprehension's condition 89 vs 88; p7.py a8: 96 vs 95).

### F4. With two or more loop variables, a comprehension lets go of their last values in the reverse of CPython's order

Implicated: e091e60 (D12; the comprehension's variables are the comprehension code's locals, released last-bound first at
its return) -- CPython (PEP 709 inlining) restores the saved variables with `STORE_FAST` after the loop, the
variable that is first in the code's variable order first (a before b; x before y). Single loop variable: agrees.
Applies to tuple targets (`for a, b in ...`), star targets (p16.py t6) and nested `for` clauses (`for a ... for b ...`),
in a function, the module body and a class body; also with pre-existing outer variables of those names (p16.py t5:
CPython x1 then y1, compiled y1 then x1).

```python
class V:
    def __init__(self, n): self.n = n
    def __del__(self): print("  del", self.n)
def f():
    r = [1 for a, b in [(V("a1"), V("b1"))]]
    print("after")
f()
def g():
    r = [1 for a in [V("a1")] for b in [V("b1")]]
    print("after")
g()
```
CPython: del a1, del b1, after (twice).  Compiled: del b1, del a1, after (twice).

### F5. (display, not comprehension; found by the C-3-100 comparison rows) a dict or set LITERAL with equal keys/items lets go of the duplicate at the wrong time

Implicated: the displays' own lowering (the `rt::setitem`/set-add path C-3-100 says the comprehension shares): a dict
or set comprehension agrees with CPython (p17.py d3, d17, d18, p18 l11 all agree), a literal does not.
CPython 3.15 releases the second (equal) set item at its add, before the next item is evaluated or hashed; the dict
literal releases the second key before the replaced value; compiled lets go of them when the whole display is built
(the stack's items), in another order.

```python
class H:
    def __init__(self, n): self.n = n
    def __hash__(self): print("  hash", self.n); return 1
    def __eq__(self, o): print("  eq", self.n, o.n); return True
    def __del__(self): print("  del H", self.n)
class V:
    def __init__(self, n): self.n = n
    def __del__(self): print("  del V", self.n)
def f(): return {H(0): V(0), H(1): V(1)}
r = f(); print("dict literal built"); r = None
def g(): return {H(0), H(1), H(2)}
r = g(); print("set literal built"); r = None
```
CPython: hash 0, hash 1, eq 0 1, del H 1, del V 0, `dict literal built`, del H 0, del V 1;
         hash 0, hash 1, eq 0 1, del H 1, hash 2, eq 0 2, del H 2, `set literal built`, del H 0.
Compiled: dict: ... eq 0 1, del V 0, del H 1 (swapped); set: ... eq 0 1, hash 2, eq 0 2, del H 2, del H 1 (H 1 held to the end).
(p18.py l1, l2, l4, l12 show three-entry variants.)

### Areas probed that agreed (CPython 3.15.2 == compiled)

(Programs p1..p21 in this directory; each has .cpy, .bel, .diff.)
- Release order of items/iterators/iterables for list, set and dict comprehensions in functions, module bodies, class
  bodies, lambdas, defaults, decorators, finally blocks, handlers, generators, `with`, `match` guards, `except*`, assert,
  augmented assignment, slices, star-calls (p1, p4, p9, p13): everything but F1/F4 agrees (kept, consumed by a call,
  indexed, returned, used as a test, `x and y`, `x if c else y`, `.append` on the temp).
- Exceptions mid-iteration (iterator, condition, element, nested, generator sources, `__iter__` raising, non-iterator
  `__iter__`), what is released in which order, x restored (p5, p4).
- Dict/set comprehensions with `__hash__`/`__eq__` raising, collisions, first-key-kept/value-replaced, key-before-value
  order, hash after the value, NaN, 1/True/1.0, str subclasses, unhashable keys (p5, p17).
- Walrus in comprehensions (function, module, nested, nonlocal/global, empty comprehension) and the SyntaxErrors (p2, p10).
- Scoping: shadowing, pre-existing loop variable restored, cells, deleted locals (UnboundLocalError / free variable
  messages), class-body rules (NameError), global/nonlocal declarations, annotations (lazy), type aliases/params (p2, p3, p10, p15).
- Hygiene of the lowering's names (_compit, _loopit, list_append, res, shadowed builtins iter/list/set/dict) (p3, p11).
- super()/__class__ in methods, classmethods, lambdas, nested comprehensions (p6).
- Recursion limit through list/dict/set/nested/lambda/genexp: RecursionError depth identical (997 at limit 1000; 47 at 50);
  deep recursion 100000 levels (p6, p12; only difference: a CPython "Stack overflow" RecursionError for a 50000-deep
  genexp-via-sum recursion, which is CPython's C-stack check, not reported).
- Re-entrancy (`__del__`/`__next__` running comprehensions), interleaved generators, closures after the outer returned (p11, p15).
- Traceback entries (inlined: no comprehension frame), tb_lineno of errors in the adds, conditions, elements, inner
  iterables, in functions/module/class (p3 l12, p7) -- except F2/F3.
- warnings with stacklevel through comprehensions, uncaught exception / sys.exit through comprehensions, excepthook,
  atexit (p20, p21).
- Module-level comprehensions with globals(), eval/exec with comprehension text (p14; eval/exec in a function
  without namespaces stops by name).
- Stops met (not reported): locals()/dir() in a comprehension, sys._getframe/inspect frames, sys.getrefcount, eval/exec
  without namespaces in a function.


## Area `modules`

## R52 sonnet modules report (e1310e5 cells, per-site caches)
Findings: F1 to F4 below (all exotic: F2 needs a write to `__name__`; F1, F3, F4 need exec with a dict subclass as globals/builtins or a custom `__builtins__` dict).


### F1. A function defined by exec into a dict-subclass globals reads globals with dict's lookup, not `__getitem__`/`__missing__`
Implicates: the staged exec/eval path (exec against a dict subclass) and function global reads: reads of the cells/dict in compiled units of staged text (commit e1310e5 era; observed at 55e12aa). CPython's LOAD_GLOBAL uses PyMapping_GetOptionalItem when globals is not an exact dict, so `__getitem__` and `__missing__` run (also for builtins fallback). Top-level LOAD_NAME of the same text already does this in the compiled program (p3.py "exec in DD read"); only a function's/lambda's/class's global read differs.
Program (p4.py):
```
class DD(dict):
    def __getitem__(self, k):
        print("  getitem", k); return dict.__getitem__(self, k)
    def __missing__(self, k):
        print("  missing", k); return "M:" + k
d = DD(p=1)
exec("def ff():\n return p\ndef gg():\n return nothere\n", d)
print("ff", d["ff"]())
print("gg", d["gg"]())
```
CPython: `  getitem ff` / `  getitem p` / `ff 1` / `  getitem gg` / `  getitem nothere` / `  missing nothere` / `gg M:nothere`
Compiled: `  getitem ff` / `ff 1` (no `getitem p`) / `gg` raises `NameError: name 'nothere' is not defined` (uncaught, exit 1). (hh with `len` falling to `__missing__` likewise: CPython calls `__missing__('len')`, compiled uses the builtin.)

### F2. `sys._getframemodulename` and `sentinel()` read the module's current `__name__` global, CPython reads the function's definition-time `__module__`
Implicates: runtime/src/call.cpp `sys_getframemodulename` and `i_bella_caller_module` (read `dict_get(f->module->dict, "__name__")` at call time). CPython's `_getframemodulename` gives `func->func_module`, fixed when the function (or the module's own code, at its start) was created, so rebinding the global `__name__` later does not change it. Affects `collections.namedtuple`, `enum.Enum("E", ...)`, `dataclasses.make_dataclass`, `typing.NewType/TypeVar/NamedTuple/TypedDict`, `sentinel()` (their `__module__`). Exotic: needs an assignment to a module's `__name__`.
Program (p16.py):
```
import collections
def mk(): return collections.namedtuple("X", "a").__module__
def mk2(): return sentinel("S").__module__
print("before", mk(), mk2())
__name__ = "renamed"
print("after", mk(), mk2())
print("module level", collections.namedtuple("Y", "a").__module__, sentinel("S2").__module__)
```
CPython:
```
before __main__ __main__
after __main__ __main__
module level __main__ __main__
```
Compiled:
```
before __main__ __main__
after renamed renamed
module level renamed renamed
```
(A function defined after the rename gives "renamed" in both; the class-body case also agrees, `f.__module__` and `C.__module__` agree.)

### F3. A dict subclass used as an exec'd text's `__builtins__` is read with dict's lookup, not `__getitem__`/`__missing__`
Implicates: staged exec/eval with a custom builtins mapping (same family as F1; builtins fallback of a global read). CPython: when builtins is not an exact dict, LOAD_GLOBAL/LOAD_NAME use PyMapping_GetOptionalItem, so the subclass's `__getitem__` and `__missing__` run. Compiled: never called; a missing name is NameError.
Program (f3.py):
```
class BB(dict):
    def __getitem__(self, k):
        print("  BB.getitem", k); return dict.__getitem__(self, k)
    def __missing__(self, k):
        print("  BB.missing", k); return "BB-missing-" + k
g = {"__builtins__": BB(len=len, print=print)}
exec("r1 = len('ab')", g)
print("r1", g["r1"])
exec("r2 = zzz", g)
print("r2", g.get("r2"))
exec("def f():\n return len('abc')\ndef h():\n return unknown\n", g)
print("f()", g["f"]())
print("h()", g["h"]())
```
CPython:
```
  BB.getitem len
r1 2
  BB.getitem zzz
  BB.missing zzz
r2 BB-missing-zzz
  BB.getitem len
f() 3
  BB.getitem unknown
  BB.missing unknown
h() BB-missing-unknown
```
Compiled: `r1 2` (no getitem line), then uncaught `NameError: name 'zzz' is not defined` at the second exec (exit 1).

### F4. `import` and `class` in exec'd text ignore the text's own `__builtins__` entries `__import__` and `__build_class__`
Implicates: staged exec with a `__builtins__` dict (not the builtins module). CPython's IMPORT_NAME looks up `__import__` and LOAD_BUILD_CLASS looks up `__build_class__` in the frame's builtins; a dict that has a hook has it called, one that lacks it gives ImportError `__import__ not found` / NameError `__build_class__ not found`. Compiled uses the real import system / class builder regardless. (Replacing `builtins.__import__` itself is D-35 and works; `builtins.__build_class__` replacement is a stop, E-01.)
Program (f4.py):
```
import builtins
def myimp(name, *a, **k):
    print("  myimp", name); return builtins.__import__(name, *a, **k)
def mybc(func, name, *bases, **kw):
    print("  mybc", name); return builtins.__build_class__(func, name, *bases, **kw)
g = {"__builtins__": {"__import__": myimp, "__build_class__": mybc, "__name__": "bn"}}
exec("import sys\nr = sys.__name__", g)
print("r", g["r"])
exec("class A: pass\nr2 = A.__name__", g)
print("r2", g["r2"])
for text in ("import sys", "from sys import path", "class A: pass"):
    try:
        exec(text, {"__builtins__": {}, "__name__": "g3"})
        print(text, "-> no error")
    except BaseException as e:
        print(text, "->", type(e).__name__, e)
```
CPython:
```
  myimp sys
r sys
  mybc A
r2 A
import sys -> ImportError __import__ not found
from sys import path -> ImportError __import__ not found
class A: pass -> NameError __build_class__ not found
```
Compiled:
```
r sys
r2 A
import sys -> no error
from sys import path -> no error
class A: pass -> no error
```

### Areas probed that agreed (programs p1..p34 in this directory, each run under CPython and compiled)
- globals(): identity/type, add/delete/replace keys, pop/popitem/setdefault/update/|=/clear/copy, growth to thousands of keys and churn (resize/compaction), dict.__setitem__/__delitem__ unbound, keys with colliding hash and custom `__eq__` (including an equal non-str key and a str subclass), int keys, non-ASCII/NFD names, private-name mangling with `global`
- del of a global then read (NameError text), `global` in nested functions/classes, undefined `global` reads/deletes, augmented assignment on globals (int overflow, float, str, list, bool), evaluation order of reads against rebinds/deletes during a statement (28 patterns)
- builtins: rebinding/deleting/adding names via module attr, `__dict__`, vars(); shadowing by a global and deleting it; 70 builtin names replaced one at a time (len, isinstance, super, property, exception classes, print, ...) in a battery of 80 constructs; exec'd functions seeing builtins changes; custom `__builtins__` dicts mutated or deleted after the function was made
- module attributes: set/del/setattr/delattr/vars()/`__dict__` writes from another module, same site across several namespaces of one module (reimport, exec_module, churned dicts, different key order), SimpleNamespace/class/other module through one site, module `__getattr__` (PEP 562: hook replaced/deleted/non-callable/generator/self-modifying/recursing, from-import, hasattr/getattr default, `__dir__`, dunder names), module `__spec__`/`__name__` effects on the AttributeError text, repr, non-str keys, `types.ModuleType` usage
- import cycles (partially initialised modules, from-import of missing name), failed imports and their namespaces, `sys.modules` entry replaced/None/pre-seeded, reimport after `del sys.modules`, `__main__` module attributes read and written from another module, lazy imports (PEP 810) incl. reification at a global read, module read and failure/retry, star imports (with `__all__`, `_names`, hook)
- exec/eval: default and explicit globals, locals dicts, dict-subclass globals and locals at top level (`__getitem__`/`__missing__`/`__setitem__`/`__delitem__` order), same code object against several dicts, exec into another unit's `vars()`, shadowing builtins by exec'd text, names only bound by exec, exec into a module's own globals changing what its functions read; `__module__`, `__doc__`, `__globals__`, `__builtins__` of exec'd functions and classes
- releases: `__del__`/weakref callback timing for rebind, `del`, dict set/del/pop/popitem/update/clear, setattr/delattr on modules (and what the finaliser sees of the namespace at that moment); ns.clear() order
- annotations (PEP 649) reading globals lazily, FORWARDREF/STRING formats; class body namespaces via `__prepare__` (dict subclass and plain mapping): order of get/set/del/missing; class-body/comprehension/lambda scoping against globals
- warnings registry in globals, `__name__`/`__doc__`/`__module__` effects on classes and functions (except F2), namedtuple/enum/dataclass/TypedDict `__module__`
- patching 55 C modules' functions one at a time with a raiser and running a 46-row battery: the set of rows each patch changes is the same on both sides, except that `builtins.abs/divmod/round` patches reach datetime in the compiled program (the pure-Python datetime, D-20)
- C++ identifier collisions: 200 globals, parameters, class attributes and module attributes named like C++ keywords/macros/runtime names (`unix`, `linux`, `NULL`, `this`, `M`, `rt`, `main`, `errno`...): agree
- exit order of finalisers across modules differs (main module's values go after other modules' in the compiled program); not reported: spec row 37 calls it unspecified
Stops met (not findings): subclass of the module type, exec/eval with frame locals in a function or class body, exec with a locals mapping that is no dict, `builtins.__build_class__` replacement, `__builtins__` that is neither module nor dict, str-subclass attribute names on modules, modules outside the manifest (shlex, pickle, colorsys), `codecs.encode(..., "rot13")` gives LookupError (module encodings.rot_13 absent), not examined further.


## Area `strings`

## R52 sonnet strings report (worktree bella-r52 at 55e12aa)

Area: 03d8a46 (D6 sort), faf9a43 (D3 str making / attribute store), 2632160 (D2 str records, unicodedata).
Files: this directory (programs `*.py`, CPython output `*.cp.out`, compiled output `*.b.out`).

### Findings

#### F1. datetime's TypeError messages name the types without 'datetime.' and word the naive/aware error differently
Commit/file: runtime/replaced/_pydatetime.py (datetime compiled from the Python version, D-20; the R51 patches, dbb4af4/C-7-103, do not cover the messages); not in the commit range of my area, found by a sort probe (sorted of mixed date/datetime).
Program (r52/strings/str3.py rows dt1..dt10; minimal):

    import datetime
    for f in (lambda: datetime.datetime(2020,1,1) < datetime.date(2020,1,1),
              lambda: datetime.date(2020,1,1) < 5,
              lambda: datetime.timedelta(1) < 5,
              lambda: datetime.datetime(2020,1,1) < datetime.datetime(2020,1,1,tzinfo=datetime.timezone.utc),
              lambda: sorted([datetime.date(2020,1,1), 5]),
              lambda: datetime.date(2020,1,1) + 5):
        try: f()
        except TypeError as e: print(e)

CPython 3.15.2:

    '<' not supported between instances of 'datetime.datetime' and 'datetime.date'
    '<' not supported between instances of 'datetime.date' and 'int'
    '<' not supported between instances of 'datetime.timedelta' and 'int'
    can't compare offset-naive and offset-aware datetimes
    '<' not supported between instances of 'int' and 'datetime.date'
    unsupported operand type(s) for +: 'datetime.date' and 'int'

Compiled:

    '<' not supported between instances of 'datetime' and 'date'
    '<' not supported between instances of 'date' and 'int'
    '<' not supported between instances of 'timedelta' and 'int'
    cannot compare naive and aware datetimes
    '<' not supported between instances of 'int' and 'date'
    unsupported operand type(s) for +: 'date' and 'int'

(The C module's tp_name is "datetime.datetime"; the Python version's message for the naive/aware mix is "cannot compare naive and aware datetimes", the C module's is "can't compare offset-naive and offset-aware datetimes". D-20's list for datetime does not name messages.)

### Areas probed that agreed (no difference found)
- sort1/sort2/sort3/fuzz1: list.sort and sorted over exact ints (immediates, 2**62/2**63 boundaries, bigints, bool mixes), floats (NaN, -0.0, inf, denormals, identical vs distinct NaN objects in tuples), strs (surrogates, adjacent surrogate pairs, non-BMP, NUL, Latin-1/UCS-2/UCS-4 mixes), tuples with first elements of every kind, lists, sets/frozensets (partial orders), bytes, Fraction, Decimal, date/datetime, enums, namedtuples, int/str/float/tuple/list subclasses with logged __lt__/__gt__/__eq__ call sequences (NotImplemented fall-back, reflected priority, comparison counts up to n=1000), key functions (raising, cmp_to_key, itemgetter), reverse, stability, __lt__ that raises (including BaseException/StopIteration/GeneratorExit), returns odd truth values, mutates/clears/sorts the list, key function mutating the list, sort during iteration, __del__/weakref order of keys and items, list subclasses overriding __getitem__/__len__, argument errors; 400 random fuzz rounds with checksums (sizes 0..3000, runs/saw/organ shapes).
- str1/str2/str3/fuzz2: every str method over Latin-1, UCS-2, UCS-4, surrogate and ASCII strings (slicing, find/rfind/count, split/rsplit/partition, join, replace, case mapping incl. final sigma, special casing, casefold, title, swapcase, isidentifier/isalpha/..., encode/decode with surrogatepass/surrogateescape/utf-16/32, translate, format, %-format, int/float parsing of non-ASCII digits and spaces), hash values under PYTHONHASHSEED=0 for strings of every width and length, set/dict iteration order of strs, width normalisation of results (slices/replace/strip that narrow a string), the all-ASCII scan at every position and lengths 7..100, regexes over every width (IGNORECASE, \w \d \s \b, ASCII flag, ranges), match-group strs, str subclass receivers and arguments (call logs), 60000-iteration random differential fuzz of ~20 operations (checksums), argument-error rows (index objects, overflow, keyword errors).
- cp1/cp2: all 1,114,112 code points (surrogates included) for 48 + 36 properties each, compared by CRC per 16K block: upper/lower/title/swapcase/casefold/capitalize, is* predicates, repr/ascii, splitlines/split/strip, int()/float() parsing, unicodedata category/bidirectional/combining/east_asian_width/mirrored/decomposition/decimal/digit/numeric/name/lookup/normalize (4 forms)/is_normalized, contextual title/sigma, regex \w \d \s \b and IGNORECASE (self/upper/lower/class/range/sub), formatting, hash/dict equality across widths. All identical (except codecs outside the phase-1 set, D-20: unicode_escape, raw_unicode_escape).
- unicodedata edge characters and errors (str2 rows e1..e129 and per-character rows): argument errors, lookup of names (CJK, Hangul syllables, aliases, named sequences), ucd_3_2_0, normalize of long and reordered strings, unidata_version.
- attr1: attribute stores on instances with __dict__, __slots__ (with/without __dict__), __setattr__/__delattr__ overrides, property/data/non-data descriptors, class attribute stores, immutable types, functions and exceptions, release order on overwrite/delete/__dict__ replacement, __del__ setting attributes, interned/dynamic/non-BMP/surrogate names, many attributes with delete/re-add ordering.

- cp3: all code points through unicodedata.ucd_3_2_0 (every property, name/lookup, 4 normal forms) and the 3.15 properties (isxidstart/isxidcontinue/block/extended_pictographic/grapheme_cluster_break/indic_conjunct_break) and iter_graphemes in 7 contexts per code point, 20000 random grapheme strings with start/end, Segment/GraphemeBreakIterator objects and errors: all identical.
- str4: in-place `+=` growth through every width (locals, list items, class and dict attributes, closures), hash/dict-key stability across concatenation, StringIO write/seek/truncate/getvalue, strs built from %/format/f-strings/decode/translate/replace, set/dict of equal strs of different width, 100000-element sorts of ints/bigints/floats (with NaN)/strs/tuples/keyed/stable: identical.
- str5: json, repr, textwrap, fnmatch, html, base64, urllib.parse, csv, string, difflib, codecs, hashlib/zlib, operator/itertools/collections, format/%, os.path, strftime, locale, struct, Fraction/Decimal parsing of non-ASCII digits, json surrogate escapes over 10 strings of every width: identical.

Stops met while probing (not findings): importing array, pickle, shlex; binascii.b2a_base85/b2a_ascii85; _codecs.charmap_build; ast.parse (E-01); `__class__` assignment [P2+], attribute stores by a str-subclass name, a class overriding __getattribute__, object.__setattr__ on a C++ type's object, assigning __bases__, eval() inside a function body, a str of more than 2**32 characters, codecs outside the phase-1 set.

Notes (not findings): compiling a program whose module body calls compile() with ~1.1M distinct texts (a 1.1M-code-point sweep) makes the build's staging dry run run for tens of minutes; a module body that drives the build's dry run into allocating 100+ GB (a re.match with a str subclass overriding __len__/__getitem__, which CPython itself answers with MemoryError or loops) was killed by hand. Both are the build's dry run, outside the reviewed area.


## Area `calls`

## R52 sonnet calls report (293d170: D9 object.__init__ per-class, D8 intrinsic/slice)

Programs: p1..p11 (p6 = minimal repros of F1, F2, F3, F4) in this directory (pN.py, pN.py.out = CPython 3.15.2, pN.bella.out = compiled).
Findings are in code that predates 293d170 (my judgement from reading the code, no older build was run) (slice_indices / list_assign_slice in runtime/src/ops.cpp,
slice_new's arity in runtime/src/types.cpp, bytearray's slice assignment); none is from D8's build_slice / intrinsic_call
or D9's table cache.

### Findings

#### F1: `__index__` that changes the sequence while a slice is evaluated: compiled reads the length first (segfault, MemoryError, wrong result, double `__index__`)
Files: runtime/src/ops.cpp `slice_indices` (length passed in before `__index__` is called), `list_subscript`, `list_ass_subscript`
(delete branch), `list_assign_slice` (calls slice_indices twice when the size changed), bytes.cpp (bytearray).
Minimal programs (also in p5.py; rows are listed as "kind, action, op"):
```python
class Ix:
    def __init__(self, l, act): self.l, self.act = l, act
    def __index__(self):
        if self.act == "clear": del self.l[:]
        elif self.act == "grow": self.l.extend(range(100))
        elif self.act == "shrink": del self.l[3:]
        return 2
l = list(range(10)); print(l[Ix(l, "clear"):8:1])            # a
l = list(range(10)); del l[Ix(l, "clear"):8]                  # b
l = list(range(10)); del l[Ix(l, "shrink"):8:1]               # c (also [1:Ix:1] and [8:Ix:-1] deletions)
l = list(range(10)); print(l[Ix(l, "shrink"):8:1])            # d
l = list(range(10)); l[Ix(l, "grow"):8] = [1, 2]; print(len(l))   # e
l = list(range(10)); l[Ix(l, "grow"):8:2] = [1, 2, 3]; print(len(l))  # f
b = bytearray(range(10)); b[Ix(b, "clear"):8] = b"\1\2"       # g
b = bytearray(range(10)); b[Ix(b, "shrink"):8:2] = b"\1\2\3"  # h
b = bytearray(range(10)); print(len(b[Ix(b, "clear"):8:1]))   # i
```
CPython (verified with p6.py): a prints `[]`; b prints `[]`; c prints `[0, 1]`; d prints `[2]`; e prints 106, f prints 110;
g gives bytearray(b'\x01\x02'); h raises ValueError "attempt to assign bytes of size 3 to extended slice of size 1";
i prints 0. (List, list subclass, bytearray all act the same; rows 0-179 of p5.py.out.)
Compiled (p6.py): a (and `[1:Ix:1]`, `[Ix:1:-1]`, `[1:8:Ix]`) crashes with SIGSEGV (status 139, no output); b, c: uncaught
exception (b: `MemoryError`, empty message, in p5) instead of success; d: prints an out-of-bounds read of freed heap memory,
`[2, 16, '', '_abc_impl', 4, 40]`, where CPython prints `[2]` (the length taken before `__index__` shrank the list); e, f: list grows by 200 (210/206) instead of 100 (110/106): `__index__` is called twice because
list_assign_slice re-runs slice_indices when the size changed (CPython unpacks once; only the clamp is redone);
g: process aborts (status 134; stderr `what(): basic_string::replace: __pos (which is 2) > this->size() (which is 0)`);
h: succeeds with `bytearray(b'\x00\x01\x01')` instead of ValueError; i: prints 6 instead of 0.
Seen with exact list, list subclass and bytearray (p5.py.out vs p5.bella.out, 180 rows; ~50 differ).
Trigger is exotic (a hostile `__index__`), but it is a crash.

#### F2: bytearray slice assignment from a non-bytes iterable calls the slice's `__index__` twice in CPython, once compiled
File: runtime/src/bytes.cpp (bytearray ass_subscript). CPython converts a non-bytearray value with `PyByteArray_FromObject` and
re-enters `bytearray_ass_subscript`, which unpacks the slice again.
```python
log = []
class Ix:
    def __init__(self, v, n): self.v, self.n = v, n
    def __index__(self): log.append(self.n); return self.v
b = bytearray(range(10))
b[Ix(2, "a"):Ix(4, "b")] = [1]
print(log)
b[Ix(2, "c"):Ix(8, "d"):Ix(3, "e")] = [1, 2]
print(log)
```
CPython: `['a', 'b', 'a', 'b']` then `[... 'e', 'c', 'd', 'e', 'c', 'd']`; compiled: `['a', 'b']` / `[... 'e', 'c', 'd']` (p4 rows
"bytearray [Ix:Ix]=[1]" and "[Ix:Ix:Ix]=[1,2]"). The same with a bytes value on the right (`= b"ab"`): CPython still calls twice (it copies the value into a new bytearray and
re-enters), compiled once (p6 row j).

#### F3: `slice()` called with a wrong argument count or a keyword: message differs
File: runtime/src/types.cpp `slice_new` / `arity`.
```python
for f in (lambda: slice(), lambda: slice(1, 2, 3, 4), lambda: slice(start=1)):
    try: f()
    except TypeError as e: print(e)
```
CPython: `slice expected at least 1 argument, got 0` / `slice expected at most 3 arguments, got 4` / `slice() takes no keyword arguments`.
Compiled: `slice expected from 1 to 3 arguments, got 0` / `... got 4` / `slice takes no keyword arguments`.
(Any other `arity(a, who, lo, hi)` caller with lo != hi has the same wording problem: PyArg_UnpackTuple says "at least"/"at most".)

#### F4: "takes no keyword arguments" message of exception classes: wrong class name (UnicodeDecodeError subclasses; binascii.Error, binascii.Incomplete, locale.Error)
File: runtime/src/bytes.cpp `unicode_error_init` (line ~1672: `name + "() takes no keyword arguments"`); CPython uses `Py_TYPE(self)->tp_name`.
```python
class Sub(UnicodeDecodeError): pass
try: Sub(a=1)
except TypeError as e: print(e)
```
CPython: `Sub() takes no keyword arguments`; compiled: `UnicodeDecodeError() takes no keyword arguments`
(also for subclasses with their own `__new__`; p2 rows `Sub(UnicodeDecodeError)kw`, `SubN`, `SubNA`).
Second variant (p11 rows 2996, 4698, 4706): `binascii.Error(zz=1)`, `binascii.Incomplete(zz=1)`, `locale.Error(zz=1)`:
CPython `Error() takes no keyword arguments` / `Incomplete() ...` / `Error() ...` (tp_name of a heap type is the short name);
compiled `binascii.Error() takes no keyword arguments` / `binascii.Incomplete() ...` / `_locale.Error() ...` (subclasses of them agree).

#### F5: C types called with an unknown keyword and a missing required argument: CPython reports the missing argument, compiled the unknown keyword
Files: the constructors of os.stat_result & friends (structseq), time.struct_time, signal.struct_siginfo, typing.ParamSpec / ParamSpecArgs /
ParamSpecKwargs / TypeVarTuple / TypeAliasType, string.templatelib.Interpolation (runtime/src, the "got an unexpected keyword argument" check
runs before the required-argument check).
```python
import os, typing, string.templatelib as tl
for f in (lambda: os.stat_result(zz=1), lambda: typing.ParamSpec(zz=1), lambda: tl.Interpolation(zz=1)):
    try: f()
    except TypeError as e: print(e)
```
CPython: `structseq() missing required argument 'sequence' (pos 1)` / `paramspec() missing required argument 'name' (pos 1)` /
`Interpolation() missing required argument 'value' (pos 1)`. Compiled: `structseq() got an unexpected keyword argument 'zz'` /
`paramspec() ...` / `Interpolation() got an unexpected keyword argument 'zz'` (p11 rows 3335.., 3602, 3658, 3908-3988, 4695).

#### F6: `Template(**{})` (an empty keyword dict) is a TypeError in CPython, not compiled
template_new tests `kwds != NULL`, and a CALL_FUNCTION_EX with an empty dict passes a dict.
```python
from string.templatelib import Template
try: print(Template(**{}))
except TypeError as e: print(e)
```
CPython: `Template.__new__ only accepts *args arguments`; compiled: prints `Template(strings=('',), interpolations=())`
(p11 row `string.templatelib.Template0`, which calls `c(*args, **kw)` with empty kw). Every other C type in p2/p11 agreed on `**{}`.
Exotic.

### Probed and agreed
- p1 (about 100 rows): object.__init__/__new__ with positional/keyword extras on classes with __new__ only, __init__ only, both, neither,
  subclasses, __new__ assigned (lambda, object.__new__, staticmethod) and deleted after creation, __init__ assigned object.__init__ / deleted,
  renamed classes (int, list, object, type, range, generator, function, qualname changed), type()-made classes (also named like C types),
  metaclasses with __call__ / __new__, __slots__, multiple inheritance orders: all agree with CPython.
- p2 (about 1,600 rows): 100+ C types (int, str, tuple, list, dict, set, bytes, bytearray, float, complex, bool, exceptions incl. OSError,
  KeyError, StopIteration, SystemExit, ImportError, io classes, collections types, itertools, functools.partial, weakref, enum, abc, Decimal,
  Fraction, random.Random, builtin iterators/functions types, module, ...) base, Sub, Sub with __init__, with __new__ (not forwarding / forwarding args),
  called with 0, 1 positional, a keyword; object.__init__/object.__new__/T.__init__/T.__new__ direct: agree except F3 (slice0), F4, and the
  datetime/timedelta/date rows, which are D-20's Python implementations (not reported).
- p3: slices of list/str/bytes/tuple/bytearray/range with `__index__` objects (call order, raising, returning str/float/bool/int subclass/huge/nested),
  None, 1.5, strings, zero step, huge and sys.maxsize bounds; slice object attributes, repr, eq/ordering, hash, indices(), reduce, copy,
  keys of dict/tuple subscripts, identity of the stored start/stop/step: agree except F3.
- p7: rebinding len/str/repr/ascii/format/iter/set/frozenset/slice in the module and in `builtins` (E-06 start builtins) then running f-strings, comprehensions,
  `in {..}` literals, slices, `with`, zero-arg super, match (sequence/mapping/class patterns), t-strings; the same code first run inside __del__ and atexit at
  shutdown (sites first reached during teardown): agree (D8's intrinsic_call/build_slice).
- p8 (~700 rows): __new__ history on a base before/after subclass creation (assigned lambda / object.__new__ / staticmethod / classmethod / 5 / None / deleted), __init__ assigned,
  deleted, set to object.__init__, 7, None; program classes mixed with 15 C types in 8 MRO shapes called with 5 argument shapes; object.__init__ and T.__init__
  directly on ~28 instance kinds; super().__new__/__init__ forwarding; metaclass __call__/__new__; exception, dict, list, int, str, tuple, StringIO, BytesIO,
  IOBase/RawIOBase/TextIOBase/BufferedIOBase subclasses with their own __init__/__new__: all agree.
- p9: evaluation order of container/start/stop/step/value for get, set, del, augmented, chained, tuple-target, for-target, comprehension, genexp slices;
  finalizer order and re-entrancy (list mutated from __del__) during plain/extended slice get/set/delete; types of slices of list/tuple/str/bytes/bytearray subclasses: agree.
- p10: recursion depth (setrecursionlimit 3000, RecursionError) through slices, f-strings, `__index__` chains, `__format__`/`__str__`/`__iter__` self-reference,
  generators, match, comprehensions, set comprehensions: agree.
- p11 (582 classes of ~85 phase-1 modules, each called with (), (1), (zz=1) and subclassed, plus object.__init__ on an instance): only F4/F5/F6 and
  the datetime-based classes (D-20) differ; hashlib's sha3 (adaptation) also differs and is not reported; the loop stopped at modules/classes that stop by name
  (inspect, importlib.util, _threading_local.local, FrameLocalsProxy, typing._NamedTuple's eval, builtins.__build_class__).
- p4: extended slice assignment/deletion on list, list subclass, bytearray with sequences, generators, self, wrong sizes, zero step,
  huge bounds, wrong value types, memoryview slices, range slices, deque/dict with slices, slices as dict keys: agree except F1/F2.


## Area `decimal-re`

## R52 sonnet: decimal (B1) and re (D11) at 55e12aa

### Findings

#### F1: setting an unknown attribute on a decimal.Context has the generic "no __dict__" message

Commit/file: f10d44b/1eb88f0, runtime/prelude/_decimal.py `Context.__setattr__` (calls `object.__setattr__`).
CPython's Context has its own tp_setattro (context_setattr), so PyObject_GenericSetAttr gives the short message (the "and no __dict__ for setting new attributes" suffix is only added when tp_setattro is the generic one).

    import decimal
    cx = decimal.Context()
    try: cx.foo = 1
    except AttributeError as e: print(e)

CPython: `'decimal.Context' object has no attribute 'foo'`
Compiled: `'decimal.Context' object has no attribute 'foo' and no __dict__ for setting new attributes`


#### F2 (informational, core not decimal): `str * huge int` OverflowError message differs after the site's first run

Seen through decimal's `format()` fallback to _pydecimal, but reproducible with a plain loop. CPython 3.15.2's adaptive interpreter specialises the BINARY_OP after the first execution, and the message changes from the first to later runs. Bella always gives the first form.

    def f(n):
        try: return '0'*n
        except OverflowError as e: return str(e)
    for i in range(3): print(i, f(10**21))

CPython: run 0 `cannot fit 'int' into an index-sized integer`, runs 1.. `Python int too large to convert to C ssize_t`
Compiled: all runs `cannot fit 'int' into an index-sized integer` (r52/decimal-re/d3.py rows `fmt '1000000000000000000000'`, d9.py rows "format huge 12/15")

#### F3 (minor, resource): formatting a Decimal to a 10^9-character string raises MemoryError compiled where CPython succeeds (under `ulimit -v 4000000`)

Commit/file: f10d44b/1eb88f0, runtime/prelude/_decimal.py / decimal.cpp format path (the plain `"a" * 10**9` works compiled, so the extra memory is the formatting's own buffers).

    from decimal import Decimal
    print(len(format(Decimal("1"), "999999999")))
    print(len(format(Decimal("1e999999999"), "f")))

CPython (ulimit -v 4000000): `999999999` and `1000000000`
Compiled: `MemoryError` for both (r52/decimal-re/f17.py, d9.py rows "format huge 4/8"). A width of 4294967296 stops by name (`a str of more than 2**32 bytes`).

#### F4: bound methods of Decimal and Context have type `builtin_method` and `__doc__` None in CPython; compiled they are `builtin_function_or_method` with a docstring

Commit/file: f10d44b/1eb88f0, runtime/prelude/_decimal.py (methods CPython defines with METH_METHOD / `defining_class`: most of Decimal's and Context's methods, `from_float`, `from_number`, `__round__`, `__format__`, `__ceil__`, ...). Not in docs/deviations.toml (grep for builtin_method finds nothing).

    import decimal, types
    D = decimal.Decimal
    x = D(1).quantize
    print(type(x).__name__, type(x).__mro__, x.__doc__ is None, types.BuiltinMethodType is type(x))
    print(type(D.from_float).__name__, D.from_float.__doc__ is None, type(decimal.Context().add).__name__)

CPython: `builtin_method (<class 'builtin_method'>, <class 'builtin_function_or_method'>, <class 'object'>) True False` / `builtin_method True builtin_method`
Compiled: `builtin_function_or_method (<class 'builtin_function_or_method'>, <class 'object'>) False True` / `builtin_function_or_method False builtin_function_or_method`
(d12.py: 115 bound-method rows differ this way: 48 on Decimal instances, 65 on Context instances, from_float/from_number on the class. Unbound `D.quantize` is `method_descriptor` on both sides.) Methods that are plain METH_NOARGS/METH_VARARGS in C (e.g. `D(1).__abs__`... see d12.cp.out) stay `builtin_function_or_method` in both.

#### F5 (informational, core): `object().__doc__` and `object.__dict__['__doc__']` are the short text (`object.__doc__` itself is right)

    print(repr(object().__doc__))
    print(repr(object.__dict__['__doc__']))
    print(repr(object.__doc__))

CPython: all three `'The base class of the class hierarchy.\n\nWhen called, it accepts no arguments and returns a new featureless\ninstance that has no instance attributes and cannot be given any.\n'`
Compiled: lines 1 and 2 are `'The base class of the class hierarchy.'`, line 3 is the full text. (Seen in d12.py as the `__doc__` of `_MutableMapping__marker`, an `object()`.) Same for any instance of a class without a docstring: `class A: pass; A().__doc__` is None on both, so only the `object` entry itself is affected.

### Probed and agreed

Method: 30-odd programs under r52/decimal-re/ (d*.py decimal, r*.py re, f*.py minimisations), each diffed against CPython 3.15.2; hash-sensitive rows rerun with PYTHONHASHSEED=0 on both sides (note `-I` makes CPython ignore the variable, so use `-P`). Hash randomisation / ASLR artefacts (dict probe counts of address-hashed keys, statistics' coercion-error operand order, set order) were examined and are not findings.

decimal (all identical except F1, F3, F4 and the F2 message):
- Constructors from str/int/float/tuple/Fraction/bytes/subclasses, from_float/from_number, create_decimal(_from_float), all error messages and flags, FloatOperation trap in ctor/compare/arith.
- Arithmetic, every Context and Decimal method (positional and keyword forms, wrong-keyword messages), unary/binary/ternary, pow with modulus, fma, shift/rotate/logical, scaleb, rounding modes x to_integral*, quantize, normalize, sqrt/ln/log10/exp.
- Differential fuzz d10.py: 5 seeds x 15000 random (operand, context, op) rows incl. flags, traps (exception type + signal list), operator and conversion forms: byte-identical.
- NaN/sNaN/payloads/infinity, huge exponents (+-999999999999999999 limits), huge precision (MemoryError cases), tuple edge cases, signals as exceptions (args, MRO, docs), comparisons with int/float/Fraction/complex/str, hash (equal to int/float/Fraction hashes, sNaN TypeError), round()/int()/float()/index errors.
- Formatting: ~70 specs x 18 values (fill, align, sign, z, #, 0, grouping `,` `_`, `.prec`, e/E/f/F/g/G/%/n, deprecated N warning, non-ASCII fill, NUL fill, huge width/precision errors), locale-aware `n` under C, en_US/en_GB/en_DK/en_ZA locales.
- Contexts: Context() argument validation (every limit and type error), attribute set/delete messages (except F1), flags/traps signal-dict mapping behaviour, copy/deepcopy/__reduce__, IEEEContext, DefaultContext/BasicContext/ExtendedContext, setcontext/getcontext/localcontext (with kwargs, errors, nesting, exceptions), contextvars.Context.run, subclassing Decimal and Context (__new__/__init__/operators/__del__/__eq__/__hash__/str/repr, return types, from_float on a subclass).
- Release order: ~40 rows of Decimal/Context subclass `__del__` (temporaries, exceptions, localcontext, flags/traps dicts, argument objects held during failed calls, cycles with gc.collect, weakref callbacks): identical order.
- Tracebacks of failing decimal calls (frame names), recursion depth reached through Decimal operations under limits 50..1000, interplay with json/statistics/math/operator/itertools/bisect/struct/random/numbers/Fraction/%-formatting/f-strings.

re (all identical):
- r1: 190 pattern/subject pairs x match/search/fullmatch/findall/finditer/split/sub/subn (17k rows): quantifiers (greedy/lazy/possessive/atomic), groups, named groups, backrefs, conditionals, lookahead/lookbehind, flags (global, scoped, negated), unicode/ASCII/bytes classes, case-insensitive special cases, verbose, error messages (compile errors with position/lineno/colno).
- r5: single-character and empty patterns (22 patterns x 10 subjects x 11 pos/endpos shapes x all methods, ~17k rows), module-level functions with compiled patterns + flags, escape, purge, error class attributes, RegexFlag, Pattern/Match dir and dunder tables.
- r2/r3/r7: pos/endpos/count/maxsplit with ints, bools, big ints, __index__ objects (call logs), buffers (bytes/bytearray/memoryview, mutation during sub callbacks and while an iterator/scanner/match holds the buffer), str/bytes subclasses (returned types, identity of group(0)/string), template expansion (all escape forms and error messages), Match methods and their error messages, copy/deepcopy/pickle hooks, scanner/finditer protocol, group-name lookup through hash/eq of odd keys.
- r4: deep/large inputs (100k-char subjects with (a|b)*, (a*)*, lookbehind, 100k-literal patterns, 20000-deep nesting, 70000 groups, repeat limits 65535/2**32-1), compile errors for ~300 bad patterns (str and bytes), full-code-point scans of \w \d \s . and case-folding (re.I over ~85k combinations in 9 blocks), _sre helper functions and limits.
- r8/r9/gen.py: random mutation of compiled SRE code fed to `_sre.compile`: validator messages agree; for the validator-accepted corrupt programs, CPython itself segfaults or gives memory-dependent results (not compared).
- Warnings (FutureWarning for set operations, DeprecationWarning for positional count/maxsplit) agree on stderr.

