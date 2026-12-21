# Review of PLAN-b at 7f8853d

Programs and transcripts are in val/. For each stem, .pyout is CPython 3.15.2, .out is this checkout compiled with float words, .pyerr and .err are diagnostics, .pystatus and .status are exit codes. Commands use bash val/run.sh with the stems. Predictions about the draft are from source inspection. No proposed fast path is built here. Short filenames below refer to runtime/include/bella/ and runtime/src/.

## 1. Attribute sites

First result from d_sites.py, CPython stdout lines 10–13. A non-data descriptor on Base is shadowed by Child's x. Adding `__set__` to D alone changes both sites, then removing it reveals the untouched old value.

```
10 11
intercept 12
333 333
11 13
```

A receiver version alone fails. With it alone the middle pair would print 11 12 without the intercept. The draft's found_version == NO_VERSION excludes the entry, provided "same way" includes this test on stores. See object.hpp:2638–66,2685–90,2702–10,3020–44. A changeable found object without a version gets no entry.

### Other sites and guards

* d_sites.py lines 21–52, stdout 1–9. A base value surfaces after deletion (90 5). A base hook answers a miss (missing/x 7), the setter stores ('via', 8), and a property wins and blocks a write. Removing it uncovers ('via', 8). Class and base mutation are covered by invalidation. Versions are process-wide, non-repeating, issued recursively to subclasses. An arbitrary MRO and counter exhaustion can mean **no** version. Keep Site::find's exclusion of zero, valid entry and name tests, even for equal layouts (object.hpp:1348–66,1602–18,2505–46). Use the actual class, never the Python value of `__class__`.
* d_sites.py stdout 14–21. The same object loses x, then prints absent 15 and ['y', 'x']. Editing the materialised mapping gives 16 17, replacement gives 18 19 and leaves the first mapping at 17, deletion gives absent 20 and {'x': 20}. These do **not** change the class version. The draft's nonempty cell guard matters on both paths. expose_dict migrates and clears the promoted cells, including before replacement or deletion. Thus a still-set promoted cell excludes these normal transitions today (object.hpp:2586–92,2891–95,3171–3209,3236–45). Keep the explicit exposed check for Field and both flags for StoreField as at 2722–26 and 3044, or prove that invariant. A slot survives exposure. Never extend a raw store to an empty cell. It must handle first insertion, key capacity, order and a dropped dict (2937–55,2980–88). Just filling the cell after deletion can lose x from vars().
* d_sites.py stdout 22–43. The class object prints meta meta, mixed instances go through 1 100 … 88 107, back through 107 108 … 100 115. The fifth distinct installed entry clears the vector and disables learning. Check for an empty vector before indexing. A first-entry-only miss can still use today's search. The int subclass and class object cannot pass Kind::Instance (runtime.hpp:606,1666–85,1707, ops.cpp:1321–34,1460–94,1683–1711). Keep the site per occurrence and operation. An entry learned through the ordinary route certifies the class-specific checks that precede learning. Never seed from another route. The repeated slot tail, after the many classes, gives 22 23, missing/x 24, missing/x 25, slot property 222, base slot 25.
* d_reenter.py uses a fresh site for the slot case. Its first nine lines are 1 1 / 1 / 1 / none / 4 / 2 2 / 5 / 4 / 4. A dict entry cannot override a slot. An unset slot must still try the hook. A member filed as x but naming y must use y, and changing `__slots__` as an ordinary class attribute does not reallocate storage. The learning rule already excludes aliases and members hidden behind a repeated declaration (object.hpp:1854–95,2481–94,2669–81,2717–26,2780–2810). Preserve the distinction between Slot, State and Field.
* d_reenter.py then gives 1 / drop 88 / 111 111 / 88 44. Releasing the old field re-enters the same sites and adds a property. Hold the new value and exchange before decref, with no later use of the entry or retry. A miss learns against the pre-store version. The last rows give 45 / probe x / 71 / probe x / probe x / 72 / 88 / 89. Exactly three key comparisons in the exposed mapping, none on its still-inline peer. See object.hpp:2601–26,2816–38,2941–55,3037–65. Keep the checking-mode bypass and hit accounting.
* d_stops.py uses the same warmed read/write with either class reassignment (CPython 2 / Q 3 / 88) or an override (argument override, 2 / P 99 / 99). types.cpp:540–42,688–704,1833–35 mark these as later features. When enabled, changing class must also reconcile layout and storage with **already warmed entries for the destination**. An override must prevent generic learning through that site. A version match by itself says nothing about either obligation.

**Verdict for (a)**. No counterexample to the full restrictive read and overwrite guards on the ordinary transitions above. Keep the storage checks and slow entry rules explicit. Class version alone is insufficient.

## 2. Branch, range, sum

The following row numbers are in d_loops.pyout.

### Branch (d_loops.py:3–54)

Rows 1–11 give masks 61,61,66,61,66,61,61,20,61,20,20. The first two also call tail once apiece. **Holds for the two homogeneous pairs in order.** Use its six in_order cases directly, only where the result is consumed as a condition, and keep the fallback's comparison and truth conversion once apiece. Preserve middle operand ownership and short circuiting. runtime.hpp:1495–98,1520–24,1601–22, ops.cpp:818–63,881–90, float.cpp:593–610.

If "both sides are immediate ints or floats in the word" permits each tag independently, converting both to double **fails**. `2**62`−1 and −`2**62`+1 both fit the immediate, but round to the other operand in rows 1 and 2. A double comparison gives 66 and skips tail. Retain the exact mixed comparison. Positive `2**62`, −0.0, NaN, bools and subclasses miss the same-tag tests. Do not rewrite not (a >= b) to a < b for NaN. Rows 10–11 show three alternating method/truth pairs per subclass, no tail, including the reflected method on the right subclass. No speculative truth test on a generic result.

### Iterator (d_loops.py:56–92)

Rows 12–18 cross both immediate limits, then include −2 and 4611686018427387901 in the same progression from −`2**63`. The fourth term fits int64 while the product of index and step does not. The long cases include `2**90` bounds and a −`2**89` step, break [5, 7, 9] 9 and end []. Rows 19–30 include pair 0 1 / pair 2 3 / pair 4 5 / left -2 on a rebound range returning an aliased iterator, a similar odd-length run starting at `2**124`, and pair 42 0 / pair 43 1 / left 2 from a list subclass. Actual subclassing of range raises TypeError (range final).

**Holds for a literal inlining of RangeIt.** Evaluate the callable, arguments, result and iter normally. Kind::Iterator alone also includes LongRangeIt and list iterators. Test the discriminant and live sequence. Read the actual position each time, compare with length, do the unsigned arithmetic, increment that position once before handing over the item, and use int_from_i64. Preserve end and the loop's original cleanup and else edges. A private induction variable misses the alias advances, and a raw immediate loses values in rows 12–13. Leave the long iterator's changing three objects alone. runtime.hpp:152–62,1495–96,1713, ops.cpp:2152,2205–08,2225–33,2354–67,2467–81, bigint.cpp:889–909,1021–37.

### List sum (d_loops.py:94–141)

Rows 31–35 give grow 107, shift 40, replace 57, cut released, cut 7. A saved original length misses the appended 100 (7 instead of 107). A snapshot still takes the 9 after Shift replaces the list (49 instead of 40 or 57). Cut clears even its own last list reference. Rows 36–45 give int 2, int 1267650600237452773533557981184, float 1.0, float nan, complex (4+2j), float 3.5, bool True, int 85, start 59 and overflow. A simple double accumulator gives 0.0 on the cancellation row. Reading the subclass's stored items gives 5. Even the start object's first addition can replace the list.

**Needs a live index and ownership rule.** is_exact_list (runtime.hpp:613) excludes Alt, but admits all mutating rows. Substitute only the next-item operation in iterating.cpp:119–258. Keep the list alive, check its current length and fetch anew at each increasing index as ops.cpp:2240–46 does. Obtain a strong item reference before general addition, release result then item on both exits, and never carry a vector pointer across a possible callback, including decref. A borrowed scalar run must hand over at the exact next unconsumed index, without replay or restarting the accumulator stages. Retain the existing integer overflow, compensated float and complex transitions, start handling and generic add. These programs refute shortcuts beyond that substitution. In-place access itself need not change any answer.

## 3. Design B point 4

**Fails on release during a store.** d_observe.py:3–26 uses a static special method. `Trigger.__del__` is the bound next method of iter(locals, Sink()). There is no intervening user Python frame when it calls locals. The sentinel's equality method receives the snapshot after it has already been taken. This is a synchronous, acyclic last release in a running function, independent of collection, signals and traceback access.

```
at drop 9.0 8.0 False
after 9.0 8.0 10.0
at drop 33.0 32.0 True
after 33.0 32.0 34.0
at drop 0.0 32.0 True
```

At line 20 both x and y satisfy the loop selector. The previous x is an arbitrary object in the boxed state. The loop step precedes y's multiply. Nothing between it and the assignment requires publication by point 4. Clearing x's box can call the observer **inside the store**. Leaving y at the previous step gives 2.0 instead of 8.0 on the first observation. Leaving the old x in a second owning frame slot defers death, which also breaks the contract. Publishing just before the store is insufficient. Secure the RHS, detach the old owner, install and publish the new x and every other dirty binding, then drop the old owner. Use one canonical owner or account for every duplicate. The next local must still be absent on turn one. Restrict cheap stores to old values proved safe to release, or implement that ordering for the transition. A verified scalar load alone has no such release.

Source path: object.hpp:488–97 swaps before destruction, 3546–74 calls the finalizer. call.cpp:4158–89 binds and invokes with zero arguments. runtime/prelude/iterating.py:60–71 calls then compares. runtime.hpp:1022–36,1049–66 leaves the current frame in place for hidden prelude code. call.cpp:946–99 reads the current slots and cells.

**Fails on exceptional cleanup even with only exact floats in the affected local.** d_observe.py:53–74 keeps a Trigger as the first pending tuple operand. Later operands store through assignment expressions. Division or conversion raises before the tuple exists. The pending operand dies on the way out. Lines 10–15 of CPython output are

```
at drop 3.0 1.5 False
tuple ZeroDivisionError
at drop 3.0 1.5 False
tuple OverflowError
at drop 7.0 None False
escaped
```

The last case removes the local handler and the mixed arithmetic. After Trigger() there is just a float addition, copying its result to x, a load and division by literal zero. A slot last published at the call says 1.0 instead of 7.0. No next body operation is reached. The division must publish on its failing arm **before unwinding destroys temporaries**, or conservatively before any throwing numeric step with observable cleanup. A catch outside the temporary scope is too late. Keep the pre-store state for a failed RHS. The handlers at 28–40 print caught ZeroDivisionError 2.0 4.0 and caught OverflowError 2.0 4.0. A normal handler call alone can mask the earlier stale state.

See float.cpp:556–64, bigint.cpp:330–45, pipeline/backend/cpp.py:7–12,515–31, runtime.hpp:1074–82,1106–13 and core.cpp:1642–56,1670–1710. A frame's values may also be taken on exit. call.cpp:3220–64 can consult running or retained slots for suggestions. Opaque frame attributes do not prove dead slots unobservable. I found no need for a callback inside the floating-point instruction itself.

**Shared cells require invalidation too.** d_observe.py:42–51 prints cell 6.0 8.0 8.0 8.0 then cell 16.0 18.0 18.0 18.0. Even perfect publication before advance() does not update a cached double after its nonlocal write. A stale read would give 6.0 and could start the next turn at 12.0. Keep cell/free variables on load_deref/store_deref (call.cpp:500–20, pipeline/backend/cpp.py:1391–95,1418–19), or publish into the actual cell and invalidate across re-entry, including release. This applies if point 7 includes cell variables.

**A traceback consumer outside the list in point 4.** d_observe.py:76–91 gives the division's traceback to a NameError after late has exited. No pending finalizer here. The public traceback.format_exception reads both a name first bound after the loop step and the new type of self. CPython's last two lines are

```
NameError: missing. Did you mean: 'mass_flux'?
NameError: missing. Did you mean: 'self.hex'?
```

A stale frame containing only the old string self loses both suggestions. This uses neither direct tb_frame access nor the default uncaught report. See runtime/replaced/traceback.py:138–72 and the retained-values path above. A division that throws must make the right bindings available even if it has no local handler and no pending user object to drop.

## 4. Design B points 2 and 5

**Fails if a store is a new definition as written.** Distinguish the dynamic creation of a Python float from binding an existing value. A double by itself carries no information about which occurred. A hit on an exact float proves a representation, not permission to discard an incoming object. See object.hpp:107–21,488–97, runtime.hpp:1209–15,1338–41,1554–68, float.cpp:502–08,557–64,612 and pipeline/backend/cpp.py:261–68. A load shares. A non-fitting arithmetic result allocates. The constant table owns a reference independently of local assignments.

* d_origin.py:6–16,67–68. For each of NaN, infinity, negative zero and 1e-300, saved identities against the argument are [False, True, False, True, False, True] and returned True. The NaN set size is 4, the others 1. The very same x alternates a fresh product and a table load through an argument and return. Reboxing the three loads gives six NaNs and a different return. Keeping those stores in the object state is valid. In particular do not empty the box just because a checked subscript or call returned an exact float.
* Lines 18–26. multiple [2, 2, 2] 6. A single computed NaN fans out through two stores, tuple capture, copy and call. Overwriting x with a new product must not change its aliases. Boxing separately for the two destinations gives at least three set entries per row. Share one result owner from the RHS before its first split, including when neither target has a box yet.
* Lines 28–39. constants 1 True True. The compiler folds 1e309 - 1e309 to a NaN constant. This is the same source expression shape as the runtime subtraction in multiple, with **one** object across turns. Three fresh boxes give three set entries even though no variable-to-variable copy occurs. Reuse the actual folded constant. Infinity and negative zero are additional checks. The NaN cardinalities are independent of D-03 and raw hash values.
* Lines 41–57,71–76. closure 3 2 True and suspend True 6 1. The cell must hold the same object seen by the list, including after return. Two yields straddling a suspension share, and the product is fresh. Keep generator exclusion as proposed. Future support requires persistent owners and restored state on resume (runtime.hpp:1067–81, core.cpp:1693–1710, pipeline/backend/cpp.py:675–99).
* Lines 59–65,77. target 4 3. The loop target receives the same NaN three times and a new product each turn. Reboxing each target gives 6 0. Interning arithmetic results by bits collapses three distinct products. Do neither.

A simple rule is to retain an existing non-word owner whenever decoding it, and permit an empty box only for a fresh single-owner computation or a word. Once materialised, the box is authoritative for that value even across assignment, control-flow joins, frame publication and repeated escapes. Arithmetic creates a fresh value on each successful dynamic evaluation. No additional issue found with the two-state choice if those ownership and observation rules hold.

## 5. Order and measurement

Put (a2) explicitly into section 3 after (a), before selecting (c). Run (a) reads, overwrites, then both, then measure each (a2) change independently and cumulatively. Start with homogeneous comparison fusion, then the exact short range iterator, then a live-index sum. Use the same built compiler settings and packed floats throughout. Repeat correctness checks against 3.15.2, including these programs and lockstep cases, before timing. Require actual fast hits and misses per case in an instrumented build, including checking-mode fallbacks and sites going megamorphic.

The following are sensitivity calculations from PLAN-b lines 9–21 and 42, **not measured times**. Instruction shares include startup and are not time shares. If they tracked time perfectly,

* Removing the entire 47% attribute cost takes nbody from 74 to 39.2 ms, still above 34. At the proposed 1.5× it takes 49.3 ms. Getting to 34 from there by changing only the original 26% arithmetic requires saving about 80% of that arithmetic time, roughly a fivefold speedup of that part including publication. Reprofile before assuming this is attainable.
* Removing all 11% range stepping alone takes matmul from 10.3 to 9.2 ms against 6.9. Measure the residual inner product and list loads. Removing all 19% of sieve's sum would bound that gain around 1.23×. Sieve is a useful control for (c).
* Mandel at 44 versus 55 already wins. If the goal is half, 27.5 requires saving 16.5 of the estimated 35.2 ms arithmetic, about 47%. The prototype alone does not measure that with actual guards, owners, backedges and exception handling. Spectral's call costs are a poor justification for (c).

Use paired interleaved release runs on a quiet host with warmup, several seeds/layouts, fixed inputs, medians and spread against both CPython and the previous step. Separate startup/imports from hot work. Include the six targets and both sets of seven rows, and code size per generated unit, cold build time and linked size. Record cycles, instructions, branches and misses, first-entry hit rates, fallback reasons, range kinds, list lengths and stage transitions. Confirm work with complete small results and exact float checks, not just a rounded checksum.

Before full design B, count **executed** eligible operations between publication points after (a2), dirty slots per point, repeated publications without changes, non-word allocations and shares, type transitions, calls and spill traffic. Include attribute-heavy loops, occasional int/subclass misses, mixed loads and a tight arithmetic control. Compare a restricted private-float prototype with current general code on the same loops. Proceed only for a remaining material gap to the chosen goal and a reproducible net win including synchronization, with no material target regression. If a shorter general change such as eliminating proved redundant reference traffic accounts for most of the residual, measure it first.

## Differential results on HEAD

* d_sites matched all 43 lines, both status 0. d_sites.cpp:915,990 show the same emitted read and store sites reused. d_stops and d_stops_hook both printed 2 and stopped by name with status 70 on the requested assignment. The latter is the same compiled executable run from val with argument override, also used with the CPython script. Both CPython runs exited 0. These are excluded cases.
* d_loops exited 0 on both. All range and sum rows matched. See d_loops.cpp:1457–62 for the ordinary iteration path. Comparison rows 1–9 matched. **Existing defect on rows 10–11**. CPython prints ['left', 'truth', 'left', 'truth', 'left', 'truth'] and Bella prints ['left', 'truth', 'left', 'truth', 'truth', 'left', 'truth']. The reflected right row gains the same extra truth. d_loops.cpp:1304–19 truth-tests the first result of the chain, preserves that object on the false arm and tests it again for the if. runtime.hpp:1520–22 calls truth on a non-bool each time, invoking user code (ops.cpp:868–90). This is in compiled code today. The proposed same-tag branch shortcut misses the subclasses, so “anything else as today” would leave this bug in place.
* d_origin matched all 13 lines, both status 0. d_origin.cpp:113–26,812–17 shares the same constant references every trip. Lines 598–608 use a single subtraction and share through a synthetic local. Line 968 stores into the cell.
* d_reenter matched all 21 lines, both status 0. d_reenter.cpp:491,549 are the two sites.
* d_observe matched all 17 lines, both status 0. d_observe.cpp:603–17 stores y then x then later. At 1114–22 the frame guard precedes the temporary declarations, so t3 holding Trigger at 1139–47 is destroyed before that guard when division throws. Lines 1219–29 bind mass_flux and self with no intervening call to user code before the failure. The point 4 counterexamples therefore depend on exactly the stale state the draft would allow.
* d_branch.py:3–36 isolates the existing extra test and turns it into a wrong branch. Status 0 on both. Each comparison returns a fresh object false on its first test and true on its second. Neither reaches side(). Here each slash separates output lines.

| Expression | CPython 3.15.2 | Bella at HEAD | d_branch.cpp |
| --- | --- | --- | --- |
| if chain | truth 1 / skipped | truth 1 / truth 2 / taken | 488–504 |
| while chain | truth 1 / empty | truth 1 / truth 2 / body | 519–535 |
| if not chain | truth 1 / negative | truth 1 / truth 2 | 554–574 |
| assign chain then test saved | truth 1 / truth 2 / saved true | same | 581–600 |

For a chain used directly as a condition, branch to the false continuation after the first failed truth check. Keep the actual comparison result when the expression produces a value. The saved row shows why converting every chain to bool would be another error. This is a compiled output discrepancy independent of the draft, with no matching registered exception found.

All seven programs pass `.venv/bin/mypy --strict --disallow-any-explicit val/d_*.py`. All completed comparisons except the two explicit later-feature stops had empty stderr. The report distinguishes predicted differences from measured ones. There is no fast-path instrumentation in this checkout.

## Verdict

Proceed with (a) under the full guards. A receiver version alone misses descriptor changes and per-instance storage state. Put (a2) next, preserving homogeneous comparison guards, actual iterator state and live list semantics. Fix the existing chained-condition bug independently. The proposed scalar branch path would leave it on fallback.

Revise design B before implementation. Publish committed bindings before any potentially observable release, including a machine store's old owner, and on failing numeric edges before unwinding or retaining the frame. Exclude shared cells or invalidate on re-entry. Keep one owner per created value across captures and copies. A store of a checked float or a folded constant is not evidence of fresh allocation. Decide the scope of (c) from the residual profiles and a prototype that pays these costs.
