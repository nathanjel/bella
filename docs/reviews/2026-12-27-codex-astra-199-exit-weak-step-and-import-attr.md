# A199 · Exit and named import conformance

A is 60d9b398, B is 9b289970. I used the source findings and weak/save result in val/a198/REPORT.md as given. The comparison baseline for older exit programs is val/a192. All new work is local to val/a199. CPython 3.15.2, seed 0, -P -s. Initial available space 112 GiB.

## Reproduction and scope

The paths below are relative to val/a199 unless qualified. setup and old make private copies of tracked content with the same wrappers and shared slot allocator. h is HEAD. b substitutes exactly HEAD~1's imports.cpp and the ten changed prelude files. a substitutes HEAD~2's asyncio.cpp as well. The shared private build cache starts from keyed object, prelude, unit, entry and lowering caches without prelinked programs. env disables core files and bytecode writes and redirects temporary files. build, tests and the syntax checks run df -h . before each wrapper or compiler invocation and require over 60 GiB rounded up. Local GCC 16.2.1.

I used BELLA_ORACLE=off .venv/bin/python val/wbuild.py TAG PROGRAM.py for the standalone programs. compare.py runs a fresh process for each row and each leg. logs/PROGRAM.TAG records arguments, agreement, reference and compiled triples of status, stdout, stderr. On abnormal termination only status and first stderr line are kept. Slashes between printed events below mean newlines. Tests run via val/wtest.py with its standard options. The two g++ -std=c++23 -fsyntax-only -Iruntime/include -Iruntime/vendor/mimalloc/include runtime/src/FILE.cpp checks gave `asyncio 0` and `imports 0` without diagnostics (logs/syntax).

## A · What the cached Item sees

p/carry.py retains A192's WeakSet subclass, strong storage in add, and one registration of Item("first"). The separate Holder in other belongs only to Item. For the surviving rows sys.owner keeps the holder, and I drop the main module's _asyncio name after registration to prevent the callback's globals from keeping a path back to the cache. This matters on the reference. With that path left in place my preliminary CPython global row lost its callback. The method and containers in the main comparison are also kept by the holder. The set is an instance of the original WeakSet. The raise callback reinstalls the hook just before raising, and the store callback writes sys.saved using the separate plain reference. No direct reference to the Item in the callback closure.

All rows of logs/carry.h exited 0 with empty stderr. **8/11 exact**. Each output starts with `add first / end`. Below, D expands to `del first / plain live`. Each row shows all remaining lines, in order.

| Row | Exact | CPython | HEAD |
|---|---|---|---|
| own | yes | D / watched dead | same |
| other | yes | D / watched dead | same |
| global | yes | callback dead / D / watched dead | same |
| proxy | yes | D / proxy first | same |
| proxy_cb | yes | D / caught ReferenceError | same |
| method | no | notice / D / caught TypeError | notice / D / bound False |
| finalize | yes | finalize / D / alive False | same |
| dictionary | no | D / keys [] / caught TypeError | D / keys [] / size 0 / found False |
| set | no | D / members [] / caught TypeError | D / members [] / size 0 / found False |
| raise | yes | callback dead / hook UnraisableHookArgs LookupError LookupError traceback str NoneType - / D / watched dead | same |
| store | yes | callback dead / stored first / D / watched dead / rescued True | same |

The hook fields are the argument class, exception class name, value class, traceback class, message class, object class and object name (dash if absent). The weakref passed to the store callback was dead while the plain reference could still retrieve the instance. Its finalizer ran once and saw the saved instance.

### Attribution of the additional rows

I also ran p/carry.py against a. The emitted main units compare byte-for-byte equal. logs/carry.a gives **2/11 exact** (plain proxy and finalize). The other old outputs after the same first two lines were as follows, with the CPython column above applying to both builds.

| Row | Before A |
|---|---|
| own, other, global, raise | D / watched live |
| store | D / watched live / rescued False |
| proxy_cb | D / proxy first |
| method | D / bound True |
| dictionary | D / keys ['first'] / size 1 / found True |
| set | D / members ['first'] / size 1 / found True |

These were consequential errors for a program using this substituted registry. A live watched reference could still retrieve the dying object, the surviving callbacks had no effect and the weak containers still yielded their member. A corrects those observations, including notification on WeakMethod. The remaining three mismatches concern whether a later library call can use builtins during teardown.

### Finalizer with no surviving container owner

p/local.py keeps the original module binding and puts all three objects on the Item alone. Its method and container observations share a single finalizer. It checks builtins against saved originals. The following are the complete outputs after `add first / end / del first / plain live` (logs/local.h, logs/local.a, status 0, no stderr).

| CPython | Before A | HEAD |
|---|---|---|
| len False super False | len True super True | len True super True |
| method TypeError | bound True | bound False |
| dictionary count 0 | dictionary count 1 | dictionary count 0 |
| dictionary TypeError | dictionary size 1 | dictionary size 1 |
| set count 0 | set count 1 | set count 0 |
| set TypeError | set size 1 | set size 1 |

**Older, limited to late shutdown.** The builtin availability difference is present on a and h. WeakMethod's call uses super and both container length methods call len (the pin's weakref.py and _weakrefset.py). The availability difference explains the TypeError versus a result in both programs. D-07 explicitly permits the finalizer to find more of the builtins intact. I would record these three differences without blocking A.

**Effect of A in local.py.** Detachment makes both iteration counts zero, as on CPython. When the containers die with the Item, their own weakref callbacks are suppressed. The underlying entries still count towards length one in Bella. This count/iteration combination is newly observable here. CPython raises at the length call, so there is no reference integer to compare against. It matters if a finalizer relies on truthiness or length rather than iterating the dying container. The separately held containers in carry.py do give zero length. No evidence here of a surviving ordinary container retaining a live member.

## A · Regression check

**The new test would fail before A.** I used p/exit_weak.py (the kept text with the driver's ignore-errors line) against a, the private 03d96c77 runtime. Both pairs return 0 with empty stderr. On weak, CPython prints `add first / end / del first / plain live / watched dead / nested zero` and a prints `add first / end / del first / plain live / watched live / nested zero`. On save each prints its weak output followed by `saved`. Thus the test's exact comparison fails on its first row and the second independently catches the same old defect. This is a material change to what a finalizer can observe. See logs/exit_weak.a. The kept test itself passed in the HEAD test module run.

Author questions only. Compared with A192, register changed in its watched state, with the finalizer set unchanged (val/a198/logs/exit.h). Neither self nor held changed (logs/cyclic.h).

### Earlier exit programs

**44/44, unchanged under the specified rules.** logs/results gives shutdown 7/7, helpers 1/1, exit_tasks 3/3, late 15/15, late_registry 15/15, latefuture 1/1, late_task 1/1 and ordinary 1/1. All 44 exited 0 on each leg. Exactly 40 were identical even before sorting.

I used A192's reported 44/44 as the pre-edit baseline. The new logs give both streams without reordering. shutdown compares exactly. Each other program compares sorted lines with duplicates retained, one stream at a time. The seven exact stdout sequences in logs/shutdown.h have empty stderr. Control, python and done give `bye / marker`, pending adds `pending`, child adds `child / pending`, failed adds `error` and drop gives `pending / bye / marker`.

I compared the unsorted logs of helpers and exit_tasks to fresh a builds too. In each case cmp of logs/NAME.h and logs/NAME.a succeeds. The following order differences are **older**, with no lost lines or impact under the requested comparison (D-07).

* helpers starts stdout with `ok`, then `end NAME` for each entry below. Stderr prints NAME alone in the same order. CPython order is `_get_event_loop_policy / _future_repr / InvalidStateError / CancelledError / _task_repr / _task_get_stack / _task_print_stack / iscoroutine`. Both Bella versions give `_future_repr / _get_event_loop_policy / iscoroutine / _task_get_stack / _task_print_stack / _task_repr / InvalidStateError / CancelledError`.
* exit_tasks exitgc, exit and exitcycle have empty stderr. Each report below carries `['message', 'exception', 'future']` after E or FE, and `['message', 'task']` after P or FP. CPython prints `bye / fin FE / report FE / report E / fin FP / report FP / report P / mark FE / mark E / mark FP / mark P`. Both Bella versions print `bye / report P / mark P / fin FP / report FP / mark FP / report E / mark E / fin FE / report FE / mark FE`.

## B · What the kept comparisons exercise

pipeline/tests/test_import_attr.py builds three programs. It compares all of status, stdout and stderr, requires a successful nonempty reference with empty stderr, and starts fresh for each of 51 pairs.

* decoder.txt is one process per leg. It runs 4 entries (scanstring through scan, loads, decode, raw_decode) × 9 error conditions. These replace the parent attribute or cache entry with a module or attribute reader, delete the cache entry, delete the class, or install an import hook that leaves, drops or swaps the cache entry. It reports hook arguments including caller, reads, exception class and identities. Four successes with the hook installed check for extra lookups. The rest checks helper visibility in both modules, function globals and explicit imports.
* regex.txt uses a fresh process for each of four interferences so other imports cannot warm the replacement template cache. It attempts two substitutions, exposing first-use caching if successful.
* sites.txt applies the same four interferences to template reduction, filename warning filtering, memoryview comparison, strptime, decimal formatting fallback, keyword methodcaller reduction, TypeVar bound checking, Generic subscription, union checking and TypeVarTuple iteration. The modes substitute a cached module with a replacement, a reader delegating to the original, a module missing the attribute, or an import hook returning a different module. It also tests replacing string.templatelib on the parent, ImportError and MemoryError on comparison, and release during lookup at strptime, TypeVar and union. Thus 40 + 6 fresh pairs. This measures printed calls, release order, results and exceptions. It does not assert a frozen transcript or independent row count.

## B · Independent programs

**A192 reproductions now agree.** p/split.py prints only `JSONDecodeError`. p/look.py prints the same 21 lines on both legs. Each mode prints its name followed by the following events (logs/split.h and logs/look.h).

| Mode | CPython and HEAD |
|---|---|
| category | read category / call W 1 str / write registered / check W KeyError / call W 1 KeyError / W |
| same | read registered / call E 3 str / write registered / check E KeyError / call E 1 KeyError / E |
| split | read registered / call E 3 str / write package / check E KeyError / call E 1 KeyError / E |

The older wrong-package read is gone. In split the write still goes through the package binding as the program specifies. B fixes which object supplies the exception class. That matters for code substituting a package attribute, where the old split.py result changed the caught class.

**10 independent programs, 24/24 exact.** All finished with status 0 and empty stderr (logs/site-results and individual logs). The table gives the common results.

Only two of the ten prelude targets are dotted module names. I replaced the parent binding with the existing types module in both. The programs use the actual package entry points. With the successful cases below, `True True` verifies that the qualified cache key still names the original object and the changed package attribute still names types.

* p/decoder.py package, `JSONDecodeError / True True` on both.
* p/template.py, `_template_unpickle / True True` on both.
* p/decoder.py swap, `JSONDecodeError / LookupError / True True` on both. Between two loads of an unterminated quoted string, a fresh module with JSONDecodeError bound to LookupError becomes the cache entry. The booleans verify that new cache entry and the original package binding.
* p/decoder.py none, `ModuleNotFoundError / True True` on both. The cache key still maps to None and the package attribute still names the original.

There is no parent binding for re, _pydecimal, _strptime, functools, _py_warnings, struct or typing (the last serves two preludes). For these I separately replaced the requested attribute on the module with types and returned types from an import hook with the original attribute intact. Both preserve the target module in sys.modules. These are additional checks of the top-level lookups, with no synthetic parent package.

For the remaining programs I ran the reference legs ahead of their builds using reference.py. logs/*.ref stores arguments and CPython results. compare.py uses these rows when available. Each hook call printed `import MODULE True list 0` for the module column below. These are globals/locals identity, fromlist type and level. The final flags were `True True` on replacement and `True False` with the hook, for unchanged cache identity and whether the attribute is types.

| Program in p/ | Module and requested attribute | Both with attribute replaced | Both with hook | Hook calls |
|---|---|---|---|---|
| regex | re._compile_template | caught TypeError | returned True | 1 |
| decimal_format | _pydecimal.Decimal | caught TypeError | caught ValueError | 1 |
| time_parse | _strptime._strptime_time | caught TypeError | returned 2001 | 1 |
| method | functools.partial | caught TypeError | returned partial | 1 |
| warning | _py_warnings._match_filename | caught TypeError | caught UserWarning | 1 |
| compare | struct.Struct | returned False | returned True | 2 |
| typing_calls variable | typing._type_check | caught TypeError | returned int | 1 |
| typing_calls generic | typing._generic_class_getitem | caught TypeError | returned Generic | 1 |
| typing_calls unpack | typing.Unpack | caught TypeError | returned _UnpackGenericAlias | 1 |
| union | typing._type_check | caught TypeError | returned int | 1 |

## B · Instruction counts

I ran p/cost.py under Callgrind 3.28.1 with `--vgdb=no --tool=callgrind` on h and b. Each error iteration catches ValueError and counts it. Each successful iteration calls loads and increments the count. The CPython and compiled processes all exited 0 with empty program stderr and printed the input count. measure.py, measure_native.py, logs/counts.*, logs/native.*, logs/cg.* and logs/callgrind.* retain the method and data. totals.py verified identical emitted main C++ within each pair, the counts, and agreement between summary, totals and collected Ir (logs/summary). Per-iteration Ir is (Ir at 2N minus Ir at N) / N. This includes loop overhead. No timing inference.

| Input | N | Before B at N / 2N | HEAD at N / 2N | Before B per turn | HEAD per turn | Change |
|---|---:|---|---|---:|---:|---:|
| `"["` | 1000 | 318303895 / 562598586 | 317858826 / 561206079 | 244294.691 | 243347.253 | −947.438 (−0.388%) |
| `"[1, 2, 3]"` | 1000 | 146905634 / 219061086 | 146782610 / 218736483 | 72155.452 | 71953.873 | −201.579 (−0.279%) |
| `'"'` (extra native error) | 500 | 206824426 / 339324156 | 207729894 / 340940689 | 264999.460 | 266421.590 | +1422.130 (+0.537%) |

The requested bracket input takes raise_stop_iteration and the Python decoder's exception path. Neither it nor the success profiles have a call to i_import_module_attr. The successful loop's total changed slightly. In profile_delta.py and logs/delta the two largest self-cost changes there are in string-pointer hash-table operations (−125.761 and −113.404 Ir per turn). The largest bracket change is _Unwind_Find_FDE (−390). No indication of added successful-path lookup work. I would not interpret these small changes in the whole binary as speedups caused by the helper.

I added p/native.py because the requested bracket does not exercise B's error lookup. The unterminated string does. The HEAD profile includes f_raise_errmsg and i_import_module_attr with 500 calls to the helper at N. This gives a small measured cost on the changed error path. Each number is one two-point estimate, with no attempt to remove allocator or binary layout effects.

## Wrapper results

The wrapper and pyproject each specify quiet output, so the passing result lines are progress dots. I counted the dots and checked the exit statuses in logs/tests.

| .venv/bin/python val/wtest.py arguments | Result | Log |
|---|---|---|
| pipeline/tests/test_asyncio_import.py pipeline/tests/test_asyncio_running_loop.py | 25 passed [100%], exit 0 | logs/exit-tests |
| pipeline/tests/test_import_attr.py pipeline/tests/test_raise_metaclass.py | 5 passed [100%], exit 0 | logs/attr-tests |
| pipeline/tests -k "json or warning" | 190 passed [100%], exit 0 | logs/selected |

Initial .venv/bin/python val/wcase.py C-7-131_ and C-7-132_ calls each reported `0/1 passed`, wrapper exit 1, harness status -1, first stderr line `timed out after 120 seconds`. This is the harness limit including the build. Neither report supplies a compiled program exit status.

Both wrapper retries passed, exit 0. logs/C-7-131_.retry gives `PASS  C-7-131_asyncio_import.py` and `1/1 passed`. logs/C-7-132_.retry gives `PASS  C-7-132_asyncio_running_loop.py` and `1/1 passed`.

## Scope limits and verdicts

I used A198 for the completed source review, register and the repaired HEAD rows. I did not repeat those standalone checks or run the earlier abandoned experiment. The requested test modules include the repaired rows. I used the supplied older fixtures unchanged and built no new substitutes for library internals. I did not run a full suite, full corpus, remote CI query or a performance comparison outside the listed JSON loops. The initial conformance wrapper timeouts are recorded above. No standalone comparison terminated abnormally. No requested run remains outstanding. The private source trees, build caches and executables have been removed. The programs, logs, emitted main C++ and measurement scripts remain here.

**A — accept with the listed open items recorded.** The regression test distinguishes the old runtime. The 44 earlier rows still pass. Record the three older D-07 builtin-availability differences and the local-only length/iteration observation. The author questions remain separate. I found no reason to hold the stated repair.

**B — accept.** Both A192 reproductions, the independent site rows and the kept comparisons agree. The measured extra cost on the native error path is small. Neither successful profile contains the lookup.
