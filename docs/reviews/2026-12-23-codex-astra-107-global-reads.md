# Worker 21 • global reads at aa5d0db

The premise differs from this checkout. B2 already gives ordinary modules and preludes per-name cells (pipeline/backend/cpp.py 343, runtime.hpp 1399–1509, docs/l2.md decision 6). An inlined typed load and the boxed helper read an index then a dict entry. They can avoid hashing and both probes even on a builtin. Staged units, class mapping lookups and fallback need separate accounting. The compiler, model and runtime sources are unchanged. Measurements use slugs and markdown and one repetition per benchmark process.

## What a load and a write do

Section 8 of the spec gives globals priority at the instant of the read. An own bare name statically bound nowhere and not a builtin is a compile-time NameError. Library modules can have names injected dynamically and resolve at runtime. E-06 excludes replacing or deleting a module's __builtins__ (visible binding refused, indirect writes stay in the dict without retargeting its functions). Writing the builtins module itself is allowed. Section 8 and C-6-26 make that distinction important. E-01 stages definition-time generated texts captured by the dry run, including calls reached from module bodies, excluding new run-only texts. A staged exec writes its actual target dict. With separate locals its top-level mapping comes first and its functions use the globals. core.cpp 253–289 stores a supplied builtins dict on the text's Module when different from the standard one. Ordinary modules use builtins_namespace(), or builtins_module()->dict on the slow path. Runtime namespaces that stand for C can use the startup copy instead. Import's __import__ lookup has its own rule.

cpp.py 343–391, 508–529 and 657 assign slots per compiled unit and install a layout only if the dict has none and there are no separate locals. Multiple instances can share code and layout. Each has its own entries and indices. Functions hold their actual namespace. At 1794–1845 a global takes load_global, a module name takes load_module_name, including inlined module comprehensions. With no separate locals this calls the same helper. Class namespaces and classdict lookups try mapping_get first, then the two-argument global helper. Staged units have no layout. The typed path at 1169 asks for load_global_cell. Boxed code calls the noinline four-argument overload around it. A module attribute after a global read is a separate lookup.

runtime.hpp 1399–1509 checks the actual namespace's cells and layout, reads at[i], then reads the live entry. An absent slot in a non-general namespace consults the current builtins through the unit's builtins_of and builtins_at and that namespace's own cells. On first mapping or change of layout, call.cpp 569–581 looks up or adds a builtins slot. Layout::add and namespace_cell_of can hash and probe here. General or incompatible namespaces, absent answers and lazy imports reach call.cpp 554–567. This probes the globals and only on absence the selected builtins, checks for a missing runtime facility, then raises NameError with name, or reifies a lazy value in the dict that supplied it. Successful loads return an owning Ref or Owned. The slow path via core.cpp 1232, 1285 and 1358 runs dict_key_hash on each dict. Str::hash caches SipHash13 with sentinel -1. Layout creation itself asks for each hash. object.hpp 930 compares key identity first, then hash and exact text. Equality that can call Python keeps the starting key and checks for restart.

Imports, class and function definitions bind the returned object by the ordinary store. E.g. in rows.cpp look for store_module_name of S_json, S_Point and S_fib. Global store through a filled, matching cell exchanges the entry, increments version and only then releases the old object. Otherwise dict_set uses dict_put. Deletion through a filled cell removes the entry and releases key then value, else dict_del or NameError. globals(), vars(module) and module.__dict__ expose the dict itself in the ordinary case. setattr on a normal module reaches that dict after descriptor checks. Ordinary dict operations maintain the cells whichever alias wrote it. The bulk clone exception is reproduced below. Insert appends, removal resets the index, popitem and remove-by-index also notify, clear invalidates all and a rebuild remaps live indices after compaction. A non-exact key entering the namespace disables its cells permanently, even after clear. DictObject::version counts mutations including overwrites. DictObject::layout counts rebuilds and clears, missing ordinary adds and removals. Neither alone is a CPython keys version. See object.hpp 779–794, 839–855, 998–1013, 1066–1184 and 1289–1331.

## CPython 3.15.2

In the pinned tree Python/bytecodes.c 2251–2352 starts with _PyEval_LoadGlobalStackRef and a conditional null for a call. Python/specialize.c 1347–1469 requires an exact globals dict with combined unicode keys. A module hit needs its keys version and entry index to fit 16 bits. A global miss needs exact combined unicode builtins too and both versions and the builtin index to fit. No absent or lazy answer is installed. There is also a lock contention check on free-threaded builds. The module instruction guards exact dict and current keys version, reads the current value at that index, deopts on null and takes a stack reference. The builtin instruction first guards the globals version to justify absence and does the same on builtins. The free-threaded path also verifies the value while acquiring it.

Objects/dictobject.c 644, 843, 1011, 1887, 1929, 2025, 2903, 3095, 4996, 5112 and 8102–8147 give these invalidations.

* Each keys object gets a lazy, interpreter-wide 32-bit id. Zero means invalid or unavailable. Issuance stops on exhaustion. The shared empty keys have version 1. New tables, even cloned combined keys, start unversioned. Rebuilding for resize, compaction or conversion replaces keys. Clear resets to empty (already empty singleton stays empty). Another dict can satisfy the same empty absence guard. Reusing an address does not reuse a version.
* In combined dicts insertion, successful deletion including pop and popitem invalidate even for unrelated keys. A miss without mutation leaves the index valid. A normal overwrite leaves the keys version alone, including overwriting the very name loaded. The exception matters here. Objects/moduleobject.c 199–223 clears the version for MODIFIED to an exact lazy import via MODULE_WATCHER_ID on the watched dicts. This prevents a specialised read returning a proxy, even after replacing an existing value. A subsequent rebind can trigger further mutations via decref.
* With split keys a new shared key invalidates the shared version. Filling or emptying an existing instance value slot does not change those keys. Split tables do not qualify here. Conversion to combined installs another table. Versioning the address of an instance's values would be different.
* Separately, Python/optimizer_analysis.c 141 and Python/pylifecycle.c 656 invalidate tier-two dependencies on watched globals changes and executors on builtins changes subject to the mutation budget. The globals callback counts the mutation and unwatches. These are stronger assumptions than the tier-one entry index.

The adaptive counter experiment (versions.py, warm each site 500 times, inspect immediately before and after the next call) saw module and builtin sites hit through an existing module write and through replacement of builtins.abs. Both missed on unrelated globals insertion and deletion. Only the builtin missed on unrelated builtins insertion. All ten calls returned the current object. The first CPython probe also printed 'call 17', 'final', 'old final' in that order for a callable losing its last global binding while the argument executes.

staged.cpp 68–121 reads __builtins__ at text entry, inserts the standard dict if absent, unwraps modules, accepts a dict and stops on unsupported mappings or overrides. ops.cpp 1847 and 1909 use program_dict for ordinary module writes. imports.cpp 2546 and 2730 supply the attribute path and exposed dict.

## Choice of prototype

The baseline reached a build slot at about 05:15 UTC. The probes started with CPython. The throwaway changes only emitted C++ under val/globals. The first Python-only preview showed render and call emitted boxed, so their two calls use the same private read with a boxed consumer. The benchmark has three typed str sites (two in dicts, one in strings). The previous worker's profiles suggested why to try (a) first. On that tree the slow two-argument helper cost only 136,552 Ir in fib and 652,844 in markdown. Existing B2 already bypasses its probes on the hot loops. docs/l2.md decision 6 also explicitly rules out adding the earlier proposed per-site cache without a new decision.

## Choices for the author

**(a) Keep the present model.** The two usual dict tricks already exist. On the slow path an internal exact-name helper could reuse the current Str::hash if computed and carry the computed hash through to the fallback. Preserve first-hash timing, identity, equality, restart, the precise absence/exception distinction and which dict to reify into. core.cpp 473's exact_str_get is a collector check. Its inconclusive result on a competing key is unsafe as proof of absence. Do not equate exact query with exact table. Replacing the slow lookup implementation without changing its contract needs no new L2 rule or model state.

A global never has the blanket lifetime guarantee of the local in docs/design.md “A local read where it is used”. The caller evaluates and owns the selected callee before its arguments. It transfers or releases it at the existing point even on exception. A new value in the dict, or a version check after evaluating g in f(g()), cannot recover the old callable. A callable can remove even itself, and a descriptor, equality, argument destructor, finaliser, collector callback or signal check can change the binding. Holding the namespace protects the dict and does not protect its old value. Missing the count can change weakrefs, destruction order or call target. Initial lookup can itself run Python. A view needs a proof through the last use, including implicit releases and exceptional exits. Examples are an immediate, an immortal object identified at the original read, an independent dominating owner covering the entire use, or a direct read finished by an operation with no intervening re-entry or escape (such as consuming the tag for an identity test). A generic call, arithmetic, truth conversion, attribute access and subscript fail that last condition. Keep a strong reference for mutable targets across any user code. A general global view needs an author decision, L2 lifetime and operand rules, independent validation and evaluator checks. The experiment instead folds an existing guard on an immortal into a specific emitted operation. No new L2 operation, general borrow or cache is required.

**(b) A hypothetical per-site index.** Decision 6 expressly declined this. An index alone cannot distinguish namespace instances or detect a newly added shadow. Use an unforgeable keys identity valid only for the current layout, or a nonreusable namespace serial plus a shape epoch. A pointer and per-dict counter alone are unsafe on reuse. Refuse on wrap or unversionable dictionaries. Cache no owning references. For an exact combined str namespace with a module hit compare the current token and reread the current entry including lazy check. For a builtin hit compare both actual tokens, preserving the proof that the module had no such name. On mismatch use the original lookup, once. Fill only from stable non-reentrant exact tables, never across lazy reification. Never negative-cache a NameError. An exception object and traceback must be fresh. Leave general namespaces and mappings to the original path. Scope a site to its code and name and respect the runtime's threading discipline.

Invalidate on insert including setdefault, delete/pop/popitem/remove by index, clear, growth, compaction, bulk copy/clone, table replacement, key-kind change and invalidating conversion, before any decref that can re-enter. Use a live lazy check or also invalidate on lazy replacement. With the check an ordinary overwrite needs no shape write. DictObject::layout is also used for equality restart, so changing its meaning can change visible comparisons. DictObject::version could instead over-invalidate on every overwrite, with additional identity, wrap and coverage checks. A separate 64-bit token costs eight bytes per dict before padding and at least a store when invalidated, plus issuance on refill. A namespace-only token in Cells costs the field just there, piggybacks on the existing insertion, removal and rebuild branches and needs coverage for every bulk path. Namespaces without cells would need registration or be skipped. Per site, two 64-bit tokens and an index take about 24 bytes before other metadata. Neither mutation cost nor footprint on a target was directly timed. This changes cache and dict invariants, hence model first and author approval. A transparent runtime helper and emitter suffice at the IR boundary.

**(c) Fixed value cells.** The existing B2 index is already per namespace and name. The model is RefLayout and RefNamespace at refmodel/objects.py 1610 onward. A true fixed value cell removes an entry indirection. Keep one stable cell per statically named binding per namespace. The live ordered dict entry would reference the cell, with the original key object and hash. One owner and one GC edge for the value, visited in the original order. Never store a second owning copy. Keep unrelated keys ordinary. Allocate stable storage also for a growing builtins layout, whose indices a consumer can share but whose values it must read afresh. Do not cache a raw pointer beyond its namespace lifetime. A function retaining its namespace can outlive the module object and a reimport can create a second instance.

Update the cell on every successful store, including update/clone, staged writes, import, lazy resolution and setattr. Install before releasing the old value. Preserve dict identity and all dict readers, including iteration, copies, vars, views, equality, popitem, clear and shutdown. An empty cell has no ordered entry. Deletion unlinks, empties and updates counters before releasing key and value in order. Reinsertion even through an equal dynamically made name appends a new entry. Resize preserves order and reconnects entries. An overwrite must leave iteration valid. Size and key changes must retain the iterator's checks. On entering general-key mode either convert under the model or keep a coherent indirection while routing reads through full dict equality. Raw globals expose the lazy proxy until a resolving read, with errors and effects at that read. A bare name never calls module __getattr__. Module attribute lookup still handles descriptors first, lazy and pending imports, module hooks and missing attributes (imports.cpp 2546, D-38). A missing global reaches the current builtins and then NameError. Assignment to the builtins module, cyclic initialization and transient absence must stay visible. A new value representation affects every direct entries reader and writer, accounting for roots, finalisation and memory. It needs author agreement and a reference model before a header. It can keep today's L2 if confined to the storage implementation. No fixed-value prototype was made.

## Stock profiles

One invocation from process start through exit, seed 0. Exact, typed, normal compiler flags. Timed runs contain no counters. The row argument after the name is 1. Each row checksum and output format matched CPython with the clock field excluded. Both target outputs and statuses matched their recordings. Ir below comes from Callgrind, parsed with val/profile/analyse.py. Box is the four-argument load_global, self only. Slow is the two-argument overload, inclusive. Get is its outgoing dict_get cost, already in slow. Cold is builtin_cell_slow inclusive, shared across all sites using a given layout and name, with names also shared across layouts in the same builtins. These costs exclude caller code and inlined typed paths. The actual probe share Get/whole is 0.122% for slugs, 0.132% for markdown, 0.011–0.057% on rows. Even eliminating the entire slow helper could recover at most 0.159% on any of these inputs before costs. That is a generous ceiling since it includes general equality, lazy resolution and reference acquisition.

| Work | Whole Ir | Box calls | Box self Ir | Slow calls | Slow Ir | Get Ir | Cold calls | Cold Ir |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| fib |196076819|23108|1208750|671|136552|112078|270|71457|
| loop |222843682|23108|1208750|671|136552|112078|270|71949|
| methods |498431707|23108|1208750|671|136552|112078|270|73707|
| strings |671603778|23109|1208817|671|136552|112078|272|72492|
| dicts |1013858964|23109|1208817|671|136552|112078|271|71731|
| sort |455420254|23110|1208880|671|136552|112078|271|72390|
| json |253168183|63160|3891786|671|136552|112078|279|74734|
| slugs |125672845|28623|1487317|922|186510|153184|351|89565|
| markdown |410691567|134313|6920154|3053|652844|541902|529|117847|

lazy.txt confirmed the lazy overwrite on the pin. After 500 calls, assigning an existing x by lazy import fractions as x exposed a lazy_import in globals(). The next specialised load returned fractions, replaced the proxy with a module and took the counter from 416 to 408. Only the counter and opcode are used here. Lib/opcode.py 53–57 labels the other cache words in a different order than Include/internal/pycore_code.h 67–72.

The private census adds an expression-scoped site label (unit, emitted line, operation) to executed units selected by the stock Callgrind symbols. It counts class mapping fall-through, including the class_module intrinsic, only when it reaches globals. It counts neither a successful class-local mapping lookup nor the attribute path of a module. A successful lazy read records the resolved result. Cold mapping events are counted separately from the dict_get operations of the two-argument helper. Instrumented probe slots count indices visited, including the terminal slot, and exact text comparisons after failed identity. All instrumentation runs separately from the cost measurements.

Post-body writes use the return of a compiled module_body, or note_filled for native namespaces. Entry into the compiled body removes the marker set by import preparation. A staged text does not finish its host. The last label is used for shared prelude namespaces. The log stops at finalize_at_exit, so it includes atexit work but excludes teardown's clearing pass. It observes successful stores (insert and overwrite, including identical value), setdefault insertion, clone, deletes, pop and clear in the dict operations and filled-cell store. Grouping by module name pools repeated instances and synthetic names, notably <string>. The main benchmark work runs inside its module body. Never written after return therefore does not imply constant at a read.

## Marginal cost controls, Ir per operation

Private rows-prices.cpp adds prices.hpp just after main is defined. For each fixed name in that actual layout, distinct noipa parents call identical loops of 10,000 operations with compiler memory barriers and an opaque consumer. Callgrind arc cost divided by 10,000 minus a 2 Ir empty loop, rounded. Warm hashes, current tables, no argument evaluation or invocation of the selected result. Typed, boxed and two-argument slow include consuming and giving back the count. The separately measured pair and individual halves are alternative controls, including tests even for an immortal. Their instructions overlap with the load and differ by register allocation, so columns are not additive. The counted objects stay live and already buffered. Last decref, finalisation and new candidate work cost more. The boxed helper itself is the one linked into the program. Its caller in this control uses PROGRAM_FLAGS. The library's releases and call handovers can have different costs.

| Name | dict_key_hash | dict_find prehashed | first dict_get | second dict_get | inc | dec | pair | typed | boxed | slow |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| fib, Point |46|59|104|–|10|16|25|44|69|156|
| str |46|48|94|104|10|7|17|60|83|251|
| hex |46|69|115|104|10|16|25|68|92|284|
| equal distinct fib |46|169|214|–|–|–|–|–|–|–|
| absent |46|69|115|115|–|–|–|–|–|34245|

The equal distinct str adds 110 Ir including the comparison hook and type tests. Identity adds no text comparison. The first miss for hex costs 21 more than for str in this table. The NameError control includes building, throwing, catching and disposing of the missing-name exception locally, without Python-level handling. Hashing here means entering dict_key_hash with the cached hash, not running SipHash. On an already mapped cell hit, both hash counts, both probe counts and the number of text comparisons are zero. The first builtins mapping is separate, averaging about 223–273 Ir per call in the stock profiles, including layout growth.

## Prototype and measured deltas

Option (a), no additional cache. experiment.py substitutes a private copy of load_global_cell in the emitted C++ for the one-argument str guards at rows.cpp lines 1175, 1324 and 1343. It reads the live cells as before. On identity with the immortal str type, an empty handle means that exact callable was selected at the original evaluation point. It skips both handle count paths and the lazy-kind test for that known type. All other results are held normally, including mortal builtins. The slow path is identical and a slow str can still take the original direct arm. The original arguments run once, in place. The boxed test consumer reconstructs only the already-selected immortal for invoke_moving. It never consults either namespace again. There is no analogous assumption for fib, Point or hex. This is safe only for a handle used solely in the paired guard/call, with no intermediate observation of that slot. A production lowering needs the emitter and its guard validation to ensure that pairing.

| Work | str selections | Before Ir | After Ir | Saved Ir | Whole | Function self before → after |
|---|---:|---:|---:|---:|---:|---:|
| dicts |600000|1013858964|1006807758|7051206|0.695%|127249128 → 118549706|
| strings |300000|671603778|667099838|4503940|0.671%|102600190 → 98100188|

Both variants passed the same reference check as the baseline. The function self deltas are 14.5 and 15.0 Ir per selected call. The whole-program deltas are 11.75 and 15.01. In particular do not price the guard by attributing the whole dicts change to it. Instructions elsewhere increased there. These are one-run Ir comparisons, not wall-time results. No other benchmark or target executes these three specific sites. The cheap probe work is already done on their hot paths. A guarded shortcut on an already specialized immortal has measurable but limited value.

## Correctness checks

probe.py and peer21.py matched CPython byte for byte including stderr and exit status at seeds 0, 1 and 21, both stock and patched. This includes a typed loop site in turn, boxed sites in render and call, repeated reads of a missing then present global, direct store/delete/reinsert, cross-module setattr, delattr and __dict__ mutation, builtin shadow and removal, a callee writing its own name, a last-owner callable replaced during argument evaluation whose finaliser writes two names, deletion and restoration of builtins.str itself, a globals iterator across value replacement and size change, 500 insertions and a dynamically made equal string key. The active binding remains selected through arguments. The program prints '17 callee next', 'call 17', 'final', 'old final', 'read 42' and finally 'str 14 0'.

**Stock mismatch found separately.** val/globals/clone.py passed CPython and failed the stock comparison on seed 0. Both print 'in dict 7 changed' and 'value 7'. CPython then prints 'str changed', Bella 'str 3'. Both exit 0 with empty stderr. In a function keep a reference to the namespace and reader, clear globals, update from a clean two-key dict containing a value and a replacement str callable, then read both. ops.cpp 2851–2855 calls dict_clone_into when the destination is empty. object.hpp 1222–1236 assumes a new dict without cells. It copies entries and indices and increments version and layout but never repopulates existing cells or disables them for a general source. After clear the slots are all negative. The non-builtin reaches the slow dict lookup, whereas the str cell miss finds the builtin and skips the real entry. A normal per-entry restore makes both correct again. This breaks the premise of any cell optimization including the private shortcut. No change to the runtime or expectations. A follow-up should model bulk replacement into an already exposed namespace, including general keys, and test the full clone predicate and all APIs that use it.

## Executed reads

Site means a distinct emitted expression reached, so two emitted copies of source code count separately. Spelling is distinct text. Names are pairs of requesting module label and text, even when the answer comes from builtins. The tables count all namespace reads that reach globals, including module bodies and class mapping misses. Global-only counts for direct emitted loads are global plus global_cell in summary.csv. There were zero NameErrors on every work item. The typed column counts inlined reads. The other reads consist of Box calls above plus class misses. All nine counter runs passed their output checks. Box, cold and slow counts independently agree with the uninstrumented Callgrind counts. Removing site labels and body markers from all three main units reproduced the stock C++.


| Work | Total | Module | Builtins | Typed | Class misses | Sites | Spellings | Names |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|fib|659192|649589|9603|635621|463|2903|781|1276|
|loop|23572|13968|9604|1|463|2901|780|1275|
|methods|323573|313969|9604|300002|463|2903|781|1276|
|strings|623573|13968|609605|600001|463|2904|780|1277|
|dicts|623573|13968|609605|600001|463|2904|780|1276|
|sort|23573|13968|9605|0|463|2902|780|1276|
|json|63623|13982|49641|0|463|2936|785|1291|
|slugs|29209|17565|11644|0|586|3688|971|1627|
|markdown|135488|85395|50093|0|1175|6500|1475|2497|

Driver is a Python function defined in the benchmark or driver. Python counts other shown Python functions, including dependencies. Hidden counts runtime Python functions with hidden code. Native is Kind::Builtin. Type is a non-heap class and class a heap class, so this is a runtime representation split, not source provenance. Scalars are constant-like values including str, bytes, numbers and singletons. Other includes containers and arbitrary instances. None of these counts proves constancy. kinds.csv cross-tabulates the same categories by source path.


| Work | Driver | Python | Hidden | Native | Type | Class | Module | Scalar | Other |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|fib|635629|1157|2749|10510|3437|1960|689|1029|2032|
|loop|8|1157|2749|10510|3438|1960|689|1029|2032|
|methods|8|1157|2749|10510|3438|301961|689|1029|2032|
|strings|8|1157|2749|310511|303438|1960|689|1029|2032|
|dicts|8|1157|2749|10511|603438|1960|689|1029|2032|
|sort|8|1157|2749|10511|3438|1960|689|1029|2032|
|json|8|1157|2754|10531|43457|1962|690|1031|2033|
|slugs|9|1382|3578|12760|4413|2393|1050|1391|2233|
|markdown|9|6837|8910|45169|18856|7491|3428|11381|33407|

In summary.csv and kinds.csv, M and B are module and builtins cell hits, m and b slow hits, L a slow module lazy hit. One lazy resolution occurred in markdown, dataclasses.re. Class misses contribute 463 slow reads per row, 586 for slugs and 1,175 for markdown. The other non-lazy slow reads are all prelude_bootstrap_c (208, 336 and 1,877), a different unit running in the bootstrap namespace. Staged functions contributed zero slow reads here. On the slow global path all dict_get hashes were warm. No equal-hash nonidentical exact string required text comparison. The slots column gives first and second probe steps. Cold mapping setup is separate.


| Work | M | B | m + L | b | Slow sites | First probes | Second probes | Slots G / B |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|fib|649220|9301|369|302|532|671|302|1267 / 569|
|loop|13599|9302|369|302|532|671|302|1267 / 569|
|methods|313600|9302|369|302|532|671|302|1267 / 569|
|strings|13599|609303|369|302|532|671|302|1267 / 569|
|dicts|13599|609303|369|302|532|671|302|1267 / 569|
|sort|13599|9303|369|302|532|671|302|1267 / 569|
|json|13613|49339|369|302|532|671|302|1267 / 569|
|slugs|17069|11218|496|426|655|922|426|1678 / 762|
|markdown|83844|48591|1551|1502|1264|3053|1502|6460 / 3106|

The next table counts stores by requesting namespace and spelling among names read. Once and often mean one and two or more stores after the body. The last three columns include names never read, giving total stores, distinct names written and names written repeatedly. Every run also removed __main__.__file__ once (call.cpp 5217–5219), outside the set read. No loaded pair was deleted in this interval.


| Work | Never | Once | Often | All stores | All written | Repeated |
|---|---:|---:|---:|---:|---:|---:|
|fib|1275|1|0|62|62|0|
|loop|1274|1|0|62|62|0|
|methods|1275|1|0|62|62|0|
|strings|1276|1|0|62|62|0|
|dicts|1275|1|0|62|62|0|
|sort|1275|1|0|62|62|0|
|json|1290|1|0|62|62|0|
|slugs|1625|2|0|78|78|0|
|markdown|2490|7|0|118|115|3|

The only once-written loaded name in each row was _frozen_importlib._imp. Slugs adds _frozen_importlib._bella_os_before_genericpath. Markdown adds to those _frozen_importlib.__name__, _frozen_importlib._typealias_type, _frozen_importlib_external.__name__, dataclasses._MODULE_IDENTIFIER_RE and dataclasses.re. The three repeatedly written names were package metadata in the two import modules and the external module's __file__. See stores.tsv for every pair. A miss cache also depends on writes to unrelated names and both namespaces. These store counts cannot certify an absence or an invariant value.

## What could be saved

Read Ir combines measured box self, slow and cold inclusive Ir with estimated typed acquisition (28 for fib or Point, 53 for str or range, 52 for hex, from the warm loop minus its separate decrement). Read % divides that by whole Ir. With release adds 16 per mortal object and 7 per immortal as a uniform sensitivity estimate, zero for immediates. It does not measure when a consumer releases or transfers a reference. These estimates omit caller setup, mapping work before globals, and effects of register allocation and actual release paths. The stock helper totals above are direct measurements.

The last columns are separate scenarios in thousands of Ir. A-hash multiplies slow second probes by 46, optimistic if skipping the second hash invocation. A-str uses 15 times all builtin str type selections, including reads with no eligible call, for scale only. B-slow is the number of slow visits after the first at each slow site times 150 Ir saved per repeat, assuming every repeat remains eligible, no invalidation or maintenance cost and no change on cell paths. C-direct assumes a fixed value instead of entry index saves three instructions per successful cell hit for one fewer index/entry address calculation, no change to fallback and no added costs elsewhere. No measured deltas are claimed for B or C.


| Work | Read Ir | Read % | With release % | A-hash k | A-str k | B-slow k | C-direct k |
|---|---:|---:|---:|---:|---:|---:|---:|
|fib|19215101|9.80|15.15|13.9|3.3|20.9|1975.6|
|loop|1417304|0.64|0.78|13.9|3.3|20.9|68.7|
|methods|9819540|1.97|3.00|13.9|3.3|20.9|968.7|
|strings|32918814|4.90|5.98|13.9|4503.3|20.9|1868.7|
|dicts|33218053|3.28|3.72|13.9|9003.3|20.9|1868.7|
|sort|1417822|0.31|0.38|13.9|3.3|20.9|68.7|
|json|4103072|1.62|1.86|13.9|603.4|20.9|188.9|
|slugs|1763392|1.40|1.71|19.6|5.5|40.0|84.9|
|markdown|7690845|1.87|2.31|69.1|16.6|268.4|397.3|

Replacing B2 with a per-site scheme also changes each already fast hit. A net penalty of even one instruction per such hit would exceed the B-slow scenario in all seven rows. The sensitivity per additional instruction is M+B, including 28,287 hits in slugs and 132,435 in markdown. A token pair must beat the builtins mapping checks to win there. The additional site storage at 24 bytes each for reached sites alone is about 89 KB and 156 KB for the targets. Direct cells at eight bytes could replace today's eight-byte index, but still need key membership, deletion and order bookkeeping and a way to address the value from each dict entry. Savings of three Ir per hit amount to under 0.1% of each target. My recommendation is to fix clone coherence first and keep B2. Consider the immortal guard where the typed call already exists. Neither target has a hot typed global site in these runs.

## 1. Files added and why

* val/REPORT.md records the evidence, options, limitations and open questions.
* val/globals/rows.py is the unchanged benchmark copied beside the private binaries.
* val/globals/run.py adapts val/calls/run.py for stock profiles, result checks and private relinking through pipeline.build.
* val/globals/countbuild.py adapts val/calls/countbuild.py to recompile the observed units and runtime privately.
* val/globals/instrument.py makes the instrumented copies, labels sites and observes namespace writes.
* val/globals/count.hpp declares instrumentation scopes.
* val/globals/count.cpp classifies answers, counts probes and stores and emits per-process records.
* val/globals/prices.hpp implements the controlled cost loops.
* val/globals/str.hpp contains the private lookup and guard consumers for option (a).
* val/globals/experiment.py edits only emitted C++, builds, measures and compares outputs.
* val/globals/probe.py tests live lookup, order, lifetime, iteration and shadowing.
* val/globals/peer21.py mutates the probe namespace from another module.
* val/globals/clone.py reproduces the separate stock mismatch.
* val/globals/versions.py checks CPython specialisation after ordinary mutations.
* val/globals/lazy.txt checks CPython specialisation after replacing a value with a lazy import.
* val/globals/tables.py parses profiles with val/profile/analyse.py, reconciles independent counts and writes the numerical data.
* val/globals/summary.csv gives per-program totals, costs and execution counts.
* val/globals/kinds.csv splits read counts by path and result representation.
* val/globals/stores.tsv gives per-name store and deletion counts including zeroes for names read.
* val/globals/rows-prices.cpp is the emitted benchmark with the cost controls inserted.
* val/globals/rows-fast.cpp is the emitted benchmark with the three substitutions.
* val/globals/probe-fast.cpp is the emitted adversarial test with the three substitutions.
* val/globals/scratch.tsv lists the generated scratch files under val/globals and their purposes, one file per line, including profiles, binaries, counters, emitted copies, logs and intermediate objects.

The build machinery also uses the normal ignored worktree caches. No tracked changes or edits to expectations. Reproduction of the counter build from changed instrumentation requires a fresh raw/observed directory because its private objects are reused by filename.

## 2. Checks and outcomes

Run from the root with the supplied environment. The build scripts use val.slots.held(), the build wrapper's slot mechanism. The two build invocations used PYTHONHASHSEED=0 PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1 BELLA_FIDELITY=exact BELLA_TYPED=on. The scripts set vendor PYTHONPATH internally. Subprocess measurements use targets.run_targets.env_for(0), target registry argv and cwd targets, or cwd val/globals and ROW 1. Each profile is serial, unpinned, with valgrind --tool=callgrind --vgdb=no and separate output and log paths. The executable and target names are in the profiles and the scripts. Python checks below use .venv/bin/python. Related repeated checks and inline diagnostics are grouped.

* `.venv/bin/python -V`, `valgrind --version`, `g++ -dumpfullversion`, `.venv/bin/python -c 'from pipeline import build as b; print(b.CXX,b.STD,b._compiler_identity(b.CXX))'` gave Python 3.15.2, Valgrind 3.28.1 and host g++ 16.2.1 c++26 x86_64-redhat-linux. These are local results outside the vanilla GCC 16.2.0 image.
* `PYTHONPATH="$PWD/val/globals" PYTHONHASHSEED=0 .venv/bin/python -P -s val/globals/probe.py` passed before the prototype and with the extended typed and missing-builtin checks. Final line was str 14 0.
* `PYTHONHASHSEED=0 .venv/bin/python -P -s val/globals/versions.py` produced ten current answers and the hit pattern above. The initial inline dis probe of len showed LOAD_GLOBAL_BUILTIN.
* `PYTHONHASHSEED=0 .venv/bin/python -P -s val/globals/lazy.txt` and its inline precursor showed lazy_import then fractions module and the counter change above.
* `PYTHONHASHSEED=0 .venv/bin/python -P -s val/globals/clone.py` printed str changed after the update, exit 0.
* `.venv/bin/python val/globals/run.py base > val/globals/raw/base.log 2>&1` built rows, cli_easy_slugs and service_tricky_markdown, passed all nine profile output checks. The cost table gives each result.
* Inline Python checks of instrument.headers, instrument.runtime and instrument.finish over the prior worker's emitted copies passed. The Python-only probe preview via find_program_modules, oracle.program_types, build.to_cpp and experiment.patch initially failed the typed-only match. After adding the boxed consumer it matched render and call. The final preview also matched turn. The prior rows copy matched three substitutions.
* Inline profile diagnostics with Profile.read on the previous worker's fib, json and markdown, then all nine stock profiles via tables.profile, gave the helper totals recorded above. The inline function comparison for dicts and strings gave the self costs in the prototype table.
* `.venv/bin/python -u val/globals/experiment.py all > val/globals/raw/all.log 2>&1` exited 1 with failed comparisons or runs ['clone']. Both fast profiles and the prices profile passed. Stock and patched probe comparisons passed at seeds 0, 1, 21. Only the separate stock clone comparison failed as reproduced above. All nine count runs completed and passed, with 48, 64 and 125 observed units and no unmatched namespaces. Individual modes are experiment.py measure, experiment.py probe, experiment.py clone, and countbuild.py for the census.
* `PYTHONPATH=val/globals .venv/bin/python -c 'from tables import prices; prices()'` gave the six cost controls above. Inline normalization of the observed main units by removing Scope, Body and the added include compared equal to stock for rows, slugs and markdown. Inline csv, awk and grep checks on *-count.csv and stores.tsv confirmed the slow sources and stored names above.
* `.venv/bin/python val/globals/tables.py > val/globals/raw/table.log` passed all nine reconciliation checks, including independent box, slow and cold counts. Repeated with output verified.log and `cmp val/globals/raw/table.log val/globals/raw/verified.log` passed. The summary.csv projections above were printed by inline Python using the stated formulas.
* `.venv/bin/ruff check val/globals/*.py` initially reported B010, B007 and F841 and later an unused import. Corrected. Final result All checks passed.
* `.venv/bin/python -m mypy val/globals/*.py` initially reported probe's builtins.str assignment and a pre-existing unannotated list in val/slots.py. The probe annotation was corrected. `.venv/bin/python -m mypy --follow-imports=silent val/globals/*.py` subsequently found the profile import and a reused variable type in tables.py. Both corrected. Final result Success, no issues found in 10 source files.
* `cmp bench/rows.py val/globals/rows.py` passed. `git status --short` showed only the already untracked val directory. `git diff --stat` and `git diff --cached --stat` were empty.

## 3. Unfinished and not run

The stock clone discrepancy remains. No production changes were authorised. The private prototype inherits the existing cell invariants. It was not run on the separate clone case. Costs for the inlined part and consumer-side releases are estimates. Wall time, hardware counters, cache misses, footprint changes, alternate workload seeds and target variants were not run. The two alternative storage designs were not implemented. Nightly network query, pinned image, suites, corpus, remaining targets and full target gate were not run. No conformance case was added.

## 4. Questions not decided

* Should general global views ever be introduced at L2? The local rule relies on exclusive control over a fast local. The last-owner probe demonstrates that global mutation can occur between read and invocation. The measured hot counted cases are fib and Point. The measured win here only requires a specific existing immortal type guard.
* Should decision 6 be reopened for site indices or actual fixed value cells? The slow helper costs at most 0.159% here. Three Ir saved per cell hit would be below 0.1% on either target. Both designs require the author's object model decision before any header change.
* Should section 3's Builtins row clarify “bound at compile time” in light of section 8 and E-06? Replacing builtins.str and removing the shadow changes subsequent answers on CPython and in the stock probe. The lookup must remain live. No spec interpretation was written into the compiler.

## 5. Outside the task

* The existing clear/update cell defect above needs a production fix outside this measurement assignment. It affects builtin shadowing even with only exact strings.
* CPython's dis cache labels for LOAD_GLOBAL put index first after the counter, while the C struct puts index last. lazy.txt displays module_keys_version 0 on a warmed module hit. The experiment uses the counter and observes the values directly.
* Strict checking imported val/slots.py reports var-annotated on _KEPT at line 12. It is unchanged.
