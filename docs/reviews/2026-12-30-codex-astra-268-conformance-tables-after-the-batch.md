# A268 · Independent review of d3dbb94a and 156d7f02

| Point | Verdict | Basis |
|---|---|---|
| 1 · Stop ledger | hold | Missed store at stops.tsv:112 and new test count at test_conformance_tables.py:285 |
| 2 · Counts | accept | 487 rows, 19 open, 5 unresolved |
| 3 · Maps | accept | Four language and ten library rows |
| 4 · Tools | accept | Evaluator-only import refusal reproduced on both legs |
| 5 · Checks | hold | 288 passed, 3 deselected at -n 0. Full -n 2 evidence outstanding |

## Scope and independent reconciliation

I used 5322b575 exclusive through 156d7f02 as the repair range. I compared d3dbb94a and 156d7f02 each to its own parent. Source references are to HEAD, including the later 35775a15 omission change. Test files and .txt fixtures below are in pipeline/tests unless qualified. Kept compiled assertions are source evidence only. I ran reference inputs on local CPython 3.15.2.

## 2 · Counts

I parsed literal tab fields, joined each stop's primary unit to the language or library map, and counted the standings and unique (site, template) pairs, expanding space-separated sites and normalizing substitutions where template was blank. See audit.py and audit.log. The zero-context diff in rows.diff has 61 minus lines and 55 plus lines. The old-line set has empty symmetric difference with the 61 numbered ledger entries. Eight removals, 53 edits and two inserts account for all rows, with two extra stderr sites inside existing rows.

| Measure | 349a7034 | d3dbb94a and HEAD |
|---|---:|---:|
| Rows |493|487|
| Site and diagnostic pairs |359|355|
| Open |26|19|
| Language / library modules / built-ins open |2 / 10 / 14|1 / 9 / 9|
| Unresolved |10|5|
| Internal |30|36|
| Later / excluded / decided |116 / 113 / 106|116 / 113 / 106|
| Registered / specified |63 / 15|63 / 15|
| Tracked / runtime-only / observed |4 / 1 / 3|4 / 1 / 3|
| Relay / build |4 / 2|4 / 2|

Open loses eight and gains the proxy. The five missing metadata cases plus the allocator account for the six extra internal rows. Remaining unresolved units are 275.1, datetime, importlib and io twice. This agrees with w181's Counts and docs/conformance.md:20–40,1414–1432 and the totals actually printed in docs/dialect-spec.md:223–230. The second commit changes availability only. Present / partial goes from 46 / 26 to 48 / 24 for functions, 146 / 44 to 148 / 42 across built-ins and 200 / 93 to 202 / 91 across the 510 library rows.
## 1 · Stop ledger

Numbers on the left are lines in 349a7034. Numbers on the right are HEAD lines of stops.tsv. The sources below use runtime/src for C++ and pipeline/l1 for the front end. Reference outputs are in reference.log from reference.py.

### Removed open conditions

I searched the former wording and checked each owner, including the shared diagnostics. The conditions below have ordinary results or Python exceptions in the repaired code. The E-06 diagnostic survives for a different predicate. The proxy and super allocator below are narrower, distinct guards.

| Old | HEAD source and judgment | Kept test row and CPython 3.15.2 observation |
|---|---|---|
|11|frontend.py:139–150 checks the actual binding and skips the parentless root of an absolute from-import. The local target x is allowed.|test_small_stops_frontend.py:test_evaluator and test_compiled, small_stops_frontend.txt:153–174 from_root and _import_rows at test lines 47–57. ModuleNotFoundError names __builtins__.|
|45|call.cpp:858–875,882–923,941–945 checks a tuple of bases and walks it, with a second read for the walk. The non-tuple error is TypeError.|test_class_information.py:test_isinstance_issubclass_class_information, empty/base and walk-empty/walk-base, False/True. walk-indirect true, walk-raises propagates LookupError.|
|51|super.cpp:53–63 calls types.cpp:97–110 for missing, non-type, unrelated or unsafe classes.|test_small_stops_runtime.py:test_runtime_stops, small_stops_runtime.txt:23–30 new. Four TypeErrors for (), 0, int, SubInt, then an empty super for the valid class.|
|71|call.cpp:2072–2083 takes the argument error and unexpected_keyword paths, separate from the rebinding checks at 2091–2094.|Same runtime test, new lines 31–35. near, far, two and both raise TypeError, right gives __main__. D-08 concerns wording.|
|414|ops.cpp:2043–2054 skips the Python function dictionary for a presented builtin and raises AttributeError with the original name and object.|Same test, attributes lines 42–64. del missing True for binascii.crc32. Name subclass identity and object identity both True.|
|419|call.cpp:1062–1084 resolves __main__ while running without a frame, with import errors for a missing or invalid module. At shutdown globals returns None.|Same test, exit and flush lines 259–278,289–292. First flush gives the main dictionary by identity, last gives None.|
|420|call.cpp:1062–1077,1126–1146 and imports.cpp:2966–2970 route no-frame calls to without_frame. The comprehension refusal is independent.|Same test, exit. Direct locals returns None, direct vars and dir give SystemError via unraisablehook. The weakref callbacks with frames get ordinary dictionaries or a list.|
|457|call.cpp:1695–1699,4470–4518 dispatches invalid values to display_invalid_exception. A printer failure can fall through to a TypeError report.|Same test, display lines 109–121. For 42 the hook prints “Exception expected for value, int found” and returns None. None, TypeError and Spy are also exercised.|

### Changed predicates, witnesses and new guards

* 2 → 2 and new 49. types.cpp:1170–1182 stops a class declaration over super. RL-1147 (review-log.md:1766, DECISIONS.md:2211) puts subclassing in phase 2. test_type_metadata.py covers super and CrossInterpreterBufferView. In test_runtime_stops, subclass (small_stops_runtime.txt:281–285), CPython prints Child. The kept binary assertion is for the earlier subclassing message. A genuine proper subtype is required to pass new_wrapper_class and reach super.cpp:55. A fake __class__ cannot pass as_class and the real class super takes the direct path. Internal is appropriate for allocation.
* 8 → 8 and 9 → 9. frontend.py:1304,1319–1375 follows CALL and the first slot's deletion and store states. A definite deletion or ambiguous cell/store can stop there. A multi-target deletion can leave an unmatched target at 1490–1510. For a simple conditional deletion the flag selects refuse_async at 1441–1456. Both sites say “super() after deletion of the first argument”. RL-319 (review-log.md:799) and RL-1147 retain only the deleted path as later. Refusing a live receiver remains open. test_review_2026_11_04.py:test_del_of_the_first_argument_with_super_is_refused, test_conformance_tables.py:168–190 and test_small_stops_frontend.py:92–129,187–196 distinguish the cases. CPython gave saved 17 True, conditional 17 17, UnboundLocalError on the optimized deleted load and rebind True.
* 96 → 93. The unchanged E-06 submodule wording belongs to frontend.py:109,145–150. test_builtins_binding.py and test_small_stops_frontend.py:175–184 check pkg.__builtins__ and .__builtins__ and the module binding, unlike the repaired local root. This remains excluded under dialect-spec.md:80.
* 69 → 67 and 70 → 68. The same two messages in print_traceback (call.cpp:4533,4554) also occur in display_invalid_exception (4501,4515). Missing stderr stops immediately. None is a separate silent return. A write failure in the fallback stops. DECISIONS.md:1370 on 2026-11-20 explicitly covers both deletion and a stream that cannot be written. RL-517 (review-log.md:1136) also names both. RL-1147 explicitly lists unwritable stderr and assigns phase 2, without separately listing deletion. Decided for deletion and later for unwritable are supported. In two fresh processes I deleted stderr or made write raise OSError and called sys.excepthook(ValueError, 42, None). Both returned None and dumped the object, address and refcount plus “lost sys.stderr” to the C stream. No direct retained pair. The display control covers None and a writer, and the address allowance alone cannot justify suppressing output.
* New 451. call.cpp:4470–4491 uses a linked or supplied traceback printer first. In the runtime printer an apparent BaseException whose __traceback__ read succeeds stops even for None. My proxy advertised ValueError through __class__, supplied None and delegated other attributes to ValueError(). CPython printed “Proxy: proxy” and returned None. The display Spy advertises int and is only a control. This is a reachable remainder of invalid-value display with no ruling extending the stderr decision to it. Open fits the gap rule (DECISIONS.md:2749).

The separate delete run of small_stops_frontend.txt printed RuntimeError. I also ran five short methods under the pin and lower() (extra.py and extra.log). Simple, compound, captured, additional-store and nested-eraser versions all returned super with deletion skipped and raised RuntimeError with deletion taken. Only the simple one lowered. TODO.md:1167–1177 confirms the scheduling distinction for super and stderr.

### Moved native conditions

call.cpp:2675–2698 builds the message as scope.name (reason) and now throws at refuse_omission. The scope is the original table_key. Misses pass through refuse_in at 2685–2689,2914–2915. A base that would incorrectly answer instead passes through refuse_shadowed at 2877–2884 (also types.cpp:436–439). The E-05 storage, E-02 bytecode and E-02 frame reasons are at call.cpp:2623–2629. The two fallback messages use “CPython has it” at 2698 even though the standing comes from §4. I compared each full message to the old row and reconstructed the reason from the source in verify.py.

Each key below names the reference row of test_excluded_names.py:test_each_name_stops_with_its_exclusions_words (PROGRAM, rows and comparisons at 29–49,84–132). I ran the 33 relevant reads from PROGRAM, checking baseline membership. For generator:gi_frame I ran the frame read separately, matching test_generators.py:552,567 test_what_is_not_there_yet_stops_by_name. All 34 retain excluded standing under dialect-spec.md:76,79.

| Old → HEAD | Read | Pin result type | call.cpp reason line · via · standing basis |
|---|---|---|---|
|114 → 111|`functools.partial:__vectorcalloffset__`|int|2657 · refuse_in · E-05|
|119 → 116|`operator.attrgetter:__vectorcalloffset__`|int|2657 · refuse_in · E-05|
|120 → 117|`operator.itemgetter:__vectorcalloffset__`|int|2658 · refuse_in · E-05|
|121 → 118|`operator.methodcaller:__vectorcalloffset__`|int|2658 · refuse_in · E-05|
|163 → 160|`bytearray:__alloc__`|builtin_function_or_method|2646 · refuse_in · E-05|
|164 → 161|`code:__new__`|builtin_function_or_method|2647 · refuse_shadowed · E-02|
|165 → 162|`code:__replace__`|builtin_function_or_method|2647 · refuse_in · E-02|
|166 → 163|`code:_co_code_adaptive`|bytes|2647 · refuse_in · E-02|
|167 → 164|`code:_varname_from_oparg`|builtin_function_or_method|2648 · refuse_in · E-02|
|168 → 165|`code:co_branches`|builtin_function_or_method|2648 · refuse_in · E-02|
|169 → 166|`code:co_code`|bytes|2648 · refuse_in · E-02|
|170 → 167|`code:co_consts`|tuple|2649 · refuse_in · E-02|
|171 → 168|`code:co_exceptiontable`|bytes|2649 · refuse_in · E-02|
|172 → 169|`code:co_lines`|builtin_function_or_method|2649 · refuse_in · E-02|
|173 → 170|`code:co_linetable`|bytes|2650 · refuse_in · E-02|
|174 → 171|`code:co_names`|tuple|2650 · refuse_in · E-02|
|175 → 172|`code:co_positions`|builtin_function_or_method|2650 · refuse_in · E-02|
|176 → 173|`code:co_stacksize`|int|2651 · refuse_in · E-02|
|180 → 177|`frame:__repr__`|wrapper_descriptor|2698 · refuse_shadowed · E-02|
|181 → 178|`frame:clear`|method_descriptor|2652 · refuse_in · E-02|
|182 → 179|`frame:f_back`|getset_descriptor|2652 · refuse_in · E-02|
|183 → 180|`frame:f_builtins`|getset_descriptor|2652 · refuse_in · E-02|
|184 → 181|`frame:f_code`|getset_descriptor|2653 · refuse_in · E-02|
|185 → 182|`frame:f_generator`|getset_descriptor|2653 · refuse_in · E-02|
|186 → 183|`frame:f_globals`|getset_descriptor|2653 · refuse_in · E-02|
|187 → 184|`frame:f_lasti`|getset_descriptor|2654 · refuse_in · E-02|
|188 → 185|`frame:f_lineno`|getset_descriptor|2654 · refuse_in · E-02|
|189 → 186|`frame:f_locals`|getset_descriptor|2654 · refuse_in · E-02|
|190 → 187|`frame:f_trace`|getset_descriptor|2655 · refuse_in · E-02|
|191 → 188|`frame:f_trace_lines`|member_descriptor|2655 · refuse_in · E-02|
|192 → 189|`frame:f_trace_opcodes`|getset_descriptor|2655 · refuse_in · E-02|
|197 → 194|`generator:gi_frame`|frame|2698 · refuse_in · E-02|
|198 → 195|`traceback:tb_frame`|frame|2672 · refuse_in · E-02|
|199 → 196|`traceback:tb_lasti`|int|2672 · refuse_in · E-02|

* 390 → 387. Store or delete of an absent native data descriptor goes through call.cpp:2935–2953 to refuse_omission. RL-255 (review-log.md:728) supports decided. test_store_refusals.py instance gives AttributeError on CPython. See the separate concrete store below.
* 392 → 389. Earlier omitted member hiding a later base member uses refuse_shadowed and the same throw. RL-310 (review-log.md:790) supports decided. code:__new__ and frame:__repr__ above give direct examples. The generic template remains {type}.{name} ({reason}) for both rows. On writable types only active omissions qualify. types.cpp:615–618,635–644,1792–1809 retires them on successful replacement or deletion. The renamed_c_types delete, replace0, direct2, untouched and reentrant reference modes distinguish deletion, inheritance and continuing omissions.
* 428 → 422 and 430 → 424. The bootstrap test remains in call.cpp:2690–2692. It is now the sole direct throw in refuse_in, so the #2 suffix disappears. Same scope strings and default reason for deleted FrozenImporter.get_source and FileFinder.discover. RL-419 (review-log.md:972) supports decided. test_review_2026_11_10.py:1020–1026,1084 BOOTSTRAP_STOPS. CPython raises AttributeError after deletion in both examples, including FileFinder('/x').discover.
* 209 → 206. runtime/prelude/_thread.py:471–473 still refuses construction, including after a rename to dict. The test_renamed_c_types thread mode at renamed_c_types.txt:266–268 prints ('sequence', False) on the pin. The tuple base and retired member omissions do not implement construction. Later follows §7:146.
* 301 → 298 and 377 → 374. imports.cpp:392–399,456,494,509–510 now shares “importing '{name}', a namespace package (its directory {directory} has no __init__.py: add an empty one; a package spread over several directories is not supported yet)”. The changed-path search with only portions and no compiled module uses namespace_portions. The registry route passes the stored origin. Specified under §8:182 and decided under DECISIONS.md:2751 and emitter.md:847 respectively. test_review_2026_11_26_f48.py:test_rows, review_f48/syspath/prog.txt:64–66 and stops.txt:7 cover portion_only. test_small_stops_runtime.py:13–25 checks the first directory and “and 2 more”. CPython imported t_mod2 and both one_part and many_parts, with path lengths 1 and 3.
* 376 → 373. Discovery still throws “discovering the modules of '{directory}' beside '{name}', a namespace package (step 3b)” at imports.cpp:521–535. Only the note changed. Decided under the 2026-11-12 discovery decision. Source only, the import cases do not witness discovery.

### Hold on the missed store

Old 115 → HEAD 112, **Store to partial.__vectorcalloffset__**, is unchanged in the diff. The stale pointer predates this batch. The operation nevertheless goes through the very guard that moved in this batch, and d3dbb94a newly pins the incomplete count at test_conformance_tables.py:285. This is separate from the correctly moved read on line 111 and the generic condition on 387.

The instance row in test_store_refusals.py:33–55,67–72 requires the diagnostic to start with `bella: not implemented: functools.partial.__vectorcalloffset__ (`. I ran that PROGRAM with instance and got “AttributeError readonly attribute” on the pin. runtime/prelude/_functools.py:247–250 forwards to object.__setattr__. types.cpp:2034–2035 and ops.cpp:1927–1928 check absent data descriptors. cpython_names.inc:7272 lists this name as a member_descriptor. call.cpp:2947–2953 therefore calls refuse_omission, using 2657,2675–2684. The table's supposed owner, refuse_absent_store at 2920–2926, accepts only bootstrap modules. Its “a store to ” prefix cannot occur here.

The sweep still passes because tools/stop_sites.py:320–332 strips that prefix for table membership and compares site/template sets. Both sites have other valid rows. verify.py applied the changes below in memory. validate_stops and differences succeeded, with 35 excluded and two decided at the shared throw. suggested.diff shows the single rendered line changed. Both sites still exist and the 355-pair total is unchanged.

| File and row | Column | Old text | New text |
|---|---|---|---|
|docs/conformance/stops.tsv:112|message|`a store to functools.partial.__vectorcalloffset__ (CPython's internals: a number of CPython's own storage, E-05)`|`functools.partial.__vectorcalloffset__ (CPython's internals: a number of CPython's own storage, E-05)`|
|same|site|`runtime/src/call.cpp:refuse_absent_store`|`runtime/src/call.cpp:refuse_omission`|
|same|template|`a store to {}.{} ({})`|`{}.{} ({})`|
|same|via|`runtime/src/call.cpp:ABSENT_BY_ENTRY`|`runtime/src/call.cpp:refuse_absent_data_descriptor runtime/src/call.cpp:ABSENT_BY_ENTRY`|
|pipeline/tests/test_conformance_tables.py:285|expected count|`Counter(excluded=34, decided=2)`|`Counter(excluded=35, decided=2)`|

Keep E-05 and the existing witness. Regenerate docs/conformance.md:1707 from the corrected TSV.

### Metadata guards

DECISIONS.md:2747 identifies five rename paths. I read all three w177 accounts against HEAD. runtime/include/bella/object.hpp:1652–1655,1811,2025 and call.cpp:2767–2771 establish the native key. types.cpp:2167–2179 interns its old bytes before replacing the visible name, even for an inline string. The text and numeric readers at call.cpp:2726–2737 use that key. The later repairs keep the live dictionary and retire individual omissions, without changing this lookup.

I tried the following construction against each guard. Save ast.AST's __dict__ descriptor and a child class, rename the base outside the table, then to list, change __module__ and __qualname__, create another child, and query both generations and the saved descriptor. A Python class named like a native one still takes the heap path. A name collision cannot alter a native record. Replacing a descriptor does not change the owner of the saved object.

| Old → HEAD | Guard in types.cpp | What would have to be missing |
|---|---|---|
|482 → 476|type_sizes:2495–2504|sizes for the first C base reached by tp_base, including when queried through a subclass|
|483 → 477|type_offsets:2470–2483|offsets for that C type. A heap class derives its values recursively. The private _abc_data takes the heap path per RL-1968.|
|485 → 479|type_flags:2448–2454|flags for the actual native class|
|486 → 480|type_flags:2455–2465|heapflags for a native base on which a class can actually be created. typing.Generic has a record after RL-1955.|
|488 → 482|doc_key:337–349 and descriptor_doc:353–361|a native descriptor with no own doc and no member entry for the original owner and name. The empty ast.AST.__dict__ record returns None.|

test_renamed_c_types.py:31–95 builds its reference program from renamed_c_types.txt:10–11,56–99,113–125. I ran the reference sweep over 174 routes (1,044 PicklingError markers), including before/after children and the saved descriptor. test_type_metadata.py and C-3-141 are controls. All five are internal under the README's “no identified program path” standard. A runtime type or descriptor installed without the corresponding record would change that assessment. The name table alone is not a reachability proof.


I also compared the sets of native keys in runtime/src/cpython_names.inc, unchanged across the repair range. sizes, offsets and flags have the identical 468 keys. The 311 heapflags records cover every flags record with Py_TPFLAGS_BASETYPE set. See scan.log.

## 3 · Map descriptions

The actual delta is four of 415 language units and ten of 510 library units. All 334 PEP rows are unchanged. The following checks refer to HEAD line numbers. The stop ledger above gives the CPython observations and test modes for the same predicates.

| Map line and unit | Source and witness check |
|---|---|
|Language 161 · 102.1|frontend.py:1481–1489,1553 passes the cell under __classcell__. C-3-27_class_statements.py:143–145 tests loss of that key and 256–272 tests super. Correct to separate cell creation from slot zero.|
|162 · 102.2|frontend.py:1319–1375,1441–1456,1490–1510 and small_stops_frontend.txt:108–150,203–218 distinguish saved/rebound, conditional, optimized and deleted calls. The live refusals are qualified, as in rows 8–9.|
|305 · 190.1|imports.cpp:392–399,456,509–510,521–535 and test_namespace_package_stop plus the F48 portion_only row support the separate discovery and shared import descriptions.|
|398 · 269.1|frontend.py:139–150 and test_small_stops_frontend.py:47–57,175–184 give both sides of the root/submodule distinction. The note correctly makes ModuleNotFoundError conditional on absence.|
|Library 4 · _thread|runtime/prelude/_thread.py:471–473, types.cpp:615–618,635–644 and renamed_c_types.txt:226–268 separate the tuple base, constructor stop and D-79b omissions. Replacement, deletion and untouched modes in test_renamed_c_types.py:63–95 check the split.|
|209 · sys|call.cpp:2057–2062,2072–2094,1695–1699,4470–4554 and test_runtime_stops new/display. Rebinding and the proxy and stderr limits survive. The new note correctly narrows the ordinary example to an integer.|
|315 · delattr|Partial. call.cpp:950–981,1001–1006,1043–1049 checks a str subclass's custom hash/equality and colliding keys before deletion. ops.cpp:1993–2001 can still call the native descriptor guard. See str_subclass_stops.txt:6, test_review_2026_12_20_a69.py:255–262, test_store_refusals.py:42–51 and attributes. A shared guard need not be counted under delattr.|
|317 · dir|imports.cpp:2882,2966–2970 and call.cpp:1126–1130. The no-argument snapshot still meets the comprehension guard. Frozen module namespace access remains D-34ac. Direct shutdown gives SystemError.|
|328 · globals|Available. call.cpp:1062–1084 and exit/flush give the no-frame results. The function has no remaining refusal there.|
|337 · issubclass|Available with D-80b and D-80c in differences. call.cpp:858–875,882–945 and test_class_information.py:8–54 cover first-argument walks, reached invalid class information and earlier matches.|
|341 · locals|call.cpp:1126–1143 and test_frame_locals.py:551 retain the comprehension guard. Direct shutdown returns None.|
|366 · super|super.cpp:53–68,97–100, types.cpp:1170–1182 and the two small_stops fixtures confirm the retained indirect, subclass and deletion limits and the repaired argument errors.|
|369 · vars|call.cpp:1144–1153, imports.cpp:2925 and test_frame_locals.py:551 distinguish the shared snapshot from explicit frozen namespace access (D-34ab). Direct shutdown gives SystemError.|
|490 · type/type|The stable key and active omissions in §1 support removing the rename limit while keeping partial. test_renamed_c_types.py covers metadata, dictionary edits and omitted names.|

### Availability and cross-check of unchanged rows

“Available with a registered difference” describes the result, but the README defines no such disposition. docs/conformance.md:11 and tools/render_conformance.py:335–338 equate Available with present. The separate differences column carries D-80b and D-80c at library-map.tsv:337, as D-80a and D-80c do for isinstance at 336 and D-01a for id. The published issubclass row is docs/conformance.md:595. No extra partial classification is warranted.

I searched both names throughout stops.tsv and deviations.toml. No issubclass stop remains. D-80 (deviations.toml:782–787) concerns reached second-argument information after special-method lookup. The two stopped first arguments in its dated observable record a past measurement. The retained walk-bad-second gives “first second first False” on the pin versus the expected TypeError after first validation in Bella. walk-skip succeeds. The globals matches concern namespaces, frame or function attributes, eval/exec dictionaries, warnings, annotations and finalization. In particular stops.tsv:321 and types.cpp:2556–2560 refer to a function's __globals__ on frozen modules. E-06 concerns writing the returned dictionary's __builtins__ key. I found no remaining limit on calling globals itself. The three comprehension probes in extra.log saw the iteration variable on CPython, which supports keeping locals, vars and dir partial. A custom-hash str name also deleted an ordinary attribute successfully on the pin.

scan.py and scan.log cover all three maps, old messages and templates, owners, via names, witness names, the requested terms and removed definitions from the batch diff. I checked the direct test function pointers against the AST. No test file was deleted or renamed. No retired diagnostic or stale function/test reference surfaced.

* No map hits for refuse_in, refuse_shadowed, refuse_absent_data_descriptor, delattr_given, check_derived, b_globals, super_new_m or bind_arguments. The first seven are still real functions. Their former stops or routes should not be restored to the maps.
* Of six frame_locals substring hits, three are live comprehension checks, two are frame_locals_reachable in staged.cpp:134,412,423 and one is the os.path test file. Five type_flags matches name C-3-44. The _thread omissions at threading:228 still describe the untouched fields.
* i_bella_find occurs in 186 absent module rows and concurrent.futures. imports.cpp:479–508 retains these paths. function/__import__ at library-map.tsv:371 cites search_changed_path for unresolved searches, still present at imports.cpp:401–456. Discovery has its own pointer. PEP 420, 667, 709.2, 604, 3119 and 3135 retain the corresponding closure, snapshot, comprehension, class-information and super descriptions.
* The w179 signature and closure changes are evaluator work (pipeline/l1/eval1.py:417–461, code_objects.py:40–95 and pipeline/l2/eval2.py:143–152). test_function_signatures.py:32ff and test_function_closures.py:35ff compare the evaluator runners to CPython. The removal of bind_arguments leaves no compiled-map reference. Language 057.3 still points to the code and cell cases.

## 4 · Sweep and renderer

I reproduced an evaluator-only stop in both launchers (reference.log, last six lines). In cold/main.py the replacement builtins.compile returns replacement.__code__ without first calling compile. On import of a fresh cold.py, CPython executes it and prints replacement. Both evaluators exit 70 with “unstaged replacement compiler result for import cold”. pipeline/l1/modules.py:78–83,92–123 detects a custom compiler with normal exec in program mode. No earlier staged call has populated interp.staged. pipeline/l1/run.py:214–240 installs a lazy stage callback in this mode. Compare test_replaced_builtins.py:test_evaluator_regression and replaced_builtins/import_code.txt, where an explicit compile stages the alternate body first.

tools/stop_sites.py:62–70,216–225 builds qualified lexical owners. It omits exactly the eval1_loader top-level owner and its nested scopes in pipeline/l1/modules.py. Other functions there, similarly prefixed names and same-named functions elsewhere are unaffected. A new diagnostic **inside** that loader would also be omitted, appropriate while that whole function is evaluator-only. test_conformance_tables.py:508ff checks a nested body beside shared lowering. The README expressly skips evaluator limits. The published sites have no eval1.py, eval2.py or evaluator run.py owner. The eval1 test name at stops.tsv:290 witnesses a shared wf.py check. No compiled site is removed here. tools/render_conformance.py:456–460 drops the direct Add.__name__ assignment census explanation with its retired 0/0 rows. The IncrementalEncoder qualification remains.

I additionally ran source_sites on two temporary L1 files. In modules.py it kept lower_file and eval1_loader_extra. In another.py it kept those plus both eval1_loader and eval1_loader.exec_module. A future shared helper placed inside the excluded owner would require revisiting this boundary.

## 5 · Checks

* With BELLA_LANGDEF set to the workspace's val/langdef, the pinned interpreter returned 0 for tools/render_conformance.py with --check, --stops-sweep and --check-references individually, and for tools/stop_sites.py. Two successive make conformance-tables runs returned 0. Both files passed the original SHA-256 checks after each run. Both git diff and git diff --cached were empty each time. The final --check passed.
* For **each** commit I compared the two byte ranges outside the generated markers in docs/dialect-spec.md with its parent and ran git diff --exit-code for docs/deviations.toml, docs/DECISIONS.md, TODO.md and docs/reviews. No change. The spec markers are at lines 217 and 249. The batch diff of runtime/src/cpython_names.inc was empty as well.
* pytest.log records **288 passed, 3 deselected, 336 subtests passed** on the requested two pipeline modules and tools/tests. I used -n 0, BELLA_JOBS=1, -p no:cacheprovider and a fresh basetemp under val/a268. An xdist controller and two workers already exceed the two-process cap. Three tests in tools/tests/test_emitted_text.py invoke pipeline.build.to_cpp through tools/emitted_text.py:59–84. Two also create a spawn pool at line 130. I left these out under the explicit pipeline/build.py restriction. The authors report a full -n 2 pass. I cannot independently certify that exact check. No compiled builds or network calls were made.

The point 5 hold is on verification only. No tracked edit would supply that evidence.

| Row | Column | Old text | New text required to lift hold |
|---|---|---|---|
|This report, point 5|pytest evidence|288 passed, 3 deselected at -n 0|291 passed, 0 deselected at -n 2 on the requested selection|

The outstanding cases are test_archive, test_refused_main_keeps_own and test_refused_own_keeps_later. Recording the new result requires an actual full run where the controller, workers, test helpers and text-only calls into pipeline.build are permitted.

## Final verdicts

1. **hold** — Correct the missed partial store and the count pinned by the new test as specified above.
2. **accept** — Both publications and the account agree with the independent counts.
3. **accept** — All 14 descriptions and both availability changes are supported.
4. **accept** — The reproduced loader stop is evaluator-only. The census edit is accurate.
5. **hold** — The generators, idempotence and author-file checks passed. The full requested pytest invocation remains unverified.
