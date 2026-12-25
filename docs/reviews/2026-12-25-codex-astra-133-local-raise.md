# A133 review of the local try status arm

**Verdict.** No switch-dependent mismatch found. Three differences from CPython reproduce with the switch off and appear outside the register. The checked plan mutations were all refused.

Read CLAUDE.md, the complete working diff and val/w66/design.md. This review uses the pinned Python locally, no network or checkout operations. The worktree already contains the implementation and untracked author tests. Files here are reviewer outputs.

## Order to check

1. Evaluate operands, including cause expressions and callbacks, once in source order. The new helper can replace a successful read too. Check negative adjustment, identity and sharing, descriptor errors versus final absence, and hash/equality reentry.
2. Normalize the raised object before the cause. Failures during construction, a bad cause, or callbacks still throw. Check cause replacement and suppression, implicit context and cycle breaking, then PyError ownership while helper references are released.
3. On failure a read assigns an empty Ref before jumping. A throw skips assignment. The destination must be empty. Check lexical destruction in reverse order, views, older temporaries, owners held by the error, finalizers and weak callbacks. They should see the prior handled error. A goto does not increment uncaught_exceptions. Check for intervening frame or stack guards and reentry during destruction.
4. The fallback catch now saves the carrier by exception_ptr, then ends before handling. Check address, lifetime, recorded marker and pending-error restoration across nested calls, handlers and bare raises.
5. Arrival should record the original failing line once, before clearing hidden stores and setting the else flag, then install Handling. Check when the traceback first becomes visible to destructors and matchers, including reused traceback chains.
6. Evaluate match expressions at their own line under the new exception. Check rebinding, tuple validation, errors during matching, target binding and deletion, restoration on return, loop exits and new raises.
7. No match now moves the prepared error into a throw or rethrows a saved carrier. Check no duplicate chain or frame, bare-raise marker, outer cleanup and propagation. On normal completion and handled exit the status scope ends before else. Verify both copies of enclosing finally and surrounding loops, handlers and with.

## Plan and measurement results

* Ran val/wtest.py validation/tests/test_control_plan.py validation/tests/test_unit_plan.py -k local_status. Six passed (test.log). mutate.py uses production plans() on return c(a(), b(), a[b].x). The checked subscript is at 8 with owners (5,4,3,2,1). Moving it to the real getattr statement at 11, dropping owner 1, and changing its kind to getattr separately all raised InvalidControl for the operation, occurrence or owners. See mutate.log.
* measure.py ran each of the author's two retained cli_tricky_check binaries once under Valgrind 3.28.1 Callgrind, full process, no preload, no toggles or dumps before throws. Both matched recorded stdout, stderr and exit 1. counts.py sums incoming calls to the exact __cxa_throw symbol from callgrind_annotate --inclusive=yes --tree=both --threshold=100 --auto=no. Initial throws were exactly 266 off and 121 on, as reported. Instructions were 213,681,930 off and 207,439,366 on, saving 6,242,564 (2.921%). The author measured 213,674,974 and 207,492,585, saving 6,182,389 (2.893%). The direction and scale reproduce. The instruction counts differ by +6,956 and -53,219 respectively. This spot check used the retained binaries and measured instruction counts only.

## Initial paired runs

All review probe builds use env.sh and pair.sh (frame.sh allows exit 70). localbuild.py redirects only pipeline.build.BUILD into this directory, reusing a private copy of existing keyed build inputs, then runs the supplied val/wbuild.py with its normal slot. Both switches use BELLA_ORACLE=off, BELLA_CHECK_LAYOUT=on and PYTHONHASHSEED=0. Python bytecode writing is disabled and temp files are local. Checked df -h before builds and guarded against less than 70 GiB.

* events.py agreed in full. Retained traceback line [31] stayed stable. Raising the stored exception again prepended 38, and a new object with with_traceback(tb) gave [38,31] too. Constructor failure, invalid value/cause, suppressed context, repeated use, exception finalization, nested sys.exc_info and sys.exception, GC and weak callbacks during unwinding all matched. SIGUSR1 from `__hash__` raised InterruptedError with [80,67,71] under RuntimeError. The outer handler, else and finally all restored correctly. deep at recursion limit 50 gave (48,1) for the nested list miss. See events.ref, events.off and events.on.
* boundary.py has module and class handlers, generator suspension, bare except, except*, own finally, and intervening with, if and loop. CPython, off and on agreed. cmp of its two complete .cpp files succeeded, no LocalRaise anywhere.
* frame.py directly tested the requested frame read after preserving tb. CPython printed 3 then 7. Both builds printed 3 and stopped at tb.tb_frame with exit 70 and the same E-02 diagnostic. This is excluded frame introspection under E-02. tb_lineno and tb_next remain testable and are used throughout. No tb_lasti probe.

## Finding 1 · Traceback recorded too late for a live temporary

Reduced file arrival.py, with the original line numbers preserved here.

```python
error = KeyError()

class Watch:
    def __del__(self):
        print(error.__traceback__.tb_lineno)

class Obj:
    def __getitem__(self, k):
        raise error

def f():
    try:
        print(Watch(), Obj()[0])
    except KeyError:
        print(error.__traceback__.tb_lineno)
f()
```

CPython and L2 print 13 then 13. Off and on print 9 then 13. This is an older difference. The direct subscript uses a user method, so this is a real throw on either setting. The retained object is observable to the older temporary before handler matching. CPython Python/bytecodes.c:6473 calls PyTraceBack_Here before exception_unwind pops the remaining stack. In arrival-off.cpp, t2 (Watch) dies when the C++ try body unwinds, before frame.arrived in the catch. runtime/src/core.cpp:1755 adds the frame there. This is separate from traceback source text (D-06), a line with no source location, or finalization of a handler name (D-65).

The variant arrival2.py raises the same saved error from a key's `__hash__` inside an outer LookupError handler. Watch clears the traceback after reading it. CPython and L2 print `del [26, 19] LookupError LookupError` then `catch [] KeyError LookupError`. Off and on print `del [19] LookupError LookupError` then `catch [26] KeyError LookupError`. Thus the handler can see an entry the finalizer meant to remove. The handled exception and context are right.

## Finding 2 · AttributeError metadata after a property read specializes

The first off-mode sweep showed 555 mismatches in scope.py, all case 106. Reduced file property.py.

```python
class C:
    @property
    def x(self):
        raise AttributeError

def f(o):
    try:
        o.x
    except AttributeError as e:
        print(e.name, e.obj is o)

f(C())
f(C())
```

CPython prints `x True` then `None False`. Off, on and L2 print `x True` twice, an older difference. Python/bytecodes.c:2841 and :3056 show the generic read versus LOAD_ATTR_PROPERTY, which pushes the getter frame directly. On the plain instance path runtime/src/ops.cpp getattr_site applies attribute_error_context after a descriptor throws. D-44 covers super(), absent here. D-60 covers lifetime of a getter argument, not .name and .obj. D-08 specifically preserves structured attributes.

## Finding 3 · Reversed finalizers when cause validation fails

Reduced file cause.py.

```python
class E(Exception):
    def __del__(self):
        print('exc')
class Bad:
    def __del__(self):
        print('cause')
def f():
    try:
        raise E() from Bad()
    except TypeError:
        print('caught')
f()
```

CPython prints `exc`, `cause`, `caught` on separate lines. Off, on and L2 print `cause`, `exc`, `caught`. This is an older difference. CPython Python/ceval.h:609–612 releases value before cause on the do_raise error exit. Bella's normalizer raises TypeError before status preparation. Its extra reference to E disappears, but the statement still owns both temporaries. cause-on.cpp:193–201 declares t1 (E) before t2 (Bad), so C++ unwinds Bad first. This happens before the handler, with no cycle, no program exit and no except-as name. I found no register entry covering it.

## Generated sweep protocol

gen.py writes scope.py, nested.py, other.py and forms.py. Each case runs as one line including row coordinates and ordered structured events. The shared read expression evaluates a subscript then an attribute, using a known hit for the other operand. Separate direct statements raise a class or an instance from a class. A read success goes to else. No comparison filters or edits the program output. compare.py reports whole-line mismatches, and audit.py also classifies them after comparing the complete streams.

* Cases 0–63 are str, list, tuple and str subclass with positions 0, -1, -3, -4, 3, booleans, huge positive and negative integers, successful, out-of-range and raising `__index__`, reverse, empty and zero-step slices, and a tuple. Cases 64–76 are dict hits and misses including a tuple whose KeyError args and key identity are recorded. Cases 77–80 cover raising or mutating hash and equality, logging calls and dict state. Cases 81–97 cover `__missing__`, OrderedDict, defaultdict, MappingProxyType, frozendict and custom `__getitem__` raising IndexError and KeyError subclasses. Cases 98–107 cover functions, instances, module, classes, hook and properties. Cases 108–111 cover raise and cause. IndexError is compared by class.
* Forms 0–7 use a class, tuple, rebound local (changed inside try), raising match expression, BaseException, named handler, matching second clause and unmatched chain. For compactness the matrix uses two clauses with dynamic targets. forms.py also emits separate literal clause spellings including a malformed tuple and single-clause misses. Actions 0–5 are fallthrough, return, break, continue, bare raise and raising EOFError from the caught exception. Handlers and matchers observe the active exception, traceback chain, context, cause and suppression. After fallthrough the code reads a surviving local and checks deletion of the as target. Life 0–3 uses no, one, two with weakrefs, or two without weakrefs of the older temporary operands. forms.py also tests an actual temporary key held alive by KeyError.
* The 12 contexts cover a function without a loop, loop, method, enclosing a lambda, outer try with else and with or without finally, with, outer handler, both paths through a finally, generator, module and class body. Omit break and continue without a loop and return outside functions. An initial generator version tried exits leaving a finally. Bella refused at D-10 as registered (sweep.log). The final version loops inside finally and omits that return. The generator suspension is outside its inner try in the product and inside in boundary.py.

## Text comparison

baseline.py installs the existing val/w66/text.py Original loader in a fresh process. It reads the pre-change Python modules using git show HEAD and emits the same source, filename and namespace as the actual off builds. No checkout or stash. Six byte comparisons passed, including absence of LocalRaise, with sizes recorded in baseline.log. The files are boundary, events, frame, property, cause and scope. This tests the main emitted units, not binary identity of the runtime, which shares the extracted builders. For each reduced mismatch the previous text or the unchanged code path also explains why switching off already shows it.

textcheck.py independently emits in both modes with layout validation. The columns in textcheck.log after the filename give text equality followed by counts of LocalRaise, status subscript, getattr, raise_type and propagate. scope has 12 regions. nested has 19 including both copies of the inner tries in finally and the qualifying outer explicit raise. other has zero and equal text.

## Reading the generated paths

In the emitted scopes a successful read keeps its result and falls through the next statement. For a prepared failure the immediate branch leaves the scope of the temporary Refs. For an ordinary throw the same destructor sequence precedes status.caught. Arrival, the handled exception guard, the dynamic matcher and handler exits are then shared. No guard testing uncaught_exceptions was between the selected sites and that label in the inspected text. The unmatched branch calls propagate. The slow path keeps the saved native carrier, while the prepared path moves the value with its recorded marker. The chains printed on exit, including through enclosing finally copies, test for a new frame where there should be none. The older discrepancy in finding 1 is in when the first frame becomes visible, before the two paths rejoin.

## Whole-output results

| Program | Generated rows | CPython vs off | CPython vs on | Off vs on | On status scopes |
|---|---:|---:|---:|---:|---:|
| scope.py | 78,848 | 555 | 555 | 0 | 12 |
| nested.py | 103,936 | 768 | 768 | 0 | 19 |
| other.py | 57,344 | 339 | 339 | 0 | 0 |
| forms.py | 11,664 | 0 | 0 | 0 | 10 |
| Total | 251,792 | 1,662 | 1,662 | 0 | 41 |

All four runs on each leg exited zero with empty stderr. The two additional output lines in forms.py, showing retention and release of the temporary dict key, also match. All 1,662 mismatches are case 106. After comparing the original bytes, audit.py verified that only the property metadata differs on those rows. This includes 339 rows in excluded shapes where the two entire emitted units are identical. These shapes preserve the existing difference from CPython. Off-mode grep found no LocalRaise in any of the 11 emitted review programs. All 11 off/on pairs had identical stdout and stderr, with the same exit status.

The .ref, .off, .on, stderr files, logs, emitted text and paired executables remain beside the sources. The temporary private compiler cache was removed after verification. To repeat from the repository root, run `.venv/bin/python -B val/a133/gen.py`, then `bash val/a133/pair.sh val/a133/{scope,nested,other,forms}.py` and `.venv/bin/python -B val/a133/audit.py`. The redirected cache can start empty. The frame exclusion uses frame.sh. The HEAD comparison is `source val/a133/env.sh` followed by `.venv/bin/python val/a133/baseline.py boundary events frame property cause scope`. The measurement scripts use the same sourced environment. The build wrapper waits for a slot.

## Ranked findings and limits

1. **Late traceback insertion** (arrival.py, arrival2.py). Older. A finalizer can observe the wrong line and a handler can regain a frame explicitly cleared before matching. L2 agrees with CPython.
2. **Property AttributeError fields** (property.py). Older. A repeated ordinary read can change a handler's decision based on name or receiver identity. Both builds and L2 keep the first answer. This is the only discrepancy in the generated product.
3. **Invalid cause destruction order** (cause.py). Older. Both builds and L2 reverse the two observable releases before catching TypeError.

I would keep these three open as conformance issues. No new status-arm defect or accepted mutation emerged. This is finite evidence. “Older” follows the requested criterion that off already differs. I compared the prior emitter directly but did not rebuild the prior runtime. I did not run the entire corpus or CI, query the network, test other targets or measure wall time. The probes are untyped with layout checking. The matrix shares dynamic clause syntax and tests literal spellings separately. It omits exits invalid for the context and D-10 exits from finally. Frame introspection stopped at E-02. I did not test bytecode offsets, arbitrary asynchronous signal timing, every recursion depth, or all possible plan edits.
