# Review of f89a345 against CPython 3.15.2

First result. All four seed.py rows agree line for line at seed 0 on both evaluators and the executable. This includes a module with future annotations, a function default, a decorator, two class comprehensions, bytes and tuple keys.

All paths to evidence here are relative to val/a118. From the repository root, bash val/a118/run NAME ... runs one fresh pinned Python -P -s per file and the two run.py drivers. bash val/a118/build NAME ... runs val/wbuild.py rev with BELLA_ORACLE=off and the resulting binary. Both use seed 0 and TMPDIR under this directory. The outputs are .ref, .l1, .l2 and .cppout. Source references are to HEAD and val/cpython-src/tree/Python-3.15.2 unless marked otherwise.

## New wrong identity for a conditional containing __debug__

```python
def f():
    yield from [1 if __debug__ else 2]
g,h=f(),f()
next(g)
next(h)
print(g.gi_yieldfrom is h.gi_yieldfrom)
```

CPython prints False. The binary and both evaluators print True (small row 2, also deleg 59 with a name in the other arm). Both parent evaluators print False, though the old frontend made a list. This is a regression in identity. See min.dis. Python/codegen.c:2049-2062,5476 emits a branch and join before GET_ITER. Python/flowgraph.c:1394-1411,1716-1722 only sees loads in the current block. It changes BUILD_LIST to BUILD_TUPLE, which runs each time. Objects/genobject.c:891-913 returns the suspended stack object. In pipeline/l1/frontend.py:401-426 the special __debug__ test compiles a different expression, a tuple in eval mode. That folds to one tuple. See deleg-rev.cpp:326,4772, where K_6 is made once and passed to gen_delegate_to. A test for a constant load of that tuple alone is insufficient.

## String interning changes frozenset order

```python
for x in {'list','int','open'}:
    print(x)
```

At seed 0 CPython prints int, open, list on separate lines. Binary, eval1 and eval2 print open, list, int (small 1). Older, reproduced on both parent evaluators. Objects/codeobject.c:201-249 walks the frozenset into a tuple, interns eligible strings, and **if any pointer changed** creates a fresh frozenset from that walk. The second insertion order matters. frontend.py:416-421,431-490,3065-3066 and runtime/src/set.cpp:33-45,100-134 use the winning source sequence without this step. This also happens with only one display.

The emit script uses pipeline.build.to_cpp on seed.py under build seeds 0 and 1. cpp0 and cpp1 are byte-identical (641 lines, SHA256 9574517b06b4a61efe41c7eb2c381a5d3c887980c551ab5d74c5b02016b6e649). No build-seed dependence found there. The one binary reads the run seed (runtime/src/core.cpp:761-789,980-992). At run seed 0 all four groups match. At 1, three match. For seed.py row 2 CPython prints pi epsilon beta zeta eta delta gamma alpha and Bella prints alpha pi epsilon beta zeta eta delta gamma, one word per line. The first is also the order after reinsertion from the second. With random, refrandom and binrandom differ. These processes draw independent secrets so that comparison by itself is not a failure.

## Two ordinary mutable sets do not share the folded input

```python
print(list({4,12,20}),list({20,12,4}))
```

CPython prints [20, 4, 12] [20, 4, 12]. Both evaluators print [20, 4, 12] [4, 20, 12] (min.py). The binary and both evaluators do the same across two functions (sets 90, one list per line). Older on both parent evaluators. frontend.py:447-450 skips groups without a marked frozen use, then :3067-3071 folds each independently. CPython Python/flowgraph.c:1694-1764,1350-1357 and Python/compile.c:1386-1400 merge the frozensets even for SET_UPDATE. The mutable results should be separate sets with the same order.

## What the probes measure

frontend.py:401-490,520-540,582-588 and l1/constants.py:8-19 collect bare set displays used by a synchronous for, yield from, final membership comparator or inner synchronous comprehension. They also collect constant prefixes of length at least three in ordinary displays of 3 through 30 elements. The group key is the recursive typed key of frozenset(items), after Python equality has already selected the first representative. It distinguishes signed zeros, types, tuple elements and NaN identity. A group with a frozen use and multiple distinct insertion sequences gets numbered in visitor order. The code chooses a pair a,a+8 starting at 256, increasing a by 16 to avoid a known group key. For each of ceil(log2(group size)) bits it temporarily substitutes alternating copies of the pair, high first for a set bit, keeping lengths, stars and suffixes. It compiles the entire modified module with future flags, searches co_consts recursively through code objects, and sets that bit if a matching marker is seen with a+8 first. It restores the AST and uses the decoded winner's original sequence. Mutable prefixes are deduplicated preserving insertion order, then padded with the last item to the original length.

This measures which occurrence supplied the compiler cache entry. It does not read the final order of the real table. It assumes compilation order, folding, liveness and merge eligibility survive substitution, a two-key marker is unique and discoverable, and colliding nonnegative integers retain the first insertion at the first occupied slot. A one-element occurrence cannot encode the pair, but all real members of such a group collapse to one representative. Absence of the marker contributes zero. The result also assumes replay under the run hash seed suffices, which the string case disproves. The generated frozenset is a call with a pooled tuple argument, not a pooled frozenset. The public delegated set object is a set_iterator, so identity of two such iterators does not establish identity of their tables. Tuple delegation does expose identity directly (deleg 63 includes a nested function and a module tuple).

sets 1-60 exercise every ordered triple from 0,8,16,24,32. Equal triples in this file share a compiler cache. Rows 61-89 include duplicate numeric types and signed zeros in both directions, complex, very large integers, nested tuples, bytes, None, Ellipsis, two folded infinity differences and two run-time NaNs, 30/31/40 items, varied enclosing code and same, sibling, nested, module and class scopes. A str subclass requires a call. A Python source tuple containing frozenset(...) likewise makes a call, not a tuple constant. Both were exercised dynamically. NaNs are unequal and their hashes can depend on addresses. Two indistinguishable nan prints do not prove an order. Python/codegen.c:3432-3490,4544-4586,5018-5051 and Python/flowgraph.c:1593-1766 explain why a long constant run folds only with the empty build, a star interrupts it, and outer and inner clauses differ.

## Two evaluator limitations

* In star.py, `print(1 in {*(1,),2,3})` prints True in CPython and eval1. Eval2 generates invalid Python `folded_set((,))` before execution. Also fails with parent eval2. frontend.py:328-337 treats the first star's own SET_UPDATE as a folded prefix, l2/lower.py:753-768 passes an empty prefix and l2/eval2.py:531 adds a comma. Compare Python/codegen.c:3432-3490. This stopped the whole deleg and member files in eval2. part.py removes rows with leading set stars for separate runs.
* For `def f(): yield from [1,2]`, after `g=f(); next(g)`, `print(type(object.__getattribute__(g,'gi_yieldfrom')).__name__)` prints tuple in CPython, eval2 and binary, generator in eval1 (small 3). Older, same helper in parent eval1. eval1.py:138-149,1194-1216,1609,1655-1669 special-cases direct access and getattr. Calling the descriptor through object bypasses it. Compare Objects/genobject.c:891-913.

## Emitted C++ check

The report records 24 units at first and 25 on final replay including C-7-69. I copied pipeline to old/pipeline, replaced l1/frontend.py and l1/eval1.py from git show HEAD~1:path, copied bella.toml, runtime/include and runtime/prelude for package-relative reads. No stash or worktree. See emit and emitlog for resolved imports. Python -P with the appropriate PYTHONPATH invoked to_cpp with the identical path, source and namespace twice. Read the .diff files. normalize.py also undoes just the shift of K numbers and removes the added declaration for the two long diffs. The remaining .normalized files show the entire substantive change.

| Case and source line | Old to new, with no other independent change found |
|---|---|
| C-3-37:114 | build_set of K_51 becomes frozenset of new singleton tuple K_52. Later constants shift one. |
| C-3-39:52 | Only t67 changes, build_list to build_tuple of t66. |
| C-3-41:373 | Delegates straight to existing K_29 in place of building [1,2]. One fewer generator slot, corresponding moves, clears and numbering change. |
| C-3-70:29 | Only t37 changes, build_list to build_tuple of the value of again. |
| C-6-10:81 | build_set of K_6 becomes frozenset of new tuple K_30. Later constants shift one. |
| C-7-69:134-135 | Direct move into st replaces a one-tuple and inner loop. Same stat calls, comparisons, mask, result tuple and append, fewer temporaries. |

## Runtime, successful and failed operations

I read git show HEAD -- runtime refmodel (saved as diff). I count **40 changed runtime functions** plus four model functions. This counts concat once for both branches and bind and resume once each including cleanup. There are 41 runtime sites if the two concats are counted separately. Several are repairs to an already owned range, rather than delayed increfs. Paths below omit runtime/src or runtime/include/bella. Counts in parentheses are functions. “No” in the middle column means no Python call, finaliser, or independently observable exception between the old and new points on success. A capacity allocation can itself fail. The last column discusses that failure locally. No claim that every bad_alloc is translated at every call site. runtime.hpp:571-582 wraps selected entries. call.cpp:5246 also has an outer catch, too late for a Python handler.

| Site | Observable crossing on success | Failure and ownership |
|---|---|---|
| bytes.cpp:2509, format.cpp:840, types.cpp:2921,3285 (4) | No. Positional spans read the same live slots, before keyword or field work. | tuple_copy makes storage while args still own the values. Exception, group and Unicode fields get a complete tuple only. |
| core.cpp:701-717 tuple_new, tuple_steal (2) | No. Same empty singleton and item order. | Copy allocates before counting. Header failure drops transferred counts from first to last. Moving the default-allocator vector cannot grow. |
| core.cpp:721-726 list_new (1) | No. The initializer list stays live. | Temporary vector borrows until list allocation and move succeed. |
| call.cpp:389-395,490-499 bind (1) | No. reserve precedes take, with no keyword matching in between. | reserve failure still has all surplus bits. drop_from closes outstanding handovers in argument order, then parameter guards unwind. Header failure consumes the prefix via tuple_steal. The PyError path still clears slots in reverse. No proof for arbitrary additional failures while reporting an error. |
| call.cpp:1073-78 insert (1) | No. Index conversion already ran. Local Obj copies the argument before possible relocation. | Vector insert has the strong guarantee for Obj. Caller still owns item. |
| call.cpp:3159-64,4651-61 starred calls and flags, posix.cpp:105-110 stat (3) | No. Iteration and field production have finished. | Reserve before release or count. The Ref vector, field array or old flags still owns values on failure. |
| core.cpp:1480-82 Handling, generator.cpp:495-500 handler push (2) | No. Exception remains in Ref or errors[k]. | Failed append changes neither count nor handler depth. |
| generator.cpp:56-94 restore_handled and resume (2) | No Python work between resume returning and the save. Only the return-state test moved. | One range insert before source clear. Failed restore leaves saved exceptions in frame. Failed save unwinds counted stack entries and clears the frame. It loses the suspension, so this is cleanup, not transactional retry. CPython has no matching vector allocation. |
| imports.cpp:648-668 freevar names, staged.cpp:255-267 decoded tuple (2) | No. Same order of making strings or decoding nested inputs. | Reserve first, release the existing prefix backwards on producer failure. Finished vector follows tuple_steal. |
| ops.cpp:350-371 list/tuple concat, 2129-2151 list/tuple slice (3) | No. Operands live, slice callbacks have finished. | Exact reserve before both loops, no throwing Obj push left. Tuple header as above. |
| ops.cpp:2210-2242 contiguous slice assignment (1) | No. Self copied first. Other input held by seq. Iteration and bound conversion precede erase. Old values released backwards only after replacement and counts. | Garbage copy may fail before mutation. Failed insert leaves the shortened vector and old capacity. It fits the saved range, restored without growth. |
| ops.cpp:2782-88 unpack,3100-08 extend,3109-11 list_to_tuple (3) | No. Iterator runs outside the push/release interval. | Reserve before transferring middle. Targets and remaining Refs own items. Extend can leave a successfully appended prefix as in CPython. Failed item still in v. Tuple copy as above. |
| types.cpp:1493-98 tuple subtype,3935-42 structseq (2) | No. Source tuple or list held until after counting. | Copy vector into empty guarded instance before counting. Later field failure releases the instance. Its own constructor has a separate hole below. |
| object.hpp:684-695 NameMap::set,1673-89 ClassObject::set_attr (2) | No. Interned pointer map has no Python hash or equality. New count precedes dict_store and any release of the old value. | Failed entry growth erases index. View failure restores old slot or removes new one and gives back the new count. pop leaves a skipped tombstone. Version invalidation need not be undone. |
| object.hpp:1005-1034 rebuild,1059-1082 insert_new,1120-27 setdefault (3) | No. Hash and probe including equality precede both count positions. Shared key lookup and cells_entered use exact strings and Layout::find at 1273, with no Python hook. Default is held by caller (call.cpp:1344). | Compact into borrowed storage, allocate indices before publishing, append before key count and index, default counted on return. Logical items retained on failure. Version, general flag, split membership or shared key budget can already change at 1006,1050,1062. No guarantee of identical internal layout. |
| object.hpp:1975-81 make_class (1) | No. intern and NameMap growth only. | Current spec value safe. Previously stored values, bases, MRO and descriptor graph still at risk. |
| object.hpp:3592-3614 weak_link (1) | No. Maps use object pointers and insert scans kind tags. Caller retains callback. | Failed registration removes holder record and any empty target bucket, deletes record. Existing target list preserved, callback count and flags untouched. |
| set.cpp:33-44 resize,302-312 clear_set, object.hpp:4232-43 clear_object set arm (3) | No. Replacement table allocated before swap. Clean insertion uses saved hashes. Clear still releases in table order. | No detached vector on allocation failure. **A failed post-add resize keeps the new key**, already published at set.cpp:119-133, also Objects/setobject.c:313-326,484-534. Clear leaves table intact, though GC subtype attributes may already be cleared. CPython has an embedded small table. |
| sort.cpp:49-55 slice_memmove,532-542 merge_at,640-708 list_sort_m (3) | No. Overlap-safe raw moves have no calls. Same key and comparison order. | Key reserve now inside recovery. Reverse key-prefix release on failure. Scratch growth at 338-351 precedes moves in each merge. Comparison exceptions recorded at 142-154. Restore saved storage before dropping changes. Prior completed merges can leave a partial permutation. |

C cross-checks in Objects/listobject.c:503-527,717-742,791-831,971-1057,1301-1362,1709-1722,2309-2345,2965-3024,3165-3229, tupleobject.c:477-516,563-631,901-945, dictobject.c:1868-1901,2001-2069,4772-4854, typeobject.c:6743-6770, weakrefobject.c:379-459, genobject.c:260-333 and Python/ceval.c:1738-1804,1969-1985, frame.c:93-103. In particular _PyTuple_FromArraySteal releases **forward** on allocation failure even though destruction of a finished tuple goes backwards.

### Model key can die during insertion

refmodel/objects.py:539-566 store and put protect the new value and undo that count if assignment raises. In put, moving the new key count past self[key] = value crosses a second host hash and possibly equality. hashmodel.py gives the only model count to owner['k'], then runs d.put(owner['k'],5). Key is a RefDict subclass whose __hash__ increments a call counter, deletes owner['k'] on call two and returns 2. HEAD prints ModelError then False 1 for k.alive and len(d). The parent model prints True 1. I ran both with -P and PYTHONPATH pointing at the source or old (copied refmodel with objects.py from HEAD~1). The failed incref at 390-395 leaves a dead key in the table. This is a new **model-only** counterexample for borrowed input. With a caller-held count the key stays live. No claim a compiled dict insertion has this bug. CPython Objects/dictobject.c:2001-2069 takes owned inputs, and Bella's C++ count does not cross the lookup.

RefClass.set_attr:959-978 moves counts past host dict writes. Exact str names and ordinary dictionaries have no callbacks. A custom mapping or str subclass would invalidate that assumption. The view write is protected, but a failure in bump or the preceding view get would be outside the catch. weak_ref:1471-1481 links before taking the result count, safe for the model's list. A failed insert frees tracking. RefWeak:1417-1456 treats a callback as a host callable, without its own model count.

model.py and model.out cover failed first store and view store for absent and existing names (both values' counts and disposal of the rejected one), basic and callback registration on empty lists and callback registration beside a live basic ref. **7/7 passed**. These inject failures directly into the model, separately from hashmodel.py.

second session

## Where the finalisers run

I checked gen.py against the generated sources and outputs. The delegation, set, seed and small probes chiefly check values, types, sharing or order. member.py has the membership contexts but no destructors. part.py filters out leading set stars for the evaluator. comp.py prints values and sizes. The file that already tests destruction is **life.py**. I reused those four traces. Here and below a row runs from its printed number up to the next number or EOF, including any late prints.

| Rows | What is live at the prints in CPython |
|---|---|
| life 1–49, seven blocks of seven | Each starts with six for loops, respectively fall through, break, continue, raise to a handler, return, suspend then close. The seventh closes a yield from. The sources are a singleton list, three-item list, dynamic set, two positions of a star, 31 and 30 items. The loop probes include weakref checks before construction, at each body, else or handler, finally, after and outside, as applicable. |
| life 8–14 in particular | All three items survive each body. On exhaustion or continue, 2 then 1 go before else, 3 after the function's last print. On break, raise, return or close, 3 then 2 go before finally (before the handler on raise), 1 on leaving the function. At suspension all three are alive. Closing delegation drops 3, 2, 1 before closed. |
| life 50–109 | List, set, dict and generator comprehensions with one through three filtered clauses and a setter which retains nothing. Direct assignment of an inner singleton list or tuple drops the argument between set and if. For an outer singleton, a star or a set the iterator keeps it through the body. With two list items both survive the last body, then 2 goes before 1. |
| life 110–141 | Standalone membership with both polarities, logging hash and equality, failed hashing, failed comparison and unhashable probes/elements. Includes starred and constant controls. |
| timing 1–8 | Exhaust and close each of a pair, a dynamic set, a starred list and a singleton. Delete the consuming target inside the loop. Exhaustion drops all before resumed, then else and after. On close the suspension print still precedes the drops. |
| timing 9–24 | Four rows per comprehension kind. Named targets, filters and made items at every depth, including the second of three and dependent single and double inner displays. The result contains only numbers. |
| timing 25–88 | List then set, in then not in, hit then miss for each of standalone, first, middle, last, while, conditional expression, assert and guard. A following comparator prints the intervening display type if reached. A consumed RHS goes before the branch or result print. A shared comparator survives through the following test when taken, then goes before the result print. Lists release backwards, these sets in table order. |

make_when.py generates timing.py. The preliminary when.py printed an object itself on a hash collision. I excluded this draft from all counts and used the operand type in timing.py so the four outputs can be compared literally. No address filtering. For the async control see async.dis, async.ref and async.cpp:89. CPython builds an empty **list**, extends with the tuple constant and executes GET_AITER, raising TypeError. Both evaluator drivers refuse running the coroutine and the emitted body throws NotImplemented. No async binary result claimed.

### Eval1 keeps items in loop variables, helper scopes and chained comparisons

These are older. I ran hold.py on both revisions as well as reading the old evaluator. In the small examples T saves its argument as n and its destructor prints "drop" and n. A slash separates lines. Both eval2 runs agree with the reference on these reductions.

| Small program (hold.py) | CPython | Eval1, both revisions |
|---|---|---|
| 1. `for x in [T(1)]: del x` with `else: print('else')` | drop 1 / else | else / drop 1 |
| 2. `print([0 for x in [T(2)] for y in [T(3)]])` | drop 3 / drop 2 / [0] | drop 2 / drop 3 / [0] |
| 3. In f, `try` around `for x in [T(4),T(5)]: return`, finally print "finally", call f | drop 5 / finally / drop 4 | finally / drop 5 / drop 4 |
| 4. `print(0 in [T(6)] in ())` then print "after" | drop 6 / False / after | False / after / drop 6 |

* eval1.py:885–905 leaves v bound through else even after deleting x. This also accounts for timing 7, where a consumer deletes the yielded target, and eval1 prints resumed / else / drop 1 where CPython prints drop 1 / resumed / else. A discarded yield can also stay in the producer's local value across suspension (1159–66, drop.py 3, closing / drop 4 instead of drop 4 / closing on both revisions). In life 98 the setter retains nothing, but v keeps the last item when the iterator releases the tuple, reversing the two deaths. See Python/codegen.c:2149–81, Python/bytecodes.c:394–410,1851–89 and Objects/tupleobject.c:255–282.
* frontend.py:2368–2455 and eval1.py:1272–1310 use a helper scope whose bindings are in dictionaries. CPython restores the saved names in reverse for these inlined cases (Python/codegen.c:4545–86,4913–56) and clears generator locals from the top (Python/frame.c:93–103). A direct singleton assignment removes the iterator, but the order of release of retained targets still matters.
* eval1.py:869–70,941–74 keeps a pending return with a traceback through finally. Exceptions can retain host frames and the iterator too. In evalmini.py 1, replacing return by raising OSError on the first of two items and catching it inside f gives drop 2 / caught / drop 1 / out. Both eval1 runs get to caught / out before either death. CPython pops the iterator on return and unwinds the stack to the handler level on error (Python/codegen.c:551–58 and Python/bytecodes.c:6485–6512).
* frontend.py:2008–27 creates a synthetic named expression. eval1.py:783,1558–63,1592–97 stores it in temps with no removal at chain exit. CPython copies the middle operand and pops it on short circuit or consumes it at the next test (Python/codegen.c:3664–3700 and Python/bytecodes.c:3335–61). The extra drops in timing 88 are from previous rows. Counts below include late lines wherever they actually printed.

### Eval1 retains arguments across failed operations

Older, including drop.py 2 and evalmini.py 3 on both parent evaluators. With T as above and a constant hash, `try: [] in {T(3)}` with a TypeError handler printing caught gives drop 3 / caught on CPython and eval2, caught / drop 3 in eval1. With equality raising ValueError, `0 in [T(4)]` and the matching handler give caught / drop 4 in CPython before the next row. Eval1 reaches the next row with T still live. The evaluator's display construction, comparison, method call and handler keep host frames and arguments on errors (eval1.py:952–57,1368–1405,1558–59,1598–1609). See Python/bytecodes.c:3335–61,6485–6512. life 115–133 also check the weakrefs. Collection can put the missing prints in unrelated later rows. The mismatch counts are for the saved processes.

## Exact rules for the first three results

1. **Conditional identity.** At the list optimization pass require consecutive constant loads (ignoring NOPs) in the same basic block before BUILD_LIST and the qualifying next opcode. Here the conditional introduces a join, so emit BUILD_TUPLE, allocating the nonempty tuple on each execution even if later optimization discards the dead arm. A separate compilation of a tuple expression answers a different question (Python/codegen.c:2049–65,5475–78 and Python/flowgraph.c:1394–1411,1707–22,1742–64).
2. **Strings.** Construct the winning table with the run's hashes, then reproduce interning in the pinned interpreter's context, including names before constants, constants in reverse order, and locals-plus names afterwards. For each frozen constant save its table walk, intern eligible exact strings (all characters ASCII alphanumeric or underscore on this build), and rebuild from that walk only if the temporary tuple reports a replacement. Interning a string in place leaves the order alone, and recursion into a tuple member passes a null change flag (Objects/codeobject.c:117–137,181–249,689–705 and Objects/setobject.c:1222–55,1359–74).
3. **Mutable sets.** Include every folded SET_UPDATE input in the compilation-wide constant cache even if no occurrence is iterated directly, using the recursive constant key of the actual frozenset after equal items collapse and keeping the first entry in compiler order (Python/flowgraph.c:1350–57,1694–1764, Python/compile.c:343–69,1384–1400, Objects/codeobject.c:2934–3051). At each execution update a fresh mutable set from that input using the set merge rules, including the same-size clean table copy where applicable (Objects/setobject.c:829–898).

### Module context changes a walk at the same seed

alone.py is the entire program below. named.py has only the extra first line `qaaz21=1`. Both ran as source files in fresh pinned processes.

```python
for x in {'qaaz21','qaaz22','qaaz23'}:
    print(x)
```

| Prefix before that loop | CPython at 0, one word per line | Eval1 and eval2 at 0 |
|---|---|---|
| none | qaaz21 qaaz23 qaaz22 | qaaz21 qaaz23 qaaz22 |
| `qaaz21=1` | qaaz21 qaaz22 qaaz23 | qaaz21 qaaz23 qaaz22 |
| `a={'qaaz21','qaaz23','qaaz22'}` (earlier.py) | qaaz21 qaaz22 qaaz23 | qaaz21 qaaz22 qaaz23 |
| `'qaaz21'` (docstring.py) | qaaz21 qaaz23 qaaz22 | qaaz21 qaaz23 qaaz22 |
| `a={'qaaz21','another','pair'}` (cached.py) | qaaz21 qaaz23 qaaz22 | qaaz21 qaaz23 qaaz22 |

A matching identifier suffices. The equal earlier display can supply a different winning order independently of interning. Neither the docstring nor a different display with one common member changed this example. This is no general claim for all docstrings. Both parent evaluators printed qaaz21 qaaz23 qaaz22 for all five. The name case is older, the equal earlier input is an improvement. The relevant Bella sites are frontend.py:416–490,3065–71 and set.cpp:33–45,100–134 as above.

## Growth sites outside the implementer's table

I counted **40 runtime functions changed** as in the first table (41 if the two concatenations count separately). This is a count of functions touched for ownership and recovery, including supporting repairs. It would overstate the number of literal incref/push pairs. I searched runtime/src and runtime/include again, including helpers, constructors, map writes, raw vectors, strings and ownership transfers. sweep.py writes inventory (39 files, 873 lines selected for ownership and 2,095 for storage, overlapping and including declarations). I also followed callers of instance_made, dict_put, take_all and dict_take_all. A match on a nearby line is insufficient. Ref's destructor counts down on unwind, whereas discarding an Obj has no such effect (object.hpp:500–520).

**13 additional functions with a direct count or release before a possible failed growth**, counting the two Module branches as one constructor, plus **five** that move already-owned values that can be stranded. One further helper has the pattern but I found no caller. These are source findings on allocation failure, older by reading the parent diff. They are separate from class construction, split attribute teardown in release_attributes, pending weak callbacks and collector moves already reported by the implementer. No memory pressure test or injected runtime failure here. A potential loss is conditional on the allocation actually failing with a mortal value. There is no measured output difference claimed for these paths.

| Additional site, HEAD lines | Count | What can fail while a count is held |
|---|---:|---|
| object.hpp:2106–09,2140–52 Instance | 1 | instance_made takes the heap type and may reduce its shared-key budget. Above 65,535 cells even the empty mixed vector needs a separate new. A throw frees the object block without returning the type count. Ordinary smaller instances need no such allocation. |
| object.hpp:2238–40,2259–61,2281–83,2306–08,2327–29,2361–63,2384–86,2401–03,2422–24 | 9 | Dict, int, float, tuple, list, set, bytes/bytearray, str and complex subclasses. Same type count before fields.assign on an empty vector, which can allocate for nonzero fields. A failed constructor never reaches the owning Ref. In particular types.cpp:1494–97 protects the later tuple copy only. |
| object.hpp:2442–49 Extensible | 1 | Same when storing attributes, including iterator, I/O and datetime subclasses. Immortal types have no real count at 242–46. CPython allocates the block including inline values before initializing the object (Objects/typeobject.c:2561–2607). |
| core.cpp:242–52 Module | 1 | The new dict is counted before live_modules()[serial] or all_modules().push_back. A failed registration unrolls the name Ref, but dict is a raw pointer. Compare Objects/moduleobject.c:247–60, which releases the module on initialization failure. |
| datetime.cpp:808,2743–56 put_value | 1 | v.release() before ClassAttrs::set and NameMap growth. Erasing a failed index cannot return this value. Modules/_datetimemodule.c:7543–55 drops the temporary on either outcome. |
| types.cpp:130–34 value | excluded | incref before attrs.set has the same risk for a mortal argument. No invocation found in this translation unit, internal linkage. |
| object.hpp:3293–3313 expose_dict | 1 transfer | A live object's field is exchanged out or overflow entry popped before dict_put. Both initial indices and later entries can grow (1097–1103,1059–81). The raw replacement dict is still unpublished, with no guard for the prefix or current Obj. The old object can lose values. CPython builds a header over existing values and retains them on failure (Objects/dictobject.c:907–18,7298–7332). |
| object.hpp:1206–29,3897 release_entries | 1 transfer | dict_take_all copies before clearing, but now the detached pairs own counts. For a split dict either order.push_back can throw, including one with exchange in its argument. Also reachable via an ordinary d.clear() on an exposed split dict. This is separate code from the ranked vector at 3535. CPython clears the embedded values or walks old values directly (Objects/dictobject.c:3081–3124). |
| datetime.cpp:2540–51 order_like_cpython | 1 transfer | attrs.take_all empties the map. Recreating index nodes can fail even with retained vector capacity. Remaining mortal values have no owner that decrefs. |
| call.cpp:2646–62 order_as_cpython | 1 transfer | After dict_take_all, dict_set may allocate during rebuild. The current and later raw key/value pairs have yet to be released. |
| call.cpp:5169–91 sys stream ordering | 1 transfer | Same detached storage during reinsertion, but the entire saved range is released only at the end. An early throw skips that loop, including for entries already copied back. |

The five transfers are analogous to the displaced set and sort buffers in the patch. The three ordering passes are runtime initialization work. No assumption that a Python handler can resume those passes. The two module ordering paths can allocate again even after clear retains capacity, since rebuild constructs a separate live vector and moves it in (object.hpp:1005–20).

| Additional matches checked and excluded from losses | Reason |
|---|---|
| call.cpp:317–25,2566,3807–32,4394–96,5058 and imports.cpp:405,964,2357–58 | Closure cells, saved states, exception queue, saved attrs, finders, paths, argument copies and lazy children use Ref values. A failing insertion destroys its temporary. Already committed entries in persistent tables can remain. |
| ops.cpp:2723–30,2840–45, types.cpp:2011–14,3477–84 | Owned snapshots and maps of Ref. Reraised raw pointers borrow from the snapshot. |
| repr.cpp:56–57,109–111, json.cpp:657–68,686–96, format.cpp:1110–17,1516–25, io.cpp:2976–81, datetime.cpp:752–54 | A string, code point buffer or byte buffer can grow with a count held. The local Ref or owning context still releases it. I found no surrender of a mortal count to a string append. |
| types.cpp:2262–68,2812–35, generator.cpp:358–64, iterating.cpp:340–55 | Bases tuple already installed, reappend after erasure into retained space. Class view constructed under Ref or already attached. Generator storage precedes the function Ref. Enumerate object guarded before its result tuple allocation. |
| object.hpp:712–16,1174–86,3052–63,3107–19, imports.cpp:827–34, ops.cpp:2426–35 | take_all itself copies while the source owns. Promoted order grows before the count. The overflow dict belongs to obj even if the following insertion fails. Tuple replacement and iterator pair reuse write existing slots. This does not guarantee rollback of order metadata. |

## Ordinary operations and reductions

growth.py already existed with its Python traces. It loops over sizes 1–20 for each operation. I used that source unchanged. combine.py makes more.py from bundlecase.py (rows 1–13), hold.py (14–17), and twelve larger cases (18–29). These exercise a live class dictionary view across replacement, growth and deletion, callbacks removed in descending strides of three before target death, and starred generator arguments to format, each at 30, 31, 40 and 64 items. They print the item numbers at destruction. The class uses a class body with locals() and then writes both old and new names, so this also exercises set_attr after creating the view.

### Eval1 releases sorted inputs and generator state late

Older on the two parent evaluator runs. In evalmini.py 4 (more 12), let key raise OSError on its first argument. In a function, make a = [T(5)], catch OSError from a.sort(key=key) printing caught, del a, then print out in the caller. CPython and eval2 print caught / drop 5 / out. Eval1 prints caught / out, with drop 5 later. In growth 181, sorted on a one-item list gives key 0 / caught 1 0 / drop 0 / done / out. Eval1 omits drop 0 there. See the host call and traceback lifetime above, eval1.py:952–57,1598–1609. CPython releases the computed key prefix backwards and restores the list on key error (Objects/listobject.c:3013–21,3206–22). Bella's compiled path is sort.cpp:640–708.

In evalmini.py 5 (more 13), a generator raises OSError(T(6)), catches OSError and yields 1. Advance once and close, then print out. CPython and eval2 print drop 6 / out, eval1 out / drop 6 in evalmini. Compare eval1.py:1099–1127,1160–66 with Objects/genobject.c:167–75,490–521, Python/frame.c:93–103 and generator.cpp:56–94,375ff. growth 221 also shows the temporary yielded item retained to close. Eval1's extra lines in growth 244 and 268 are delayed deaths, including the exception argument numbered -1, with the format and class operations themselves producing the expected lines. In more 18 and 29 late "drop" prints are distinguishable from the larger cases' own "lost" prints.

### New set order regression from a conditional in an earlier loop

```python
for x in {0 if __debug__ else 1,8,16}:
    print(x)
for x in {16,8,0}:
    print(x)
```

more 1. CPython and the two parent evaluators print 0 / 8 / 16 / 16 / 8 / 0. Both current evaluators print 0 / 8 / 16 / 0 / 8 / 16. In bundlecase.dis the first loop has BUILD_SET 3 and the second loads its own frozenset. The same basic-block rule as for lists applies (Python/codegen.c:2049–65 and Python/flowgraph.c:1394–1411,1716–23). A nonconstant set remains a set and cannot supply a cache entry. frontend.py:401–23,436–49,461–81 accepts it via the separate tuple probe, then replaces the conditional itself with an integer marker. That removes the join. The first occurrence can now win. Compare more.old.cpp:244–76 (separate inputs) with more.new.cpp:192,249,268 (both use K_2). lower_second uses the same pinned interpreter and package selection as emit, with the old and current frontend runs logged in more.lower and lowering.log. The diff for growth.py is empty.

### Additional loop boundaries

I used the queued when.py build for a separate, address-free set of 42 rows (edges.py). The excluded preliminary source is tmp/when.draft. The final when.py runs all six for paths and closing delegation in each group of seven. Rows 1–7 are empty controls, 8–14 use two items, 15–35 put a star last, first and between items, 36–42 use a 40-item display with fresh objects at both ends. For the empty case next with a default reaches the end before close. For a pair, the first is dropped before else on exhaustion, the second before the handler or finally on an early exit. Eval1 has the same exception and return issue as in life. Extra drops in 23 and 42 are from earlier rows. Both eval2 revisions match all 42.

### Binary check of the string pair

Both binaries printed qaaz21 / qaaz23 / qaaz22, so alone matches and named fails just as in both evaluators. Compare alone-rev.cpp:23–26,41 and named-rev.cpp:23–28,45. Both make the same three-element tuple in source order and pass it to frozenset once. The additional name is interned but does not cause a second insertion pass.

The earlier.py binary matched CPython, qaaz21 / qaaz22 / qaaz23 (earlier-rev.cpp:25–28,46). The more.py binary confirmed the new order regression in row 1 and the earlier findings in 3 and 4, with precisely the current evaluator outputs above. It matched CPython on 2 and 5–29, including every reduced lifetime example and all twelve larger runtime checks. Across the four files life, timing, when and growth the whole binary output and the whole eval2 output are byte-identical to their respective references, including all 6,790 lines of growth.

## What agreed

Seed 0. results.py compares exact bytes between numbered markers, checks the row sequence and verifies the whole file when all rows agree. See summary.txt. The CPython column counts reference rows. The other columns give matches over rows run. This counts repeated reductions as rows, not independent bugs. Eight additional files built via the supplied helper, with exit 0 and empty binary stderr in each case.

| File and group | CPython | Eval1 | Eval2 | Binary |
|---|---:|---:|---:|---:|
| seed | 4 | 4/4 | 4/4 | 4/4 |
| deleg | 63 | 62/63 | 60/61 | 62/63 |
| sets | 90 | 89/90 | 89/90 | 89/90 |
| small | 6 | 3/6 | 4/6 | 4/6 |
| member | 98 | 98/98 | 94/94 | 98/98 |
| comp | 132 | 132/132 | 132/132 | 132/132 |
| life, for exits | 42 | 26/42 | 42/42 | 42/42 |
| life, delegation | 7 | 6/7 | 7/7 | 7/7 |
| life, comprehensions | 60 | 48/60 | 60/60 | 60/60 |
| life, membership | 32 | 13/32 | 32/32 | 32/32 |
| timing, delegation | 8 | 4/8 | 8/8 | 8/8 |
| timing, dependent clauses and controls | 16 | 5/16 | 16/16 | 16/16 |
| timing, membership in context | 64 | 47/64 | 64/64 | 64/64 |
| when, for exits | 36 | 25/36 | 36/36 | 36/36 |
| when, delegation | 6 | 5/6 | 6/6 | 6/6 |
| growth, breakdown below | 340 | 278/340 | 340/340 | 340/340 |
| more 1–5, folding | 5 | 2/5 | 2/5 | 2/5 |
| more 6–17, reduced lifetime cases | 12 | 1/12 | 12/12 | 12/12 |
| more 18–21, live class view | 4 | 3/4 | 4/4 | 4/4 |
| more 22–25, weak callbacks | 4 | 4/4 | 4/4 | 4/4 |
| more 26–29, format | 4 | 3/4 | 4/4 | 4/4 |
| **Numbered total** | **1,033** | **858/1,033** | **1,020/1,027** | **1,026/1,033** |

All seven binary differences were also seen on eval2. They are deleg 59, sets 90, small 1–2 and more 1, 3, 4. In addition, the **unnumbered** string programs have five reference outputs, 4/5 matches on each evaluator and 2/3 on the binary (alone and earlier agree, named differs). The separate model, seed changes, diagnostic reductions and old runs are excluded from the numbered total.

| growth rows | CPython | Eval1 | Eval2 | Binary |
|---|---:|---:|---:|---:|
| 1–20 append and insert | 20 | 20 | 20 | 20 |
| 21–40 extend, including self | 20 | 20 | 20 | 20 |
| 41–60 growing slice assignment | 20 | 20 | 20 | 20 |
| 61–80 self slice assignment | 20 | 20 | 20 | 20 |
| 81–100 tuple concat, repeat and slice | 20 | 20 | 20 | 20 |
| 101–120 dict updates and setdefault | 20 | 20 | 20 | 20 |
| 121–140 set update and clear | 20 | 20 | 20 | 20 |
| 141–160 str.join of generator | 20 | 20 | 20 | 20 |
| 161–180 bytes.join of generator | 20 | 20 | 20 | 20 |
| 181–200 sorted, key raises | 20 | 0 | 20 | 20 |
| 201–220 list.sort, key raises | 20 | 0 | 20 | 20 |
| 221–240 generator frame and handler | 20 | 0 | 20 | 20 |
| 241–260 format | 20 | 19 | 20 | 20 |
| 261–280 class body | 20 | 19 | 20 | 20 |
| 281–300 weakrefs and callbacks | 20 | 20 | 20 | 20 |
| 301–320 list concat and extended slice | 20 | 20 | 20 | 20 |
| 321–340 starred unpack | 20 | 20 | 20 | 20 |

## What I did not reach

* Eval2 rejects the complete deleg and member files before execution. Its figures use the filtered .part runs, with byte-identical corresponding CPython rows. The isolated failures are deleg 21, 37 and member 41, 42, 73, 74 (see .omit files). No credit for the missing six. Async execution was unavailable as described above.
* No binary for the extra docstring and unequal overlapping-display controls. I used the eight builds for member, timing, when, growth, more, alone, named and earlier. The two remaining controls have CPython, current and parent evaluator results and both lowerings. The small lifetime reductions were included in more for compilation.
* I did not run a parent C++ build. Age assessments use the copied parent frontend and evaluators or source inspection. No runtime allocation failures were induced in this session. The additional site counts describe the source paths found, with no claim of exhaustive coverage of indirect allocation or of recovery after a second failure.
* The tests sample combinations of lengths, values and locations. They do not exhaust their Cartesian product, every possible intern state or all hash seeds. They cannot establish hidden table identity from an iterator or identify the order of two identically printed NaNs.
