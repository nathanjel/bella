# A188 · Managed dictionaries at instance release

Scope is 223601be (HEAD~1) against 4c20c79e (HEAD~2). HEAD's separate repairs are outside the review. Read CLAUDE.md first. No remote CI query under the local-only constraint. Pinned interpreter is Python 3.15.2. Initial space 122 GiB. To keep even the wrappers' build, temporary and test files under val/a188, I use private git archive exports, the checkout's venv, local copies of the wrappers and the machine's existing slot locks. No git checkout, index changes or commits. The host GCC is 16.2.1, so these are local review results outside the pinned GCC 16.2.0 image.

**Blocking finding A188-1.** The new placement follows CPython, but exposes an abort if the released attribute reads a weakref to its owner. See [watch.py](watch.py) and the comparison in section 2.

## 1. CPython 3.15.2

Line references are to val/cpython-src/tree/Python-3.15.2. In Objects/typeobject.c, "base" here means the first type on the tp_base chain with a different function in the relevant slot. It need not be the direct parent, a static type or even the same stop for clear and dealloc.

* 2759–2819 checks for a heap type. The non-GC shortcut still honors finalization and resurrection and calls the different deallocator, but has no managed dict, slot or weakref work. The Python subclasses under review take the GC path.
* 2825–2834 untracks and finds the dealloc boundary. 2836–2843 temporarily tracks for tp_finalize (Python `__del__`). A retained self returns alive with slots, dictionary and weakrefs intact. A later death of the finalized GC object skips a second call. 2844–2855 clears an added weaklist with callbacks only if the boundary has none. 2857–2874 handles legacy tp_del, another possible resurrection, and silently clears any residual added weakrefs after a finalizer. A base-owned list remains for that base, at its own position.
* 2876–2883 walks the subtype_dealloc chain, most derived first. 2700–2717 nulls each occupied writable object member before DECREF, in member-table order (sorted slot names for ordinary Python classes). No slots or empty slots contribute nothing. `__dict__` and `__weakref__` in slots request storage, not ordinary members. Duplicating Future's facilities raises TypeError at class creation.
* 2885–2898 tests the **type's** managed flag unconditionally. Even an inherited managed dict goes here. An offset dict goes here only with a nonzero offset and no offset in the boundary base. A subclass adding a dictionary over a dictless base therefore releases it before that base in either representation. A subclass adding none has nothing to drop. An inherited offset dict stays for the base. 2900–2924 re-reads the type, retracks for a GC base, delegates, then drops a remaining heap type reference if the base was non-heap.
* Modules/_asynciomodule.c 1755–1779 installs the Future slots with managed dict and weakref flags. Exact Future starts at 1782–1796, finalizes (1661ff can report an unobserved exception), returns on resurrection, untracks, clears weakrefs, clears fields, frees, releases type. 912–928 drops loop, first callback, first context, callback list, result, exception, exception traceback, source traceback, cancel message, cancelled exception, awaited-by, then managed dict. A Python subclass arrives here already finalized and with its dict released. The repeated clear has no remaining values to drop. A surviving external reference to a value can of course delay its destructor.
* Python/gc.c 1560–1587 runs surviving weakref callbacks before finalizers, checks resurrection, silently clears remaining weakrefs for the still unreachable and breaks cycles. An externally held callback-bearing weakref is dead on revival, whether subclass- or base-owned. Basic weakrefs can survive revival in 3.15. Objects can also reach ordinary zero-count death while the collector is clearing a different object.
* Objects/typeobject.c 2720–2734 clears slots down the **tp_clear** chain. 2736–2751 clears a managed dict only if the boundary does not manage one, checking matching inline flags otherwise. For an unmanaged dict it tests for differing offsets and clears a present dict. 2753–2755 calls the boundary's clear if present. Thus either kind added by a subclass goes before the base, either kind inherited stays for the base, and no storage means no action. Future's inherited managed dict goes last here. Leaving this path alone is correct. The order of finalizers in an unreachable graph cannot itself establish the order of the field clears.

## 2. Model first, then header

* refmodel/objects.py 425–471 routes a last decref (including deferred work) through dealloc. RefClass 726, 858–873 keeps the first class with an explicit release in the layout order, including itself. The marker requires a release naming `__dict__`. At 1272–1309 finalization can stop death. Otherwise added weakrefs precede slots. Lines 1399–1421 walk slots up to that base, then release the dict early if the base omits it **or** dying and the instance is a proper subclass of a marked base. The release list still runs in full. At 1439ff dictionary detachment or inline value removal makes the second pass empty. The no-list native path is separate. collector.py 261 calls gc_clear (objects.py 1388–1393), leaving dying false. RefManagedBuffer at 1954 forwards the flag. RefAsyncGenerator at 3153 also passes dying on death and has an empty gc_clear.
* runtime/include/bella/object.hpp 1558–1573 contains all writes to dealloc_base, including initialization. find_dealloc_base resets both fields and computes the early flag from the **same first** release, with identity against the actual class. With no list the pair is null/false. An exact class with no dict in its list can take the empty early path as before. set_release (1872–1895) validates, sets the two presence bits, and visits the class and existing descendants, recomputing both decisions and invalidating plain_death. make_class 2017, 2111–2125 calls it for an explicit list or finds the base directly otherwise. Bootstrap MRO assignments do not independently assign a deallocator.
* In runtime/src/asyncio.cpp 34–49, 561ff, Future gets the marker before set_release builds weak, fields, dict. The constructor also marks Task, which supplies no fields/list of its own here and stops at construction. FutureIter has no dict. The production flag is not inferred from inline storage. The object_state pair sets the marker explicitly on its synthetic Future (object_state.py 218 and object_state.cpp 270).
* In object.hpp 3877–3933 plain death excludes any dealloc_base. release_attributes 3761–3804 checks for resurrection before marking DEAD, clears added weakrefs, releases slots, checks the cached flag inside the base branch and walks the full list. release_instance_dict at 3533ff detaches the dict or takes the values. clear_object/clear_attributes 4265ff skips weakrefs and tests only release_has_dict. Both match the model's placement, including the second empty clear.
* `__bases__` assignment does **not** in general recompute this pair. types.cpp 2291–2330 accepts identical bases and invalidates tuple views and versions without changing layout. Different bases and a hierarchy with an overridden mro method stop by name. RefClass.reassign_bases 1026–1049 rejects different bases and recomputes equal C3 tuples for the supported case. No supported change of layout there.
* A metaclass gets layout_order (object.hpp 1950ff, C3 with fallback for a hook) before the temporary MRO is cleared. types.cpp 1066–1081, 1156 installs the checked lookup order through set_mro/hold_mro (object.hpp 1703ff, model 905ff). Neither replaces the cached layout decision. The lookup order returned by an arbitrary metaclass therefore receives no fresh scan for a deallocator. Slot traversal itself uses the live MRO, an older approximation to tp_base. With multiple built-ins the first list wins, without merging flags or trying a second list. A class defining a list over inherited native fields is refused. A chain of built-ins alone does not imply two independent releases. See the AST example below.

I exercised the cache in cache.cpp with synthetic release lists, including late installation. The direct marked type gave Managed/false, the hooked child Managed/true both before and after set_mro, the grandchild of Late went from none/false to Late/true, and a nearer unmarked list kept Derived at NewOffset/false across re-registration on the marked ancestor. These are synthetic cache checks. They assume no particular pair of C layouts can be combined in Python.

### A188-1 · Weakref read while the dictionary is going away

The callback and the ability to get a new strong reference have distinct boundaries. Objects/weakrefobject.c 182 and Include/internal/pycore_weakref.h 72–97 require a successful _Py_TryIncref even before the weak list is cleared. A zero-count referent cannot be obtained. In watch.py child an attribute's `__del__` merely prints whether watcher() is None. CPython prints `attribute gone True weak True end True`. The exact control prints `weak True attribute gone True end True`.

model_probe.py on the post model gives `attr (gone, False) (weak, True) loop` for child. The pre model has `(weak, True) loop attr (gone, True)`. Both get the slot read wrong (gone False). In objects.py 1477–1480 RefWeak checks put_off but returns the target after alive became false. The root condition predates this patch. Reaching it in an ordinary attribute destructor is new. No cycle or shutdown is involved.

**Blocking, new compiled abort.** Reproduce with `PYTHONHASHSEED=0 .venv/bin/python -P -s ../watch.py child` inside the export, then `BELLA_ORACLE=off .venv/bin/python val/wbuild.py post ../watch.py` and `PYTHONHASHSEED=0 ../watch-post child`. Use pre and head tags in their respective exports.

| watch.py child | Output in order | Termination |
|---|---|---|
| CPython | attribute gone True weak True end True | 0 |
| 4c20c79e | weak True attribute gone True end True | 0 |
| 223601be | attribute | SIGABRT, bella::ModelError |
| HEAD | attribute | SIGABRT, bella::ModelError |

All exact controls match. runtime/prelude/_weakref.py 130–135 calls i_weak_get (runtime/src/imports.cpp 1127–1132). At object.hpp 3774 the instance is DEAD. At 3789 it drops the attribute before the weak token at 3791. weak_target (3642) still has a target and only excludes PUT_OFF here. Ref::share reaches incref (252), which rejects DEAD. The callback has not run. This turns the old wrong ordering into a process failure for a program that only inspects the weakref. D-04 and D-07 do not apply.

extra.py isolates the boundary. All arguments below exit 0 on the pin. A dash in the compiled columns means SIGABRT (shell 134, bella::ModelError, no flushed stdout).

| Argument | CPython | 4c20c79e | 223601be |
|---|---|---|---|
| attr | value True weak True loop end True | weak True loop value True end True | — |
| basic (no callback) | value True loop end True | loop value True end True | — |
| slot | value True weak True loop end True | — | — |
| partial (slot) | value True weak True end True | — | — |

The last two are older severe manifestations of the same weakref read problem. The first two depend on the moved attribute. A read at this point must return None and preserve the later callback. The weakref must still work while `__del__` holds the instance alive and after ordinary resurrection.

## 3. Independent differential

run.py generates the argument matrix for probe.py. One process per row, deterministic hash seed, fresh event stream on stdout. py.out, pre.out, post.out use the columns case | exit status, stderr present | printed tokens in order. The first 290 cases are the matrix, the last two are watch.py. Use `probe.py INDEX SHAPE MODE PATH`, with INDEX in order Future, partial, staticmethod, classmethod, SimpleNamespace, OrderedDict, AST, Add (zero-based). The program checks identity with _asyncio.Future. The first six cover exact, ordinary child, two levels with slots, same-base reassignment with an existing descendant, a metaclass calling type.mro, empty slots, regular slot, adding `__dict__` or `__weakref__` alongside a slot, `__del__`, and resurrection. Requested duplicate facilities are real class-creation tests. There is no instance for a rejected definition. The five offset bases have no Future state machine. Their ordinary rows exercise the same ownership shapes. For example, partial retains function, positional and keyword markers, and OrderedDict holds an item marker.

Each Future shape crosses pending, result, exception and cancelled with last reference, self-cycle plus explicit collection and still rooted at exit. Resurrection is exercised at last reference and collection only. All markers print directly. The minimal loop takes a scheduled callback without retaining it. Thus the pending case owns callback and context until death and other modes print schedule and release them at completion. ValueError holds the exception marker. The finalizer override deliberately does not invoke Future's report. 'saved' checks survival, slot, attribute and original weakref. The callback prints its own dead-reference test. The exit tuple roots both instance and watcher. No comparisons of diagnostics or object representations.

### Observations on 223601be

Comparing the two binaries directly, exactly 32 of 290 matrix rows moved. All 32 were Future subclass last-reference cases (eight viable subclass shapes times four states), all corrected. All 160 control rows retained the same tokens in the same order between revisions. The two AST rows also stayed put. The separate watch child row was the only other movement. See pre-post.diff for every changed pair and py-{pre,post}.diff for the two pin comparisons.

Every matrix process returned zero with empty stderr. Of 101 ordinary rows (including invalid class requests), the only differences in this matrix were AST and Add. Future had 128 rows (44 rc, 44 cycle, 40 exit), controls 160 (55, 55, 50), plus two AST rows. Across paths 45 class-creation attempts failed identically with TypeError. The two separate weakref-read rows are outside these numbers.

| Last reference | CPython and compiled after drop |
|---|---|
| Future exact pending | weak True loop callback context attr |
| Child pending | attr weak True loop callback context |
| Second result, also after same-base assignment | slot first attr weak True loop result |
| Child exception | report attr weak True loop exception |
| Final cancelled | del slot attr weak True loop cancel |
| Reviving child pending | del saved True True True True slot attr weak True loop callback context |
| partial final | del slot weak True func arg kw attr |
| staticmethod and classmethod final | del slot func attr |
| SimpleNamespace final | del slot attr |
| OrderedDict final | del slot attr weak True item |

The staticmethod, classmethod and SimpleNamespace controls without a weaklist in the slotted finalizer shape report no-weak before drop. Adding `__weakref__` separately succeeds there. Finalizers in the cycle rows run after any callback with a live watcher. On revival, 'saved True True True False' confirms both fields survive but that weakref is dead.

* 15 Future and 33 control cycle rows differ in finalization order. For example Future final pending after collect gives `weak True loop del attr slot callback context end True` on the pin and `weak True loop attr slot callback context del end True` compiled. D-04 allows “their members are finalised in a different order among themselves”. All marker finalizers are in the unreachable graph, including those of referents reached from the cycle. This does not excuse a different weakref/finalization phase or a missing marker.
* 32 Future and 31 control exit rows differ. Future exact result after exit gives `loop attr result` versus `loop result attr`. D-07 allows “the order in which objects still alive at exit are finalised” and “whether a weak reference's callback runs at exit follows the order”. Both streams here have the same events including callback presence. No missing finalizer, single-underscore ordering or global availability difference was observed. This experiment does not measure a general exit-step floor.

## 4. AST weakrefs

Python/Python-ast.c 5165–5182 defines AST_object with an offset dict, no weaklist, and ast_dealloc that untracks and clears that dict before freeing. Lines 5917–5940 put this deallocator on AST. Lines 5943–5966 make the other types by calling type, so Add and operator still have subtype_dealloc. For a subclass of Add the boundary is AST itself, just as it is for a direct subclass of AST. The direct slotted AST child requests `__weakref__` explicitly. The Add child inherits the weaklist introduced on the Python-type side of this boundary. In both, typeobject.c 2853 runs before 2878. The dict waits for ast_dealloc.

Bella's prelude presentation (runtime/src/call.cpp 2734–2760) can install the weak token in a release list for an AST type. That defers the callback to the list after subclass slots. This is a separate weaklist-ownership issue. Neither AST nor Add needs inherited managed-dict handling.

**A188-2 · Older, medium-severity synchronous conformance difference.** Reproduced with `probe.py 6 final ordinary rc` and `probe.py 7 final ordinary rc`. Both AST and Add print `Final drop del weak True slot attr end True` on CPython and `Final drop del slot weak True attr end True` compiled at both 4c20c79e and 223601be. The dictionary is last either way. This affects observable order even outside collection and exit.

## 5. Callgrind cost

Measured last, with 120 GiB free before the first pair and 119 GiB before the second. Host GCC 16.2.1, C++26, Valgrind 3.28.1. The pre and post exports differ in source only by this commit. The whole runtime libraries built for the differential also serve these measurements (pre runtime-208a96d933008444, post runtime-6220ef0861baa33b). Both builds selected their own header-dependent units. The emitted main C++ compared equal between revisions for each benchmark.

Each value is (Ir at 8,000 − Ir at 4,000) / 4,000. The release column is inclusive Ir on the benchmark function's call to bella::delete_fast for `del obj`. ir.py verified exactly N calls at each size. The function column includes construction, optional store, release and loop. Counting just these regions avoids unrelated import and shutdown work. The empty rows use `empty.py`, with three loops per invocation. In cost.py the same function takes a class argument and stores one integer in payload. Both keep one loop alive and disable automatic GC.

| Shape | Release pre | Release post | Change | Function pre | Function post |
|---|---:|---:|---:|---:|---:|
| Plain empty | 235.0 | 235.0 | 0.0 | 1661.2 | 1661.6 |
| Future empty | 1387.0 | 1390.0 | +3.0 | 4052.1 | 4066.8 |
| Child empty | 1423.0 | 1529.0 | +106.0 | 4395.8 | 4488.3 |
| Plain with payload | 1267.2 | 1271.5 | +4.2 | 3828.5 | 3933.8 |
| Future with payload | 2224.3 | 2241.1 | +16.7 | 5714.9 | 5642.4 |
| Child with payload | 2260.4 | 2366.1 | +105.7 | 6684.7 | 6684.7 |

Changes use unrounded counts. This is one pair per variant. Small changes and the more variable full loops should not be read as precise costs of the flag itself. The plain empty fast path is unchanged. For Child the extra work is visible even with no values. dictcalls.log shows the release_attributes to release_instance_dict edge growing by 4,000 calls across sizes before and 8,000 after in the payload Child test. For both plain and exact payload it grows by 4,000 either way. In the combined empty loops the edge gains 8,000 calls pre and 12,000 post, with roughly 100 extra Ir per Child on that edge. The early clear is followed by the list's now empty one. This is a measurable cost of this change, separate from the correctness issue.

For each of pre and post run `bash val/a188/cost-build.sh TAG`, `bash val/a188/cost-run.sh TAG` and `bash val/a188/empty-run.sh TAG`. From val/a188 use `post/.venv/bin/python ir.py` and `post/.venv/bin/python dictcalls.py`. All 16 Callgrind processes gave the class names and True checks. ir.log contains the raw N and 2N totals and per-object differences. Its process and two generic runtime columns cover the whole process, shared across the three empty rows at each size. The function and delete_fast columns separate the shapes.

## 6. What the kept tests guarantee

* refmodel/tests/test_managed_release.py compares live CPython to a synthetic model Future and partial, exact, plain and slotted, using bit 4. On the old source the unchanged test raises TypeError at construction. control.py removes only that keyword in memory on the old model. The exact Future and three partial controls agree, but Future plain gives weak field attr for attr weak field and slots gives slot weak field attr for slot attr weak field. Thus the semantic test bites independently of the API.
* object_state compares two implementations to each other on these synthetic shapes. The new constructors need the new API. If both sides silently reverted together while accepting the marker, this comparison alone would pass. The independent CPython tests matter. Neither the new model nor the kept compiled test asks a member destructor to resolve the outstanding weakref.
* pipeline/tests/test_managed_release.py requires zero status, empty stderr, full output equality for child and release, and 435 paired lines for sweep. After 19 triples, only the third line of every triple is special. For each of those 126 lines it asserts the exact reference and compiled token sequences, including the same name taken from that reference line. A single compiled-order change, even to match CPython, fails. This is an exact per-row check against the live pin. The roster itself is dynamic. Synchronized renames or reorderings of both streams that preserve the positional pattern and length need not fail.

* I copied only the post managed_release test module and its data into the pre export after the old program build. All three kept compiled comparisons failed there. The sweep stopped at Future plain with `del weak loop result attr` instead of `del attr weak loop result`. The two shorter fixtures are byte-identical to val/a186/p/child.py and release.py. On the reviewed revision all three passed.

## Runs and limits

Run `bash val/a188/setup.sh post 223601be` and likewise pre 4c20c79e or head 5a520431 from the workspace root to recreate the disposable trees. Run commands inside `(source val/a188/env post; ...)` from that root, changing post to the appropriate tag. The exports used the wrappers' slot locks. For post and head I seeded only intermediate caches from the checkout. The build system selected members by content and built separate whole runtime archives. No linked programs were copied from the checkout.

* `.venv/bin/python -m refmodel.selftest --seed N` on post gave model == CPython, 5,040 operations over 84 worlds each. Seeds 188, 1019 and 20261227 gave 1,187, 1,306 and 1,313 deaths respectively (collections as multisets). See self.log.
* `.venv/bin/python -m pytest -q -p no:cacheprovider -n 2 refmodel/tests` reached 100%, exit 0. A verbose repeat with a 90-second stack diagnostic during the long stateful test ended with 121 passed. `PYTHONPATH=. .venv/bin/python ../model_probe.py TAG` on both revisions and `PYTHONPATH=. .venv/bin/python ../control.py` on pre gave the orders above.
* `.venv/bin/python val/wmake.py object-test PY=.venv/bin/python` on post exited 0. Header == model == CPython at seed 20261102, 3000/3022 operations and 1054/1116 deaths without/with cycles. Under ASan and UBSan, 1020/1042 operations and 356/361 deaths. Reentrancy header == CPython and state header == model under both sanitizers. Future in state.log gave weak t20 t21 t30, then t30 weak t20 t21, then t31 t32 t30 weak t20 t21. `.venv/bin/python val/wmake.py -f ../cache.mk` gave cache.log.
* `PYTHONHASHSEED=0 .venv/bin/python -P -s` for the pin and `BELLA_ORACLE=off .venv/bin/python val/wbuild.py TAG` for untyped probes. From the root use `(source val/a188/env post; .venv/bin/python ../run.py py)`, `bash val/a188/compare.sh TAG` for pre and post, `bash val/a188/checkextra.sh TAG` for py, pre and post, then `.venv/bin/python val/a188/analyze.py py pre post`. Of 292 cases, 146 differed from the pin before and 114 after, 33 changed across builds. The extra four weakref checks per leg and the HEAD watch confirmation are separate. No built-in diagnostic wording or addresses enter these comparisons.
* `.venv/bin/python val/wtest.py pipeline/tests/test_managed_release.py pipeline/tests/test_asyncio_future.py pipeline/tests/test_item_lifetime.py` reached 100%, exit 0 on both post (11) and head (14). `bash val/a188/kept.sh` gave 3 failed on pre as intended. `.venv/bin/python val/wcase.py C-7-133_` and `.venv/bin/python val/wcase.py C-9-30_` each gave 1/1 passed on both post and head.

I did not run remote CI, Docker, the full repository suite, the entire conformance corpus, L1/L2, targets or unrelated lint gates. No Task behavior beyond the constructor boundary was tested. I did not review HEAD's separate fixes. The program binaries, temporary exports, raw profiles and intermediate caches were removed. The review programs, paired outputs, differences and result logs remain here.

## Verdict

**Hold.** A188-1 makes a previously completing ordinary Future subclass program abort. The model and runtime must both give a dead weakref result during that attribute release, keep the later callback in CPython's position and preserve live resurrection behavior. The regression needs a kept check for the read itself. A188-2 is an older, separate AST issue and does not block this change.
