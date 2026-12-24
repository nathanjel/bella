# A124 · collector review of b2b980e1

CPython 3.15.2, local GCC 16.2.1, this worktree. Read CLAUDE.md and D-04 first. The full requested test file started in the background and exited 0 (full.log). This checkout has three tests in that file. No nightly or whole-repository gate claimed.

D-04 actually also permits different ordering of finalisation among cyclic members, the composition and order of garbage under SAVEALL, and a specific extra lifetime for on-demand class data. I retain ordered events and compare all three builds strictly, including those observations, but do not classify a permitted difference alone as a defect. No automatic-collection timing or count comparison.

## 1 · By reading

### Walk

* object.hpp 685–708, 4053–70, 4076–4115. Overwrite keeps the slot, pop nulls its key and reinsertion appends. Both loops filter on precisely that key. The only operation inside is visit (3995–4000), a tag and flag test and raw pointer append to a different vector. No descriptor lookup, reference release, Python call, recursive walk or use of the class vector after the span expires. Even a self edge is just another pointer. children_of clears the output first. Size, holes and duplicate edges do not change relative order. Mutation by a hook belongs to another pass.
* core.cpp 465–470, 479–534. Unset fails is_object already. Present fields keep globals, module name, defaults, kwdefaults, doc, name, dictionary (including __wrapped__), closure tuple, cells, annotations, annotate, type parameters and qualname in the same order. No independent wrapped slot. The existing rooted-namespace lookup probes exact strings without invoking key equality.
* object.hpp 356–375, 415–431, 4333–35, 4396–4417, 4643–55. Tombstones count outstanding buffered headers, reset on compaction and drain. Reserving the upper bound changes capacity, never length or iteration. A black root used to be pushed on an empty stack, popped and skipped immediately. A listed white root still takes that path. This equivalence assumes successful allocation.

### Lists

* object.hpp 380–388, 3376, 4253–82, 4500–52, 4588–92. Weak holders are unlinked and queued before calls. Holders themselves white get no callback. A separate plain weak reference can still see the target. During finalisation a death erases the indexed membership and nulls the slot, including a previous, current or future slot. The old seen prefix with its holes filtered, followed by the remaining suffix, equals the new non-null sequence after each call. A new allocation can enter candidates, never this vector. An immediate reference-count finaliser can run inside another. Both paths hold the current object, skip FINALIZED and make identical kind and method calls.
* gc.cpp 64–106 and object.hpp 4690–96 guard through start and stop. A nested request returns zero without callbacks. The callback loop reads the current public list size, and edits there or to gc.garbage do not edit the private list. Raising and unraisable reporting can change roots before the recheck. An actual strong global before trial would prevent listing, so a deletion test needs to publish during a hook.
* object.hpp 4414–19, 4424–90, 4596–4635, 4675–82. After restoring the first trial, the second marks exactly the remaining slots, subtracts fresh internal edges with multiplicity and restores counts and gray bits on both returns. For a valid counted graph no internal subtraction can underflow. A new unlisted cycle holding a member acts as an outside owner this round. Temporary publication matters only if still present. With all zero, the old loop would move each live slot without scanning any children. list_items and list_first skip the same holes, including leading holes and an empty list. With any positive balance the original rescan still appends earlier reached objects for another visit, moves kept objects in scan order behind surviving callback holders and leaves the rest in order. Weak clearing, per-object SAVEALL, clearing and release follow the selected list exactly once.
* Scope of checking (4058–62, 4153–65, 4376–86, 4656–72). It independently checks plain children, copied class values, complete cached ranges, positive outside counts and the ordered initial white set. Both initial trials share the new function walk and black restart. **No independent old finaliser or resurrection computation runs under this macro.** The off comparison is necessary for those claims.

### Permanent dictionaries

* core.cpp 230–261, 334–346, 499–515, imports.cpp 1659–65, 2746, 2833–40, call.cpp 2022, 2208, 4586–90. The counted constructor returns before flagging (including ModuleType and main). Staged globals also skip it. The runtime's immortal sys and builtins retain their dictionaries. The bootstrap stand-in clears the bit on its discarded fresh dictionary before decref. The original modules table has a separate owner independent of the public sys attribute. A replacement dictionary acquires no such guarantee. Registry membership under the exact name is a separate older shortcut, re-tested on traversal. Reload or reimport does not confer the bit by name.
* object.hpp 4341–55, 4367–91. Every omitted path starts at a live owner. A reached child retains the omitted count, including through a self edge or shared tail. A dead incoming parent cannot be made live backwards. Removing entries releases ordinary counts. Projecting root order and ordered child edges onto white therefore gives the same DFS. The empty saved range records the previous end. Index above 32768 or end at least 32768 forces a fresh walk, except that black propagation explicitly skips the owner even there.
* call.cpp 4444–4545, imports.cpp 97, 292, 2835–37. Shutdown clears entries and restores or wipes namespaces. It never gives up the original table's interpreter count in this code, nor an immortal module's md_dict. No terminal decref requiring an unflag was found. This argument would need revisiting if ownership changed.

## 2 · Program comparisons

One source, rows.py. Run with `bash val/a124/run.sh py` for the pinned interpreter and `bash val/a124/build.sh on`, then off and check for the other legs. Each mode gets a fresh process. PYTHONHASHSEED=0, automatic GC disabled. Compile wrappers are off-cxx for the three macros and the existing absolute val/w53/check2-cxx for checking (its header diff is the dormant W53_LIVE registry only). Both runtime warm-ups requested early via w53/slot.py. All private output and TMPDIR under val/a124.

CPython passed all seven invocations. Each snapshot records ordered events then indices of live plain, callback-bearing, late and newly allocated weak targets. w denotes a cleared callback, d a finaliser. Unraisable events name only the exception type. First snapshot follows an explicit collection, then outside rescues are released and a second collection runs. The callbacks row edits both public lists and calls collect in start, finaliser and stop. CPython emits one start/stop pair per outer call. A plain weak reference supplies the actor for a weak callback after its own callback-bearing reference is cleared. In hook 13 a fresh cycle holds node 1 across the first recheck only. In SAVEALL 16, killing slots 0 and 2 leaves [1, 3]. In 17 the late callback runs on the second collection without a second d1.

* Graph key is (graph, topology, N, distribution, action). Topologies 0–3 are ring, complete directed graph, binary tree with back edges and two rings sharing vertex zero. Tiny graphs degenerate to self edges. Distributions 0–3 are none, first, even indices, all. Actions 0–11 follow the requested order, 12 mixes them by index modulo 12. This gives 4 × 40 × 4 × 13 = 8320. Labels on finalising nodes live in slots so clearing the dictionary removes the edges without hiding finaliser identity.
* 89 hook rows cover finalisers and callbacks on slots and dictionary-backed objects, including temporary publication, a new cycle through self, full and partial revival, holes on both sides, already-finalised objects, edits to both lists and SAVEALL. Hook 19 publishes from slot 0 for deletion from slot 1. Pure slots omit dictionary clearing.
* 92 walk rows cover builtin subclasses, suspended finally, method, closure, module, globals and namespace aliases, 64 field masks (defaults, keyword defaults, closure, annotations, custom attribute, wrapped in bit order), 0/7/5000 attributes and 16 cap probes. Setting wrapped necessarily creates the function dictionary. The width is the number of duplicate edges, not an assertion about the exact saved offset after earlier roots.
* 11 namespace scenarios include the original table, sys, builtins, main, math, a user module, deletion, clearing, rebinding, reimport, reload and a single exit transcript. Exit compares only printed events. There is no inference about silent deaths once streams disappear.

Initial release run reproduced all 8320 graph keys, 89 hook, 92 walk, eight namespace and one exit scenario. Reimport of math and importlib.reload each stopped with status 70, E-04. Added an isolated removal and a two-object callback rescue probe to the same file for all legs. The original Python graph, hook and walk runs retained as the oracle. The three-switch library-only warm-up used a subprocess that lost the wrapper's spawn setting and failed binding a multiprocessing socket. The real program build uses wbuild.py directly, which sets spawn in the compiling process.

### Finding A · callback order changes which cycle survives

Smallest observed rescue input is the isolated `rows.py rescue` branch, lines 499–522, with two ordinary instances and **no finalisers**. Here is the reduced setup with the same observations.

```python
import gc, weakref
gc.disable()
class N: pass
events, saved = [], []
a, b = N(), N()
a.me, b.me = a, b
ref = weakref.ref(a)
def keep(_):
    events.append("keep")
    saved.append(ref())
def drop(_):
    events.append("drop")
    saved.clear()
wa = weakref.ref(a, keep)
wb = weakref.ref(b, drop)
gc.collect()
del b, a
gc.collect()
first = (events[:], ref() is not None)
saved.clear()
gc.collect()
print(("rescue",), first, ref() is not None)
```

| Execution of the branch | stdout |
| --- | --- |
| CPython | `('rescue',) (['keep', 'drop'], False) False` |
| Step | `('rescue',) (['drop', 'keep'], True) False` |

The first collect drains prior candidates with both objects rooted. object.hpp 367–371, 439–443 append b then a on deletion, 4648–55 preserve that sequence and 4396–4412 take the disjoint cycles in root order. Lines 4502–4525 enqueue and call weak holders in that order. The plain reference is still usable until 4596–4605. Thus at 4675–79 only Bella has a surviving edge from saved to a. The smaller order-only witness is graph 0, N=2, distribution 0, action 0. CPython emits [w0,w1] and the step [w1,w0], all references dead in both snapshots. The same issue accounts for the non-closure function rows, where [wx,wf,d0] becomes [wf,wx,d0].

Rule. A callback can read a plain weak reference and publish its target before the resurrection check. Ordering callbacks by candidate release instead of CPython's collector order can therefore change reachability even with identical initial garbage and no cyclic finalisers, outside the finaliser-order allowance in D-04.

Release audit (audit.py on). Of 8026 differing graph rows, 8008 differ in the weak sequence and 3678 in finaliser order, overlapping. No event multiset, original target index or number of live late or fresh targets differed in either snapshot. In (tree,34,all,mixed) the sole live late reference has index 1 versus 0 because the finalisers created them in different order. Both emit wlate33 on the next collection. Four hook rows differ only in the ordering of the new ring's finalisers (D-04). Exactly the 32 function masks without a closure differ in callback order. All limit, class, other kind and completed namespace rows match, including removal of math with its original namespace still held and the exit event sequence registry, builtins. The standalone rescue probe is the only observed difference in actual survival.

**Attribution confirmed, older than this step.** With BELLA_GC_PLAIN, BELLA_GC_RELIST and BELLA_GC_FULL together the rescue output is `('rescue',) (['drop', 'keep'], True) False`. The two-node order-only row also gives [w1,w0]. The old code has the same candidate and callback order. The exact branch in rows.py was run on each leg. The shorter spelling of the setup in the block above is by reading. Compared all nine mode stdout files, their stderr, status logs and emitted main C++ using cmp. All are byte-identical between on and off, including the two E-04 refusals. No change attributable to any of the three shortcuts observed.

## 3 · Checking build

Using CXX=$PWD/val/w53/check2-cxx, W53_LIVE unset, the normal wbuild.py for the entire same source and w53/check-cases.sh for the selected cases (wcase.py C-9- followed by the other 90 names).

Checking executable contained all four diagnostic strings for class copy, saved ranges, external owner count and unpruned comparison. Zero reports. All nine stdout and stderr transcripts, status and main C++ identical by cmp to on (including rescue and both named exclusions). Removed my three program binaries after recording results.

cases.log gives 27/27 in C-9- and 90/90 additional passes, zero checker reports. Verified the 117 distinct PASS names against val/w53/selected, including extensions stripped and sorted. No retries for cases.

## 4 · Model and header

By reading, collector.py 45–77, 140–181, 184–232 and objects.py 235–250, 291–346, 1212–1248 agree with the header on the changed operations for counted model objects. Model iteration snapshots the order and checks current identity in where. The header instead reads live slots, nulled on departure. Neither admits new members. A reference-count finaliser can run while unlisting a future member. Both skip a previously finalised object and suppress nested collection. The model uses an independent signed balance dict, with the same base identity on all zero, the same rescan of re-reached items at the tail otherwise, and the same conditional survivor merge. Its list release revisits an empty alias harmlessly. The model does not simulate native generator finalisers, public debug/garbage/callback lists or unraisable handling. An exception from a raw model callback propagates (collector.py 205, objects.py 1222), unlike a Python exception reported through the runtime hook. Those limits predate the change. RefDict.permanent_root is opt-in in the model (objects.py 469, collector.py 108–111). The model graph test sets the owner explicitly.

The full trial-deletion file launched once at the start passed 3/3 (full.log). The requested -k "permanent or recheck" run passed 2/2 (focus.log). Commands for the remaining checks are in model.sh.

Seeds 124, 20261224, 1, 314159 and 987654 passed 5040 operations each (25,200 total, seeds.log). The self-test treats a collection's deaths as a multiset. The separate rows above retain sequence. Replayed all nine CPython modes with the final source, comparing both streams to the saved oracle, all identical (py.final.log). Also ran the standalone shorter rescue block under CPython, which gave the same keep/drop result. On Bella the exact isolated branch was used throughout.

`.venv/bin/python val/w53/slot.py make object-test PY=.venv/bin/python` exited 0 (object.log). Lockstep passed 3000 ordinary and 3022 cyclic operations, ASan/UBSan 1020 and 1042. Reentrancy matched CPython and native state matched the model under both sanitisers. All three added tests in test_model.py passed (model.log). They check the exact nested death sequence [0,1,3,2,4] and reuse of the remaining list [1,2,4], weak callback rescue of alternate nodes with a nested collect and no repeated finalisation, and a fresh cycle pointing back to a listed node that survives only the first check.

## 5 · Exit, by reading

No additional category appears necessary under the report's closed, non-restartable shutdown assumption.  
Make successful completion and the process exit status explicit observables of **running the collection itself**, including allocations made only by the collector.  
call.cpp 4486 can report garbage, and 4523–24 can change status to 120 on a failed flush.  
Even after the last collect, 4540–45 drops GC lists, warning state and sys entries, potentially triggering further releases.  
The measured inventory alone cannot exclude these effects. No skip implemented or tested.

## Coverage and strict comparisons

No shortcut-specific regression found. The weak callback finding above predates the step. Counts below compare complete event sequences literally, including 22 rows differing only in finaliser order allowed by D-04. Of 8063 unequal rows, 8041 have a different weak callback sequence including the rescue case. An exit transcript is one row. The conformance and model cases are separate from generated rows.

**Not reached.** CPython reimported math as a distinct module and reloaded the existing module. All Bella builds stopped before those observations with explicit E-04 refusals (exit 70, detach and reload stderr files). Removal without reimport passed. No Python entry point for mutating a class from inside visit, an absent function dictionary with a stored __wrapped__, or dropping Bella's permanent interpreter count was found. These are by reading. No allocation-failure injection or exhaustive combinations of unrelated simultaneous hook actions. The full graph matrix uses dictionary-backed nodes with slot labels, with other object layouts and kinds exercised in focused rows. No further build configurations, commits or tracked edits.

| Suite | Generated | Equal to CPython on both | Different with step | Different with switches | E-04 stops | Step vs switches different | Checker reports |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Graph families | 8320 | 294 | 8026 | 8026 | 0 | 0 | 0 |
| Finaliser, weak and GC hooks | 89 | 85 | 4 | 4 | 0 | 0 | 0 |
| Walk and cap | 92 | 60 | 32 | 32 | 0 | 0 | 0 |
| Namespaces and exit | 12 | 10 | 0 | 0 | 2 | 0 | 0 |
| Two-object rescue | 1 | 0 | 1 | 1 | 0 | 0 | 0 |
| **Total** | **8514** | **449** | **8063** | **8063** | **2** | **0** | **0** |
