# Worker 15, runtime internal exceptions

Read CLAUDE.md. The pinned interpreter reports Python 3.15.2. Nightly status not checked because network access is excluded. No corpus or target correctness suite planned. Target programs are used only for the requested measurements.

## Test-first progress

Started .venv/bin/python val/c5/builds.py before edits, copying the six results to val/before for Callgrind. Seven programs created under pipeline/tests/runtime_own_throws with the kept runner. Ran each generated program with PYTHONHASHSEED=0 ../../.venv/bin/python -P -s from val/probes. All exited 0 (relative interpreter path emitted site prefix warnings, use the absolute path for comparisons). CPython type("Sub", (cls,), {}) permits product, permutations, groupby and chain subclasses. It raises TypeError for callable_iterator, odict_iterator and _grouper.

## Selection and implementation in preparation

The runtime library of the initial build finished. The driver builds continue. To keep their inputs constant I prepared the edits in val/runtime, to be applied once the baseline tests have built. No headers, pipeline lowering, object lookup plans or caches need to change.

The two-argument prelude state read gains a default form for weak hash, defaultdict and OrderedDict fields. Guard exact dict translation and exact list/tuple star imports, with one table probe and fresh size each turn. The winning type descriptor decides whether a missing value can go back as Unset. For optional instance fields keep the hook path. Add a private clean iterator end between prelude methods and their builtin wrappers. Preserve exceptions from callbacks. A second private primitive takes a clean end from the input slot for chain, groupby, filterfalse, pairwise and csv. The C sources checked include Objects/iterobject.c, Objects/odictobject.c and Modules/itertoolsmodule.c. CPython probes show pairwise and filterfalse propagate a custom StopIteration argument, chain and reader discard it, and groupby can resume after an input's early StopIteration.

Additional groups selected are dict-subclass namespaces inheriting dict's own subscript, exact file paths, file seek probes after lookup of the actual tell method, and suppressing reads of the two __version__ hooks from zlib and _decimal with their code identities checked. Leave ordinary module hooks and the 12 os/encodings module misses alone (Python library code). The 36 initial module probes and 6 FrozenImporter._SEP probes are in bootstrap.py, a special prelude. Its _spec_from_module and _resolve_filename are CPython Python functions with public frames and rebindable builtins, including AttributeError. The header of bootstrap.py, tools/bootstrap_frames.py and RL-1106 distinguish them from hidden C module preludes. No change planned there.

Ruff passed on staged Python and the new tests. The required mypy check passed on the pipeline test. The additional val/measure_own.py helper passed mypy --follow-imports=silent after correcting its import. Trying strict mypy on staged prelude files themselves also reported hundreds of errors (prelude primitives supplied by C++ and fields made by __new__, among others). The project does not typecheck those files. Running that extra command on runtime/prelude itself stops because builtins.py shadows builtins.

## Build and probe update

The first target build completed cli_easy_slugs and stopped on the cli_tricky_check type oracle, because I omitted the targets/vendor PYTHONPATH. This was a build invocation issue. Requeued with the environment from REPORT-c5.md (exact, typed) after val/wtest.py on the new tests and a metaclass probe. Inline pipeline.build.to_cpp with prelude=True lowered all five staged preludes successfully. The CPython programs now include a __missing__ installed from __eq__ during a namespace lookup, replacement and deletion of an iterator subclass's __next__, a wrapper bound to another iterator, strict zip, a foreign receiver, and a descriptor fallback hook. CPython probes total 609 lines.

## Before the runtime changes

.venv/bin/python val/wtest.py pipeline/tests/test_runtime_own_throws.py passed 7/7 on the original code. All five staged prelude texts and the eight probe texts lowered through pipeline.build.to_cpp. For the eight probes the inline check also ran find_program_modules and oracle.program_types.

Extra metaclass probe in val/probes/hook.py. PYTHONHASHSEED=0 .venv/bin/python -P -s val/probes/hook.py printed hook __abstractmethods__ and 42. .venv/bin/python val/wbuild.py before val/probes/hook.py built before. PYTHONHASHSEED=0 val/probes/hook-before printed 0. Existing type_getattr returns straight from a metaclass data descriptor, so its AttributeError does not reach the metaclass __getattr__ hook. I left lookup semantics unchanged and exclude any such hook from the new optional type getter path.

## Runtime edits applied

With all six typed baseline builds saved in val/before, moved the staged runtime edits into runtime/src and runtime/prelude. The original build used the unmodified tree. git diff --check passed, ruff passed on all changed Python sources and mypy passed on the pipeline test. Callgrind before measurements are under val/before. The first two throw counts reproduce the inventory.

.venv/bin/python val/measure_own.py before exited 0. Callgrind with val.profile.analyse.Profile, using the inventory's driver arguments and environment, checks output, errors and exit before reporting. Total 3288 calls to __cxa_throw and 1504478952 whole-process Ir. All six counts match inventory.csv. The current runtime has other changes since the inventory so the before Ir differ from REPORT-c5.md.

.venv/bin/python val/wtest.py pipeline/tests/test_runtime_own_throws.py passed 7/7 with the changes. Queued the source scans, typed rebuild and serial measurement, focused modules and selected conformance cases, in that order.

## File inventory in progress

- runtime/src/ops.cpp handles private defaults, splits dict's terminal miss from its KeyError and dispatches the winning prelude iterator slot.
- runtime/src/types.cpp handles optional builtin getters, dict slot misses in mapping_get and public __next__ wrapper errors.
- runtime/src/str.cpp uses one exact dict probe inside the original LookupError handler.
- runtime/src/imports.cpp registers private iterator primitives, reads the current exact list or tuple item, and recognizes the two version hooks by code identity.
- runtime/src/call.cpp supplies the private end marker to builtins preludes and uses slot exhaustion for next with or without a default.
- runtime/src/generator.cpp consumes a clean delegated slot end as None, preserving the existing StopIteration value path.
- runtime/src/io.cpp bypasses integer conversion on exact path strings and bytes, and keeps the seekability result of an unsuccessful lseek probe without throwing.
- runtime/prelude/_weakref.py uses a private field default for the cached hash.
- runtime/prelude/_collections.py reads empty defaultdict and OrderedDict fields without raising and reports clean odict iterator ends.
- runtime/prelude/_csv.py keeps input exceptions separate from clean input exhaustion and returns a clean reader end.
- runtime/prelude/iterating.py returns clean ends for callable iterators and reversed.
- runtime/prelude/itertools.py handles product, permutations, groupby, _grouper, chain, pairwise and filterfalse clean ends and preserves actual callback errors.
- pipeline/tests/test_runtime_own_throws.py generates iterator and subclass rows and compares whole CPython and compiled outputs.
- pipeline/tests/runtime_own_throws/file.txt exercises file paths, __index__, __fspath__, and subclass and instance tell methods.
- pipeline/tests/runtime_own_throws/getters.txt covers ABC updates and deletion, direct descriptors, hooks, annotations, exception fields, weakrefs and sentinels.
- pipeline/tests/runtime_own_throws/iterators.txt exercises consumers, public end exceptions, subclass binding, payloads, strict zip, resumption and repeat exhaustion.
- pipeline/tests/runtime_own_throws/namespace.txt covers class namespace inherited and overridden slots, a hook installed during comparison, and native and rebound module hooks.
- pipeline/tests/runtime_own_throws/star.txt checks list subclass indexing, tuple names and a list that grows and clears in the import.
- pipeline/tests/runtime_own_throws/state.txt covers hash retries, cached and uncached dead references, subclass fields, defaultdict and OrderedDict.
- pipeline/tests/runtime_own_throws/translate.txt exercises text, int and None actions, dict subclasses, collisions and raising comparisons.
- val/measure_own.py measures serial whole processes, uses C5 arguments and expected bytes, and reads Callgrind with val/profile/analyse.py.
- val/REPORT.md records evidence, changes and checks.

.venv/bin/python val/wtest.py pipeline/tests -k "prelude" exited 0 with 18 passing tests.

## Serial Callgrind results

Exact typed inputs, seed 0. Both sides matched each target's recorded stdout, stderr and status. Ir is whole-process Callgrind instruction count, including successful paths. The final column is the difference of the summed inclusive _Unwind_RaiseException and _Unwind_Resume costs.

| Target | Throws before | Throws after | Removed | Ir before | Ir after | Ir saved | Saved | Unwind Ir saved |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| cli_easy_slugs | 206 | 81 | 125 | 137,693,613 | 132,454,213 | 5,239,400 | 3.81% | 4,505,375 |
| cli_tricky_check | 857 | 448 | 409 | 307,119,937 | 279,751,714 | 27,368,223 | 8.91% | 23,953,018 |
| data_easy_sales | 290 | 133 | 157 | 177,050,288 | 170,193,855 | 6,856,433 | 3.87% | 5,815,757 |
| data_tricky_toml | 435 | 249 | 186 | 270,594,414 | 262,434,894 | 8,159,520 | 3.02% | 7,211,434 |
| service_easy_tokens | 236 | 106 | 130 | 178,970,395 | 173,151,216 | 5,819,179 | 3.25% | 4,744,134 |
| service_tricky_markdown | 1,264 | 1,078 | 186 | 433,050,305 | 424,600,220 | 8,450,085 | 1.95% | 7,385,621 |
| Total | 3,288 | 2,095 | 1,193 | 1,504,478,952 | 1,442,586,112 | 61,892,840 | 4.11% | 53,615,339 |

The removal count on each target exactly equals the corresponding selection from val/c5/inventory.csv. Selection by idiom gives weak hash 483, abstract methods 122, translation 102, star import 80, prelude iterator end 141. Also mapping lookup 142 (dict's own slot, actual __missing__ still resolved after the dict lookup), ordered dict field 30, file descriptor probe 24 (exact str/bytes only), OSError 12 (FileIO.tell in buffered_init), other private state 8 (defaultdict), module hook 9 (zlib and _decimal), next exhaustion 24 (itertools and _csv handlers), other iterator end 16 (reversed, pairwise, chain via filterfalse, _grouper). Sum 1193. These are selected before rows compared with measured per-process deltas. No post-change per-site trace was used.

Left 48 module attribute and 6 type attribute as described above, and all 72 other module hooks since they execute ordinary Python. Of the 27 next exhaustion rows the 3 tomlkit handlers belong to library code. The other unselected iterator end, a CSV reader's end through DictReader.__next__, passes through Python. No changes to old sequence end, library handlers, ordinary descriptor or method overrides, import failures or other program-visible throws.

.venv/bin/python val/wtest.py pipeline/tests/test_{runtime_own_throws,throw_cost,weakref,ordered_dict,abc,itertools,iterating_builtins_in_cpp,buffered_in_cpp,fileio_in_cpp}.py runtime/tests/test_prelude.py exited 0 with 77 passing tests.

## Compiled case progress

Twelve of the thirteen selected cases passed on the first attempt through val/wcase.py. C-3-38_iteration_builtins.py timed out with "timed out after 120 seconds" under the harness limit that includes compilation. Queued a separate prebuild and the same harness check using val/wrun.py under val.slots.held(). No expectations edited.

## 1. Files changed or added

- runtime/src/ops.cpp handles private defaults, splits dict's terminal miss from its KeyError and dispatches the winning prelude iterator slot.
- runtime/src/types.cpp handles optional builtin getters, dict slot misses in mapping_get and public __next__ wrapper errors.
- runtime/src/str.cpp uses one exact dict probe inside the original LookupError handler.
- runtime/src/imports.cpp registers private iterator primitives, reads the current exact list or tuple item, and recognizes the two version hooks by code identity.
- runtime/src/call.cpp supplies the private end marker to builtins preludes and uses slot exhaustion for next with or without a default.
- runtime/src/generator.cpp consumes a clean delegated slot end as None, preserving the existing StopIteration value path.
- runtime/src/io.cpp bypasses integer conversion on exact path strings and bytes, and keeps the seekability result of an unsuccessful lseek probe without throwing.
- runtime/prelude/_weakref.py uses a private field default for the cached hash.
- runtime/prelude/_collections.py reads empty defaultdict and OrderedDict fields without raising and reports clean odict iterator ends.
- runtime/prelude/_csv.py keeps input exceptions separate from clean input exhaustion and returns a clean reader end.
- runtime/prelude/iterating.py returns clean ends for callable iterators and reversed.
- runtime/prelude/itertools.py handles product, permutations, groupby, _grouper, chain, pairwise and filterfalse clean ends and preserves actual callback errors.
- pipeline/tests/test_runtime_own_throws.py generates iterator and subclass rows and compares whole CPython and compiled outputs.
- pipeline/tests/runtime_own_throws/file.txt exercises file paths, __index__, __fspath__, and subclass and instance tell methods.
- pipeline/tests/runtime_own_throws/getters.txt covers ABC updates and deletion, direct descriptors, hooks, annotations, exception fields, weakrefs and sentinels.
- pipeline/tests/runtime_own_throws/iterators.txt exercises consumers, public end exceptions, subclass binding, payloads, strict zip, resumption and repeat exhaustion.
- pipeline/tests/runtime_own_throws/namespace.txt covers class namespace inherited and overridden slots, a hook installed during comparison, and native and rebound module hooks.
- pipeline/tests/runtime_own_throws/star.txt checks list subclass indexing, tuple names and a list that grows and clears in the import.
- pipeline/tests/runtime_own_throws/state.txt covers hash retries, cached and uncached dead references, subclass fields, defaultdict and OrderedDict.
- pipeline/tests/runtime_own_throws/translate.txt exercises text, int and None actions, dict subclasses, collisions and raising comparisons.
- val/measure_own.py measures serial whole processes, uses C5 arguments and expected bytes, and reads Callgrind with val/profile/analyse.py.
- val/REPORT.md records evidence, changes and checks.

Local evidence and scratch files under val, separate from the source changes

- val/REPORT.md.append held working notes copied into this report.
- val/probes/file.py and file.py.out hold the file program and reference output.
- val/probes/getters.py and getters.py.out hold the getter program and reference output.
- val/probes/iterators.py and iterators.py.out hold the generated iterator sweep and reference output.
- val/probes/namespace.py and namespace.py.out hold the namespace program and reference output.
- val/probes/star.py and star.py.out hold the star import program and reference output.
- val/probes/state.py and state.py.out hold the state program and reference output.
- val/probes/translate.py and translate.py.out hold the translation program and reference output.
- val/probes/sample is the test file written by the file probe.
- val/probes/hook.py isolates a pre-existing metaclass lookup mismatch.
- val/probes/hook-before and hook-before.cpp are the compiled probe and emitted main.
- val/before/ holds the six original driver binaries and each one's .cg and .cg.log.
- val/c5/raw/ holds the six changed driver binaries and each one's .cg and .cg.log.
- val/initial.log records the incomplete first target build.
- val/rebuild.log records the successful baseline build.
- val/after-build.log records the successful changed build.
- val/baseline-tests.log records the new tests before the runtime changes.
- val/changed-tests.log records the new tests after the runtime changes.
- val/meta.log records the compiled metaclass probe.
- val/lowering.log records the staged prelude lowering.
- val/probe-lowering.log records the program lowering.
- val/mypy-original.log records the extra prelude mypy module name conflict.
- val/mypy-original-explicit.log records the original prelude mypy diagnostics.
- val/mypy-staged.log records the staged mypy experiment.
- val/before.log records baseline Callgrind totals.
- val/after.log records changed Callgrind totals.
- val/prelude-scans.log records the source scans.
- val/focused.log records the focused test run.
- val/cases.log records the selected compiled cases.
- val/retries.log records the iteration-builtins retry.

The build cache, wrapper scratch in val/tmp, and interpreter caches are generated. The staged copies under val/runtime were moved into runtime.

## 2. Check commands and results

- `.venv/bin/python -V` returned Python 3.15.2.
- `PYTHONHASHSEED=0 .venv/bin/python -P -s -` inline reference probes confirmed subclassability, iterator arguments, resumption, exception context, and callback behaviour as recorded above.
- `.venv/bin/python -` inline program generation initially failed on quoting. Corrected and generated the seven programs. From val/probes, `PYTHONHASHSEED=0 ../../.venv/bin/python -P -s "$name.py"` for file, getters, iterators, namespace, star, state and translate exited 0 with interpreter prefix warnings. Repeated with the absolute .venv interpreter path, 609 stdout lines total. Removed the temporary non-string namespace key before type construction to avoid an incidental warning in the test.
- `PYTHONHASHSEED=0 .venv/bin/python -P -s val/probes/hook.py` printed hook __abstractmethods__ and 42.
- `.venv/bin/python val/wbuild.py before val/probes/hook.py` succeeded. `PYTHONHASHSEED=0 val/probes/hook-before` printed 0.
- `.venv/bin/python -u -` inline to_cpp(prelude=True) passed on all five staged preludes.
- `TMPDIR=$PWD/val/tmp .venv/bin/python -u -` inline find_program_modules, oracle.program_types and to_cpp passed on all eight probes including hook.
- `.venv/bin/python val/c5/builds.py` stopped after slugs because the check oracle could not import pycodestyle. The dependent watcher stopped at that traceback.
- `PYTHONPATH=$PWD/targets/vendor PYTHONHASHSEED=0 PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1 BELLA_FIDELITY=exact BELLA_TYPED=on .venv/bin/python val/c5/builds.py` succeeded on all six before and all six after. `cp val/c5/raw/* val/before/` saved the baseline before changing runtime.
- `.venv/bin/python val/wtest.py pipeline/tests/test_runtime_own_throws.py` passed 7/7 before and 7/7 after.
- `.venv/bin/python val/measure_own.py before` exited 0, six complete output comparisons passed, 3288 throws.
- `.venv/bin/python val/measure_own.py c5/raw` exited 0, six complete output comparisons passed, 2095 throws.
- `.venv/bin/python -` inline CSV grouping and log arithmetic reproduced the six baseline counts, six selected differences and table above. A second inline check asserted every report row against val/before.log and val/after.log, all matched.
- `.venv/bin/python val/wtest.py pipeline/tests -k "prelude"` passed 18/18.
- `.venv/bin/python val/wtest.py pipeline/tests/test_{runtime_own_throws,throw_cost,weakref,ordered_dict,abc,itertools,iterating_builtins_in_cpp,buffered_in_cpp,fileio_in_cpp}.py runtime/tests/test_prelude.py` passed 77/77 including the new tests.
- `.venv/bin/python val/wcase.py C-3-38_` timed out at 120 seconds on the first attempt.
- `.venv/bin/python val/wcase.py C-3-52_` passed.
- `.venv/bin/python val/wcase.py C-3-71_` passed.
- `.venv/bin/python val/wcase.py C-3-76_` passed.
- `.venv/bin/python val/wcase.py C-6-14_` passed.
- `.venv/bin/python val/wcase.py C-7-05_` passed.
- `.venv/bin/python val/wcase.py C-7-06_` passed.
- `.venv/bin/python val/wcase.py C-7-10_` passed.
- `.venv/bin/python val/wcase.py C-7-19_` passed.
- `.venv/bin/python val/wcase.py C-7-20_` passed.
- `.venv/bin/python val/wcase.py C-7-40_` passed.
- `.venv/bin/python val/wcase.py C-8-10_` passed.
- `.venv/bin/python val/wcase.py C-9-10_` passed.
- `.venv/bin/python -u -c` with val.slots.held() and pipeline.build.build(p, str(p), notes=False, main_file=str(p)) for the absolute C-3-38 case path, then `.venv/bin/python conformance/harness.py check --filter C-3-38_iteration_builtins.py --runner "$PWD/.venv/bin/python -P $PWD/val/wrun.py {case}"` passed 1/1. All 13 selected compiled cases passed.
- `.venv/bin/ruff check pipeline/tests/test_runtime_own_throws.py runtime/prelude/{_collections,_weakref,iterating,itertools,_csv}.py val/measure_own.py` passed. Staged Python files also passed ruff.
- `.venv/bin/python -m mypy pipeline/tests/test_runtime_own_throws.py` passed.
- `.venv/bin/python -m mypy --follow-imports=silent val/measure_own.py` passed after fixing an import.
- Extra `.venv/bin/python -m mypy --follow-imports=silent pipeline/tests/test_runtime_own_throws.py val/measure_own.py val/runtime/prelude/*.py` reported 453 prelude errors plus the since-fixed helper import. `.venv/bin/python -m mypy --follow-imports=silent runtime/prelude/{_collections,_weakref,iterating,itertools,_csv}.py` stopped on builtins.py shadowing builtins. Adding `--explicit-package-bases` on those original files gave 446 errors. The prelude files use runtime primitives before their Python fallback definitions, including the new iterator primitives. Standalone prelude mypy is outside the pipeline and tool checks.
- `git diff --check` passed. `git status --short` showed the runtime edits, the new tests and the local val directory.

## 3. Unfinished work

No selected implementation or test remains outstanding. Full suites, full compiled corpus, eval2 corpus and target suites not run, reserved for integration. Only the six requested measurement runs per version used target binaries. Post-change per-site tracing not run, used Callgrind __cxa_throw counts. Nightly status not run, no network. No new conformance case, so case recording and case-specific mypy not run.

## 4. Questions not decided

None needed for the selected paths. No L2 rule or deviation change. The public bootstrap frames and program handlers excluded above still throw. The old-protocol iteration and Python handler decisions remain with the author.

## 5. Outside the task

The metaclass __getattr__ fallback after a missing __abstractmethods__ data descriptor differs before these changes. val/probes/hook.py prints hook __abstractmethods__ and 42 under CPython 3.15.2, and 0 under the original compiler. The optimization excludes this hook path.

