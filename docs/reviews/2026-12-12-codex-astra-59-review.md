# Bella review A59 (phase 2's state and what would accelerate it, at `3854208`): codex, gpt-6.3-astra

- **Date:** 2026-12-12
- **Reviewer:** `codex exec` (codex-cli 0.177.3: 0.175.0 did not offer the model; `codex update` did), model `gpt-6.3-astra`,
  reasoning effort high, sandbox read-only on the main tree, stdin closed. The author asked for codex's newest model at high
  effort to review phase 2 and suggest other avenues.
- **Scope:** not a review of a range of commits but of phase 2 as a whole: its state against the gate (A1 B), and ideas for
  reaching the bars sooner and for the development's throughput. The tree had `3854208` and the uncommitted ObjConst step
  (committed as `c0d9012`). Codex built and ran nothing (a compiled-corpus run held the machine).
- **Checked:** seven verifiers (Claude subagents, read-only) checked each section's premises against the repository, cluster by
  cluster; their verdicts are summarised in the appendix. A panel of four Claude reviewers looked at the same question through
  four lenses, each idea checked by a verifier, merged in `2026-12-12-claude-panel-59-review.md`. Both are input, not authority.

The report is as codex wrote it, its headings one level down. Tag A59 in the review log: its findings that are defects have
rows there (RL-1209 on); its ideas went to the author with the panel's.

## Bella phase 2 — development and performance review

**Reviewed 2026-12-12 · HEAD `3854208` · CPython 3.15.2 · GCC 16**

This is a read-only review of the repository, its history and the supplied measurements. I also examined the uncommitted changes introducing string constants into L3 and L4. I made no edits, builds, compilations or test runs. Performance projections and effort estimates below are therefore estimates, not additional measurements.

### Executive assessment

**Phase 2 is progressing unusually quickly, but its performance gate is still a substantial distance away.** Three of seven work rows provisionally meet their bars. A fourth, strings, has a measured route to within a few percent. Methods and JSON remain the principal threats to completion.

The strongest evidence from the last nine days is that a relatively small number of expensive operations account for much of the original gap. Removing those costs has repeatedly produced much larger gains than widening the language accepted by the typed lowering.

I agree with the author's revised order in Questions 87 and 89. I would make three additions to it.

1. **Give build and verification throughput its own workstream immediately.** The current build cache unnecessarily couples changes to the typed compiler to rebuilding the runtime. The compiled corpus also performs substantially duplicated work.
2. **Measure the remaining methods and JSON costs independently of implementing their solutions.** Both need approximately another factor of two. Establishing achievable ceilings now would reduce the risk of discovering a difficult architectural requirement late.
3. **Make typed-versus-boxed differential testing and measurement first-class capabilities.** The existing infrastructure is unusually well suited to this, but the build does not yet expose a genuine boxed control.

The most attractive performance opportunities I found outside the existing plan are the final string-buffer copies, a cheaper representation of short-lived instances, exact-string dictionary probes, and inexpensive improvements to container construction.

---

## 1. State against the gate

### 1.1 Performance

The appropriate historical baseline is `bench/baseline-phase1.json`, recorded at `f6e4e8a`. The Gate 0 report's earlier numbers describe slightly different measurements.

| Row | Phase 1 ratio | Latest ratio | Required | Further reduction in Bella time |
|---|---:|---:|---:|---:|
| fib | 3.30 | 0.46 | 0.50 | Met provisionally |
| loop | 1.36 | 0.10 | 0.50 | Met comfortably |
| methods | 13.88 | 1.90 | 1.00 | **47%** |
| strings | 4.93 | 1.44 | 1.00 | **31%** |
| dicts | 3.43 | 1.33 | 1.00 | **25%** |
| sort | 2.51 | 0.78 | 1.00 | Met provisionally |
| json | 3.02 | 1.75 | 1.00 | **43%** |

Ratios are Bella elapsed time divided by CPython elapsed time. The reduction column uses `1 − required/current`. This matters when assessing proposed savings.

For example, `methods` needs approximately 59 ms removed from its current 124 ms, or **197 ns per iteration**. A sequence of otherwise successful 5% improvements will take a long time to get there.

The results are development measurements on a loaded host. The authoritative gate remains best of five on one quiet machine, under the conditions recorded in `docs/DECISIONS.md`, 2026-12-03, A1 B.

#### What the trajectory says

The strongest gains have come from changing how frequently an expensive operation is performed, or removing it altogether.

| Change | Evidence | Result |
|---|---|---|
| Runtime linked first | `409a5c1` | Several library rows lose 18–26% of instructions |
| Direct comparison during sort | `03d8a46` | Another 45.8% off sort's instructions |
| Integer-loop lowering | `9b31b27` | 223 ms boxed baseline to 16.6 ms typed |
| Direct recursive calls | `0914d41` | fib 155 → 44 ms |
| Cheaper typed frames and temporaries | `6a6de32`, `1960402`, `7770daa` | fib 44 → approximately 15 ms |
| Typed methods and direct initialization | `85eff4f` | methods 257 → 124 ms |
| String construction and destruction | `7851594`, `2c45834`, `46c3491` | Material gains on both strings and dicts |

Two lessons stand out.

**First, representation and dispatch dominate.** The `methods` improvement removed approximately 45% of instructions and 91% of instruction-cache misses. That is a particularly good result. It suggests that keeping a small, readable fast path separate from general machinery is worth continuing.

**Second, machine arithmetic is already effective where it applies.** The integer loop is almost five times faster than its required bar. Additional arithmetic coverage will help general programs, but it is unlikely to resolve the outstanding benchmark rows by itself.

### 1.2 Risk by row

#### Methods — highest architectural risk

The succession of improvements is impressive, from 856 ms at phase 1's close to 124 ms today. The remaining work is qualitatively different.

`runtime/include/bella/object.hpp` still has the following costs for a typical `Point`.

- Allocation of the instance itself.
- Allocation of `Instance::fields`.
- Allocation of `Instance::order` on its first promoted store.
- Shared-key maintenance at the first stores.
- Candidate-buffer participation when references are released above zero.
- Finalizer lookup and attribute release machinery at death.
- Repeated field-index lookups while reconstructing release order.

The instruction-cache problem has largely been addressed. The next large gain probably requires changing the instance's representation or its destruction path. Both affect some of Bella's most sensitive semantics.

There is also a concrete warning in `TODO.md` concerning seed `99991`. The unexplained attribute-death-order difference following a ring and `del o.__dict__` deserves reduction before making substantial changes to the same machinery.

#### JSON — highest uncertainty

The row in `bench/rows.py` measures both of these operations.

```python
doc = [{"id": i, "name": "n" + str(i), "tags": ["a", "b", str(i)]}
       for i in range(20_000)]
return len(json.dumps(doc))
```

The encoder has already been moved into C++ (`dc4b7d6`). Recommending a native encoder again would miss the actual problem.

The last useful decomposition I found was the D12 measurement of 2026-12-06. Comprehension bodies represented 34% of JSON instructions at that point. Even eliminating that entire share would leave a ratio of approximately 1.16 if the current distribution were unchanged.

The actual distribution will have moved since then. Nevertheless, **JSON probably needs improvements on both sides of the `json.dumps` call**. The allocator experiment's 11% gain would still leave it around 1.56.

#### Strings — close, with little margin

Question 89's experiment is the best piece of performance planning in phase 2 so far.

| Experimental configuration | Instructions per iteration | Time ratio |
|---|---:|---:|
| Current | 3,187 | 1.44 |
| Machine counter only | 3,121 | 1.42 |
| Region with generic calls | 2,980 | 1.34 |
| Boxed loop with specialized calls | 2,515 | 1.12 |
| Region with specialized calls | 2,287 | 1.03 |

The combined experiment removes 900 instructions. Relative to the region with generic calls, specialized calls account for 693 of those.

The remaining 1.03 is small but meaningful. Bella already executes fewer instructions than CPython in that experiment, yet takes slightly longer. Further reductions should be judged by cycles, memory traffic and actual time as well as instruction count.

I would target approximately 0.90–0.95 in development to obtain reasonable confidence in the gate. That is an engineering margin, with no proposed change to A1.

#### Dicts — likely reachable through the next two steps

The current 25% required reduction looks achievable. The loop contains two modulo operations, two integer conversions, two string constructions, a dictionary lookup, an addition and a store.

The existing range certificates cover the modulo operations. Question 89's direct calls and a specialized dictionary path should attack much of the remainder.

One important qualification is that the benchmark returns only `len(d)`. Many incorrect implementations could still return 5,000. Strong independent correctness tests are especially valuable here.

#### Fib, loop and sort — retain as regression controls

Fib has only about 8% margin relative to its bar. A change to generated code layout, frame management or register pressure could lose it.

Sort demonstrates that a gate row can already pass through improvements to the shared runtime. Its current speed is no reason to prioritize widening comprehension lowering for its own sake.

### 1.3 The rest of the gate

The performance table alone cannot establish closure.

| Gate requirement | Assessment |
|---|---|
| Existing conformance and staging gates | Strong historical evidence, with the current step still in progress |
| Six compiled targets | Reported passing after the typed-method step |
| Boxed performance against phase 1 | **Insufficient measurement infrastructure** |
| Start-up and target performance | Partial evidence, no complete current comparison found |
| Typed passes with evidence | Good foundation, further validation needed as the lowering grows |
| Certificates for removed checks | Implemented for machine-integer range claims |
| Quiet-host measurement and Nuitka reference | Still required |

The current checkout contains 292 tracked conformance programs and baseline files listing 218 eval1, 243 eval2 and 291 compiled passes. These are baseline counts, not results from a run I performed. `3854208` explicitly leaves C-3-109 waiting for RL-1208's fix.

A more significant issue is that `tools/bench.py` currently builds one compiled configuration. `pipeline/build.py` has no independent boxed-mode selection. `BELLA_ORACLE=off` disables the checker and its facts, but a loop whose types are established independently can still lower through L3.

Consequently, a full comparison of the current boxed and typed builds is not yet possible through the runner as written.

The runner's `against()` also prints `SLOWER` only above 105% of the historical ratio, always returns zero, and does not check the typed bars. That is reasonable for an informational development runner. It is insufficient as the eventual gate adjudicator.

### 1.4 Completion risk beyond the benchmarks

There have been **91 commits since phase 1 closed**. The rate of implementation is high. The main organizational risk is that implementing a feature repeatedly uncovers adjacent work faster than the remaining list contracts.

Examples include the expansion from relatively small prelude optimizations into D13–D15, the `_io` port, the additional decimal and datetime work, and the five new deviations D-45 through D-49 around the recent typed steps.

The work list also still contains considerable work outside the currently failing rows.

- C3's wider typed language, including floats.
- C2's remaining L4 port and evaluator questions.
- C5's exception work.
- C6's certified ownership improvements.
- D4, E2 and the outstanding F items.
- G1 and G2.

Some statuses have become stale. For example, the main level table in `docs/design.md` §8 still describes L3 and L4 as unbuilt, and G2's description of D-36 predates the author's decision to narrow it.

I would distinguish the **performance gate forecast** from the **remaining phase-2 work forecast**. There is currently too little evidence to give a reliable completion date for either.

---

## 2. Ranked opportunities to reach the performance bars

Effort estimates below are approximate focused engineering time, including implementation and focused verification, excluding waiting for a full nightly run. A day here is an effort unit rather than a prediction of the author's calendar.

| Rank | Investment | Estimated effort | Expected benefit | Confidence |
|---:|---|---:|---|---|
| 1 | Remove final string-buffer copies | 0.5–1 day | Strings, JSON, boxed programs | High |
| 2 | Reusable guarded builtin-call lowering inside regions | 1–3 days beyond basic region support | Strings and dicts | High |
| 3 | Decompose JSON and reserve display storage | 0.5–1.5 days | JSON, general container construction | High |
| 4 | Precompute promoted-field release order | 1–2 days | Methods | Medium-high |
| 5 | Exact-string dictionary probes and stores | 1–3 days | Dicts, JSON, targets | Medium-high |
| 6 | Inline storage for small instances | 3–6 days | Methods, allocation-heavy programs | Medium-high |
| 7 | Tune optimization of program units separately | 0.5–1 day for experiment | Several rows | Medium |
| 8 | Compact ASCII string storage | 3–6 days | Strings, dicts, JSON, start-up | Medium |
| 9 | Reduce collector bookkeeping for short-lived instances | 2–5 days | Methods, potentially JSON | Medium |
| 10 | Typed comprehension bodies | 3–6 days | JSON and future typed coverage | Medium |

### 2.1 Remove the final string-buffer copies

**Why this is first.** There is an immediately visible opportunity which does not require a new compiler mechanism.

`runtime/src/call.cpp:1938`, `str_join`, constructs a growing `std::string out`, then returns `str_new(out)`. `runtime/src/core.cpp:640` constructs another string from that view.

`runtime/src/json.cpp:771`, `i_json_encode`, similarly ends with `str_new(e.out)`.

The runtime already has `str_take(std::string&&)` and `str_take_ascii(std::string&&)`, which handle the small singleton cases and transfer the allocated buffer.

**Proposal.** First change these two finalizations to transfer their buffers. Then measure a join implementation that calculates the final byte length, reserves it once, and establishes the ASCII property during validation.

The strings row joins several megabytes of text. It only needs a few milliseconds beyond the measured region experiment.

**Risk.** Preserve `sequence_fast`'s consumption of the entire iterable, singleton identity, error order, overflow checks and non-ASCII handling. A sizing pass may change allocation-failure behavior if implemented carelessly. The JSON encoder can receive non-ASCII separators and callback results even when its usual output is ASCII.

**First experiment.** Measure the two buffer transfers alone, then pre-sizing separately. Count bytes copied and allocations during the join, alongside full-row time.

**Author decision.** No new decision expected. This follows D3, 2026-12-05, and the string construction work in `46c3491`. It leaves Question 87's allocator hold intact.

### 2.2 Make specialized region calls reusable across rows

The decision to implement regions first is already made. The opportunity concerns how to structure the direct calls so that dicts does not require a second implementation.

Add explicit L3 call alternatives for operations such as:

- A call of the builtin `str` with one argument.
- A positional call of a known builtin function with one argument.
- A method of an exact builtin receiver with a known positional convention.
- A store into an exact builtin container.

Each alternative should describe the existing L2 load, argument ownership, guard, direct helper and generic fallback. L4 can then generate a readable conditional using the already evaluated values.

The existing mechanisms in `pipeline/l3/lower.py`, `pipeline/l4/lower.py` and `runtime.hpp` provide a template.

**Risk.** The principal danger is moving the guard or lookup across a side effect. For `hex(swap_hex(i))`, the callable selected before evaluating the argument must still run. A failed guard must never repeat an observable lookup. `0300043` demonstrates why this matters even for `range`.

Preserve the distinction between arguments handed to Python functions and arguments retained during C calls, including exceptional exits. Include the RL-1208 ordering correction in this step as decided.

**First experiment.** Run the region with each specialization enabled individually and together. Record dynamic guard hits, misses and fallback counts. Repeat the same measurement on a small dicts region before expanding the machinery further.

**Author decision.** Within Question 89, 2026-12-12, 1 B and 2 A. Enabling these specializations throughout boxed code would reopen the explicitly rejected option 1 A.

### 2.3 Decompose JSON and reduce container-construction allocations

`runtime/src/core.cpp:707`, `list_new`, repeatedly pushes into an initially empty vector even though the number of items is known. `runtime/src/ops.cpp:2544`, `build_map`, likewise knows the number of key-value pairs before insertion.

The JSON row creates 20,000 three-element lists and 20,000 three-entry dictionaries. A vector growing through capacities of one, two and four can allocate three times for those three entries.

**Proposal.**

- Reserve the known item count for fixed-size list displays.
- Reserve dictionary entry storage for fixed-size displays, with appropriate limits.
- Identify the proportion of JSON time attributable to creation, encoding and destruction of the document.

There is an important distinction between reserving C++ storage and changing the Python dictionary's logical table size. Start with the former.

**Risk.** Preserve the dictionary's probe sequence, duplicate-key behavior, insertion order, hash and equality calls, and the order in which temporaries die. Handle allocation failures without leaving acquired references unowned. Remember that `runtime/src/sizes.cpp` reports actual capacities.

**First experiment.** Use diagnostic workloads for document creation alone, repeated encoding of a prebuilt document, and destruction. Compare their sum and allocation profiles with the unchanged complete row. Then test list reservation and dictionary reservation separately.

**Author decision.** Measurement and ordinary storage optimizations fit the existing decisions, including Questions 35 and 41 on implementation sizes. Dictionary changes require the model-first procedure. Changing dictionary table semantics would require separate consideration of Question 87's D-48.

### 2.4 Precompute promoted-field destruction order

This is a narrower opportunity than redesigning instances.

`runtime/include/bella/object.hpp:2973`, `release_instance_dict`, already has a special case for at most 32 promoted fields and no additional dictionary. It still searches the promoted-name vector, looks up each name in `field_index`, and visits both shared keys and the instance's assignment order.

For `Point`, those are repeated searches for two known positions.

**Proposal.** Maintain a sequence of promoted field indices in the order required for release, derived from the class's actual shared-key order. An instance whose contents are covered by that sequence can detach the occupied fields by index and release them in order.

An even cheaper initial case is an instance whose promoted values are all immediate integers or other non-owning words.

**Evidence.** `TODO.md` records 1.2 million hashed field lookups at deaths on this row, varying from 21 to 28 instructions apiece depending on address placement.

That particular cost represents roughly 25–34 million instructions. Eliminating it alone will not close the methods gap, but it is a useful, independently measurable step.

**Risk.** Shared keys can grow without a class-version change. Inherited promoted fields, deletion and re-insertion, dictionary exposure, and reentrant finalizers complicate the ordering. All values must be detached at the same point as today before releasing the first one.

**First experiment.** Reduce seed `99991`, then select classes whose promoted-field sequence provably covers their shared keys. Compare the computed release plan with the generic plan in checking builds before executing either.

**Author decision.** A cache of equivalent release information appears consistent with the C4 decisions and Question 87. The author has reserved layout and collector choices in `TODO.md`, so present the measurements before adopting a broader layout change.

### 2.5 Specialize exact-string dictionary probes

There is a useful opportunity below the proposed direct `dict.get` and store calls.

`runtime/include/bella/object.hpp:733`, `detail::probe`, handles equal-hash keys by retaining the stored key, recording the layout, calling the equality hook, checking for table mutation, and releasing the key.

`runtime/src/core.cpp:1265`, `keys_equal`, eventually recognizes two exact strings and compares their text.

**Proposal.** Recognize that pair earlier, inside the probe, after identity and hash checks. Compare the exact strings directly, leaving the full reentrant path for every other pair.

This is narrower than introducing a separate string-only dictionary representation.

**Risk.** Both keys must be exact strings. A subclass or heterogeneous colliding key can run arbitrary Python code, mutate the table and require a restart. Hashing must retain CPython's seeded algorithm. The original stored key must survive replacement by an equal key.

**First experiment.** Count visits to the generic comparison branch for two exact strings on dicts and JSON. Measure a direct comparison there. Include the existing string-subclass and collision sweeps and multiple hash seeds.

For the benchmark's correctness test, compare the complete dictionary or an independently computed digest of its ordered contents outside the timed interval.

**Author decision.** Model first. This does not require the separate dictionary kind declined in Question 87, 3 A, provided the table and comparison sequence remain unchanged. Such a kind would reopen D-48 explicitly.

### 2.6 Give small instances inline storage

This is my preferred substantial investment for `methods`.

The current `Instance` contains two vector objects, in addition to the actual storage those vectors allocate. The benchmark's instances have two promoted fields and two names in their order.

**Proposal.** Prototype a small-instance layout with room for a few field values and order entries in the instance allocation itself, spilling to ordinary storage when needed. Another candidate is a single allocation with trailing field storage sized from the class layout.

A per-instance pointer-sized or compact index representation of assignment order may also be worthwhile.

The existing class layout, field positions and dictionary-exposure mechanism can remain the semantic interface.

**Risk.** This is a genuine representation change. It must preserve field addresses where retained, shared-key capacity, slots, inheritance, dictionary migration, failed construction, collector traversal, weak references and destruction order. Buffered objects also currently become tombstones in their existing allocation.

A larger common instance size could penalize empty and sparse objects. Measure those too.

**First experiment.** Compare three layouts for the two-field case using the existing creation, store and destruction operations. Measure allocations per instance, instructions, cache misses and time. Then run the same comparison on zero-, one-, four- and eight-field classes.

I would only proceed to a general layout if the experiment shows a substantial fraction of the required 59 ms.

**Author decision.** Yes, before adoption. This is the layout question expressly reserved following Question 87's implementation on 2026-12-12. Preserve design decision 2 concerning per-instance dictionaries and promoted fields. No external container library is necessary.

### 2.7 Experiment with optimizing program units separately

`pipeline/build.py` compiles the program's units at `-O1`, the runtime at `-O2`, and library units at `-O0`.

These flags were selected for good reasons. GCC spent nine minutes on `_io.py` at `-O2`, and broader inlining has previously increased compilation time by roughly a third.

The new typed code, however, has a different shape from the large boxed functions that motivated those choices.

**Proposal.** Measure GCC 16's `-O2` on program-owned units or small typed functions only, retaining the current runtime, library and prelude flags. Examine whether dead temporary cleanup, guard simplification and inlining improve.

**Risk.** Code size, stack usage, instruction-cache behavior and compilation time can all worsen. Preserve `-ffp-contract=off`, exception support, stack-sharing behavior and the runtime-first link order.

**First experiment.** Recompile only the already emitted benchmark program unit with the alternative flags. Compare all seven rows, code size and compile time. Reject the approach if gains are small or sensitive to incidental link layout.

**Author decision.** An experiment fits design decision 4 and D5. Changing the standard build policy should go to the author with measurements, particularly given the GCC behavior recorded in `docs/design.md` §10.

### 2.8 Compact the ASCII string representation

D3 removed duplicate ASCII character data. The object itself still contains two `std::string` members.

`runtime/include/bella/object.hpp:409` defines UTF-8 `text` and `units`. The latter remains an entire string object even when empty.

The strings row is particularly favorable to a compact representation. The longest constructed item is approximately 14 ASCII bytes, within the 15-byte short-string capacity documented in `runtime/src/sizes.cpp`.

**Proposal.** Keep the common ASCII representation compact, with additional indexing storage allocated only for non-ASCII strings. Preserve the existing `code_units()` and `at()` abstraction.

**Risk.** Non-ASCII performance could regress, and an extra allocation for Unicode indexing may cost more than it saves. The implementation must preserve lone surrogates, hash values, code-point widths, singleton behavior and exact-string destruction.

**First experiment.** Measure the distribution of sizes, widths and lifetimes on the seven rows and six targets. Prototype the common ASCII layout and measure both allocation size classes and cache traffic.

**Author decision.** Yes for a representation change. D3, 2026-12-05, establishes the current representation, and Question 87 explicitly holds the allocator until string layout settles.

This is worth investigating before introducing another allocator.

### 2.9 Reduce collector bookkeeping without changing the collector

The candidate-buffer mechanism may be an important secondary cost in `methods`.

`detail::possible_root`, `free_object` and `compact_buffer` in `object.hpp` append candidate pointers, retain dead allocation storage as tombstones, and periodically compact the buffer.

**Proposal.** Measure whether a dying object can cheaply remove its own candidate entry when it is the last candidate, or whether the common sequence of short-lived instances admits another equivalent removal mechanism.

The reference model already removes a freed object from `GcState.candidates`.

**Risk.** A candidate-buffer change can affect root order, scheduling, observable GC statistics, resurrection and interactions during collection. Simply omitting candidate insertion because an object appears short-lived is unsafe.

**First experiment.** Count candidate additions, tombstones, compactions, last-entry removals that would be possible, and cycles spent in each. Test a last-entry removal only if the counters show it would be frequent.

**Author decision.** Yes, given the reserved collector question. The proposal keeps the author's 2026-11-14 choice of trial deletion and its trigger. Replacing the collector or suppressing candidates on speculative escape assumptions would require reopening that decision.

### 2.10 Extend regions into comprehension bodies when JSON justifies it

`pipeline/l3/lower.py` explicitly declines code marked `inlined`, and `pipeline/backend/cpp.py` gives comprehension code a separate direct calling convention.

D7 and D12 have already removed expensive parts of comprehension execution. The remaining opportunity is typing the frequently repeated **body**.

For JSON, that would mean supporting the relevant list and map construction operations, additions, and conversion calls inside the existing comprehension helper.

**Risk.** A comprehension's outer iterable is evaluated in the enclosing frame. Its variable visibility, exception position and lifetime are sensitive to PEP 709. The existing D12 implementation and E2 work identify precisely this area.

**First experiment.** Following the JSON decomposition, hand-specialize the comprehension body's existing generated C++ while preserving its iterator and frame conventions. Measure its contribution to the whole row.

**Author decision.** Consistent with C3, D7 and D12. If brought ahead of the agreed dicts work, it would require an A2 order amendment. I would keep JSON after dicts as currently planned.

---

## 3. Ranked opportunities to accelerate development

These investments are especially important because every subsequent optimization will otherwise continue paying today's verification and rebuild costs.

| Rank | Investment | Estimated effort | Expected return |
|---:|---|---:|---|
| 1 | Cache individual runtime and prelude objects | 2–4 days | Very high, recurring |
| 2 | Compile corpus programs once per verification run | 1–2 days | Very high |
| 3 | Add an independent boxed build and differential runner | 1–3 days | Very high, correctness and measurement |
| 4 | Automate benchmark and performance experiments | 1–2 days | High |
| 5 | Generate typed guard and fallback tests | 2–4 days | High |
| 6 | Control compilation concurrency and duplicate work | 1–2 days | High |
| 7 | Strengthen L3/L4 validation and expose coverage | 2–4 days | High as C3 grows |
| 8 | Automate focused verification and review evidence | 1–2 days | High |
| 9 | Cache or precompile the common GCC header | 1–3 days for experiment | Potentially high |
| 10 | Reduce decision and review round trips | Under a day to establish | Medium-high |
| 11 | Improve CI reuse and regression detection | 1–3 days | Medium |

### 3.1 Cache individual runtime and prelude objects

**This is my highest-priority infrastructure recommendation.**

There is a useful nuance in the current cache.

| Function in `pipeline/build.py` | What invalidates it |
|---|---|
| `lowered_unit()` | Broad pipeline inputs, headers, source, flags affecting emission, type facts |
| `annotate_entries()` | Broad pipeline inputs, headers, source |
| `_object_key()` | Emitted C++ text, public headers, compiler name and flags |
| `_runtime_key()` | All native sources, vendored code, preludes, pipeline inputs and headers |
| `_link_key()` | Ordered object names, runtime key, link choices |

An ordinary pipeline edit re-keys lowered C++ and the entire runtime library. It does **not necessarily recompile every application object** if the regenerated C++ is identical. The application object cache is already content-based.

The larger unnecessary cost is `runtime_library()`. A changed runtime key makes it rebuild every native source, every vendored C source and every generated prelude object before reconstructing `libbella.a`.

The repository has 35 runtime C++ translation units, plus the vendored and prelude units. A change confined to L3 should seldom require recompiling native arithmetic, JSON, Unicode or decimal.

**Proposal.**

1. Extend the existing `_object()` design to runtime and prelude units.
2. Cache individual native objects by source content, actual header dependencies, compiler identity and flags.
3. Cache prelude objects by their emitted C++ content and dependencies.
4. Rebuild the archive from its ordered member list, preserving D5's link ordering.
5. Precompute common dependency digests once per build process instead of repeatedly hashing the same header and pipeline bytes for every unit.

Keep broad Python-level invalidation initially. Narrow it only after measuring the remaining cost.

**Risk.** Incorrect reuse is an exactness problem. The D2 entry of 2026-12-05 records a private-header invalidation bug already found in this build. The current `_pipeline_bytes()` also does not include `validation/certificates.py`, despite typed lowering importing it. That dependency deserves an explicit cache test.

Compiler identity should include the actual pinned toolchain, not just the executable spelling `g++`.

**First experiment.** Record cache misses and time for an L3-only change, one runtime `.cpp` change and one public-header change. Reuse unchanged runtime objects for the first two scenarios. Compare emitted files, type facts and program behavior with clean builds.

**Author decision.** No change to a recorded architectural decision is needed. This retains the 2026-11-02 translation-unit design, D5's link policy and C1's cold/warm equality requirement.

### 3.2 Compile the corpus once and run the resulting binaries

`tools/eval1_corpus.py` contains a specific opportunity.

Its compiled leg calls `prebuild()`, which iterates over every case serially and invokes `pipeline/build.py`. It then invokes the conformance harness with `pipeline/build.py --run {case}`.

That second invocation calls `build()` again. Even when the executable is cached, `_build()` performs significant earlier work, including closure discovery, the oracle, main-unit lowering, staged tables and object-cache resolution.

The C1 decision records roughly one second per uncached mypy invocation alone. Across approximately 292 cases, one redundant pass through that stage represents nearly five minutes of aggregate work, before the other build stages.

**Proposal.** Make prebuilding produce a manifest mapping each case to its executable or its exact build refusal. Let the harness execute successful binaries directly through a launcher preserving `argv[0]`.

Once shared runtime and closure units are warm, schedule independent case builds through a bounded worker pool.

**Risk.** Preserve the case's working directory, environment, filename, warnings, hash seed, exit status, timeout, refusal diagnostics and `[P2+]` handling. Build failures must remain visible. Never convert a refusal into a skipped case.

**First experiment.** Run a representative 30-case subset through both routes, including exclusions, syntax warnings, staged execution and a long-running case. Compare every observable and collect build-stage timings.

**Author decision.** Compatible with the 2026-11-13 verification policy. The complete compiled corpus still runs.

### 3.3 Add a genuine boxed-mode switch

Introduce an internal build mode that disables typed-body selection and region emission while retaining the same strict checker, L2, exact fidelity and runtime.

This is distinct from `BELLA_ORACLE=off` and `--fidelity lean`.

Plumb the choice through `plan_direct`, `typed()`, the future region selector and the relevant cache keys. Ensure `_forget_previous()` allows the two binaries to coexist.

Then compare three executions of the same accepted program.

| Comparison | What it detects |
|---|---|
| CPython versus boxed | Shared runtime or frontend defects |
| Boxed versus typed | Typed lowering, guard, fallback and ownership defects |
| CPython versus typed | End-to-end correctness |

Registered deviations remain explicitly accounted for. The boxed result must never become the sole oracle.

**Risk.** The two modes may accidentally share an object or executable, or change more than the typed transformation. Record emitted-body counts and verify that the boxed mode contains no typed entry points.

**First experiment.** Run the existing typed slice, typed methods, C-3-108, C-3-109 and C-3-110 in both modes. Include a regression which deliberately forces the typed selector off while leaving mypy enabled.

**Author decision.** This directly implements A1 B and A2's retained boxed controls. No semantic decision required. A public user-facing option could be decided separately.

### 3.4 Automate performance experiments and gate reporting

Question 89 required modifying generated C++ by hand. That produced extremely valuable evidence. The method is worth making repeatable.

Extend the benchmark tools with:

- Independent boxed and typed builds.
- Explicit exact-fidelity selection.
- Gate bars and historical regression comparisons.
- Per-run samples and machine-load information.
- Compiler version, flag set, checkout identity and dirty-tree status.
- A diagnostic mode for instruction counts, cycles, cache misses and allocations.
- A report of functions and regions actually selected for typed execution.
- Reusable diagnostic variants for JSON construction, instance creation, method calls and string joining.

A further small improvement is to build `bench/rows.py` once per configuration. `tools/bench.py` currently asks the build driver to build the same source separately for each work row.

**Risk.** Diagnostic instrumentation changes timings. Use separate instrumented binaries and clean timing binaries. `tools/bench.py` currently compares process stdout and exit status, retaining only the last repetition's output. Reuse the stricter byte-level comparison from `targets/run_targets.py` for process correctness, including stderr.

**First experiment.** Reproduce the five configurations from Question 89 as a recorded experiment with comparable output. Make the authoritative report visibly incomplete whenever a required row, mode or reference result is missing.

**Author decision.** A1 B governs the authoritative mode. Keep the 5% warning as a development aid if useful. It must not become an unapproved gate tolerance.

### 3.5 Generate typed guard and fallback tests

The repository already has an excellent method for finding object-model errors. `refmodel/selftest.py`, the Hypothesis state machine and `runtime/tests/object_differential.py` generate operation sequences, compare every step and preserve failures.

Apply that model to typed code.

The existing `same_typed()` helper in `pipeline/tests/test_typed_slice.py` checks the generated body's presence and compares stdout and exit status. It is a good starting point.

Generate strict, executable source programs varying a small number of dimensions.

| Dimension | Examples |
|---|---|
| Integer representation | Immediate boundaries, large ints, bools, subclasses, negative divisors |
| Binding changes | Global rebound before and after argument evaluation, builtin replacement, restoration |
| Method selection | Shadowing, replacement, descriptors, defaults, differing arities |
| Loop entry | Empty range, conflicting global key, large bound, negative step |
| Lifetime | Finalizer during argument evaluation, failed construction, receiver released during unwinding |
| Control flow | A raising body, fallback after an earlier side effect, traceback and handler position |

Compile a collection of independently callable cases into a small number of binaries. Run each selected case in its own process, following `pipeline/tests/test_json_walk.py` and the review-log sweep rule.

**Risk.** A test can pass because the intended typed path was never entered. Require both static selection evidence and, in checking builds, runtime evidence that the planned guard hit or missed.

Restrict generated programs to inputs whose relevant observations are defined. Compare structured exception data, ordered event logs and stderr as well as returned values.

**First experiment.** Generate 50–100 variants around the C-3-109 and C-3-110 loops. Include a few deliberately incorrect lowerings in a test-only experiment and confirm that the generator detects them.

The four A58 build failures fixed in `74d354f` make an especially useful starting set for generator mutations.

**Author decision.** Fits design decision 8, the Hypothesis test-only dependency, and the review-log policy dating from F21.

### 3.6 Control concurrency across the entire verification run

There are several independent levels of parallelism.

- `make -j$(JOBS) checks`.
- pytest-xdist with `$(JOBS)` workers.
- The corpus harness's thread pool.
- The target runner's thread pool.
- `pipeline/build.py`'s compiler pool in each build process.
- Some individual sweep tests' own worker pools.

Each can independently use the machine's full reported CPU count.

The application object cache also permits simultaneous compilation of the same missing object. Unique temporary files and `os.replace` make this safe against partial files, but permit duplicate work.

**Proposal.** Introduce a shared compilation budget across build processes and a per-object lock for cache misses. Recheck the cache after acquiring the lock. Separate compiler concurrency from lightweight program-execution concurrency.

**Risk.** Nested acquisition can deadlock. A worker waiting for a shared object must not retain an unnecessary compiler slot. Account for memory-intensive GCC compilations separately.

**First experiment.** Record peak simultaneous GCC processes, duplicate object-key compilations, CPU utilization, peak resident memory and elapsed time during a representative verification subset. Compare global budgets of 8, 12 and 16 on the development host.

**Author decision.** No change to verification coverage. Compatible with the 2026-11-13 scheduling decision.

### 3.7 Strengthen L3 and L4 validation before widening substantially

The current slice deliberately uses a minimal L3 and L4. This was the correct initial choice. More call alternatives and regions will increase the number of ownership paths rapidly.

I found three areas worth addressing.

**L3 well-formedness.** `pipeline/l3/` currently contains the grammar and lowering, without a separate `wf3` checker. Add independent checks of representation consistency, ownership, resume points and certificate coverage.

**L4 move analysis.** In `pipeline/l4/wf.py`, the two arms of `CIf` receive copies of the moved set, but those sets are not joined at the continuation. `CFor` similarly checks its body in a copied state. `CRelease` checks that the name exists without tracking the resulting empty state.

That limits what the checker establishes. It is a static validation gap, not evidence that a particular emitted program is currently wrong.

**Coverage and refusal reporting.** `_NotTyped` contains meaningful reasons which `typed_body()` ultimately discards. Preserve those reasons in an optional compilation report. Include totals per construct, subsequent blockers, generated-code size and, in diagnostic builds, execution frequency.

The earlier census of 2,982 functions was helpful. Counting only first refusals gives a poor estimate of how many functions a particular implementation will unlock, as the 2026-12-11 A2 entry already observes.

**Risk.** Overly conservative validation can unnecessarily reject valid typed code. Model reachability, reassignment, fallthrough and exceptional exits accurately. Unproved optimization claims must still select the generic implementation.

**First experiment.** Feed small malformed L3/L4 trees directly to the checkers, including a move in one conditional arm followed by a read. Add a report showing which benchmark functions actually reach each new operation.

**Author decision.** Fits A1's evidence requirements and the 2026-12-09 decision to grow C2 within the slice. Building full new reference evaluators is a larger choice still left open by that entry.

### 3.8 Automate the focused verification and review workflow

The recent history includes several failures caused by evidence surrounding a change.

- `cbf49cf` corrected a nightly failure involving the C1 census and a test standing in for the corpus.
- `4b5e663` corrected census results for C-3-105 and C-3-106.
- `74d354f` corrected four typed build failures found in external review.

A small change-aware verification tool could assemble the applicable checks and report what has run.

| Changed area | Additional focused checks |
|---|---|
| L3/L4 or emitter | Typed slice, methods, region tests, generated names, certificate negatives |
| Object storage or caches | Reference-model seeds, lockstep checks, selected lifetime and mutation sweeps |
| New conformance case | Cold strict checker, recording reproduction, applicable legs and type census |
| Runtime or header | All six compiled targets and affected runtime tests |
| New supported name | Missing-name inventory and stop/refusal tests |
| Build cache | Clean/warm comparison and controlled invalidation tests |

Include the currently required lint and verification steps.

The same tool can generate a review evidence bundle containing the reviewed range, changed files, current specification version, relevant decisions, known deviations and reproduction commands.

**Risk.** Selection tools can silently omit required checks. Keep rules explicit, tested and conservative. Never update acceptance baselines automatically from a partial run.

**First experiment.** Replay the selection logic against the last 20 phase-2 commits. Check whether it would have requested the tests involved in the two census failures.

**Author decision.** Fully compatible with the 2026-11-13 per-step policy if it retains the existing required checks. Replacing mandatory checks with a smaller selection would require approval.

### 3.9 Measure precompiling the common runtime header

Every emitted module includes `bella/runtime.hpp`, which includes the approximately 3,900-line object header and substantial additional C++ machinery.

The Gate 0 report measured 62 CPU-minutes for a cold build of one target. Parsing and template instantiation across many generated units may be a material fraction of that.

**Proposal.** Measure a GCC 16 precompiled header for generated program units. Keep separate variants for compatible flag configurations, including exact versus lean.

This can be evaluated independently of changing the emitted source format.

**Risk.** Preprocessor state, compiler options and header dependencies must match. A stale precompiled header could compromise correctness. The common header also changes frequently during runtime development.

**First experiment.** Use a representative sample of small, medium and large generated units. Compare GCC phase timings and total compilation time with and without a precompiled header. Include the cost of making the header and invalidating it.

If parsing contributes little, abandon this avenue.

**Author decision.** Compatible with design decision 4 and the translation-unit architecture. Moving to C++ modules instead would be a separate design decision. I would defer that larger investigation.

### 3.10 Reduce author round trips while retaining decision authority

The repository already contains useful precedents for batching.

- The five specification changes approved together on 2026-12-03.
- B2's five numbered decisions on 2026-12-04.
- D8–D12 and F7 on 2026-12-06.
- Questions 87 and 89, which combine related decisions and evidence.

I recommend formalizing this existing pattern.

For an optimization family, prepare one short decision document covering:

1. The measured problem and required reduction.
2. The candidate implementations and expected ceilings.
3. Which existing decisions constrain them.
4. The semantics the implementation must preserve.
5. Which implementation choices the author delegates if the measured outcome falls within the agreed boundaries.

For instance layout, this could settle small-buffer storage, the permitted allocation strategy and the conditions requiring another discussion in one exchange.

Separately, automate collection and formatting of external review reproductions. Preserve the author's requirement that the verdict rows precede fixes.

**Risk.** A broad delegation can inadvertently authorize a semantic difference. Keep deviations, changes to observable behavior and changes to gate definitions outside the delegation.

**First experiment.** Use the next instance-layout decision as the pilot. Count author exchanges and elapsed blocked time compared with the recent C4 sequence.

**Author decision.** Yes for standing delegation. Question 72 B already delegates ordinary exact fixes under explicit conditions. Question 86 A deliberately retained individual approval of new specialization-related deviations. Automatically registering such deviations would conflict with that decision.

### 3.11 Improve CI reuse and earlier regression detection

`.github/workflows/ci.yml` runs the pinned compilation in a temporary Docker container. The build directory created by `make checks` does not survive that invocation for reuse on the next night.

There is also a push smoke workflow with a substantial subset of the full checks.

**Proposal.**

- Once the build cache has trustworthy granular keys, persist selected runtime and shared-unit artifacts between pinned runs.
- Keep the cache bounded and evict old entries.
- Run a scheduled clean-cache check periodically to detect missing dependencies.
- Produce machine-readable timings for each check and its slowest cases.
- Add a small, fast typed-regression selection to provide earlier feedback on new guard and emitter failures.

The current disk-cleanup provisions should remain. The 2026-12-05 decision and `f0aa1ba` show why retaining every test program is impractical.

**Risk.** Cached artifacts can conceal invalidation errors and consume more time downloading than rebuilding. Separate trusted pinned caches from untrusted contributions. Preserve the existing separation of the job that moves `nightly-green`.

**First experiment.** Cache runtime members alone and compare restore time, disk use and total nightly time across two consecutive pinned builds.

**Author decision.** Compatible with the 2026-11-13 and 2026-11-14 CI decisions if every scheduled verification remains. Changing the frequency or coverage of smoke and pinned checks would require approval.

---

## 4. Recommended sequence

I would organize the next work into the following increments.

| Increment | Performance work | Development infrastructure |
|---|---|---|
| 1 | Complete string atoms, RL-1208 and the basic loop region | Record build-stage timings and add genuine boxed selection |
| 2 | Question 89's guarded calls, then measure strings | Add typed-versus-boxed tests and runtime object caching |
| 3 | Transfer join and JSON output buffers, then complete dicts | Remove duplicate corpus builds and coordinate compilation workers |
| 4 | JSON decomposition, display-storage reservation and the most valuable measured follow-up | Add generated guard tests and stronger L3/L4 checks |
| 5 | Author-approved instance layout and release optimizations | Establish repeatable full gate reporting |
| 6 | Reassess remaining failures, string layout and allocator evidence | Complete outstanding phase-2 obligations and authoritative verification |

The methods and JSON diagnostic measurements can be prepared earlier without displacing the author's implementation order. That would make their future decisions better informed.

If the author wants infrastructure work to run as a separate stream alongside the ordered benchmark work, I would record that explicitly as a clarification of A2.

### Work I would defer

| Avenue | Reason |
|---|---|
| General typed twins of arbitrary functions | Large expansion of emitted C++ and validation surface. Already considered in A2, 2026-12-11 |
| Broad float, while-loop and nested-loop coverage before the failing rows | Low demonstrated contribution to the present gate |
| General escape analysis and scalar replacement of instances | High risk around identity, frames, finalizers, weak references and mutation. Better revisited under C6 with certificates |
| A replacement allocator immediately | Question 87 holds it. Current measurements show limited benefit outside JSON |
| Pervasive inlining of runtime headers | Previous compile-time penalties of 28–33% and D5's sort regression |
| Whole-program LTO or a new backend | High experiment and build costs relative to the remaining evidenced opportunities |
| More prelude ports undertaken solely for speed | The gate's remaining rows should establish a measured need first |

These remain legitimate later avenues. Several are already part of the author's longer-term direction.

---

## 5. Overall conclusion

Bella's recent work provides convincing evidence that the typed approach can reach its intended performance. The integer rows demonstrate the central compiler mechanism, and sort demonstrates the leverage available from improving the shared runtime.

The outstanding challenge is the cost of **creating, passing and destroying ordinary Python objects**. Methods, strings, dicts and JSON all expose different parts of that cost.

My highest-confidence recommendations are:

1. **Preserve Question 89's implementation order.**
2. **Fix runtime object caching and duplicated corpus builds early.**
3. **Introduce a genuine boxed control with automated differential testing.**
4. **Investigate output-buffer transfers and display allocations before changing allocators.**
5. **Treat instance representation as the next major author-level architectural decision.**
6. **Measure JSON's independent components before committing to a wider typed language.**

The greatest acceleration is likely to come from combining these investments. Cheaper verification makes smaller, safer optimization experiments practical. Better differential coverage makes aggressive specialization less risky. Better performance decomposition reduces the number of mechanisms that need to be implemented at all.

None of these recommendations requires relaxing observable equivalence, changing the performance bars, adding an unapproved deviation, abandoning readable generated C++, or introducing a new linked dependency.


## Appendix: the verifiers' verdicts on codex's sections

Each section's premises checked against the repository ("partly": some hold); kept or not; corrections, and a defect where one was found.

| Section | Idea | Premises | Kept | Corrections |
|---|---|---|---|---|
| 3.3 | Add a genuine boxed-mode switch | yes | yes | - The report calls the effort 1-3 days. The switch itself is a few hours: - early returns in typed() and plan_direct(). Both are needed, because plan_direct alone still emits split direct-entry bodies (cpp.py:465); - the mode in lowered_unit's key (build.py:280), or a boxed build reuses typed units from the cache; - the mode in _pointer and in _forget_previous's loop (build.py:1064-1085), or building one kind rmtr... Defect: Gate clause (iii) cannot be measured for the rows at HEAD, and `make bench` hides a boxed regression in any row that has a typed body. Why, from the code (not run): - No switch builds a row boxed (cpp.py:855 and 877-944; build.py has no mode). - BELLA_ORACLE=off is not a boxed build either: loops() ... |
| 3.4 | Automate performance experiments and gate reporting | partly | yes | - Load information is already recorded (bench.py:142-145, 192-194). - "Build bench/rows.py once per configuration": six of the seven builds are warm cache hits. Each still repeats mypy (about 1 s, design.md:394), the main unit's lowering (build.py:961), module discovery and the staged tables. That is seconds per bench run, unmeasured and negligible beside the timings. - "Reproduce the five configurations" generall... Defect: Small and real, from reading the code (not run): 1. tools/bench.py inherits BELLA_FIDELITY, BELLA_ORACLE and BELLA_SYNTAX_WARNINGS from the caller's shell (run_targets.py:67; build.py:1129) and records none of them. Its `authoritative` field checks only the CPython pin. Repro: `BELLA_FIDELITY=lean m... |
| 3.5 | Generate typed guard and fallback tests | yes | yes | - The report omits that design.md:586 already promises such a generator, so no new decision is needed. - It also omits three costs of "many cases in a few binaries": 1. plan_direct's candidates need a module-level name stored once by its def, and typed methods exist only for classes the main module makes once (cpp.py:893-905, 953-954). Cases sharing one main module change each other's typing: a case that rebinds `... |
| 3.7 | Strengthen L3 and L4 validation before widening substantially | yes | yes | - On "subsequent blockers": a collect-all mode cascades. Statements after a refused one fail with "t{n} has no typed value" (lower.py:131) unless the refused statement's result is treated as an object, which makes the report an approximation. - plan_direct calls typed_body several times per function during its fixed point (cpp.py:916-919), so reasons must be deduplicated and taken from the final round. - The reaso... Defect: A check that does not check. wf4 and the typed-cpp PassSpec claim "no `Ref` read after its move" (typed-slice.md:103-105; l4/lower.py:345), but wf.py misses the following. Use after move: - a move in either or both CIf arms, read after the if (wf.py:128-129, no join); - a move late in a CFor body re... |
| 2.5 | Specialize exact-string dictionary probes | partly | yes | (1) 'Author decision. Model first': no decision is needed and no model change exists to make. It is a header-only fast path. (2) The ranking table claims 'Dicts, JSON, targets' and 1-3 days. JSON gains nothing: 114 calls, all at start, in json.cg. Targets have no profile, so that claim is unsupported. The code is one branch of about 10 lines in probe. The real cost is one cold rebuild, because an object.hpp edit r... |
| 2.8 | Compact the ASCII string representation | partly | yes | (1) Wrong citation: 'D3 establishes the current representation'. D3 removed a copy; the representation is decision 3 / D-13. (2) The 'favourable row' argument works against the proposal. Every str the strings, dicts and json rows make fits the 15-byte short-string buffer, so a compact layout removes no allocation on them, only bytes (104 to 72-80 B, a 112 B chunk to 80-96 B) and the empty units' init and dispose. ... |
| 1.1 | Performance table: phase 1 ratios, latest ratios, required reductions | partly | yes | The 'latest' column mixes dates. Json 1.75 and sort 0.78 were measured on 2026-12-11 at 16:19, before 7851594, 2c45834, 9462257 and 46c3491 (strings went 220 to 141 ms over those four steps). The json row builds 'n'+str(i) and str(i) for each item, so its current ratio is unmeasured and probably lower than 1.75; the 43% is not a current figure. The loop figure is from 2026-12-09. Every latest ratio was timed on a ... |
| 1.1-trajectory | What the trajectory says: removing expensive operations beats widening the language | yes | yes | Minor: the direct class-call entry into __init__ began at 814c103 (CALL_ALLOC_AND_ENTER_INIT, 6,760 to 5,450 instructions a turn); 85eff4f added the entry into a typed __init__ body and the typed method bodies. |
| 1.2-methods | Methods: highest architectural risk, instance birth and death | partly | yes | My measurement contradicts the 'factor of two'. fib/methods9.cg (the 85eff4f build, 2026-12-12 01:08) has 891.8M Ir in total. Subtracting the rows binary's start (ceil2/nothing.cg, 142.2M; Q87's own figures imply about 114M) leaves 2,500 to 2,590 instructions a turn. CPython (fib/cpy-methods.cg, 629.0M, minus a start of about 63.8M, the start that makes strings come to 2,360) does about 1,884 a turn; TODO says 1,8... |
| 1.2-json | JSON: highest uncertainty, needs gains on both sides of dumps | partly | yes | The two inputs come from different, stale dates: the 34% share is from 2026-12-06, before D13 to D15 and the str steps, and 1.75 is from 2026-12-11, before the str steps. My figures from fib/json.cg (rows2, the 7770daa build) against fib/cpy-json.cg: 448.3M against 267.1M Ir in total. glibc malloc, free and new come to about 97.7M against pymalloc's about 23.3M, roughly 41% of the whole gap. Bella's collector (vis... |
| 1.2-strings | Strings: close, little margin | yes | yes | none. Q89 itself puts what remains at 1.03 on allocation (about 580 instructions a turn against pymalloc's 445) and deaths (212 against 121), which agrees with the report's advice to judge by cycles. |
| 1.2-dicts | Dicts: likely reachable through the next two steps | partly | yes | My figures: fib/dicts7.cg (1,420.1M, the 46c3491 state per TODO) minus the 142.2M start gives about 4,260 instructions a turn; CPython (fib/cpy-dicts.cg, 1,211.9M, minus about 63.8M) gives about 3,827. The instruction ratio is about 1.11 while the time ratio is 1.33, so dicts is already close to CPython in instructions and most of its time gap is not instructions. Also, 'a specialized dictionary path' (STORE_SUBSC... |
| 1.2-fib-loop-sort | Fib, loop and sort as regression controls | yes | yes | Fib's 0.46 was measured once (15.2 against 33.1 ms) at 7770daa. 85eff4f then changed the typed lowering (object locals in every unit), and no fib measurement is recorded since. Sort's 0.78 is also from 2026-12-11. |
| 1.3 | The rest of the gate: boxed control, the runner's against(), baseline counts | yes | yes | none of substance Defect: A check that cannot be run. Gate (iii) (design.md section 11: 'every row built boxed ... no slower than at phase 1's close') cannot be measured at HEAD, because no boxed build mode exists. `tools/bench.py --against bench/baseline-phase1.json` compares the typed build's ratios with the boxed baseline... |
| 1.4 | Completion risk: scope growth, open work list items, stale statuses | partly | yes | D-46, D-47, D-48 and D-49 are older or exotic differences, registered with no code and no lint: D-46 and D-47 came from review A56, D-48 from A57 (RL-1203), and D-49 from the reference model's self-test. Only D-45 came from building a step, and even that difference applies 'before C4's class-call entry and after it' (DECISIONS.md:2498). So they are register costs, not scope growth. B1 (decimal) was decided at R51 ... Defect: A documentation defect, not wrong behaviour. Design section 8, which CLAUDE.md ranks as authority 2 for construction, describes L3 and L4 as unbuilt and miscounts passes and facts. To reproduce: `grep -rh -A1 '@register(PassSpec(' pipeline | grep -c name=` gives 21 against 'Eighteen' (design.md:413)... |
| 3.8 | Automate the focused verification and review workflow | partly | yes | Only two of the three examples support the idea; 74d354f would not have been caught by selecting checks. The table leaves out standing per-step rules that a tool should encode: make staging-check for any case or harness change; make closure and targets-closure after a manifest or shim edit (e9fc777 and b985419 broke CI); targets-eval1 and targets-eval2 after an evaluator or front-end edit; the prelude source scans... |
| 3.10 | Reduce author round trips by batched decision documents and delegation | yes | no | The proposed pilot compares with the 'recent C4 sequence', but C4's questions (Q84 to Q86) registered deviations, which Q86 A keeps individual. That is not like an instance-layout decision. |
| 4 | Recommended sequence (six increments, infrastructure in parallel) | partly | yes | The report says 'preserve Question 89's order' but then inserts the JSON buffer work. Measurement-only ceilings for methods and json are consistent with Q89 and with how 9b40fb2 was produced. |
| 4-deferred | Work I would defer (typed twins, broad coverage, escape analysis, allocator, inlining, LTO, prelude ports) | partly | yes | 'Question 87 holds it': the Q87 entry records the hold 'for information, no decision asked', so it is the session's hold noted beside Q87, not an answer from the author. 'Limited benefit outside JSON' understates it: Q89 puts allocation at the top of what remains for strings at 1.03, and my json profile at 7770daa shows glibc at about 97.7M Ir against pymalloc's about 23.3M. The allocator is likely to be needed fo... |
| 2.7 | Experiment with optimizing program units separately (-O2 on program-owned units or small typed functions) | partly | yes | 1. The nine minutes is the preludes' reason (build.py:177-178; 27c3687). Program units have been -O1 since 99d5633 without a recorded reason. 2. The "a third" came from Ref's destructor inlined through the header (typed-slice.md:186), not from a change of -O level. 3. The section leaves out that the preludes are built at -O1 -g. Separately, docs/emitter.md:286-287 is stale: it still says the prelude is built at -O... |
| 3.9 | Measure precompiling the common runtime header | partly | yes | 1. The 62 CPU-minutes is mostly not "generated program units". It covers the runtime library: 35 sources at -O2 -g, about 60 prelude units at -O1 -g, and vendored C. That library alone takes about 220-260 s of compile wall per cold build, against 338 s for the whole target. Its units are dominated by optimisation and debug info, so for the cold target the section cites, the header's share is small. 2. The gain lie... |
| 2.1 | Remove the final string-buffer copies (str_join, the json encoder) | partly | yes | (1) The two 'finalizations' are not where the cost is. On strings the final copy plus scan is at most 2.49M, 8.3 a turn: 0.26% of A and 0.36% of D. That needs str_take_ascii with ASCII tracked from the items' and the separator's `ascii` flags. Plain str_take, as proposed, removes only the memcpy and malloc, about 0.5M, because index() still scans 4 MB. On json the final copy is 0.24% of f_dumping (0.737M of 307M).... |
| 2.3 | Decompose JSON and reserve storage for container displays | partly | yes | (1) The report has the dictionary point backwards. Presizing a display's table is CPython's own behaviour: BUILD_MAP calls _PyDict_FromItems, which calls dict_new_presized(n), giving no table for n <= 5 and estimate_log2_keysize(n) otherwise. The right limits are CPython's (n > 5; L2 already caps BuildMap at 15 pairs), not memory limits. For distinct keys, Bella's grown table ends at CPython's size for every n fro... Defect: Older and exotic, under the finding kinds of Question 72. A dict display of 6 to 15 pairs with repeated keys gets a smaller table compiled than in CPython. CPython presizes by pair count (dict_new_presized); Bella's build_map (ops.cpp:2544) grows only when full. After deletions this changes which sl... |
| 3.1 | Cache individual runtime and prelude objects | partly | yes | (1) The validation gap is wider than 'deserves a test'. typed_body is attempted for every non-prelude, non-unseen function (cpp.py:855-857 at HEAD), so every standard-library unit of every closure, a program's non-main modules and staged texts depend on validation/ through lowered_unit's key. The main module is lowered uncached by to_cpp (build.py:960) and is not affected. Preludes never get typed bodies, so the r... Defect: Yes: a stale-cache defect in pipeline/build.py. The cause: _pipeline_bytes (build.py:384-389) does not hash validation/*.py, and no key carries z3's presence or version. Yet L3's typed/boxed decision depends on both: l3/lower.py:114 'if not proved(cert): raise _NotTyped', and proved() calls validati... |
| 3.2 | Compile the corpus once and run the resulting binaries | yes | yes | (1) The report puts the weight on the wrong half. Removing the harness's second build saves only the harness pass's warm rebuilds. That pass already runs 10-wide, about 150 s of 1978 (about 8 per cent). The serial prebuild is about 30 of the 33 minutes: about 5.5 s per case of mostly single-threaded front work (mypy, lowering main, hashing keys), with the compile pool idle. For a cold case it also compiles its sin... |
| 3.6 | Control concurrency across the entire verification run | partly | yes | (1) The sweep tests' pools run programs, not compilers; they add no compile concurrency. (2) The duplicate risk covers lowering as well: lowered_unit has no lock. After a pipeline edit, parallel harness processes each lower the same closure modules (seconds each) before any compile. (3) Nesting on the development host is real but bounded by practice: pytest -n 8 x BELLA_JOBS=10 can reach 80 compiler processes when... |
| 3.11 | Improve CI reuse and earlier regression detection | partly | no | (1) The headline proposal is nearly vacuous. Consecutive nights never share keys: a header and pipeline commit lands every day, and every object, lowered, prelude and runtime key depends on them. Only the 25 vendored C objects would hit, so the 'first experiment' (runtime members across two consecutive nights) would show close to no hits. The runtime dir is 2.1 GB against Actions' 10 GB cache. (2) 'About two hours... |
| 2.4 | Precompute promoted-field destruction order | yes | yes | - The effect is understated about 3.5 times. The lookups are 25.2M of release_instance_dict's 103.2M inclusive. The rest is the std::find loops, the 256-byte zero-fill, the redundant order walk, two calls to decref(Obj) that do nothing, and a six-register prologue. - '21 to 28 depending on address placement': the 28 was measured at the 2,029M state. Both later profiles show 21. The extra cost is a bucket collision... Defect: No new defect. One recorded difference applies; I could not run anything to reproduce it. TODO.md:746 and DECISIONS 2026-12-12 (Question 88 entry, line 2508) record it, found on seed 99991: 1. a ring is made on one instance of B and let go; 2. a method is installed on B; 3. on another instance, `del... |
| 2.6 | Give small instances inline storage | partly | yes | - Wrong citation: 'design decision 2 concerning per-instance dictionaries and promoted fields'. Decision 2 is the recursion limit (D-17; dialect-spec.md:183 and 232). The promoted-field exposure rule is design.md section 15, review round three, finding 2 (line 673). - 'Preserve field addresses where retained' is moot. Sites hold indices (object.hpp:2702), so keeping `fields[i]` indexing is enough. - The size is sm... |
| 2.9 | Reduce collector bookkeeping without changing the collector | partly | yes | - It is not 'secondary'. About 88M (about 290 a turn, about 12% of the loop) and about 44% of the row's D1 misses trace to tombstones, before counting possible_root itself. - The 'last candidate' removal would almost never fire on this row. When P_k dies, the end of the buffer is [..., tombstone of P_k-1, P_k, P_k+1]: P_k is second to last. possible_root runs about once a turn and only for Points, so nothing else ... |
