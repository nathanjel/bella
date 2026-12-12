# Bella review A59, the panel (phase 2's state and what would accelerate it): four Claude lenses, each verified

- **Date:** 2026-12-12
- **Reviewers:** four Claude subagents (read-only, building nothing), one per lens: the gate's rows, the typed pipeline's reach,
  build and test throughput, the process and the verification strategy; each lens's ideas checked by a fifth agent against
  the repository and the recorded decisions; one more agent merged and ranked what survived.
- **Why:** run beside codex's review of the same question (`2026-12-12-codex-astra-59-review.md`) as an independent second
  reading, at the session's initiative.

The report is as the merging agent wrote it, its headings one level down; only its list of the session's scratch files was
replaced by the note under "Scope and freshness". Input, not authority: its defects are in the review log under A59.

## Bella phase 2: state against the gate, and the review ideas that survived verification

This report merges the four lens reviews (gate rows, typed pipeline, throughput, process) and their verifiers. It is written for the author.

I worked read-only: nothing was built or run, and I wrote no file. HEAD is c0d9012 and the working tree is clean.

### Scope and freshness

The lenses and their verifiers read the repository at `3854208` to `c0d9012` and measurement files the session kept
in its scratchpad (callgrind outputs of the rows under Bella and CPython, hand-patched C++ of the strings row, task
outputs of verification chains); those files are not kept in the repository, and the names below (`ceil2/*.cg`,
`fib/*.cg`, `methods9.cg`, `dicts7.cg`, `json.cg`, task ids) refer to them. Codex's review is
`2026-12-12-codex-astra-59-review.md`; where an idea overlaps one of its sections it is marked "(codex §n)". Figures
the panel could not verify are marked so: CPython's start of about 64M instructions, everything from `json.cg`
(recorded before `46c3491`), and every forecast.

### 1. Phase 2 against its gate

The gate is work-list item A1, answered B, and design.md section 11:
- each row typed must run within CPython's time, and the integer rows within half of it;
- start-up, the targets and boxed builds must be no slower than at phase 1's close.

Instruction counts come from callgrind with the start subtracted. Times come from the loaded host.

| Row | Time ratio | Instructions a turn, Bella vs CPython | Plan | Status |
|---|---|---|---|---|
| fib | 0.46 (bar 0.5) | n/a | done | met |
| loops | far under bar | n/a | done | met |
| sort | 0.78 | n/a | n/a | met |
| strings | 1.44 (141 vs 97.8 ms) | 3,187 vs about 2,360 (A.cg). Region plus direct calls, hand-patched: 2,287 (D.cg), 1.03 in time | Q89 1 B under way (3854208, c0d9012) | reachable, thin margin |
| dicts | about 1.33 (200 vs 151 ms) | about 4,260 vs about 3,826 (dicts7.cg; the start was taken from another binary, so approximate) | after strings | no measured ceiling |
| methods | 1.9 (124 vs 65 ms) | 2,498 vs about 1,880 (methods9.cg, cpy-methods.cg) | none: "the layout and the collector are the author's, with numbers, later" (TODO.md:746) | worst row |
| json | 1.75 | about 306M vs about 200M for the row (json.cg, stale) | none: "`json` after" (TODO.md:746) | no plan |

Bella's start is 142.2M instructions (ceil2/nothing.cg).

**Trajectory.**
- methods went from 4.2 to 1.9 in one step (DECISIONS 2026-12-12; methods9.cg is the 892M quoted there).
- strings went from 2.7 to 1.44, and dicts from 2.2 to 1.33, through the boxed str steps of 2026-12-11 (TODO.md:746).
- json has stayed at 1.75 since 2026-12-11.
- The gains came from removing a few expensive operations. On strings, the guarded direct calls alone (E, 2,515 a turn) beat the region alone (C, 2,980) (ceil2; DECISIONS.md:2510).

**What is left is mostly allocation and deaths, the two levers the author holds.**
- strings in the D form: about 591 a turn in glibc against CPython's 445, and deaths 212 against 121 (DECISIONS.md:2510).
- methods: birth and death about 1,527 a turn against CPython's about 603.
- json (stale): the collector about 55M against about 32M, and glibc about 65M against 23.9M.

**Rows at risk.**
1. **methods.** It has the worst ratio, no planned step, and its levers are held (TODO.md:746).
2. **json.** It has no work-list item and only a stale profile. Loop regions cannot reach it: its body is a comprehension of dict and list displays (bench/rows.py:59-61), and pipeline/l3/lower.py:532 refuses inlined bodies.
3. **strings.** The decided step's measured ceiling is 1.03 in time while the allocator is held. Item 4 is the room that needs no decision.
4. **dicts.** No ceiling has been measured, and its time-to-instructions gap is a factor of 1.2.

**Largest risks.**
- **Instruction ceilings understate time.** methods is 1.33 in instructions against 1.9 in time, dicts 1.11 against 1.33, strings in the D form 0.97 against 1.03. The gate is time, and no row's extra time is explained yet (item 12).
- **The big levers wait on the author.** The layout and the collector are held by TODO.md:746, the allocator by DECISIONS.md:2504.
- **Verification sets the pace.**
  - A step chain takes about an hour on a shared host that serialises every build. chain-a58b took 66.5 min, 1978 s of it the compiled corpus (bkxgas00k).
  - Yet the decided per-step list does not include the full corpus (DECISIONS.md:1181).
  - The brief needs a correction here. Object keys already follow the emitted C++ text (build.py:864-865), so unchanged units are not recompiled. What a pipeline edit forces is:
    - Python re-lowering (build.py:281);
    - a full rebuild of the runtime library (build.py:414-419);
    - a relink of every binary (build.py:1057-1061).
- **The corpus barely exercises typed code.**
  - 11 of 19,343 lowered files contain a typed body, all of them facts-helper tests.
  - Typed paths are held by four cases (C-6-32, C-3-108 to C-3-110) and about 25 test functions.
  - The check builds have been run once, by hand (DECISIONS.md:2506).
- **CI.**
  - The nightly runs serially (ci.yml:41) and took 150 to 254 min between 12-06 and 12-12. At its worst that is about 106 min short of GitHub's 6-hour job limit.
  - Runs start 8 to 15 h after the cron; the cause is unsure.
  - 4 of the last 14 nightlies failed.
- **Specialisation deviations keep growing.**
  - Six of D-38 to D-49 belong to one class: CPython's specialised instruction behaves differently from its generic one (D-38, D-42, D-44 to D-47).
  - Each new member is asked anew (Question 86 A, DECISIONS.md:2500).
  - Q89 adds three more specialisations.
- **Organisation.**
  - 58 DECISIONS entries from 12-03 to 12-12, 43 of them naming the author.
  - The spec went from v0.80 to v0.93.
  - A2's order was amended three times in three days (fe8301f, 89d9583, ca4bee0), and then came Q89.
- **Reach.**
  - Typed bodies in real programs are about nil: none in the vendored target units.
  - The census's upper bound is 3.6% of statements in fully lowering functions (bp3qofvgz.txt).
  - This is not a gate condition: gate (iii) holds by construction while the targets stay boxed.
- **Raised by the typed-pipeline lens, checked by no verifier.** AddInt lowers `+=` on a flow-proved exact int as `+` (l3/lower.py:364-374), and int_add_i64 falls back to `binary(Add)` (runtime.hpp:1482-1487). That skips the in-place dispatch without a certificate. Whether CLAUDE.md's certificate rule applies is for the author to read.

### 2. Ideas that survived verification, ranked by expected effect for cost

Verifier corrections are applied. Where two items have equal effect, the one that needs no decision ranks higher.

**Dependencies.**
- Item 22 needs item 5. Items 5 and 22 make item 6 more urgent.
- Items 20 and 26 need a real boxed switch (item 20a). `BELLA_ORACLE=off` is not one.
- Item 14 needs a `-D` build switch that is part of the keys, and a CI job of its own.
- Item 18 takes item 13 as input. Items 11 and 24 use item 19.
- Never use a thin archive that points into units/ (items 5 and 8): see the prune-builds risk under item 5.

**Can run now, beside the corpus job, since none builds Bella:** item 13's first experiment, item 17a, item 19 (in-process and niced), item 25, and item 12's reading of existing files.

| # | Idea | Group | Cost | Author needed? |
|---|---|---|---|---|
| 1 | Run the compiled corpus per step only as decided | throughput | none | no; restores DECISIONS 2026-11-13 |
| 2 | Parallel prebuild with a lock per unit | throughput | 2-4 h | no |
| 3 | methods: free a dying candidate at once, memo the allocation kind; then the layout | gate | about 1 day for (a) and (b); 3-4 days for (c) | (a): the numbers go to the author; (c): yes |
| 4 | A batch of exact hot-path fixes | gate | about 1 day | no |
| 5 | Runtime library keyed by its members | throughput | half a day to a day | no |
| 6 | Compiler identity in the keys | process | 30 min | no |
| 7 | Smoke job: cheap legs first | process | 15 min | no |
| 8 | No debug info in the default library | throughput | 1-2 h | tell the author |
| 9 | Allocator: re-measure today, then the author | gate | hours; then 1-2 days | yes (DECISIONS.md:2504) |
| 10 | json plan, runtime-side | gate | 1 h, then 2-3 days | only the order |
| 11 | dicts' ceiling; whole bodies for strings and dicts | gate | 1 h experiment; then more than half a day | yes (Q89) |
| 12 | Cache and branch events per row | process | hours | no |
| 13 | CPython first run against later runs, per family | process | 1-2 days, plus 1 h a family | format |
| 14 | Routine check builds (hit checks, forced misses, shadow) | verification | about 1 day, plus the switch | no |
| 15 | Nightly split, test durations, cron off the hour | throughput | half a day | tell; per-push full check: yes |
| 16 | Selector from changed files to required checks | process | about 1 day | no |
| 17 | Automatic reduction | verification | 1-2 h; then more than 1 day | no |
| 18 | One table of specialised families | gate and throughput | 2-3 days | boxed half: yes |
| 19 | Typed-reach census as a tool | process | half a day | no |
| 20 | Real boxed switch, then a generated differential | verification | half a day, then 3-4 days | tell |
| 21 | Narrow the keys after header edits | throughput | 1 h; half a day to a day | no |
| 22 | Per step, skip corpus cases already proven | throughput | 3-5 h | tell |
| 23 | Memoise the oracle | throughput | 3-4 h | yes |
| 24 | General region with boxed pass-through | reach | 2-3 days | yes (scope) |
| 25 | Draft the next questions while a step builds | process | about 1 h each | format |
| 26 | A charter for reviews of typed steps | process | half a day | cadence |
| 27 | eval3 now | verification | 2-3 days | yes |

#### 1. Run the compiled corpus per step only where the decided list or the step's plan asks for it [throughput]

- **What.** Leave the full `make compiled-corpus` to the nightly, as decided on 2026-11-13. Keep it for steps whose plan names a corpus run (TODO.md:746 plans one for ObjConst) or that change every program's lowering. Keep targets-compiled when the runtime changed.
- **Why.**
  - The per-step list does not include the full corpus (DECISIONS.md:1181-1185; CLAUDE.md, Commands).
  - Yet 13 of the 21 chain scripts run it (verifiers of items 5 and 22).
  - It took 1978 s (bkxgas00k), 4262 s (b474fiqvo) and 4682 s (bg76mpd9m).
  - No other Bella build may run meanwhile, and this review waited on one.
- **Cost.** None.
- **Exactness risk.**
  - None to semantics.
  - A regression the corpus would have caught shows at the next nightly: "the price, taken knowingly" (DECISIONS.md:1181-1185).
  - Nightlies currently start 8 to 15 h late, so that delay can be most of a day.
- **First experiment.** Run only the decided focused set for the next pipeline-only step, then read the next night's result.
- **Decision.** None: this restores the decided rule. Tell the author that the chains had drifted from it.

#### 2. Parallel prebuild of the compiled corpus, with a lock per unit [throughput]

- **What.**
  - tools/eval1_corpus.py:55-61 builds every case serially before the harness runs. Make it a process pool, for example 8 processes with BELLA_JOBS=2 each.
  - Add an flock per unit in `_object` and `lowered_unit`, so two builds that need the same shared unit wait for each other instead of compiling it twice.
  - The harness still runs after the prebuild, so a cold closure never counts against a case's 120 s (conformance/harness.py:93).
- **Why.**
  - Tonight's prebuild went from C-2-02 (20:58:01) to C-6-01 (21:07:26): 565 s over 102 C-3 cases whose binaries already existed. That is 5.53 s for each build that compiled nothing. No unit object was created between 20:57 and 21:29.
  - Minutes earlier, the harness's parallel C-3 step built and ran the same cases in 165 s (ble7318nt).
  - Local corpus times (33-78 min on 16 CPUs) are about the same as CI's on a hosted runner (38-65 min), which is the signature of a serial bottleneck.
  - Concurrent builds are already safe (tmp file plus os.replace, build.py:876-881 and 290-300) and already normal (harness.py:340, build.py:1003).
  - prebuild() dates from 62d083b (2026-11-04), before the oracle (1153abb, 2026-12-09) added to every build's floor.
- **Cost.** 2-4 h, plus a test that two concurrent builds of one case give the same binary.
- **Exactness risk.** None: same keys, same units, same binaries. Keep pool size times BELLA_JOBS within the CPU budget and the 64 GB slice.
- **First experiment.** On a free machine with a warm cache, run the loop by hand with the pool and compare with 1978 s. The 8-10 min forecast is unverified. Repeat after a header-comment edit to see the compile-bound case.
- **Decision.** None. The docstring gives two reasons for the serial loop; the per-unit lock answers the second ("the units are shared"). (codex §3.2, §3.6)

#### 3. methods: free a dying candidate at once and memo the allocation kind; then the layout [gate]

- **What.**
  - (a) Do in the header what the model does (refmodel/objects.py:311-314): when a buffered object dies, look for it in the last few slots of `Collector::candidates`. Pop it, or null the slot and count the null as a tombstone so that `live` and the schedule are unchanged. Free the memory now rather than at compact_buffer.
  - (b) Decide the allocation kind once per class, instead of nearest_io_type's walk over the MRO at every allocation.
  - (c) The layout, which is the author's:
    - fields in the instance's own block;
    - `order` kept implicit until the first stores diverge from the class's keys;
    - a per-class ranked release plan instead of `std::find` plus a hashed `field_index` per name.
  - (d) The other kinds that hold attributes, later.
- **Why.** From methods9.cg (300,000 turns; bench/rows.py:38-42):
  - f_methods_body is 749.3M, or 2,498 a turn.
  - allocate_instance calls operator new 601,027 times (66.6M).
  - nearest_io_type is called 300,538 times (21.9M, 73 a turn); io.cpp:3976-3982 compares 12 types per MRO entry.
  - store_first's reserve costs 25.2M.
  - compact_buffer's 299,081 deletes cost 54.8M, 183 each, against about 48.6 for each of the other about 745,745.
  - release_attributes costs 144.9M; release_instance_dict 103.2M, including 1,200,651 field_index lookups (25.2M); free_object 107.3M.
  - possible_root runs 314,044 times, so about every Point is buffered and dies as a tombstone (object.hpp:349-366; compact_buffer at 300-309).
  - glibc plus operator new and delete cost about 515 a turn (approximate start) against pymalloc's at most 92.
  - CPython's birth and death together are about 603 a turn: CALL_ALLOC_AND_ENTER_INIT 338, subtype_dealloc 206, object_dealloc 33, memset 26.
  - _int_malloc holds 62.65% of the D1 write misses, which may explain part of the gap between 1.33 and 1.9 (unsure).
- **Cost.**
  - (a) and (b): half a day each, with a test that holds the schedule and the order.
  - (c): 3-4 days, model first; Kind::Instance first, then the six variants; sizes.cpp after.
- **Exactness risk.**
  - (a) is safe because a collection copies the candidates into `roots` and clears the buffer before any finaliser runs (object.hpp:3887-3894). Every reader of the buffer must skip nulls: possible_root, compact_buffer, collect_cycles_held and gc.cpp:119. The remaining candidates must keep their order.
  - (b) The memo must be remade wherever the MRO is set: set_mro (object.hpp:1371) and mro_hook classes, which start with an empty MRO (object.hpp:1766-1769). Setting it in type_new alone is not enough. A `__bases__` write that changes the layout stops by name (types.cpp:2093-2097), and `__class__` assignment is [P2+] (ops.cpp:1694).
  - (c) The release order stays the keys' order, then `order` (object.hpp:2967-2990), held by object-test's lockstep. promote refuses once a class has a subclass (object.hpp:1772-1777). getsizeof changes, but its numbers are the program's own (dialect-spec.md:38).
- **First experiment.**
  - Hand-patch (a) and (b) into the kept rows C++ as ceil2/patch.py did, then run callgrind on methods. The forecast of 350 to 420 fewer a turn is unmeasured.
  - Check whether the dying Point sits second-to-last in the buffer. The verifier read it that way but marked it unsure.
  - Then patch allocate_instance to one block for Point alone, to bound (c). The forecast of a further 400 to 500 fewer is unmeasured.
- **Decision.**
  - (a) is not free of decisions. TODO.md:746 reserves "the collector's candidate buffer" for the author, "with numbers", and design.md:175 and DECISIONS.md:1727 describe the tombstone. Send the author the experiment's numbers in one line.
  - (b) needs none.
  - (c) is the author's (TODO.md:746).
  - (codex §2.4, §2.6, §2.9)

#### 4. A batch of exact hot-path fixes [gate; boxed code gains too]

- **What.**
  - (1) noargs, onearg, clinic, check_positional and no_keywords (runtime/src/call.cpp:53-77) take `const std::string&`, so each of 285 literal call sites builds a std::string per call (noargs 164, onearg 65, clinic 56). Take `const char*` or a string_view instead, since about 70 callers pass non-literal strings. Build the messages only on the error path.
  - (2) setitem (ops.cpp:2061-2063) runs check_sequence_key before its exact list and dict paths. Test exact list and exact dict first.
  - (3) Reserve storage in dict rebuild, which pushes into an unreserved vector (object.hpp:773-783), and in list_new (core.cpp:707-713).
  - (4) Only a remainder is left. 46c3491 already gives an exact str without weak-reference flags a direct death (object.hpp:3299-3303). A leaf test for float and bigint belongs at the top of the noinline dealloc_or_later, not in the inline decref: object.hpp:258-260 records that a fatter release path cost the sort row 9 per cent (D5).
  - (5) A direct BINARY_OP_ADD_UNICODE is already part of the Q89 step.
- **Why.**
  - In D.cg, to_base<16> builds basic_string(const char*) 300,000 times (20.4M, 68 a turn), plus strlen at 14 a turn; rt::binary costs 25.2M (84 a turn).
  - In dicts7.cg, dict_get_m builds basic_string 300,183 times (20.4M); check_sequence_key costs 24.4M (81 a turn).
  - In json.cg (stale), insert_new calls operator new 92,290 times for 110,528 inserts, and rebuild 35,590 more. list_new calls it 81,097 times for 20,460 lists.
  - sequence_slot_of (ops.cpp:187-193) is set only for deque (imports.cpp:1284) and for C types written in a prelude (types.cpp:4010-4033).
  - (1) to (3) appear in neither TODO.md nor the work list.
- **Cost.** About a day, each fix with a pipeline test, as the 2026-12-11 str steps had.
- **Exactness risk.**
  - (1) None: the message text is unchanged.
  - (2) Restrict the early paths to exact list and dict.
  - (3) getsizeof changes (sizes.cpp:17 counts capacity), and it is the program's own (dialect-spec.md:38). Iteration order is unaffected.
  - (4) Keep heap().checking, on_death and the counted mode behind one flag test. A leaf with HAS_WEAKREFS stays on the old path.
- **First experiment.** Do (1) alone and run callgrind on strings and dicts. The forecast is 60 to 70 fewer a turn on each (unmeasured); the str builds alone are 68 to 82.
- **Decision.** None for (1) to (4): they are exact boxed costs, like the steps of 2026-12-11. (5) is part of Q89 1 B (DECISIONS.md:2510). (codex §2.3)

#### 5. Runtime library keyed by its members, not by the whole pipeline [throughput]

- **What.**
  - Key each runtime/src .cpp and each vendored .c object by its text, INCLUDED, all headers, its flags and the compiler identity (item 6).
  - Lower each prelude and compile it through the existing `_object` cache, from a content-addressed path.
  - Key the library by the ordered list of member keys.
  - Lower the 58 preludes in a pool.
  - Also drop pipeline/examples/*.py and pipeline/slice.py from `_pipeline_bytes`, which takes every pipeline/**/*.py outside tests (build.py:384-389). First confirm that no build path imports them.
- **Why.**
  - `_runtime_key` includes `_pipeline_bytes` (build.py:414-419), so every pipeline edit rebuilds all 118 members.
  - Three libraries were built on 12-12: runtime-970679e8 (244 s), 6f37f63c (246 s) and f59aaaf6 (286 s).
    - All 58 prelude .cpp files were byte-identical across the three, and so were all 60 other objects.
    - The prelude objects differed only in debug paths, because -g records the keyed directory. prelude_errno.o's disassembly was identical.
  - The link key includes the library's directory (build.py:1057-1061), so each rebuild relinks every binary (median 72.6 MB over 316) and reruns every case. C-6-14's objects date from 01:48, but its binary was relinked at 21:08.
  - b5dee47 added examples/methods.py, which re-keyed the library and every lowered unit.
- **Cost.** Half a day to a day.
- **Exactness risk.**
  - None, if every member key holds all of that member's inputs: use coarse keys.
  - Keep D5's member order (DECISIONS.md:2230; RUNTIME_FIRST at build.py:1054) inside the library key.
  - Keep one library for both the exact and the lean build (DECISIONS.md:1010).
  - Do not point a thin archive into units/. prune-builds deletes files there older than 7 days (Makefile:162-163), and `_object` never refreshes the mtime of an object it reuses.
- **Reach.**
  - 11 of the 97 commits since 12-03 touched pipeline Python and no runtime file; these get the full saving.
  - An edit to one prelude or one runtime source compiles one member instead of 118.
  - Lowered units are still re-lowered (build.py:281), so the prebuild's floor stays.
- **First experiment.** After implementing, make a comment-only edit in pipeline/l3/lower.py and time `build.py rows.py`. The forecast of about 1 min, against 306-435 s on 12-11, is unverified.
- **Decision.** None: no DECISIONS entry governs the cache keys. (codex §3.1)

#### 6. Put the compiler's identity into the keys [process]

- **What.** Add `g++ -dumpfullversion -dumpmachine` and a hash of the preprocessed `#include "bella/runtime.hpp"` to `_object_key`, `_runtime_key` and the lowered key. Compute them once per process; header_macros already runs `g++ -dM -E` on that header.
- **Why.**
  - The keys hold CXX only as the string "g++" (build.py:159, 419, 865).
  - The host has g++ 16.2.1-3.fc44 (installed 2026-11-01); the image has gcc:16.2.0, pinned by digest.
  - `hb upgrade` patches the host nightly (workspace CLAUDE.md). A GCC, glibc or kernel-headers update would then mix objects from two toolchains in one binary with no rebuild.
  - Items 5 and 22 make the caches live longer, so this bites more often.
- **Cost.** 30 min.
- **Exactness risk.** None; it protects the evidence.
- **First experiment.** A CXX wrapper that reports another version must produce different keys.
- **Decision.** None; it follows "Pins are pins".

#### 7. Smoke job: cheap legs first [process]

- **What.** In the smoke job, run staging-check, eval1-corpus, eval2-corpus and int-test before `uv run make test`, or in a parallel job. targets-eval1 and targets-eval2 go too, but after the `closure.py --all-targets` step they need (Makefile:70-78). Lint already runs first.
- **Why.**
  - The smoke job's `make test` took 103.6 min in run 48924352369 and 134.5 min in run 48618044432 (7c51d5a).
  - Both red pushes of 12-10 (b91fe41, 7c51d5a) failed in eval2-corpus, after that step.
  - The legs to move take about 9 min together.
- **Cost.** 15 min of ci.yml edits.
- **Exactness risk.** None; same steps in a different order.
- **First experiment.** Note the next push's time to its eval2 step.
- **Decision.** None; the job's content is unchanged (DECISIONS 2026-11-13 and 2026-11-14).

#### 8. No debug info in the default runtime library [throughput]

- **What.** Build RUNTIME_FLAGS and PRELUDE_FLAGS (build.py:165, 177) without -g, or with -gsplit-dwarf. BELLA_KEEP_DEBUG gets its own -g library; the flags are in the key, so the two never mix.
- **Why.**
  - types.o is 20.39 MB: .debug_* 8.98 MB and .rela.debug_* 9.70 MB, about 92%, against 0.92 MB of code and data.
  - Across all 118 members, .debug_* is 490 MB against 65 MB of code and data.
  - libbella.a is 1,089,727,918 bytes and is linked `--whole-archive` into every program (build.py:1016), which is then stripped with `--strip-debug` (build.py:1006).
  - Each runtime-* directory is 2.1 GB, which bears on the 100 GB rule.
- **Cost.** 1-2 h.
- **Exactness risk.** -g does not change generated code; confirm once with -fcompare-debug. The tested binaries are already stripped. The link-time and build-time savings are unmeasured: relink-only C-6 builds took 8.48 s against 5.53 s for builds that found their binary (unsure).
- **First experiment.** Link one corpus case three times against each library, and time the library build both ways: about 15 min on a free machine.
- **Decision.** None recorded. Tell the author that debugging the runtime would then need the BELLA_KEEP_DEBUG library.

#### 9. The allocator: re-measure today's rows, then give the author current numbers [gate; held]

- **What.** Rerun today's rows under mishim.so (LD_PRELOAD), both timed and under callgrind, methods first. If the hold is lifted, add an allocator behind global operator new and delete (vendored mimalloc, which is MIT, or a size-class pool), with a switch back to plain new and delete for ASan and UBSan builds.
- **Why.** glibc plus operator new and delete, against CPython's allocator (start subtracted, approximate where the binary differs):

  | Row | Bella | CPython |
  |---|---|---|
  | strings (D form) | about 591 a turn | 445 |
  | methods | about 515 | at most 92 |
  | dicts | about 321 | at most 517 (Bella cheaper) |
  | json | about 65M for the row | 23.9M for its whole run |

  The hold rests on a mimalloc preload that cut json 11% and the others about 3% or nothing (DECISIONS.md:2504). That run came before typed method bodies, so it is out of date for methods. For strings and dicts it already shows that allocator instructions overstate time.
- **Cost.** The measurement takes hours. An own allocator: 1-2 days plus tests. Vendored mimalloc: about a day, plus a docs/licences.md entry (there is none yet) and build work.
- **Exactness risk.** None on observables: no case prints addresses, and getsizeof comes from sizes.cpp. The allocator must still raise MemoryError where the runtime detects a failure.
- **Correction to the lens.**
  - A class-level operator pair on Object reaches only object blocks. In methods that is about a third of the allocations: half of allocate_instance's 601,027 are the fields vector, and store_first's reserve adds 300,000 more.
  - The full effect needs global replacement, as mimalloc's override does.
  - free_tombstone (object.hpp:307-310) must change to match.
  - There are at least 271 `new X(` sites, not 150.
- **First experiment.** The preload rerun above.
- **Decision.** The change conflicts with the hold (DECISIONS.md:2504, "held until typed bodies and the str's layout settle"; TODO.md:746). The measurement needs no decision. Note that codex would defer the allocator (codex §4-deferred). The two reviewers disagree, which is why current numbers matter.

#### 10. A json plan of its own, on the runtime side [gate]

- **What.**
  - (a) Re-profile json at head, with cpy-json.cg beside it, and split it into building, dumps, collector and death.
  - (b) Fewer allocations: item 4's reserves, and a dict made at BUILD_MAP presized, as CPython's `_PyDict_FromItems` does.
  - (c) children_of fills a std::vector for each visited object (object.hpp:3475). Replace it with a tp_traverse-style callback that visits in the same order.
  - (d) In the encoder, escape_ascii's 280,000 `push_back(char)` calls become writes into a reserved buffer, and enter_marker gets cheaper.
  - (e) The allocator: item 9.
- **Why.**
  - json has no work-list item, and regions cannot reach it (section 1).
  - From the stale json.cg, the row is about 306M against CPython's about 200M (unverified start).
  - f_dumping is 307.1M inclusive:

    | Part | Cost |
    |---|---|
    | json.dumps | 100.3M (enter_marker 23.5M, escape_ascii 22.5M) |
    | the doc's death | 47.9M |
    | collections under look_for_signals | 47.3M |
    | build_map | 32.3M |
    | invoke_other (40,000 str calls) | 26.0M |
    | binary | 19.7M |
    | build_list | 15.1M |
    | the loop's own control | about 12M |

  - Over the whole run, the collector costs 55.1M over 12 collections; children_of is 42.1M inclusive, for 240,612 calls and 1,128,642 visits. CPython's gc costs about 32M.
  - Correction carried over from the dropped comprehension idea: about 95M of the 207M outside dumps is collector and death, which typing cannot touch.
- **Cost.** (a) an hour; (b) half a day; (c) 1-2 days; (d) half a day.
- **Exactness risk.**
  - (c) must keep each kind's visiting order exactly. design.md:175 takes unreachable objects "from each root in the order a walk first meets it", and that decides finaliser and clear order. The lens's "only as a set" is wrong; refmodel/objects.py's traverse methods fix the order.
  - (b) changes getsizeof but not iteration order.
  - (d) is output-identical, and the C-7 json cases hold it.
- **First experiment.** (a). If the collector is still about 55M, prototype (c) on children_of alone.
- **Decision.**
  - The order is the author's: A2 as amended on 2026-12-11 (DECISIONS.md:2502), and TODO.md:746 puts json after dicts.
  - The techniques themselves need no decision.
  - (e) runs into the hold.
  - Direct str() calls in the comprehension, in boxed code, would be Q89's option A, which was declined (DECISIONS.md:2510).
  - A change to the collector's schedule would be the author's (TODO.md:746).
  - (codex §1.2-json, §2.1, §2.3)

#### 11. Measure dicts' ceiling, and offer whole-body typing of strings and dicts [gate; needs the author]

- **What.** Give L3 and L4 forms for:
  - BuildList and BuildMap, empty first, printed as the boxed emitter prints them;
  - SetItem, with an exact-dict fast path (STORE_SUBSCR_DICT) and rt::setitem otherwise.

  Both rows would then get whole typed bodies around their range loop. Q89's direct calls and BINARY_OP_ADD_UNICODE follow, as L3 operations with fallbacks at the same site.
- **Why.**
  - The all-refusals census (bp3qofvgz.txt; it reflects ObjConst) finds strings' only refusal is "Let BuildList" (the empty `[]`), and dicts' only refusals are "Let BuildMap" and "Do SetItem".
  - With stand-ins for those three, typed_body returned a body with a RangeLoop for both rows. This is unverified: no C++ was generated and no lifetimes were checked.
  - Both loops are top-level (l3/lower.py:159, 550).
  - A whole body's loop code is the hand-patch's (FULL_BODY): C is 2,980 a turn, D 2,287.
  - dicts has no measured ceiling at all.
- **Cost.** More than half a day. The case-first rule needs rows for:
  - BUILD_MAP's key and value order and its hashing;
  - a list display's item lifetimes;
  - a store into a dict subclass and into a non-dict.

  concat_str lives in an anonymous namespace and must be exposed.
- **Exactness risk.**
  - The new operations must honour L2's moved masks and Release points, as the boxed emitter's op() does.
  - The SetItem fast path saves only check_sequence_key and overridden() (ops.cpp:2061-2069), which item 4 (2) also removes.
  - ADD_UNICODE saves at most about 84 a turn, minus its guard.
  - Reach beyond the two rows is small: each operation adds 0.2 to 0.4 points of statements.
- **First experiment.** Add the three operations as plain pass-through (about an hour). On a free machine, build bench/rows.py alone and confirm that "typed body of" appears for both rows. Then run callgrind: strings should come near C's 2,980, and dicts gets its first ceiling. That figure is useful whichever form the author keeps.
- **Decision.** Needs the author. It reorders Q89 1 B (DECISIONS.md:2510) and Q87 2 A (DECISIONS.md:2504) while the region step is under way (3854208, c0d9012). It is a new option, not on Q89's list.

#### 12. Measure what the gate measures: cache and branch events per row [process]

- **What.** For each row, run callgrind with `--cache-sim=yes --branch-sim=yes` on Bella and on CPython, plus a "nothing" run of each under the same flags. Track time per instruction against CPython's.
- **Why.**
  - Instruction ratios understate time: methods 1.33 against 1.9, dicts 1.11 against 1.33, strings 1.35 against 1.44, strings in the D form 0.97 against 1.03.
  - What exists today:
    - cpy-methods-cache.cg has cache and branch events: D1mw 129,427, Bcm 3,673,865, Bim 2,881,405.
    - methods9.cg has cache events only: D1mw 777,316, DLmw 148,754, with _int_malloc holding 62.65% and 37.48% of them.
    - methods6-cache.cg has branch events but predates typed bodies.
    - dicts7.cg and ceil2/*.cg have instruction counts only.
  - There is no callgrind or perf tooling in the Makefile, tools/ or bench/.
- **Cost.** Hours.
- **Exactness risk.** None. Callgrind's caches and branch predictor are simulated. perf is not installed (installing it needs the user's sudo), and perf_event_paranoid is 2.
- **First experiment.** Run methods and nothing under both simulations on both systems, and check whether _int_malloc's writes and the tombstoned frees explain methods' factor of 1.43.
- **Decision.** None.

#### 13. CPython against itself: a place's first run against its later runs, for each specialised family [process; CPython only]

- **What.** A probe generator that runs only under CPython 3.15.2. For each specialised family Bella imitates or will imitate (CALL_*, LOAD_ATTR_*, STORE_ATTR_*, LOAD_GLOBAL_*, BINARY_OP_*, COMPARE_OP_*, FOR_ITER_*, CONTAINS_OP_*), it runs one place once and then N times, with observers:
  - finalisers that log deaths;
  - logs of `__eq__` and `__hash__`;
  - raising properties;
  - a class changed late;
  - an attribute deleted from a finaliser.

  Every difference between a first run and later runs is a member of the D-38/D-42/D-44 to D-47 class. It goes into the step's own question at its start, with drafted words.
- **Why.**
  - Six of the twelve deviations registered from 12-03 to 12-12 are this class, and each surfaced late:
    - D-45 while building (DECISIONS.md:2498);
    - D-44, D-46 and D-47 through reviews after the step (DECISIONS.md:2496, 2500; 148 of 200 calls once warm).
  - Q89 adds three more specialisations.
  - The pinned CPython has 91 specialised forms in 18 families (.venv's `_opcode_metadata._specializations`). BINARY_SUBSCR no longer exists; it is part of BINARY_OP.
- **Cost.** 1-2 days for the framework, then about an hour per family.
- **Exactness risk.** None; it only measures. It says nothing about the compiled side, which each member still needs.
- **First experiment.** One or two hours on Q89's three specialisations, run cold and warm under CPython:
  - str(x) with a `__str__` that logs or raises, and an x that dies inside the call;
  - hex(x) with an `__index__`;
  - append of an object whose finaliser runs.

  If nothing differs, the region's direct calls bring no new registration. This can run now, niced.
- **Decision.** It keeps Question 86's A: every member is still asked (DECISIONS.md:2500). It moves the questions earlier; it does not reduce them. The format is the author's.

#### 14. Routine check builds: the existing hit checks, a forced-generic mode and shadow checks [verification]

- **What.**
  - (a) A `-D` build switch that is part of the object and library keys.
  - (b) make targets for BELLA_CHECK_SITE_HITS and BELLA_CHECK_INIT_ENTRY.
  - (c) BELLA_FORCE_GENERIC: every guard misses, or a seeded subset does. That covers is_function_of, method_at, attr_at, init_function, and the range and entry guards. Every fallback is exact, so outputs must still equal the recordings.
  - (d) Shadow checks: a typed operation without side effects also computes the generic answer and aborts on a difference. That covers machine-int arithmetic and py_mod, the target of a direct call, and field-slot reads.
  - Run nightly in its own job over the typed tests, C-3-106/108-110, C-6-32 and the rows. Run the six targets weekly.
- **Why.**
  - The defines exist only in runtime.hpp:1606-1680, types.cpp:852/867/890 and l3/lower.py:512. No Makefile target, workflow or test uses them. They were run once, by hand (DECISIONS.md:2506).
  - build.py has no way to pass a `-D`.
  - Forced misses reach any difference between an inline hit and the generic path at the same site: resume labels, hand-overs, and the D-45/D-46/RL-1208 orders.
- **Cost.** About a day, plus the switch. The define enters every key (build.py:858-865), so every library unit is recompiled for a check build.
- **Exactness risk.** None to shipped code. A shadow must never run program code, so exclude probes of tables whose keys are not exact strs (a str subclass's `__eq__`; RL-1203, D-48).
- **Correction.** RL-1204 to RL-1207 were build failures, which forced misses cannot reach.
- **First experiment.** Make is_function_of, method_at and init_function report no hit under the define. Build the programs of test_typed_slice and test_typed_methods, and C-3-108/109; their outputs must equal the recordings.
- **Decision.** None. (codex §3.5, §3.7)

#### 15. Split the nightly into parallel jobs, record test durations, move the cron off the hour [throughput]

- **What.**
  - Make the pinned job a matrix on the same image: pytest in 3-4 shards (a conftest hook reading BELLA_SHARD=i/N), the compiled corpus in 2 shards, and one job for the rest.
  - A final job checks that the shards' tests and cases add up to the full lists; mark-green needs every job.
  - Add `--durations=40` to pytest.
  - Move the cron to an odd minute, for example `17 1 * * *`.
- **Why.**
  - ci.yml:41 runs `make checks` with no -j, so the steps run serially.
  - Scheduled runs took 222, 217, 219 (failed), 161, 150, 180, 125 (failed), 168, 254 and 232 min from 12-02 to 12-12. The 12-12 run spent 147 min in pytest. The trend is not a steady rise.
  - The worst margin to GitHub's documented 6-hour job limit is about 106 min.
  - Nightly pytest took 6279, 5613, 6969, 6258, 9742 and 8807 s while the tests grew only from 1759 to 1876. No per-test durations exist; pyproject's addopts is only `-q`.
  - Runs were created between 09:42 and 17:30 UTC; the cause is unsure.
  - CLAUDE.md's "about two hours" is out of date.
- **Cost.** Half a day. Each shard builds the 1.09 GB library cold unless it is cached; that time on a 4-vCPU runner is unmeasured.
- **Exactness risk.** None: the same checks on the same image. The union job covers the risk of a shard silently missing tests.
- **First experiment.** One workflow_dispatch run with `--durations=40` and pytest in two shards.
- **Decision.** It keeps DECISIONS 2026-11-13 and 2026-11-14 (DECISIONS.md:1266), but the job's shape changes, so tell the author. The process lens's full check on every push amends DECISIONS.md:1181-1185 and needs the author.

#### 16. A selector from changed files to the checks the standing rules require [process]

- **What.** tools/checks_for.py BASE..HEAD prints the required checks and, on request, runs them one at a time:

  | Change | Checks |
  |---|---|
  | manifest or shim | closure and targets-closure |
  | new case | its legs, cold mypy, staging-check, and eval2-corpus if it joins eval2 |
  | prelude edit | the prelude source scans, and a grep of the tests for the file name |
  | stop implemented | the stale-stop grep |
  | evaluator or front end | targets-eval1 and targets-eval2 |
  | new name | missing_names and the stop tests |
  | filesystem case | tmpfs and btrfs |
  | runtime change | targets-compiled |

- **Why.**
  - Five of the six recent CI-red fixes trace to a check that a rule required: 4b5e663, cbf49cf, e77c152, 35abedf and cd6de8a. The sixth, f0aa1ba, was the runner's disk filling up.
  - Several of these rules live only in the session's memory notes.
- **Cost.** About a day.
- **Exactness risk.** None.
- **First experiment.** Build the table and replay it over those five commits.
- **Decision.** None; it mechanises DECISIONS.md:1181. (codex §3.8)

#### 17. Automatic reduction: self-test seed logs first, then programs [verification]

- **What.**
  - (a) Delta-debug a failing self-test seed's operation log: delete chunks while the divergence holds. World.apply replays the operation tuples.
  - (b) Later, render the minimal operations as a program, and write an AST reducer of our own that tests with eval2 wherever eval2 shows the difference.
- **Why.**
  - Seed 99991 was reduced by hand to three operations, and "the reduction to a program" is still going on (DECISIONS.md:2508). bkxgas00k still shows the divergence.
  - refmodel/selftest.py does no shrinking.
  - eval2 reproduced RL-1208's compiled order (review-log.md:1651).
- **Cost.**
  - Reducing the log: an hour or two.
  - Rendering it as a program: more than a day; there are 60 operation kinds and no renderer.
  - (b): about a day.
- **Exactness risk.** None. pysource-minimize would change uv.lock, which is a pin, and its support for 3.15's AST is unsure, so write our own.
- **First experiment.** Delta-debug seed 99991's log against the oracle. It is pure Python and can run now.
- **Decision.** None.

#### 18. One table of CPython 3.15's specialised families [gate and throughput]

This merges the gate lens's "direct operations as one table" with the typed-pipeline lens's "one specialisation table".

- **What.**
  - Each row of the table gives:
    - the L2 operation and its operand shape;
    - the guard: the exact type or the builtin's identity, with no version, since built-in types are immutable;
    - the C++ fast function and the generic fallback at the same site;
    - CPython's name for it: CALL_STR_1, CALL_BUILTIN_O, CALL_LIST_APPEND, CALL_METHOD_DESCRIPTOR_*, BINARY_OP_ADD_UNICODE, STORE_SUBSCR_DICT, BINARY_OP_SUBSCR_DICT/LIST_INT, TO_BOOL_*, COMPARE_OP_*;
    - the guard-failure classes to test.
  - From the table, generate:
    - L3's choice;
    - wf4's CALLS arities;
    - a BELLA_CHECK_DIRECT comparison;
    - one differential program per family;
    - one PassSpec per family.
- **Why.**
  - On strings, the boxed loop with direct calls (E, 2,515 a turn) is 672 below A (3,187), and the region with them (D, 2,287) is 693 below the region without (C, 2,980).
  - dicts7.cg, per turn: invoke_other 231, binary arithmetic 486, load_method 92.
  - wf4's CALLS table is kept by hand (pipeline/l4/wf.py:11-20), and RL-1205 was a wrong arity in it (review-log.md:1648).
  - The typed-bodies PassSpec obligation is a prose list that grows with every widening (l3/lower.py:495-504).
- **Cost.** 2-3 days, then about an hour per row.
- **Exactness risk.** Each guard must be CPython's, and each fallback must keep its temporaries' death order (RL-1208's class). Generated tests run one process per row. Hand-written cases are still required for new mechanisms.
- **Corrections.** "The setitem path 86" does not reproduce; it is about 127 a turn. The dicts estimate of 2,800 to 3,000 a turn is unmeasured.
- **First experiment.**
  - A static census of the call sites each family's guard would cover over the corpus and the targets.
  - Express the four families already built in the table, and check that the generated CALLS equals today's.
  - Item 13 tells which rows will bring questions.
- **Decision.**
  - Inside regions it falls under Q89 1 B.
  - In boxed bodies it reopens Q89 1, whose option A was declined (DECISIONS.md:2510).
  - A family whose specialised form differs observably from the generic one goes to the author (Question 86 A, DECISIONS.md:2500).
  - With four families built, the author may judge the table premature (A2's refinement (A), DECISIONS.md:2490).

#### 19. Keep the all-refusals census as a tool, with a baseline report [process]

- **What.** tools/typed_reach.py runs the rows, the drivers, the vendored packages and the corpus through the real L2 and a collect-all mode of pipeline/l3/lower.py, not a separate copy of the lowering. It calls the emitter's plan_direct (cpp.py) to tell which functions really get a typed body. Per function it reports every refusal and the greedy next family. A baseline report goes alongside.
- **Why.**
  - The lens's run took 39 s and found 1,225 functions, 974 passing the gates, and 44,244 statements; 318 fully lowering functions hold 1,587 statements (3.6%) (bp3qofvgz.txt).
  - The census of 2026-12-11 counted first refusals only, which codex objected to (DECISIONS.md:2502), and it is stale.
  - The lens's "107 s for 43 cases" is unverified.
- **Cost.** Half a day.
- **Exactness risk.** None; analysis only.
- **First experiment.** Run it before and after item 11's pass-through operations.
- **Decision.** None. Keep it a report, not a CI failure: the eval2 census baseline reddened two pushes on 12-10.

#### 20. A real boxed switch, then a generated differential of typed programs [verification]

- **What.**
  - (a) A test-only switch that turns typed bodies off, included in the lowered-unit key (build.py:281-283).
  - (b) A Hypothesis grammar of programs inside the typed subset, with adversarial variations:
    - bool and int subclasses passed to typed parameters;
    - globals and builtins rebound mid-loop;
    - a method replaced on its class;
    - attributes deleted;
    - finalisers that log deaths;
    - ints past 63 bits;
    - exceptions inside loops.
  - Stage 1 compiles only (L3, L4, wf4, then `g++ -fsyntax-only`). Stage 2 runs each program three ways: CPython, typed, boxed.
  - Typed differing from boxed means a defect of the typed path. Typed equal to boxed but differing from CPython means an older defect.
- **Why.**
  - There is no L3 or L4 evaluator, and the corpus holds the boxed path (typed-slice.md:111-118).
  - design.md:586 made such a generator phase 0's deliverable 4; design.md:440 says it was never built.
  - BELLA_ORACLE=off is not a boxed build: typed() has no gate on the oracle (cpp.py:855-857), and typed_body needs no types (l3/lower.py:526-555).
- **Cost.** (a) half a day; (b) three to four days.
- **Exactness risk.** None to emitted code. It needs an exclusion list for the registered deviations. Its runs are builds, so it needs a CI job of its own.
- **First experiment.** Calibrate at b5dee47 with a compile-only generator for the methods-row subset. RL-1204 (a default argument) is a fair target. RL-1205 and RL-1207 will be found only if the grammar deliberately draws wide arities and the emitter's own names.
- **Decision.** None to build it. Tell the author about the new nightly job. (codex §3.3 proposes the same switch; also §3.5)

#### 21. Narrow the keys after header edits [throughput; low to medium]

- **What.**
  - (a) Take the header bytes out of the lowered-unit and entries keys (build.py:281, 327, 387). The emitter reads the headers only through header_macros (cpp.py:86-97), which is already its own part of the key. Add a guard test that fails if pipeline code reads header text any other way.
  - (b) Optionally, move the typed helpers into bella/typed.hpp.
- **Why.**
  - (a) 19 of the 33 header commits touched no pipeline file.
  - (b) Only 3-4 of the 16 header commits since 12-09 edited typed helpers.
- **Cost.** (a) about an hour; (b) half a day to a day.
- **Exactness risk.** None, while the emitted text depends on the headers only through header_macros.
- **First experiment.** Compare the lowered text of a few modules across generations on either side of a header-only edit.
- **Decision.** None. Side note: prune-builds never prunes build/compiled/lowered, which holds 18,644 files and 2.0 GB.

#### 22. Per step, skip corpus cases whose proven result still holds [throughput; needs item 5]

- **What.** A record per case: the link key, the case's sha, the expected-output sha, the harness's sha, the runner environment, and the outcome PASS. A per-step `--skip-proven` option skips a case whose record matches. The nightly and gate claims never use it.
- **Why.** Without item 5, no binary survives a pipeline edit.
- **Cost.** 3-5 h. It also needs a never-skip field in the case header, which does not exist today (harness.py:95-121).
- **Exactness risk.** A stale PASS survives until the nightly if the record misses an input.
- **Smaller saving than the lenses said.** The link key exists only after lowering, so the floor of about 5.5 to 8 s a case is still paid.
- **First experiment.** Count, over the last three corpus runs, how many cases' unit keys were unchanged.
- **Decision.** Per step only, and tell the author (DECISIONS.md:1181). With item 1 adopted it matters less.

#### 23. Memoise the oracle's verdict [throughput; needs the author]

- **What.** Store the oracle's types, keyed on the program's modules, the oracle's own sources, the mypy version and the flags. Verify on lookup against the hash of every file in result.graph.
- **Why.** build.py:958 runs the oracle on every build. The lens measured 1.66-1.76 s per call; design.md:394 says about a second.
- **Cost.** 3-4 h. A no-op fast path would take a day more and carries a high risk of stale verdicts.
- **Exactness risk.** None on a hit with a complete key. A stub or module that is followed but not recorded would serve a stale verdict.
- **First experiment.** Check that two runs on unchanged inputs give identical JSON over 20 cases.
- **Decision.** It touches the rule "No incremental cache ... Each run is the same run" (oracle.py:122-127; design.md:394), so it needs the author. Item 2 shrinks its effect.

#### 24. The region in a general form, with boxed pass-through [reach; scope needs the author]

- **What.** A typed region is any maximal run of statements that lower. A statement that does not lower is emitted inside the region by the boxed emitter.
- **Why.** It helps reach, not the gate.
  - 159 functions that pass the gates contain a general loop, and they hold 35% of the statements.
  - The lens's cumulative sequence (3.6% rising to 52.0%) could not be reproduced (unsure).
- **Cost.** 2-3 days beyond the region step.
- **Exactness risk.**
  - The loop is still emitted twice, because a range guard resumes into a boxed copy of it.
  - Mixing boxed Ref temporaries and typed Owned ones at each boundary is hand-over work of RL-1208's kind.
  - A try statement passed through rules out MarkedFrameGuard (typed-slice.md:190).
- **First experiment.** Count, with item 19, the loops that pass-through would add.
- **Decision.** It extends Q89 1 B and stages A2's port of the emitter onto L4 (DECISIONS.md:2490). The scope is the author's.

#### 25. Draft the next questions on the gate's path while a step builds [process; low]

- **What.** Draft the json question now, from item 10's profile, and the allocator question, from item 9's numbers.
- **Why.** The work list has no json item (DECISIONS.md:2502-2504), and TODO.md:746 holds the allocator.
- **Cost.** About an hour each.
- **Exactness risk.** None.
- **First experiment.** Draft the json question.
- **Decision.** Format and cadence are the author's.
- **Dropped parts.**
  - The process lens's registration card is already practised: verdict rows such as RL-1201 and RL-1208 carry what it asks.
  - "One plan for the rest of the gate" runs against A2's amendment of 2026-12-11 (DECISIONS.md:2502).

#### 26. A charter for reviews of typed steps [process; low]

- **What.**
  - A typed step's review asks first for differences between the typed build and its boxed twin.
  - A script labels each finding provisionally "typed path's" or "boxed too".
  - One review per gate row.
- **Why.**
  - Reviews of typed steps found few defects the step itself made: A55 2 of 6, A56 0 of 2, A57 0 of 1, A58 2 of 4.
  - Reviews of C transcriptions found many: G52 3 of 5, G53 6 or 7 of 7, A54 7 of 8 (review-log.md:94-97).
- **Cost.** Half a day, after item 20a.
- **Exactness risk.** None, as long as an external review still covers every row.
- **First experiment.** Run A58's eight programs through the script at b5dee47.
- **Decision.** The cadence and the reviewer are the author's (the batching rule of 2026-11-22).

#### 27. eval3, an evaluator for L3, now [verification; lowest]

- **What.** An evaluator for L3's typed bodies.
- **Why.** None exists (typed-slice.md:111-113). eval2-corpus takes 242 s against the compiled corpus's 1978 s or more.
- **Cost.** 2-3 days.
- **Exactness risk.** It could share the lowering's misreadings. Most of A58's typed defects sat below L3 (RL-1205 in wf4, RL-1207 in the emitter), so eval3 would probably have caught at most one of the four.
- **First experiment.** An eval3 for the slice's statements, checked against C-6-32.
- **Decision.** C2's evaluators come "by need" (DECISIONS.md:2490). Building one now is the "real choice" that entry reserves for the author.

### 3. Dropped ideas

**1. Typed bodies borrow their locals at sites, as CPython's LOAD_FAST_BORROW does (a first slice of C6). Dropped: the premise is partly wrong.**
- Each frame's own release of `self` at return is still a non-final decref while the caller holds the object:
  - construct_direct shares the object into `__init__` (runtime.hpp:1693-1700);
  - f_methods_body shares p into moved (rows9.cpp:1030-1043).
- So possible_root stays near 300,000 calls, and item 3's tombstones remain.
- What is left is about four incref/decref pairs a turn, 65 to 90 instructions (about 3%).
- It brings C6 forward against A2's order, and C6 comes with certificates and a PassSpec, which the estimate left out.
- The proposed f_locals case would stop by name under E-02 (dialect-spec.md:76).

**2. Type comprehension bodies, with loops over an iterator's kind, for json. Dropped: the mechanism does not follow from the profile.**
- About 95M of the 207M outside dumps is collector and death, which typing cannot touch.
- Typing reaches only the dispatch around build_map, invoke_other, binary and build_list, not the work inside them.
- The reachable levers are on the runtime side; they are item 10.
- methods, not json, is the worst row.

**3. Replace EnterGuard with guards at each site, so only loops are duplicated. Dropped: the premise is false.**
- int_compare falls back to `is_true_obj(compare(...))` (runtime.hpp:1504-1519), an identity test against True. An int subclass whose `__lt__` returns a truthy non-bool would take the wrong branch.
- It reverses the author's mechanism of 2026-11-03 (DECISIONS.md:637).
- It gains no speed: fib is already 0.46.
- What is left for later: dropping the boxed twin, for code size, in functions whose only jump back is EnterGuard.

**4. Call sites in the runtime that specialise themselves, for boxed code. Dropped: it conflicts with a recorded decision and lacks evidence.**
- It re-proposes Q89's option A, which was declined (DECISIONS.md:2510).
- E's measurement skipped append's method load, which a runtime site cannot skip, so E is not evidence for this form.
- Each BELLA_SITE adds 26 to 62 bytes of code.
- It moves no gate row.

**Parts dropped from ideas that were kept:**
- hot-path fix (4) for str is done in 46c3491, and (5) belongs to the Q89 step;
- an allocator as a class-level operator pair alone falls short;
- the claim that the json collector's order matters "only as a set";
- RL-1204 to RL-1207 as evidence for forced misses;
- the process lens's registration card, which is already practised;
- the typed-pipeline lens's note that codex did not run.
