# Worker 23 — doubles in machine locals

Scope limited to local experiments on typed2 and a design proposal. No compiler, runtime, specification or expectations changed. Read CLAUDE.md first. Nightly lookup not run (no network). `.venv/bin/python -m nuitka --version` returned No module named nuitka. Nuitka timings and make bench not run.

## Initial checks

Worktree HEAD 17cb0cb. Python-only preview used pipeline.build.to_cpp with oracle.program_types while the typed build waited. Read A72, A74 and the A74 log row, Questions 96–98, phase 2.5 in TODO, design and typed-slice, D-03 and D-24–26, L2 §5, bound and views, L3 and L4 lowering. Today's input has a nested while inside two ranges, and two nested ranges in the pair force calculation. No typed-body entry or top-level typed range region covers either inner loop. In nbody all four float locals are killed before first use each pair. A live-in test on those four without an Unset case would miss the first pair and could miss the entire run.

The pre-implementation test `.venv/bin/python val/b23/check.py` (CPython reference) returned mandel (4954, 377698), nbody [0.014386564, -5.36984271, -2.602937478, 18.039932776, 20.739970176], spectral 33.037901321 and matmul 564571.0. All measurements check those fields against a fresh reference run. No other rows selected.

## What is being measured

`val/b23/patch.py` spells the hand edits by line number in the emitted C++. No alternate loop or call protocol. Compare with `val/typed2-b23.cpp` lines 540–586 and 868–956. Each arm has the same Python operations, source order, CPython line marks, branch exits, generic integer work, attribute sites, counted-range state and BELLA_LOOK. Fixed fitting constants use their literal doubles (K_17, K_23, K_50, K_51). The entry guard admits only float words in live inputs and word or Unset in dead destinations. No read is manufactured for a dead local. The old value at each fast store therefore has no count. Ref::release clears it and assignment installs a stolen word, with no possible call between. No other previous owner may use that sequence.

* Mandel caches cr, ci, zr, zi at while entry and defines zr2, zi2 in the loop. Each of eight results, including intermediate products and the sum for the comparison, must pass Obj::float_fits before its next use. The original code still compares and increments n. A slow edge disables this fast path until next pixel, restores any live word temporaries and continues at that very operation in the ordinary loop. The labels only leave the scope of plain doubles, with no entry into another loop or past an initialisation.
* Nbody checks dx, dy, d2, mag at j-loop entry. None is live in. Each gets a double at its defining operation. Attribute reads still run in pairs, their results checked in their existing owners, with the original releases on miss. A failed operation continues as in mandel, through the remaining pairs of that j loop. Four velocity stores still use setattr with a word or the original protocol result. Power uses rt::pow_plain with a positive fitting base and 0.5, preserving pow and its error conditions. Zero divisor goes to the ordinary division. No substitution of sqrt. The separate body-position loop is unchanged.
* i publishes immediately. ii publishes completed stores before a slow operation, the integer increment, a break, a getter, a call of pow_plain or the next attribute operation. It combines only dy and d2 in nbody. No intervening word-only operation can call Python, drop a heap owner, allocate or raise on its success edge. iii deliberately allows stale slots across possible observers, only restoring them on exit or a miss. It measures the opportunity and is unsound. On ordinary full iterations i and ii both have four publications per loop body in both programs. Mandel's escape has two. Neither has a redundant binding to coalesce across the backedge under this rule.

The standalone CPython probe observed `drop 9.0 8.0 False` from the overwrite and `drop 7.0 8.0 False` before the division handler, then `caught 7.0 8.0 10.0`. It also predicts a real range miss in mandel, 61 negative zero products at operation five, 389,319 fast starts out of 391,944 and 3,043,244 fast result checks. These are counts from running the original formulas in CPython with the representation predicate, independent of Callgrind.

## Candidate design for decision

### Scope and representation

Keep L2 semantics, binding and the frame ABI. A slot remains the canonical owner. A double is a copy of the exact bits of a fitting float, never the only owner of an existing heap object. An expression result may stay in a double as long as it is known to fit. Skip when float words are disabled. The oracle's inferred float, a parameter annotation or a loop of float operations is a profitability hint. None establishes a representation. Restrict to ordinary fast locals of nonsuspending functions, excluding hidden stack slots, parameters captured in cells, all cells/free variables, globals, mapping names and every load whose lifetime/consumption is unmodelled. Initially decline enclosing exception regions and jumps into the proposed area. Leave a declined specialisation on today's path.

Prove bound separately at the actual load. L2 bound intersects incoming sets through joins and the backedge, accounts for deletes, zero trips and exceptional cleanup. It does not prove a type. Views proves a particular load borrows until a plain use and release in the same list with no intervening rebind. It proves neither invariance over a turn nor that a slot cannot be observed. Retain the checked load at its line on a possible unbound read. No hoist that raises earlier. A nonthrowing test on the raw slot may simply decline. Keep a value already loaded as a snapshot across a later walrus, never substitute a re-read. Start with bound, view-eligible fast reads and known dead/empty temporaries. Calls that consume values still take their own references.

On entry check each live-in with is_float_word, unpack once. For destinations first defined inside, prove old word or Unset separately or use an ordinary replacing store. Begin without a double for a dead-in. Read the actual constant-table entry unless a fitting literal and its bits are proved. At each join keep a cache fact only where every incoming path supplies a current double for that binding. Recompute to a fixed point including first entry, zero trips, continue, normal turn, break and exception edges. A deletion, unproved write, target reuse, unpack, move, handler cleanup or stale origin kills it. Never fabricate a value at a join. An int in a float annotation, True, None, a float subclass and even an exact heap float all miss. With `x = 0` then `x = x + 0.5`, run the first addition through the existing mixed path and guard its result if starting a later region. No conversion on assignment. Preserve bool/subclass dispatch, mixed comparisons and the order of large-int conversion exceptions.

### Operations, lifetime and control flow

Use one loop nest. Keep the general emitter's ownership, iteration and exits. Model a sequence of guarded arithmetic statements inside it, plus an optional loop-carried cache. The existing typed-body pass retries non-int stores as objects, uses entry guards for selected int parameters and range certificates for counters. Its top-level range region hands off the already loaded range on a guard miss. That does not implement a nested continuation. Do not copy its goto into an inner loop. In particular retain the actual iterator or the existing counted range's on, at, step and left, captured bounds, loop flags and holds. No reconstruction from a visible target or a repeated lookup. The prototype's forward labels refer only to predeclared temporaries in the same iteration. Prefer structured local alternatives for production.

* Begin with exact word/word +, -, *, / and homogeneous comparisons. Binary64, source order, no reassociation, no contraction or excess precision. Check the divisor before division. Test **every** numeric result with Obj::float_fits before subsequent use. +0 fits, -0 does not. The positive lower endpoint 2^-255 is excluded, its negative fits, and magnitude 2^257 is excluded. Thus 1e-320, 1e300, infinities and all NaNs stay boxed. Two finite fitting inputs need not produce a fitting result. Start power on the existing path unless the precise rt::pow_plain guards and slow path are carried too.
* Guard operands after evaluating them once, in order, at the instruction line. Keep each getter, call result or subscription in its real owner until the guard, with its normal release order on success and exception. On a type miss run the original operation, including inplace/reflected dispatch, on those owners. On a failed pure arithmetic check restore live fitting operands to their exact physical temporary slots, then take that operation's existing fallback. No replay of a store, side effect or next. No speculative overwrite of the failed RHS's destination. Allocate a non-word result once through the protocol, respecting errors and the original frame.line. Disable the cache until a fresh entry proof. Retain the general continuation even if nothing else in the loop can be specialised.
* In i, at each successful Store install the packed value immediately. A word has no count. For an unknown old owner secure RHS, exchange and install first, invalidate stale facts and only then decref the displaced owner. No duplicate owning cache. In ii, a dirty value would require proof of no reader, heap release, allocating/throwing operation, signal check or call until publication, on **all** paths. Only previously empty/word slots may go dirty. Publish before a potentially observing operation, including its exceptional edge before any temporary is destroyed. At a potentially finalising store publish prior bindings and install the new one before the drop. A catch after C++ unwinding is too late. Reject unknown effects. A74's sentinel, pending tuple, late traceback suggestions and shared-cell cases are minimal tests. A72's aliased locals(), vars() and dir() rule out any spelling-based filter.
* Calls see all prior stores. Do not carry unproved external inputs or cells through re-entry. A private fast binding with no writer can survive an observing call under E-02 and the snapshot rule, as in the prototype. Otherwise invalidate and guard again. On a throw the slots already describe the pre-failing-instruction state, including absent locals. Use the existing releases, traceback capture, handler and finally paths. A break skips else, an EndLoop takes it, and continue keeps the holds. Preserve the backedge look after cleanup, never on first entry, and the extra backward-break look where Break.looks requires it. Exit through existing return protection, hold releases inner first, and mark returning only after throwing work. Decline generators, yield, yield-from and coroutines. Future support requires canonical persistent slots through suspension, throw and close, then re-guard on resume.
* Exact fidelity keeps every existing BELLA_LOOK (including entry), with a handler's opaque frame under E-02. It can run a handler, collect, trigger finalisers or raise. Lean removes generated looks and passes None to a handler at the runtime's remaining looks (D-24). D-25 records timing differences, D-26 concerns sigtimedwait's timeout only. None licenses a new delayed observation. Use the same slot invariant in both builds.
* A store binds a value. It creates no new identity. Copy the very same word or share/move the existing counted object. A freshly computed non-word has a single owner before fan-out, including a NaN shared by two stores, captured and yielded values and aliases returned by calls. Repeated constant loads use the module's actual object, including folded NaNs. Never intern heap results by bits. For y = x, x is y and id equality hold. Independent equal fitting results can share the same identity in Bella (Obj equality by word, id from word, D-01/D-03 and spec §2). CPython's probe found a separate product for 1.25, 0.0 and each tested heap case. The registered identity allowance does not cover changed other observables such as NaN set cardinality. The fast path needs no new identity exception.

### Checking proposed lowering

Propose a separately switchable pass after checked lifetimes, views and bound, emitting a side plan keyed by code, nested statement path, operation index and before/after phase. The original L2 remains executable. One option is checked L3 regions for plain arithmetic spans with a loop cache descriptor and structured L4 alternatives, inserted at the general loop's location. No raw C++ escape. The side plan is not a new L2 semantic rule. Register PassSpec with required facts, produced checked plan, obligations for ownership, numerical exactness, exception/line and edge equivalence, termination by finite intersection, and actual test evidence. Suggested opt-in BELLA_DOUBLE_LOCALS=on, default off until reviewed. Include it in SWITCHES and every lowering, unit, prelude, library and link key. Require float words and disable on unmodelled settings. Keep the off build as a control.

For each eliminated check emit a certificate containing the original instruction and operand occurrences, selected slots and binding versions, live-in guards or fitting constants, predecessor facts including loop edges, each operation's exact signature and fit/zero checks, temporary owners and moves, lifetime and line events, publication points, and the complete live map and next instruction on every miss/exit. For ii include dirty sets and the effect proof up to every publication. A separate validation/ checker reconstructs the CFG and liveness from checked source, walks reaching definitions backwards for each substituted load, then verifies by forward transfer every edge and dominance of guard, binding and successful result check. Recompute the allowlist of pure operations, alias/escape facts, release order, slot mappings and effect boundaries. Match the slow continuation against the original suffix, including consumed vs borrowed operands and live hidden state. An integer RangeCertificate is insufficient for signed zero or exponent bits. Keep runtime fit checks. Reject UNKNOWN or REFUTED, returning to today's lowering.

Have wf2 retain its independent binding/view checks. Extend the lower checker to require initialisation on every predecessor, no stale double or moved owner, exact typed call effects, no crossing a declaration/handler, exactly one continuation at the claimed phase, merged cache validity, line and owner state on every normal, break, continue, exception and miss edge. wf4's existing label membership alone is insufficient. Verify against actual output structure, independently of selection. Plant one invalid certificate per rule, including omitted fit, stale walrus read, repeated getter and dirty exception edge.

With the plan attached, eval2 can shadow the original boxed execution, recording bound bits, origin and exact binary64 bits per live cache. Check the real type and fit before each substitution, compare results bitwise (including zero sign), check publication against the actual frame at every store for i and every observer/exit for ii, compare owner identities for heap aliases, and verify miss point, live temporaries and release events. Never execute a user operation twice. Keep the first violation outside program exception handling as for BrokenView/BrokenBound. Run forced hit/miss and switch-off comparisons on CPython, eval2 and C++ with unbound/zero trips, nested ranges, negative steps, aliases/finalisers, exceptions, traceback suggestions, signals, subclass hooks, cells, non-words, repeated assignment, cancellation sensitive to FMA and fan-out. Check generated code size, cold cost and target effects before enabling.

## Baseline cost

Local x86-64, CPython 3.15.2, distro g++ 16.2.1, exact fidelity, oracle and float words on. Development measurements on a shared machine, outside the pinned GCC image. Valgrind 3.28.1 Callgrind Ir, serial, REPS=1. Collection toggled at f_ROW entry and exit, so the whole function and its callees count once without interpreter startup, imports, timer, driver or printing. Each result matched CPython. Unit source from the Python preview matched the wbuild output byte for byte.

| Row | Row Ir | Successful body entries | Inner Ir per entry | Outside Ir per entry |
|---|---:|---:|---:|---:|
| mandel | 185,600,028 | 391,944 | 460.89 | 12.65 |
| nbody | 162,814,392 | 60,000 | 2,228.18 | 485.39 |
| spectral | 25,302,925 | 39,200 | 642.09 | 3.40 |
| matmul | 42,409,240 | 110,592 | 270.89 | 112.58 |

Mandel counts 377,698 updates and 19,200 − 4,954 escapes. Nbody counts 6,000 × 10 pairs. Spectral combines both j loops, 8 × 70², including entry. Matmul counts 48³ k steps. Last tests, end cleanup and backedges are amortised. Outside includes other loops, e.g. advancing positions in nbody and constructing matrices. Matmul's first two comprehensions alone cost 5.814M and 5.805M.

| Inner Ir per entry | mandel | nbody | spectral | matmul |
|---|---:|---:|---:|---:|
| FP arithmetic and conversion | 7.82 | 19 | 4 | 2 |
| Power guards and pow_plain including libm | 0 | 179.01 | 0 | 0 |
| Zero-divisor guard | 0 | 4 | 4 | 0 |
| Small-int test in numeric dispatch | 17.64 | 41 | 6 | 4 |
| Float tag test | 63.55 | 152 | 27 | 16 |
| Word to double | 163.57 | 442 | 57.93 | 39.41 |
| Result fit | 77.93 | 208 | 30 | 19.42 |
| Double to word after fit | 30.38 | 89 | 13 | 7.83 |
| Float slot loads including old destinations | 13.71 | 16 | 2 | 2 |
| Float slot stores | 3.93 | 4 | 1 | 1 |
| Other slot loads / stores | 2.94 / 0.96 | 20 / 2 | 12 / 3 | 6 / 1 |
| Reference checks and counts, all types | 26.33 | 215.50 | 65.04 | 53.06 |
| Frame line | 6.90 | 10.50 | 3.01 | 2.02 |
| Breaker guard | 1.93 | 2 | 4 | 2 |
| Loop tests, stepping, integer n work | 17.64 | 17 | 12.07 | 12.15 |
| Distance comparison and branch | 3.04 | 0 | 0 | 0 |
| Arithmetic plumbing and temporary moves | 22.62 | 54 | 11 | 4 |
| Attribute guards and access | 0 | 719.17 | 0 | 0 |
| Subscript guards and access | 0 | 34 | 32 | 99 |
| Call, lookup, frame and return | 0 | 0 | 244.03 | 0 |
| Integer expression in entry | 0 | 0 | 111 | 0 |

Method and limits. `split.py` matches each executed instruction to objdump and inline source locations from a separately compiled map with -g -fno-var-tracking -fno-var-tracking-assignments. Its .text matched the measured object's .text byte for byte. Function-relative offsets, counts, outgoing cost, category, source stack and disassembly are in the TSVs. Body windows in typed2-b23.cpp are 540–586, 868–956, 1238–1259 and 1302–1323, 1521–1541. All calls charged to their site except spectral's entry, whose 12,152,000 inclusive Ir are taken out of call and classified once. Totals reconcile exactly. Subcategories are an attribution, subject to GCC line attribution, scheduling, shared tests, alignment and rounding. Direct frame accesses use the rbp offsets passed to the frame constructor, separate from temporary spills. The five representation rows total 353.07, 932, 133.93 and 86.66. Not all are removable, e.g. checks of external values and intermediate results. Ir is not cycles.

No increment or decrement of a word float. Obj::is_object excludes tag 10, and both incref_here and decref_here return there. The ref row includes tests even on words and Unset. The hot add/sub of actual counts (object.hpp 471, 482) in the pair loop are on the body from bodies[j] and the displaced b, in the matrix loop on the list b[k]. They are not counts of the numeric products. The word range check itself typically moves the result to an integer register, shifts by 60, masks, subtracts 3, compares and branches, with the reserved-value check and a zero arm. About ten instructions a result at head, separately from rotation and tagging.

## Prototype build and size

The script takes the cached build's ordered object list at the link-key calculation, checks the original unit key and calls pipeline.build._compile with PROGRAM_FLAGS and exact fidelity, then links the same archive whole and first and the same remaining objects. No file in the pipeline was edited. g++ -std=c++26 -O1 -w -fno-tree-pta --param=min-size-for-stack-sharing=0 -Wa,-mbranches-within-32B-boundaries -DBELLA_COUNTS_HERE -ffp-contract=off -DBELLA_FLOAT_WORDS=1. The script asserts the FP flag at compilation. objdump of all three program units found zero FMA and zero x87 arithmetic mnemonics. Binary64 scalar SSE. No -ffast-math. All six printed prototype results matched CPython in a single fresh run each.

| Bytes | Head | i | ii | iii |
|---|---:|---:|---:|---:|
| f_mandel | 20,514 | 21,775 | 22,443 | 24,075 |
| f_nbody | 50,778 | 54,980 | 55,108 | 61,530 |
| Unit text (GNU size) | 550,079 | 555,531 | 556,468 | 566,667 |
| Linked file | 76,006,136 | 76,010,216 | 76,010,216 | 76,022,512 |

Variant i adds 6.1% and 8.3% to those functions, about 1% to this unit. The library dominates linked size. iii has more recovery code because each slow edge must recover previous stores, including previous turns. These costs apply to two selected inner loops only. A production selector should count guarded operations per loaded live-in, fitting uses before the next observation, external operands, exits and estimated emitted bytes. Decline low-reuse spans, share the ordinary continuation, put a per-function growth limit under review and measure cold compilation and code layout before widening.

## Additional observations during verification

The CPython control for x + 0.5 read an int before giving float 0.5 and bool before float 1.5. The subclass's hook ran and gave 17.0. None caused TypeError and the target stayed None. See oracle.log. The independent static assertions on the actual C++ Obj predicate for subnormal, huge, infinite, NaN, negative zero and both endpoints compiled. A checking copy of i passed the ordinary trace and all 9 mandel and 27 nbody single-guard misses. Miss injection changes which branch runs once, without changing program inputs. Each forced site has to be reached or the check aborts. Binary stderr traces compare four final doubles (zr, zi, zr2, zi2) per pixel and each velocity and position write per body, 76,800 and 300,000 doubles respectively, byte-for-byte against CPython. These checks cover arithmetic and recovery, not arbitrary observers.

Cost in i from the actual executable. After f_mandel+0x31b5 (square), the common nonzero fit test uses 14 instructions, including movq, extracting the high bits, testing zero, branching to the comparison with the reserved value, rejoining and testing the answer. Positive zero uses 11. After f_nbody+0x533d (product) the corresponding nonzero path uses 16 including loading the reserved constant and a nop. These are examples before packing, not a constant charge or a standalone timing. Codegen differs from the baseline's fused check-and-pack layout.

## Callgrind comparison

The ordinary and forced-miss bit traces passed for ii and iii as well. Across the three builds, 108 forced runs plus six unforced runs. The checker uses a different, instrumented executable. All timing and Ir below are from uninstrumented executables.

| Row Ir | Head | i | ii | iii |
|---|---:|---:|---:|---:|
| mandel | 185,600,028 | 84,317,959 | 84,684,232 | 78,344,664 |
| nbody | 162,814,392 | 130,252,388 | 130,009,817 | 129,110,221 |

i saves 54.57% and 20.00%. ii costs 0.43% more than i on mandel and saves 0.19% on nbody. Even the unsafe iii saves only another 7.08% and 0.88% over i. This ceiling is for the publication change in these hand edits. It is not a bound on all possible implementations.

The dynamic count for the first fast square in i is 389,319. Before and after the fifth test are 375,094 and 375,033, matching the 61 negative-zero misses predicted by CPython. The nbody fast path has 60,000 executions at each of its 20 arithmetic sites. `fit.py` sums dynamic Ir over the annotated instruction ranges from the transfer of result bits to the test branch, including the reserved-value blocks and alignment nops, excluding packing. For i, mandel uses 42,633,437 Ir over 3,043,244 fast checks, mean 14.01 or 50.56% of the row. Nbody uses 17,340,000 over 1,200,000 checks, mean 14.45 or 13.31%. Spills of doubles are real, e.g. i reloads zi from rbp−0x1e0. The comparison includes those, the slots, fallback code, integer work and loop machinery.

## Wall time

Seven rotated rounds, each a fresh typed2 ROW 7, reporting the median of the seven best-of-seven readings in ms, with min–max. No affinity setting, one measurement at a time in a shared build slot. CPython invoked with PYTHONHASHSEED=0 -P -s. The CPython result field was checked for every process. Load averages at row starts were 53, 48, 34 and 31. Absolute wall times and the ordering among prototypes are noisy. Do not compare directly with TODO's quiet-host numbers.

| Row | CPython | Head | i | ii | iii | Nuitka |
|---|---:|---:|---:|---:|---:|---|
| mandel | 237.88 (119.08–260.61) | 74.38 (40.20–78.40) | 34.44 (16.89–50.88) | 28.69 (14.70–29.28) | 26.12 (14.33–40.40) | not installed |
| nbody | 142.08 (72.60–235.77) | 90.62 (42.60–143.61) | 40.40 (31.41–107.67) | 68.04 (32.95–129.95) | 70.97 (33.15–103.43) | not installed |
| spectral | 36.33 (21.99–44.87) | 14.52 (8.67–17.90) | not run | not run | not run | not installed |
| matmul | 42.47 (28.06–57.65) | 26.25 (16.45–27.73) | not run | not run | not run | not installed |

The wall medians for head are 0.31, 0.64, 0.40 and 0.62 times CPython's. No slower row here. This agrees in direction with TODO's post-entry ratios of 0.34, 0.69, 0.40 and 0.78. No current Nuitka comparison can be inferred from its earlier measurements.

## CPU time and recommendation

To reduce scheduling noise I also ran three interleaved rounds measuring child user plus system CPU time. Each sample subtracts a one-repetition process from a 25-repetition process and divides by 24 (97 and 96 for the shorter spectral and matmul). The second round reverses the pair. Same unmodified executables, same result checks. These figures include the driver per repetition and noise from differencing startup, CPU frequency and contention. See cpu.log for all samples.

| Median CPU ms | CPython | Head | i | ii | iii |
|---|---:|---:|---:|---:|---:|
| mandel | 111.331 | 38.150 | 16.701 | 15.058 | 14.916 |
| nbody | 63.598 | 39.123 | 34.563 | 33.692 | 33.776 |
| spectral | 15.199 | 5.858 | not run | not run | not run |
| matmul | 14.901 | 9.544 | not run | not run | not run |

**Recommendation to the author — build i now, narrowly, behind an opt-in switch.** Mandel is the reason to do it. The actual charged work with guards and publication falls 54.6%, CPU time 56.2%, with about 1.3 KB of added function code. Nbody loses 20% of instructions and 11.7% of median CPU time. Its i samples (31.58–34.74) sit below head's (37.55–43.46). The advantage comes from keeping both local reads and intermediate results unboxed. These runs do not isolate the local cache from the arithmetic temporaries. Start with high-reuse arithmetic and simple control like mandel. Treat a getter-heavy region like nbody as a later extension requiring an explicit ownership adapter. The whole row already beats CPython in all four cases, so no general widening is needed to catch up with it. Nuitka gap unknown.

I would keep publication immediate. ii did take 9.8% less median CPU time than i in mandel on this layout (14.80–15.83 vs 16.25–16.83), and 2.5% less in nbody with overlapping ranges. It removes no ordinary full-turn stores and saves essentially no instructions here. This does not isolate a publication saving from layout, scheduling and register allocation. A74's extra proof and exit obligations are substantial. Even iii retains the fit checks and reaches only another 7.1% and 0.9% instruction reduction relative to i. Do not ship iii. Revisit ii only with evidence from programs that overwrite a binding repeatedly in a provably unobservable span, measured across layouts.

Other levers have larger identifiable costs than postponing stores. In nbody about 719 instructions per pair are still attribute access and 179 are power, with another position loop outside. In spectral about 244 are call-related and 111 the integer expression. In matmul 99 are list guards/access, 53 ref paths, and 11.62M per row the first two matrix builders. Only s carries a float across the inner loop in those last two rows. A checked improvement to general list access, calls and repeated attribute sites, or the already planned import work for targets, has a clearer audience than extending the delayed-store proof. No speedup for those alternatives is assumed.

## 1. Files

All changes are in val/. The following lists the work products and generated evidence. Normal tool caches, Python bytecode and wbuild's managed cache are excluded.

- `val/REPORT.md` — measurements, proposal, checks and open questions.
- `val/typed2-b23.cpp` — wrapper's original main unit.
- `val/typed2-b23` — original typed executable.
- `val/b23/ledger.txt` — generated experiment file inventory used below.
- `val/b23/base.log` — Callgrind log of the four original rows.
- `val/b23/build.log` — flags, verification results and variant Callgrind logs.
- `val/b23/build_variants.py` — rebuild edited units and drive checks and measurements in one slot.
- `val/b23/check.py` — pre-implementation differential test, driver and CPython reference.
- `val/b23/cpu.log` — raw CPU-time readings.
- `val/b23/cpu.py` — companion CPU-time measurements.
- `val/b23/debug.text` — debug .text for binary comparison.
- `val/b23/entry.hot` — hot entry disassembly.
- `val/b23/entry.tsv` — per-instruction attribution and dynamic costs.
- `val/b23/fit.py` — measure result guard cost at recorded instruction offsets.
- `val/b23/hot.py` — join instruction profiles and disassembly, with inclusive call costs.
- `val/b23/i` — executable for variant i.
- `val/b23/i-mandel.cg` — function-only Callgrind instruction profile.
- `val/b23/i-mandel.hot` — hot disassembly and counts.
- `val/b23/i-nbody.cg` — function-only Callgrind instruction profile.
- `val/b23/i-nbody.hot` — hot disassembly and counts.
- `val/b23/i.cpp` — edited unit for variant i.
- `val/b23/i.o` — compiled object for variant i.
- `val/b23/ii` — executable for variant ii.
- `val/b23/ii-mandel.cg` — function-only Callgrind instruction profile.
- `val/b23/ii-nbody.cg` — function-only Callgrind instruction profile.
- `val/b23/ii.cpp` — edited unit for variant ii.
- `val/b23/ii.o` — compiled object for variant ii.
- `val/b23/iii` — executable for variant iii.
- `val/b23/iii-mandel.cg` — function-only Callgrind instruction profile.
- `val/b23/iii-nbody.cg` — function-only Callgrind instruction profile.
- `val/b23/iii.cpp` — edited unit for variant iii.
- `val/b23/iii.o` — compiled object for variant iii.
- `val/b23/inputs.json` — ordered warm-cache link inputs and compile flags.
- `val/b23/mandel.hot` — hot disassembly and counts.
- `val/b23/mandel.tsv` — per-instruction attribution and dynamic costs.
- `val/b23/map.o` — unlinked debug object for line attribution.
- `val/b23/matmul.hot` — hot disassembly and counts.
- `val/b23/matmul.tsv` — per-instruction attribution and dynamic costs.
- `val/b23/measure.py` — serial function-only Callgrind and interleaved timing driver.
- `val/b23/nbody.hot` — hot disassembly and counts.
- `val/b23/nbody.tsv` — per-instruction attribution and dynamic costs.
- `val/b23/oracle.log` — CPython control results.
- `val/b23/oracle.py` — probe binding, observation, identity, endpoints and mandel misses on CPython.
- `val/b23/original.text` — original .text for binary comparison.
- `val/b23/patch.py` — hand edits for the three write strategies and local slow edges.
- `val/b23/preview.cpp` — oracle-on preview while waiting, identical to the wrapper output.
- `val/b23/spectral.hot` — hot disassembly and counts.
- `val/b23/spectral.tsv` — per-instruction attribution and dynamic costs.
- `val/b23/split.py` — per-instruction baseline breakdown.
- `val/b23/time.log` — timing results read back from batch.
- `val/b23/time.txt` — raw wall-time readings and machine load.
- `val/b23/trace.txt` — instrumented Python control generated by verify.py.
- `val/b23/typed2-b23-mandel.cg` — function-only Callgrind instruction profile.
- `val/b23/typed2-b23-matmul.cg` — function-only Callgrind instruction profile.
- `val/b23/typed2-b23-nbody.cg` — function-only Callgrind instruction profile.
- `val/b23/typed2-b23-spectral.cg` — function-only Callgrind instruction profile.
- `val/b23/variants.log` — variant counts read back from batch.
- `val/b23/variants.txt` — variant Callgrind totals.
- `val/b23/verify-unit` — last instrumented executable for forced misses.
- `val/b23/verify-unit.cpp` — last instrumented C++ unit for trace checks.
- `val/b23/verify-unit.o` — last instrumented object for trace checks.
- `val/b23/verify.py` — inject misses, check reachability and compare unrounded binary64 traces.

## 2. Checks and results

Run from the worktree root. Repeated invocations with the same arguments are grouped. Commands that invoke multiple checks are listed with their internal command patterns.

- `git status --short`, `git rev-parse --short HEAD` — only ?? val/, 17cb0cb.
- `.venv/bin/python -V`, `g++ --version`, `valgrind --version`, `valgrind --tool=callgrind --help` — Python 3.15.2, GCC 16.2.1, Valgrind 3.28.1 with the requested collection options. `which g++-16` found no separately named executable. The build uses g++.
- `.venv/bin/python -m nuitka --version` — No module named nuitka. No install or network access.
- `.venv/bin/python val/b23/check.py` — four CPython result fields recorded above before patching.
- `.venv/bin/python -` with pipeline.build.find_program_modules, oracle.program_types and to_cpp — preview emitted. A separate Python inspection of the build's module and library input list completed. `cmp val/b23/preview.cpp val/typed2-b23.cpp` — identical.
- `.venv/bin/python val/wbuild.py b23 val/typed2.py` — built b23, oracle on.
- `PYTHONHASHSEED=0 .venv/bin/python -P -s val/b23/oracle.py` — observations above, 61 negative-zero first misses. Repeated with the int, bool, subclass and None probes, all assertions passed.
- `.venv/bin/python -` importing patch on the preview and `PYTHONPATH=val/b23 .venv/bin/python -` importing verify.instrument and reference — inspected recovery code, 9 and 27 injection points and matching trace positions.
- `.venv/bin/python val/b23/measure.py base` — four result matches and four profiles. The command per row was `valgrind --tool=callgrind --dump-instr=yes --dump-line=no --compress-pos=no --compress-strings=no --collect-atstart=no '--toggle-collect=*f_ROW(*' --callgrind-out-file=PROFILE EXE ROW 1`. Baseline log in base.log.
- `.venv/bin/python val/b23/build_variants.py` — three exact builds, six single runs matched, debug map identical, 114 instrumented checks passed, six further profiles and seven interleaved timing rounds matched CPython. Includes verify.verify(), then measure("variants") and measure("time") in one slot. Compiler flags above. The reference command throughout is `PYTHONHASHSEED=0 .venv/bin/python -P -s val/typed2.py ROW REPS`, with val/b23/trace.txt for the binary trace control. Compiled command `EXE ROW REPS`. Checking copies additionally set B23 to the selected miss index or 0.
- `.venv/bin/python val/b23/measure.py variants`, `.venv/bin/python val/b23/measure.py time` — returned the batch measurements. Use --fresh to repeat. The shell's final display command `tail -12 val/b23/{build,variants,time}.log` failed with option used in invalid context. `tail -n 4 val/b23/{build,variants,time}.log` succeeded. `cmp val/b23/time.txt val/b23/time.log` and `cmp val/b23/variants.txt val/b23/variants.log` — identical.
- `.venv/bin/python val/b23/hot.py val/typed2-b23 ROW` for all four and `.venv/bin/python val/b23/hot.py val/typed2-b23 spectral entry` — totals match, entry 12,152,000. Same command with val/b23/i for mandel and nbody — hot paths recorded. `nm -CS`, `objdump -d --no-show-raw-insn -Mintel`, `PYTHONPATH=val/b23 .venv/bin/python -` with hot.symbol and disasm and inspection of the hot lists and TSVs — verified frame offsets, tag and range sequences and counted visits.
- `.venv/bin/python val/b23/split.py` — first attempt before original.text was ready reported FileNotFoundError. Repeated with the matching debug map, then with the slot breakdown, all four totals matched. Internally uses `addr2line -a -i -j .text -e val/b23/map.o` and the hot disassembly. Build used `objcopy -O binary -j .text` for comparison.
- `.venv/bin/python -` summing i-mandel.hot over the fit blocks — 42,633,437. `.venv/bin/python val/b23/fit.py` — 3,043,244 and 1,200,000 checks, 14.01 and 14.45 Ir each. Python arithmetic check of savings — 54.57% and 20.00% for i.
- `size build/compiled/units/typed2-0a9*.o val/b23/i*.o`, `nm -CS --radix=d` on those objects and `stat --printf='%n %s\\n' val/typed2-b23 val/b23/{i,ii,iii}` — byte counts above. Initial objdump grep also matched hex address fadd. `objdump -d --no-show-raw-insn` with awk checking instruction mnemonics on each variant — zero fused or x87 arithmetic.
- `.venv/bin/python val/b23/cpu.py` — all 84 timed processes matched, three paired slopes per system/row, medians above.
- `.venv/bin/ruff check val/b23/*.py` — All checks passed. `.venv/bin/python -m mypy val/b23/*.py` — early checks found the local slots import, one missing list annotation and an implicit re-export. Corrected. Final result Success, no issues found in 10 source files.

## 3. Not finished or not run

No requested prototype row outstanding except the unavailable Nuitka comparison. No production pass, model change, certificate implementation, switch or new conformance case was made. These are design proposals only. Whole suites, corpus, targets, make bench, unrelated rows, wtest, wcase, strict conformance lint, nightly query, quiet-host repeats, other layouts, hardware counters, cold build costs and lean/off builds not run. The experiment has one binary layout per variant, one host and two hand-selected loops. iii is intentionally unsafe outside the measured conditions. Verification forces misses on these workloads and does not establish general correctness.

## 4. Questions for the author

1. Approve an opt-in implementation of i for selected inner arithmetic loops now, or defer it in favour of general/import work? Mandel's 185.60M → 84.32M Ir and 38.15 → 16.70 CPU ms favour i. Nbody's 162.81M → 130.25M and 39.12 → 34.56 are smaller. All four already beat CPython here. No Nuitka data in this environment.
2. If approved, allow a new checked L3 region and L4 local alternatives within the general loop, with an L2 side plan for shadow checking, or wait for the general L4 port? Neither existing whole-body nor top-level range specialisation reaches these two loops. A72 refutes jumping between loop nests. The hand path adds 1,261 and 4,202 bytes for i. The IR choice, growth budget and default remain the author's.
3. Keep the existing every-store rule? Recommended yes. ii saves at most 0.19% of instructions on these rows and would need a separate all-path publication proof. A74 and the reproduced drops give concrete observers. No new deviation or change of the registered identity or signal words is requested or assumed.

## 5. Outside the task

No new compiler defect found. Documentation discrepancy observed in passing. The signals paragraph in docs/design.md says D-24 does not yet list collection timing. The current docs/deviations.toml D-24 summary explicitly lists scheduled collection at the runtime's looks. Used the register. Neither file edited.
