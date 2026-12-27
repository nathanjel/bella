# Independent review of C-7-116

**The compiled builtins and wrapper matched the pin in the supported cases I ran.** The missing-names check fails because the newly available names remain on its list. The shared slot change also corrects the class of a descriptor exception outside the new builtins.

I compared c9ed511c to 74645772 (HEAD~1) offline. I read CLAUDE.md first, reviewed git show --stat HEAD and the complete diff against the parent, and used git archive to isolate both revisions and their build caches under val/a165. I used the supplied slot wrappers and checked disk space before builds. The first reading was 119 GiB available. All readings exceeded 70 GiB. No tracked files, Git state or baselines were changed.

Reference runs used PYTHONHASHSEED=0 and the pinned .venv/bin/python -P -s. L1 and L2 used their run.py entry points. Untyped programs used BELLA_ORACLE=off, with the conformance and target runs at their normal settings. I checked exit status and output streams and report exception classes without messages. C line numbers refer to the supplied CPython 3.15.2 tree.

## The missing-names check fails on HEAD

The stop selection (`val/wtest.py pipeline/tests -k "stops or refused or absent or stop or lacks"`) passed 150 and failed four. test_the_names_the_runtime_lacks_are_the_listed_ones reports exactly two newly present names and no newly missing names. conformance/names-baseline.txt 40–41 still lists both. Running tools/missing_names.py separately under val.slots gave exit 1, 106 missing against 108 listed, nothing newly missing and zero surplus against zero listed. Its sample set does not include the new wrapper, so its result alone does not verify the wrapper’s own methods. Adding the two builtins with that list unchanged causes the integration failure.

The other failures are test_socket_conversion_stops[idna], test_sendmsg_stops and test_codec_stops. Socket creation is blocked here before the requested operations can run.

`seen.py`, run once with each of `aiter` and `anext`, checks that the name is present.

```python
import builtins, sys
print(type(getattr(builtins,sys.argv[1])).__name__)
```

CPython, L1, L2 and compiled HEAD print `builtin_function_or_method` for each. The compiled parent prints nothing and stops on builtins.aiter or builtins.anext, exit 70. Python/bltinmodule.c 1927–1939 and 1944–1985 define the two functions.

Python/bltinmodule.c 3476 and 3482 register the names in the builtins table via Python/clinic/bltinmodule.c.h 859 and 871.

## Rebinding the builtin (older evaluator difference)

`rebind.py` reduces a discrepancy in `matrix.py`.

```python
import builtins
old = builtins.anext
builtins.anext = lambda it: 7
try:
    print(anext(None))
except Exception as e:
    print(type(e).__name__)
finally:
    builtins.anext = old
```

CPython prints `7`. L1 and L2 each print `TypeError`, on HEAD and on HEAD~1. With `next` substituted throughout, the same discrepancy occurs. In the longer version, a function that already called the original builtin calls it again after replacement on the evaluators. Python/bytecodes.c 2244–2247 and Python/ceval.c 3670–3697 read the frame's builtins mapping after locals and globals. The evaluators use a copy (pipeline/l1/eval1.py 1145 and pipeline/l2/eval2.py 1307).

E-06 concerns a module's `__builtins__` binding and assignments to built-in types. This is an ordinary write to an attribute of the builtins module. Compiled HEAD prints `7` on both reduced programs and matches the reference on the longer program, including both calls after replacement and the call after restoration. The compiled parent stops on the original builtins.anext read (no stdout, exit 70) and prints `7` for the next control.

## Descriptor exceptions in async for (older difference)

`descriptor.py` uses neither new builtin.

```python
class Missing(AttributeError): pass
class A:
    @property
    def __aiter__(self): raise Missing
async def loop():
    async for x in A(): pass
try: loop().send(None)
except Exception as e: print(type(e).__name__)
```

CPython prints `AttributeError`. Both evaluators on both revisions print `Missing`. Compiled HEAD prints `AttributeError` on this path. The parent preserves `Missing`. Objects/typeobject.c 3055–3065 clears an AttributeError from descriptor binding in a non-raising lookup. Lines 3211–3219 call only after a successful lookup. Lines 11593–11601 supply the base AttributeError when lookup returned nothing without an exception. This changes what a handler for Missing catches.

The shared evaluator helper pipeline/l1/eval1.py 679–705, 720–741 (also used in pipeline/l2/eval2.py) calls the getter directly. In `shared.py` the same difference affects binding `__anext__` and the cause and context of TypeError on binding `__await__` during async for. A Missing raised inside an actual `__aiter__` body survives on all legs. Ordinary await on that last descriptor agrees on those legs. The parent compiled program also preserved Missing on ordinary await. HEAD matches CPython on every line of shared.py, including the direct asynchronous generator steps (pause, 9, 11, StopAsyncIteration) and the one- and two-argument iter and next controls. This is a correction outside the new builtins.

Python/ceval.c 3558–3593 calls the iterator slot, passing through a failure there, then chains a failed conversion as the cause of TypeError. An exact asynchronous generator goes directly to am_anext, which returns an asend driver (Objects/genobject.c 1706–1713).

## What the diff can change outside the builtins

* object.hpp appends ANextAwaitable immediately before KindCount, preserving old kind values. runtime.hpp adds a pointer to Types, declares two helpers, the new entry points and the wrapper. It leaves the old iterators, generators and driver objects intact. This changes the layout of Types and the size of kind-indexed tables. Both private trees used libraries keyed on their own headers.
* call.cpp installs two entries beside iter and next, removes two absence records and initializes a separate class. No change to b_iter, b_next, their argument checks or their slot dispatch. core.cpp adds a class at startup and a destruction and traversal entry for just the new kind. sizes.cpp adds just its own size. tools/cpython_names.py drives one wrapper to completion and adds it to the samples. All 19 inserted lines in cpython_names.inc describe that type alone. Existing table lookup and startup costs may change. The final flag is read in builtin_type, independent of the explicit ban on construction. The new object's fallback member precedes wrapped in the header, so C++ destroys wrapped first.
* generator.cpp keeps the async generator's own driver and operations. It does change callers. Previously async_iter, gen_anext and await_iterator used call_special. The new async_slot takes a type lookup, directly calls an ordinary function or native method, otherwise binds a descriptor and calls its result. A binding AttributeError is discarded and replaced with a fresh AttributeError. An exception raised by the bound callable passes through. This is observable beyond wording. Objects/typeobject.c 3038–3069, 3204–3220, 3246–3249 and 11593–11619 require this distinction. Python/bytecodes.c 1626–1637 also releases the async-for source before checking its result, unlike the builtin calling PyObject_GetAIter (Python/bltinmodule.c 1936–1939 and Objects/abstract.c 2837–2852, 2864–2870).
* No compiler or evaluator sources changed. Tests compare execution too, since unchanged main code alone says nothing about runtime dispatch.

## Independent traces

`matrix.py` compares type and instance lookup, monkey-patching a base with a live subclass instance, deletion and restoration, None, a metaclass as the receiver's type, static and class methods, property, descriptors, callable objects, argument expansion and check order. It compares both complete bad-result strings internally against the pin, printing only match bits and the exception classes. All three Bella legs distinguish the two TypeErrors for a bad return from `__aiter__` and match CPython’s complete wording (D-08).

The instance-only attributes are ignored. Inheriting, overriding with None, deleting the override and finally removing the base method give success, TypeError, success and TypeError on the same live object. The metaclass slots serve the class itself. Its instances raise TypeError. No invalid-arity or keyword call enters the slot. The mapping logs keys and item lookup before the starred generator starts.

Python/bltinmodule.c 1958–1985 calls am_anext once and returns the raw object unless a default is supplied. The test checks raw None, integer, object and coroutine identity on repeated calls. It also checks direct and dynamic subclassing, construction, metadata, reduction and rebinding. Compiled HEAD matches the entire 163-line CPython trace and empty stderr. Both evaluator traces agree through the first original call, then diverge on rebinding as above.

`drives.py` runs 11 result shapes × 11 ways of driving a fresh wrapper, then special defaults and acyclic drop order. The program supplies all suspensions. Its Token yields `paused`, and the driver reports the sent value, thrown exception or close. Both evaluators and the compiled program return 0 and match all 1,177 lines, with empty stderr. Each wrapper reports `anext_awaitable` and returns itself from iter, `__iter__` and `__await__`. Calling its type, `object.__new__`, type-based subclassing and a class statement all give TypeError (Objects/iterobject.c 483–529).

| Wrapped result | Observed on all four legs |
|---|---|
| Native coroutine | Sending 9 after the pause gives StopIteration with value 9. Injecting KeyError instead makes the token raise StopAsyncIteration, yielding the identical default via StopIteration. Reuse raises RuntimeError. |
| User awaitable returning an iterator | Each step calls `__await__` again. The test returns the same token iterator so the second step resumes it. |
| Generator marked with types.coroutine | Suspends, accepts the sent value and gives StopIteration again on reuse. |
| Async generator’s `__anext__` driver | aiter preserves the generator. Resumption yields its item through StopIteration. Reuse raises RuntimeError. StopAsyncIteration escaping the generator body becomes RuntimeError before the wrapper sees it. |
| Integer or non-iterator conversion | Wrapper creation succeeds. Each attempted drive raises TypeError. |
| Raising conversion | KeyError and StopAsyncIteration both propagate unchanged. |
| Iterator lacking proxy methods | Each of send, throw and close raises AttributeError naming the missing method with the inner iterator as obj. |
| Iterator raising StopAsyncIteration directly | next, send, throw and close all translate it to StopIteration with the identical default. |
| Empty ordinary iterator | StopIteration without an argument, even with a default supplied. |

Objects/genobject.c 1246–1284 accepts native and marked coroutines directly and validates user conversions. Objects/iterobject.c 340–368 converts on every operation, wrapping native coroutines again. Lines 393–407 and 412–460 translate only a step or proxy failure, including a failed method lookup. Objects/call.c 517–553 and 614–649 expand a sole tuple given to send, including a tuple subclass, using its stored elements. Objects/genobject.c 783–798 makes a single-argument StopIteration preserving the actual default, including a tuple, exception class or coroutine. Objects/iterobject.c 321–337 releases wrapped before fallback.

The last five rows show the owner released at construction, any transient iterator before the result is observed, then the wrapped object and default in that order at explicit deletion. No premature release at completion. These last references are acyclic and explicitly dropped before shutdown, outside D-04 and D-07.

`surface.py` is run once per argument. CPython and both evaluators give inspect.signature(aiter) as `(async_iterable, /)` and ValueError for anext, iter and next. All four pickle round trips resolve by name to the original builtin on those legs. Compiled HEAD stops on importing pickle (70, section 7 P2+). The reduction protocol itself is in section 3. On all legs, `__reduce__` and __reduce_ex__(5) return each builtin's simple name, as required by Objects/methodobject.c 192–200. For all four the repr is the built-in function form, the name and qualname are the simple name, the module is builtins and self is that module. Full docs and text signatures matched. The pin supplies positional-only text signatures for aiter and anext, the latter with an unrepresentable default (Python/clinic/bltinmodule.c.h 854–872, Objects/methodobject.c 208–214). Iter and next have None.

`signature.py` runs each name in its own process. On compiled HEAD, aiter and anext each exit 70 at ast.parse (E-01), as does len. Iter and next both print ValueError. The compiled parent stops earlier on the two unavailable names and gives the same results for iter, next and len. The functions and reflection row in section 3 explicitly leaves built-in signatures at P2+. The pinned inspect implementation checks for a text signature first (Lib/inspect.py 2307–2320) and parses a nonempty one at 2159–2170. That explains why the missing text for iter and next leads to ValueError without a stop, while even anext's invalid signature reaches the stop.

## Outside this increment

`hooks.py` calls `sys.set_asyncgen_hooks()` then prints `ok`. CPython and both evaluators on both revisions print `ok`. Python/sysmodule.c 1439–1489 accepts both arguments omitted and returns None. This host behavior bypasses the requested named stop on the evaluators and predates the step. Both compiled revisions stop at sys.set_asyncgen_hooks with no stdout, exit 70. Both evaluators expose the host frame for ag_frame as anticipated by test_async_generator_stops. They both refuse direct aclose and athrow and both async comprehension forms (`edges.py`) with status 70. Compiled HEAD also exits 70 by name for each of those four operations and for ag_frame (E-02).

RL-1584 again — both evaluators run aclose through functools.partial and print StopIteration then ok like CPython. Compiled HEAD stops at aclose, exit 70.

## Review of the older tests

* test_excluded_names.py moves each of `builtins:aiter` and `builtins:anext` from the stop table to READS. Each expects `start` then `read builtin_function_or_method`, also checked directly against CPython. The existing code.replace and frame docstring reads keep their values.
* test_review_2026_11_03.py replaces the refusal of `aiter([])` with a caught `TypeError` compared by same() to CPython, down to wording. The class agrees with Objects/abstract.c 2841–2843.
* test_review_2026_11_26_f48.py changes prose. In review_f48/builtinswrites/stops.txt removing the aiter and anext rows puts each back through rows_agree's ordinary comparison with CPython. The pin printed `aiter changed: 0` and `anext changed: 0`. The replacement of `__build_class__` still has its E-01 stop.
* test_system_modules.py combines the two reads after deleting math.pi and compares both identities with CPython (`True True`). It retains the separate exit 70 for sys.getunicodeinternedsize after deleting sys.maxsize (E-05).

All changed success expectations use CPython's answer. The choice of which names to treat as implemented changed with the step. No alternate Bella value was substituted.

## Verification

The case reproduced 2/2 expectations under CPython. The harness with each evaluator as runner passed 1/1. The compiled run via val/wcase.py C-7-116_ passed 1/1. make bella-lint checked 417 cases and six drivers. The four generation checks run separately passed, including 13,087 names. First make verify run with bytecode writes disabled reproduced 724/736. That flag affects sys_surface and subprocess. The second run used a private environment copy with normal flags.

The clean run of `make verify PY=.venv/bin/python` exited 2 with 728/736 reproduced. Only C-7-123 through C-7-126 failed, each with PermissionError creating a socket in both configurations. No change of permissions. All five `g++ -std=c++23 -fsyntax-only -Iruntime/include -Iruntime/vendor/mimalloc/include` checks passed (anext, call, core, generator, sizes). The .inc is included in the runtime and checked against the pin.

The requested nine-module val/wtest.py invocation passed 178/178 (72 + 72 + 34 progress marks, status 0). That includes all five new tests as checked in. Their sweep generates 12 × 3 × 7 × 4 = 1,008 combinations and compares status and both output streams against CPython on each leg. The changed older comparisons passed as written, including both replacement runs.

The nine modules were test_aiter_anext, test_async_generator, test_async_for, test_types_coroutine, test_runtime_members, test_excluded_names, test_review_2026_11_03, test_review_2026_11_26_f48 and test_system_modules.

The tools/tests run passed 196/196. `val/wmake.py targets-compiled` with BELLA_TARGET_TIMEOUT=2400 returned 0. All six seed-0 comparisons passed (cli_easy_slugs, cli_tricky_check, data_easy_sales, data_tricky_toml, service_easy_tokens, service_tricky_markdown).

## Costs

I ran `valgrind --tool=callgrind --vgdb=no` on both retained pairs independently of the original profiles. Each printed 199999 after 200,000 turns. Ir counts executed instructions. The retained replay inherited the shell's seed setting. Whole-process counts varied between runs.

| Retained programs, my replay | Parent | HEAD |
|---|---:|---:|
| iter(range(...)) then next, process Ir | 82,742,753 | 82,792,952 |
| Inclusive b_next Ir | 25,400,000 | 25,400,000 |
| async for over async generator, process Ir | 13,137,856,355 | 12,960,667,114 |
| print(1), file bytes | 45,529,576 | 45,545,568 |
| text | 39,216,202 | 39,231,918 |
| data | 1,867,128 | 1,867,128 |
| bss | 759,904 | 760,160 |

The inclusive b_next count from callgrind_annotate is 127 per call in both cases. The tiny binary costs 15,992 bytes more. Whole-program ordinary Ir moved in the opposite direction from the worker's small decrease. The async loop used fewer instructions in both comparisons.

I also rebuilt ordinary.py, stream.py and tiny.py from the same sources as the worker in private archives of each revision using val/wbuild.py and BELLA_ORACLE=off. PYTHONHASHSEED=0 for these measurements. The emitted C++ for all three and for shared.py was byte-identical across revisions. The second size measurement matched every number above. The four loops again printed 199999.

| Fresh builds, Callgrind Ir | Parent | HEAD |
|---|---:|---:|
| Ordinary, whole process | 82,755,962 | 82,766,265 |
| Ordinary, inclusive f_run | 54,409,889 | 54,409,397 |
| Ordinary, inclusive b_next | 25,400,000 | 25,400,000 |
| Async for, whole process | 13,137,354,970 | 12,971,748,976 |
| Async for, inclusive gen_anext | 283,401,764 | 181,201,551 |

The difference in gen_anext is consistent with the new direct dispatch avoiding the general call_as_method argument vector. The measured change in the async process was about −1.26%. The inclusive rows overlap their process totals.

## Findings in order of importance

1. **The missing-names baseline is stale after this step.** It breaks the baseline equality test and the standalone check. Remove only `builtins:aiter` and `builtins:anext` when integrating. The review leaves the baseline intact.
2. **Both evaluators ignore the replacement of builtins.anext in a bare call.** The compiled program returns the replacement's value. This evaluator difference exists on the parent and also affects next.
3. **Both evaluators leak the descriptor's AttributeError subclass in async for.** This can change which handler runs. The compiled parent had the same problem. This step corrects it for the compiled program, including ordinary await.

I found no new mismatch in supported compiled behavior. The hook and indirect-call observations are outside this increment.

## Limits

All requested groups were run. The offline sandbox prevents a clean socket result, so I could not verify those cases past socket creation. I did not contact CI, use the pinned image or run the entire Bella test or compiled conformance corpus. The performance numbers are local instruction counts and file sizes. The focused programs remain beside this report. The traces directory holds the reference and compiled outputs of the larger comparisons, plus the two evaluator outputs for each. The matrix evaluator traces end at the uncaught TypeError from rebinding, reduced above. I removed my binaries and private build copies.
