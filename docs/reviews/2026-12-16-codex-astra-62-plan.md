# Bella review A62 (the `methods` plan of 2026-12-16 at `117ca58`: views of object locals in typed bodies, one-block instances): codex, gpt-6.3-astra

*Copied into the repository by the session on 2026-12-16; the reviewer's text follows unchanged. Since 2026-12-16 the user has
codex (gpt-6.3-astra, high effort) validate each plan before its work starts and each deliverable after. It ran in a worktree at
`117ca58` with stdin closed, the plan given as `PLAN-methods.md` (appended below as it was given), and wrote 11 programs and scripts. Its
sandbox refused the build's `systemd-run`, so it judged the compiled side from the emitted C++; the session reproduced what it
reports of the code as it stands (RL-1235). Its points on the plan itself (the store rule on every path, checked loads and
joins owned, wf4's path-sensitive check, the pass records, the measurement's start) went into the plan. Reviews are input, not
authority: the finding's verdict is in the review log.*

---

# Validation of PLAN-methods.md at 117ca58

CPython 3.15.2 with `-I`. Probe files are relative to `codex-plan/`. Fresh native builds were blocked. Compiled predictions below use the emitted C++.

## 1. Borrowing — sound with changes

**Existing int use after release** (PLAN-methods.md:71). big.py:1-7 evaluates `x + (x := 7)` with a fresh `1 << n`, n = 100. CPython uses owning `LOAD_FAST` and prints `1267650600228229401496703205383` (big.dis:1,11-15). The shift result goes to the parameter alone (big.cpp:60-62,110-116, runtime/src/call.cpp:343-347,362-368). The guard accepts heap ints (runtime/include/bella/runtime.hpp:1474). Then big.cpp:141-144 reads `tv5 = x.get()`, overwrites x and passes tv5 to add_fast. Assignment drops the old count at the semicolon (runtime/include/bella/object.hpp:398-402,416-422), destroying the BigInt (runtime/src/core.cpp:420). The slow add now reads a dead object (runtime/include/bella/runtime.hpp:1522-1526). The result is undefined. L3 must fall back to ownership for ints too, before wf4.

Rule (c) catches both object cases in overwrite.py:15-18,24-26 if checked on every path. One arm rebinds x. In `(x := y).peer = x`, target evaluation rebinds the value's source. Head correctly owns both (overwrite.cpp:595-610,861-867). CPython prints `drop 2 / drop 9 / 11` and `drop 6 / drop 5` (overwrite.out:2-4,7-8). Borrowing across either write could kill 2 or 5 before use. Check through release or consumption (pipeline/l2/lifetimes.py:52-57,100-109,155-181,223-239).

**Require an unchecked load for plain `.get()`.** In paths.py:7-10,24-29 the loop may be empty. CPython raises UnboundLocalError at 10 (caller 25), then prints `drop 9`. Head emits the check (paths.cpp:443-444). A raw load passes Unset to attr_at and loses the exception at its source (pipeline/l4/lower.py:155-160, runtime/src/call.cpp:496-500, runtime/include/bella/runtime.hpp:1628-1641). Keep `into` joins owned too (pipeline/l3/lower.py:362-381).

I found no other path to a changed acyclic death, warning line or traceback for eligible loads.

* Only ordinary functions without cells/freevars qualify. Deletes fall out of the slice. Optimized `locals()` copies from slots (pipeline/l3/lower.py:264-303,604-605, runtime/src/call.cpp:920-961,1481-1482,2356). The CPython frame-write probe kept the old object until return (reference.log:9-14). E-02 excludes that path. Stores take the new count first, including `x = x`, promoted fields and list items (pipeline/l4/lower.py:89-98,118-121, runtime/include/bella/object.hpp:417-421,2641-2643, runtime/src/ops.cpp:2055-2074).
* Entry guards precede loads. Range guards hand off only the global. Whole-body bounds are exact ints, read before the implicit write of the target on **each** turn (pipeline/l3/lower.py:428-449,455-478,624-627, pipeline/l4/lower.py:356-377). I found no expression spanning this top-level statement (pipeline/l2/lower.py:220-248). Model that write as killing views anyway. See paths.cpp:545-564,669-688 for rebinding and fallback on a big bound.
* Direct calls hand over counts or share. Construction retains the instance and shares each parameter. Stack retry transfers parameters synchronously **before** any view (pipeline/l4/lower.py:249-256,289-295,330-345, runtime/include/bella/runtime.hpp:1542-1544,1694-1703, pipeline/backend/cpp.py:484-496, runtime/src/core.cpp:1122-1135).
* On throw, typed temporaries go before the guard records the frame and transfers retained locals. Lines and normal-return marks stay put (pipeline/backend/cpp.py:505-531,551-556, pipeline/l4/lower.py:116-121,403-406, runtime/include/bella/runtime.hpp:1107-1113, runtime/src/core.cpp:1701-1710). CPython and eval2 agreed on events.py:20-60, including getter warning 42, traceback 52/47/41/30 and deaths on clearing at 58 (events.log:1-18). See events.cpp:955-1006,1148-1187.
* The slot's external count survives trial deletion. A skipped positive decrement may change candidate and callback timing. It only buffers an eligible, unbuffered object (runtime/include/bella/object.hpp:325-335,398-402,3837-3875, runtime/src/gc.cpp:62-72,108-115). E-05 excludes count inspection. D-04 covers scheduling and counts. Synchronous death and explicit collection still matter. Retain the D-45/46 tests (docs/dialect-spec.md:76,79,189-191,219,256-257).

## 2. C++ representation — sound

Use a by-value `const Obj`, a tagged word with no cleanup (runtime/include/bella/object.hpp:71-85). Guard jumps exit the typed block. Boxed declarations precede the block for interior resumes and follow the entry label otherwise (pipeline/l4/lower.py:418-424, pipeline/backend/cpp.py:1050-1067). Keep method and receiver owned, method declared first even for conditional receivers, so the receiver unwinds first. Generic loading can empty it (pipeline/l3/lower.py:173-179,370-378, runtime/include/bella/runtime.hpp:1679-1683, rows.cpp:1030-1046). Existing `_obj`, `_ref` and Release already distinguish views via `values.owned` (pipeline/l4/lower.py:68-77,89-98,124-130).

## 3. Measurement — sound with changes

The gap arithmetic checks out (PLAN-methods.md:51-58). I confirmed four self shares and CPython's borrowed loads, including fused loads (rows.cpp:629-636,721-731, reference.log:1-8). The decrement only *sometimes* calls possible_root. `__init__` still drops its parameter count (rows.cpp:615-623, runtime/include/bella/object.hpp:355-358,398-402). Call reduction supports the hypothesis. The counters alone cannot assign the entire residual to calls.

* Use `methods 1` for counts. Invalid input prints to stderr and exits 2, skipping lookup, parsing, timing and success output. The default runs five full repetitions. Wall time already excludes startup (bench/rows.py:37-41,72-85). Compare with (three runs − one)/2, and report paired differences and spread alongside minima.
* I reran nine interleaved rounds pinned to CPU 5 (pinned.py:3-36, stats.py:9-13). The cached binary contains **both InlineVec types** (cache-symbols.log:1-7). I cannot treat it as head or authenticate the hand edits. Median paired startup-subtracted cycles vs incremental cycles, in millions, were 198.0 vs 198.1 cached and 174.1 vs 178.1 CPython. Paired ranges were 182–226 and 171–187 (pinned-stats.log:2-4,7-9). Seven best-of-seven rounds returned 300000, medians 70.22 and 62.82 ms (timing.py:6-12, timing.log:1-2). Plausible scale, insufficient precision to rank 73.9 vs 73.2 ms.
* OF removes both auxiliary allocations for Point's two fields and two names (bench/rows.py:17-23, runtime/include/bella/object.hpp:1840-1855,2630-2644). It bounds allocation **count** here. Capacity four, size class, initialization and indexing code may all differ with a tailored layout. Treat 14M as an estimate. After views the measured marginal is 208.4 − 193.0 = 15.4M cycles (PLAN-methods.md:52-55).

## 4. Author decision — sound

Keep one-block instances as the default if the measured gap persists. Q90 chose the conditional sequence. Q93 explicitly labels its next-step note “Not a decision” (docs/DECISIONS.md:2515,2521, CLAUDE.md:13-14). Two short experiments on the post-view baseline justify asking before changing course. Include compile CPU and binary size given Q93's inlining cost. For the death experiment, a covering plan alone says nothing about an exposed or overflow dict. Preserve detachment before reentrant decrefs, stack deferral, buffer removal and type release (runtime/include/bella/object.hpp:265-273,372-394,3025-3047,3064-3084,3230-3275). Keep production layout work model-first (CLAUDE.md:37-39).

## 5. Missing checks — sound with changes

* wf4's table is **arity only** (pipeline/l4/wf.py:11-25,61-87). In codex-plan/wf.py:4-18 head accepts all six bad trees plus the valid self-store (wf.log:1-7). Track view → slot, invalidate after checking assignment RHS, merge through branches and loop fixed points including breaks (pipeline/l4/wf.py:116-125,135-184). Reject move/reset/release, steal, raw direct argument and masked handover, including nested braced args. A share creates ownership. Current int arguments can legitimately be borrowed on the generic path with a **clear** bit (pipeline/l4/lower.py:219-229,270-280, runtime/include/bella/runtime.hpp:1734-1753).
* Require `Fact.LIFETIMES_EXPLICIT` for the analysis (pipeline/l2/lifetimes.py:247-251). Update typed-bodies' wf, fact_sound, semantics, termination and evidence, typed-cpp's wf/semantics and evidence (pipeline/l3/lower.py:556-592, pipeline/l4/lower.py:381-397, pipeline/passes/spec.py:44,64-91). Keep the analysis scoped to whole bodies or update loop-regions too (pipeline/l3/lower.py:630-656,666-677). No new deviation, certificate or runtime model change for this compiler-only step if checks and lifetimes stay intact (CLAUDE.md:30-39). Document ownership in pipeline/l3/grammar.py:11-13,65-70,235-243 and docs/typed-slice.md:98-108,216-224.
* Use `kept_cpp` to assert views **and** retained owners. Capture warnings on stdout because same_typed compares stdout and status (pipeline/tests/test_typed_slice.py:45-53). Include SetItem and reentrant arithmetic, checked loads and the walrus cases. Run pipeline/tests/test_loop_regions.py:118-166, test_review_2026_12_12_a58.py:269-283, test_review_2026_12_13_a60.py:62-84 and cold mypy (CLAUDE.md:95-101). The existing A59 wf4 and pass-evidence tests passed (pipeline/tests/test_review_2026_12_12_a59.py:141-175, pipeline/tests/test_pass_evidence.py:21-39, tests.log:2).

**Run limits.** All four probes matched CPython under eval2. Eval1 differed on death order and lines (comparisons.log:1-4, overwrite.eval1:2-3, paths.eval1:1-12, events.eval1:3-6,11-36, docs/l2.md:199-206). The sandbox blocked systemd's user bus and the escalation request failed. I ran the oracle and C++ emitter (emit.py:5-10, pipeline/build.py:1092-1100). Only the cached benchmark ran natively.

## Changes I would make

1. Fix existing int borrowing first. Keep checked loads, joins and uncertain lifetimes owned.
2. Add path-sensitive wf4 checks and positive and negative regression cases to both pass records.
3. Publish paired spreads and incremental counts. Ask about sequencing after the two bounded experiments.

---

## Appendix: the plan as given (`PLAN-methods.md`)

### Plan: the `methods` row after mimalloc (Question 90's 2 C), for validation

The repository is checked out at `117ca58` (main's head, with mimalloc vendored). Read these first:

* `CLAUDE.md`.
* `docs/DECISIONS.md`: the entries for Questions 90 and 93.
* `bench/rows.py`: `Point` and `methods`.
* `docs/typed-slice.md`: section 3 and "Which functions".
* `pipeline/l3/grammar.py`, `pipeline/l3/lower.py` (`stmt_of`, `LoadLocal`).
* `pipeline/l4/lower.py` (`_let`, `_ref`, `_stmts`) and `pipeline/l4/wf.py`.
* `runtime/include/bella/object.hpp`: `struct Instance`, `detail::store_promoted_at`, `decref`, `detail::possible_root`.
* `docs/dialect-spec.md`: E-02, E-05 and D-04.

#### What the author decided

Question 90's point 2, answer C (2026-12-14):

* **A first:** exact steps without a layout change, each measured by a hand patch. Three were done in `7021a8a`.
* **B only if `methods` then stays well above CPython:** one-block instances. The model comes first. It touches `Instance`, 16 `Extensible` and 9 `*Instance` structs, an estimated 3 to 6 days.

Question 93's record names the next step: "the per-instance `order` vector bounded by a throwaway patch first, then one-block instances, model first".

#### Measured at `117ca58`

Method: `bench/rows.py` compiled, and CPython 3.15.2 on the same file. Counters are user-mode `perf_event_open`, the run of an invalid row (start-up) subtracted, minimum of 9 runs with the variants interleaved. Times are best of 7 in 7 interleaved rounds, at host load about 1.

| | time | cycles | instructions | calls (r02c4) | uops not delivered (r019c) |
|---|---|---|---|---|---|
| compiled, head | 77.5 ms | 219.7M | 549.1M | 18.0M | 376M |
| CPython 3.15.2 | 61.0 ms | 172.0M | 558.3M | 2.4M | 125M |

So the row now runs CPython's number of instructions. Branch misses are about 0 and first-level data misses 0.2M against 0.1M. The time goes to the front end: 60 calls a turn against 8, and 75M taken branches against 25M.

Calls a turn, from callgrind. One turn is `p = p.moved(1)`: one `Point` made, one let go.

* **About 26 out-of-line reference counts** (`incref`, `decref`, `Ref::~Ref`) from the three `-O1` bodies. Four `incref`/`decref` pairs are `rt::Owned::share(self.get())` ... `.reset()` around `self.x`/`self.y` in the typed bodies of `moved` and `__init__`.
  * CPython 3.15.2 compiles those loads as `LOAD_FAST_BORROW` (dis checked) and takes no count.
  * Our `decref` of an instance that stays alive also calls `detail::possible_root`, the collector's candidate buffer. That is why one pair costs about 30 instructions.
* **About 12 for allocation:** an instance's three allocations (the object, `fields`, `order`) and their frees.
* **About 15 for the death:** `dealloc_or_later`, `dealloc`, `bury`, `free_object`, `release_attributes`, `release_instance_dict`, `release_order_of_slots` twice, `heap()` three times, `release_type` and `unbuffer_recent`.
* **About 8 for the class call:** `init_function` (`types()` twice, `type_of`, `heap()`), `construct_direct` and `allocate_instance`.

#### Throwaway patches (in a worktree, not committed; the numbers use the same method as above)

* **B:** the four `Owned::share(self.get())`/`.reset()` in the typed bodies made views (`Obj`), by a hand patch of the generated C++.
* **O:** `Instance::order` with its first 4 names in the object (`InlineVec<const Str*, 4>`).
* **OF:** O plus `Instance::fields` the same way. That is one allocation an instance (128 bytes against 80 plus two blocks), the ceiling of one-block instances for this row.

| | time | cycles | instructions | calls |
|---|---|---|---|---|
| head | 77.5 | 219.7M | 549.1M | 18.0M |
| B | 73.9 | 208.4M | 513.3M | 15.6M |
| O | n/a | 214.1M | 523.4M | 16.5M |
| OF | 73.2 | 205.7M | 509.6M | 15.6M |
| OF + B | 68.9 | 193.0M | 480.5M | 13.4M |
| CPython | 61.0 | 172.0M | 558.3M | 2.4M |

Against a gap of 47.7M cycles, B closes 11.3M (24%), OF 14.0M (29%), and both 26.7M (56%). With both, the row still makes 13.4M calls against 2.4M.

#### Step 1 (now): borrowed views of object locals in typed bodies

This is an exact step without a layout change, in Question 90's 2 C part A.

**The rule** decides, per load of an object local in a typed body, whether the temporary is a view (`const Obj tvN = local.get()`, no count) or owned (as today). A view requires all three:

* (a) The local is a fast local. Typed bodies already have no cells.
* (b) Every use of the temporary before its `Release` borrows: the object of `GetAttr`/`SetAttr`, the value of `SetAttr`/`SetItem`, an operand of `Arith`/`Compare`, or the value of a `SetLocal`/`Return`, which `_ref` shares as it does an int view.
  * A method load (`load_method_owned(Owned&)`), a call's argument (handed over and held) and a moved temporary stay owned.
* (c) No `SetLocal` of the same local comes between the load and the temporary's `Release` or last use.

**Where.** L3 decides, since it sees the uses, and records it in the grammar (`LoadLocal(..., view=True)` or a rep of its own). L4 prints a view as it prints an int view. wf4 refuses three things: a view moved, a view passed where a parameter takes ownership (`wf.py`'s table), and a view whose local is stored before the view's last use. The same check covers the int views that exist today; no store between load and last use is known to happen, but nothing checks it.

**Why exact.** The local holds a count for the view's whole life, so no object dies at another moment. What differs is:

* **Counts:** `sys.getrefcount` is E-05.
* **A frame's locals written from elsewhere:** frame objects and their attributes stop by name under E-02 (`sys._getframe` stops). CPython 3.15.2 itself keeps an overwritten local alive until the frame ends (probe), the reason it can borrow.
* **The collector's candidates:** fewer decrements to a non-zero count means fewer `possible_root` calls, so collections are scheduled at other moments. D-04 says cycles are collected at a different moment and the counts are the runtime's own.

**Case first.** A conformance case of typed method bodies is written and passes under CPython before the change. Its attribute reads (a property getter, `__getattr__`) and stores (`__setattr__`) run code that drops every other reference to the instance and to the stored value, with finalisers logging deaths, and a getter that raises. It is checked on the legs it should pass, and its typed bodies are asserted as `test_typed_methods.py` does. No model change: `refmodel` has no compiled frames, and lifetimes do not change.

**Checks:** `make lint`, `make verify`, staging-check, `test_typed_methods.py`, `test_typed_slice.py`, the corpus cases with typed bodies, `make targets-compiled`. Then the rows and the six targets are measured again (instructions, time), and the compile time of `rows.py`.

#### Step 2 (a question to the author before it starts): one-block instances

By Question 90's 2 C, B follows if the row stays well above CPython. After step 1 it is expected near 74 ms against 61, still well above.

But B's ceiling here is 14M cycles, about 4 ms, for an estimated 3 to 6 days. The remaining gap after B and step 1 (21M cycles) is calls:

* out-of-line counts in the `-O1` bodies (about 18 a turn);
* the death's chain (about 15);
* the class call (about 8).

The proposal is to measure the ceilings of two more throwaways first, so the author decides with every lever's number:

* **(i)** `incref`/`decref` inlined in typed bodies only, through `rt::Owned`, with `decref`'s checks out of line. The earlier variant inlined everywhere cost 1.7 to 2.8 times the compiler's work.
* **(ii)** the death's chain flattened for a plain `Instance`: no finaliser, no weak references, no slots, a covering release plan.

Then the author gets one question: B now, the call levers first, or both in an order.

#### Asked of the validation

1. Is the rule (a)–(c) enough for the views to be sound, and their effects not observable beyond E-02, E-05 and D-04, in typed bodies as they are lowered today? Consider exceptions unwinding through a typed body, a guard's `goto` to the boxed body with a view live, range loops, direct method calls, `__init__` entered by `construct_direct`, and the segmented stack's `on_new_segment_with` lambda.
2. Is a plain `Obj` the right C++ for a view, given the boxed body's `goto` and the declarations' order rule of RL-1208?
3. Are the measurements sound (method, noise, the start subtracted), and does OF fairly bound one-block instances for this row?
4. Is it right to put step 2 to the author with the two extra throwaways, rather than start B now as Question 90's 2 C literally says?
5. Anything missing: a check, a test module, a spec row, a PassSpec obligation (`pipeline/passes/spec.py`).
