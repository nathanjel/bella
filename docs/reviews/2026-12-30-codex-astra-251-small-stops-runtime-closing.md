# A251 · w174 part 2

Independent review of a9de4dfd..4dcba9d0. I read CLAUDE.md and A245 in full, the worker's account and the commit. Offline, pinned CPython 3.15.2, GCC 16.2.1, x86-64. The review uses only focused probes and static inspection. env.sh disables core dumps and bytecode writes and sets seed 0, BELLA_ORACLE=off and local TMPDIR. build.sh checks free space and uses val/wbuild.py with the normal build slot. config/sitecustomize.py redirects pipeline.build.BUILD into this directory. No compiler source or flag edits. First build frames.py started with 123G available.

**Hold invalid display.** The stale and choice probes each turn a successful printer call into an unsolicited fallback diagnostic on both default hooks. The A245 deletion and class-body holds are lifted. The 19 prior display modes pass in both builds, but the new printer lookup still changes observable effects.

## Scope and kept tests

The diff has exactly the two named runtime files and the three files under pipeline/tests. No changes to ops.cpp, headers, other tests or baselines.

test_small_stops_runtime.py:30–51 uses test_async_define.run, which returns exit code and both complete decoded streams with seed 0 (text mode, including newline conversion). It requires reference exit 0 and compares the full tuple for each new mode, also for the concatenated linked fixture. Only the pre-existing subclass stop has separate expectations. No filtering of finalizer logs or stderr. A failure in a loop prevents the later modes from running that time.

Parent sensitivity by inspection, considering each mode on its own.

* attributes fails in 10 new iterations. Both the explicit object wrapper and the bound wrapper lose the subclass on all five functions. The five direct delattr controls already pass. The original exact string checks do too.
* display now fails for Spy on actual and recording stderr because the old expression drops Word before Label. Suppressed stderr, the ordinary values, the valid exception control and the blocked-module fallback in this mode would still pass.
* spy, switch, firstfail and flushfail each fail. The old None path keeps a single writer across print's end on success. Even after failure, the three fallback writes drop each result before its writer. Spy also detects the reversed formatting releases. Raising flush alone would not distinguish the parent.
* trace, missing, noncall and broken each fail. The parent misses the program's spec and printer lookups, and any call or release those entail. The linked switch test fails in the first batch on ordering and in the second on bypassing the replacement. Its two phases share one assertion.
* namespaces would pass unchanged on the parent. It protects namespace behavior. The other pre-existing modes new, exit, flush and subclass are controls. The kept test provides no instruction-count guard.

## Release audit

* Python/pythonrun.c:1201–1223 holds the original stderr through the entire display. call.cpp:4501–4527 takes a shared Ref and returns early for None. In the successful printer case there is no extra flush. Missing stderr and a failed fallback write retain the two address-dump refusals.
* Python/import.c:4901–4927 drops the imported module after fetching the attribute and before testing callability. The temporary Ref in call.cpp's getattr initializer lasts to that semicolon, including on unwind. The C helper also drops its exact attribute and module name strings. Bella uses interned names. The earlier acquisition diverges as detailed below.
* Python/pythonrun.c:1152–1175 drops a noncallable before fallback, calls a callable with value alone, then releases printer before result on success, or printer before clearing the pending error on failure. `try_invalid_printer` uses a scoped printer, explicit reset on success, and PyError unwind to the outer catch. The unlinked simulation of Lib/traceback.py:145–157 holds word while resetting name. The original name lookup or formatting exception also reaches that catch.
* Python/pythonrun.c:1175–1197, 971–973, 796–812 selects the invalid-type branch without walking a chain. The empty seen set has no program objects to release. Both implementations obtain the concrete type name only after the prefix write. Objects/fileobject.c:137–157 creates an exact string for each piece and releases it after PyFile_WriteObject. call.cpp:4515–4517 uses three full expressions, each holding its input through write_object. At :1851–1857 it fetches write, converts the string, calls, resets text then writer and destroys done at block exit, matching fileobject.c:107–134. A failed conversion releases writer, a failed call releases text then writer. The None path also performs two separate lookups, including for the empty end.
* Objects/fileobject.c:540–548 calls flush, then decrefs its result. At call.cpp:4522 the callable temporary ends at the semicolon before the local result is destroyed. Both suppress a flush failure before dropping the held file.

## Ordinary paths

inspect_asm.py extracts symbols with nm -SC and objdump -dC. worker.log compares val/a245/attrs34-a245 to val/tmp/w174b/attrs34-w174b and to the three recorded hot listings. I followed branch targets from entry to ret counting calls once, ignoring alignment nops and xchg %ax,%ax. For the optimized arm I used both an empty function and a frame with two present, non-cell varnames, no other cell or free vars. The second executes two iterations of the copy loop. Normalization for the record comparison ignores relocated addresses, substitutes ordinal branch targets and treats out-of-line cold edges and call addresses symbolically. The new call-11728435d8acdb38.o produced here already contains the worker's entire current hot listing verbatim, relocations included.

| frame_locals path | 03a55e47 record | a9de4dfd | 4dcba9d0 |
|---|---:|---:|---:|
| Class body | 27 | 28 | 27 |
| Module locals | 31 | 31 | 31 |
| Module dict | 33 | 33 | 33 |
| Optimized empty | 48 | 48 | 48 |
| Optimized with two live ordinary slots | 128 | 128 | 128 |

Parent class path in attrs34-a245 takes 500ad0–500b24 then 500b6c–500b8c including jmp 500b57, then 500b57–500b6b. In attrs34-w174b the class branch falls through from 500d90 to 500e1a including one incref. The other two nonoptimized cases take the module lookup and converge on the same return.

For valid exceptions, the hot sys_excepthook, `print_traceback<true>` and format_record symbols match after relocation normalization, with 112, 894 and 1001 nonpadding instructions respectively across the complete hot symbols. No extra executed check or call. The actual change is behind the invalid-value branch.

**The deletion change also reaches successful calls.** A function with an attribute deleted through `object.__delattr__` can take types.cpp:1983 successfully. object_delattr grows from 338 to 339 nonpadding instructions and the compiler swaps the registers for self and the supplied name. The added mov %rbx,%rdx (722b49 in attrs34-w174b) passes the original name. Its call goes straight to delattr_given, skipping the parent's delattr shim at 625190 (mov %rsi,%rdx and jmp delattr_given). Net one fewer executed instruction, no extra test. Instance paths do not take that move. b_delattr, delattr and delattr_given compare equal after relocation normalization.

The cold listing for the fresh object also matches verbatim (objdump -drC --no-show-raw-insn -j .text.unlikely). objdump -tC puts display_invalid_exception at .text.unlikely+58e7, with no separate hot `try_invalid_printer`. Walking both successors of each conditional branch from the optimized arm gives 271 reachable nonpadding instructions in both binaries. Normalized operations, register operands and edges match throughout (worker.log).

## Probe design

compare.py runs .venv/bin/python -P -s or the corresponding -a251 executable under env.sh, with a fresh process for each mode, and saves raw stdout, stderr, status and unified diffs in results/. All 168 CPython runs exited 0, including the separate proxy control. No exception stringification in the deletion probes.

* erase.py isolates each receiver and each S operation so an early runtime stop cannot hide other rows. It records key identity, field type and contents, object identity and type, args, three hook counts and ordered events. Text changes `__str__` only. S overrides equality, hash and string conversion. The object wrapper must keep the original argument when Objects/object.c:2060–2084 sets the context. Objects/typeobject.c:6822–6839 copies a subclass to exact str before interning on the type path. Empty slots, properties and a refusing descriptor can supply their own fields. The descriptor explicitly sets its own name, obj and two message parts.
* hooks.py reconstructs A245's 19 modes independently. The 21 real/bulk values include the same kinds in order, and both hooks run, the second with a real traceback. Descriptors issue numbered callable objects and log their releases separately from results. Additional modes cover changing or deleting write, descriptor lookup and call failures, flush callable and result lifetimes, effects between calls, redirected streams, name changes, and module and printer lifetimes. assorted includes an int, a str subclass, a printing metaclass name, an object defining `__format__`, classes as values and None.
* linked.py has a reachable import traceback. standard and standardreal import it first, the other modes let the hook go first. beside/custom.py explicitly inserts its own directory for -P and links the adjacent traceback.py. It exercises eager and first-hook loads, success, exception, noncallable, real stderr and a blocked import. The ordinary valid control calls both hooks with ValueError.

## Fresh binary check

frames-a251 produced both reference lines, empty stderr and exit 0. assembly.log repeats the disassembly comparison on this binary against attrs34-a245. Same addresses for both cited current paths as in the worker binary. It confirms every count above, including the 271 reachable nonpadding instructions beyond the optimized branch. `current-*.asm` contains the fresh disassembly, `parent-*.asm` the parent. Both full symbol comparisons and path counts exclude alignment padding. The builds share identical cached output binaries by hard link (dedup.py).

## Results · deletion

erase.log covers 64 invocations. The 17 syntax/str/Text groups (111 rows) agree in full including args, hook logs, empty stderr and status 0. For binascii.crc32, binascii.hexlify and len the three Text forms give name is given, type Text, obj is receiver, no conversions. The same holds for a missing Bare attribute. A class miss returns a distinct exact str. Empty slot and property errors give None for both fields. The descriptor preserves 'mine', its own No instance and ('private', 23) on instances and the metaclass. A successful deletion through the changed branch is exercised by fn. The seven completed S runs also agree, including direct `type.__delattr__`, the forwarding metaclass and the Python hook handling deletion itself. The existing limit on the remaining S runs is listed below. A245's field-loss hold is lifted on the path it identified.

## Results · invalid display

hooks.log confirms all 19 A245 modes on my unlinked program, both streams byte for byte and exit 0. These are spy, switch, trace, missing, noncall, broken, firstfail, flushfail, absent, bulk, real, none, redirect, clsraise, namefail, fmtfail, fmtbad, limit and noproxy. real includes 42 stderr lines. Of 24 additional modes, 18 match, including the valid control. The six stdout differences all exit 0 with empty stderr. noglobals deletes `__builtins__` via globals(), explicitly excluded by E-06. Five differences below are within the display operation.

custom.log has 11 matches in 12 runs. Every adjacent traceback.py case agrees, including the hook loading it before an explicit import, an already imported module, a noncallable attribute, a raising printer, blocked import, and all 14 lines of actual stderr in localreal. The remaining mode retire supplies an object through sys.modules instead and repeats the release defect.

### Wrong cache lookup order · call.cpp:4474–4478

Python/import.c:4688–4697 imports for effect, drops the returned reference, then reads sys.modules to get the object for attribute lookup. On a hit, the ordinary importer has already read the cache, looked up `__spec__`, and rechecked the cache at :4036–4060. Bella first probes dict_get to choose a printer and then passes import_module_level's return directly to getattr. Thus the same number of comparisons can occur in the wrong order. The key mode uses a non-string dictionary key equal to "traceback" with the same hash. The import name itself is always an exact str, no finder, loader or builtins replacement is involved. sys.modules writes are supported (spec §3).

| Mode | CPython | Compiled |
|---|---|---|
| key | compare 1, spec, compare 2, compare 3, fetch | compare 1, compare 2, spec, compare 3, fetch |
| second | spec runs before comparison 2 raises | no spec before the error |
| negative | 3 comparisons for a None entry | 1 comparison then early return |

### Wrong release and stale printer · call.cpp:4478

In hooks.py replace, `__spec__` installs the next module. The old module has no other owner once the import releases it. CPython logs spec first, retired first, spec next, fetch next. Bella logs spec first, spec next, retired first, fetch next. In retire the first module's `__del__` also installs a last module. CPython drops first and next, reads spec last, fetches last and calls its printer. Bella reads spec next while first is alive, drops first, fetches next and only then drops next. Both hooks show the same difference with both invalid values. See results/hooks.{replace,retire}.diff.

Python/import.c:4046–4053 releases mod_check and mod before retrying import_find_and_load. The existing helper used here (imports.cpp:1988–1994) keeps check alive and evaluates the right side of the assignment to mod before dropping the old module. The new caller also skips PyImport_Import's final cache read. The release problem here is in acquiring the module for the new printer path. If the module removes itself while the printer attribute is being fetched (pop, popraise, popbad, popmiss), its release after fetch and before call or fallback agrees. In pop the order is fetch, retire module, call, drop callable, drop printer result, return. Flush logs show drop flusher before flushed. effects uses the writer and result finalizers to change the next destination and agrees.

### Two cases that change stderr

* **linked.py stale** makes the intermediate printer noncallable. CPython fetches last and calls it with the original value every time. Bella fetches next and writes four TypeError diagnostics to real stderr (NoneType, Labelled, repeated for the second hook). CPython stderr is empty. Stdout has 44 versus 32 lines. Both exit 0. This case uses ordinary string keys throughout. In the linked build 39 of 46 modes agree, including all 19 A245 modes, standard and standardreal. The six other differences are the same six as in hooks.py, including the E-06 control.
* **choice.py** isolates the preliminary lookup with no module replacement and no change to the import system. A key equal to the exact string "traceback" raises only if it sees a second lookup before the module's `__spec__` property sets ready. Each CPython call logs lookup 1 False, spec, lookup 2 True, lookup 3 True, show 42, return None. Bella logs lookup 1 False, lookup 2 False, return None and sends `TypeError: print_exception(): Exception expected for value, int found` to stderr. CPython stderr is empty. Both exit 0. See results/choice.diff and results/linked.stale.diff.

In the separate hooks.py proxy control (results/hooks.proxy.diff), the unlinked printer still stops by name at 70 after reading the supplied traceback. CPython calls the value's string method and falls back. Missing or persistently unwritable stderr address dumps remain explicit stops by source inspection. The transient lookup/write failures here recover on fallback. No address dump is needed for either finding.

## Run record

Six successful wbuild invocations, in order frames, hooks, erase, beside/custom, linked, choice. df -h . before them showed 123G, 122G, 123G, 156G, 156G and 155G available. Directory usage about 710 MiB. No additional builds, network, suites, corpus, targets, debugger, tracing, core dumps or git state changes. Tracked and staged diffs empty. To replay the two decisive cases from the repository root with the retained binaries, run the following.

```bash
source val/a251/env.sh
.venv/bin/python -P -s val/a251/linked.py stale
val/a251/linked-a251 stale
.venv/bin/python -P -s val/a251/choice.py
val/a251/choice-a251
```

## Outside this review

* The parent's `refuse_own_hash_name` (call.cpp:948,1002 and types.cpp:1973) stops 40 of 47 S runs at 70 before the changed call, including both builtin-function deletion routes where CPython returns S itself after one hash and no equality/string conversion. CPython hashes twice on a missing Bare attribute, calls hash then equality for slot, property and descriptor, and calls none on the direct type wrapper.

## Decisions

| Point | Verdict | Basis or exact change to lift |
|---|---|---|
| 1 · A245 holds | **hold** | Accept (3) on the previously failing field and (6) on counts. Hold (4). Remove the observable preliminary cache probe and early None shortcut. For supplied or linked traceback, use the PyImport_Import sequence as in native_import, including release of the import result and a fresh cache read before getattr. Fold the unlinked decision into the first ordinary lookup so it does not add a comparison. Preserve the existing unlinked printer when the module is absent and unlinked. Also fix the retry order in point 4. Pin choice, key, second, negative and stale on both hooks. |
| 2 · Ordinary paths | **accept** | Class restored to 27. No added work on the optimized arm or normal exception display. The extra argument move replaces the shim's move and saves its jump on a successful generic deletion. |
| 3 · Kept test | **accept** | Whole tuples compared. The direct deletion controls and namespaces would pass the parent. Count evidence comes from disassembly. |
| 4 · Release order | **hold** | On cache replacement after the spec read, drop the recheck reference and then the original module before retrying `_find_and_load` (imports.cpp:1991 or equivalent inside the cold path). Discard the import result before re-reading the cache as in point 1. Verify replace, retire and stale including finalizer order and both streams. The printer, name, writer, receipt and flush sequences after acquisition agree. |
| 5 · Scope | **accept** | Only call.cpp, types.cpp and the three specified test files. |
