| Point | Verdict | What was checked |
|---|---|---|
| 1 | **accept** | Writable types and live dictionary |
| 2 | **hold** | Omissions and inheritance |
| 3 | **accept** | Storage and repeated writes |
| 4 | **accept** | Linked instruction counts |
| 5 | **hold** | Model and kept tests |
| 6 | **accept** | Collector comment |

# A264 — independent review of 8789b637 over 392e8628

Baseline before both changes is d885006f. Read CLAUDE.md first. Offline review, no nightly lookup.

**Overall hold.** The original live-dictionary and documentation examples generalize to all 164 registered writable types tested. One related transition still fails. After a successful assignment and deletion of an initially unimplemented name, the runtime continues to treat it as unimplemented. Points 2 and 5 give the reproduction and the changes needed.

## Scope and reproducibility

I used a local copy of the slot wrappers with the original slots.py, interpreter and support sources linked, a git archive of the HEAD pipeline, and a private build directory with links to individual warm cache entries. slot.sh disables cores, sets TMPDIR locally, prints df -h . and checks for at least 70 GiB before starting the wrapper. No network, debugger or tracing. Command paths below are relative to val/a264 unless specified. For a local rerun from this directory, prefix each builder or test wrapper with `bash slot.sh` in place of `.venv/bin/python`. The review program builds use BELLA_ORACLE=off and the unmodified val/wbuild.py. Python inputs are unannotated.

## 1. Inventory

generate.py checks the entire generated flags table, using the shortname rows and module names to resolve routes. [inventory.tsv](inventory.tsv) has one row per distinct class, including the two pairs with equal keys (locale.Error and binascii.Error, struct.error and zlib.error). All 171 keys with bit 8 clear are represented. All 174 classes including the private ABC class without a flags row had HEAPTYPE (bit 9) and actually accepted x = 1, read and deletion in the pin. Heap status alone does not establish writability.

* The assignment guard is immutable_type (call.cpp:2902–07, types.cpp:601–13,626–34,2134). For a C type it requires flags and bit 8 clear to permit a write. writable_native starts false. Only present_native_class calls register_native_names after presenting members and docs (types.cpp:1791–95,4340–68). That selects 164 of the 174 classes here. This includes the native exports (imports.cpp:1070–96), ast nodes, decimal exceptions and struct sequences. The latter have placeholders before registration which are replaced in place (bootstrap_c.py, types.cpp:4071). Direct note_prelude_class alone does not set the marker.
* The ten controls use ordinary heap behavior. Five use type() in C++ (ExceptionGroup, NotShareableError, Empty, herror, gaierror). DecimalTuple is explicitly excluded by `__python_classes__`. DynamicClassAttribute, _GeneratorWrapper and BuiltinImporter are Python classes. The private _abc_data sets heap_type itself (abc.cpp:404–13). A table row alone does not cause registration.

### Differential

generate.py writes oracle.py and sweep.py from the inventory and body.txt. The only program difference is the pickle helper. CPython 3.15.2 runs with -P -s, warnings ignored and seed zero, also set for Bella. The build commands in slot.sh were `BELLA_ORACLE=off .venv/bin/python val/wbuild.py head sweep.py` and, once in the parent archive, `BELLA_ORACLE=off .venv/bin/python val/wbuild.py parent ../sweep.py`. 121G available for each. The two emitted main modules compare identical. The initial HEAD program in first/ hit an import stop after 186 lines. I separated by-name resolution and the bootstrap lookup from the uninterrupted sweep. A first archive command ran from the wrong subdirectory, corrected before the single parent build. That build was useful because one row can show both an older omission and a repaired mutation.

`matrix.py ref parent head` compares return code, entire stdout and entire stderr for each invocation, with no row filtering. groups-ref-parent-head.tsv, cases-ref-parent-head.tsv, probes-ref-parent-head.tsv and runs/ contain the results. `phase.py ref parent head` repeats each route at each stage in a fresh process (phases.tsv). A second complete run reproduced all three comparison tables, phases.tsv, by-row.tsv and by-phase.tsv byte for byte. Phase 0 uses the original type, 1 assigns Elsewhere_264, and 2 assigns that then the original public name. The continuous version changes a single type twice without a restart. carry leaves a new attribute, a deleted entry where selected and a new doc in place across both writes.

Each suite row contains route, phase, action, result, sorted own keys, dir, vars.get, name, qualname, class repr and instance type identity. I call the method and property on the instance, shadow and delete `__str__` even for types with no suitable native override, and add, delete twice and restore an ordinary non-inherited name. I additionally exercise a native override on 138 and a native non-inherited name on 149 of the 164 marked types (inventory.tsv lists the choices). setattr replaces an existing entry and adds a fresh one. `__module__` supplies the replacement where no ordinary leaf is selected. Doc values are a string, None and a list. Deleting `__doc__` raises TypeError and preserves the list. All stages check restoration. The thread stand-in's instance checks run separately.

| Mode | CPython rows | Parent | HEAD |
|---|---:|---|---|
| suite | 9090 | exit 70 after 7, `typing.Generic.__init_subclass__` | 9090, 42 different |
| passive, skipping the two potentially stopping lookups | 7776 | 4581 different | 42 different |
| carry | 522 | 492 different | all equal |
| pickle, 173 routes | 519 | all equal | all equal |
| pickle, NotShareableError | 3 | exit 70 before output | same stop |
| 522 separate type/phase runs | 522 runs | 449 stops | 517 exact, 3 thread differences, 2 bootstrap stops |

The complete modes exit 0 with empty stderr. Of the 522 phase runs, the parent stopped on 138 inherited reads and 11 non-inherited reads **per phase** plus the two bootstrap stops. HEAD repaired all 447 native stops. 172 of the 174 individual three-stage runs now match whole. The other two are the thread and bootstrap routes.

**Row report.** [by-row.tsv](by-row.tsv) gives each differing row by suite, line, type, phase, action, verdict, origin and field differences. [by-phase.tsv](by-phase.tsv) lists the separate runs through the first stop, including each named stop. Use ledger.py to regenerate. The parent suite's early stop makes a single whole-run subtraction misleading. The ledger labels the evidence explicitly. For the suite, 2,931 repaired rows are observed in isolated phase runs, another 2,055 in passive, and 414 later native-delete failures follow by source only. Those 138 types × 3 first stopped on native-base. All 138 leaf names have own table rows, no inherited or metaclass answer, so the parent's unconditional refuse_in would have stopped there too. No post-stop output is attributed to that binary. Counts for overlapping modes must not be added.

* **Repaired by HEAD.** All 164 marked types now expose the added names, suppress deleted supplied names, expose inherited answers and retain live docs across both writes. The parent missed additions in dir, kept deleted names and masked docs wherever the table had nonempty text. _ast.Tuple also regains ast.py's dims. The 492 differing carry rows are exactly 164 × 3. This includes types with the same tp_name. No new differing row was introduced by 8789b637 in the measured comparisons. The step still has the point 2 regression from 392e8628.
* **Origin.** At d885006f, types.cpp:1757–65 and 2201–06 used the then-current name to select the whole table and static text. call.cpp's table_name returned c->name. With the original table selected those issues are older. With an out-of-table name the old code used live attrs and skipped the table refusal. Those failures in 392e8628 are the step's own. For phase 2 the public short name usually selects the old table again. The 16 routes with no such short table are listed at the end of ledger-summary (including ast.AST and the struct sequences). Here phase 2 also exposed the step's regression. _csv.Error's short name selects the other Error table, which already ignored additions before either commit. This origin classification is by inspection of d885006f.
* **Left, older.** Suite lines 727–768, all 14 actions in each phase on _thread._ExceptHookArgs. The missing own keys are the eleven names in point 2. dir covers those but misses inherited `__add__`, `__class_getitem__`, `__contains__`, `__getitem__`, `__getnewargs__`, `__iter__`, `__len__`, `__mul__`, `__rmul__`, count and index. The old prelude stand-in has object as its base instead of tuple. In each phase start, delete, set-existing, restore and end retain just those differences. add, method, property, base and set-new now include the added names. string, none, object and del-doc now give the live document. Thus 15 rows left as they were and 27 partly repaired, with the same older residual. The separate instance probe gives identity True and the method and property results on CPython. Both Bella versions exit 70 at the existing threads-milestone constructor stop in all phases.
* **Left, older control.** The extra deletion of `_frozen_importlib.BuiltinImporter.__weakref__` gives AttributeError on the ensuing read in CPython. Both binaries stop after nine rows, before native-delete, in phases 0 and 2. All 16 rows match in phase 1. This is a Python bootstrap class. The independent bootstrap_class_scope branch in call.cpp:2630–32 and imports.cpp:1808–17 still keys off the public binding and unconditionally refuses a missing recorded name. It predates both commits. The uninterrupted suite uses `__module__` for its setter and the added name for its deletion.
* **Left, older boundary.** CPython uses dumps/loads and checks identity. Bella compiles the pin's _getattribute and whichmodule and checks the resolved global, as pickle itself is outside the closure (dialect spec §3, P2+). There are 510 successful resolutions and nine matching PicklingErrors for the two _json factories and the private ABC class across three phases. CPython also succeeds three times for _interpreters.NotShareableError. The compiled helper stops at the first import of concurrent, before any of these three rows. The required concurrent.interpreters is outside closure.lock.json. The compiled check only tests global lookup.

## 2. A replaced omission stays active

**Hold, the step's own after rename.** Minimal class-only reproduction, independent of the thread constructor.

```python
import _thread
T = _thread._ExceptHookArgs
T.__name__ = "Elsewhere_264"
T.thread = 42
del T.thread
print("thread" in dir(T), "thread" in vars(T), flush=True)
print(hasattr(T, "thread"))
```

CPython gives False False then False. Bella gives True False then exits 70 naming _thread._ExceptHookArgs.thread. The expanded run is `./sweep-head read 1 thread` versus `.venv/bin/python -P -s oracle.py read 1 thread`. It also reads the assignment, deletes twice and tries the lookup before hasattr. That first lookup stops the compiled program. The original C entry was replaced. Nothing should resurrect it.

I used every _thread._ExceptHookArgs omission in conformance/names-baseline.txt at each of the three stages, in separate processes. The nine names with no base answer are `__match_args__`, `__replace__`, exc_traceback, exc_type, exc_value, n_fields, n_sequence_fields, n_unnamed_fields and thread. `__reduce__` and `__repr__` have a base answer. [probe-diff.tsv](probe-diff.tsv) lists each different row, counting a named stop at the read that would have printed the next line. Probes and status are itemized by action, phase and name in [probes-ref-parent-head.tsv](probes-ref-parent-head.tsv). In all 99 thread name probes the two compiled revisions behave alike. For the possible outcomes below, the comparison includes output up to any stop.

| Action | CPython | Bella |
|---|---|---|
| untouched × 33 | hasattr true | 70, original qualified name as required for an actual omission |
| initial-del × 33 | first succeeds, second AttributeError, dir retains just the two inherited names | AttributeError twice, all eleven still in dir |
| assign then delete, read × 27 | 42 while present, absent from vars and dir, second del AttributeError, read AttributeError, hasattr false | 42 while present, absent from vars, second del AttributeError, still in dir, read stops 70 |
| assign then delete, read-base × 6 | dir true, second del AttributeError, lookup is the base entry | same dir and second del, then refuse_shadowed stops 70 |
| class S(T), bare or own thread | TypeError | TypeError in all phases, T is final |
| S(ast.Add), delete Add._field_types | second del AttributeError, absent on S and instance | HEAD matches, parent 70 |
| same with S._field_types = 14 | own 14 through class and instance, absent after deleting own | HEAD matches, parent prints 14 then 70 |
| S(ast.Add), delete Add._fields | both reads identical to the next base | HEAD matches, parent 70 |
| S(bytearray), omitted `__alloc__` on base | own 13 wins on S and instance, deleting it or starting bare finds the inherited method | own 13 wins, then intentional named E-05 stop, also when bare |

Only the thread stand-in in this writable set has genuine missing own entries. Since it cannot be subclassed, bytearray supplies the independent subclassable omission control. Its refusal is older and intentional. The nine AST subclass cases are all repaired. The original-name cases were older, the out-of-table cases were the step's own.

**Cause and origin.** types.cpp:1791–95 freezes a vector of missing names, merge_class_dict always unions it back, and native_omission searches that original vector forever. Neither type_setattr_generic nor type_delattr_generic updates it. call.cpp:2622–28,2818–24,2888–94 therefore still treat a deleted replacement as a missing implementation. A direct first deletion fails even earlier at types.cpp:631. The incorrect first deletion and refusal at the initial dotted key are older. At d885006f a rename away or back to the short _ExceptHookArgs lost the dotted key. For the nine non-inherited names that happened to give correct absence after replacement. 392e8628 brought the stale dir and false refusal to both renamed states, and 8789b637 leaves them. For the other two, the old stand-in could only expose object's implementation. That is correct for `__reduce__` because tuple inherits it. CPython uses tuple's own `__repr__`, so that wrong base is older. The new false refusal after replacement is the step's own for both. On untouched omissions preserving the original named stop through a rename is correct.

## 3. Ownership and stress

The vector elements are substrings of CPYTHON_NAMES[].key (constexpr views of literals in cpython_names.inc, call.cpp:2780–87). Neither the lookup prefix, the temporary vector, an interned probe nor the public name owns those bytes. The local static map owns the vectors. Their keys are addresses of classes already made IMMORTAL in note_prelude_class (call.cpp:2708–12). No map entry for a normal subclass. There is no retained span across mutation. Sorted generation and prefix scanning preserve the order needed by binary_search.

ClassObject::table_key initially borrows its own std::string name (object.hpp:1650–57,1801–10,2014–23, call.cpp:2711). The prelude finishes prefixing before taking the view. Objects stay put, including across growth of the map of unique_ptrs. set_type_name validates first, then interns the **old key** before changing even an inline name (types.cpp:2137–49). The intern table owns independent Str objects by unique_ptr and never evicts (object.hpp:662–94). Later writes find the same key. given_names keeps the latest non-interned user object, replacing or erasing its predecessor. Ordinary subclasses have an empty key, and forget_class releases their assigned names (types.cpp:2092–2118, object.hpp:3862). I found no live dangling access. Static teardown can leave an inert view in an immortal class after the intern pool is destroyed. No destructor dereferences it. The omission literals themselves last through teardown. This depends on registration remaining one-time. The internal tp_name initialization intrinsic is not a second public setter.

Built with `BELLA_ORACLE=off .venv/bin/python val/wbuild.py head stress.py`, stress.py cycles _ast.Add through distinct long names, deleting _field_types, checking hasattr and dir, restoring and checking identity and the new name every turn. stress.build records 122G free. The allowed builder has extra flags for Python units and the link, no sanitizer flag for the runtime C++ objects, and links a whole-archive mimalloc override (pipeline/build.py:187–200,225–35,1214–26). The object-test recipe instruments the header in standalone tests. I used the requested plain-program fallback. Three /usr/bin/time -v runs each, peak RSS in KiB from time-*.

| Turns | First | Second | Third |
|---|---:|---:|---:|
| 1,000 | 35404 | 35872 | 35660 |
| 10,000 | 35844 | 35860 | 35588 |

All outputs match CPython. Ranges overlap, with no evidence of proportional retention. RSS alone cannot exclude a small leak.

## 4. Linked costs

I ran val/a258/asm.py in linked/ against the retained linked siblings val/a258/probe-258 (392e8628) and val/w177b/review/probe-177b (8789b637), without replaying either program. linked/counts and the numbered listings exclude padding, with cold clones separate. Normal symbol counts reproduced.

| Symbol | Parent | HEAD |
|---|---:|---:|
| builtin_class | 275 | 273 |
| make_class | 2864 | 2862 |
| type_doc | 90 | 83 |
| refuse_shadowed | 84 | 80 |
| refuse_in | 84 | 84 |
| refuse_shadowed first-bucket hit | 39 | 35 |

A read of [].append, "".join or {}.get on an exact instance takes ops.cpp:1499,1645–1702 into generic_getattr[_given] (types.cpp:648–88), type_lookup and, on a hit, refuse_shadowed then descriptor binding. No ordinary read path examined gained an instruction. linked/more.py broadens the symbol selection of the same disassembler, and linked/paths.py compares mnemonics and intra-symbol branch destinations by instruction index. All fourteen compared normal sequences match (linked/paths), including getattr_site 29, getattr_impl<false> 1116, generic_getattr_given 240, type_lookup 33, descr_get 1288, bind_builtin 108 and load_method 753. A method **call** can skip binding through ops.cpp:1580–94.

The changed check returns at 0–29 plus 43–51 before and 0–26 plus 40–47 now. A bucket collision adds the same 13-instruction loop on either side. An empty bucket or a miss continuing into another base uses the corresponding blocks at 52–83 and 48–79. The new helper is off the direct hit, on the cold branch after a class-dictionary miss and a table hit. Registering names does cost work on presentation. refuse_absent_data_descriptor grew from 794 to 832 normal instructions (cold 77 to 43), a store/delete check, outside these reads. Counts are for fixed branches on these binaries. Pointer hash bucket placements can vary.

## 5. Model and retained regression

The header adds just the marker for this rule. The registration and dir implementations are in the runtime sources. types.cpp:1779–1814 and 2481–83 implement the RefClass rule from objects.py:970–85 for writable classes. Take the final table name, install the attributes, snapshot table names minus own entries, merge the two sets before descending through direct bases. The runtime captures the key in note_prelude_class before finishing the attributes. The snapshot follows installation. The model forms a set union with live names on the left. The runtime inserts omissions first, then live attributes. This yields the same set of string keys and sorted dir. There is no iteration order promised by the model. The static table and `type.__abstractmethods__` exceptions are extra runtime cases. RefClass.lookup itself returns None on a completely missing name. Only the runtime adds the named refusal. The commit does not establish edit chronology.

kept.log records three passing tests in one run through val/wtest.py with pipeline/tests/test_renamed_c_types.py and refmodel/tests/test_type_key.py (-n 1, 121G). kept.py reruns the fixture inputs on the pin and the same linked test binary with seed zero and warnings ignored. kept-counts and kept/ retain results.

| Mode | CPython lines | Bella lines | Why |
|---|---:|---:|---|
| default | 3168 | 3168 | Includes 1044 PicklingError records |
| attrs | 1725 | 1725 | 174 × 3 × 2 plus three thread rows and 113 × 3 × 2 AST rows |
| delete | 1041 | 1041 | 113 × 3 × 3 plus six inherited reads and two members × 3 × 3 |
| extra | 2088 | 2088 | 174 × 3 × 4 |
| thread | 1 | 0 | Separate expected constructor refusal, Bella exit 70 |

All four successful modes match byte for byte including stderr. The standalone thread refusal also matches the driver’s explicit expectation. A return to table-only dir would fail on the first new attribute and on _field_types disappearing. Restoring unconditional refusal would stop delete. Always returning static nonempty documentation would fail the descriptor, None and string rows. The descriptor result records whether the instance is None and the owner’s qualname. It would miss a different owner with the same qualname. The next stage also observes the previous “revised”. I reasoned from the rows because changing the C++ would need a build.

The test misses a real failure. Permanently retaining every initial omission even after a successful replacement and deletion is exactly what HEAD does. attrs asks only about untouched thread and exc_type. The test never replaces these. It checks additions and removals in a single stage but does not keep a new ordinary name or a deletion live across the next rename. The independent carry run does. Also, the AST branch selects on the current vars, so synchronized removal of that branch in the common source could pass without a count assertion. Present counts rule out an empty branch today. The common Python driver compares whole streams to a live oracle. It has no explicit new count assertions. Full pickle support remains P2+.

`.venv/bin/python val/wmake.py object-test` passed (122G free at start, [object.log](object.log)). The header, model and CPython agreed for 3,000 and 3,022 operations, then 1,020 and 1,042 under ASan/UBSan. The sanitized reentrancy and state checks also passed.

**Coverage gap, this commit.** The object-test target (Makefile:139–164) uses the binding and the reentrancy and state executables with object.hpp, without types.cpp or call.cpp. None of the registration, dir or omission guards runs in that target. The oracle does not call RefClass.register_native_names or dir_names. The new refmodel/tests/test_type_key.py checks the snapshot itself. The pipeline fixture separately exercises some of the real behavior.

The independent [test_model_gap.py](test_model_gap.py) compares the transition in the model with the pin, restoring the original CPython member in a finally clause. Running val/wtest.py test_model_gap.py -n 1 fails as expected at line 19 (model-gap.log). After registration with thread and exc_type missing, assigning thread, renaming and deleting thread, lookup returns None but dir_names still includes both names. CPython retains only exc_type of the two. The immutable snapshot at objects.py:978 and the mutation methods at 1011–42 have no transition for this case.

## 6. Collector comment

One useful explanation went away. object.hpp:1503 and 1616 still identify the missing HAVE_GC flag and the unvisited fields. They no longer say explicitly that the collection never walks such instances and their outgoing counts act as external references. That follows from walked and visit at 4101–06 and the trial deletion algorithm. The separate per-field filter is at 4122. call.cpp:2734–40 still explains both controls together for prelude classes. This commit's documentation loss is minor. Keeping “Their outgoing references count as external during trial deletion” beside gc_untracked would help. No change in collector logic.


Final tracked tree and index diffs were empty. HEAD remained 8789b637.

## Final decisions

1. **accept** for supplied names, public metadata and live documentation. The thread stand-in's missing surface and the separate bootstrap and pickle limitations are older. Replaced omissions are the hold in point 2.
2. **hold** for a replaced omission. Maintain the still-unimplemented own names per class. Retire a name on successful replacement, before any finalizer can observe a subsequent deletion. A failed write must leave the entry active. For a direct deletion of a still-omitted own name, consume it once, invalidate the class and subclass caches and succeed. A second delete must raise AttributeError. Use the same remaining set for dir, absent, shadowed and data-descriptor checks. Preserve other untouched stops by the original key, including on a second rename. Let deleted names reach the real next base or AttributeError. Check identity against `tuple.__repr__` and `object.__reduce__` explicitly. Comparing solely to the stand-in's own base could pass with the wrong MRO. Rerun the isolated probes in all phases.
3. **accept** for ownership and measured retention, with the plain-program qualification above.
4. **accept** for ordinary instance reads and the checked instruction counts.
5. **hold** for the same omission transition in the new model and tests. Model active omissions after replacement and direct deletion first. Keep a model assertion and compiled-vs-pin rows for assigning then deleting an omitted no-base name and an override, direct and repeated deletion, before rename, away and back. Check dir, vars, lookup and a separate untouched named stop. Include a subclass with its own entry over a missing base entry in the model. The pipeline comparison must fail on 8789b637 and pass with the point 2 repair.
6. **accept** for the shortened comment. Restoring the external-count explanation is optional.
