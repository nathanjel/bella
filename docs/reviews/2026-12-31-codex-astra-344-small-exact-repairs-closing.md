| Point | Review of 537231dd | Verdict |
|---|---|---|
| 1 | Exception names and buffers | Pass for the repair, older group ordering defect |
| 2 | Origin fallback | All eight fixed, no regressions in 94 comparisons |
| 3 | Shutdown | Pass, no refill |
| 4 | Lazy namespace write-back | Pass on 19 forms |
| 5 | Kept test | Pass by inspection |
| 6 | Focused tests | 107 passed, 2 expected failures, exit 0 |

## Scope and evidence

I read CLAUDE.md first, A342 in full, the worker account, HEAD and the changes against 65de5d6f. I reviewed 537231dd independently of the author. All probe and output paths below are relative to val/a344. The pin is CPython 3.15.2, seed 0, -P -s. C paths start at val/cpython-src/tree/Python-3.15.2, Lib paths use the installed pin where the source subset omits them. I disabled bytecode and core dumps. No network, debugger, tracing, suite-wide run, corpus or target run.

The build directory is hardcoded in pipeline/build.py. To confine writes I exported HEAD locally with git archive into tree/, used the supplied slot wrappers there with the original slots.py and venv, a cold build directory and TMPDIR under this review. No cache copied or Git state changed. I removed the disposable tree and temporary build files after the run. The four binaries, emitted main units and comparison evidence remain. See export.sh, env.sh and disk.log. For the probe pairs, a stderr marker separates any stderr and EXIT marks a nonzero status.

## 1. Exception text

The two callers are the entire list. In types.cpp 3786–3813 the strong args reference survives the callbacks. The class name is borrowed inside a block, using the native offset only if the key still points at the name, otherwise scanning for the last dot. Only a reserve on a different string and a byte copy intervene. Neither invokes Python nor mutates the class. The view goes out of scope before repr. There is **one initial reserve and a second reserve for one argument**, which may grow the buffer. The inner Ref protects the rendered text. The tuple branch consumes its temporary within the full expression. The empty branch skips rendering the exact empty tuple. See Objects/exceptions.c 185–201 and Objects/unicodeobject.c unicode_fromformat_arg (%s before %R).

beg_repr (3500–3518) immediately constructs an owning string from its view. Both repr calls have already finished by then. No stale view here either. The definition at 3454 is in the anonymous namespace at 2623–3610. call.cpp 3113 takes const ClassObject*, io.cpp 1155 takes Obj, both are file-local and still return owning strings. The former callers copy or pass the string directly to str_new, the latter use it in cut_utf8 for diagnostics. No declaration in a header.

### Source counts

Counts are heap character buffers per successful call, first for the formatter alone, then including dunder_args and argument rendering. These are warm ASCII cases, excluding object storage, preexisting names, lookup tables and vector storage. I chose Exception(1, 2, 3) and an undotted 40-byte subclass name. No instrumentation.

| Input | Published formatter | HEAD formatter | Published total | HEAD total |
|---|---:|---:|---:|---:|
| ValueError() | 0 | 0 | 1 | 1 |
| ZeroDivisionError() | 2 | 1 | 3 | 2 |
| ZeroDivisionError("x" * 40) | 4 | 2 | 7 | 5 |
| KeyError(1, 2) | 0 | 0 | 1 | 1 |
| Exception(1, 2, 3) | 2 | 1 | 3 | 2 |
| 40-byte subclass() | 2 | 1 | 4 | 3 |

* GCC 16 bits/basic_string.h 217, 3984–3986 and basic_string.tcc _M_create, reserve and _M_mutate give 15 inline bytes, growth to at least twice the old capacity on overflow and insertion into the right rvalue. The published conditional makes a temporary even for the tuple case. The inline tuple texts have lengths 2, 6 and 9. Prefixing to 12 or 14 stays inline. Prefixing to 19, 18 or 42 takes a buffer, then str_new copies. HEAD reserves for 19 or 42 immediately, or grows once appending the 9-byte tuple to Exception. str_take moves the result (core.cpp 686–695, object.hpp Str).
* The long quoted argument takes 42 bytes. Published takes a copy, constructs the 43-byte left-parenthesized text, grows to capacity 86 on closing, inserts the prefix within that capacity and copies the 61-byte result. HEAD reserves to capacity 30 then 61. ops.cpp 1158–1169, 1231 accounts for two shared buffers for quoting and str_new. repr.cpp 71–90 needs no heap text for the small tuples. call.cpp 106–119 builds the inherited method's qualified name in one buffer for the built-ins and two for the 40-byte name (41 then 82 capacity).
* None of these counts increases. This says nothing about total instructions or failing repr. HEAD still tests metadata and may scan, and may allocate the prefix before a failing callback.


### Older, exotic group name ordering

The six requested repr examples and both long-name callbacks in names.py agree. Its group rows differ. Full pairs are names.out/run.ref and run.head. Both exit 0 with empty stderr. On the first group the message is a str subclass which renames Before to During. On the second the child also renames it to FromChild. Both print message in the first case and child then message in the second.

| CPython | Compiled |
|---|---|
| `Before('msg', [ValueError()]) During` | `During('msg', [ValueError()]) During` |
| `FromChild('msg', [Child()]) During` | `During('msg', [Child()]) During` |

Objects/exceptions.c BaseExceptionGroup_repr 1080–1125 gets the child text first, then the short name, then formats %s before %R on the message. Both predecessors also read the name after the message in types.cpp. This is independent of the new view lifetime. **Exact repair** in beg_repr is to construct `std::string name(short_type_name(type_of(self)))` immediately after exceptions_str is ready and **before** `Ref message = repr_of(...)`. Use that owned name to assemble the result. Moving it before the children would fail the second row.

## 2. Origin cache

Lib/linecache.py 22–44 and 106–208 put the cache lookup outside the try, updatecache alone inside, and clearcache (17–19) in the handler. runtime/prelude/_warnings.py 137–226 mirrors this for the private cache. A hit reads `entry[0]` and selects and strips the line. It needs no calls on directory, joined path, or handle. All of the fill including search, stat, conversion, open, read, close and insertion is within the caller's MemoryError boundary. An error escaping the handler itself would propagate, as would one in hit processing. A missing or unreadable file is uncached. Even empty successful reads retain the joined object until eviction. Blank and missing final lines have the same stripped observable here. This cache is not shared with a Python linecache and omits the stat metadata, lazy loader and archive cases. The original C caller is Python/_warnings.c 224–255 and 1595–1642. The origin text itself comes from Lib/_py_warnings.py 896–916.

Both dictionaries detach their old entries before running decrefs (Objects/dictobject.c clear_lock_held 3081–3124, runtime/include/bella/object.hpp 1207–1263). A finalizer exception is reported as unraisable and the surrounding exception restored (Objects/typeobject.c slot_tp_finalize 11317–11345, call.cpp call_finalizer 4574ff). A recursive fill can thus see a miss and insert into the now-empty dictionary. The outer clear has only the old entries left to release.


### Fresh comparisons

I used A342's origin.py unchanged, fixtures.py and run.py, with a fresh origin-head. more.py uses the same binary and the original 18 byte sequences, checks both statuses and stderr and compares with A342's archived compiled stream. run-origin.sh and compare.py reproduce the checks. The pin's 94 results also match the archived pin. See compare.log, origin.log, more.log, origin.out/MODE.{ref,head} and more.out/LABEL/{ref,head}.

* **76 modes.** 71 match the pin. All 63 prior agreements still agree. Only the six MemoryError sites, joined and handle changed relative to ce1d367e, each to the pin's bytes. path-memory, class-memory, bool-memory, endswith-memory, add-memory and bclass-memory run through the named callback, with drop str where applicable. Both now show the creation header and frame without a source line or ignored MemoryError. No later directory is tried.
* **Lifetime.** Both sides of joined print drop str before the warning with GOOD, then done and drop joined. In handle, handle good/needle.py appears twice, then the warning with GOOD, done and drop handle. A342 had the last drop before the warning in both. The kept failed case exercises unsuccessful open.
* **18 variants.** All compiled outputs are unchanged. Twelve match. The other six and the five older mode differences are below.

### Raising and reentering during clear

shutdown.py raises and reenter match exactly, including status 0 and empty stderr (shutdown.out/MODE.{ref,head}). Both first join needle.py, print hit without another path call, then clear, path, and `drop good/needle.py False - False False alive`. A second file's MemoryError is the trigger.

* In raises the finalizer itself raises another MemoryError. Both print `ignored MemoryError` once through sys.unraisablehook, then repeat / path / join /needle.py. The registry has two GOOD frames, second.py without a source and another GOOD frame.
* In reenter the finalizer drops a new coroutine. Both print enter / path / join /needle.py / leave / repeat. No path call follows repeat. Three GOOD frames precede the second.py frame, then one more GOOD frame. The reentrant entry survived. Each run drops its replacement once at shutdown.

### Older differences in A342's controls

The following are older, exotic inputs. Each output file carries the complete stream. In the descriptions below, "frame" means the mode's coroutine warning plus the creation header and the needle.py line 2 frame in make. The source, when present, follows indented four spaces. All successful rows end with done, status 0 and no stderr.

| Program | CPython | Compiled |
|---|---|---|
| origin.py archive | archive needle.py, frame, from archive | path, class, bool, endswith, add, suffix /needle.py, drop str, frame, return f() # GOOD |
| origin.py cp | frame, € | frame only |
| more.py cppound | frame, £ | frame only |
| more.py nul3 | frame, second followed by NUL | frame only |
| more.py badindent and triple | frame, second | frame only |
| more.py cpsecond | frame, # coding: cp1252 | frame only |
| more.py mixed | frame, U+0080 | frame only |
| origin.py direct | eq, ignored TypeError, eq, ignored TypeError, short warning | no stdout, subclass refusal on stderr, exit 70 |
| origin.py insert | path through suffix as in archive, eq, ignored TypeError, drop str, short warning | path through suffix, then same subclass refusal, exit 70 |
| origin.py rebind | path, handle other, frame, OTHER | path, handle other, missing program directory refusal on stderr, exit 70 |

* **Archive.** From Python/_warnings.c 1619ff through the Python helper above, use Lib/linecache.py 158–174 and 210–244 before the absolute-path test. Try the parent importer cache entries and their get_data with the original name. Follow the pin's exception rules (continue on ImportError or OSError, stop with no archive data on UnicodeDecodeError or SyntaxError from decode_source) and line normalization and retain the record with mtime None. A successful archive read must skip directory callbacks.
* **Decoding.** The same C caller delegates to Lib/linecache.py 197–207. Bella's tokenizer.cpp 1025ff, 1423ff follows Parser/tokenizer/file_tokenizer.c _PyTokenizer_FindEncodingFilename 443ff. It can reject tokens even when reading text should work. Use Lib/tokenize.py 359–471 here. Detect BOM and cookie on only the prescribed raw lines, use the actual codec including cp1252, rewind, wrap, read through EOF, close and handle OSError, UnicodeDecodeError and SyntaxError across that operation. Keep the tokenizer for the separate warning display route.
* **Changed import search.** The two refusals in imports.cpp are for a str subclass in the live path and for loss of the program directory. See Python/_warnings.c get_warnings_attr 224ff, Python/import.c PyImport_Import and Lib/importlib/_bootstrap_external.py PathFinder._path_importer_cache and _get_spec. Honor the live path, string entry tests, equality, cache hashing and finder selection at import time, including unhashable entries and the changed path. Adding equality callbacks to join would give the wrong order. These are section 8 limits.

## 3. Shutdown order

The release really is needed for a retained object. core.cpp 259–284 and imports.cpp fill_in_python keep the prelude's immortal namespace separate from the public module. call.cpp 4699–4706 scans hidden_modules, looks up the requested binding and replaces it with None. It does not empty a dict for later use.

1. call.cpp 5618–5649 runs threading._shutdown if present (the thread wait point), pending calls and atexit rounds while the program is intact. Then finalizing becomes true, the first stdout and stderr flushes run and signals are finalized. See Python/pylifecycle.c 2273–2300, 2396–2469.
2. finalize_at_exit 4783ff first runs an enabled GC with callbacks. It clears path hooks, importer cache, path, argv, meta_path and other special entries, restores standard streams, removes module references in insertion order, empties sys.modules and restores builtins. Program modules can die already in this pass.
3. Line 4832 drops the hidden cache **after** that restore and **before** the no-callback collection. Then come asyncio cache cleanup, GC shutdown diagnostics and surviving module dictionaries in reverse order, single underscores first. See Python/pylifecycle.c 1923–1975. CPython's linecache follows normal library module lifetimes. Those C lines do not prescribe a dedicated linecache release point.
4. sys and builtins clear next, then collection and the second stdout/stderr flush attempt (normally the names are None). Async state, contextvars, codecs, fork handlers, leftover atexit callbacks, csv dialects, struct cache and task state follow. After another collection come GC lists, the other _warnings state, final sys dictionary clearing and asyncio cleanup. The process also flushes the native streams on return (call.cpp 4870–4902, 5658ff, Python/pylifecycle.c 2491).
5. There is no implicit refill. generator.cpp 109–135 calls call.cpp 3150–3156. _warnings.py 113–134 imports nothing once finalizing. An existing warnings module can supply its own hook early. The private fallback requires finalizing to be false. Later the short warning path cannot call _origin_line, and source display also stops at line 458. See Python/_warnings.c get_warnings_attr and _PyErr_WarnUnawaitedCoroutine. There is no second release of this key and no new entry to leak.

If the prelude is absent, the new call just scans. With an initialized unused prelude the binding is already interned (generated prelude__warnings.cpp initializes S_origin_lines before storing its global). The extra release overwrites an existing exact key with None and drops an empty private dict. See object.hpp 1129–1150 for the in-place replacement before decref. No import, user lookup, new Python object, explicit GC or callback is needed. The plain dict destruction path in object.hpp 3970ff has no entries to release. This still does work and changes private liveness. It is not a guarantee of identical internal GC counters (D-04).


### Observations

shutdown.py uses a relative staged origin and a str subclass from directory addition. See shutdown.log and shutdown.out. joined, late and held all print exactly the following stdout on both sides, exit 0.

```text
path
join /needle.py
done
atexit False alive
drop good/needle.py True 0 True True alive
```

The last line demonstrates a working print and LABEL global, finalization active, zero modules and both path and meta_path None. late leaves a second unawaited coroutine in an ordinary global. Both have silent stderr here. To make the late diagnostic visible, held keeps `__main__` alive and uses a single-underscore global cleared during module wiping. Both print exactly `<sys>:0: RuntimeWarning: coroutine 'f' was never awaited` on stderr. No second path call or additional drop. The corresponding onlylate and heldonly controls have only done and atexit on stdout and the same respective stderr as late and held. unused also prints only done and atexit, with empty stderr. In cycle an unrelated self-cycle prints `cycle True True alive` between atexit and drop on both sides, during the earlier collection with modules still present.

**Harness filename difference, older.** In nested the joined object's own finalizer drops a coroutine. Same stdout and status. Both give only the short warning from line 24 on stderr. The pin prefixes it with the absolute path ending in /val/a344/shutdown.py:24 and the binary with shutdown.py:24. This is the supplied wrapper's explicit build filename (val/wbuild.py passes p.name), independent of the shutdown change. Python/initconfig.c config_run_filename_abspath 3579–3606 and Modules/main.c 438–459 pass the absolute filename. To match this byte for byte, supply the absolute script path as the build filename as pipeline/build.py 1396 does. No runtime change or normalization made here.

## 4. Lazy resolution order

Objects/lazyimportobject.c _PyLazyImport_Reify 669–710 resolves before testing writability. Exact dictionaries use guarded replacement and possibly child replacement. For other namespaces the decision tests mp_ass_subscript. Both special names populate it (Objects/typeobject.c 11845–11850). Without that slot the value returns immediately. With it, PyMapping_GetOptionalItem rereads the key, ignoring KeyError only. Only identical placeholders reach PyObject_SetItem (Objects/abstract.c 209–260). slot_mp_ass_subscript at 10818–10836 then looks up __setitem__ for assignment. A deleter suffices for the slot but is never bound for an assignment.

imports.cpp 2649–2668 follows this sequence. The raw type_lookup in types.cpp 25 checks the class MRO, without binding or consulting the metaclass. None counts as present. A dict subclass inherits a slot and still takes the custom reread. mapping_get and mapping_set at 3938–3965 and ops.cpp setitem at 2395–2431 do the actual protocol operations, including the missing setter AttributeError if a deleter remains. A change during the reread can affect this later lookup.

lazy.py matches byte for byte across 19 forms, status 0 and empty stderr (lazy.out/run.{ref,head}). The log below omits the row labels.

| Forms | Both sides, in order |
|---|---|
| Both, SetterOnly, BaseSetter, Switch | read / read / set math / math / read / math |
| Sub | read / read / math / read / math |
| Neither, Removed, OnlyMetaSet, OnlyMetaDel | read / math / read / math |
| DeleteOnly, Added, BaseDeleter, DescrDel | read / read / error AttributeError ('__setitem__',) |
| NullSet | read / read / error TypeError ("'NoneType' object is not callable",) |
| DescrSet | read / read / bind False DescrSet / error RuntimeError ('descriptor',) |
| Replace, Missing | read / read / math / read / read / error AttributeError ('__setitem__',) |
| Lose | read / read / error TypeError ("'Lose' object does not support item assignment",) |
| ReadError | read / read / error LookupError ('read',) |

The two metaclass traps and the deleter descriptor never bind. Replace returns a different object on the first reread and Missing raises KeyError there. Both skip the first write. Switch adds the setter and Lose deletes the last assignment method on that same reread. The new slot state determines the operation in each case.

## 5. Kept test

All four safeguards hold for each marked parameter. test_small_exact_repairs.py 26–84 checks status before comparison for both processes. Only an exact byte pair with the mode's known `<string>` frame, no extra callbacks or stderr, four repetitions for clear and done only where specified, can enter lost_filename. Other output or a nonzero exit raises an ordinary assertion. A proper nonempty subset fails the tuple assertion. All 21 matching modes return normally and fail as strict XPASS. Only all 21 known losses raise LostStagedFilename. Only l1/origin and l2/origin take that mark. Compiled origin and lazy have ordinary equality assertions.

The new lazy.txt is red by inspection on ce1d367e. DeleteOnly and Added lose their setter at class-body execution. The former early return bypasses the reread, yielding read / math / read / math for each against read / read / error AttributeError ('__setitem__',) on the pin. The other five rows retain the same slot decision. See §4. I found no host path or machine detail in the committed changes. Paths derive from the test file and tmp_path, the POSIX separator is deliberate and the type inventory comes from the repository.

**Older evaluator issue covered by the mark.** For example, origin.txt str has the same warning and header, then the pin and binary give `File "origin.py", line 2, in make` and `return f()  # creation`. The two evaluators give `File "<string>", line 2, in make` with no source. Python/bltinmodule.c builtin_compile_impl 844ff keeps the filename. pipeline/l1/staged.py 78–82 discards it and _lower 97 supplies a literal. Pass the staged code object's co_filename through to lowering for compile outcomes and retain the default for raw text. Remove the marks when the streams agree.

## 6. Focused run

Four fresh wbuild invocations (origin, shutdown, lazy, names) with BELLA_ORACLE off, plus one wtest invocation for the requested selection. Each preceding df -h . showed 100G available. See disk.log, tests.sh for exact node selection and wtest.log for output. Both exit modules and the complete compiled_imports and l1_imports files are included, plus the November 2 syntax check and November 4 RL-276 through RL-279. I excluded grep hits about lazy loop binding, generator expressions, type parameters and comments unrelated to exercising lazy imports.

The wrapper exited 0 with **107 passed and 2 xfailed**. The only expected failures were test_small_repairs[l1-origin] and test_small_repairs[l2-origin]. No XPASS, skips or other failures.

The changes under review close A342's allocation, cache lifetime, MemoryError, lazy write-back and strict-test concerns. I found no regression attributable to 537231dd. Track the group message rename and the older source-search and evaluator gaps separately.

accept
