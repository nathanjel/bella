# Second review of asynchronous statements

Working tree against 159e554a. I read CLAUDE.md first and used the pinned 3.15.2 interpreter with seed zero. No network, Git writes or tracked edits. Files mentioned below are under val/a145 unless qualified. I started by copying the 24 review inputs and archiving the requested HEAD modules. The normal build and test wrappers use the machine's slots. To keep their writes here, env directs temporary files, caches and new build output here. hook/sitecustomize.py redirects the repository build directory. Existing keyed objects, preludes and runtime archives can be read through links.

**I would hold the step.** The original program-result failures are repaired. A new reduction reverses two acyclic finalizers in compiled code and eval2, and two loop probes still change control flow on the evaluators. See [ranked findings](#findings-in-order-of-importance).

## First review replay

The 24 files listed in `inputs` are unchanged copies. Their new CPython stdout also matches all 24 of the first review’s saved references. `run` saves stdout as .ref (CPython -P -s), .1, .2 and .c, plus separate status and diagnostics. h1 and h2 are the archived HEAD evaluators. The review inputs built with BELLA_ORACLE=off and BELLA_CHECK_LAYOUT=on. I compared whole streams and exit codes. A bang in summary logs marks a stdout difference. A star marks stderr. All C references use the local Python-3.15.2 source. I treated the two requested statements as in scope despite the older milestone table in section 3.

### 1. Acquisition order repaired

In `acquire.py`, `Source.__aiter__` returns a fresh End without `__anext__`. Both objects print from `__del__`. CPython, eval1, eval2 and compiled now print `drop source / drop result / TypeError`. When the source destructor installs `End.__anext__`, all print `drop source / pause / got 0 / drop result / else / StopIteration`. Python/bytecodes.c:1626–1638 closes the source before validating the result. The emitted call moves its argument into async_iter. For synchronous iteration the order is reversed by Objects/abstract.c:2825–2832 and Python/ceval.c:1157–1160.

### 2. Exit traceback repaired for both forms

In `mini.py`, E replaces `__traceback__` with a property returning None. The manager prints whether the passed traceback is None. All four print `exit E False / wait / StopIteration NoneType`. The control with injection prints `exit ValueError False / wait / GeneratorExit ValueError` on all four. The first line of `sync.py` is now `sync False` on all four, versus `sync True` on both HEAD evaluators. Python/codegen.c:5292–5298 and 5392–5395 share WITH_EXCEPT_START. Python/bytecodes.c:4168–4184 obtains the field through PyException_GetTraceback, Objects/exceptions.c:515–523. Neither operation should invoke the override.

### 3. Ordinary generator repaired

`sync.py` then catches F with a read-only `__context__` and yields again. CPython, both evaluators and compiled print `1 / 2` without invoking the property. HEAD eval1 agrees, HEAD eval2 prints `1 / context / context / 2`. The earlier eval1 AttributeError is absent on this newer base. The final plain await prints `wait / plain 27` on CPython and both evaluators (HEAD eval1 had 25). Compiled prints wait then explicitly stops 70 on tb_frame, E-02.

### 4. Exception chaining repaired

`edge.py` runs under a KeyError handler. CPython and all three legs print `TypeError TypeError TypeError / pause / ValueError NoneType NoneType / pause / StopAsyncIteration KeyError NoneType`. The first line gives the type, context and cause of conversion failure. Python/ceval.c:3570–3593 wraps conversion only. Python/bytecodes.c:1937–1945 restores an unmatched exception directly. `plain.py` gives `wait / GeneratorExit ValueError / wait / RuntimeError StopIteration / NoneType` on all four and both HEAD evaluators. Objects/genobject.c:656–668 and 719–725 delegate close before injecting GeneratorExit.

### 5. Awaiting assignment target repaired

All four agree on all six rows of `extra.py`, the three loop rows of `extra_for.py` and `control.py` (`key / 2 / done`, also both HEAD evaluators). On send the manager trace is `enter / key / store 2 2 / exit StopAsyncIteration / exit / tail / StopIteration`. The loop gives `next / key / store 2 2 / StopAsyncIteration`. The manager covers the store (Python/codegen.c:5247–5258). Loop exhaustion ends before the store (2196–2214, 2225–2229). The old standalone eval1 stop already disappeared on this base.

### 6. Inspection and diagnostics

`old.py` prints `() / 1 / StopIteration / StopIteration / 2 / StopIteration / RuntimeError` on CPython, compiled and both versions of eval1. Both versions of eval2 replace the first line with `('_l2_t1', '_l2_t2', '_l2_t3', '_l2_pending', '_l2_u', '_l2_saved')`. No new walker local. E-02 permits different ordering of non-parameter names, but these extra names remain a host limitation. The ordinary generator finally sees StopIteration on every current leg and both HEAD evaluators.

The separate line-number walk `lineno.py` matches CPython on eval2 and compiled. After driver line 41 the traces are 23/9 for enter, 25 for body, 23/12 for exit, 20/16 for next, with 44/29 at signal delivery. Eval1 now has the correct coroutine lines 23, 25, 23, 20 but also internal frames, including the adapter's `__anext__` at 795, and lacks those ordinary method frames. See `lineno.1` and the filtered `lines.1`. The latter reads tb_frame and is an E-02 control.

### Original large inputs

| File | Rows | CPython lines | Differing rows eval1 / eval2 / compiled |
|---|---:|---:|---|
| man | 1073 | 22289 | 0 / 0 / 0 |
| turn | 273 | 7913 | 0 / 0 / 0 |
| life | 12 | 234 | 0 / 0 / 0 |
| extra | 6 | 35 | 0 / 0 / 0 |
| extra_for | 3 | 13 | 0 / 0 / 0 |

All exit 0 with empty stderr. `first.summary` checks row counts and contents too. In `life` both turns agree including weak references, exception classes at destruction and iterator release before else. `acquire-now.cpp` line 536 passes std::move(t2). The field helper is visible in `mini-now.cpp` line 657 and `sync-now.cpp` line 228.

### Named stops

All nine `stop_*.py` idle paths print done on all four, exit 0. With argument go the two evaluators agree with each other on stdout and status. Below S abbreviates the printed StopIteration and D the printed done. Every compiled reached row stops 70. D-27 and D-28 concern diagnostics. E-02 covers code.replace. I did not count these outside-step boundaries as implementation failures.

| Probe | CPython | Eval1 and eval2 | Compiled |
|---|---|---|---|
| ag | before yield / S / D | before yield, 70 yield line 20 | same |
| over | before loop / before yield / 1 / S / D | before loop, 70 asynchronous generator line 23 | same |
| comp | pause / [3] / S / D | empty, 70 async comprehension line 18 | same |
| expr | pause / S / S / D | empty, 70 async generator expression line 19 | same |
| ait | 0 / D | match | empty, aiter |
| ane | pause / S / D | match | empty, anext |
| types | 4 / S / D | match | empty, code.replace |
| deleg | pause / S / D | empty, 70 types.coroutine line 8 | empty, code.replace |
| warn | D, RuntimeWarning | D, RuntimeWarning | empty, RuntimeWarning unawaited g |

In particular the loop refusal now names line 23 and the expression diagnostic distinguishes the generator expression. CPython's special async-generator branch is Python/ceval.c:3563–3565. The warning for an unstarted coroutine is Objects/genobject.c:141–147.

## Non-async emission

`emission.py base` and `emission.py tree` freshly called tools.emitted_text.emit with the same saved oracle inputs from val/w86/work/inputs. The base loaded HEAD source including validation from the archive, retaining repository paths for shared non-code inputs. No saved C++ used. Five byte-for-byte matches (bytes) in `emission.log` are C-2-01 (18992), C-2-04 (57947), C-2-08 (386444), C-3-01 (12768) and C-3-04 (21616). Two positive controls C-3-41 and C-3-61 do change. The latter loses line changes around the old getattr in addition to switching to exception_traceback_get. The repair account distinguishes non-async cases without with from those with it. These samples support that narrower claim. This measures text, not execution cost.

Compiled `lines.py` prints enter then stops 70 on tb_frame. `sig.py` matches on all four, printing signal, three copies of pause / handler / driver / E and done. This is delivery between sends (D-25), not timing inside the statement. In `mutations.log` I also reran a141's six deliberate plan mutations. All four missing fields or handler rows were rejected as InvalidControl, and both reordered units as InvalidUnit.

## Ordinary code

`syncgen.py` produces `ordinary.py` with no async syntax. Its 140 rows (2011 CPython lines) put an outer manager around a for and another manager inside, with tuple and subscript stores that may fail, a second for target, suppressed and unsuppressed errors, invalid acquisition, failing enter and exit, true, false and raising truth tests, break, continue, return, generator injection and close. Function, generator and class scopes are separate. Return occurs only where legal, with no transfer out of a finally (D-10). The whole comparisons are in `ord.log` and `ordinary.summary`. `rows` writes grouped differences. `synccheck` diagnoses them separately.

### Ordinary iterator held into else by eval1, also on HEAD

First part of `iteration.py`, also row iteration in `small.py`

```python
class I:
    def __iter__(self): return self
    def __next__(self): raise StopIteration
    def __del__(self): print('drop')
for x in I(): pass
else: print('else')
print('after')
```

CPython, eval2 and compiled print `drop / else / after`. Eval1 prints `else / drop / after`. Both evaluators give their respective results on HEAD too. Python/codegen.c:2175–2180 emits POP_ITER before else. Python/bytecodes.c:403–406 closes the iterator. Eval1's ordinary For keeps its local it while executing the else suite (pipeline/l1/eval1.py:1398–1419). This is an acyclic in-program release, outside D-04 and D-07.

The second part is the synchronous counterpart to acquire. An invalid result and source both print on death. Only source death installs `__next__`. CPython, both current evaluators and compiled print `result / source / type / end`. HEAD eval2 agrees. HEAD eval1 prints `result / type / source / end`. Installing `__next__` happens too late to rescue this loop, correctly. Thus ordinary code **did** change, in the intended direction, both here and on the traceback property above.

### Ordinary sweep totals

All six runs finished with status 0 and empty stderr. Eval2 and compiled matched every byte. Against CPython, eval1 had 71 differing rows in the saved run, HEAD eval1 97 and HEAD eval2 50. Directly comparing HEAD to this tree gave 78 changed rows for eval1 and 50 for eval2. A delayed destructor can land in a subsequent row so these counts are trace summaries, not defect counts. Deleting only the `drop it` lines for diagnosis removes every remaining current eval1 difference. On HEAD, additionally ignoring late `drop source` leaves 50 rows on each evaluator. These are all explained by the old extra property calls and wrong traceback boolean. I found no new ordinary-code regression in this sample. No HEAD binary was used.

## Generated async sweep

`sweepgen.py` expands `protocol.in` to `protocol.py`. I used a CPython discovery pass to freeze the number of suspension positions for each of 197 base rows. Each has a send run, then a fresh coroutine per position for KeyError, GeneratorExit, close, drop and StopAsyncIteration. The driver sends 7 after startup. On a RuntimeError from close it tries send again. I counted 705 reachable positions. The 22 paths without a suspension still get all drivers with an unreachable first injection. Total 3832 rows, 126429 CPython lines. The rows use single and two-item managers, four targets for both manager forms and loops (name, tuple, attribute, subscript with awaited key), nested loops and else, transfer, failing body and store, invalid protocols, missing and instance-only methods, descriptors including failing lookup, non-callables, conversion failures, immediate and second-step errors, two suspensions, throw recovery and replacement, and failing close. The iterator is held only by the statement. It and the token, separate await iterator, manager and target print on destruction. The unraisable hook prints only the exception class. A collection after a dropped suspension separates cyclic cleanup from events before the dropped marker. I removed an incidental reference cycle from the throwing delegate by clearing its argument in finally. I did not generalize from cyclic order (D-04), shutdown (D-07), local ordering (E-02), or the handled-exception allowances in D-65.

The default build and the BELLA_CHECK_LAYOUT=on build of the whole sweep have byte-identical emitted main C++ and identical full stdout, empty stderr and exit 0. This covers all 3832 rows with both settings. See `protocol-default.cpp`, `protocol-now.cpp`, `protocol.default`, `protocol.c` and `verify.log`. Untyped builds used BELLA_ORACLE=off. Disk checks in `disk` were all above threshold.

### Full lifetime traces

See [order.tsv](order.tsv) for **each** zero-based row with its parameters, suspension markers, finalizer order and driver outcome side by side for ref, 1, 2 and c. The original protocol.* streams also include conversions, sends, calls, exceptions and state probes. I compared those whole before isolating the finalizers (`protocol.summary`, `order.log`). All four exited 0 with empty stderr, the same count of every finalizer label, and the same sequence of every non-finalizer event. The additional focused probes below are separate programs.

| Statement | Rows | Eval1 different | Eval2 different | Compiled different |
|---|---:|---:|---:|---:|
| One manager | 1150 | 640 | 12 | 15 |
| Two managers | 1880 | 1126 | 12 | 69 |
| Loop | 802 | 366 | 0 | 0 |
| Total | 3832 | 2132 | 24 | 84 |

The 24 eval2 differences occur identically on compiled. They all concern missing or instance-only enter after binding a separate exit. The other 60 compiled differences **all** follow dropping the last coroutine reference when closing suspends a manager's exit. The traces are identical through the ignored RuntimeError and the dropped marker. Only the order during the ensuing gc.collect changes. For example, row 55 has manager, target, exit delegate on CPython and target, manager, exit delegate compiled. The suspended handler keeps GeneratorExit with a traceback into its own frame. I classified these as cyclic cleanup under D-04. Neither the order observed before collection nor the number of releases changed there. For eval1 a line from one coroutine can move into another row. Its 2132 differing rows include incidental later collection and local ordering, so this count overstates the number of distinct errors. Examples with a deterministic early boundary are below. The same D-04 and E-02 limits apply throughout.

Representative CPython orders follow. Each token dies after conversion and before the first delegate step when conversion succeeds. On normal completion the delegate dies before the target store or truth test. Python/bytecodes.c:1651–1655, 1709–1718 and 428–434 and Python/ceval.c:3584–3593 explain these boundaries. The table abbreviates those repeated token/delegate pairs. Eval2 and compiled agree on the listed rows. The last column says whether eval1's complete row also matched.

| Rows | Path | Reference order after acquisition | Eval1 |
|---|---|---|---|
| 0, 63 | Normal, return | exit call, manager death, exit token and delegate, result discarded without bool, finally, target death, done | both match |
| 16, 32 | Break, continue | same cleanup, continue overwrites the first value after the next enter delegate dies | delayed lines from other rows |
| 79, 95 | Suppress E or StopAsyncIteration | exit call, exit token and delegate, truth test, truth object death, manager death, finally, target death | delayed lines from other rows |
| 7, 10 | Close or drop at enter | enter delegate, manager, finally, closed or dropped | both match |
| 8 | Close in body | body delegate, exceptional exit, exit token, retry, exit delegate, truth test, truth object, manager, finally, target | match |
| 9, 12 | Close or drop inside normal exit | manager already gone, exit delegate, finally, target, closed or dropped | both match |
| 11 | Drop in body | body delegate, exceptional exit, exit token, ignored RuntimeError, dropped, manager, target, exit delegate during collection | target before manager |
| 3030, 3067 | Exhaustion, continue | source, first turn, first body, second turn, old target, second body, iterator, else, finally, last target | 3030 has displaced lines, 3067 matches |
| 3056, 3093 | Break, return | iterator, finally, target, done | both match |
| 3104 | Body error | iterator, finally, driver catches E, target | match |
| 3041, 3042, 3046, 3047 | Close or drop in advance or body | active delegate, iterator, finally, target if bound, closed or dropped | all match |

A final short `late.py` control in turns makes the StopAsyncIteration subclass and iterator both print on death. All four yield `stop- / iter- / else / done`. The expanded DECREF_INPUTS order is Python/generated_cases.c.h:5855–5864. For interrupted delegation see Objects/genobject.c:138–160, 493–539, 656–714 and Python/bytecodes.c:1960–1977. For suppression see Python/codegen.c:5173–5190, 5275–5298. Normal exit discards the result. Exceptional exit awaits before consulting it.

### Failed enter lookup reverses the manager and saved exit on eval2 and compiled

Reduced from protocol row 1087. The manager has no `__aenter__`. The descriptor returns a fresh object with no reference back to the manager. Its callability is immaterial because acquisition fails before exit can be called.

```python
class Exit:
    def __del__(self): print('exit')
class D:
    def __get__(self, obj, cls): return Exit()
class M:
    __aexit__ = D()
    def __del__(self): print('manager')
async def run():
    async with M(): pass
try: run().send(None)
except TypeError: print('async')
```

`handles.py` and row handles in `small.py` include a second synchronous variant. CPython and eval1 print `manager / exit / async`. Eval2 and compiled print `exit / manager / async`. With `__exit__` instead, CPython prints `manager / exit / sync`, eval1 prints `exit / sync / manager` in isolation, eval2 and compiled print `exit / manager / sync`. Both HEAD evaluators reproduce their respective synchronous discrepancy (`hand_sync.py`). The step extends an older issue to the new statement. No cycle, no program exit, no returning locals or handled-exception observation is necessary.

Python/codegen.c:5236–5240 and 5348–5352 place the manager for the second lookup above the saved exit. Objects/typeobject.c:3012–3017 leaves it there on a miss. Python/bytecodes.c:4133–4145 takes ERROR_NO_POP, then 6496–6511 pops top first. `small-now.cpp`:1219–1220 performs the second lookup. Its failure path releases t5 then clears _exit1 **before** _mgr0 at 1415–1422. The assignment sequence at 1251–1253 runs too late to impose the source expansion's order. This also happens with an instance-only enter. The successful lookup control in `missing.py` prints `gone / call / body / call / end` on all four.

### Eval1 also delays a manager returned from a local class factory

```python
class T:
    def __await__(self):
        if False:yield
        return True
def call(*args):
    print('call')
    return T()
class D:
    def __get__(self,o,c):return call
def make():
    class M:
        __aenter__=D()
        __aexit__=D()
        def __del__(self):print('gone')
    m=M()
    return m
async def f():
    async with make():print('body')
try:f().send(None)
except StopIteration:print('end')
```

In `isolated.py` both methods are descriptors returning the same free function. Neither retains the manager. The factory defines the class, binds `m = M()` and returns m. CPython, eval2 and compiled (row isolated in `small.py`) print `gone / call / body / call / end`, eval1 prints `call / body / call / end / gone` alone. This is observable before shutdown at the first call. Objects/typeobject.c:3024–3034 clears the last receiver when the descriptor has bound, before Python/codegen.c:5241 calls enter. A normal with through the same factory in `prior.py` already delays gone in HEAD eval1. The local class itself can be cyclic. The returned instance has no program reference from the class back to it. This is a separate host lifetime limitation from the reversal above.

### Eval1 delays the delegate on rethrow, including plain await

```python
class T:
    def __await__(self):
        return self
    def __next__(self):return 1
    def throw(self,e):
        try:raise e
        finally:del e
    def __del__(self):print('delegate')
class M:
    def __aenter__(self):return T()
    def __aexit__(self,*args):return T()
async def f():
    async with M():pass
async def g():
    await T()
def drive(c):
    print(c.send(None))
    try:c.throw(ValueError())
    except ValueError:print('caught')
    print('after')
for fn in (f,g):
    drive(fn())
    print('end')
```

`direct.py` has `T.__await__` return self, `__next__` return 1, `__del__` print delegate, and throw(self,e) execute `try: raise e` with `finally: del e`. It drives once with send(None), then throws ValueError, catches it and prints after outside the handler. For both awaiting enter and a plain await, CPython, eval2 and compiled print `1 / caught / delegate / after / end` per call. Eval1 prints `1 / caught / after / end` twice, then both delegate lines on the isolated run. In a larger run collection can interleave these lines with later rows. HEAD eval1 already delays the plain case in `prior.py`. Raising a fresh KeyError instead in `throwlife.py` agrees everywhere. Objects/genobject.c:689–714 releases the throw method and delegate, Python/bytecodes.c:1965–1977 propagates non-completion and 6496–6511 empties the stack. The delegate can remain in the exception traceback until the driver ends its handler. Python/codegen.c:2608 pops that handler. Clearing e avoids a user-created traceback cycle. The isolated boundary is reproducible even though the number of displaced lines in the sweep can vary.

### Eval2 treats a replacement builtin as the loop terminator

`replace.py` (row replace in `turns.py`) saves the original class before changing the builtins module. The reduction can use either exception.

```python
import builtins
end = StopAsyncIteration
class I:
    def __aiter__(self): return self
    def __anext__(self): raise end
async def f():
    async for x in I(): pass
    else: print('else')
try:
    builtins.StopAsyncIteration = ValueError
    f().send(None)
except BaseException as e: print(type(e).__name__)
finally: builtins.StopAsyncIteration = end
```

CPython, eval1 and compiled print `else / StopIteration`, eval2 prints `StopAsyncIteration`. Change raise end to raise ValueError and CPython, eval1 and compiled print `ValueError`, while eval2 prints `else / StopIteration`. Python/bytecodes.c:1934–1945 compares against PyExc_StopAsyncIteration. The generated G.Builtin lookup (pipeline/l2/lower.py:249–255) goes through pipeline/l2/eval2.py:223–224, 510–511, 1443 to getattr(builtins, name). E-06 excludes rebinding a module's `__builtins__`, whereas section 2 and the v0.67 change explicitly allow writing the builtins module's attributes. D-35 concerns `__import__` only.

### Both evaluators recheck a converted iterator after the token dies

`second.py`, row second in `turns.py`

```python
class D:
    def __next__(self): raise AssertionError
    def send(self, x):
        print('send', x)
        raise StopIteration(4)
class T:
    def __await__(self): return D()
    def __del__(self): del D.__next__
class I:
    def __aiter__(self): return self
    def __anext__(self): return T()
async def f():
    async for x in I():
        print('body', x)
        break
try: f().send(None)
except BaseException as e: print(type(e).__name__, type(e.__cause__).__name__)
```

CPython and compiled print `send None / body 4 / StopIteration NoneType`. Eval1 prints `TypeError TypeError` and eval2 `TypeError NoneType`. Objects/genobject.c:1260–1277 checks the returned iterator. Python/ceval.c:3584–3593 then decrefs the token and returns the converted iterator. Python/bytecodes.c:1709–1718 and Objects/abstract.c:2930–2952 dispatch to send(None) when the iterator check at SEND is now false. Both evaluators let host await validate the result of `_Ready.__await__` a second time after `del value` in pipeline/l1/eval1.py:673–706. Eval1's enclosing host async for wraps that second error. `revalidate.py` omits send. CPython and compiled get AttributeError on both the loop and plain await, and the evaluators agree only on plain await. D-49 and E-06 do not apply to this user class with a normal MRO.

### Two separate awaits in a native exit

`twice.py` adds 85 rows with async methods. After entering, the exit coroutine awaits first and second separately, testing handled-exception identity after each. I crossed normal, return, exit raises, suppress and decline with send and with throw, GeneratorExit, close and drop at each of enter, body, first exit await and second exit await. CPython, eval2 and layout-checked compiled match byte for byte (1135 lines). Eval1 matches 80. The other five are the drop-in-body path, one per mode. All show the ignored RuntimeError then dropped. During collection CPython, eval2 and compiled print manager, value, first token, while eval1 prints value, manager, first token. I treated that as D-04. All four finish successfully with empty stderr. On ordinary completion the manager survives both awaits in its method, then dies before after, finally and target death. See `twice.summary` and `twice.ref-1.diff`.

## Test runs

I ran the four requested pipeline modules together under val/wtest.py with its normal worker count. All 53 passed (`suite.log`). The separate val/wtest.py validation/tests run passed all 232 (`validate.log`). `checks` holds the commands and `checks.status` their exit codes. The separate early harness runs are saved as `*.early`. Under val/wcase.py the C-3-13 prefix passed 3/3, C-3-127_ and C-3-128_ passed 1/1 each. C-3-127, 128, 130 and 131 pass both evaluators.

The C-3-13 prefix includes `C-3-13_annotations_at_runtime.py`. Both evaluators fail this one in the group and **alone** with filter C-3-13_ (`alone.1.log`, `alone.2.log`). I compared stdout, stderr and exit status to HEAD directly too (`verify`). All three fields are unchanged on each evaluator. The file is absent from both evaluator baselines. Compiled passes, including the two STRING rows. This is separate from the step.

The first two Point lines, VALUE and FORWARDREF, match. For Point STRING CPython prints `{'x': 'int', 'y': 'float', 'tags': 'list[str]'}`. Eval1 stops with ValueError before that line, status 1. Eval2 exits 0 but includes lowered expressions such as `_l2_R.lcg(__classdict__, 'int')` in the strings, also for scale. This is a result difference, independent of D-08. Python/codegen.c:794–802 and 837–841 compile the original deferred annotation expressions. The STRING route is Python code in pinned annotationlib.py:1024–1032, calling the annotator. The full expected and actual traces are in the single-case logs.

## Reproduction

From the repository root, source `val/a145/env` first. The review directory is assigned to D. The build directory redirect expects the cached links already in this review directory. `run` launches the reference and evaluator programs without the build hook. The comparison scripts read the saved artifacts directly. The shorter controls are combined in `small.py` and `turns.py` to avoid individual builds.

```bash
.venv/bin/python val/a145/verify
.venv/bin/python val/a145/rows ordinary protocol twice
.venv/bin/python val/a145/lifetimes ref 1 2 c
.venv/bin/python val/a145/synccheck
```

To regenerate the main sweep, run `.venv/bin/python val/a145/sweepgen.py` followed by `.venv/bin/python val/a145/run ref,1,2 val/a145/protocol.py` and `bash val/a145/make val/a145/protocol.py`. The latter runs df, applies the threshold, calls val/wbuild.py with layout checks and runs the result. The second build used tag default with BELLA_ORACLE=off and the layout switch unset. The HEAD evaluators run with `.venv/bin/python val/a145/run h1,h2 val/a145/ordinary.py`. The original Git diff still compared byte-identical at the end of the review.

## Findings in order of importance

1. **Compiled and eval2 reverse two finalizers on failed enter lookup.** A separate exit descriptor result dies before the manager. This affects the new async statement and reproduces on the synchronous form. The existing layout checks accept the emitted cleanup order. See `handles.py` and `small-now.cpp`:1415–1422.
2. **Eval2 can swallow the wrong exception.** Replacing the builtins module's StopAsyncIteration changes whether ValueError escapes and whether else runs. See `replace.py`.
3. **Both evaluators can reject a valid turn.** When token destruction removes the returned iterator's next slot, CPython and compiled continue through send(None). Both evaluators raise TypeError. See `second.py`.
4. **Eval1 retains live objects too long.** The ordinary iterator into else, factory manager through the body, and delegate after the throw handler have older counterparts. See `iteration.py`, `isolated.py`, `direct.py`. No new no-async regression identified.
5. The remaining traceback inspection and evaluator annotation discrepancies are older limitations. The named stops, cyclic cleanup differences and D-08 wording are outside the ranked implementation defects.

## Limits

I sampled combinations of protocol and target shapes, then exercised every suspension discovered on each send path. I did not enumerate arbitrary sequences of repeated injections, test asynchronous OS signal arrival mid-operation, compare every builtin message, run the full project corpus, or measure instructions. I used archived HEAD evaluators and fresh emission from shared saved type inputs for the requested cost comparison. I did not build a HEAD runtime or infer runtime cost from equal C++ text. I did not test async generators beyond the requested refusal boundary. No tracked changes or Git state changes.
