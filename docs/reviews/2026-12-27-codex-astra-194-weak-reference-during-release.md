# A194 · Weak references during release

Reviewed HEAD 8e04904a against parent 2601c1d3 after reading CLAUDE.md.
The weak read now fails at the right boundary without moving the callback.
The two open items are the older GenericAlias order (A194-1) and the new
sweep's process isolation (A194-2).
Local only. No remote nightly query. CPython 3.15.2, host g++ 16.2.1.
Initial free space 108G. Using disposable git archive trees below val/a194
so build products, temporary files and test state stay in the review directory.

## What the pin does

All C line numbers below are in val/cpython-src/tree/Python-3.15.2. For this GIL build
Include/internal/pycore_weakref.h:72–100 rejects Py_None (unlinked), otherwise
Include/internal/pycore_object.h:735 needs a positive count to take the reference.
There are two separate decisions. Can this particular link acquire the target now?
When does the list owner unlink it and run callbacks?

* Objects/object.c:596 temporarily revives the object around tp_finalize.
  Objects/typeobject.c:2827–2910 finds the nearest base with a different tp_dealloc.
  After the finalizer (return immediately on resurrection), if only the subtype
  has a weak list, it clears that list before slots. Then slots, then managed dict
  or a dict added by the subtype, then the base's deallocator. A list belonging to
  the base goes at the base's own point. From the end of temporary revival until
  a late clear, zero count suffices to reject even a still-linked ref.
* Objects/weakrefobject.c:1036–1116 unlinks basic refs and proxies, then the rest,
  holding the surviving refs and callbacks before calling any, newest first.
  This is why even the first callback sees every ordinary ref dead.
* Python/gc.c:808–952,1559–1587 handles callbacks on cyclic garbage differently.
  First unlink **only callback-bearing** refs. Suppress calls from refs in the
  garbage. Invoke the surviving callbacks, run finalizers, check resurrection,
  clear remaining refs to still unreachable objects and refs themselves still
  unreachable without callbacks, then break cycles. This is not a zero-count
  interval while user finalizers run. The old basic ref can survive collection
  on resurrection. A detached ref never reattaches. A fresh ref made during
  cyclic finalization can be silently cleared in the second pass.

The table composes two axes so each cell applies to every operation below.
L means both basic and callback-bearing links resolve, Z means neither does
despite a pending list, D means detached, G means basic only (including other
callback-free links). All entries describe the original links and registration.

| Observation | Last release | Cyclic garbage, same isolated graph |
|---|---|---|
| Own `__del__`, saved object before next drop | L | G |
| Slot destructor | D for subtype-owned list, Z for base-owned | G |
| Attribute destructor | D after clear, Z before clear | G |
| Built-in field destructor | D after clear, Z before clear | G |
| Another retained weakref's callback | D | G |
| After complete death | D | D |

For a value with its own finalizer in the isolated graph, G refers to the
collector's finalization pass, independent of which marker runs first. A value
actually destroyed during cycle breaking after that pass sees D. An object
released incidentally by collection but outside its garbage follows its own
last-reference path. A second ordinary drop after cyclic revival sees the old
callback-bearing refs already gone. A marker whose finalizer already ran does
not run it again.

| Operation | L | Z and D | G |
|---|---|---|---|
| Call basic / callback-bearing | target / target | None / None | target / None |
| Forwarding proxy, basic / with callback | forwards both | ReferenceError both | forwards / ReferenceError |
| getweakrefcount, getweakrefs given target | linked list | no target to pass via refs | remaining callback-free links and any new links |
| `ref.__eq__` of basic vs distinct callback ref | compare referents | False | False |
| hash already cached | same | same | same |
| First hash, basic / with callback | hash target | TypeError both | hash target / TypeError |
| WeakValueDictionary indexing | object | KeyError | KeyError |
| WeakSet equal live key, iteration | member, yields target | absent, empty | absent, empty |
| finalize.alive | True | True before its callback, then False | True before its callback, then False |
| finalize.peek() | tuple | None | None |
| WeakMethod, function kept | bound method | None | None |

Hash and set positives require a hashable referent. For two usable refs equality
delegates even for an explicit self comparison, otherwise it tests ref identity.
Proxy repr has a dead form, proxy hash is unsupported even when live, and a
non-callable proxy has no call slot. See Objects/weakrefobject.c:172–274,
528–556,629–649,888–949. Objects/weakrefobject.c:42 counts list nodes directly.
Modules/_weakref.c:26,83–116 queries the **argument** and tries to retain
each holder in getweakrefs. Bella counts the returned holders (_weakref.py:393,
imports.cpp:1138). All observed holders were live at enumeration. Passing None or
the proxy does not query the lost object. finalize.alive is registry membership,
true in L and Z and until that registration runs in D or G. It can be true in
the newer callback and false in an older one. The installed pin's Lib/weakref.py
38–74,115–120,487–513 and Lib/_weakrefset.py:11–48 use callback-bearing refs.
A dead entry can still contribute to length until its removal callback, despite
failing lookup and iteration.

## Source correspondence

RefObject.dealloc (refmodel/objects.py:1287) and release_attributes
(runtime/include/bella/object.hpp:3759) run a counted finalizer and return
on revival before setting alive=False / DEAD. `RefWeak.__call__` and weak_target
now reject that state as well as deferred zero-count destruction (put_off /
PUT_OFF) and missing links. Neither removes the record. The predicate alone
does not implement the table. The different links, collector phases
(refmodel/collector.py:184,235 and object.hpp near 4695), callback registration
and hash cache matter. RefWeak models resolution and release. Python wrapper APIs are
covered by the compiled leg. The predicate is appropriate at the
zero-count boundary given correct list ownership and timing.

The model's dying-only early managed-dict path and the header's cached
release_dict_first put the dict before the base walk and skip its token
wherever it occurs, including internally. A base with no dict token also gets
the early call. Exact instances with a token use it in place. The GC clear
walk is separate and retains the token order. No change to field order intended.

Running the new model tests **inside** the parent export gives three failures
(verify-pre.log). Future slot live/live vs dead/dead, memoryview TypeError
instead of exporter then weak, dict field dict field vs dict field field.
An initial pytest invocation targeting a file outside that export picked up
the enclosing project and is discarded.

## Release positions and coverage

* _asyncio.Future (Modules/_asynciomodule.c:1772–1796) owns both managed
  facilities. For a subclass, slot and attribute see Z. FutureObj_dealloc
  clears weakrefs before FutureObj_clear, so loop and result see D, as does
  an exact Future's attribute. CPython can call the managed clear again on
  empty storage. The observable action is letting go of the contents once.
* partial (Modules/_functoolsmodule.c:327–355) keeps its offset dict to the
  end. Only a subtype slot precedes its weak list. set (Objects/setobject.c:734)
  and deque (Modules/_collectionsmodule.c:1546) clear before elements and after
  a Python subtype's slot and added dict. OrderedDict (Objects/odictobject.c:1424)
  clears its instance dict before weakrefs, then nodes and mapping. BytesIO
  (Modules/_io/bytesio.c:1036) clears buffer and dict before weakrefs. These
  last two also expose Z on an exact instance's attribute.
* Objects/memoryobject.c:3723 has the weaklist offset. memory_dealloc:1151
  untracks, calls _memory_release, clears mbuf, then clears weakrefs. At the
  last registered view _memory_release:1109 calls mbuf_release:107 which
  releases the master buffer and decrements its exporter. Thus even a built-in
  field can run code in Z. Explicit view.release() on a still-held view
  leaves the view and weakrefs alive.

views.py and modelviews.py (views.log) agree in four modes. Single gives
exporter True True before weak-a True True (booleans mean gone). Explicit
release gives exporter False False and released True before weak-a. Sharing
the master gives weak-a True False then exporter True True before weak-b.
A view exported through `__buffer__` gives first False False then exporter,
weak-a, weak-b, all True True. The pin and model have weakref capability
without a visible `__weakref__` attribute. RefClass:784–806 excludes that
special slot from ordinary fields and descriptors. The hidden field remains
mbuf alone. The three buffer classes, RefManagedBuffer export accounting,
view_new/share, view_export, bytesio_getbuffer and view_release use it by name.
The world (refmodel/oracle.py:412,1742ff) stores the same three-class tuple
and uses separate view slots. No dependency on an inability to weakref a view
found. runtime/prelude/memoryview.py:477 already puts _hold before the weak
token. The generic header lockstep world doesn't itself exercise buffers.

matrixrun.py generates 104 cases for matrix.py. One process per argument triple.
object plain and slots (only slot/back/`__weakref__`), ordinary and slotted
subclasses and exact instances of the six bases above plus GenericAlias, and
exact memoryview. rc, save in `__del__`, gc, revive in cyclic `__del__`, take via a
basic ref in the first cyclic callback. Exact objects use rc/gc/take with a
self-linked list for cyclic reachability. CPython produced 104 clean runs.
The kept sweep spans more bases. This adds unslotted children, a dictless
slotted object, callback resurrection, explicit callback and noncallback
proxies (class access, bool, len, comparison, call, hash), a fresh first hash
per observation for both kinds of link plus both cached hashes, explicit
`__eq__`, direct weak value indexing, pending container lengths, the bound
method's actual invocation and observations at both sides of finalize.
The printed tuple follows read() in matrix.py. Counts include 20 cold refs
of each kind, held throughout. renew.py separately adds refs from `__del__`
and from a GC callback. Logs store status, complete stdout, first stderr
line, with signal status in shell convention. No comparison of diagnostics.

## Differential results

matrix-py.jsonl and matrix-post.jsonl, summarized by analyze.py in analysis.log.
104/104 exit 0 with empty stderr. 94 identical ordered outputs (36 ordinary,
58 cyclic). Six D-04 order differences only, Future plain and slots in gc,
revive and take. For instance `matrix.py Future slots gc` prints, projecting
the labels after start through end,

    CPython  new final method proxy old loop del result slot attr end
    HEAD     new final method proxy old loop result del slot attr end

Every tuple agrees by label. The check allows only permutation of the
contiguous block of cyclic member finalizers and compares callback order,
phase, marker multiplicity and all observations. Four other differences follow.

### A194-1 · GenericAlias list owner, medium, synchronous

Run `matrix.py GenericAlias slots rc`. Projecting labels and the
(len(values), len(group), final.alive) at each of slot and attr,

    CPython  start del slot attr new final method proxy old arg end   (1, 1, True)
    HEAD     start del new final method proxy old slot attr arg end   (0, 0, False)

`save` inserts saved just after del. `plain` omits slot and has the same
attribute discrepancy, both rc and save. No weakref can acquire the alias in
either marker. The stale lengths before the internal callbacks are observable
even when indexing and iteration already fail. The smaller kept repro is
`sweep.py GenericAlias child False` and likewise `revive False`.

Objects/genericaliasobject.c:1070,1080 gives GenericAlias its own weak list
and ga_dealloc. That function at line 33 untracks and clears the list before
origin/args/parameters, **after** subtype_dealloc has cleared subclass slots
and the added dict. runtime/prelude/bootstrap_c.py:226 declares neither a weak
slot nor an explicit release sequence. runtime/src/types.cpp:3909–3917 calls
note_prelude_class before setting has_weakref from the table. The implicit list
built by runtime/src/call.cpp:2734–2760 therefore lacks the weak token.
object.hpp:3780 takes the early path. Same CPython ownership test as A188-2,
opposite misclassification. Python/Python-ast.c:5165–5182,5917–5966 gives AST
an offset dict and no weak list, and creates the intervening node types via
type. For AST or Add descendants with a Python-added list, subtype_dealloc
itself must clear it before the slots. Bella instead delayed it there. No fix
made.

Parent confirmation (matrix-pre.jsonl and analysis-pre.log). All four
GenericAlias cases are identical on the two revisions. A194-1 is older.
Of the other 100, 25 were SIGABRT (134) with first stderr line
`terminate called after throwing an instance of 'bella::ModelError'`.
Those are precisely the changes between the two runs, all to exact CPython
output. Both ordinary modes for plain and slotted Future, deque, set,
OrderedDict and BytesIO, both for slotted partial, plus exact OrderedDict,
BytesIO and memoryview on rc. cmp on the two matrix main C++ files passed.

## C++23 check

syntax.sh with syntax.mk through val/wmake.py invoked
`g++ -std=c++23 -fsyntax-only -Iruntime/include -Iruntime/vendor/mimalloc/include FILE`
for all 42 runtime/src/*.cpp on each revision. Both exit 0. The only warning
in both syn-*.log files is the existing -Wignored-attributes in staged.cpp:274
on the fclose deleter. `g++ -std=c++23 -pedantic-errors -fsyntax-only` on
lambda.cpp (the exact declaration line and a trivial body) and on header.cpp
(the full object.hpp include with the same -I paths) both exit 0 with no
diagnostics. The attribute occupies the C++23 lambda front-attribute position.
I tested local GCC 16.2.1 only.

## Additional observations

All eight rows in additional-{py,post}.jsonl match byte for byte (exit 0,
no stderr). The four compiled view probes also agree with the model.
`renew.py gc` prints on both sides

    old True False [] 1
    del True False [True] 2
    slot True False [True, True] 3
    end False False [False, False] None

The old callback creates a ref and `__del__` another. Both resolve until the
second clearing pass, neither callback runs. In revive the saved object keeps
both, and its later ordinary death calls from_del then from_cb. In rc and
save the ref added from `__del__` fires before old. This makes the distinction
between a test on the target and a test on each link concrete.

## Kept tests

### A194-2 · New test isolation gap, low severity

pipeline/tests/test_weak_release.py:22–30 builds once per short program,
calls run separately per mode and compares status, stdout and stderr. It
stops on the first failure. Lines 48–63 invoke sweep just once per leg
for all 155 rows. The assertion on successful exit catches an abort but a
single abort hides the later rows. The script already supports filtering by
three arguments. A per-row subprocess on those arguments would isolate the
failures. The two GenericAlias exceptions are pinned to specific different
outputs on each side, so a future correction also needs test maintenance.
Sorting all GC events in that fixture can mask phase/order mistakes when
the individual observations stay equal.

Replayed those inputs one process per row via kept.py, using the pin's
roster and the exact .txt bodies. The two shorter files also compare equal
to val/a188/{watch,extra}.py. On the parent, watch child already fails
test_review's equality check. The sweep's first fatal input is
`sweep.py Future child False`, so test_weak_release cannot pass its status
and 155-line checks. Pin labels are del slot attr callback finalize other
loop result. Parent gives no stdout for that isolated row and exit 134.
Of 155 parent rows 105 match, 48 abort, two differ (GenericAlias).
The short programs and parent statuses are below. Outputs are whitespace
joined. For every 134 the first stderr line is
`terminate called after throwing an instance of 'bella::ModelError'`.
See kept-pre.jsonl for each individual result including partial output.

| Row | CPython | Parent |
|---|---|---|
| watch exact | weak True attribute gone True end True | same |
| watch child | attribute gone True weak True end True | attribute, 134 |
| extra attr | value True weak True loop end True | 134 |
| extra basic | value True loop end True | 134 |
| extra slot | value True weak True loop end True | 134 |
| extra partial | value True weak True end True | 134 |

This is A188-1 (high severity, existing on parent). The model's old live
answer and the header's attempt to take a counted reference to a DEAD
object are the same mistake at two different levels. The three model tests
also guard the shape and the redundant dict call. Repeating an empty clear
is not itself distinguished by the Python output of the compiled fixtures.

## Model and test results

* `.venv/bin/python -m refmodel.selftest --seed N` on HEAD, seeds 194,
  1881, 2048, 31502 and 20261227. Each line in self.log gives model ==
  CPython for 5,040 operations over 84 worlds, with 1,189, 1,391, 1,254,
  1,084 and 1,313 deaths respectively (collections as multisets).
* `.venv/bin/python -m pytest -q -p no:cacheprovider -n 2 refmodel/tests`
  100%, exit 0, 124 tests. model.log and collect-model.log.
* `.venv/bin/python val/wmake.py object-test PY=.venv/bin/python`
  exit 0, seed 20261102. Header == model == CPython, ordinary 3,000 ops
  and 1,054 deaths, cyclic 3,022 and 1,116. Under ASan/UBSan 1,020 and
  356, cyclic 1,042 and 361. Reentrancy header == CPython and state header
  == model under both sanitizers. In state.log, Future exact gives weak
  t20 t21 t30, plain child t30 weak t20 t21, slotted t31 t32 t30 weak
  t20 t21. These checks complement the program probes.
* `.venv/bin/python val/wtest.py pipeline/tests/test_weak_release.py pipeline/tests/test_managed_release.py pipeline/tests/test_asyncio_future.py pipeline/tests/test_item_lifetime.py`
  16/16, 100%, exit 0. See checks.log. Test counts verified by separate
  --collect-only invocations (collect-*.log).
* Isolated HEAD rerun (kept-post.jsonl) vs kept-py.jsonl gave 6/6 short
  comparisons match the CPython column above, 153/155 sweep rows match.
  GenericAlias child and revive False both exit 0 with CPython's slot attr
  callback finalize other arg versus Bella's callback finalize other slot
  attr arg after del (and saved for revive). Only finalize.alive at the two
  affected markers changes among the kept observations, True on CPython,
  False compiled. All 53 pre/post changes across 161 inputs were aborts
  turning into matches. No other movement. Generated watch, extra and
  sweep main C++ files compared identical across revisions.
* `.venv/bin/python val/wtest.py pipeline/tests -k "weak or release or dealloc or lifetime or finaliz"`
  291/291, 100%, exit 0.
* `.venv/bin/python val/wcase.py PREFIX` produced 1/1 passed each for
  C-7-06_core_data_enum_contextlib_weakref, C-9-04_refcount_resurrection_keeps_weakref,
  C-9-07_weakref_callback_cleared_before_finaliser, C-9-10_weakref_objects,
  C-7-133_asyncio_future and C-9-30_asyncio_future_iter. See checks.sh for
  exact prefixes and checks.log for the result lines.

## Cost, measured last

After all tests, df showed 121G then 115G available at the two builds.
bench.sh pre and post use byte-for-byte copies of val/a188/cost.py and
empty.py. I removed the temporary archives and rebuilt both full libraries
with the normal content-keyed build (seeded intermediate caches, no copied
libraries or executables). runtime-e59e872a9d8c08fc vs runtime-059642eff8289b36.
Each has 125 members, 99 distinct keys per side, only 25 vendor C objects and
mimalloc shared. Thus all runtime C++ and prelude units reflect the appropriate
header. Both pairs of emitted main C++ files compare equal.

asm.py uses objdump -Cd on the linked i_weak_get in each of the four
executables. After normalizing relocations and the name pointer the two mains
agree on each side. Both versions have 113 disassembly instruction lines
including padding, 22 jumps. Immediately after the null-target check,

    parent  testb  $0x2,0xd(%rax)
    HEAD    testw  $0x202,0xc(%rax)

Both have the same jne to the None path and the same fall-through to taking
a reference. One memory operand in each, the same flag field, no additional
load or branch. More precisely the test itself reads memory. The old test
read the high byte for PUT_OFF and the new one reads both bytes including
DEAD. The wider test uses two extra instruction bytes, absorbed by shorter
NOP padding. See cost-{pre,post}.asm.

Callgrind 3.28.1, seed 0. cgstats.py checks class names and completion
booleans, verifies exactly N calls from each loop to bella::delete_fast
and differences inclusive Ir on that edge at 8,000 and 4,000 divided by
4,000. Function Ir includes construction, optional attribute store, deletion
and loop. The three empty loops share one process per size and revision,
so only the per-loop edges separate those shapes. One pair per shape.

| Shape | Release parent | Release HEAD | Change | Function parent | Function HEAD |
|---|---:|---:|---:|---:|---:|
| Plain empty | 235.00 | 235.00 | 0.00 | 1662.10 | 1662.76 |
| Future empty | 1390.00 | 1390.00 | 0.00 | 4033.00 | 4033.88 |
| Child empty | 1529.00 | 1426.00 | −103.00 | 4432.65 | 4330.58 |
| Plain payload | 1271.77 | 1272.35 | +0.58 | 3831.24 | 3967.72 |
| Future payload | 2227.31 | 2228.17 | +0.86 | 5552.14 | 5670.51 |
| Child payload | 2366.80 | 2264.35 | −102.45 | 6614.50 | 6564.94 |

All 16 exits 0 with the class names and True, agreeing with the pin.
bench-{pre,post}.log have the result lines, cgstats.log the raw totals
and differences. The payload release_attributes → release_instance_dict
edge grows by 8,000 calls across sizes on parent Child, 4,000 on HEAD.
Plain and exact both grow by 4,000 on both revisions. For all three
empty loops together it goes from 12,000 to 8,000. The Child payload edge
saves 99.78 Ir and release_attributes itself saves 3.02. The latter's
own counts for payload Plain are 114.01 to 113.90 and for exact Future
394.04 to 394.01. The duplicate-call cost behind A188's roughly +106 is
gone. This does not imply an exact return to A188's older baseline.
Control releases are effectively unchanged within one instruction per
object. Full-loop costs with payload vary much more, including increases
of 136 and 118 Ir on the controls. This one pair does not establish a
whole-loop performance guarantee or a wall-clock speedup.

## Reproduction and limits

From the checkout root, `bash val/a194/setup.sh post 8e04904a` and
`bash val/a194/setup.sh pre 2601c1d3` recreate the disposable trees.
They use a symlink to the pinned venv, local copies of the wrappers,
the original shared slot locks, and intermediate caches. Run the scripts
from this root. env keeps temporary files and caches in the review area.
For the pin alone recreate val/a194/py with .venv linked to the checkout's
venv. Use `PYTHONHASHSEED=0 .venv/bin/python -P -s val/a194/matrix.py Future slots rc`
or any argument triple from matrix-py.jsonl. For the entire matrix use
`(source val/a194/env py && .venv/bin/python ../matrixrun.py py)`,
then `bash val/a194/matrix.sh post` and `.venv/bin/python val/a194/analyze.py post`
(likewise pre). kept.sh takes py, pre and post in order. extra-run.sh takes
py and post. views.sh compares pin and model. All custom builds used
`BELLA_ORACLE=off .venv/bin/python val/wbuild.py TAG PROGRAM...`.
For the parent model test copy model_test.py into pre/val/test_weak_release.py
and run pytest there from the pre root. checks.sh runs the requested
object, pipeline and case checks on HEAD. syntax.sh takes a revision label.
Run bench.sh pre and post last with 70G free, then cgstats.py.

I did not run the combined 155-row process on the aborting parent. Its
two kept compiled assertions were evaluated via isolated inputs. The
unmodified tests ran on HEAD. No remote CI, external network, Docker,
different compiler, debugger, full repository suite, full conformance
corpus, free-threaded Python or exit-order study. The review uses the
local pinned Python and host GCC. No tracked files, Git state or
expectations changed. Temporary builds and binaries removed.

## Verdict

**Accept with the listed open items recorded.** A188-1 is resolved and
the extra managed-dict call is gone. A194-1 is an older, separately
reproducible ordering defect. A194-2 affects how much evidence a failed
test preserves. Neither blocks this change.
