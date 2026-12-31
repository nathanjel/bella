# Review of ce1d367e

| Point | Scope | Verdict |
|---|---|---|
|1|Exception semantics|Pass on all 17 runs|
|2|Exception cost and storage|Extra allocation on a built-in|
|3|Struct sequences|Factory passes, older limits remain|
|4|Import lock|Pass on all 12 branches|
|5|Origin lines|Incomplete for callback errors and path lifetime|
|6|Lazy write-back|Metaclass symptom evaluator-only, separate compiled miss|
|7|Kept test|Four red cases confirmed, tighten xfail|
|8|Other tests|No stale expectations found|

## Run record

I read CLAUDE.md, the five log rows, the diff and the worker's account. The reference was the local 3.15.2 interpreter with `-P -s`, seed 0. I disabled bytecode writes and core dumps. No network, tracing, debugger, full suite, corpus or targets. I ran the slot wrappers with BELLA_ORACLE off in isolated exports of ce1d367e and 65de5d6f under this directory, using the original slots.py and a private copy of the build cache. No checkout or index changes. The parent runs below are independent probes. I used the archived red log for the kept test. I removed the temporary source exports and build cache after checking the results. The probe binaries, sources and output pairs remain here.

All program names and evidence paths below are relative to val/a342. Each mode is a separate process, run in `files/` by `run.py`. For example, from that directory run the pin on `../full.py busy` and the executable as `../full-head busy`. The complete pairs are `PROGRAM.out/MODE.ref` and `.head`, plus `.parent` where compared. A recorded stderr or nonzero exit is marked explicitly. The short comparisons below omit identical lines. C locations refer to val/cpython-src/tree/Python-3.15.2, Lib locations to the same pin's installed files when absent from the source subset.

## 1. RL-2063 semantics

`exc.py`, 17 modes, 1,358 lines per side, identical throughout. The CPython inventory embedded in the program contains 72 names including EnvironmentError and IOError, 70 distinct types. All present. The zero, one and two argument calls include constructor refusals by type. The special cases include both syntax tuples, three Unicode errors with valid parameters, OSError with filenames, keyword fields, nested groups, KeyError and StopIteration. All ten requested module routes ran. The program and native renames ran in isolation, including empty components, non-ASCII and a long name that outgrows inline storage. The checks include wrapped repr, slots, metaclass, custom init, dotted dynamic class and both argument counts with callbacks.

* `exc.py csv` gives `Error()`, `Error('one')`, `Error('one', 'two')`, then `Before(changed)` and `Now('arg')` on both sides. Class and traceback spelling retain module and qualname. `args` shows `Old(changed, 2)`, then `Now()`. A raising or integer-returning argument raises ValueError or TypeError respectively. Both formatters report the same fallback when str fails. No differing str or format_exception_only line required an exception parent build.
* `sub` gives `Basic('real')` and `Prop('real')` despite the dictionary entries and property. Neither replaces the native field. Real assignment of a list becomes a tuple and gives `Basic('first', 'second')`. Objects/exceptions.c BaseException_args_set_impl 352ff, BaseException_str 163–181 and BaseException_repr 185–201 explain this. Groups have their own BaseExceptionGroup_repr at 1080.
* Modules/_csv.c error_spec 1719–1723 and csv_exec 1824 supply the dotted name. Objects/typeobject.c _PyType_Name 1543–1554 cuts after the last dot. Objects/unicodeobject.c unicode_fromformat_arg 2946–2959 and 3017–3030 write %s before invoking %R. HEAD owns the prefix before any repr can rename the class.

## 2. RL-2063 storage and cost

No dangling exception key or wrong offset found. See `fields.log` and the assignments to name itself.

* ClassObject starts with prefix zero and a default empty view (object.hpp 1538, 1652–1659). A program class made by make_class at 2018–2026 has no key. Its string's data pointer is non-null even for the empty name. It takes short_type_name (types.cpp 3454), including the reverse scan for ordinary undotted subclasses. A heap class made by invoking type in a native module can follow this very same route, e.g. socket.cpp 1605–1611 for gaierror or interpreters.cpp 192–196 for NotShareableError.
* builtin_class at 1799–1814 and static make_class install a view of the actual name after assigning it. The ClassObject stays put. Core exceptions (core.cpp 1432–1493) have bare names and offset zero. The static interpreter errors have prefix length `len("concurrent.interpreters.")` (interpreters.cpp 134–140). For prelude types, present_native_class (types.cpp 4417–4426) adds module plus dot unless bare by design, then note_prelude_class (call.cpp 2757–2761) binds the view to the final name. Thus _csv.Error has offset 5. The special bootstrap assignments at types.cpp 4026–4055 similarly precede registration. The separate i_set_tp_name at call.cpp 3630–3638 writes a replaced Python class's dotted name and offset. Its frontend site is restricted to replaced class definitions (frontend.py 3538–3594), not a general native rename. It does not itself protect an existing view and must not be used for that purpose.
* set_type_name (types.cpp 2189–2202) moves every nonempty original key to immortal interned storage **before** changing the string, even with no reallocation. It resets the prefix to zero. The new comparison stays false even on restoring the spelling. Neither __module__ nor __qualname__ rewrites that string. This matches the tp_name replacement in type_set_name, Objects/typeobject.c 1583–1614.

**Step's cost finding, ordinary input.** `exc.py built`, line labelled `ZeroDivisionError0 repr`, gives `'ZeroDivisionError()'` on both sides. A shorter instruction listing is insufficient. Every call newly reads table_key.data(), and the equal branch also reads name_prefix. The parent only asked for the class name after a successful argument repr. A failing repr now pays for the snapshot too. There is no new operation on exception creation, raising or str.

For the empty ZeroDivisionError the 17-byte bare name exceeds libstdc++ 16's 15-byte inline capacity. In the parent the rendered `()` and its copy are inline. The conditional produces an rvalue, so adding the name inserts it into that temporary, one heap buffer before str_new. HEAD's substr first allocates capacity 17, then appending `()` allocates again and recopies the name. Both versions finally copy into a Str in core.cpp 686–690. That is three versus two heap string buffers, excluding shared work. See bits/basic_string.h 217, 650–658, 3984–3986 and basic_string.tcc 144–165, 228–237, 389–405, 487. This is a source-level allocation count, not a timing claim.

**Repair.** Return `str_take(std::move(text))` (core.cpp 692–695) to remove the last full copy and allocation. For a single allocation on the empty case, compute the short view, reserve its length plus two in an empty string, append the view and `()`, then move. For other arities keep a real snapshot before callbacks. Never borrow a mutable name across repr. Check long built-ins as well as short ValueError before claiming no net cost. Moving the result alone does not remove the metadata loads or reverse scan.

## 3. RL-2064

`full.py ROUTE` tested all 20 table entries. `checks.py` compares the printed keys and metadata with both builds and with CPython. All 19 factory dictionary orders, field counts and match tuples agree, including identity on repeated reads and after writes/restores. No dictionary order changed from the parent, including the twentieth type. The same tuple construction is still assigned to the same key at the same point. Capturing it also holds a reference in the repr closure where there are no unnamed fields. Replacing the class attribute did not replace the labels. The factory still takes only the visible count **after** removing unnamed slots for repr, but removes unnamed slots **from** the visible prefix for matching. os.stat_result has 10, 19, 3 and seven match names, with st_atime, st_mtime and st_ctime shown at positions 7–9.

All 11 writable factory routes changed as intended, with no residual difference. Example from `os.terminal_size` on CPython and HEAD, `field Before(columns=F, lines=F) in.callback(columns=0, lines=1)`. Parent, `field os.terminal_size(columns=F, lines=F) os.terminal_size(columns=0, lines=1)`. Restoring the short __name__ keeps it short. Module and qualname were independently restored before the name write. The eight immutable routes refused the writes. See Objects/structseq.c structseq_repr 274–334, initialize_structseq_dict 481–532, structseq_reduce 343 and structseq_replace 389, plus type_set_name above.

The comparisons include plain, tuple-nested, !r and default f-strings for the original, copy, deepcopy, tuple reconstruction, reduction replay, slicing and copy.replace, including refusals. Slices were plain tuples. No _replace on these factory instances. sched_param takes its tuple as a single priority as on the pin. `pickles.py` ran actual dumps/loads on CPython for every route and phase. There were five successful phases per mutable route, including the name change, with changed module and qualname failing. For the 11 implemented mutable types all 55 successful pickle outputs agree with the compiled copies. Compiled pickle itself is outside phase 1 (spec §§3,7). Both sides ran the reduction replay separately. See `checks.log` and `full.out/*.pickle`.

**Older boundaries.**

* `full.py _thread._ExceptHookArgs` prints the 14 keys beginning __new__, __repr__, __reduce__, __replace__ and ending __match_args__ on CPython. After restoration it prints `_ExceptHookArgs(exc_type=1, exc_value=2, exc_traceback=3, thread=4)`. Both builds print only `['__module__', '__doc__', '__new__']` and stop 70 on construction. `batch.py` on this route stops 70 even reading __match_args__. Full pairs are in the two output directories. Modules/_threadmodule.c ExceptHookArgs_desc 2315–2328, module initialization 2762–2763 and structseq_new_impl 167 apply. This is the P2+ thread stub (types.cpp 4275), outside the changed factory. The exact implementation would use the same factory for the four fields in the C order and remove the stub and special incomplete namespace handling with the thread implementation.
* `full.py sys.flags` differs only in launch settings. The pin has `dont_write_bytecode=1, no_user_site=1, safe_path=True` and both builds have `0, 0, False`. Python/sysmodule.c set_flags_from_config 3585–3620 uses the configuration. These are bytecode suppression and the requested -s and -P, covered by the launch policy (D-18). Compare the same launch configuration for those values or propagate those switches if that policy changes. No repr repair applies.

## 4. RL-2036

`full.py busy` matches all 90 lines. The cache uses errno so the retry has a real module to load. Replacing the bootstrap attribute tests both invocation and lookup time. Python/import.c import_ensure_initialized 313–340, PyImport_GetModule 365–389 and PyImport_ImportModuleLevelObject 4035–4057, Objects/moduleobject.c _PyModuleSpec_IsInitializing 1178–1189 are the relevant C.

* Absent spec returns immediately in C. HEAD now does pass the unset Obj to spec_is_initializing where the parent short-circuited. Its first operation (imports.cpp 145) returns false before attribute access. None is a real object, with missing _initializing. A blank spec prints `drop blank`. AttributeError in the getter is absence. No lock on any of these paths.
* A busy temporary gives `truth / drop flag / drop spec / weak / lock errno / drop result / ok Entry`. Parent gives `truth / drop flag / lock errno / drop result / drop spec / weak / ok Entry`. In swap the pin and HEAD call `new lock errno`, the parent calls `lock errno`. Idle releases flag and spec without calling. A throwing lock follows both drops, and deleting the entry in the lock ends in `ok module`.
* Errors from __spec__, _initializing and bool propagate as ValueError, LookupError and ArithmeticError. In badprop the caught error precedes `drop spec / weak`. In badbool the order is `truth / drop spec / weak / error ArithmeticError / drop flag`. A traceback can keep the raising receiver alive after the temporary reference is released.
* imports.cpp 144–161 destroys the inner Ref on return or unwind and the spec Ref at the initializing full-expression boundary or on unwind. call_bootstrap only resolves the attribute in the next statement. Both callers use the helper, with the original identity recheck. The parent named Ref lasted to scope exit. No branch retaining that temporary across a lock remains.

## 5. RL-1540

`origin.py` imports only sys. `fixtures.py` supplies files for the staged relative filename. The registry key exposes the source even with stderr suppressed. The hook prints ignored exception classes. I ran 76 modes and 18 additional file variants (`more.py` reuses the same binary). There were 13 differing modes and six more file differences. Full streams, including old results, are in `origin.out` and `more.out/LABEL/{ref,head,parent}`. The following references apply throughout this section.

Python/_warnings.c get_warnings_attr 224–230 and _PyErr_WarnUnawaitedCoroutine 1595–1642 call the helper, report a failure through the unraisable hook and fall back to the short message when appropriate. The **source search is in Python**. Lib/_py_warnings.py _warn_unawaited_coroutine 896–916 calls linecache.getline for the reversed origin then traceback.format_list (78–90). The latter receives lines already supplied. No checkcache (linecache.py 74–103) on this route. Neither lazycache 246–267 nor a new loader is needed without globals (_make_lazycache_entry 270–277). A preexisting lazy entry would be consumed by updatecache 142–157. A realized entry is reused by getlines 32–38. The fallback's separate cache cannot see a preseeded library entry.

**Search and calls.** Compare _warnings.py 140–213 with linecache.py 106–208, posixpath.py 43–47, 62–66, 73–93 and genericpath.py 190–201.

1. Empty and bracketed pseudo-names give no line, including frozen names without globals. Stat the original first. ValueError ends lookup. OSError enters the search while that exception is active. CPython tries an archive before rejecting an absolute miss. For our plain relative filename isabs and the second fspath in join have no user callback. Both programs iterate the live list. `mutate` prints `path / handle good / drop handle` and the GOOD line, demonstrating replacement of the next entry while iterating.
2. Modules/posixmodule.c PyOS_FSPath 17371–17405 tests real str/bytes and otherwise binds the special method once, then checks the result by real type. A str subclass's own __fspath__ is bypassed. The separator test uses isinstance semantics (Objects/abstract.c object_isinstance 2603–2623). An actual str subclass can therefore log one __class__ read. A bytes subclass passes the bytes test directly. On the ensuing mixed argument error the generic check tests str first, causing one __class__ read on that bytes subclass. Actual str succeeds directly on the generic check. Spoofed bytes/str, ordinary bytes and invalid conversion results were skipped. AttributeError fetching __class__ is absence.
3. `text` on both prints `path / class / bool / endswith / add / suffix /needle.py / drop str`, then the origin with `return f() # GOOD`. Each event occurs once. `length` substitutes len for bool. False or empty skips endswith and addition, stats the bare filename again, then advances. A trailing slash changes the suffix to `needle.py`. The add is in-place with ordinary fallback. No reflected add or equality callback in this join. The right operand is plain str. The kept convert case covers __iadd__ as well. Equality in the direct-entry case below belongs to import.
4. TypeError and AttributeError escaping join advance to the next entry, including failures from conversion. For errors inside the concatenation try, TypeError, AttributeError and BytesWarning first undergo the generic check. With a real str and str filename the original error survives. With actual bytes the mixed pair produces a skipped TypeError, except if the str instance check itself raises. ValueError, OSError, RuntimeError and surviving BytesWarning from join reach the unraisable hook, then the short warning. Example `path-os` on both gives `path / ignored OSError / path-os coroutine 'f' was never awaited / done`. Stat instead skips only OSError and ValueError (including embedded NUL). `badjoin` returning None gives ignored TypeError from stat on both. MemoryError is special below.
5. The first successful stat terminates the search. Directory, mode-000 file, empty file, too few lines, invalid UTF-8, unknown cookie and BOM conflict all give the origin header and frame without a source or a later path callback. Latin-1 gives `café`, UTF-8 gives `é`, CRLF gives `b c`, BOM gives `bom`. CPython normalizes an empty file to one newline and terminates the final line. With this stripped line consumer the blank/out-of-range and missing-final-newline outputs agree.

**Step's, exotic, newly exposed exception handling.** `origin.py path-memory` gives the following. The same loss occurs for class-memory, bool-memory, endswith-memory, add-memory and bclass-memory at their respective callback positions.

```text
CPython
path
path-memory coroutine 'f' was never awaited
Coroutine created at (most recent call last)
  File "needle.py", line 2, in make
done

HEAD
path
ignored MemoryError
path-memory coroutine 'f' was never awaited
done
```

The parent never called the path, but kept the frame. The new callback reaches a missing outer catch. Lib/linecache.py getlines 40–44 clears **all** cached lines and returns an empty list on MemoryError from updatecache. Isolate the cache-fill operation in a helper and catch MemoryError around that entire operation, after its locals unwind. Clear _origin_lines and return an empty line. Do not retry the next entry or catch arbitrary exceptions. This stays off ordinary warning paths.

**Step's, exotic, joined result lifetime.** `origin.py joined` returns a str subclass from add. After `drop str`, CPython prints the warning with GOOD, then `done / drop joined`. HEAD prints `drop joined` before the warning, then GOOD and `done`. In `handle` both call `handle good/needle.py` twice, for stat and open. CPython releases the joined Handle after done, HEAD immediately after the second call. The parent skipped these conversions. Lib/linecache.py updatecache 197–207 retains **fullname** in the successful cache record. Store the joined object alongside the lines under the original filename and index the lines on retrieval. Release both on cache clear. Do not retain failed paths. For complete linecache records also retain the successful stat and read st_size then st_mtime after the file closes as at 205. Keeping just the original filename or the converted directory cannot reproduce these lifetimes.

**Older, exotic, archive precedence.** `origin.py archive` installs a get_data object at the empty parent key. CPython prints `archive needle.py` and the line `from archive`. HEAD prints the text-mode path callbacks and `return f() # GOOD`. Parent prints neither callback nor source. The omission predates this patch, which now runs a path callback the pin bypasses. This uses a custom importer cache, outside ordinary filesystem lookup. For parity implement updatecache 158–174 and _read_from_archive 210–244 before isabs. Walk the parent names through sys.path_importer_cache, try get_data with the original filename, continue on ImportError/OSError, use decode_source with the pin's failure rules and cache normalized lines with mtime None. Keep this separate from a decision to support zipimport itself.

**Older, exotic, source decoding.** `origin.py cp` reads `# coding: cp1252\n\x80\n`. CPython adds `    €` after the frame. Both binaries omit it. In `more.py`, pin-only source lines are `£` (cppound), `second\x00` with a literal NUL (nul3), `second` (badindent and triple), `# coding: cp1252` (cpsecond), and U+0080 (mixed). See `more.log` for both byte strings. cpcomment and latin2 passed. The error extends beyond codec availability. runtime/src/tokenizer.cpp 1025–1058 follows Parser/tokenizer/file_tokenizer.c _PyTokenizer_FindEncodingFilename 443–486, which actually consumes tokens. A token error is not an encoding failure in linecache. Use the pin's Lib/tokenize.py detect_encoding 365–455 and open 458–471 on this path. Check just the prescribed raw line(s), BOM and cookie, seek to zero and wrap with the detected codec, then read all lines and catch OSError, UnicodeDecodeError or SyntaxError across open and read. Leave the C-style tokenizer for the separate warning display caller. This is a wider older repair.

**Older section 8 limits exposed by callbacks.** `direct` prints `eq / ignored TypeError` twice, the short warning and done on CPython. Both builds stop 70 importing warnings on a str subclass. `insert` leaves that subclass in the list. Both reach add, then CPython prints `eq / ignored TypeError / drop str`, the short warning and done, while HEAD stops 70 on the next import. `rebind` gives `path / handle other` on both, confirming the iterator still uses the original list. CPython then prints the frame and OTHER. HEAD stops 70 because the program directory is gone. Parent skipped both mutations. See imports.cpp 410,430,455, Python/_warnings.c 224–230 and Lib/importlib/_bootstrap_external.py PathFinder._get_spec 1238–1246 and _path_importer_cache 1216–1235. The str subclass overrides equality and is unhashable. Exact support requires that path finder’s live entry checks, equality, cache lookup and search for the changed path at import time. Do not add equality calls to join or silently skip those entries. The kept subclass removes itself before the later import.

**With warnings held**, `full.py held` matches the parent and pin byte for byte, `held path`, full warning, frame and GOOD line. _unawaited_hook 130–134 selects the changed fallback only when the hook is absent, the interpreter is running, warnings is absent from sys.modules and the closure does not hold it. My first combined probe `batch.py held` missed staging because its dry run did not enter this branch. `full.py` makes held the default so the compiler actually stages it. The draft's E-01 stop is a probe setup issue.

## 6. RL-1925

The metaclass symptom is evaluator-only on the supported forms. The broader mapping check still differs compiled.

`full.py lazy` compared both builds and CPython. Own and Both read twice, set math once, print math, then read once and print math. GetOnly, MetaOnly and the non-data descriptor case Descr give one read and math per load, with no metaclass activity. Plain inherits dict assignment and reads twice then once. Sub also prints the set. Missing gives `read / missing / read / missing / set math / math / read / math`. A writable namespace caches only when the reread is identical.

**Older, exotic, compiled.** `full.py lazy-DeleteOnly` starts with a writable namespace for class setup. It removes __setitem__ while leaving __delitem__ in place. Literal output follows.

```text
CPython
DeleteOnly
read
read
error AttributeError __setitem__

HEAD and parent
DeleteOnly
read
math
read
math
```

Objects/lazyimportobject.c _PyLazyImport_Reify 680–705 tests mp_ass_subscript. Objects/typeobject.c slotdefs 11845–11850 binds **both** methods to that slot. slot_mp_ass_subscript 10818–10836 then calls the missing __setitem__ for assignment. Objects/abstract.c PyMapping_GetOptionalItem 209 and PyObject_SetItem 236 supply the two operations. imports.cpp lazy_reify 2657 returns too early. Keep the exact-dict branch. For the custom mapping branch, return uncached only for a non-dict with both type_lookup(__setitem__) and type_lookup(__delitem__) unset. Keep the existing identity guard and mapping_set. ops.cpp 2423 already raises the required AttributeError. The second lookup is needed only on the rare missing-setter path. This predates the patch and is separate from looking at the metaclass.

**Older, exotic, evaluators.** `small.py` is the isolated __getattr__ form of `full.py small`. CPython and both binaries on small mode print `math`. Running `.venv/bin/python pipeline/l1/run.py val/a342/small.py` and the corresponding l2 command both exit 0 with exactly the following stdout and empty stderr.

```text
lookup
math
```

The same C references apply. pipeline/staging/annotate_rt.py _reify 70 uses hasattr on the namespace's type. Test the mapping assignment slot instead. For Python-defined mappings use raw __mro__ and class dictionaries through type's own descriptors to check for either method, without binding descriptors or consulting metaclass hooks. Preserve the exact-dict fast path and placeholder identity check. A general helper for native namespaces must honor their actual mapping slots.

## 7. Kept test

The worker's archived `red.log` records four distinct compiled failures on the pre-edit tree. I checked the log against the surviving assertions, without building the kept test on the parent. The earlier origin evaluator guard in that log was weaker than HEAD's. The compiled equality assertion still covers each failure.

| Program | Parent evidence | Pin | Repair verified |
|---|---|---|---|
|csv_error|_csv.Error()|Error()|Snapshot short name, §1|
|structs|grp.struct_group remains prefixed in the rename run|New.Name, then struct_group on restoration|Use live tp_name before fields, §3|
|busy|drop flag, lock, drop result, drop spec|drop flag, drop spec, lock, drop result|End spec temporary, §4|
|origin subclass|frame only, no insert or endswith|insert, endswith /, frame and creation line|Lazy join and first successful stat, §5|

The red log truncates the long struct diff. It identifies grp.struct_group. The independent parent run in full.out confirms the differing spellings. The red origin loop stops at subclass before blocked. The parent's failure on the kept plain-string directory case also follows directly from its retry after open failure. My dir and deny controls put a logging path-like object second. The parent ignores that object, so those two controls alone would not demonstrate the old retry.

**Older evaluator issue and step's test design.** I repeated all 11 modes on both evaluators outside pytest. `kept/str.ref` ends with `  File "origin.py", line 2, in make` and `    return f()  # creation`. Both evaluator files end with `  File "<string>", line 2, in make` and no source, preserving the first two lines. All 22 streams exactly matched the test's mode-specific assertion, including no path events. See `kept/` and `verify.py`. Python/bltinmodule.c builtin_compile_impl 844 and 963 passes the filename through. pipeline/l1/staged.py Staged.__init__ 78–82 discards the filename and _lower 97 hardcodes <string>. Thread the staged code's co_filename through _lower for compile outcomes. Keep <string> as the default for raw strings.

The current imperative xfail cannot hide a different wrong stream, nonzero status, unexpected stderr or a partial repair. However if **all** modes start matching, lost_filename stays empty and the test silently passes, leaving the exception in place. I would validate each mismatch exactly as now, assert that the affected modes are either all or none, then use a dedicated exception for the all-wrong case, with `pytest.mark.xfail(strict=True, raises=LostStagedFilename)` only on the two origin evaluator parameters. A full fix then produces a failing XPASS and a different problem remains a real failure. An unconditional strict xfail on ordinary assertion errors would mask regressions.

Isolation is sound for the normal harness. Each parameter gets its own tmp_path, prog.py and child cwd. The busy companion and bad/origin.py directory plus good/origin.py file live only there. Each mode starts a fresh process. -P and -s are on the pin and evaluators, busy adds "." explicitly, the binary uses its own script path. Both streams and exit are checked. The child seed is set to zero and PYTHONWARNINGS removed. HERE and TABLE resolve from the test path. No dependency on test order or exclusive execution found. Like other inherited-environment tests it assumes no unrelated origin.py file on the remaining search path or site hook preloading warnings. No host paths, CPU, user, timestamp or machine-specific numbers in the committed additions. The POSIX separator and module inventory are intentional for the pin. The scratch logs do contain local paths.

## 8. Existing tests and build accounting

I used recursive grep across pipeline/tests and tools/tests for the literal and escaped old _csv.Error( spelling, rename/struct names in both orders, labels and counts, old path construction, origin helpers, tracking and lock hooks. See `grep*`. No stale expected output or probe found. The closest rename sweep, renamed_c_types.txt, tests class metadata, signatures and live members. Its instance repr in observe is gated to AST classes. repr_text_sweep uses unrenamed instances. The coroutine registry probe checks origins from the actual source, with no emulation of the former path search. No tools/tests match held an old expectation.

One slot-wrapped pytest invocation, exit 0, 10 passed and 2 xfailed (`wtest.log`). With no stale module to rerun I chose the closest rename module and origin registry row, both relevant static scans and all eight evaluator parameters of the kept test. Command from the isolated HEAD export follows.

```sh
.venv/bin/python val/wtest.py pipeline/tests/test_renamed_c_types.py \
  'pipeline/tests/test_coroutine_never_awaited.py::test_review[origin_registry-]' \
  pipeline/tests/test_type_checks.py::test_no_prelude_asks_isinstance_where_the_c_tests_the_type \
  pipeline/tests/test_repr_text.py::test_a_prelude_takes_a_repr_as_text \
  pipeline/tests/test_small_exact_repairs.py -k 'not test_small_repairs or not compiled'
```

Six wbuild binaries (exc HEAD, origin HEAD and parent, batch HEAD, full HEAD and parent), plus the two pytest builds, eight total. No extra builds for the kept compiled parameters. Their red evidence is from the worker archive. The independent runs above test the actual runtime changes.

I would require the ordinary allocation regression and the two newly exposed fallback defects in §5 to be addressed before accepting the exactness and cost claim. Track the older cases separately.

hold
