# Boxed ownership and direct calls at 1f5a69f1

Worker 67 (A131), CPython 3.15.2. A design with measured ceilings by a codex session; no source changed. Its patches, tables and scripts (`val/w67/`) stay with the session; the measurements are the session's and were not repeated by another.

**Start by changing the lexical destruction of boxed temporaries in selected library functions.** Keep every owner and every release. This one edit saves 1,071,270 Callgrind instructions (1.47%) per 96-pattern round in the ten hottest regex functions, with a 2.56% increase in the two objects' text. Combining the ownership edits with guarded calls saves 2,544,443 (3.49%) there and 4,965,195 (0.465%) across six full target processes with the same ten functions edited. These are matched hand patches at this head. Across the six, the declaration edit alone saves 2,815,073 (0.264%). All the ownership edits together save 3,762,105. Adding guarded calls saves a further 1,203,090. As shares of the combined saving, 75.8% uses existing header facilities, 24.2% uses additional helpers and 0% needs L2 changes.

The best call candidates were a saved bound Python method and a saved native append. A same-module global shortcut was flat. The five patched copy/pop sites executed **no mortal pairs** on either the regex workload or the six targets. The larger wins come from code around existing owners. No production files were changed.

## Work and denominator

Use the repository's pinned Python 3.15.2 and hash seed 0. Measurements used GCC 16.2.1, the build's C++26 flags and Valgrind 3.28.1. The regular-expression workload calls re._compiler.compile once for each of 96 ordered literal/flag pairs, including repeats and empty patterns. A forwarding wrapper records the hash of each generated code tuple and the result is the hash of that sequence. Use (3 rounds − 0 rounds) / 3. The baseline measured 286,767,740 and 68,307,164 guest instructions in Callgrind, or **72,820,192 per round**. At 3 rounds both systems reported 288 lists and −2123051751302509642. The same forwarding call, checksum and any collections in the interval remain charged. Use the actual six target processes including imports, shutdown, original driver arguments, environment and exit code. For bench/rows.py use one repetition less fib 0. For bench/general.py use each row twice less itself once. At zero its result is unbound on both systems. Compare only the result field of the timed rows. For the targets compare both streams and status against authoritative recordings.

Ir here means executed guest instructions, unpinned, one sample per configuration. Savings are head less trial. Address and allocator effects, signal checks, GC thresholds and formatting a different time all matter at small scales. A measured change applies to the specific binary and workload. A gross charge includes necessary work. Never add nested edge costs or add a pair budget to a matched patch delta.

## Counting by site

Count emitted expressions in each link manifest, including module bodies, distinct annotation units, cold functions and generated prelude archive members. An aggregate uses the union of units. Two occurrences on different paths count as two sites even when the final binary merges them. Count dynamic events separately in instrumented native binaries. Use the same input and subtraction as for timing. A hit site has a positive difference for at least one sample. This excludes sites doing the same work in the empty control. It does not distinguish an identical number of events on different values. The six target columns sum full processes. The row families sum one increment per row, weighting each row once.

The instrumenter identified 381,886 observations across the captured text pool. This includes several views of the same expression. Select units with symbols present in a stock profile, then instrument **all** the recognized sites in those units (200 units). Use -O0 with a precompiled header to build this census. Count via POD fields, with no reference added. Price only optimized uninstrumented programs. Source selection could miss an entirely inlined unit without a recorded symbol. Counting changes layout and potential collection points. The checks compare observables on each execution.

* A pair is counted once, at acquisition. A corresponding drop may occur in a later scope, a callee, a container or shutdown. This measures shares owing a release. It does not track object identity to a particular destructor. It excludes fresh results, internal runtime and binder counts, typed Owned operations, held releases, caught exception references and frame saves. Thus it cannot be subtracted from all runtime increfs to find a precise residue.
* For tN assignments count **successful** Ref::share, load_fast and load_deref on a mortal heap value. The local group includes hidden named slots. A copy has a temporary source. Split an immediately following exact source reset as copy-pop. The quiet column counts mortal values already buffered or incapable of holding others, sampled at the observation. It is only evidence about that guard. The destination and control-flow checks are separate. Literal includes direct words, constants and bare ns. The constant row outside this subtotal is Ref::share embedded in larger expressions such as store_module_name. Count it separately to avoid mixing in typed or inline expressions.
* For method count a callable share only for a retained receiver. A cleared receiver may denote an arbitrary getattr result. The receiver's own acquisition belongs to its producer. For global and module loads count the mortal returned owner as the usual share. This is a proxy where lazy reification or a custom namespace could produce a fresh result. Mapping, attribute and call-result rows report owners, with no inferred pair. A subsequent move into a local adds exactly zero pairs. The reset row measures values **before** clearing the handle. Never add it as a new pair.
* Local and global uses are classified by the first consumer in the next 119 lines. Stop at a branch, label, lexical break, visible source overwrite or poll. Argument means a moved argument whose named source has not visibly been overwritten. This includes observations before later arguments raise. It does not prove that the local stays live throughout an arbitrary call. Callee means the selected temporary is the target of an invocation. Receiver means the next consumer is load_method. A store from a call or getattr requires the immediately following move. Other includes ambiguous control and ordinary operands. This is a classification of sites in the text. It cannot certify any optimization.
* The plain and send records observe a fixed positional moving call **before** handover. They provide exposed target counts, not shares. The columns python and builtin describe the object kind. self_kept is meaningful for method and send. same_file tests a shown positional function with compatible arity in the same file. saved0 also tests a multiply held bound method of zero explicit arity. append and dictget identify candidates by builtin name and self kind or owner. These fields are hints, never guard proofs.
* A common price scale comes from two matched 100,000-iteration loops in price.cpp with memory barriers. Subtract the empty loop. A word costs 15 Ir, an immortal 23, a non-final inert mortal 40 with program flags or 42 with library flags. Multiply the three observed populations at each site by those prices. pair_Ir_est includes the paid tests on words and immortals. It is a standardized **gross** cost estimate. It is neither the cost of the full lookup nor the saving available from deleting a share. It excludes candidate insertion and final death. For actual optimized line and edge Ir see linecost.tsv and edges.tsv. The former covers the two regex units, the latter the selected calls and the two hot typed rows. Ir in other units by pair kind is calibrated, not independently attributed at every machine PC.

Detailed files are tab separated. traffic.tsv has each individual sample and kind with text, hit, execution, object, mortal, pair, calibrated Ir and guard fields. hot.tsv contains a line of actual C++ for every positive site with unit, symbol, line and activity. The unit and line are authoritative. The symbol column is the last recognized function heading, which can still say init_constants for module code. rollup.tsv groups by family. Its boxed subtotal includes ordinary global and method proxies and excludes constant, plain, send, observations of moves and drops, and unknown producers. Check text counts on the supplied units and do not compare a full-library denominator to just a main source file.

### Smaller windows and charged lines

windows.tsv also requires **the very next line** to be a moving invocation with the local argument handed over, method lookup on the local, or moving invocation on the local callable. For a return it requires exactly the frame mark and return of the loaded temporary. Thus the last-argument subset has no Python evaluation left between load and handing it over, assuming the ordinary empty temporary invariant. This proves nothing about what can happen inside the call. The -ten suffix restricts the same query to the ten selected symbols. In particular only five adjacent copy/pop sites were edited. They execute 476 times per round, **zero on a mortal**. Of these executions 302 are in _parse_sub and 174 in _parse. The 27,553 difference in the pairs build is evidence about generated code and layout. It cannot represent a gain from eliminating mortal count changes on that workload. Tokenizer.tell outside the ten has 48 mortal copies in 616 executions.

The following are real Ir on the emitted acquisition or result line in the two regex modules only. Include caller inlines in self. Count edges are direct calls to incref, decref or Ref methods. Load edges are direct calls to the named load helpers. Both edge columns include descendants. When a function inlines, the same work can move from an edge to self. A return, release or move on another source line does not appear here. See linecost.tsv for the other kinds.

| Site | Line self | Count edges | Load edges |
|---|---:|---:|---:|
| Call then store | 177,107 | 22,775 | 0 |
| Attribute then store | 764,242 | 74,756 | 0 |
| Local to return | 66,390 | 12,207 | 0 |
| Local as argument | 274,970 | 165,383 | 0 |
| Local as receiver | 128,551 | 25,176 | 0 |
| Local as callable | 178,446 | 212,513 | 0 |
| Global as callable | 220,170 | 25,620 | 940,021 |
| Method selection | 175,492 | 10,344 | 1,873,575 |
| Copy then reset, copy line | 13,376 | 2,046 | 0 |
| Any explicit temporary reset | 648,203 | 2,138,063 | 0 |

An example of the remaining populations is the class namespace load `t1 = Ref::share(ns);`. In module initialization an embedded immediate share can appear as `rt::store_module_name(M, GLOBALS, 6, S_CO_FUTURE_ABSOLUTE_IMPORT, Ref::share(Obj::small(262144)));`. The first holds an object. The second pays at most representation work. Neither is a cheap source-local last use.

### Traffic at this head

Read the first two blocks with the definitions under Counting by site. Gross Ir includes tests and uses measured loop prices. The dash means the producer alone does not establish a share or the row records a consumer. The boxed line totals the acquisition rows above it. In particular 71,272 calls immediately followed by a local store in the targets imply **zero extra count pairs for those moves**. Of the 193,794 local argument pairs, 123,065 have a moving call on the very next line. Of the 18,305 local return pairs only 4,052 meet the exact mark-and-return text shape. In the 9,719 copy/pop executions, 609 are mortal and 358 of these pass the object part of the quiet predicate. In the ten selected functions across all six targets, 1,045 such copies run and again none is mortal.

<!-- begin traffic -->
| Kind | Regex text / hit | Runs | Pairs | Gross Ir | Targets text / hit | Runs | Pairs | Gross Ir |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| local-argument | 19,392 / 228 | 28,270 | 15,266 | 858,179 | 26,647 / 3,683 | 333,095 | 193,794 | 10,985,154 |
| local-receiver | 3,162 / 48 | 9,116 | 9,114 | 382,835 | 5,737 / 905 | 35,162 | 29,888 | 1,367,831 |
| local-callee | 1,002 / 119 | 16,956 | 16,956 | 712,154 | 1,321 / 218 | 38,905 | 38,734 | 1,629,769 |
| local-return | 4,505 / 22 | 6,219 | 1,544 | 168,574 | 5,974 / 535 | 34,509 | 18,305 | 1,099,253 |
| local-store | 512 / 10 | 1,654 | 42 | 27,096 | 697 / 141 | 7,815 | 1,762 | 175,353 |
| local-accumulator | 237 / 1 | 376 | 376 | 15,792 | 320 / 71 | 10,044 | 10,044 | 419,346 |
| local-other | 21,869 / 82 | 8,840 | 5,369 | 281,716 | 29,376 / 5,361 | 96,184 | 60,265 | 3,222,208 |
| global-callee | 17,086 / 116 | 18,083 | 16,576 | 730,471 | 21,092 / 3,430 | 240,796 | 211,658 | 9,548,934 |
| global-other | 23,406 / 201 | 38,879 | 28,121 | 1,400,893 | 30,792 / 5,618 | 192,028 | 100,858 | 6,155,199 |
| method | 7,428 / 67 | 11,775 | 7,629 | 406,922 | 13,404 / 1,632 | 63,795 | 20,957 | 1,564,481 |
| cell | 2,078 / 5 | 1,222 | 423 | 32,759 | 2,649 / 340 | 12,646 | 7,755 | 419,593 |
| copy-pop | 866 / 7 | 1,151 | 48 | 26,217 | 1,299 / 182 | 9,719 | 609 | 231,590 |
| copy | 27 / 0 | 0 | 0 | 0 | 38 / 3 | 14 | 6 | 436 |
| literal | 2,558 / 5 | 275 | 0 | 5,557 | 3,173 / 656 | 9,619 | 1,526 | 239,667 |
| boxed | 104,128 / 911 | 142,816 | 101,464 | 5,049,165 | 142,519 / 22,775 | 1,084,331 | 696,161 | 37,058,814 |
| constant | 11,020 / 50 | 16,429 | 141 | 367,739 | 13,872 / 5,023 | 85,057 | 2,089 | 1,906,378 |
| call-result-store | 4,524 / 75 | 8,703 | — | — | 6,625 / 1,121 | 71,272 | — | — |
| call-result-other | 25,015 / 236 | 40,174 | — | — | 34,291 / 6,275 | 292,985 | — | — |
| attr-store | 482 / 19 | 16,742 | — | — | 672 / 121 | 32,792 | — | — |
| attr-other | 9,458 / 63 | 22,318 | — | — | 14,027 / 2,322 | 97,984 | — | — |
| mapping | 3,611 / 0 | 0 | — | — | 4,378 / 1,217 | 3,418 | — | — |
| reset | 90,099 / 678 | 136,731 | — | — | 123,935 / 19,329 | 743,687 | — | — |
<!-- end traffic -->

Per sample, hit counts cover all the acquisition rows in the boxed subtotal. The last five columns are selected **mortal pairs**, not executions. The receiver column is a local used for method lookup. The two benchmark families have respectively 105,251 and 104,465 static acquisition sites across their closures. Of these 125 and 111 have positive incremental activity. Summing their rows gives 320,197 pairs with 14,631,244 calibrated Ir and 56,387 pairs with 4,735,797 calibrated Ir. For static counts and Ir **by kind for every row** use traffic.tsv.

<!-- begin samples -->
| Sample | Head Ir | Pair sites hit | Pairs | Gross Ir | Local arg | Receiver | Local callee | Global callee | Local return |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| work | 72,820,192 | 911 | 101,464 | 5,049,165 | 15,266 | 9,114 | 16,956 | 16,576 | 1,544 |
| fib | 103,915,611 | 19 | 17 | 1,012 | 5 | 0 | 1 | 9 | 0 |
| loop | 130,702,952 | 19 | 17 | 1,012 | 5 | 0 | 1 | 9 | 0 |
| methods | 405,359,257 | 19 | 17 | 1,012 | 5 | 0 | 1 | 9 | 0 |
| strings | 573,172,112 | 23 | 19 | 1,138 | 6 | 0 | 1 | 10 | 0 |
| dicts | 975,462,321 | 21 | 19 | 1,092 | 6 | 0 | 1 | 10 | 0 |
| sort | 345,140,485 | 25 | 300,021 | 12,001,228 | 6 | 0 | 1 | 10 | 1 |
| json | 156,722,834 | 113 | 20,087 | 2,624,750 | 34 | 1 | 2 | 33 | 4 |
| mandel | 123,036,115 | 23 | 16 | 3,800 | 4 | 0 | 0 | 9 | 0 |
| nbody | 153,085,024 | 33 | 6,034 | 1,069,735 | 4 | 0 | 0 | 19 | 1 |
| spectral | 25,283,964 | 37 | 39,219 | 2,766,727 | 5 | 0 | 0 | 39,211 | 0 |
| matmul | 42,244,857 | 64 | 5,068 | 472,093 | 5 | 0 | 0 | 10 | 99 |
| collatz | 42,494,303 | 25 | 6,015 | 421,318 | 4 | 0 | 0 | 6,008 | 0 |
| sieve | 42,092,996 | 21 | 18 | 1,067 | 5 | 0 | 0 | 10 | 0 |
| words | 9,824,002 | 22 | 17 | 1,057 | 4 | 0 | 0 | 9 | 0 |
| slugs | 103,856,482 | 7,309 | 45,087 | 2,455,466 | 14,423 | 976 | 729 | 16,783 | 1,519 |
| check | 214,053,615 | 10,600 | 159,154 | 8,541,462 | 45,441 | 6,593 | 8,745 | 45,532 | 4,098 |
| sales | 131,276,611 | 9,232 | 72,314 | 3,919,873 | 20,146 | 2,560 | 3,092 | 23,944 | 2,406 |
| toml | 201,613,124 | 11,196 | 127,124 | 6,700,518 | 38,034 | 4,701 | 5,579 | 41,527 | 3,069 |
| tokens | 136,416,688 | 9,406 | 71,727 | 3,885,990 | 23,312 | 2,085 | 1,219 | 26,286 | 2,334 |
| markdown | 279,516,683 | 12,541 | 220,755 | 11,555,505 | 52,438 | 12,973 | 19,370 | 57,586 | 4,879 |
<!-- end samples -->

The accumulator group is the _res followed by digits spelling within local-other. For example sorting's comprehension has the following body fragment.

```cpp
t2 = Ref::share(_res37.get());
t4 = rt::arith<rt::BinOp::Mul>(i.get(), Obj::small(7919));
t5 = rt::arith<rt::BinOp::Mod>(t4.get(), Obj::small(100003));
t4 = Ref{};
rt::list_append(t2.get(), t5.get());
rt::release_held(t5);
t2 = Ref{};
```

This accounts for 300,000 mortal pairs in sort. Another 20,000 in json surround two calls to the current str binding and construction of a dictionary. The accumulator is a hidden owning local. Replaced arithmetic or str, an exception, or a collection can intervene. Dropping its repeated share and reset based on its spelling has no certificate. In particular the item has H.HELD and the receiver has H.RESET. The first decrement that leaves a container alive can insert a candidate. Keep both. A cell example is `t3 = rt::load_deref(s, "s", false);` in _mk_bitmap. Class namespace code includes `t1 = rt::load_name(ns, M, S_auto);`. The former shares a cell value after checking it, the latter can run mapping code. The high execution count for embedded shares in rows comes largely from induction variables such as `i = Ref::share(Obj::small(ctr_i));` in a typed loop. Three million such assignments there imply zero paid pairs.

## What can disappear

A paid count starts where the program acquires an additional reference to a mortal heap object. A word or immortal still pays for tests. An owning result, a move, a release of a handle into Handed and a destruction of an empty handle are four other events. The move itself pays zero pairs. The return from an arbitrary call may be fresh, may already be a share, or may be a handed input. Charging it an additional pair just because the next line is a store double counts it.

**Invariant.** At every operation that can fail, run Python, expose state, run a collector or poll, preserve the frame and line, actual values in visible slots, cells, hidden stack, pending return and exception, ordered list of owners including callable and possibly absent self, and the owners to close on each exit. Preserve installation before dropping the displaced value. A drop can itself be the first callback. Count changes can affect a collector's candidate buffer even if they cannot kill the object. Preserve candidate insertion too. This design takes no new latitude under D-04, D-31, E-02 or E-05.

There are three different levels of evidence. A dynamic site counter establishes frequency. A text pattern suffices to hand-edit a particular inspected function. A production certificate must cover every predecessor, including cold, exceptional and unexecuted copies. The current L4 live set is an upper bound. In particular load_method can empty the receiver, a counted range can skip its iterator and delegation can already have relinquished an input. A physical slot number or two adjacent source lines alone cannot license deletion.

### Representation and transfers

Use the following table as new **checks to implement**. No validator in this checkout already proves a proposed optimization. A checking failure should be sticky outside Python exceptions. Check using IDs, generations and flags read before a release. Never retain a shadow strong reference across a possible death or dereference a dead pointer. Do not execute both paths with side effects.

| Kind | Condition on the selected records | Independent proof | Checking build symptom |
|---|---|---|---|
| Inline share, reset, destruction | Same Apply path, same H.SHARE of an Obj, H.RESET of an owning Ref or lexical temporary end, same slot and same order. Share with Owned::share then steal, reset with decref_here(t.release()), temporary as Param initialized with Unset with a Ref& alias in the original declaration order. Preserve H.HELD separately. | validation/operations.py _verify checks helper and modes. validation/layout.py checks each declaration and drop. validation/body.py Cursor consumes the original actions in order. validation/unit.py checks no frame layout change. | Wrong slot or cleanup order, false decrement of a moved owner, or a held release becoming a root candidate. Check the flags and effect against the scalar transition at each event. |
| Result straight to local | Apply producing Ref followed immediately by H.STORE(local, move(t)), same logical definition, distinct ordinary local, no intervening action or label. Require the physical temporary empty at result installation on every edge, including when the producer hands that same slot over. Keep the local alive throughout RHS evaluation. Use ordinary Ref assignment after success. | validation/layout.py must replay emptiness after handover. validation/control.py excludes any other entry. Cursor consumes both records and confirms identical line, drop and unwind cuts. | Stale owner in destination temporary or alternate entry hits the store. A failed RHS must leave the local intact. |
| Local to return | H.SHARE(get(x)) into an empty slot followed only by the normal marked return of that exact definition. Keep the share before returning(), with a scoped result handle. No save, finally, unwind actions, jump, suspension or throwing conversion. | validation/control.py _Simulation.jump and Cursor.route check the exact route, validation/unit.py the marked entry. | Mark set on an exceptional path, missing local during cleanup, return alias emptied. |
| Copy then pop | H.SHARE(read(s)) to distinct empty d and immediately H.RESET(s), no other edge or release, success-only ordinary stack slots. Require valid source and either a word, immortal, BUFFERED, or !detail::holds_others(kind,flags). Otherwise run both original records. Move s into d on hit. Reject DEAD, zero or out-of-model counts in the checking build. | validation/operations.py checks the exact Copy and Release, validation/layout.py source and destination, Cursor the contiguous pair and no alternate entry. | Nonempty d could run Python before s drops. Unbuffered container would miss possible_root. Check entry occupancy, post-move source empty, identical value in d and candidate predicate. |
| Call argument or receiver | Preserve Load.bound checks, real share and moved bit. The local surviving the call proves neither a redundant callee parameter nor a removable last use. Only the handle representation changes here. For a method preserve the keep-or-clear outcome. | _verify reconstructs each transfer from Call.moved. Extend control simulation with separate owner states for the two lookup outcomes and the unwind for each. | Lost self, shifted mask on a kept receiver, or a local gone during an exception or callback. |
| Callable | A local can outlive a call but the extra count can change invoke_method's refs==1 branch. Globals and attributes can change at argument evaluation. Keep the exact loaded owner. Never repeat lookup at dispatch. | _verify checks callable flag and cleanup ending in -1, Cursor checks evaluation order. | Receiver stolen, previously loaded target replaced, or callable closed before an unconsumed argument. |
| Other | Keep mapping, cell, arbitrary getattr, displays, unpack, iterators, generators, inlined comprehensions, hidden names and held drops on their current ownership paths. | Existing layout, operations and control checks still apply. | A getter or handler can replace the source. A held drop and an ordinary drop have different root semantics. |

For a straight store an occupied local is legal if installation and release use the very same assignment. The new value may alias the old. A moved-from temporary contributes only a later empty destructor. By contrast removing a **source** local on return, even just before frame exit, can change what an escaping frame owns and when the returned object's peers die. Moving a last use into a call can kill it at del of a parameter. Nothing here changes the binder to accept a borrowed parameter. A temporary crossing no Python does not suffice for copy elimination either. Replacing an unbuffered container's pair by a move misses a collector edge, and a store to a nonempty destination, a decref, allocation or poll can break a purportedly quiet span.

For future fusions make the extra evidence explicit. Index owner cuts by control.Site (path plus finally copies), entry and normal/exceptional successor. Replay an ordered stack of (logical definition, physical owner, status), distinguishing Unset, owned, conditional self, handed bit, saved return and moved. Join by retaining separate alternatives or reject. Include typed resume barriers, count fast/slow arms, early sequence exits, handlers and generator rows. Reject unreachable or unknown origins. Recompute from the original validated code and checked helper contracts, before matching an optional expansion. These cuts are unnecessary for a change that keeps every ownership operation in place.

### Dispatch after selection

All direct calls in the experiment retain the current ABI. Specialization is a tagged alternative on a checked Apply, not text recognition by the printer. The original Row remains the miss arm. Arguments must already be evaluated into stable locations or be nonthrowing constants. Restrict to a fixed positional H.MOVING or H.METHOD_CALL with handed callable, at most 64 positions, no keywords, star state, expansions or implicit conversions. Evaluate the guard without mutation, allocation, Python or a poll, then and only then release handles into the selected call. A release() empties the handle without decrementing the object. Preserve mask, order and the actual callable until after unclaimed arguments on success and exception. Never retry a failed call.

* **Global.** Load the global through its current cells or the full path at the original position, including builtin fallback, unbound, lazy import and mapping behavior. Hold the result across argument evaluation. At dispatch require actual Kind::PyFunction, matching Code pointer **and** entry pointer, valid module, a checked shown ordinary definition in this unit of the matching positional arity. Use the actual function and its globals and cells. A different function with the same code and entry is also safe with that actual function. A stricter identity check can elect to miss. Reading the global a second time is wrong even to obtain the target for a fallback. No raw weakly cached function address is needed.
* **Method.** Retain load_method at the original site, including hooks, descriptor binding, version and shadow tests, site filling, errors and owner reset. Only enter the Python fast path with the self word still present, the above target checks including self in arity, and the same mask. A missing self requires the original shift. A subclass inheriting the identical function needs no exclusion after genuine lookup. A replacement descriptor returning a callable with no self misses. For an earlier fast load use method_at only within its contract, check receiver, plan and versions before dereferencing cached data, hold the found function, and test the actual target again after any reentrant arguments. Changing the class *after* lookup cannot revoke a previously selected function.
* **Bound Python value in a local.** In the zero-argument trial require an actual Method, handed callable, refs greater than one at dispatch, valid self and the expected one-parameter Python function. The generic branch that steals self cannot run. Keep the outer callable and an independent share of the function, pass the one self word with an empty inner mask, let the binder share it, release the function before the method. If the count is one use invoke_method including its steal and release before entry. Never infer this condition from a source variable alone.
* **Saved append.** Require the actual bound Builtin, exact list self, list owner, no written prelude implementation, native fn equal to that of immutable list.append and exactly one positional item. A bound native builtin is made with Binding::Function. Testing only Binding::Method would miss it. The model check should include the canonical descriptor, binding and owner. Invoke list_append_call under the existing memory-error translation, keeping item and callable with Handed, preserving the real None and discard. Receiver subclass or replacement takes the generic route. A function selected before rebinding still wins. The prototype obtains the function pointer by reading the immutable native type table. A header or runtime token could reduce that price.
* **dict.get.** Retain lookup, test exact dict (exclude frozen and subclasses), present receiver and identity of the selected immutable dict.get descriptor, native implementation, key and explicit default, no keywords. Preserve the single dict_get probe with its hashing, comparisons, reentrancy, errors, and result share before any releases. The prototype uses the existing no_memory_as_error and Handed with mask 3, for an owned receiver and key and an immediate zero. No reliance on purity of the hash. The benchmark edit is in the typed region and would require that path's own proof.
* **Miss before consumption.** Changed code or entry, wrapper, partial, callable instance, a builtin changed to another implementation, noncanonical descriptor, incompatible arity or shape takes the untouched Row. Defaults are subtler. When all positional parameters are supplied and no other kind exists there is no defaults lookup at all. Replacement, deletion or even an overlong tuple cannot affect bind_here on that shape. A call relying on a default must miss unconditionally in this design. The experiment also misses if either defaults field is populated even on an exact call. This makes _parse_sub → _parse, with its one False default, a deliberate miss control. For production select only definitions created without defaults. If a stricter policy requires a miss after *any* replacement even when unused, it needs an invalidation epoch or a no-defaults-only target with current defaults and kwdefaults both unset. Comparing stored raw addresses is vulnerable to reuse. Nothing here folds defaults.

**Entry and validation.** Keep Args, Handed and the direct call to the existing ordinary f_ entry. There is a stack array, no heap vector on the usual path. rt::bind_here takes and clears mask bits or shares missing ones, otherwise the original binder runs. The entry retains stack_short, on_new_segment, recursion accounting, binding before frame setup, cells, poll, frame lifetime, traceback and return convention. Generic argument errors and the body raising are different cuts. A faster constant-arity binding would have to prove retry while the caller still owns every bit, transfer once and only once, and preserve the original frame slot order on failure. No such saving is credited.

Have validation/unit.py rederive the target symbol, ordinary Entry, Signature, ordered Setup, CodeRecord and exact positional count from the definition, excluding generators, resumptions, inlined helpers, split bodies, sequence wrappers and refusal entries initially. validation/operations.py must reconstruct both masks, callable flag, number and modes of every input, allowed guard enum and exact original fallback. validation/body.py checks lookup before arguments and exactly one selected call. validation/control.py checks both owner outcomes and all exits. Typed edits need the L3/L4 join and wf4 obligations too. Checking builds should log the target and snapshot the would-be generic decision without executing it, reject an unexpected code, owner or consumed bit on entry, and check a cleared handover after binding, descending outstanding bits and callable last on both exits. Corrupt guards by one symbol, flip self presence and reverse cleanup in negative tests. Check a lookup cache change in the model first.

### Real boxed sites

Each excerpt comes from the kept units in this build. The following lines in _parse call a saved bound method. The getter is evaluated earlier. The second assignment both hands t1 over as callable and installs the result into that now empty physical slot.

```cpp
t1 = Ref::share(sourceget.get());
t1 = rt::invoke_moving(t1.release(), {}, 0x0, true);
pythis = std::move(t1);
```

Tokenizer.get has a method lookup, callable, receiver, discard and local return. Both self and pythis remain frame-visible. In this example the release of self can be in the called frame, at caller cleanup, or during lookup when the method protocol does not apply.

```cpp
t2 = rt::getattr(self.get(), S_next, BELLA_SITE());
pythis = std::move(t2);
frame.line = 263;
t2 = Ref::share(self.get());
t1 = rt::load_method(t2, S_Tokenizer_next, BELLA_SITE());
t1 = rt::invoke_method_moving(t1.release(), {t2.release()}, 0x1, true);
t1 = Ref{};
frame.line = 264;
t1 = Ref::share(pythis.get());
frame.returning();
return std::move(t1);
```

_compile has a separate local callable and local argument. Both are handed over. The item taken into the list needs a count of its own.

```cpp
t3 = Ref::share(emit.get());
t4 = Ref::share(op.get());
t3 = rt::invoke_moving(t3.release(), {t4.release()}, 0x1, true);
t3 = Ref{};
```

The same function calls itself through a mutable global. The intervening subscript can execute Python. Preserve the callable selected before it.

```cpp
t3 = rt::load_global(M, GLOBALS, 30, S_compile);
t4 = Ref::share(code.get());
t6 = rt::subscript(av.get(), Obj::small(2));
t7 = Ref::share(flags.get());
t3 = rt::invoke_moving(t3.release(), {t4.release(), t6.release(), t7.release()}, 0x7, true);
```

_parse_sub contains a quiet copy on one arm. It cannot be inferred merely from the two temporaries being live in one expression.

```cpp
t11 = Ref::share(t10.get());
t10 = Ref{};
```

The local, global, attribute, method, result, copy and reset rows in the site inventory are different accounting views. For example, a global loaded as an ordinary operand is also seen later at reset. Neither a reset nor a call-result observation adds another pair to the producer count.

### Falsification programs

The witness is one program with independent functions, plus two separate invocations for excluded features. These are structured observations, not comparisons of formatted exception text.

| Function | What could distinguish the edit | CPython 3.15.2 observation |
|---|---|---|
| local / destroy | Parameter deleted, caller's item must remain; locals() sees it. A later return shares it. | in destroy, caller True True, drop local, returned local |
| handler / fail | Exception on RHS before store. Handler deletes the local. Traceback retains parameter until cleared. | handler True, trace True, drop kept, weak True, clear True |
| frames | Inspect caller and callee slots through the traceback. | frame locals True True |
| generator | Yield with prior operands outstanding, then close. | paused True, resume susp, drop susp, weak True, closed True |
| cell | The displaced object's finaliser writes the same nonlocal name. | drop old, drop new, after reentry again, drop again |
| cycles | Force collection during argument evaluation with the root self-linked. | see root 3, drop root, collected True |
| signals | SIGUSR1 handler replaces target during evaluation of an argument. Runtime signal check dispatches it. | signal True True, poll 2 11 |
| rebinding | Global changes before and during call, different code, default mutation, assignment expression to callable. | global 2 3 11, wrapper 6, defaults 13 8, walrus True, next 15 |
| main, code mode | Store a second function's code. | code 11 |
| methods | Warm site, derived method, instance shadow, installed descriptor, old bound value, list subclass, temporary builtin replacement. | warm read read child, shadow instance, descriptor once, changed desc read, hook 2, append [1] [], builtin 41 1 |
| more | Copy/pop on a boolean branch, dict subclass, hashing error. | choice 8 yes [3], override once, dict 3 1, hash once, lookup error |

A signal delivered synchronously by raise_signal does not enumerate every possible delivery point. The proof keeps all BELLA_LOOKs and checks in runtime helpers in the same places. A second differential sweep crosses five receiver behaviors with unchanged class, changed class and changed defaults, omitting defaults on a nonfunction descriptor. It drops the source variable before invoking the saved method and checks death after deletion, plus three iterations alternating global and default changes.

The differential sweep produced 67 identical lines from CPython, val/wbuild.py and the combined edit, including the formerly bound instance method when the class is changed and the throw and gc modes. The sweep patch guards sourceget and target. Its saved method test can hit with two owners, while changing defaults forces the original invocation. The descriptor path holds a plain callable. The generator test is an exclusion control. Its suspension body stays untouched.

The witness's target has a default even initially. Its replacement during argument evaluation therefore exercises the guard's miss and retention of the selected owner. The sweep's default-free target also exercises eligibility for the hit path. The stock and combined binaries agree on all three witness invocations. The normal mode matches all 42 CPython lines. Frame mode stops at traceback.tb_frame with exit 70 (E-02). Code mode stops at function.__code__ assignment with exit 70 (E-07). These two results establish preservation of the named stops only. No claim of CPython parity for them. The adverse patch differs from the combined patch by one move at the call of destroy. It prints drop local, weak True, then in destroy, and exits 1 because the snapshot has no item. The ordinary run prints in destroy first. This falsifies using name liveness to choose ownership even before the traceback example.

## The call boundary in instructions

The matched debug build of the two regex units had byte-identical linked .text. Decode Callgrind instruction positions, combine recursion suffixes, subtract the zero run, then map PCs using addr2line -aifC and the outer emitted line. The four work3.parts.tsv tables partition **body self** by source neighborhood. Bind takes the binder line including inlines. Frame takes frame helper, stack check and poll lines. Return takes the actual return and mark. Dispatch includes construction and guard expressions. Lookup includes method and global loads and selected local callable lines. Handles includes recognizable copy, move and release lines. The remainder includes prologue, ordinary operations, unattributed code and some lexical destructors. Classification is in parts.py. A compiler can move or merge instructions, including assigning an instruction shared by both arms to a miss line. The separate .edges files give outgoing calls including all descendants. Interpret a change in function self with the edge changes, since inlining can increase self when the whole program gets faster.

| Head symbol | Entries per round | Self Ir per entry | Role |
|---|---:|---:|---|
| load_global with layout | 56,962 | 51.5 | selected value with its own count |
| load_method | 11,775 | 96.9 | choose callable, keep or clear owner |
| invoke_moving | 32,327 | 72.9 | Args, dispatch and unclaimed release |
| invoke_method_moving | 11,429 | 76.6 | also test self and possibly shift |
| invoke_method | 7,423 | 111.6 | unpack bound method, small array or large vector, inner mask |
| invoke_other | 32,015 | 68.0 | native and other callable dispatch |
| call_builtin | 29,919 | 28.6 | native or written implementation and error boundary |

These are separate populations. Some helpers are inlined elsewhere. For example, 4,500 calls from Tokenizer.get to Tokenizer.__next give a matched decomposition per call.

| Part | Original | Guarded, calls only |
|---|---:|---:|
| Share self into receiver, emitted line | 15 | 15 |
| Callable load, caller self + load_method inclusive | 15 + 142.0 | 15 + 142.0 |
| Argument list, call and result installation, caller self | 20 | 56 including 19 on guard line |
| Additional envelope outside the body | about 79 | 40 |
| Callee bind_here | 30 | 30 |
| Callee frame, stack, polls and frame inlines | 58.2 | 58.2 |
| Two uncaught_exceptions edges | 36 | 36 |
| Return statement in callee | 9.9 | 9.9 |
| Later share of pythis and return in caller excluding frame mark | 15.25 | 15.18 |

Here the original call line has 10 own instructions without an inline name, 4 in release and 6 in assignment/destruction. The guarded version includes 25 in enter and the same result machinery. In both, an initializer list supplies the array. There is no independent heap-vector saving. The original invocation edge is 4,798,223 inclusive. The guarded direct edge is 4,442,748 with the same callee self, plus 180,000 for Handed destruction. The difference between the first two edges divided by 4,500 estimates the old envelope. The guard, setup and new cleanup spend nearly all of it. Callee figures use all 5,636 entries, including end-of-input exceptions, and exclude work in the body and most cleanup. Neither normal entry nor return becomes free. A guard alone cannot claim the full invocation edge.

The calls trial removes 4,500 out-of-line invoke_method entries for the saved get, 5,159 invoke_method_moving entries at get and match together, and 4,212 invoke_other and call_builtin entries for append. The guard for append alone costs 362,232 inclusive over those 4,212 checks. The sum of saved and new instructions is best evaluated by the isolated builds. Return dispatch, heap behavior and compiler decisions in surrounding code can change across these trials.

## Matched trials

Select by self in the original workload. In descending order these are the emitted Tokenizer_next, parse, seq_end_SubPattern_getitem, compile, Tokenizer_get, SubPattern_getwidth, Tokenizer_match, optimize_charset, SubPattern_len and parse_sub. Prefix each with f_. The sequence entry is included in the ceiling, although excluded from the proposed first implementation. Change only matching sites in those ten bodies across re._parser and re._compiler. For combined edits dispatch wins over adjacent store fusion. The owner trial also handles remaining unguarded sites. All trials retained the reference result.

| Edited sites | Ir per round | Saved Ir | Saved % |
|---|---:|---:|---:|
| Original | 72,820,192 | 0 | 0 |
| slots, only lexical ends | 71,748,922 | 1,071,270 | 1.4711 |
| share, only explicit shares and resets | 71,977,943 | 842,249 | 1.1566 |
| moves, adjacent stores and returns | 72,601,957 | 218,235 | 0.2997 |
| pairs, adjacent copy and pop | 72,792,639 | 27,553 | 0.0378 |
| owners, all four together | 70,931,275 | 1,888,917 | 2.5939 |
| saved, bound Tokenizer.get | 72,343,189 | 477,003 | 0.6550 |
| append, bound list.append | 72,608,890 | 211,302 | 0.2902 |
| method, Tokenizer.__next | 72,696,617 | 123,575 | 0.1697 |
| global, _compile and _parse | 72,821,077 | −885 | −0.0012 |
| calls, all four together | 72,125,074 | 695,118 | 0.9546 |
| both, ownership and direct calls | 70,275,749 | 2,544,443 | 3.4941 |

Only pairs attempts to remove a mortal share and decrement. In particular **slots saves instructions on empty handles**. All of these trials keep caller locals. The −885 result is too small to distinguish from layout variation. The isolated edits do not add up. Allocate in the order one would ship. The first 1,071,270 (42.1% of the combined saving) and another 817,647 (32.1%) require L4 selection, independent validation and printing using existing inline facilities. The remaining 655,526 (25.8%) is conditional on those edits and uses the guard and entry helpers in guards.hpp. Charge those to header/runtime work, even though no change to the ABI or runtime object code was needed for the experiment. No part requires a new L2 mark. These are engineering allocations. There is no intrinsic requirement to put a C++ expression in a header.

### What the direct sites cost

The following measures all the changed call expressions in the calls build. Each guarded row covers guard, hit and miss lines. Self is caller instructions. Edges include everything beneath those instructions, including recursively improved bodies. A source location in DWARF alone cannot identify which branch ran. For example GCC folds the common edge to _parse even though the function carries defaults. A CPython inspection gave (False,) for _parse and None for _compile. The emitted MAKE_FUNCTION supplies a tuple only to the former.

| Callers and selected target | Sites | Calls | Self before → after | Inclusive edges before → after |
|---|---:|---:|---:|---:|
| _parse via sourceget to Tokenizer.get | 10 | 4,500 | 67,500 → 295,675 | 7,783,866 → 7,088,062 |
| Tokenizer.get and match to __next | 2 | 5,159 | 103,180 → 288,245 | 6,122,217 → 5,924,045 |
| _compile via emit to append | 67 | 4,212 | 88,448 → 156,979 | 1,057,898 → 822,016 |
| _compile to _compile | 8 | 557 | 14,608 → 32,819 | 42,348,284 → 42,045,766 |
| _parse_sub to _parse | 1 | 401 | 40,902 → 47,318 | 66,536,895 → 65,663,217 |

The saved-method array and dispatch change from 15 to 65.7 caller Ir per invocation while the edge falls by 154.6, including downstream savings. Tokenizer.get retains 41 bind Ir, 40 frame Ir and 3 return Ir per invocation on both builds. For _compile there are 653 entries, with 76 bind, 109 frame and 5 return Ir on head. Its native append has no Python parameter binder or Python frame. For _parse the corresponding costs at 403 entries are 112, 175 and 4. The f_ entry exists even after the direct edit. Avoid attributing its work to the dispatch saving. The table for global recursion counts descendants at several levels.

### The two row controls

These hot sites are typed. They measure the opportunity where a guarded method or native call would matter in these rows. They contribute no boxed tN pairs for the typed operation itself. Each row makes 300,000 selected calls.

| Row and dispatch | Whole Ir | Lookup lines with outgoing edges | Dispatch lines with outgoing edges |
|---|---:|---:|---:|
| methods at head | 405,359,257 | 19,201,918 | 269,490,655 |
| methods forced generic | 503,887,855 | 53,400,687 | 341,294,306 |
| methods guard after lookup | 441,739,782 | 53,700,687 | 274,918,247 |
| dicts at head | 975,462,321 | 56,700,063 | 230,522,029 |
| dicts unchanged in forced-generic methods control | 910,539,268 | 56,700,063 | 230,416,476 |
| dicts exact get guard after lookup | 871,077,811 | 56,700,063 | 191,915,553 |

At head method_at reaches Point.moved's typed body directly 299,999 times and its ordinary entry once. Repeating lookup then branching to that body costs 36,380,525 more than head, though it saves 62,148,073 against forced generic. Keep method_at. The hand edit uses only an immediate argument. In a general variant an intervening argument could replace the selected function's code. Test it at dispatch too.

For dicts the whole difference of 104,384,510 overstates the guard's value. Merely changing methods in the same unit saves 64,923,053 in dicts despite identical f_dicts self. Of that, _mi_malloc_generic accounts for 37,039,713 and _mi_page_update_sample_countdown for 11,045,455. A second independent control changes **only** the regex objects. It saves 64,818,393 with zero exposure in the row increment. The allocator symbols defined below cost 128,532,180 at head, 63,956,886 with generic methods, 63,976,155 with just the regex relink and 59,661,963 with the dict guard. The allocator change alone accounts for 64,556,025 in the regex control. Use the matched call and guard lines instead. The caller grows from 35,100,010 to 39,300,010 and outgoing edges fall from 195,422,019 to 152,615,543. The 26,700,513 deallocation edge is identical. The net **38,606,476 Ir or 128.7 per call** agrees within 0.9 million with the control-to-guard whole delta of 39,461,457. Estimate 3.96% of the row conditional on a header helper and a typed selection proof. No boxed or L2 saving is assigned to it.

## Transfer beyond the 96 patterns

Use two methods. First multiply 2,544,443 by the number of local share/load, copy and explicit reset executions in the same ten library functions in the sample divided by 168,037 in the regex round. This assumes the call mix and empty destructor frequency scale together. Second, relink with the same modified pair of objects, and measure. Compare **identical scopes**. The first estimate totals 4,906,045 versus the actual 4,965,195 across six. It underpredicts check and overpredicts markdown by about 0.4 million each. Their errors largely cancel. The first estimate has no information about binary layout or the allocator. The second includes both.

<!-- begin target -->
| Target | Scaled ten | First step | Further ownership | Header | Combined saved | After | Saved % | Emitter / header % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| slugs | 42,065 | −10,356 | −18,199 | 60,589 | 32,034 | 103,824,448 | 0.031 | -89.1 / 189.1 |
| check | 1,054,969 | 722,360 | 398,155 | 333,075 | 1,453,590 | 212,600,025 | 0.679 | 77.1 / 22.9 |
| sales | 415,153 | 183,228 | 108,695 | 132,494 | 424,417 | 130,852,194 | 0.323 | 68.8 / 31.2 |
| toml | 437,427 | 496,092 | −118,260 | 130,817 | 508,649 | 201,104,475 | 0.252 | 74.3 / 25.7 |
| tokens | 87,749 | 106,750 | 10,082 | −22,465 | 94,367 | 136,322,321 | 0.069 | 123.8 / -23.8 |
| markdown | 2,868,682 | 1,316,999 | 566,559 | 568,580 | 2,452,138 | 277,064,545 | 0.877 | 76.8 / 23.2 |
| all | 4,906,045 | 2,815,073 | 947,032 | 1,203,090 | 4,965,195 | 1,061,768,008 | 0.465 | 75.8 / 24.2 |
<!-- end target -->

First step is head less slots. Further ownership is slots less owners. Header is owners less both, including interactions. Their sum is the combined saving. The columns are in Ir, so the emitter share is the sum of the first two changes divided by the combined saving, and the header share is the remaining change divided by that same saving. Negative contributions remain negative. No L2 work is charged. The original targets followed the checked-in runner. The relinks use exactly the captured drivers, runtime archive and prelude inputs, arguments and observations. The same pair of regex objects occurs in each link manifest. deltas.tsv includes a sensitivity check that subtracts the change in self of symbols beginning mi_, _mi_, operator new and operator delete. The allocator diagnostic accounts for +132,283 of the 4,965,195 combined delta and leaves 4,832,912. In check it accounts for +379,866, in markdown −212,798. This does not isolate all allocator effects or prove they are noise. In slugs the ownership patch adds 28,555 instructions, which the call patch more than recovers. In tokens the call increment is negative. The percentages describe an ordered experiment, not separable causal effects.

<!-- begin bench -->
| Row | Head less relink | Ten exposure estimate | Other measured edit |
|---|---:|---:|---:|
| fib | −32,459 | 0 | — |
| loop | −45,562 | 0 | — |
| methods | −109,048 | 0 | −36,380,525 |
| strings | −54,452 | 0 | — |
| dicts | 64,818,393 | 0 | 104,384,510 |
| sort | −48,143 | 0 | — |
| json | 14,894 | 0 | — |
| mandel | −24,466 | 0 | — |
| nbody | 6,183 | 0 | — |
| spectral | 5,806 | 0 | −655,437 |
| matmul | −90,275 | 0 | — |
| collatz | 20,263 | 0 | −78,980 |
| sieve | −24,588 | 0 | — |
| words | −4,081 | 0 | — |
<!-- end bench -->

None of the fourteen benchmark increments has positive activity on the ten selected functions. Budget zero from that restricted change in every row. The relink differences are a control on layout and differencing error. The last column changes the main unit instead. The methods and dicts treatments are described above. For spectral and collatz the main-unit edits include the same ownership rewrites and guards on entry and steps. The trial loses 655,437 and 78,980 Ir respectively. In spectral both f_spectral and f_entry increase in self by about 353,000. These units already have BELLA_COUNTS_HERE. Keep the existing paths. Only the typed dict helper has a separately supported opportunity in these rows.

For a much wider **sensitivity estimate**, exposure.tsv counts the same proxies across all library units and projection.tsv scales each isolated trial separately. Multiply its regex saving by sample opportunities in all library units divided by opportunities in the ten regex functions. The respective denominators for owners, saved, append, method and global are 168,037, 4,500, 5,209, 6,321 and 2,392. The append denominator includes more eligible-looking sites than the 4,212 patched calls. Same-file arity matches include targets without a compile-time hint or with defaults. The ownership proxy lacks exact lexical end counts, includes cold or ineligible forms and includes many cheap empty resets. Across the six targets this gives 13,771,242 Ir (1.29%) for existing-header ownership work. Scaling the header guards individually gives 738,612 saved-method, 531,521 append, 256,338 warmed method and −4,215 global Ir. No L2 work is assumed. The columns overlap. They are useful for ranking only. None justifies an all-library switch by itself.

## First implementation

**Start with the lexical end of a boxed temporary.** The slots experiment changes only the temporary declarations. No L2 change, parameter convention or extra pointer lifetime is involved. It used the existing Param as a scope guard with an initially empty Ref and an alias. For example, the original `Ref t1, t2;` becomes the following in the same scope.

```cpp
rt::Param owner1(Obj{}); Ref& t1 = owner1.ref();
rt::Param owner2(Obj{}); Ref& t2 = owner2.ref();
```

The owners still end in reverse order. A move still empties the Ref. The header's decref_here handles words, immortals, last releases and buffered or non-container survivors inline, falling through for candidate insertion and invalid counts. Do not promise this saving in main program units where BELLA_COUNTS_HERE already inlines Ref's own destructor. GNU size's text column for the two regex objects together rises from 1,337,705 to 1,371,996 bytes for slots (+2.56%). The moves variant actually shrinks it by 4,158 bytes. The share variant adds 120,511 and calls adds 30,054. The whole combined experiment takes 1,574,484 (+17.70%). These figures include read-only sections, not just instructions. This difference is a reason to measure code size and compile cost on a larger sample before broadening it.

1. Write **C-9-28** first, next free at this head. Use a typed owner with a labelled finaliser, two labelled children, weakref callbacks and a log. Force an exception evaluating argument two after method selection, then a normal handover and a raised call. Exercise empty and occupied slots in nested scopes, both outcomes of method lookup, observable replacement before displaced finalisation and a kept traceback whose last reference is cleared explicitly. Assert survival through a locals snapshot and release at its deletion. Use only deterministic event order and booleans. Run the pinned interpreter, record only this case and check the existing build first. Keep frame introspection and code mutation as separate stop tests.
2. Add a policy field to L4's checked inputs. Start with shown ordinary boxed functions of library units, no generator, inlined code, typed splice or persistent storage. Select one declaration action in Lower.block at exactly the Action("refs") position, including the late placement rule if later enabled. Reserve distinct auxiliary names in the unit allocator. Keep all Apply rows, aliases, jumps, clears, masks, lines, polls, Frame and Entry records unchanged. Register the optimization and obligation in the pass specification. The printer receives only the chosen declaration and names. For an initial comparison use an experimental unit filter on the two regex modules and report actual eligible symbols. Do not hardwire these names as a production policy. Test broader use separately. A default-on decision needs compilation and size data across the library, including units with no execution in these workloads.
3. Independently recover the ordered scope.refs tuple in validation/layout.py declarations. Have validation/body.py Cursor.block require the allowed declaration variant, exact position, exact integer kinds and item order in each scope and finally copy, with no substitution for a persistent field. Have validation/unit.py check the actual policy, names, aliases and frame tables. Verify no label can enter past construction and no guard outlives its declared scope. Plant wrong slot, reversed order, duplicate, hidden local, persistent owner, wrong side of a splice and unconditional variant under off. A debug guard can trace creation, physical owner, release kind and destructor order without holding an object. Compare traces with the off build. Existing scalar decref and model are the transition oracle. Any proposed change in collector behavior requires the reference model first.
4. Add `BELLA_TEMP_ENDS` to pipeline/build.py SWITCHES and SWITCH_NAMES, with a unique marker such as `b'inline temporary ends'` for on. Start off. Update _SWITCH_DEFAULTS explicitly because today it treats only check_layout_on as default-off. Keep both tuples in matching order and test _ways with each switch toggled alone and in combination with the layout check. Propagate it through unit input and all cache identities including annotation, prelude, library, staged and linked keys. Include unit policy in the lower key if it affects the emitted text. Build off → on → off in one cache and compare both outputs and selected text. Do not let the printer read the environment.
5. Keep a generated differential in pipeline/tests with its source template beside the module. Cross source kind (fast, cell, global, property, fresh value), receiver outcome (kept self or empty), argument index of failure (including none), exits (return, raise, break, continue, finally override), nested scope, old-value finaliser, snapshot and retained traceback. Include reentrant deletion, collector, a generator and typed-resume controls. Compare complete streams and exit against CPython and both builds with BELLA_CHECK_LAYOUT on. Test invalid records in validation/tests. Exercise test_views, test_bound, test_bound_hidden, test_plain_entries, test_layout_compiled, test_typed_methods, test_signals, test_traceback_entries, test_item_lifetime and test_delegation_lifetime. Run C-9 plus evaluation order and unwind C-2, lookup and calling C-3, collections C-6, exceptions, traceback and signals C-7 and imports C-8. Include C-3-107/108/118, C-7-75/76/107 and C-9-15 through 28.
6. Before edits save `make emitted-text PY=.venv/bin/python ARCHIVE=val/off.zip ACTION=save`. Replay with the new feature off, same checkout and settings. Require byte identity. Diff on against that archive, account for every changed declaration, save a separate on archive and check it with ACTION=check. Exercise annotation, staged, closed-library and main units separately because this gate omits them. Compare compile Ir, peak memory, text bytes, branch/call counts, whole and differenced Ir, and repeated interleaved wall times with off and on at one head. Run the six targets with output gates, all fourteen rows and the 96-pattern round. Leave the full corpus and large suites to integration.

### In sequence after that

**Inline explicit operations selectively.** Reuse the same Ref slot and original H.SHARE and H.RESET paths with inline count helpers. Exclude held drops. Inspect code growth, frame size and compiler placement of exceptional exits on individual hot functions before widening to every library and prelude unit. Keep the two switches independently testable so a change in optimizer inlining cannot masquerade as count elimination.

**Saved bound methods.** Add only the checked zero-explicit-argument, multiply held shape first. This bypasses actual work in invoke_method. Keep the exact fallback and add the saved-method sweep. Use a same-unit target hint from resolution as a candidate only. No guard can rely on the spelling of the variable. Require validation to find the named entry and its shape again.

**Native methods.** Isolate the exact dict.get and saved list.append descriptors behind audited runtime helpers. Retain the lookup and selected owner. If optimizing lookup too, validate the change in the attribute model independently, including subclass, exposed dict, hook and shadowing tests. Credit only the additional improvement versus an already guarded build.

**Store and return fusion.** Implement the ordered owner cuts before removing a physical operation. Start with exact adjacent transfers, reject any unknown or multiply entered span, compare checking-build ownership events, and keep only shapes that earn their code size. Quiet copy/pop is last. Its precondition is much stronger than a last-use count. Leave general global and warmed Python dispatch on their current entries unless a separate experiment removes a measured cost while retaining the complete ABI.

## Questions for the author

No new L2 rule, registered difference or calling convention is needed for the measured path. A106's put-aside borrow role and read-only parameter convention remain put aside. The 0.465% here is the effect of replacing code in ten functions while keeping the transferred parameter counts and caller locals. It measures a different intervention from the earlier 0.44% ceiling. Even the shortest last-argument interval ends at a call that can delete its own parameter. The negative control fails before the caller can inspect its still-live local.

* Would the author want a separate L2 proof for hidden comprehension accumulators if a later study can preserve all collector transitions? The two sites in sort and json account for 320,000 paid pairs. Even in that small sample, only 319,998 pass the post-load object predicate, and user code can run before the drop. A new exempt owner class or altered root-insertion rule is outside this design. No saving is assigned to it.
* Changing the ordinary entry ABI would require a decision separate from these guards. There is no case here for reopening either rejected convention. In the 4,500-call method example the existing binder costs tens of instructions, the frame is still required, and skipping general dispatch alone recovers little. The two existing entries already carry the transfer and cleanup information. Any new parameter role would also need a decision on its exception, traceback and reentrant lifetime. The experiment leaves all of them intact.
* A possible extension to functions using defaults or a mutable code object needs an explicit target invalidation contract if the policy is to bypass even semantically unused mutations. At this head writable defaults can be exercised, but assigning code and inspecting a traceback frame both stop by name. Do not infer new semantics from those stops. The narrow guards exclude populated defaults and check actual code and entry after evaluation. No new exception to the spec was assumed.

## Reproduction

Use a fresh measurement directory containing the scripts and guards with the W55 inputs beside it. Cached objects and manifests in data are per checkout. They are unsuitable for reuse at a different head. The Python scripts call slots.held before compiling, linking or profiling. Leave the slot free for the wrapper invocations themselves. Check free disk before each leg. Run in repository root.

```sh
df -h .
.venv/bin/python val/wmake.py targets-compiled PY=.venv/bin/python
df -h .
bash val/w67/start.sh
df -h .
bash val/w67/next.sh
df -h .
bash val/w67/sweep.sh
.venv/bin/python val/w67/check.py
.venv/bin/python val/w67/inventory.py
```

start.sh runs CPython on witness.py and val/wbuild.py with the oracle off for the untyped probe. study.py calls pipeline.build.build with keep for the main source and records the exact objects and runtime archive at link-key construction. It also records the input text and flags at _object, plus generated prelude inputs. It uses val/w55/scripts/work.py directly and the original drivers in the target directory. The price and parts scripts use the W55 profile_ir decoder. On a fresh campaign the stock part of next.sh is redundant after a successful start.sh. It allows restarting from a missing general or target profile.

trials.py specifies the hand-selected substitutions. The unified patches and guards.hpp are the reviewable edits. Only the main probe or row unit, or the two regex units, are replaced. Recompile through _compile with the captured original -O1 options, local include directory and -g. Keep link order, archive bracketing and program flags. Link with debug information for address mapping. For work, rows and general the untouched debug rebuilds have byte-identical linked .text to stock by objcopy. Use valgrind --tool=callgrind --vgdb=no, with --dump-instr=yes outside the targets. The counter build uses another binary with an instrumented prelude archive. Never profile this binary as the optimized result. The per-label .cnt, .cg, .lines, .symbols, .edges, outputs and link inputs remain under data. measure.tsv has matched comparisons. parts.py checks the individual symbol totals against the full Callgrind summaries.

All experiment edits are in the worker directory. Stock builds also populate the normal build cache. The replay scripts use a 70 GB disk guard. Run tables.py against a copy of this design with the named table boundaries in place. The original run also compared preview text to kept text, with the three .preview files retained as optional regression checks. Debug patches are intentionally empty. The small probes are diagnostic programs with CPython references, not proposed conformance recordings.
