# Plan E review

I used the worktree's CPython 3.15.2 with `.venv/bin/python -P`. These are reference observations and a static review of unbuilt code. No assertion about CPython internals relies on a remembered source listing. The tests distinguish observable effects, not invisible reads or instruction sequences. I exclude registered differences in D-01 through D-59.

## 1. Binding

### Ownership depends on the caller

`val/p_calls.py` records each last release as a minus sign and the object's name. Its first rows printed

```text
plain a/b -b mid -a end
alias same/same mid end outside -same
method r/x -r m -x end
bound r/x m -x end outside -r
instance i/x end -x -i
static -x end
class T -x end
partial p/x mid end -x -p
partial0 a/b mid end -b -a
```

A direct call can lose either fresh argument inside the callee. Keeping both until the call returns would move both deaths past end. A named alias survives both deletions. Direct method syntax can release even the receiver inside the method. A saved bound method holds the receiver, while its fresh argument still dies inside. Calling an instance keeps both objects through end. Even an empty partial can keep both arguments through end. Class and static methods release the explicit argument inside. Preserve the per-slot transfer decision, including slot zero. Arity alone says nothing about who holds the arguments. These rows are useful controls on the caller too.

### Other callers, cells and width

The remaining caller and width probes in `val/p_calls.py` printed

```text
map u end -u v end -v
sorted u end v end -v -u
reduce u/v end -v -u -sum
filter u end -u v end -v
max u end v end -u -v
descriptor get d -d end
cell c -c end
clone a/b -b mid -a end
star s/t -t mid -s end
keyword a/b -b mid -a end
64 -hi -lo end
released -held
65 -hi -lo end
released -held
edge30 -hi -lo end
edge31 -hi -lo end
```

All five C callers retain inputs through callback completion. The iterator yields fresh objects, so stealing a borrowed reference could show up immediately. Sorted retains the items through both keys, max releases the old winner first, and reduce releases both inputs before its result dies. The descriptor returns a plain function. Capturing a parameter and then deleting it empties the cell while the reader still exists. A FunctionType copy using the original globals behaves like the original. The temporary tuple must be gone by the deletions on the star path. The keyword row is another fallback control. All four widths agree on deletion order. edge30 emits invoke_moving with mask 0x20000001 and edge31 emits call_ex with 0x1. In the emitted C++ the 64 and 65 calls go through `call_ex(..., 0x1)` with a handed tuple, so these rows do **not** exercise bit 63. Test that bit directly in a runtime test if wanted.

### Mutable metadata and errors

`val/p_defaults.py` prints a direct two-argument call followed by calls with zero through three positional arguments and three calls with one positional plus respectively a and b, b alone, or k. Here T abbreviates the printed TypeError.

```text
original 33 [T, 35, 33, T, T, 38, T]
long 33 [88, 38, 33, T, T, 38, T]
copy 33 [T, 39, 33, T, T, 38, T]
foreign 1023 [T, T, 1023, T, T, 1028, T]
cleared 33 [T, T, 33, T, T, 38, T]
replaced 33 [56, 36, 33, T, T, 38, T]
kw 123
compare k
kw 723
required TypeError
swap TypeError
swapped 823 [846, 826, 823, T, T, 828, 926]
unary TypeError copy 33
during 823
```

Even a too-long tuple subclass with a raising length override causes no observable length call. Its trailing entries supply missing values. An extra keyword-default dictionary on the plain function has no observable effect. The colliding key comparison becomes visible when a keyword-only default is actually needed. Two positional arguments alone cannot qualify such code. Missing, excess and invalid keyword calls must stay on the general path. A clone's globals and defaults are its own. Replacing the original's code changes its arity and keyword-only requirements without altering the clone. Even the last argument can replace the code before entry. Select by the current code at dispatch. Keep the swap as a CPython-only control under E-07 and add the callback ownership controls to conformance. I found no extra observable binding action for the eligible shape.

## 2. Leaving a frame

`val/p_exit.py` prints the following events. I abbreviate the module as M, omit punctuation, and compress repeated identical traceback entries.

* On three calls of local, each sequence was made, drop (raise, exit, signal respectively) with stack M101 → `__del__`26, ignored, got 17. The ignored tracebacks were ValueError at `__del__`33, SystemExit at `__del__`29 and LookupError at `__del__`31 → interrupt18. The last handler saw M101 → `__del__`31 → interrupt17. The returning function has already disappeared. Even sys.exit and the synchronous signal from finalisation did not replace the result.
* Early deletion printed drop raise (M102 → run91 → early48 → `__del__`26), ignored ValueError at `__del__`33, made, got 17. The temporary printed made first, then drop raise (M103 → run91 → temp53 → `__del__`26), the same ignored exception, got 17. Releasing the temporary can run Python with the returning frame still visible, even after the result object exists. Preserve the position of cleanup. The emitted temp clears the tuple before marking, and local declares x before the guard so x dies after it.
* Deleting the local to be returned printed drop deleted (M104 → run91 → deleted58 → `__del__`26), then caught UnboundLocalError at run91 → deleted59. Failure during return evaluation printed made, caught ZeroDivisionError at run91 → fail64, then drop raise (M105 → run93 → `__del__`26) and ignored ValueError at `__del__`33. The exception traceback kept the local alive. Mark only after successful evaluation.
* The direct signal printed made, handler M106 → run91 → send69 → interrupt17, caught LookupError at run91 → send69 → interrupt18. The signal is raised at raise_signal on 69, before the return on 70. This tests synchronous delivery only, within the scope of D-22/23.
* Returning a generator printed drop generator (M107 → `__del__`26), received, resume, 1, caught KeyError at run91 → &lt;lambda&gt;110 → gen76. The producer is gone. The closure printed read closure and only then drop closure (M113 → `__del__`26) at deletion of the reader. Keeping a cell alive does not keep its creator on the running stack.
* The stacklevel 2 warning lines in order were 101, 101, 101, 48, 53, 58, 93, 107, 113. Each agrees with the frame immediately outside the destructor. Add the paired local and temporary rows to test this distinction.
* At limits 16 and 24, deepest was 15 and 23. RecursionError listed M134 followed by descend122 exactly 15 and 23 times. Both recoveries printed after M144 → after126. Count entered frames exactly once and omit the rejected call.

For ordinary synchronous functions within the dialect I found no third normal exit and no exception escaping after a completed return. A candidate result can exist before a later failure. A generator suspension is outside this argument, as are tracing and profiling hooks (E-03). The relevant proof is about what can throw after the **mark**. The polarity in PLAN-e needs reversing, as discussed below.

## 3. Conformance cases

The two scripts as supplied matched the JSON stdout byte for byte. Hash seeds 1, 77 and random gave identical outputs. C-3-118 originally had 53, 7, 17 and 28 data rows plus four headings (109 lines). C-7-107 had 45 lines. C-3-118 changed in the shared worktree during review. I reran the expanded file and checked its generated C++ too.

### C-3-118

* In the original, line 106 printed `two(two, one): two('function', "one('two(1, 2)')")`. Both arguments are strings. Original line 157 printed [1, 2, 3], the same order with no key at all. The expanded file clarifies the nested-call label at 108 and fixes the sort at 167, which prints [10, 2, 9]. The new max prints 9 and filter retains 0 as well as 1. The original raising-argument row now explicitly says never called.
* The expanded case also covers too-long defaults and extra keyword defaults (151–160), callable aliases, an instance call and a descriptor (211–233), saved bound receiver, empty partial, static/class methods and callbacks on fresh inputs (437–447). These address earlier gaps. The saved method prints saved, dies a, after a, called, dies r, method gone, row ends. Line 447's reduce uses `both`, which retains a and b while calling drops (347–349). Deleting them in the inner function cannot distinguish whether reduce holds them. Delete the parameters directly in the reducer as in p_calls. Also test one object passed twice and keep FunctionType and code changes as reference-only controls (E-07).
* The wide rows at 136–139 print `wide(1, 2, 17, 30, 31, 32, 33)` and TypeError. Both emitted lambdas build a tuple and use call_ex with 0x1. Even the exact one falls back inside bind_here. **The new ends_packed row at 450 is direct in Bella.** Lines 448–451 pass 29 and 30 arguments, which emit invoke_moving with 0x10000001 and 0x20000001 respectively. Both print dies last, after the last, dies first, after the first, row ends. Use 31 parameters and arguments for a packed lifetime control, as in edge31. The line 436 lambda label says log, but its body appends to log and returns None.
* The expanded output was stable across 50 repeated runs. It contains 53, 12, 25 and 42 data rows plus four headings (136 lines). At recheck the expected JSON still had 109 lines. Refresh the recording and PLAN-e counts with the final case. The difference appeared at the source edit, with no evidence of run-to-run variation.

### C-7-107

* Lines 241–242 print unraisable KeyError, let go, returned 10, handled, dropped and ZeroDivisionError, handled, unraisable KeyError, dropped. Neither tests a raising finaliser released by successful frame teardown. Line 216 deletes it early on success and the other branch fails at 218. Add the normal local and temporary controls from question 2, including their stack and warning lines. The warning at 195 currently reports 181 in an ordinary nested call.
* Lines 137–139 print returned 5, returned 33 and ZeroDivisionError through &lt;lambda&gt;139 → in_loops71 → fails52. Iteration hits a zero denominator at i=2, j=2 before exhaustion, so line 73 is unreachable. Include clean loop exhaustion and an early return dropping a user iterator. Add a bare return, deleted return operand, signal, returned closure and deferred generator failure. Lines 89, 184, 221 and 257 are deliberately outside the no-try/no-with description on lines 8–9.
* PLAN-e says three limits. Lines 271–274 use **two** limits in three runs, printing 117/119 twice and 297/299 (deepest index/entries), then 200 and 41. Counts depend on starting depth. A wrapper, instrumentation or unusually small stack could perturb them. The specified standalone runs use plain recursion and modest limits. Warning and traceback lines depend on source edits. I found no inherently unstable observable in either case under the pinned invocation. No addresses, unordered key output, shutdown ordering or cyclic collection timing are required.

## 4. Draft against plan

### Binding, in execution order

The first-loop claim in PLAN-e 37–43, 65–80 holds for observable work under the eligibility conditions. It needs qualifications about the operations omitted and which calls reach the loop.

* `pipeline/backend/cpp.py` 471–477, 507–509, 523–532, 542–548 and 575 derive counts, flags, order and slots from the same parameters. Only a shown function or lambda with at most 64 positional-only or ordinary positional parameters gets this helper. The runtime trusts that static fact. `runtime/include/bella/runtime.hpp` 2153–2167 checks optimisation, exact count, zero keywords, width and both pending releases before touching ownership. Otherwise the original arguments go to bind. The 64th iteration shifts by 63, and zero parameters read no data.
* `runtime/src/call.cpp` 335–343 reads metadata. `as_str` in `runtime/src/core.cpp` 680–683 is a kind test and cast. The diagnostic string is never built. At 344–352 shown implies takes, so the prelude-only store cannot run. A null handover yields zero, otherwise both versions clear the caller's mask once. At 355–362 After would exchange unset slots and decref unset values, which does nothing (`object.hpp` 447–449).
* The test is for pending releases, not star syntax. `Handover` at runtime.hpp 53–57 also has star and callable fields. Neither affects this path. See call.cpp 127–151 for receiver ownership, 275–288 for the separate tuple pointer and after slots. An already borrowed tuple or a forwarded call can qualify if nothing is pending. Conversely `pipeline/l2/lower.py` 602–618 packs a plain non-method call past 30 positional arguments. This explains the wide rows. The emitted wide64 uses bind_here and wide65 uses bind, both with marked frames.
* At call.cpp 363–388 the fast version omits clearing each bit of the local copy. Every index is visited once and no later cleanup needs the copy. The fresh Ref slots are empty. No keyword dictionary is made (378–386), placed equals n and both versions steal or share in ascending order (`object.hpp` 500–518). The mask can be mixed. No surplus or keyword work at 389–440, including interning. The excess-count error at 442–459 is unreachable.
* **The general binder still reads defaults.** Lines 460–469 read the tuple's internal size if present, initialise an empty missing vector and calculate a signed offset. This invokes no Python protocol. The setter checks the kind (`runtime/src/types.cpp` 2290–2297). Both loops at 470 and 478 are empty, so no default element, keyword dictionary entry or missing error is used. No PyError cleanup at 488–493. The old comment at 333 says first to last, but 491 clears last to first. C-3-118 line 418 prints dies c, dies b, dies a, TypeError. Correct the comment separately.
* `cpp.py` 600–635 binds in the ordinary entry or the wrapper of a split direct body, before the guard. Direct typed calls can enter that body with owned arguments and bypass both binders. Closure and cell setup follows the guard at 659–666. The FunctionType and code swap probes describe CPython requirements for a future extension. Construction stops at E-07 (call.cpp 2370–2371, 2390) and a valid code assignment stops at types.cpp 2333–2336. They cannot currently invalidate the static signature.

### Guards and returns

* **Reverse the equation in PLAN-e 99.** At guard destruction, `!returned_` corresponds to `std::uncaught_exceptions() > uncaught_`. Compare runtime.hpp 1051–1081 with 1097–1114. The code has the correct polarity. Both leave the shown frame, restore the caller and record only an exceptional exit, including when a surrounding exception was already in flight. MarkedFrameGuard needs neither hidden-frame handling nor generator resume state. Locals declared before the guard outlive it. Later temporaries end first. A failed constructor has no guard destructor.
* At cpp.py 637–653, 2034–2064 the stack set is hidden names stored in the body or present as arguments. A nonempty set keeps FrameGuard and gets StackValues, which clears on unwind before frame recording (runtime.hpp 1128–1137). Otherwise a full typed body keeps its existing mark even with entries off. The new choice requires entries on, shown function/lambda and no L2 Try. If, IfEnd and Loop are the other statement containers (L2 grammar 411–438, 484–488). Both arms are searched and nested code is separate. With lowers via try (L1 frontend 1920–2013). Full typed lowering independently rejects unsupported statements including Try (L3 lower 295–303, 683–689). The header comment at runtime.hpp 1088–1095 should include the stack exclusion.
* **PLAN-e 42 and 120 overstate the exclusions.** A try affects only the guard. `guarded` in p_paths still binds in place and has FrameGuard, while outside is marked despite inside's try. A nonempty frame_file takes precedence over prelude/unseen in cpp.py 534–540. The bootstrap mapping at L1 frontend 3025–3037 and build.py 554–555 makes this real. Ordinary hidden preludes and unseen code keep FrameGuard and the general binder where applicable. Shown synthetic functions such as annotation helpers can bind in place even with StackValues.
* Modules and class bodies have FrameGuard and no parameter binder. Inlined comprehensions move the iterator directly and use FrameGuard (cpp.py 578–599, 628–635, 1824–1831). Generator creation binds into slots, with FrameGuard on creation and resume (731–733, 763–774). Its returns at 715, 774, 803, 818 and 824 do not belong to marked frames. Coroutine and async-generator stubs use the general path and throw at 667–670.
* PLAN-e 93–97 should say **inside a marked frame**. Stack retries (553, 590, 607, 615–616, 621) and wrapper forwarding (610) precede the guard, including the retry lambda inside a direct body. A boxed Return releases loop holds first (1376–1392). The finally path saves ret and eventually uses 1436 under FrameGuard. The ordinary return marks then moves a temporary **or shares a constant** (1577–1581). Normal source fallthrough usually already has a Return(None) from L2 lower 139–153. C-7-107 falls_off emits `frame.returning()` then `return Ref::share(rt::None())`. The additional fallback at cpp.py 684–687 emits none_ref.
* The proof needs a non-raising return expression, not just adjacency. Supported constants are immediate or initialised before use (cpp.py 345–389, L1 grammar 51–52). Keep the throwing unsupported_constant fallback (cpp.py 381, core.cpp 1515) outside marked returns if extending the constant domain. Live references are an invariant (object.hpp 242–246, 464–471, 504–513, runtime.hpp 1415–1425). L4 lower 121–122, 376, 409–427 cover typed Return, loop bodies and typed fallthrough. L4 wf 37–48 and 156–162 check the mark and restrict the expression. cpp.py 1022–1046 passes the full body's eligibility and the enclosing frame's actual flag for regions. A region can occur in an unmarked function.

### Emission evidence and test changes

`val/p_paths.py` printed

```text
finally
iterator [('<module>', 54), ('choose', 50), ('__del__', 45)]
15 found '' 2 -1 2
```

The iterator dies with choose still active. Its emitted code loads the result, clears the iterator, marks and moves. The typed region's early return and the boxed copy both mark before sharing the same constant. The guarded return goes through finally. Add these shapes to the emission test.

`val/p_audit.py` runs to_cpp and checks each occurrence, including repeated names. Selected output follows. Columns after the name are units, distinct dictionary keys, marked units, returns in those units, bind_here sites, full typed bodies and loop regions.

```text
entries on typed on
sample 43 43 16 17 39 0 0
methods 6 6 3 3 6 0 1
C-3-118 231 103 173 173 226 0 0
C-7-107 104 70 64 69 103 1 0
p_paths 19 19 7 11 18 1 1
bootstrap.py 79 77 64 79 66 0 0
example _wrap  (<bella prelude bootstrap.py>:40)
bootstrap_external.py 85 84 68 75 75 0 0
example _make_relax_case  (<bella prelude bootstrap_external.py>:60)
entries on typed off
p_paths 19 19 7 9 18 0 0
entries off typed on
C-7-107 104 70 1 2 0 1 0
p_paths 19 19 1 2 0 1 1
entries off typed off
p_paths 19 19 0 0 0 0 0
```

* No unmatched marks or returns in the inspected output. The sample and six examples have unique names in each file, but **zero full typed bodies** with typed on. Their sole region, walk in methods.py, has no internal return. Thus `pipeline/tests/test_plain_entries.py` 228–241 does not exercise either kind of L4 return it advertises. Assert the paths exist and include p_paths or equivalent. At 180–192 a dictionary keyed by qualified name would discard 128 units in C-3-118 and 34 in C-7-107 if added. Iterate occurrences. The regex also only sees line-leading returns and cannot prove that a returned expression is safe.
* `BELLA_ENTRIES` defaults on, including empty, and rejects other nonempty settings besides on/off (cpp.py 192–200). PLAN-e 124–126 correctly preserves the typed exception. The test module description at lines 4–15 misses that exception and incorrectly describes class binding. Build.py 1253–1268 actually has two tables, SWITCHES for key tags and SWITCH_NAMES for names. Off adds the tag to lowered units, prelude text, link key and binary pointers (333, 538, 1248, 1277–1292). The prelude key matters given the bootstrap results.
* All five val programs passed `.venv/bin/mypy --strict`. The four non-build tests in test_plain_entries and the prelude switch key test in test_runtime_members passed. I excluded the executable comparison at test_plain_entries 308 onward as requested. Emission inspection cannot establish compiled output or speed.

## Verdict

The draft's two optimisations look sound for eligible code. The plan as written reverses the mark's meaning and understates which functions change. Correct the proof, document the bootstrap and try cases, and strengthen the tests before relying on them. In particular cover real L4 returns, normal teardown with a raising finaliser, and the difference between packed and direct calls. Synchronise the changed case with its recording. I found no reason to change the binding loop or guard implementation and no new deviation to register. The subsequent build still needs the on/off comparison against CPython.
