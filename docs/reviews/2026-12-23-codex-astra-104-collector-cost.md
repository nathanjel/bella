# Worker 13 — cycle collector

Started with CLAUDE.md and the phase 2.5 profile. Baseline collection measurements pending. No network, nightly query, broad suites or make targets.

## Initial checks

* `.venv/bin/python -V` and `valgrind --version` gave 3.15.2 and 3.28.1.
* `PYTHONHASHSEED=0 .venv/bin/python -P -s -c 'import gc; print(gc.get_stats(), gc.get_threshold()); x=[{}, {"a":1}, tuple(["a","b"]),tuple([[]]), lambda:None]; print(list(map(gc.is_tracked,x))); gc.collect(); print(list(map(gc.is_tracked,x)))'` gave thresholds (2000, 10, 10) and True True False True True both times. Objects/tupleobject.c:138 checks exact tracked fully constructed tuples, every item unable to be tracked. Python/gc.c:1517 calls that on survivors and :1526 states that dict untracking ended in 3.14.
* `.venv/bin/python val/gc/measure.py cp` first hit _getframe(1) with no caller at exit. Using _getframe().f_back passed all seven byte and status checks. Callback logs in val/gc/raw/*.cp, columns phase, generation, tracked at start, candidates, collected, uncollectable. Before/after rows are get_stats by generation, triples of collections, candidates, collected. CPython's generation selection includes objects never released above zero. The wrapper's own imports, script loading and gc.get_objects() affect it. Later shutdown passes without callbacks are outside this count.
* `.venv/bin/python -c 'from val.gc.count import instrument; instrument(open("runtime/include/bella/object.hpp").read())'` caught a nonunique substitution, passed after narrowing it.
* `bash val/gc/build.sh gcbase` requested the unchanged build. The measurements use the fixed input, cwd and environment of targets/run_targets.py. No CPU pinning.

Section 9 holds PEP 442 and synchronous full collection, D-04 leaves counts to Bella. Keeping both counts and order for the same heap. Sections 9 and 11 (D-07, D-18, D-36) and test_exit_steps.py constrain shutdown. runtime/src/call.cpp:4376,4417,4452,4471 run an enabled-only pass with callbacks, then three unconditional passes without them after removing modules and restoring builtins, after clearing remaining globals and sys/builtins, and after releasing interpreter state. Each release can expose new garbage. RL-222 covers traceback frame cycles, RL-1049 the order of the unreachable list, RL-942 the references omitted by class traversal. runtime/prelude/gc.py:169 and :193 stop by name for is_tracked and freeze respectively. Neither is used as an optimization.

## Tests before implementation

* `.venv/bin/python -c 'from pipeline.tests.test_collector_cost import _rings; print(_rings())' > val/gc/raw/rings.py`, then `PYTHONHASHSEED=0 .venv/bin/python -P -s val/gc/raw/rings.py` passed. 28 shapes times two resurrection choices, start/weak/final/stop on all 56. The 0,1,7,257 isolated rings gave 0,2,14,514 then 0 each time.
* `PYTHONHASHSEED=0 .venv/bin/python -P -s pipeline/tests/collector_cost/automatic.txt` passed. No deaths while disabled or threshold zero, all 366000 finalised by the last collection.
* `.venv/bin/python -m pytest -q -p no:cacheprovider refmodel/tests/test_trial_deletion.py` passed twice on the original collector. `.venv/bin/ruff check refmodel/tests/test_trial_deletion.py` initially reported a loop closure, then passed after extracting the tracer. `.venv/bin/python -m mypy refmodel/tests/test_trial_deletion.py` passed both times.
* `.venv/bin/ruff check pipeline/tests/test_collector_cost.py val/gc/*.py` passed. `.venv/bin/python -m mypy pipeline/tests/test_collector_cost.py val/gc/*.py` initially failed resolving slots then reported an annotation in slots and one in summary. Using importlib to load the wrapper and annotating rows passed.
* `make -n object-test-reentrancy PY=$PWD/.venv/bin/python` printed the compile, reference, ASan and diff commands for the slot script.

## Callgrind controls

* `.venv/bin/python val/gc/measure.py cpy` and `.venv/bin/python val/gc/summary.py cpy` passed the seven programs and whole-Ir reconciliations. cpy.csv shows inclusive gc_collect_main intervals. The six programs have six 43-Ir checks in total, early returns before a collection (Python/gc.c:1444-1459), retained as raw entries. The raw counts differ from callback runs because those import the wrapper and use a different load path. Python/gc.c:1475 suppresses callback reporting on shutdown collections.
* `.venv/bin/python val/gc/measure.py gcbase nothing` first ran before the link finished (127), then passed. `costs("nothing","gcbase")` gave 34812010 whole Ir, 1445977 startup trial Ir and 1300116 exit trial Ir across four passes. `costs("cli_easy_slugs","gcbase")` first asserted on the incomplete log, then passed with 138635229 whole and eight collections. Profile.read on the slugs dumps showed repeated children_of work through both mark and black scan.
* `.venv/bin/python -` calling test_collector_cost._run on automatic.txt under CPython passed the Linux resident-set bound. A fresh supervisor reads RUSAGE_CHILDREN for the program alone.

## Unchanged compiled programs

* `bash val/gc/build.sh gcbase` returned built gcbase. `.venv/bin/python val/gc/measure.py gcbase NAME` for each of the six drivers in registry order passed, as did nothing. All Callgrind runs serial. `.venv/bin/python -` calling val.gc.summary.costs in that order and writing val/gc/raw/base.json reconciled each whole total with its log. SCC check on a graph with one self edge, one pair and two upstream vertices passed.
* Registry order slugs / check / sales / toml / tokens / markdown. Trials 8 / 9 / 8 / 9 / 9 / 10. Trial Ir 19114632 / 26328943 / 21960441 / 33171427 / 23409759 / 38763775. Six-program total 162748977 of 1524317118 whole, 247208955 inclusive of collect_cycles_held. Split of trials 8676974 before driver, 53075903 top-level imports, 10927304 run, 90068796 exit. Run has just two trials, check and markdown.
* `bash val/gc/count.sh countbase` started a separate instrumented build using the copied include tree under val/gc/raw/countbase. Counters only, -O0, the trial in a separate translation unit to reuse the same counted constructors on the second pass. Callgrind uses the ordinary optimized binaries.

## Probe checks

* `.venv/bin/python val/gc/measure.py countbase nothing` and `.venv/bin/python val/gc/measure.py countbase cli_easy_slugs` passed, checked by counters() and costs() on the first binaries. Empty startup had 2633 marks, 831 tentative white visits and no deaths. Slugs visited 10263 functions across its marks. Of 5592 function roots 2383 had no walked child and 179 were on cycles in the graph the collector actually walks.
* Enlarged the wide ring to 65537 repeated edges, then regenerated rings.py and ran it under the same CPython command. `cmp val/gc/raw/rings.out val/gc/raw/wide.out` passed. This exercises the fallback past a bounded edge cache.
* Normal build artifacts from wbuild moved from bench and targets/drivers to val/gc/raw/gcbase after measurement. No generated files left beside their source.

## Before the header

* `bash val/gc/count.sh countbase` passed seven counting builds and byte/status checks. `.venv/bin/python val/gc/summary.py gcbase` passed including the call edges from run_scheduled_collection, triggers and phase totals. `.venv/bin/python -` summing counters over the six drivers found 15 trials freeing nothing, 175768 marks, 145479 black scans, 57489 tentative whites and 30289 final whites. Largest graph 16626 edges, largest reached set 8104 objects.
* Chose to change one thing, the trial traversal. Keep roots, thresholds, all passes, final white ordering, callbacks and return calculation. A bounded cache of 32768 edges covers every measured trial. Marking saves true counts. Every positive residual is an external reference, so scan black once from those seeds, then take what remains in the previous DFS order. No user code runs while edge lists are reused. Resurrection detection must read everything afresh.
* `.venv/bin/python -m pytest -q -p no:cacheprovider refmodel/tests/test_trial_deletion.py refmodel/tests/test_cases.py` passed all 73 after changing refmodel/collector.py, the implementation to which GcState in refmodel/objects.py delegates the trial.

## Implementation and reference checks

* `.venv/bin/python3 -m refmodel.selftest --seed N` for N = 20261031, 13, 20261223 passed before changing the header. Each ran 5040 operations over 84 worlds, with 1172, 1182, 1210 deaths in CPython's order (collection as a multiset).
* Saved ordered ranges and true counts in the trial. The mark queue grows at the back. A count is borrowed as a range index only once its final trial value has decided whether to seed black traversal. Zero asks the original visitor. The index is bounded even when all ranges are empty. The ordered white DFS still starts from the original roots. All counts and flags are restored before weak processing. The extra cost is a 16-byte mark instead of an 8-byte pointer on this platform and at most 32768 stored child pointers. The mark queue also replaces the mark stack, and a single walk stack serves black and white. Storage is local to the trial.
* `git diff --check` passed. `.venv/bin/ruff check refmodel/collector.py refmodel/objects.py refmodel/tests/test_trial_deletion.py pipeline/tests/test_collector_cost.py val/gc/*.py` and `.venv/bin/python -m mypy` on those paths passed. `.venv/bin/python val/gc/compare.py` reconciled CPython callbacks with generation statistics, then ruff and mypy on val/gc/*.py passed again. `.venv/bin/python -` checked probe substitutions against the new header. Only comments and unused stack iterators differ outside the trial. The new probe also checks each saved range against children_of, including order and duplicates.
* `bash val/gc/build.sh gcnew` and the sequence in `bash val/gc/check.sh` requested, results pending.

## Reading the data

[Original trials](gc/gcbase.csv) and [original kinds](gc/gcbase-kinds.csv) have one row per pass or per kind in that pass. Objects counts constructed Object headers still live, including immortals, excluding tombstones, not tagged words. Containers is the runtime's containers_alive sample, previous its value at last collection end, after at this end. Slots includes dead tombstones, live excludes them, roots additionally excludes objects the walk skips. Recent counts candidates removed at death and compacted counts tombstones already removed, since the preceding buffer drain. A threshold pass can have fewer live roots than the threshold on entry because it is scheduled at a release and runs at the next look. Every pre-exit pass has run_scheduled_collection enclosing the collected instructions. No driver or library explicitly collected. Each exit has one enabled and three shutdown passes.

Mark and black count object expansions. White counts tentative white expansions even if later blackened. Restore counts extra visits to white child lists for count restoration. Take counts actual white visits. Unreachable is the list before callbacks. Collected is the reported count, including any weak holders the callback step freed. Freed counts actual Object destruction during the held collection, including released children outside the trial and temporaries. Remaining is the end-of-pass object count. The trial and collection Ir columns are inclusive trial_deletion and collect_cycles_held (regular and shutdown clone), the latter including the former. They exclude the outer start and stop callbacks. Program Ir repeats for each row. Split at m_main::module_body, the last top-level import_name return as counted from the AST, then flush_io as in the original profile. Imports reached later count in run.

[CPython wrapper](gc/callbacks.csv) has the generation and start heap from len(gc.get_objects()), then stop info. Starting stats in all seven were 4 young collections, 9092 candidates, 98 collected, zeros in older generations. Up to the driver's return all new collections were young. At exit one full pass reported, on all seven. [Direct CPython](gc/cpy.csv) instead counts gc_collect_main entries by Callgrind, no wrapper. It has no Bella trial phase. No internal CPython phase visit or SCC count is exposed by callbacks.

The SCC check uses the exact directed edges that mark walked, including repeated references. Cyclic means a component of size above one or a self edge. Leaves have no such outgoing edges. This is a snapshot, not proof about future mutations. Among the 87641 root occurrences 81685 were off cycles and 46168 were leaves. 20594 tombstones were in the buffers. The earlier removals were 80707 recent and 4097 compacted. 41696 roots were functions (1357 cyclic), 12756 builtins (0), 8403 tuples (214), 6015 instances (460), 4764 cells (341), 4709 dicts (555), 2094 classes (2094), 236 methods (198), 22 frames (6). A function can lead back through globals, a writable attribute, an annotation or a closure, even without defaults. Exact immutable tuples solely of exact strings or immediate values cannot return to themselves. A plain dict of exact strings and immediates is a leaf only while its entries stay that way. An acyclic child may still be in the garbage held only by a cycle. Skipping it from traversal would change counts. No tracking change.

| Program | Passes | No deaths | Largest entry heap | Largest container count | Deaths before shutdown in trials and subsequent collection phases | Deaths overall in collections | Reported |
|---|---:|---:|---:|---:|---:|---:|---:|
| slugs | 8 | 2 | 31631 | 12091 | 220 | 6507 | 3353 |
| check | 9 | 2 | 38401 | 14851 | 220 | 10033 | 5048 |
| sales | 8 | 2 | 36385 | 14451 | 220 | 6972 | 3454 |
| toml | 9 | 3 | 42852 | 17616 | 220 | 14012 | 7029 |
| tokens | 9 | 3 | 36828 | 15177 | 220 | 7917 | 4145 |
| markdown | 10 | 3 | 48233 | 18460 | 226 | 14181 | 7261 |
| nothing | 5 | 3 | 11059 | 4633 | 0 | 383 | 182 |

Entry samples are not a high-water mark or a prediction of retained bytes under a different schedule. Delaying the trigger risks holding arbitrarily large referents. The existing quarter rule has an explicit scheduling test in refmodel/tests/test_cases.py.

## Interim optimized measurements

* `.venv/bin/python -` calling costs for both tags on nothing and slugs and comparing the first five new drivers with base.json passed the phase and instruction reconciliations. Trial savings 1107936 on empty, 8179716 slugs, 11798082 check, 9596102 sales, 15036316 toml, 10241917 tokens.

## Optimized instruction counts

Both `bash val/gc/build.sh gcnew` and `.venv/bin/python val/gc/measure.py gcnew NAME` for each of the seven programs passed. Outputs, stderr and status match recordings. `.venv/bin/python -` calling costs on all seven, writing raw/new.json and comparing with raw/base.json, passed whole-Ir and trigger checks. The artifacts were moved under val/gc/raw/gcnew.

| Program | Passes | Trial before | Trial after | Trial saving | All Ir before | All Ir after | Whole saving |
|---|---:|---:|---:|---:|---:|---:|---:|
| slugs | 8 | 19114632 | 10934916 | 42.79% | 138635229 | 130500190 | 5.87% |
| check | 9 | 26328943 | 14530861 | 44.81% | 311218825 | 299859118 | 3.65% |
| sales | 8 | 21960441 | 12364339 | 43.70% | 178570548 | 169169092 | 5.26% |
| toml | 9 | 33171427 | 18135111 | 45.33% | 273219475 | 257918111 | 5.60% |
| tokens | 9 | 23409759 | 13167842 | 43.75% | 180038298 | 169928967 | 5.62% |
| markdown | 10 | 38763775 | 21364190 | 44.89% | 442634743 | 425106414 | 3.96% |
| nothing | 5 | 2746093 | 1638157 | 40.35% | 34812010 | 33710073 | 3.17% |
| six | 53 | 162748977 | 90497259 | 44.39% | 1524317118 | 1452481892 | 4.71% |

| Six programs | Trial before | Trial after | Difference |
|---|---:|---:|---:|
| startup | 8676974 | 5397632 | 3279342 |
| imports | 53075903 | 33165868 | 19910035 |
| run | 10927304 | 6673231 | 4254073 |
| exit | 90068796 | 45260528 | 44808268 |

The six save 72251718 trial Ir. The enclosing collect_cycles_held falls from 247208955 to 174997077. The whole-program drop is 71835226 Ir. User instructions under Callgrind do not establish wall-clock speed or cache effects.

## Focused regression tests

* `.venv/bin/python val/wtest.py pipeline/tests/test_collector_cost.py pipeline/tests/test_cycle_collector.py pipeline/tests/test_exit_steps.py pipeline/tests/test_kept_frames.py pipeline/tests/test_weakref.py` returned 0, all 16 passed. Both children of the automatic test passed the 192 MiB Linux RSS limit. The wide ring exercised repeated edges beyond the cache. Counts, callback order, weak resolution and resurrection agreed with CPython.

## Paired counts and repeats

* `bash val/gc/count.sh countnew` and `.venv/bin/python val/gc/summary.py gcnew` passed, including comparing every saved child range with a fresh children_of in the probe. [New trials](gc/gcnew.csv) and [kinds](gc/gcnew-kinds.csv) have the same columns as before. `.venv/bin/python -` comparing the two CSV pairs confirmed all 58 passes equal on triggers, phases, buffers, live containers before and after, marks, edges, black expansions, white objects taken, collected numbers and all 953 per-kind rows. Six programs still have 175768 marks, 145479 black scans, 30289 final whites and 30290 reported. The 57489 tentative white visits and 30289 restoration walks both drop to zero. The new pass copies back one saved count per mark. The empty control still has 4242 marks, 4060 black visits and 182 white objects. Its 1043 tentative visits and 182 extra walks drop to zero.
* `.venv/bin/python val/gc/compare.py` first stopped on a one-object difference in the total heap census. All differing raw fields remain in the CSVs and comparison output. Non-container-inclusive deaths were 59622 before and 59624 after. At the second exit collection TOML had 13184 vs 13185 and Markdown 13200 vs 13201. In each, one more object was already present on entry and the end heap counts agree. `.venv/bin/python -` alternating the two binaries four times apiece at the same path (reproducible via val/gc/recheck.py) returned matching bytes and status all 16 times. Death counts varied even for the same binary. TOML before 13184,13184,13185,13183 and after 13184,13183,13184,13184. Markdown before 13202,13198,13200,13201 and after 13203,13198,13202,13199. All repeat container and reported counts match. `.venv/bin/python val/gc/compare.py > val/gc/raw/check-counts.log` now prints the full-heap differences separately, checks all deterministic counters and verifies the repeated collection results. Passed.
* `.venv/bin/python val/gc/order.py` compared ordered graphs across processes. The first different edge in each of 16 differing passes came from a set, in 15 cases a set visiting functions. `.venv/bin/python -` calling order.check for repeats 0 and 1 of each binary found varying set order on both builds of both programs. The probe's within-process range comparison never differed.
* Ruff passed after adding the repeated census. Mypy first reported duplicate module names, then reused loop variable types. Corrected imports and names, then `.venv/bin/ruff check val/gc/*.py` and `.venv/bin/python -m mypy val/gc/*.py` passed on all eight scripts.

## Header checks

`.venv/bin/python val/gc/objects.py` took a slot, read each recipe with make -n and ran the commands individually. Exit 0. [Commands and results](gc/raw/objects.log) include all compiler and diff invocations.

* `.venv/bin/python runtime/tests/object_differential.py --cxx g++ --std c++26 --iterations 3000` passed, 3000 operations and 1054 deaths.
* Same with `--cycles` passed, 3009 operations and 1116 deaths.
* Same with `--iterations 1000 --sanitize` passed, 1020 operations and 356 deaths.
* Same with `--iterations 1000 --sanitize --cycles` passed, 1029 operations and 361 deaths.
* object-test-reentrancy passed. ASan/UBSan header output matched CPython.
* object-test-state passed. ASan/UBSan header output matched the model.

## Phase and CPython totals

The four Bella counts are startup / imports / run / exit, the same in both builds. Wrapped CPython includes load through the last reported callback. The tracked sample is the largest start sample. The last two columns come from the separate direct CPython Callgrind runs, excluding 43-instruction early returns. The instructions include all phases of gc_collect_main. The closest Bella measure in the CSV is collection_ir.

| Program | Bella | Wrapped passes | Candidates | Collected | Zero | Tracked | Direct passes | Direct Ir |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| slugs | 1 / 3 / 0 / 4 | 4 | 18143 | 75 | 1 | 11492 | 10 | 18073330 |
| check | 1 / 3 / 1 / 4 | 5 | 21585 | 195 | 2 | 12683 | 11 | 23765462 |
| sales | 1 / 3 / 0 / 4 | 4 | 18947 | 47 | 1 | 12066 | 10 | 21872050 |
| toml | 1 / 4 / 0 / 4 | 7 | 30063 | 187 | 4 | 15459 | 14 | 32405246 |
| tokens | 1 / 4 / 0 / 4 | 4 | 17613 | 100 | 1 | 11342 | 11 | 21056952 |
| markdown | 1 / 4 / 1 / 4 | 7 | 26821 | 379 | 3 | 14332 | 14 | 30373164 |
| nothing | 1 / 0 / 0 / 4 | 2 | 11175 | 39 | 1 | 8852 | 6 | 8628333 |

* `.venv/bin/python -` grouping val.gc.compare.read rows by name and phase gave the table above. All wrapper observations had zero uncollectable.
* `.venv/bin/python val/wcase.py C-9-` passed 24/26 on first run. C-9-10 and C-9-13 both hit the 120 second limit. No recorded output changed.

## 1. Files

* `refmodel/collector.py` models the positive-count black scan and ordered white traversal over the saved children.
* `refmodel/objects.py` states the lifetime of those children for GcState.
* `runtime/include/bella/object.hpp` implements the trial with count restoration and bounded child storage.
* `refmodel/tests/test_trial_deletion.py` sweeps three-object graphs and outside owners against independent tracing.
* `pipeline/tests/test_collector_cost.py` generates the two-sided programs and checks whole output, status and peak RSS.
* `pipeline/tests/collector_cost/rings.txt` exercises the generated cycles, finalisers, weak references, resurrection, callbacks and counts.
* `pipeline/tests/collector_cost/automatic.txt` exercises enable, disable, thresholds and sustained cyclic garbage.
* `val/REPORT.md` records measurements, checks and decisions left open.
* `val/gc/build.sh` builds the ordinary programs under wbuild with target settings.
* `val/gc/check.sh` sequences focused checks and probe builds with the slot wrappers.
* `val/gc/objects.py` runs the four sets of object test commands under the slot.
* `val/gc/count.sh` builds and runs the counted programs serially after measurement.
* `val/gc/count.py` instruments a private header copy and compiles the counting probes.
* `val/gc/driver.py` imports the CPython script as main and logs collection callbacks and statistics.
* `val/gc/measure.py` runs the programs one at a time and compares the recorded streams and status.
* `val/gc/summary.py` reconciles instruction counts and computes strongly connected components.
* `val/gc/compare.py` checks matching rows, repeated counts and wrapper statistics.
* `val/gc/recheck.py` reproduces the repeated heap census at a common executable path.
* `val/gc/order.py` compares the order of the edges walked across runs.
* `val/gc/kinds` maps numeric tags in the probe to runtime names.
* `val/gc/callbacks.csv` records each CPython callback pair.
* `val/gc/cpy.csv` records each direct CPython Callgrind entry.
* `val/gc/gcbase.csv` records baseline Bella measurements per pass.
* `val/gc/gcnew.csv` records optimized Bella measurements per pass.
* `val/gc/gcbase-kinds.csv` breaks baseline roots, cycle membership, leaves and visits down by kind and pass.
* `val/gc/gcnew-kinds.csv` gives the same breakdown after the change.
* [val/gc/raw-files.txt](gc/raw-files.txt) lists generated measurement files under val/gc/raw, one line per file. These are local scratch data. Normal compiler and test caches stay in place.

## 2. Check commands and outcomes

The individual commands, counts, initial errors and corrections are recorded in the chronological sections above. The target order in those commands is cli_easy_slugs, cli_tricky_check, data_easy_sales, data_tricky_toml, service_easy_tokens, service_tricky_markdown plus nothing. The per-program command lines including Callgrind switches are in measure.py. The Makefile recipe commands and result lines are in [objects.log](gc/raw/objects.log).

* `.venv/bin/python -m pytest -q -p no:cacheprovider refmodel/tests/test_trial_deletion.py refmodel/tests/test_cases.py` passed 73.
* `.venv/bin/python3 -m refmodel.selftest --seed N` passed all three seeds above.
* `bash val/gc/build.sh TAG` passed for gcbase and gcnew. `bash val/gc/count.sh TAG` passed for countbase and countnew.
* `.venv/bin/python val/gc/measure.py TAG [NAME]` passed all seven for each of cp, cpy, gcbase, countbase, gcnew and countnew. The two count runs were invoked by count.sh.
* `.venv/bin/python val/gc/summary.py TAG` passed for cpy, gcbase and gcnew. `.venv/bin/python val/gc/compare.py` and `.venv/bin/python val/gc/order.py` completed with the variations detailed above.
* `bash val/gc/check.sh` launched the tests, second counting run, object checks and compiled cases sequentially. Results are taken from the individual exit codes in [checks.log](gc/raw/checks.log).
* `.venv/bin/python val/wtest.py pipeline/tests/test_collector_cost.py pipeline/tests/test_cycle_collector.py pipeline/tests/test_exit_steps.py pipeline/tests/test_kept_frames.py pipeline/tests/test_weakref.py` passed 16.
* `.venv/bin/python val/gc/objects.py` passed lockstep, sanitized, reentrancy and state.
* `rg -l 'import gc' conformance/cases | sort` found 16 cases, eight in section 9 and eight elsewhere.
* `.venv/bin/python val/wcase.py PREFIX` for C-3-113_, C-3-12_, C-3-82_, C-6-28_, C-6-36_, C-7-06_, C-7-11_ and C-7-77_ passed 1/1 each.
* `.venv/bin/ruff check refmodel/collector.py refmodel/objects.py refmodel/tests/test_trial_deletion.py pipeline/tests/test_collector_cost.py val/gc/*.py` passed. `.venv/bin/python -m mypy` on those paths passed, 12 files.
* `git diff --check` passed. `git status --short`, `git diff --stat` and `git status --short --untracked-files=all -- pipeline refmodel runtime` showed only the files listed above and the existing untracked val directory. No edits to expectations, baseline files, dialect or deviations.
* `.venv/bin/python -` enumerated generated measurement files into raw-files.txt. `wc -l val/gc/raw-files.txt` gave 942.
* `.venv/bin/python val/wcase.py C-9- > val/gc/raw/C-9-retry.log 2>&1` passed 26/26, including the two previous timeouts. All 34 distinct requested cases passed. The timeout and expectations stayed unchanged.
* Final `git diff --check` passed and `git status --short` was unchanged. `find val/gc/raw -type f | wc -l` agreed with the 942 entries in the scratch manifest.

## 3. What is unfinished

No outstanding focused checks. No change to scheduling, candidate selection, exit passes or observable GC functions. The optimization is confined to the trial. A later threshold or fewer exit passes were not benchmarked. Entry heap counts are in the CSVs. The peak bound covers the sustained cycle test on Linux. Wall-clock benchmarks and a peak RSS comparison of all targets were not run.

Full suites, corpus, make targets, nightly lookup and network operations were not run. New case recording and strict case lint were not run because the new tests are reference-model and pipeline tests. No commit.

## 4. Questions left for the author

Should gc.is_tracked or gc.freeze be brought into scope separately? The task calls these observable. Section 9 excludes freeze and introspection under E-05. runtime/prelude/gc.py lines 169 and 193 and pipeline/tests/test_system_modules.py lines 1249–1250 implement and test stops by name. CPython's tracking probe is recorded above. The existing stops remain. No change to the spec was needed for this work.

Section 9 and D-04 leave collection counts to the runtime. The task requires preserving the counts for a given heap. All measured reported counts and numbers taken agree. No broader guarantee about CPython counts was assumed or added.

## 5. Outside the task

The full object census varies across identical executions of the TOML and Markdown counting builds. This was present on the old build too. The repeat ranges and the independently observed set traversal differences are recorded above. The cause of the variation in non-container counts is unresolved. No variation appeared in the per-pass reported counts, final white totals or recorded program output. No other confirmed defect found.
