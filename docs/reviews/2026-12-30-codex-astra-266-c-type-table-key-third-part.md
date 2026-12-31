| Point | Verdict | Finding |
|---|---|---|
| 1. Model, runtime and reentrancy | hold | This step can raise KeyError for a key already merged in CPython. |
| 2. Tuple base and instance behavior | hold | This step opens a tuple allocator path after `__new__` mutation. |
| 3. Isolated probes and suite | accept | 99 expected outcomes. 42 older own-key differences. |
| 4. Linked costs | accept | Six unchanged counts. |
| 5. Kept regression | accept | Covers A264 point 5. Fails as intended on the parent. |

# A266 independent review of 6a4d2588 over 8789b637

Read CLAUDE.md first. Offline, no nightly query, builds, tracing, debugger or core dumps. Paths below are relative to the worktree unless specified. Throughout, `T = _thread._ExceptHookArgs`. I checked HEAD and both tracked and staged diffs at the end. HEAD stayed at 6a4d2588 and both diffs were empty.

**Overall hold.** The original deletion and finalizer failures are repaired. Two new observable differences remain. The reentrant directory merge can raise after a key should already have been copied, and changing the base opens a tuple allocation path when `__new__` is deleted or replaced by a built-in wrapper. I ran both counterexamples on CPython 3.15.2. The Bella conclusions for these two are from source. Neither supplied executable accepts an arbitrary program, a comparison callback or a mutation of `__new__` followed by construction.

## 1. Model, header and runtime

### What agrees

**This step.** I read the model and its tests first. The worker's model-red.log shows four failing tests. The account reports green model tests and self-checks before the header edit. A single commit cannot independently establish edit chronology. I directly ran all six functions in refmodel/tests/test_type_key.py and six additional model cases with [model_check.py](model_check.py), using `PYTHONPATH="$PWD" .venv/bin/python -B -P -s val/a266/model_check.py`. [All passed](model.log). No C++ test was built.

* refmodel/objects.py:970–1050 stores the missing own names at registration. Lookup checks each class's own dictionary, then its omissions, then the next class. The tests cover the inherited descriptors, a child with its own answer over an omission, invalidation of both versions, a failing view store and deletion from `__del__`. The child case cannot use T in a real program as T is final.
* types.cpp:1787–1809, 4369–4398 registers after presentation, by immortal class address. call.cpp:2708–2716, 2779–2787 gives it the original key and the vector its literal-backed sorted views. Erasure preserves that search order. set_type_name (types.cpp:2166–2180) validates, interns the original key before writing the name, and never derives the table key from the replacement. Two renames preserve the stop, even with other omissions retired.
* ClassAttrs::set bumps the class and descendants before the map write. The model bumps just after its first store. NameMap::set (object.hpp:713–723) uses interned pointers and rolls back an index insertion if appending fails. exchange_attr (1730–1746) keeps the replaced owning count, takes the new count and updates the optional view. dict_store (1140–1150) can release the view's old count here, earlier than the model's decref(stale). The displaced attrs count still keeps that same object alive. Neither internal ordering difference lets its finalizer run early. A throwing view write restores or removes the attrs entry and drops the new count. The admission checks precede exchange and the omission is still active on either store failure. A version can advance conservatively. Only the model was fault-injected.
* types.cpp:602–619 retires after exchange returns and before decref(old). The model discards unconditionally. The C++ old.is_unset() shortcut works because initially omitted names have no physical own value, and the first successful program write retires them. A later write displaces a real object only after retirement. The first write has no old finalizer. The second can run one. No subsequent write-back undoes its changes to any of the eleven. A real deletion updates attrs and view before final release. A direct omission deletion erases once and explicitly bumps descendants (631–643). A second delete finds neither and raises AttributeError even with an inherited answer.
* The header walk/cache only knows actual entries. For these names the public lookup paths implement the model's precedence. types.cpp:425–445 checks shadowing before binding. call.cpp:2818–2825 stops at the first supplied own answer, checking earlier table hits. Total misses go through refuse_absent_attribute and refuse_in (2846–2857, 2626–2634). The cached member/getset classification at 2875–2895 also consults refuse_omission (2622–2625). All three use active_native_omission (types.cpp:2510–2513). On a class store the data-descriptor test is on the metaclass. dir uses the same vector and live attrs, then bases. The caveat below concerns when each key is consumed.

### Caller audit and reentrancy

Normal class stores reach type_setattr_generic via ops.cpp:1945 and types.cpp:621–628, or directly via `type.__setattr__` (1764–1769). I found no remaining ClassObject::set_attr caller that writes any of the eleven on the registered thread type.

| Remaining calls | Why no retirement is missed |
|---|---|
| types.cpp:1423–1425, 4043, 4332, 4364, 4388–4390 | Creation namespace, default doc/hash, sentinel, weakref and presentation before registration or on another type. |
| types.cpp:1539, 2219, 2229–2274, 2301, 2372 | Fixed abstract methods, module, annotation/cache, type parameters and doc keys. None intersects the eleven. |
| imports.cpp:1095, 1314, 1527, 2997–2998 and context.cpp:57 | Module normalization, new dictionary view subtype, private construction helper, module docs and Context.run. The variable-name _bella_class_set is injected into _typing, used for `TypeAliasType.__qualname__` at _typing.py:1022. |
| call.cpp:4641, 5259, 5317–5318 | Restore initial import-system class entries at shutdown (5473–5477), install built-in methods and fill missing docs. No restoration of a missing T entry. |
| runtime/tests/object_binding.cpp, object_reentrancy.cpp, object_state.cpp | Standalone header fixtures, no registered thread class. |

The header convenience setter still releases the exchanged value immediately. A future general program writer could not use it to insert an active omission. The conclusion above concerns these eleven keys. Separate state such as the abstract flag and allocator slots has its own update timing.

[finalizer.py](finalizer.py) exercises the deciding program on the pin. After T.thread = Old(), a rename and T.thread = 42, `__del__` sees 42 through both reads, renames T to Inside and either deletes, writes 73 or leaves the name alone. The result survives the outer return and a rename back, respectively absent, 73 and 42 ([delete](finalizer-delete.log), [assign](finalizer-assign.log), [rename](finalizer-rename.log)). The model agrees with and without a view. No half-written omission state is visible by this route. The kept binary logs cover the deletion variant only. For a runtime failed-write check a binding would need to force a view-store exception on the first insert and then check the original named stop and dir membership.

### Hold 1 — false KeyError during reentrant merging, this step's own

Run `PYTHONHASHSEED=0 .venv/bin/python -B -P -s val/a266/merge.py n_fields` and repeat in a fresh process with `exc_type`. [The program](merge.py) uses the kept fake `__class__` technique. Its instance key hashes like the chosen name. On equality it assigns T.thread = 42 and immediately deletes it. It observes only success and membership or the exception, without relying on the order printed by `__dir__`.

| Collision | CPython 3.15.2 | 8789b637 by inspection | 6a4d2588 by inspection |
|---|---|---|---|
| [n_fields](merge-n_fields.log) | ok True | ok True | KeyError thread |
| [exc_type](merge-exc_type.log) | KeyError thread | ok True | KeyError thread |

The pin's actual own order in [thread_pin.log](thread_pin.log) puts exc_type before thread and n_fields after thread. With n_fields the result already contains thread when equality runs. On the parent the omission vector was unchanged by the successful assignment and deletion, so the merge still included thread. On HEAD, call.cpp:2779–2787 takes the order from cpython_names.inc:3511–3524, which puts **both** collision names before thread. types.cpp:1813–1826 snapshots that sorted vector, the assignment shrinks it and the deletion removes the live replacement. At thread the size differs, binary search fails, attrs lacks it and the new code raises. The snapshot fixes iterator validity. It cannot determine which names CPython has already merged from alphabetic order. The order difference is older. The wrong exception on this successful parent path is new. The model's dir_names set cannot express this callback.

**Lift 1** by modeling and then implementing a snapshot of the logical own keys in the pin's insertion order for this merge, including supplied keys and omissions together. Retain the position on replacement, remove it on deletion, append on a fresh insertion. Recheck presence at each key's turn against live attrs or the remaining omissions. Raise only for a snapshotted key gone before its turn. Do not append keys added in callbacks by taking a second live snapshot afterward. Keep the sorted membership index independent of iteration order. Add both collision directions to the differential test, retaining the existing direct-deletion collision and the ordinary omission tests.

## 2. Tuple base

[thread_pin.py](thread_pin.py) ran with `PYTHONHASHSEED=0 .venv/bin/python -B -P -s val/a266/thread_pin.py` ([output](thread_pin.log)). I also ran [class_checks.py](class_checks.py) on both binaries and their twins ([output](class_checks.log)). After two renames, probe-177c stop `__base__` Away _ExceptHookArgs prints tuple. The class probes found the tuple methods for length, indexing, iteration, equality, hashing, `__getnewargs__`, count and index. Untouched `__repr__` and `__reduce__` gave the expected named stops.

**This step corrects the class hierarchy.** T's MRO is T, tuple, object. The class remains final. **Older limit.** runtime/prelude/_thread.py:471–473 still defines its own variadic `__new__`, calling _bella_refuse immediately. It does not use the struct sequence implementation at bootstrap_c.py:760–850. In each sweep instance mode T((None,) * 4) stops 70 with the threads milestone diagnostic and empty stdout before any instance checks. The pin prints the identity, method and property row in each case. The ordinary suite explicitly uses x = None for T. The class change therefore proves no end-to-end instance support.

| Operation | CPython 3.15.2 on a = T((1, 2, 3, 4)) | Bella with the normal constructor |
|---|---|---|
| Construction | Exactly four items from an iterable. List, string and iterator work. Accepts sequence= and optional empty second dict, including dict= by keyword. No argument, wrong length, four positional fields, noniterable, duplicate sequence, field keywords, non-dict second argument and nonempty dict with duplicate or unexpected fields all raise TypeError. | Ordinary T(...) hits the existing named stop without the struct sequence argument checks, even for wrong lengths. |
| Type and fields | type(a) is T and isinstance(a, tuple) are true. Fields in order are exc_type, exc_value, exc_traceback, thread. Counts 4, 4, 0. | issubclass(T, tuple) follows from the real base. A genuine T instance would be a tuple. The field descriptors and counts remain omitted. |
| Length, indexing, unpacking | len 4, a[0] = 1, a[-1] = 4, a[1:3] is the plain tuple (2, 3), a[4] raises IndexError. Four-way unpack gives 1, 2, 3, 4. | Inherits tuple's `__len__`, `__getitem__`, `__iter__`, count and index. Ordinary construction stops first. |
| Repr | `_thread._ExceptHookArgs(exc_type=1, exc_value=2, exc_traceback=3, thread=4)`. After rename the prefix follows the assigned name. After deleting `__repr__`, repr(a) is (1, 2, 3, 4). | Untouched `T.__repr__` stops by name. After deletion lookup reaches `tuple.__repr__` by identity, fixing the old object base. No normal instance repr. |
| Equality and hashing | Equal to the same tuple both ways and another equal T. Unequal to the reversed tuple and the same items in a list. Same hash as the tuple, interchangeable as a dictionary key. A contained list makes hashing raise TypeError. | Tuple's `__eq__` and `__hash__` are inherited. No normal instance reaches either operation. |
| Pickle | `a.__reduce__`() gives (T, ((1, 2, 3, 4), {})). Protocols 0–5 round-trip a to a distinct equal T and T to itself. Class and instance still resolve after both name changes. A real traceback in the hook sample prevents pickling (TypeError). | Untouched `__reduce__` stops. Deleting it exposes `object.__reduce__` through tuple. `__getnewargs__` is inherited. Sweep pickle proves only global identity for T in all three phases via whichmodule and _getattribute. Full pickle is P2+ (spec §3). |

**Hook, older limit.** The pinned Lib/threading.py:1395–1442 imports the two _thread exports as ExceptHookArgs and excepthook. Both aliases and `__excepthook__` identity checked true. The namedtuple and Python field-reading fallback is only for ImportError. Thread saves an invoker at 1081 and calls it on an uncaught exception at 1221. Lines 1445–1493 choose the current hook or saved original, construct `ExceptHookArgs([*sys_exc_info(), thread])`, call the hook with that single object, report hook failures via sys.excepthook and clear the reference in finally. I invoked it on the current thread without starting a thread. A replacement hook received T with the same exception triple and thread. The native default ignored SystemExit, printed the thread name and ValueError for the other sample, returned None and rejected a plain tuple. Bella exports both names so the fallback does not supply a working constructor. Its _excepthook at _thread.py:604–609 rejects keywords, wrong arity and even every single argument with TypeError. Thread creation itself stops at 625/649.

### Hold 2 — a formerly rejected tuple allocation now succeeds, this step's own

A deciding program is

```python
from _thread import _ExceptHookArgs as T
del T.__new__
print(T.__new__ is tuple.__new__)
try:
    tuple.__new__(T, (1, 2, 3, 4))
except TypeError:
    print("rejected")
```

[allocator.py](allocator.py) checks this with [deletion](allocator-delete.log), [`T.__new__` = `tuple.__new__`](allocator-wrapper.log) and [no mutation](allocator-original.log), each on a fresh pin. Both mutations give True then rejected. CPython keeps its struct sequence allocator. T() and T((1, 2, 3)) still raise TypeError and the four-item form works. The normal named stop remains an acceptable implementation boundary here.

In 8789b637 the explicit `tuple.__new__` call failed the subtype test at types.cpp:101–102. It gave the right exception class by a different check. In HEAD the tuple base makes that test pass. With the original `T.__new__` still present, new_slot distinguishes the prelude function from tuple's allocator. But note_prelude_class resets slot_tp_new and stored_new_wrapper (call.cpp:2713–2716), and note_new_state skips native classes (types.cpp:547–578). After either mutation, static_base and new_slot (47–60) find tuple's very same built-in `__new__` on T. The comparison at 105–107 thus succeeds. tuple_new_m (1553–1566, installed at 4541) allocates a TupleInstance of T directly. The old subtype rejection has become success. There is no intervening struct sequence validation.

This also reaches type_call (982–1009), which chooses the visible wrapper, and object_init (899–908), which permits the arguments with a non-object allocator. For example, after assigning the wrapper, T((1, 2, 3)) previously failed the tuple subtype test and now makes a short tuple. The underlying use of live lookup for native allocator history is **older**. The parent could already choose object's allocator after deletion. The newly successful tuple calls are **this step's own**. The supplied binaries cannot exercise this mutation. No ordinary unmodified construction path that used to work was lost.

**Lift 2** by retaining the native allocator identity and call target independently of the visible `__new__` for this writable type. Deletion or installation of a built-in `__new__` wrapper while the native slot is active must preserve that slot. Use it for both wrapper checks and type_call, keeping the correct tuple base, visible lookup, existing constructor refusal and normal handling of a genuine Python replacement. Add separate checks for the explicit tuple wrapper rejection and for T(...) after each mutation, so a constructor stop cannot conceal a successful direct allocation. Full thread or pickle support is unnecessary for this repair.

## 3. Independent replay

I copied A264's matrix.py, replay.py, oracle.py, compare.py and inventory.tsv to [matrix](matrix/), linked conformance and the supplied sweep-177c there and changed only the matrix pool size from four to one. The driver plus one child ran at a time, cores disabled, bytecode writes off. From there I ran the worktree's .venv/bin/python -B matrix.py ref 177c with PYTHONDONTWRITEBYTECODE=1. The runner sets seed 0, ignores warnings and uses -P -s on the pin. [audit.py](matrix/audit.py) checks full streams, exit status, membership of the 99 cases, exact diagnostics and the previous A264 captures. See [audit.log](matrix/audit.log), [probes](matrix/probes-ref-177c.tsv), [groups](matrix/groups-ref-177c.tsv), [cases](matrix/cases-ref-177c.tsv) and [raw streams](matrix/runs/).

| Mode | Count | Observed outcome at original name, Elsewhere_264 and restored short name |
|---|---:|---|
| untouched | 33 | Pin prints ('found', True). Bella stops 70 with empty stdout and exactly the original qualified name and reason, including after both renames. Identical stderr to A264 HEAD. |
| initial-del | 33 | Whole match. First succeeds, second raises AttributeError. Only the inherited pair stays in dir. |
| read | 27 | Whole match. Lookup and vars give 42, dir includes it. After deletion the second delete and read raise AttributeError, hasattr is false and both collections lack it. |
| read-base | 6 | Whole match. After the same store and deletion, absent in vars, present in dir, repeated deletion raises AttributeError, lookup identical to the base answer. |

The stop line is `bella: not implemented: _thread._ExceptHookArgs.FIELD (CPython has it; the runtime does not yet)` plus newline. The 66 successful comparisons all have zero status and empty stderr. These are **the step's own repairs** in the renamed states, also fixing the older original-name behavior. initial-del itself ends at dir. The kept test adds subsequent reads and independent descriptor identities.

**Older residual.** Suite completed on both sides, exit 0 and empty stderr. 9,048 of 9,090 lines are byte-identical. [Lines 727–768](matrix/suite-diff.tsv) are the same 14 actions in each phase on T = _thread._ExceptHookArgs. They are start, add, method, property, base, delete, set-new, set-existing, restore, string, none, object, del-doc and end. Only field 4 (zero-based, sorted own dictionary keys) differs. The separate vars.get("a264_added") field matches. The missing entries are

* thread, exc_type, exc_value, exc_traceback
* n_fields, n_sequence_fields, n_unnamed_fields, `__match_args__`, `__replace__`
* `__repr__` and `__reduce__`.

I compared each row to val/a264/runs/suite.head. The previous 9,048 matches stay identical. All 42 had precisely these own keys missing already and now also have the pin's dir, gaining the eleven tuple names shown in the ledger. This is one incomplete dictionary repeated 42 times. No instance or rename is necessary to see it. Before replacement, `"thread" in vars(T)` gives True on the pin and False in Bella, and `vars(T)["thread"]` gives a descriptor versus KeyError. class_dict_of (types.cpp:2991–3015) mirrors actual attrs only. dir includes omissions and getattr on an untouched omission stops. Substituting a program value then deleting it leaves no own entry on either side.

Passive matched 7,734/7,776 with the same residual. Carry matched 522/522 and class global resolution 519/519. 172/174 separate routes matched. The extra bootstrap `__weakref__` stops at phases 0 and 2, the concurrent import stop for the extra NotShareableError pickle case, the two bytearray E-05 controls and the three instance stops are **older**. The six subclass attempts on T and nine AST cases agreed.

## 4. Linked costs

From val/a266/linked I ran the pin with `-B ../../a258/asm.py ../../w177b/review/probe-177b ../../w177c/a258/probe-177c`. [Counts](linked/counts) and numbered listings come from the linked executables via nm and objdump, excluding alignment padding and counting cold clones separately.

| Symbol or path | 177b | 177c |
|---|---:|---:|
| builtin_class | 273 | 273 |
| make_class | 2862 | 2862 |
| type_doc | 83 | 83 |
| refuse_shadowed | 80 | 80 |
| refuse_shadowed direct hit | 35 | 35 |
| refuse_in | 84 | 84 |

The two complete refuse_shadowed listings compare byte for byte. The first-bucket match jumps at index 26 to 40 and returns at 47, hence 27 + 8. The cold clones for type_doc, refuse_shadowed and refuse_in stay at 8, 4 and 47. **This step** leaves these costs unchanged. This measures neither directory merging nor mutation.

## 5. Kept test

**This step closes A264 point 5.** pipeline/tests/renamed_c_types.txt:187–258 and test_renamed_c_types.py:70–96 run isolated replace0/1/2 and direct0/1/2 modes for all eleven fields. Phase zero really precedes any name write. Each replace checks the assigned value through lookup and a held vars proxy plus dir. Both paths delete, try again, check proxy and dir, then check dir, proxy and hasattr in the resulting state and through two further name writes. They compare explicitly to `tuple.__repr__` and `object.__reduce__`. The separate untouched mode replaces and removes thread, renames away and back and probes exc_type. It expects True on the pin and an empty-output 70 with the original qualified prefix in Bella. The driver also checks the independent constructor stop. The model supplies the subclass-over-omission case, since T itself is final.

I read val/w177c/kept-before.log, kept-after.log, kept.sh and the failure in before-final.log. These are worker results, not new executions of the fixture. The failure is the intended one. On 8789b637 each replace got through the 22 store/delete lines, still reporting deleted names in dir, then stopped 70 on thread at the first post-deletion lookup. Each direct mode failed with AttributeError on the very first thread deletion before any output (exit 1). Reentrant printed one line then stopped 70 on exc_value after the finalizer's deletion. On 6a4d2588 all three replacements matched all 58 lines each, all direct runs matched 47 each and reentrant matched 3, with zero status and equal stderr. The two remaining same=False entries in both logs are the intended separate stops. The kept collision uses exc_type before thread in both key orders. It does not settle the different ordering examined in point 1.

## Final decisions

1. **hold** — this step. Merge a single snapshot of logical own keys in CPython insertion order and check each at its turn. Test both n_fields and exc_type collisions. The omission and finalizer commit order passes.
2. **hold** — this step. Preserve native allocator state across deletion and built-in wrapper assignment, check it in both call paths and cover the two mutations separately.
3. **accept** — 99 expected outcomes, 9,048 exact suite matches and 42 older dictionary differences only.
4. **accept** — all six counts unchanged.
5. **accept** — the kept rows meet A264's list. The parent failed on the intended transition.
