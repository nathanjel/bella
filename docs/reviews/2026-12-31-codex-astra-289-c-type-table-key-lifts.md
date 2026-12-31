| Question | Verdict | Evidence |
|---|---|---|
| A266 hold 1, directory merge | lifted as worded | Both originals, eight more collisions and the control agree. |
| A266 hold 2, allocator | allocation lifted, hold on inventory | The two reported calls now raise TypeError. Same valid-call diagnostic, stale source site. |
| Regressions | requested tests and replay pass | 24 tests, 99 expected probes, 9,048 exact suite rows, zero new differences. Hook still stops. |
| Plain class call | accept, static evidence | Identical C++ and ordinary linked path. perf absent. |
| Reference model | hold, exotic | Three seeds pass. A callable reporting a false class fools the new wrapper test. |

# A289 independent review of d0f8042b

Parent c2b3f0cf, pin CPython 3.15.2. Offline. I read CLAUDE.md, A266 and the repair account. I copied both A266 programs byte for byte. All fresh probe builds use `BELLA_ORACLE=off .venv/bin/python val/wbuild.py TAG ...` serially. [env.sh](env.sh) disables cores and bytecode and keeps temporaries local. [sitecustomize.py](config/sitecustomize.py) points the build cache at a private copy under this review. For `A289_PARENT=1` I selected [types.cpp](parent/types.cpp) and [_thread.py](parent/_thread.py) from `git show HEAD~1:...`, the only changed compiler/runtime inputs. The wrappers, slots and compiler are this checkout's. [Library keys](build.log) are 1454e229d94ffaec and fbaaa456dc237dae. No checkout or index changes. [run.py](run.py) records status, stdout and stderr, seed 0, separate processes with `-P -s` on the pin. T denotes `_thread._ExceptHookArgs`.

## Original holds

**Step's own, repaired.** [merge.py](merge.py) and [raw results](original.log). The actual operation is `object.__dir__(f)` with a fake class T and a key in the instance dict. Calling `dir(T)` alone supplies no colliding instance key. All six runs exited 0 with empty stderr.

| Key | Pin | Parent | HEAD |
|---|---|---|---|
| n_fields | ok True | KeyError thread | ok True |
| exc_type | KeyError thread | KeyError thread | KeyError thread |

**Step's own, repaired rejections.** [allocator.py](allocator.py) in the same log. Pin and HEAD both print `False` for original or `True` for delete and wrapper, then three lines `rejected`, `needs sequence`, `needs four`. Parent original stops after `rejected`. Parent delete and wrapper print `True`, `made True`, `made empty True`, `made short True`, `True (1, 2, 3, 4)` and return 0. HEAD never makes those invalid tuples. Through the three rejection checks, 3/3 agree. Whole runs agree 0/3. In each mode the pin adds `True (1, 2, 3, 4)` and exits 0. HEAD stops on the final construction with exit 70 and exactly this stderr line including its newline.

```text
bella: not implemented: _thread._ExceptHookArgs, a struct sequence (the threads milestone, [P2+])
```

**Older boundary, step's own site move.** I call this line S below. The unmodified four-item construction is the same public stop tested by pipeline/tests/test_thread.py:323,338–343. The text and Python operation survive. The throw moved from runtime/prelude/_thread.py:472–473 to runtime/src/types.cpp:4256–4266, installed by present_methods at 4281. The prelude class body now says pass. docs/conformance/stops.tsv:206 and test_thread.py are byte-unchanged. The register's site column still names the removed Python method. For the two mutations the parent bypassed this stop entirely.

## Cost

`perf stat -e instructions:u true` failed with `perf: command not found` (127). No dynamic instruction total. [loop.py](loop.py) prints 1000000 on all three runs. [cmp and digests](loop.log) agree over the entire [parent](loop-parent.cpp) and [HEAD](loop-head.cpp) C++. Each turn loads C, calls `rt::invoke_moving(t3.release(), {}, 0x0, true)`, then releases the result. `note_new_state` runs when C is made, outside the loop. Its MRO finds object's wrapper with both slot flags false. The empty init entry in object.hpp:3275–3306 leads to the ordinary type_call lookup at types.cpp:1027. The retained-allocator branch in type_call and new_slot is bypassed. No native registration, merge, class mutation or hook allocator runs per turn.

For a static cross-check I ran val/a258/asm.py on the two loop binaries and val/w177d/paths.sh on [the listings](linked/). [Counts](linked/counts) and [branch checks](linked/paths) give 505 instructions for type_call excluding padding and the cold clone on both. With names initialized, a version hit takes 52 caller instructions through lookup and 88 through call_with_first on both, a version miss 84 through that call. In particular 115–116 branch to 46, bypassing 109–112. Addresses elsewhere in the listings differ. These counts exclude callees and the rest of the iteration.

## Additional collisions

[message.py](message.py) prints the exception type, str and args without changing the merge. For exc_type both give `KeyError 'thread' ('thread',)`. The message includes the quotes. For n_fields both give `ok True`. [Full three-way log](merge.log), including the eight additional modes of [collide.py](collide.py) and a control. Each ran alone. All exit 0 with empty stderr. `ok` gives membership of thread, !added and zz_added in the result's plain strings. The final live check uses dir(T) for thread, the hit and both additions.

| Exotic trigger | CPython and HEAD, identical first line | Callback evidence on both | Parent first line |
|---|---|---|---|
| other | KeyError 'thread' | exc_value removes thread before its turn | same |
| twice | ok True False False | n_fields recurses into two further merges, deepest retires thread | KeyError 'thread' |
| pair | ok True False False | exc_type sets, n_fields deletes | KeyError 'thread' |
| both | ok True False False | nested dir sees !added first and zz_added last, both stay live | ok True True True |
| raise | ValueError inside merge | n_fields removes thread then raises | same |
| hash | ok True False False | hash, equal, hash. The armed hash does the mutation | KeyError 'thread' |
| str | ok True False False | Text(str) compares at n_fields, thread gone afterward | KeyError 'thread' |
| current | ok True False False | n_fields deletes itself. Only that hit is gone afterward | same |
| natural control | ok True False False | hash, equal. No second hash. All original names stay live | same |

The dictionary keeps the instance key's hash. To exercise a mutation in `__hash__` while merging, the hash mode explicitly calls hash(self) at equality. The control omits this call. No extra comparison is induced by testing membership of the colliding object in the output.

**Hold 1 lifted as worded.** types.cpp:1814–1866 uses the pin's fourteen own keys in insertion order, including supplied keys. It takes one snapshot per class, appends the remaining live attrs in insertion order, checks presence immediately before dict_set and then visits bases. The sorted omission index only answers membership. Replacing a key keeps its turn, deleting it removes that position before any finalizer, and reinsertion goes to the tail. This addresses both the false KeyError and the parent's extra keys in the `both` mode. The fixed initial order is specific to T.

## Additional allocator calls

[calls.py](calls.py) and [all 42 comparisons](calls.log) use one process per call to keep a stop from hiding another result. Both mutations give the same outputs as each other. In this table L(n) expands to `TypeError _thread._ExceptHookArgs() takes a 4-sequence (n-sequence given)` with the decimal length substituted. W(X) expands to `TypeError X.__new__(_thread._ExceptHookArgs) is not safe, use _thread._ExceptHookArgs.__new__()`. S is exit 70, empty stdout and the exact diagnostic above. Other results are printed to stdout and exit 0 with empty stderr.

| Call after delete or wrapper | Pin | HEAD | Parent |
|---|---|---|---|
| T(()) | L(0) | L(0) | made True () |
| T([1, 2, 3, 4, 5]) | L(5) | L(5) | made True (1, 2, 3, 4, 5) |
| T(items()) | iterated then L(2) | S | iterated then made True (1, 2) |
| T(sequence=(1, 2, 3)) | L(3) | S | TypeError tuple() takes no keyword arguments |
| T(sequence=(1, 2, 3, 4), dict={}) | made True (1, 2, 3, 4) | S | TypeError tuple() takes no keyword arguments |
| object.__new__(T) | W(object) | W(object) | W(object) |
| T.__new__(T, (1, 2, 3, 4)) | W(tuple) | W(tuple) | made True (1, 2, 3, 4) |
| class S(T) before S(...) | TypeError type '_thread._ExceptHookArgs' is not an acceptable base type | same | same |
| tuple.__new__(T, (1, 2, 3, 4)) | W(tuple) | W(tuple) | made True (1, 2, 3, 4) |
| tuple.__new__(T, items()) | W(tuple), no iteration | same | iterated then made True (1, 2) |
| tuple.__new__(T, sequence=(1, 2, 3)) | W(tuple) | W(tuple) | TypeError tuple() takes no keyword arguments |
| T((1, 2, 3)) | L(3) | L(3) | made True (1, 2, 3) |
| T() | TypeError structseq() missing required argument 'sequence' (pos 1) | same | made True () |
| T((1, 2, 3, 4)) | made True (1, 2, 3, 4) | S | made True (1, 2, 3, 4) |

With no mutation the visible wrapper is native, so visible gives a valid instance on the pin and S on both builds. Pin vs HEAD across the 42 calls yields 29 exact matches and 13 stops. Seven stops are valid constructions and six are malformed generator or keyword calls.

**Hold 2 lifted for the allocation error.** new_slot and type_call now consult the retained allocator, even though visible lookup returns tuple's wrapper. This also protects direct calls before iteration. The parent's valid-looking tuples after mutation came from the same wrong allocator.

**Older incomplete validation, newly reached after mutation.** Except for missing sequence, the native function checks only one positional exact tuple/list with all three original counts intact. A two-item generator stops before its first side effect. A short sequence keyword loses even the catchable TypeError after mutation, though the parent's message was wrong. These are real CPython differences. The unmodified parent already gives S for both. They concern checking inputs inside the deferred struct-sequence constructor. A266 explicitly permits its existing refusal. Neither reproduces successful allocation of an invalid tuple.

**Step's own inventory failure.** docs/conformance/README.md defines a site by file, function and diagnostic. [tools/stop_sites.py output](sites.log) has exactly two errors and exits 1. The entry is gone at `runtime/prelude/_thread.py:_ExceptHookArgs.__new__` and missing at `runtime/src/types.cpp:except_hook_args_new`. [site_check.py](site_check.py) found the old throw in the parent and changed only the row's site in memory. [The resulting differences list is empty](site_check.log).

## Regressions and replay

* [HEAD](tests.log) ran `.venv/bin/python val/wtest.py pipeline/tests/test_renamed_c_types.py pipeline/tests/test_thread.py refmodel/tests/test_type_key.py`. All 24 passed (1, 14 and 9). The renamed test compares both streams for the hits around thread, replacement and reinsertion, plus the wrapper, Python replacement and class-call modes. It checks valid stops separately.
* [Parent](parent-tests.log) ran the same wrapper with `A289_PARENT=1 A289_PARENT_MODEL=1`, the unchanged test_thread.py, the parent's [renamed driver](parent/test_previous_types.py), [table](parent/renamed_c_types.txt) and [key tests](parent/test_previous_key.py) and the new renamed test as a negative control. The parent's 21 tests passed. Only the new control failed, at `merge:__new__:remove`. CPython printed `KeyError thread`, parent Bella `ok True False`. The two A266 originals above independently show the original defects.
* **Step's own.** The separate [inventory test](inventory-test.log), `.venv/bin/python val/wtest.py pipeline/tests/test_conformance_tables.py::Tables::test_inventory_sites`, fails at line 293 on the two site differences above. This is outside the 24 passes.

I copied the w177d A264 [driver](matrix/matrix.py), [runner](matrix/replay.py), [oracle](matrix/oracle.py), [program](matrix/sweep.py) and inventory and ran the pin's `matrix.py ref parent head` in [matrix](matrix/). [check.py](matrix/check.py) compared both streams and statuses and checked which fields differ. [Results](matrix/check.log) cover all 301 invocations per implementation. Parent and HEAD agree byte for byte and in exit code on every invocation. The fresh pin and HEAD streams also match w177d.

| Set | Result on both revisions |
|---|---|
| [99 isolated probes](matrix/probes-ref-parent-head.tsv) | 33 initial-del, 27 read and 6 read-base match completely. 33 untouched print `('found', True)` on the pin and stop 70 with empty stdout in Bella. 99/99 expected. |
| Additional 20 controls | 9 AST and 6 subclass controls agree, 3 instance and 2 bytearray stops persist. |
| [Suite](matrix/groups-ref-parent-head.tsv) | 9,048/9,090 exact. Only rows 727–768 differ. Zero regressions. |
| Other groups | Passive 7,734/7,776, carry 522/522, pickle 519/519. |
| [Individual routes](matrix/cases-ref-parent-head.tsv) | 172/174 exact. T and BuiltinImporter differ as before. |

**Older.** Untouched stderr is `bella: not implemented: _thread._ExceptHookArgs.FIELD (CPython has it; the runtime does not yet)` even after both renames. The 42 suite rows differ only in the sorted own keys, repeated over three name states. At row 727 [the pin](matrix/runs/suite.ref) has fourteen, [Bella](matrix/runs/suite.head) only `__doc__`, `__module__`, `__new__`. The eleven missing are thread, exc_type, exc_value, exc_traceback, n_fields, n_sequence_fields, n_unnamed_fields, `__match_args__`, `__replace__`, `__repr__`, `__reduce__`. The dir field matches. The same difference accounts for passive rows 670–711.

**Older controls.** [Raw outputs](matrix/runs/) include instance.0.thread (pin `(True, ('_ExceptHookArgs', 11), ('_ExceptHookArgs', 19))`, Bella S), byte-sub and byte-own (pin prints a found lookup, Bella stops on bytearray.__alloc__, after the shared own line in byte-own), bootstrap-0 and -2 (16 pin rows versus 9 then a BuiltinImporter.__weakref__ stop), and pickle-NotShareable (three successful pin rows versus the concurrent import stop). All cited Bella stops exit 70.

For completeness I replayed the separate A258 [probe](a258-d/probe.py) with its supplied w177c and w177d executables, distinct from the fresh parent and HEAD A264 builds. [Earlier](a258-c/comparisons) and [later](a258-d/comparisons) captures agree. Main retains 4/1,814 different lines, all retains 70/2,000. For example row label 40 0 prints `Error()` on the pin and `_csv.Error()` in both. Extra, attrs and delete match 11, 3 and 1 lines respectively. Ten qualified thread and exc_type stops remain.

**Older ordinary program.** [hook.py](hook.py) assigns a function to threading.excepthook and prints the exception type's name, value, traceback frame's code name and thread name. [Full results](hook.log) have exit 0 on the pin, exit 70 and empty stdout on each build.

| Mode | CPython stdout | Both compiled programs, stderr |
|---|---|---|
| start, uncaught exception in a worker | ValueError demo _bootstrap_inner worker | bella: not implemented: creating a thread (the threads milestone, [P2+]) |
| direct, same public hook with ExceptHookArgs on the current thread | ValueError demo <module> MainThread | S |

Neither path reaches the function in Bella. Starting a worker encounters the earlier thread-creation boundary, so I included the second path to isolate construction.

## Reference model

`.venv/bin/python -m refmodel.selftest --seed N` passed on [0](seed-0.log), [1](seed-1.log) and [2](seed-2.log), each 5,040 operations over 84 worlds. [model.py](model.py) uses the pin's ordered keys and native wrapper with the three supplied attributes. [Results](model.log) give seven KeyErrors before thread and seven completions from thread onward. Deletion or wrapper assignment selects native. An ordinary Python replacement selects replacement and deletion then selects tuple.

* **Step's own, aligned for the two holds.** refmodel/objects.py:973–1014,1059–1082 keeps positions separately from missing names. runtime/include/bella/object.hpp:699–748 preserves insertion order and snapshots items. Its exchange and delete operations at 1730–1753 manage actual attrs and any view. types.cpp:630–668 commits the omission and order changes before final release. The native side table supplies what the header's physical lookup lacks. The model accepts an ordered tuple for any type. Only T gets the measured order in this runtime. Set input models the omissions-first fallback.
* **Scope.** The header flags at 1502,1605–1608 also serve writable native types despite the older comments. call.cpp:2767–2775 resets the stand-in's flags. types.cpp:4416–4436 installs the methods then records the allocator. A non-wrapper makes slot_tp_new sticky. C++ keeps the original pointer but bypasses it for T, while the model clears its override. The header uses physical lookup and a readiness check for the init cache, which excludes native classes here. The model checks allocator() for both cache selection and generic class dispatch at 2811 and 2837. It models the target via a callback. Direct wrapper safety, keyword binding, length checks and the stop are runtime decisions outside that callback model. A real subclass of T is rejected before inherited dispatch can arise.
* **Exotic, step's own model discrepancy.** [slot.py](slot.py) assigns a Python callable whose name is `__new__` and whose `__class__` property returns the built-in function type. [Pin and HEAD](slot.log) both print `replacement` then `(1, 2, 3)` after deletion. [The same callable in the model](model.log) selects `native` twice. This is a host value supplied to RefClass.set_attr, as in the kept allocator test. The model's isinstance in _new_wrapper at line 992 accepts the reported class. C++ is_new_wrapper at types.cpp:564 checks the actual Builtin kind. The model is behind the runtime for that value. [Predicate comparison](predicate.log) shows that testing the actual type keeps all three real wrappers and excludes the impostor.

## Disposition

No tracked changes. HEAD remained d0f8042b and both diffs were empty. The first sweep build created two untracked staging-cache files in build/staging/programs before I redirected that second cache. I verified the recorded entry was this review's sweep and moved both to [initial-staging](initial-staging/). Subsequent runs used the local staging directory.

Both A266 runtime holds are lifted. I would close this repair after these two small corrections.

1. Change the site of the existing row in docs/conformance/stops.tsv:206 to `runtime/src/types.cpp:except_hook_args_new`. Keep the diagnostic, standing and witnesses. Update the matching construction pointer in docs/conformance/library-map.tsv:4 and regenerate the conformance tables. The inventory test should pass. There is no need to implement thread construction.
2. In RefClass._new_wrapper use `type(value) is BuiltinFunctionType and value.__name__ == "__new__"`. Keep a regression using the callable in slot.py that checks replacement followed by tuple after deletion, alongside the retained-wrapper tests. This fixes the model without changing the runtime.

hold
