# A172 • asynchronous generator hooks

Review of acce4729 against e260671e, CPython 3.15.2. Offline, single thread. All generated work, including compiler caches, is isolated here. The two trees were archive extracts, using the worktree interpreter and worker slot coordination. I removed both extracts, build caches and executables after verification. The probes, emitted main units, comparison outputs, selected annotation rows and counts remain.

## Scope of the patch

Only `sys:get_asyncgen_hooks` and `sys:set_asyncgen_hooks` of the four removed baseline names implement this step. builtins:aiter and builtins:anext were already readable. The exclusions test moves both sys names from a milestone stop to a positive read and extends its input with readable names absent from the baseline. This keeps both builtins in the test. The code:replace and `frame:__doc__` values are unchanged. `refusal.py` and `put.py` independently confirmed the two named stops with no stdout and exit 70 on the parent. Thus the compiled hook probes test new behavior. The no-setter controls below run on both trees.

**Result.** No new discrepancy in compiled hook behavior in the tests below. The principal user-visible difference is an older L1 error after cyclic resurrection. The new model can also partially update its roots when a callable exposes an active class property.

## Older evaluator finding • resurrected frame loses its argument on L1

Minimal reproduction in `rescue.py` (outputs below).

```python
import gc,sys
saved=[]
sys.set_asyncgen_hooks(finalizer=saved.append)
async def gen(box):
    try:
        yield 1
    finally:
        print(len(box))
box=[]
g=gen(box)
box.append(g)
try: g.__anext__().send(None)
except StopIteration: pass
del box,g
gc.collect()
try: saved.pop().aclose().send(None)
except BaseException as e: print(type(e).__name__)
```

CPython, L2 and HEAD compiled print `1` then `StopIteration`. L1 prints only `UnboundLocalError`. Both evaluator results reproduce on e260671e. No ordering between peers can justify losing a live local. Objects/genobject.c:108–135 calls the cached hook and returns. Python/gc.c:1566–1580 checks resurrection before clearing the remaining garbage. The surviving frame should still hold its argument. L1's private `_ResumeLocals.__del__` (pipeline/l1/eval1.py:389–395) pops the bindings during finalization, before that check. This is separate from the indirect routes in RL-1583–1587.

## Exit on the hosted legs

I reproduced both strict expected failures. In `exit0.py` (the step's six child rows), CPython emits 33 lines and each evaluator emits 30. Both omit exactly `original reset` in module and root, and `finally` in none. Each reproduces atexit, cycle and reset. All child statuses are 0, with empty stderr. D-07 allows timing and order latitude subject to the availability of globals, plus consequences for weak callbacks. It does not excuse losing these finalizations. The parent evaluators gave exactly the same 30 lines each.

## Model and sources

Python/sysmodule.c:1439–1493 parses two optional objects and checks finalizer before firstiter. It commits neither on a bad value. Python/ceval.c:2572–2608 replaces the finalizer and then the firstiter at the setter's direction, each through Py_XSETREF. An omitted slot stays put. An explicit None clears it. E-03 excludes audits and the corresponding rollback path. The model's two stores in refmodel/objects.py:2988–3004 and the runtime in runtime/src/call.cpp:1660–1692 follow this order. The generator owns the cached finalizer, independently of the two roots. Compare Objects/genobject.c:1654,1669–1702,206–232 to the model's `_init_hooks`, dealloc and finalizer-before-frame release tuple, and runtime/src/core.cpp:672, call.cpp:2020–2031 and generator.cpp:1078. Reentry sees initialization already committed. The initialization mark survives a raised exception.

One limit of the existing model, outside its None-returning callback annotation, is observable in `model.py` versus `sample.py`. A firstiter clears both hooks and returns an object with a destructor. Both model revisions print `del result` before `del first` because they discard the result inside the try and drop the counted firstiter in the finally. CPython, both evaluators and the compiled program print `del first`, `del result`, `dropping`, `cached`, `del last`, `del frame`. The C explicitly decrefs firstiter before its result (1692–1698). The runtime explicitly releases firstiter first too. This model limitation predates the setter change.

Selftests with seeds 172, 970 and 3152 all passed. The names checker matched 13,118 names. C-9-29 gave the recorded 55 lines on CPython and both evaluators. The compiled wcase run passed 1/1. The requested wtest run exited 0 with 158 passes and two strict expected failures. The wmake object-test target passed. Lockstep compared 3,000 operations without cycles and 3,022 with cycles. ASan/UBSan runs compared 1,020 and 1,042 respectively. The reentrancy and hidden-state diffs also passed. See gates.status and objects.log.

## Model-only finding • a callable with an active `__class__` property

`check.py` is the CPython probe. `modelcheck.py` substitutes the model's setter and roots.

```python
import sys
class Hook:
    @property
    def __class__(self): raise AssertionError
    def __call__(self,g): pass
x=Hook()
try: sys.set_asyncgen_hooks(x,len)
except BaseException as e: print(type(e).__name__)
h=sys.get_asyncgen_hooks()
print(h.firstiter is x,h.finalizer is len)
```

CPython, L1, L2 and HEAD compiled print `True True`. The current model prints `AssertionError` then `False True`, the parent model `AssertionError` then `False False`. Python/sysmodule.c:1451–1487 checks callability and stores the objects. Objects/object.c:2179–2186 consults tp_call directly. Neither consults the instance's `__class__`. The new model’s `isinstance(firstiter, _Unset)` can execute that property after publishing the finalizer. The older model already consulted it in `_counted` via incref, before either write. The spurious exception is older, the partial update is new. The hook itself returns None, as required by the model’s annotation.

## Differential probes

I ran the reference first with hash seed 0, -P and -s. `run.py` compares stdout, stderr and status. Bare .ref, .l1, .l2, .now and .before suffixes are stdout. The programs use their own suspension tokens and synchronous send drivers. No event loop installs hooks for them. The case and two performance inputs are reruns of existing sources. I used the worker scripts in the archive copies and seeded the content-addressed caches from the worktree.

I also ran the exclusions test's actual read program (`read.py`) under CPython. Both changed sys rows printed `start` then `read builtin_function_or_method`, as did builtins:aiter and builtins:anext. Every new expectation is CPython's own. The extra iteration over missing READS keys preserves coverage after removal. The unchanged code:replace has the same output and `frame:__doc__` prints `read NoneType` after start.

### Public surface

`surface.py` produced 62 lines on CPython and identical output on both evaluators and compiled. The getter and setter each have their sys name as both name and qualname, module sys and a docstring. Their text signatures are `($module, /)` and None respectively. Positional or keyword input to the getter, excess or unknown setter arguments, duplication and invalid first, last or both give TypeError. In each failing setter row the previous len and abs survive. Positional, mixed, reversed keyword, empty, omitted and None writes matched. The first hook can be a function, bound method, builtin, class, partial, callable instance or instance with a descriptor for `__call__`, and so can the finalizer. The descriptor fires at invocation only. Objects/object.c:2179 checks the call slot.

The result is a fresh tuple subtype called `asyncgen_hooks`, module builtins, absent from both builtins and sys. Its empty repr is `asyncgen_hooks(firstiter=None, finalizer=None)`. Field, sequence and unnamed counts are 2, 2, 0. Indexing, reversed slicing, iteration, unpacking, length, tuple equality and hashes, reduction to (type, ((first, last), {})), shallow and deep copy and field replacement worked. Construction allows arbitrary pairs, rejects lengths 0, 1, 3 with TypeError and subclassing raises TypeError. See Python/sysmodule.c:1417–1436,1511–1535,4126–4129 and Objects/structseq.c:132–150,167–244,274–387,576–595. Replacement releases the old finalizer with the old firstiter still visible, then the old firstiter with both cleared. In the reentrant row the old finalizer sets (id, abs), the outer firstiter write wins and the result is (None, abs). Freeing a retained getter snapshot releases firstiter then finalizer.

### First use

`start.py` gave 484 identical lines on CPython, both evaluators and HEAD compiled. Ten routes cross discard, normal drive, ValueError, BaseException, nested drive, nested close and replacement. For __anext__, asend(None), asend(1), athrow(KeyError) and aclose, the trace begins `aiter True / first True AGEN_CREATED / made` even on discard. The first True compares the argument with the actual generator. A discarded fresh driver then warns RuntimeWarning and dropping the generator calls the cached finalizer in AGEN_CREATED. On drive the five outcomes are item 1, item 1, TypeError, KeyError and completion with None. The last two leave no pending finalization. A throwing firstiter raises from the method, with no driver, no repeat on retry and the old finalizer still installed. Nested drive gets item 1 before the outer driver exists. A nested close can finish the generator there. The hook selected is the one installed at first use, independent of creation and subsequent replacement.

aiter alone did nothing to the hooks. Both forms of anext triggered them immediately. Creating a consumer coroutine did nothing until the driver entered async for. There is no yield from in an async generator. Delegation here is to an awaitable via await, or one can forward items by async for and yield. Objects/genobject.c:1669–1752 makes the mark, stores the strong reference and calls firstiter before allocating a driver. The deprecated athrow form warns before this and athrow arity is checked after it.

RL-1583–1587 concern older evaluator routes and metadata. No extra discrepancy appeared through the partial and type descriptor calls in this probe.

### Generated lifetime sweep

`matrix.py` generates 7 × 5 × 10 × 3 × 5 = 5,250 rows in one process per leg. Hook settings are both, finalizer only, self-replacement, firstiter raising KeyboardInterrupt, reset, neither and firstiter only. Each first method is attempted and the resulting driver abandoned before independently reaching the drop state. States are created after first use, one yield, two yields, body token, finally token on exhaustion, finally token during aclose, a close that would suspend, exhausted, closed, and a pending undriven close. Routes are last reference, self-cycle and cycle with another destructor. Actions are discard, raise SystemExit, save and drop again, save for later aclose, and drive close inside the callback. Inactive combinations are controls. Output preserves reference-count order and uses sorted event sets with counts for collections. The first and second drops are separate observations.

L1 matched 5,050 rows. All 200 differences were `UnboundLocalError` on delayed close after cyclic resurrection (five cached settings × five methods × one/two/ignore/pending × two cyclic routes). The minimized example above reads the retained box instead of the sweep's stage parameter.

CPython clears both weakrefs before a last-reference callback to the finalizer. In cyclic collection the callback weakref is dead, the plain one still resolves and survives resurrection. A fresh weakref dies on redrop. No automatic second finalizer runs. Objects/object.c:579–607 and Python/gc.c:1046–1072,1557–1580 explain the one-shot behavior. Objects/genobject.c:108–160,1912–1937,2320–2357 distinguishes a finished frame, a started close and merely making the close driver. The last still hands off. An unfinished generator at a body or normal finally token still hands off with ag_running true. With aclose already running it skips the cached hook. Raising in the hook yields SystemExit as both exception classes, a traceback and `u.object is None` (Python/errors.c:1782–1789 passes NULL). D-06 and D-28 concern displayed reports. These checks use the hook data directly.

Compiled and L2 matched CPython byte for byte on all 5,250 rows, exit 0 with empty stderr. The equality includes the secondary close, redrop and callback counts.

### Abandoned drivers and controls

The 40-row `abandon.py` and 40-row `nohook.py` pair crosses all five driver forms, unused or driven to a token, last reference or driver cycle, warnings shown or turned into errors. Both evaluators and HEAD compiled matched. Unused drivers warn RuntimeWarning (unraisable RuntimeWarning under the error filter), then the generator is handed off. Already driven send/throw drivers leave it running at the token without that warning. A started aclose is different, with no handoff. Without hooks a synchronous close reaching another token reports unraisable RuntimeError. See Objects/genobject.c:2094–2100,2528–2535 and the fallback at 149–157. In `plain.py` the 150 no-setter rows cover all first methods, states and routes. The initial unused driver warns in every row, pending close adds one warning, and attempting synchronous cleanup that suspends adds the RuntimeError report. The parent and HEAD compiled outputs of plain and nohook each match CPython row by row (150 + 40), including warning and error-filter outcomes. Both programs also have identical emitted C++ on the two trees. The suite's unused row drops a generator without even creating a driver and sees neither hook.

`key.py` is the known general call stop of RL-1561/1564. With a str subclass as keyword and equality raising LookupError, CPython and both evaluators print `LookupError` then `True` (Python/getargs.c:1825–1834 does a dict lookup). Compiled stops at the keyword subclass by name with status 70. The older tree stops sooner on the setter's name. The keyword stop is in the pre-existing general call code, outside the setter's own argument processing. D-39 concerns non-strings.

`extra.py` matches all four ways (36 lines). For a specific raised LookupError, the exception value is the same instance, the traceback is its own traceback and the report object is None. A descriptor that fails binding gives KeyError. A missing or None call implementation gives TypeError. A callback can drive aclose through a cleanup token and completion. Explicitly invoking `__del__` then dropping the resurrected object gives a second call, distinct from automatic finalization's one-shot mark. For ordinary callables, the current model and runtime agree with the C on the newly modeled store order and ownership. I found no case where the runtime copied a model error in this rule.

D-08 leaves built-in wording free. No wording-only difference surfaced in the step's own exact comparisons.

## Shutdown observations

`exit.py` compares full streams and wait status with a new process per row. All six print `main` and `exit False`, exit 0 and have empty stderr. The table gives subsequent child lines in order. The saved print is flushed. A saved os.write records lines even after print falls silent. The import is an actual import statement for sys. The cached hook calls the saved original function at the end. CPython and compiled agree on the entire 48-line parent trace. Compiled also matched the step's 33-line trace.

| Row | CPython and compiled | L1 and L2 | D-07 |
| --- | --- | --- | --- |
| Drop from atexit | early, set, printed, imported, original | same | no difference |
| Module global | late, reset, TypeError, original | no further lines | missing callback outside D-07 |
| Unreachable cycle | late, set, printed, ImportError, original | same | no difference |
| Only firstiter retains it | late, reset, TypeError, original | no further lines | missing callback outside D-07 |
| Reset by atexit, then cycle collected | late, reset, printed, ImportError, original | same | no difference |
| Module global without cached hook | cleanup | no further lines | missing finally outside D-07 |

The TypeError and ImportError are from import. A late successful call to the original is independently visible. See Python/pylifecycle.c:2300,2418–2419,2480–2484,1893–1991,2116 and Python/pystate.c:1851–1852. The exit handlers precede finalizing, then collection precedes module teardown. Thread-state clear releases firstiter then finalizer. The table's set/reset describes the live finalizer root at the callback, separate from the generator's own reference.

## Cost when no hook is set

I rebuilt the same small, items and send sources used by the step plus ordinary.py (one next then drop) and coro.py (drive once to return). BELLA_ORACLE was off. All five main-module outputs compared equal with cmp. The equal byte counts were 1,355 print-only, 11,883 async for, 10,786 asend, 3,773 ordinary generator and 5,055 coroutine. The print-only executable went from 45,554,680 to 45,564,048 bytes, up 9,368 or 0.0206%.

All instruction figures are Callgrind Ir, whole process or exclusive self counts from callgrind_annotate, with --vgdb=no. A method count excludes instructions in callees. Inlining can move instructions into or out of this count.

| One-shot control | Before | HEAD | Difference |
| --- | ---: | ---: | ---: |
| ordinary process | 28,382,523 | 28,514,807 | +132,284 |
| make_generator | 32 | 32 | 0 |
| next_slot | 19 | 19 | 0 |
| resume | 41 | 41 | 0 |
| gen_die, suspended | 67 | 76 | +9 |
| coroutine process | 28,434,890 | 28,565,554 | +130,664 |
| make_coroutine | 38 | 38 | 0 |
| coro_send_m | 33 | 34 | +1 |
| coro_send | 47 | 47 | 0 |
| resume | 45 | 45 | 0 |
| gen_die, finished | 39 | 45 | +6 |

Neither control initializes hooks or gains a finalizer pointer. The initialized bit shares the existing flag byte, and only AsyncGenerator adds a Ref (runtime.hpp:2459–2467,2495–2499). They still pay some shared costs. Runtime setup now creates the type and functions, and shared destruction distinguishes an asynchronous generator (generator.cpp:380,1078,1083). The one-instruction self increase in coro_send_m accompanies inlining of the argument-check name string in the generated machine code. Neither resume path has the new initialized-bit test.

### The 200,000-item runs

Both builds printed 199999 in both programs. The async for loop makes 200,001 next calls including exhaustion. The send loop awaits 200,000 asend(None) drivers and drops the generator suspended. The repeat used the same two async for binaries. “Saved” below is my separate annotation of the step's original profiles, included to explain the sign change.

| Process Ir | Before | HEAD | Change | Percent |
| --- | ---: | ---: | ---: | ---: |
| async for | 10,428,873,843 | 10,421,305,445 | −7,568,398 | −0.07257% |
| async for repeat | 10,428,212,736 | 10,432,775,330 | +4,562,594 | +0.04375% |
| async for saved | 10,405,756,030 | 10,426,093,745 | +20,337,715 | +0.19545% |
| asend | 10,613,498,500 | 10,601,300,237 | −12,198,263 | −0.11493% |

| Exclusive Ir, including cold clones | async for before | async for HEAD | asend before | asend HEAD |
| --- | ---: | ---: | ---: | ---: |
| anext_slot or asend_m respectively | 8,000,040 | 9,400,050 | 13,200,000 | 13,600,003 |
| init_asyncgen_hooks | 0 | 25 | 0 | 25 |
| async_drive | 21,600,103 | 21,600,103 | 21,599,998 | 21,599,998 |
| async_await | 5,000,025 | 5,000,025 | 5,000,000 | 5,000,000 |
| async_next_next | 2,800,014 | 2,800,014 | 2,800,000 | 2,800,000 |
| asend_die | 8,200,041 | 9,000,045 | 8,200,000 | 9,000,000 |
| gen_die | 78 | 103 | 110 | 141 |
| stream resume | 32,000,258 | 32,000,258 | 32,000,097 | 32,000,097 |
| consumer resume | 19,400,323 | 19,400,323 | 36,800,264 | 36,800,264 |

In both methods disassembly shows one testb of bit 1 and one conditional jump to initialization. After the first call the main path does no hook retrieval. asend_m grows by 400,003 instructions (two per driver plus three). anext_slot grows by 1,400,010 (seven per driver plus three), including an inlined reference increment check. Out-of-line incref(Obj) drops by 1,598,539 in that process. The driver's asend_die also costs four more self instructions per driver. Neither the generated bodies nor the driver stepping counts explain the whole-process swing.

`_Unwind_Find_FDE` alone grows by 32,601,188 instructions for async for in all three pairs, and by 32,600,973 for asend. The symbols beginning `mi_` or `_mi_` together **fall** by 28,274,063 in my first async for pair, by 26,719,832 on repeat and by 33,615,569 for asend. In the step's saved async for pair they **rise** by 185,973. That single group accounts for a swing of 28,460,036 between the saved and first measured deltas. The two exception-field accessors together fall by 7,800,039 in the first pair and stay flat in the repeat. These are counts at the symbols, not a causal attribution to a hook lookup. The saved +0.195% describes that run. The repeats show why this percentage is unreliable as an estimate of per-item overhead. See metrics.txt for counts and the .ann excerpts for the individual symbols.

## Findings in order of importance

1. **Older, L1.** A generator saved by its cached finalizer during cyclic collection loses live locals. The resulting UnboundLocalError changes cleanup behavior in 200 rows. L2 and the compiled runtime agree with CPython.
2. **Step, reference model only.** An active `__class__` property on a valid firstiter can leave just the new finalizer installed. The unwanted property access existed before the change. The partial write is new. All three program legs agree with CPython.

**New compiled findings — none.** The two hosted exit failures are confirmed older expected failures. The older model's result-release order outside its None-returning callback contract and the known general keyword stop are documented above.

## What I did not get to

No requested in-scope run was left outstanding. I used one thread and excluded audit dispatch, ag_frame, async generator expressions and eager async comprehensions as requested. I did not run the network-dependent nightly lookup or the full repository suite. The instruction counts measure these binaries and inputs. They do not establish a general throughput change.
