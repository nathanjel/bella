# A134 • independent review of C-3-127

Reviewed the uncommitted changes against d91f08f13bd5c1051fe864b2f09540ee813d53a5.
Reference is .venv/bin/python 3.15.2 -P -s, PYTHONHASHSEED=0. No network or nightly lookup.
Started with 94G free. All review products were written here. Paths below
are relative to val/a134 unless qualified. The checked replay uses val/base71.zip read-only.

## Findings as reproduced

The small .py files here are executable reductions. Output lines below are separated by /.
Compiled reproductions are grouped in minis.py (individual argv branches) and edges.py.
Where the grouped probe observes full state instead of the boolean, both are given.
For the earlier evaluators I extracted Python sources with git show HEAD:<file> (before)
and used the unchanged runtime prelude. No checkout or index operation.

### F1 • L1 keeps the failed coroutine itself alive with its traceback

```python
import weakref
async def f(): raise ValueError
c=f()
r=weakref.ref(c)
try: c.send(None)
except ValueError as e: held=e
del c
print(r() is None)
del held
print(r() is None)
```

held.py prints True / True on CPython, L2 and C++ (minis.py held), False / True on L1. The weak callback
in life2.py fires after releasing the arguments instead of at del c. Keeping just the
traceback reproduces that shift too. This is observable without inspecting any frame.
Newly reachable in this step. HEAD refused a drive on both evaluators, and stopped
at the call in compiled code (HEAD pipeline/l4/frames.py).

### F2 • L1 callback retains even an unrelated argument

```python
import weakref
class T: pass
def watch(obj):
    return weakref.ref(obj,lambda w: print('weak'))
r=watch(T())
print(r() is None)
```

weak.py prints weak / True on CPython, L2 and C++ (minis.py weak), False on L1, including HEAD L1.
The lambda never reads obj. HEAD's make_function retains the entire closure Scope.
This confounds lifetime tests using a local callback, including life.py, so I repeated
them with a module-level callback in life2.py.

### F3 • The ordinary L1 raise path changed observably, toward CPython

```python
class E(Exception):
    def __del__(self): print('drop')
def f(): raise E()
try: f()
except E: pass
print('after')
```

sync.py prints drop / after on CPython, both evaluators and C++ (minis.py sync). HEAD L1 prints after / drop,
HEAD L2 drop / after. The step deletes exc and cause from the interpreter helpers on
exceptional exit. This is a fix but rules out a blanket assertion that ordinary
function behaviour is identical.

### F4 • No host warning for a global kept until shutdown

```python
async def f(): pass
c=f()
print('end',flush=True)
```

exit.py prints end on CPython and both evaluators, all status 0. Only CPython adds
RuntimeWarning at `<sys>:0` for f never awaited. Both HEAD evaluators also lack the
warning. The binary (minis.py exit) prints end, exits 70 and emits F5's unnumbered
diagnostic. HEAD compiled code stopped earlier at f(). An explicit del is different (below).

### F5 • Compiled unawaited stop loses previous stdout and has no location

```python
async def f(): pass
c=f()
print('before')
del c
print('after')
```

With redirected streams, unused.py prints before / after and issues RuntimeWarning
on CPython (line 4), L1 (eval1.py:910) and L2 (eval2.py:177), status 0.
The compiled minis.py unused branch (del on line 6) exits 70 with **empty stdout**.
Its entire stderr is `bella: not implemented: RuntimeWarning: coroutine was never awaited`.
This correctly names the stop but drops output that precedes the stop. With an explicit
flush, life.py drop preserves before drop / weak c. runtime/src/generator.cpp unawaited()
flushes only C stderr before std::_Exit. The normal refusal path in call.cpp also flushes
the program's stdout. New compiled path in this step. HEAD evaluators also warn at their
implementation lines and continue, HEAD compiled code had no successful f() here.

### F6 • Finalisers on return see a still-running coroutine on both evaluators

```python
class T:
    def __del__(self): print(c.cr_running)
async def f(x): pass
c=f(T())
try: c.send(None)
except StopIteration: pass
```

dying.py prints False on CPython, True on L1 and L2. The corresponding edges.py probe
prints the full state for a local and an argument. Both are CORO_CLOSED on CPython
and C++, and CORO_RUNNING on the evaluators. Closing before entry gives CORO_CLOSED on all.
The evaluators release body locals inside the call to run, while the host async wrapper
is still executing. New observation, HEAD refused the drive.

### F7 • Throwing an instance delays death on L1, pre-existing

```python
import weakref
async def f(): pass
c=f()
r=weakref.ref(c)
try: c.throw(ValueError())
except ValueError: pass
del c
print(r() is None)
```

thrown.py prints True on CPython, L2 and C++ (edges.py), False on L1. Identical results on the two
HEAD evaluators because throwing before entry bypasses even the old refusal body.
Replacing async def with a regular generator gives the same split (basethrow.py).
This differs from F1 because no error is deliberately kept.

## Validation

Ran .venv/bin/python -m pytest -q -p no:cacheprovider validation/tests/test_async_passes.py
validation/tests/test_{control,unit}_plan.py refmodel/tests/test_coroutine.py -k 'async or coroutine'
with BELLA_CHECK_LAYOUT=on. All 18 passed (tests.log). In mutate.py, pair builds a real
async def delayed(a,b) with x = a + b then return x. The unmodified control plan passes.
Three independent edits each raised InvalidControl (mutate.log).

| Edit | Validator diagnosis |
|---|---|
| Reverse the two bound arguments | bind before frame, closure and parameter cells |
| Deliver the return before clearing the frame | frame arrival or StopIteration value |
| Remove uncaught conversion from the escape row | escaping hidden values and PEP 479 |

## Traces and method

All builds used val/wbuild.py via build.py with val.slots, a private BUILD directory,
a private staging directory and existing content-keyed cache hits. The b script checks
free space, uses BELLA_CHECK_LAYOUT=on and uses BELLA_ORACLE=off except for the typed
loop. The run script stores stdout, stderr and status separately, e.g. gen.cpp,
gen.cpp.err, gen.cpp.status for the executable and gen-rev.cpp for its translation.
All status comparisons below are from running the program, separate from build notes.

* gen.py generates the empty word and all 8 + 64 + 512 + 4096 nonempty words for
  each of six functions, 28,086 fresh objects and 108,336 operations. In order 0–7
  mean send(None), send(1), throw(E), throw(E()), throw(E,E(7),actual traceback),
  close, __next__ of the await iterator, and del. For nonterminal deletion the await
  iterator is the owner, and only a weakref restores the binding. Cleanup closes a
  surviving fresh object. Records include every requested state field at creation
  and after each operation, renamed repr prefix, exception and cause classes,
  StopIteration.value, and warning category. All four streams matched byte for byte
  (136,422 lines, 17,790,204 bytes each, 13,542 DeprecationWarning rows, status 0,
  empty stderr). The six bodies return a tuple, raise E, raise StopIteration, raise
  GeneratorExit, return None or protect pass with except BaseException.
* endgen.py generates last.py to separately delete the **last** owner after every
  prefix without a previous del through length three. Death ends that object's
  sequence. Of 2,400 runs, 2,376 have entered or closed. CPython, L2 and C++ agree
  throughout (11,520 lines). L1 gives 780 delayed deaths, including F7. The 24
  remaining prefixes (only rejected send(1), zero to three times, on six bodies)
  run separately with argv 0 through 23. Every reference and host trace ends in
  gone True RuntimeWarning, every binary stops 70 with F5's stderr and empty stdout.
* functions.py gives identical 34-line stdout, exit 0 and no stderr on all four.
  Four invalid calls catch TypeError at call time without entering the body or
  warning. Positional-only, ordinary, positional and keyword variadics, required
  and defaulted keyword-only, and a once-created mutable default all work. The
  positional-only name can also enter **kw. Signature after two calls shows
  (a: int, /, b=[0, 1], *xs, k, z=2, **kw) -> int. The annotation function runs
  once on first read and typing.get_type_hints resolves both hints. Masked flags
  are 128 and co_varnames is ('a', 'b', 'k', 'z', 'xs', 'kw', 'local').
  isawaitable and Coroutine / Awaitable / Generator give True True True False.
  Method, staticmethod, classmethod, partial, wraps decorator and async property
  all bind. The synchronous wrapper reports False for iscoroutinefunction, the
  other four report True. A nested closure updates both nonlocal and global
  (5 / 7 / 12). Returning another coroutine recursively reaches end. Running
  state reads True False CORO_RUNNING None and three reentries give ValueError.
  minis.py metadata also checks captured parameters, comprehension locals, doc,
  type construction and subclass rejection, and StopAsyncIteration in a finally.
  All agree. badlambda.py (`f = async lambda: 1`) fails parsing on line 1.
  CPython exits 1 with SyntaxError, both evaluators reject syntax with 70, and
  build.to_cpp raises SyntaxError before emission. No executable can be run.
* In life2.py the 68-line reference and L2 and C++ streams agree. Close releases
  b then a. Return releases y,x,b,a before the caller sees 3. Each drop precedes
  its weak callback. With a held exception or just its traceback, the coroutine's
  weak callback runs at del and the four owners wait for held.clear(), in that
  order. L1 differs only at those two callbacks (F1). In the collected cycle, y,b,a
  die on return, then gc.collect() runs weak c, weak x, drop x in order. With the
  capturing callback in life.py L2 and compiled still match CPython. L1 instead
  delays all 18 token drops to shutdown and misses the callbacks (F2). In freshcycle
  mode CPython and L2 report weak loop and warn during collection then print end.
  C++ reaches weak loop and stops 70. L1 retains the cycle and misses the warning.
  In exit mode CPython prints end / drop a / drop b and warns, both hosts print
  those lines silently and C++ prints end before stopping 70.

Compiled edges.py matches the complete 15-line reference. In particular the two
F7 probes both print True, and the F6 probe prints fresh CORO_CLOSED / local
CORO_CLOSED / arg CORO_CLOSED. Also matched on all legs were the four exception
classes thrown into a fresh frame, failed name assignments and deletes, and a
nested coroutine returned from another coroutine.

## Stops

stops.py writes eight separate programs. No argument leaves the definition unused.
Every one prints defined, empty stderr, status 0 on all four. With argv live, every
reference prints defined / made / entered / done, status 0. Every L1, L2 and C++
run prints defined / made / entered and exits 70. All three give exactly
`bella: refused: NAME (line 10) is [P2+]` on stderr. check.py asserts both streams
and statuses for all 64 executions. The build notes were checked separately. check.log records the comparisons.

| Program | Line 10 | NAME on L1, L2, C++ |
|---|---|---|
| wait.py | await helper() | await |
| afor.py | async for x in A(): pass | async for |
| awith.py | async with A(): pass | async with |
| alist.py | [x async for x in A()] | async comprehension |
| aset.py | {x async for x in A()} | async comprehension |
| adict.py | {x:x async for x in A()} | async comprehension |
| agen.py | (x async for x in A()) | async comprehension |
| ayield.py | yield 42, driven by c.__anext__().send(None) | yield |

These are intentional boundaries. HEAD skipped lowering async bodies and stopped
on drive in the evaluators or on call in the binary. Its comprehension transformer
could reject an async comprehension even earlier. The explicit fresh drop is F5.
Two scratch shell invocations (wait and life2) reported a shell parse error **after**
successful linking when I changed the batch script. I ran both binaries directly
through run afterwards. wait.log and life2.cpp.status record the results.

## Ordinary code measurements

Replayed with BELLA_CHECK_LAYOUT=on BELLA_JOBS=4 make emitted-text
ARCHIVE=val/base71.zip ACTION=replay PY=.venv/bin/python. Expected make status 2,
830 entries and five archive differences (replay.log). The only additions were
C-3-127 inputs and C++, with async defs at lines 12, 16, 22. The only replacements
were C-3-24 (fetch, 79), C-3-46 (co and ag, 42 and 46), and C-7-101 (coro, 103).
Each is a case with an async def. No ordinary translation changed in the archive.
C-3-14 remains a recorded refusal.

PYTHONPATH=$PWD .venv/bin/python val/a134/ten.py used tools.emitted_text.emit again
with the saved oracle bytes, asserted the sources contain no async and compared
the C++ bytes directly. ten.log includes sizes and digests. All ten equal.

| Feature | Case numbers |
|---|---|
| Generators | C-3-15, C-3-41, C-3-75 |
| try | C-2-10, C-3-16, C-3-28 |
| Classes | C-3-27, C-3-55 |
| Comprehensions | C-3-100, C-6-45 |

### F8 • Same generator size and text, exact Ir total does not reproduce

Copied val/w71/size.cpp and loop.py. g++ -std=c++26 -Iruntime/include gives
sizeof(bella::Generator) = 232, as reported. loop-rev.cpp compares identical to
both saved C++ files. The program defines numbers() yielding i over range(100000)
and prints sum(numbers()). CPython, L1, L2 and the compiled program print
4999950000. Measured inclusive Ir using Valgrind 3.28.1 Callgrind, seed 0.
original.log re-reads both original profiles, measure reruns both saved binaries
and the fresh build. The fresh binary gave the same counts twice.

| Metric | Saved off | Saved on | Rerun off | Rerun on | Rebuilt |
|---|---:|---:|---:|---:|---:|
| sum_impl | 52,303,764 | 52,303,685 | 52,303,764 | 52,303,699 | 52,303,827 |
| gen_next | 41,402,623 | 41,402,558 | 41,402,623 | 41,402,558 | 41,402,700 |
| resume | 38,002,558 | 38,002,493 | 38,002,558 | 38,002,493 | 38,002,635 |
| f_numbers_resume | 28,602,294 | 28,602,229 | 28,602,294 | 28,602,229 | 28,602,371 |
| Process | 102,013,890 | 102,085,167 | 102,026,651 | 102,042,067 | 102,076,392 |

The rebuilt sum is 142 instructions above the reported on result and 63 above
the saved off result. In rev-tree vs on-tree, the extra 142 inside f_numbers_resume
are exactly its **one** call to iter (267 vs 125). The sum's own single iter costs
896 vs 910. The 100,001 calls each to the frame destructor, range for_next,
uncaught_exceptions and gen_raise_pending have identical costs. No evidence of
a per-item slowdown. Even the saved binary's sum varies on replay. The saved
profiles support the author's numbers, but I cannot attribute the new absolute
difference to the patch alone.

## What changed on each path

The design promises call-time binding with delayed body execution. L1 loans a
native async function per site, moves values to a lexical Scope and executes L1.
L2 uses the same public wrapper but runs its generated synchronous body inside it.
CPython supplies protocol, warning and wrapper metadata to both. C++ binds into
persistent generator storage at the factory, arms the warning after binding and
runs case zero on drive. No value suspension. It owns wrapper lifetime, exception
transfer, close and finalization. I compared those claims with the actual diff,
the host traces and Objects/genobject.c (gen_finalize, gen_clear_frame, gen_throw,
gen_send_ex2 and the wrapper). F1–F8 qualify the claims.

Here are the shared paths. The archive comparison covers emitted text, while the
runtime and evaluators also need independent checks. No claim of equivalence for
all Python programs follows from a corpus replay.

| File under pipeline/ | Effect on ordinary functions and generators |
|---|---|
| l1/grammar.py | Documentation only. |
| l1/frontend.py | New visitors target async statements and expressions. Only async generator bodies set the new yield guard. A normal def already lowered its body. |
| l1/eval1.py | Native async code cache is guarded by kind. Normal calls now share execute_body, still returning a generator before that point. Raise cleanup changes ordinary timing, F3. |
| l2/grammar.py | resumes is true for generator and the two async kinds. On ordinary code it reduces to the old generator test. |
| l2/views.py | The extra exclusion is redundant for the existing function/lambda whitelist. |
| l2/bound.py | Of the seven valid kinds, module/class handling is unchanged, function/lambda/generator retain proofs, only the async kinds are excluded. |
| l2/wf.py | New rejection of raw yield operations applies only to async kinds. |
| l2/eval2.py | The wrapper and signature transfer are kind-specific. Existing generator hidden argument rule is unchanged. All translated handlers now propagate Refused and finally checks for Refused. A regular Python exception still runs the original path, a refusal can now bypass it. |
| l4/layout.py | Generator identity slots, persistent local ordering and no truth temporaries remain. Ordinary slot reuse and truth eligibility remain. |
| l4/frames.py | Generator still uses make and static frame, ordinary binding unchanged. A supplied refusal now also appears on generator resume, see below. |
| l4/joins.py | Global targets, method targets and typed bodies already required function. The added exclusion cannot alter those candidates. |
| l4/control.py | Same range and double whitelists. Old generator test expands to resumes for loop exits, polling, machine and fallthrough. The generator still gets make, frame and stop/propagate/none. |
| l4/unit.py | Generator sequence eligibility is removed earlier, but backend/sequence_end.py:47 already rejected all except function/lambda. No old certificate lost. |
| backend/cpp.py | The kind still renders generator in both comments. Only new actions read the captured code. make_generator and static FrameGuard spelling stay the same. Only coroutine sets Created after bind. |
| build.py | Added diagnostics scan gated by async in source, no emitter change. |

A narrow exception to text invariance is reproducible with refuse.py. Passing
`refuse=(('g','block-me'),)` to build.to_cpp for `def g(): yield 1` now emits
`throw rt::NotImplemented("block-me");` on resume. HEAD emitted no such line
(refuse.log). This is a compiler policy input, with no change in any archived
ordinary case. No program executed in this comparison.

| Validator under validation/ | Independent check and scope |
|---|---|
| layout.py | Replays generator persistence for all three kinds and now demands identity slots, already produced for ordinary generators. |
| control.py | Rebuilds expected non-native loop exits, ABI, factory, entry, finish and zero suspension. Old generator edges remain, malformed resume ABI is rejected more strictly. |
| body.py | Additional machine and no-points test only for async kinds. |
| joins.py | Strengthens direct targets to require an existing ordinary function body. Producer already restricts direct calls. |
| unit.py | Independently reconstructs frame kind and factory, including the refusal caveat, verifies emitted async body and mirrors reduced sequence eligibility. Existing non-async body checks remain. |

| Runtime or model file | Evidence and ordinary impact |
|---|---|
| refmodel/objects.py | Adds a separate factory for the one-edge driver and reverse-release frame. No previous model path called it. |
| runtime/include/bella/object.hpp | Adds tags before KindCount, keeping old tag numbers. |
| runtime/include/bella/runtime.hpp | Adds type pointers, factories and a distinct AsyncDriver. No extra Generator field, measured above. |
| runtime/src/generator.cpp | gen_next unchanged. Error, reuse, repr, throw, StopIteration translation and warning branches distinguish the new tag. Generator still has its own descriptors and gen_finalize. The loop profile checks the shared fast path. |
| runtime/src/core.cpp | Adds startup classes and dispatch slots. Existing generator destroyer and traversal keep the same functions. Driver visits its owner once. Startup work changes. |
| runtime/src/call.cpp | Adds refusal intrinsic and identifies its exception for stderr in callbacks, finalisers and run_program. Other NotImplemented retains its existing prefix. |
| runtime/src/imports.cpp | Replaces two placeholder type exports. GeneratorType is unchanged. Even ordinary code inspecting coroutine classes can see new descriptors. |
| runtime/src/types.cpp | New cr_code/ag_code descriptors and actual async size receivers. Existing gi_code and generator size registration remain. |
| runtime/src/sizes.cpp | New driver case and two more labels on the existing generator formula. Same slots, ints, errors and handled vectors counted. |

The remaining diff edits tests. test_l1_forms moves the refusal to await,
test_l2_resolve removes async skips and the two plan test modules add mutations.
The new case, expected data, test_async_define rows, model test and pass tests
are inputs and checks, outside normal execution.

## Findings in order of importance

1. **F5, new compiled stop.** A never-started drop discards earlier buffered
   stdout and supplies no source line. The diagnostic names the warning and
   the exit status is correct.
2. **F6, both evaluators.** Argument and local finalisers on return see the
   wrong running state. This is visible through supported attributes.
3. **F1, L1.** A retained exception or traceback delays the coroutine's own
   weak callback. CPython keeps the frame's contents alive independently.
4. **F2 and F7, pre-existing L1.** Local callbacks can prevent collection,
   and throwing an exception instance can retain a coroutine after deletion.
   The final-deletion trace counts 780 mismatches, all weak liveness.
5. **F4, pre-existing on both hosts.** A global fresh coroutine misses its
   exit warning. Explicit deletion without a retaining callback does warn.
6. **F8, measurement caveat.** The new run misses the stated exact instruction
   count. The profile localises the resume difference to one iterator creation.
7. **F3 and the generator refusal policy.** Ordinary L1 exception release now
   agrees with CPython. Explicitly refused generators now emit a stop. Neither
   is a regression found in the ordinary archived cases.

## What I did not get to

I did not rebuild the entire HEAD runtime. Pre-step compiled behaviour outside
the saved loop, archive, and statically clear call refusal is **not checked before**.
I did not establish the underlying reason for the one-time iterator cost changing.
I did not run full CI, targets or unrelated test suites, or exercise suspended
execution, frame internals, origins or a complete async generator protocol.
No network, checkout, stash, commit, tracked-file edit or baseline update.
