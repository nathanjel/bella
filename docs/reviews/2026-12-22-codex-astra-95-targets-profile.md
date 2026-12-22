# Worker 5 | Target instruction profiles

**Prioritize the code run by imports, then the regex compiler's exception path.** On five drivers the largest instruction gap against warm CPython is startup. On Markdown it is regex compilation during the requests. The empty process costs 35.57 M in Bella versus 38.35 M in CPython. Between 114 and 137 linked Python bodies per target never execute. Section 8 already requires initialization on a reaching import.

The six Bella programs execute **1.49–2.20× warm CPython** and **0.67–1.50× the default CPython runs in this worktree**. Vendor bytecode availability accounts for most of the difference between comparisons. The [full measurements](#instruction-measurements) include noisy wall times. The [ranked steps](#ranked-steps) are estimates, with the largest single opportunity on Markdown.

Scope is six fixed driver inputs and the empty program. No compiler, runtime, spec, expectation or baseline edits. Local measurements only. Nightly status not checked because network access is excluded.

## Boundaries established from code and a pilot

Section 8 of docs/dialect-spec.md requires first-reached import, including conditional and local imports, PEP 810 first use, partial modules in cycles and removal on failure. Staging supplies code and layouts. Bodies still execute in order. pipeline/build.py builds a table for run_main, pipeline/closed_world.py includes startup codecs, pipeline/backend/cpp.py emits module_body, runtime/src/call.cpp runs the program on its main stack. A pilot of slugs showed module_body entries for locale and shutil **after** entry to the driver's main. Closure size cannot be treated as startup body count.

## Data collection

The first CPython pass gave 94.39, 232.84, 129.75, 414.43, 153.26 and 384.69 million instructions in registry order. The corresponding script prefixes ending at the last import took 74.94, 222.56, 98.25, 405.48, 146.61 and 340.54 million including exit. The empty script took 38.36 million. The six independent Bella body traces took 141.26, 316.16, 181.48, 278.18, 182.95 and 447.91 million. All matched stdout, stderr and status. Repeated profiles below use within-process splits to avoid mistaking differences in driver parsing and finalisation for import costs.

## Additional controls and findings

The original cached binaries have paths for the source checkout that populated this worktree's cache. The slugs build with wbuild linked with the local path instead. The initial wbuild command omitted PYTHONPATH and the checker could not find pycodestyle. Retried with targets/vendor. The empty binary built and ran at 35.57 M instructions. A private warm CPython bytecode prefix drastically reduced compilation work, including TOML at 156.07 M and Markdown at 209.35 M whole. The 10-caller throw trace on Markdown found 835 throws through SubPattern.__getitem__ among 1,264 throws.

Data-only module reads have no module-specific instruction symbol. A GDB startup probe was blocked by the sandbox and its approval request failed. The census below gives code reuse and an upper bound on untouched modules.

## Reading the results

Use the final component of each target name as its short name. The whole program includes process startup and shutdown. A single run under Valgrind 3.28.1 Callgrind provides each instruction split. All fixed inputs come from targets/targets.toml, with cwd targets, the absolute venv interpreter path, -P -s, and run_targets.env_for(0) for both systems. The empty script runs in bench. Each time is the least of nine fresh subprocesses with output captured, on this shared machine. These noisy minima were taken in batches. The prefix time can even exceed the full-program time. No timing is used for ranking. Ir counts user instructions under Valgrind, excluding kernel work, page-in latency and branch/cache penalties. They cannot establish a wall-time speedup.

* **To driver** ends at Bella m_main::module_body or CPython run_eval_code_obj. This gives the literal first-statement boundary, including the reference interpreter's script parse and compile on the startup side. The closure is registered by this point. Only some runtime modules have executed.
* **Imports** goes from there through the last top-level import, counting one outer import return per import statement in the actual prefix, including __future__. The events are bella::import_name and PyImport_ImportModuleLevelObject. The docstring, Bella's main init_constants and the preceding binding work belong here. The final store and any remaining from-list lookups fall on the run side. The generated slugs unit at lines 155–206 confirms five imports followed by two re.compile calls. The prefix controls copy through the last import. Their run_eval_code_obj inclusive costs agree with this import interval within 0.81 M. The prefix process totals include their own compile and exit.
* **Start** means the first two columns combined. **Run** includes the driver's definitions, main and any later imports. A separate trigger marks f_main so a nested import during ClockedSerializer creation stays in Run. **Exit** starts at Bella's flush_io on leaving the driver, including the SystemExit report path, or CPython's _Py_Finalize. It includes teardown. The boundaries differ by the handlers and flushing each implementation does before these calls.
* **Warm** uses a private PYTHONPYCACHEPREFIX beneath val/profile/raw. Populate once with writes on, restore bytecode write suppression, then measure. The default worktree had no vendored __pycache__ directories and the runner suppresses writes. The prefix changes the cache location for the standard library too. The nearly unchanged slugs and empty controls bound that effect for those inputs. CP compile and marshal are inclusive _Py_CompileString and marshal_loads during Imports. Default compile whole spans all phases and excludes the separate script compiler path. Sales loads code during Run too.
* [Module detail](profile/modules.csv) has every linked mod_ or prelude_ body by nm, including zeroes. A separate Callgrind run triggers at each body entry. Inclusive is self plus call edges. Net subtracts each immediately nested body once using entry instruction offsets and inclusive spans, with nesting checked. Import machinery between bodies remains with the parent. Generated staging and annotation helpers stay charged to the invoking work. Python units and prelude units are counted separately because several preludes build the same namespace. Native modules without such a symbol are outside this census. Quiet counts initialized units without any subsequent self instructions in that unit during Run. Reused functions count even if invoked indirectly. Reading a constant, exported class or native implementation can leave the unit quiet. No savings are assigned to quiet units.
* [Function detail](profile/functions.csv) ranks the top 30 by self and inclusive Ir for each system's Run. The extra entered ranking restricts inclusive to symbols with calls in that interval, excluding wrappers already on stack. A call crossing a dump can show zero new entries. Callgrind's recursive contexts (suffix '2), cold clones and overloads are kept distinct. Inclusive counts through recursion can exceed the whole interval. Use self for additive breakdowns. In particular invoke_moving encloses repeated nested calls. It does not spend the reported inclusive total in dispatch.
* Grouping uses first matching symbol rule in tables.py. Inlined code remains in its host. The exception group includes unwinder symbols, unnamed libgcc helpers and anonymous callees reached exclusively from unwind helpers in that phase. Unresolved work stays in other. Names alone cannot split every primitive. I/O excludes kernel time. Throw counts use incoming __cxa_throw edges, with __cxa_rethrow separate. A third run distinguishes the ten callers of each throw. The first matching path gets the count and the initial throw's inclusive cost. These costs omit later unwind resumes. Counts reconcile with the split run. They count C++ events, including internal control flow and SystemExit. No multiplier relative to a CPython raise was assumed.
* Inclusive rows for mechanisms overlap, particularly class creation, decorators, metaclasses, imports, regex, throws and collection. They use outer symbols and omit recursive '2 and cold/lambda clones. Class builder is build_class in the prelude. Type creation is type_new_builtin. Regex compiler is re._compiler.compile (f_compile_2), behind the pattern cache, separate from the recursive opcode compiler. Dict set and tuple creation cover runtime operations generally, including construction outside displays. No per-literal attribution is implied.

## What the profiles show

Against the private warm cache, the six runs together cost about **737 M** extra instructions. Of those, **470 M (64%)** came before the end of the drivers' imports, **195 M (26%)** during the rest of the drivers and **73 M (10%)** during exit. Each target has weight one run. The empty process costs Bella about 2.8 M **less** overall. Across the six inputs, reaching the driver itself costs 32.5–33.0 M in Bella. Imported library work, Python-level class construction and teardown explain much more than that fixed floor. The small benchmark rows time repeated arithmetic inside a process, leaving this work outside their timer (tools/bench.py, bench/rows.py).

The default cache state changes the conclusion. TOML spends 265 M in CPython's source compilation during imports and runs fewer instructions in Bella overall. With a populated bytecode cache, Bella takes 1.49–2.20 times the instructions across the six programs. The earlier published wall ratios cannot be inferred from these counts. Check the cache state when comparing a future benchmark.

| Input | What accounts for the time, in M instructions |
| --- | --- |
| slugs | Warm gap 46.73, start 38.65 of it. ArgumentParser construction costs 10.61 of the 15.47 run, with locale, shutil and fnmatch first reached here. The two driver regexes are also in Run. |
| check | pycodestyle body 62.31 net. Its globals compile patterns (vendor/pycodestyle.py 113–146), its 30 registration calls take 23.23 inspecting signatures and scanning docs (165–194). Configparser and tokenize add 14.91 and 14.63 net. StyleGuide init takes 16.76 and check_files 33.03 during Run, including 18.98 in ten logical checks. |
| sales | fractions costs 21.02 net. The five startup pattern compiles across the program take 19.10. humanize.number, i18n and filesize are first reached later, along with threading, gettext and _weakrefset. Outer find_and_load takes 8.26 during a 14.57 run. The warm control cuts CPython Run from 26.59 to 5.70. |
| toml | Four RFC 3339 regexes at vendor/tomlkit/_utils.py 17–40 help explain its 19.98 net. typing and inspect add about 30 together. Class construction 76.08 includes metaclass work. Two parse calls take 16.29 of the 24.06 run. Attribute handling alone has 3.21 self. |
| tokens | typing 12.06 net and 318 outer class-builder calls across startup dominate a short request path. Nine handle calls total 5.39 and six TimedSerializer.loads take 3.87 within them. |
| markdown | Largest gap during Run. Parser.compile_sc builds named alternatives from the selected rules per parser (vendor/mistune/core.py 198–211). Its 26 calls take 107.79. Across the driver run, 28 re.compile calls reach the underlying compiler 11 times for 144.11 of 160.23. The task_lists plugin loads here too. This is mostly pattern construction. Search and rendering share the remainder. |

The module table rejects the premise of universal upfront execution. In slugs, for example, 126 of 159 linked Python units never enter a body. Dynamic registry inclusion is a lookup guarantee. Deferring a regular import until a later reference could suppress side effects or errors, change sys.modules visibility, package attributes, circular imports, hooks, globals and failure retries. It also conflicts with the full ordered body and decorator contract in section 8 and lazy proxies in section 3. Keep the existing state machine. A candidate for later study is representing immutable Code vectors as static spans (pipeline/backend/cpp.py code_record, runtime/include/bella/runtime.hpp Code) to save allocations for linked but untouched units. Live identities and mutable code state would still be needed. I did not isolate the associated constructors and have assigned no gain.

## Instruction measurements

All instruction columns use millions of user-mode instructions. Wall columns use noisy minima in ms.

| Driver | System | Whole | Wall | To driver | Imports | Run | Exit | Start % |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| slugs | CPython | 94.38 | 42.84 | 32.75 | 30.66 | 14.78 | 16.20 | 67.2 |
| slugs | Bella | 141.19 | 100.35 | 32.50 | 69.62 | 15.47 | 23.60 | 72.3 |
| check | CPython | 232.83 | 77.57 | 29.94 | 172.62 | 9.58 | 20.69 | 87.0 |
| check | Bella | 316.09 | 121.03 | 32.60 | 202.05 | 50.18 | 31.25 | 74.2 |
| sales | CPython | 129.75 | 54.70 | 31.47 | 51.46 | 26.59 | 20.23 | 63.9 |
| sales | Bella | 181.29 | 82.80 | 32.76 | 107.15 | 14.57 | 26.80 | 77.2 |
| toml | CPython | 414.42 | 140.30 | 30.61 | 352.28 | 6.97 | 24.57 | 92.4 |
| toml | Bella | 278.34 | 111.78 | 32.96 | 177.23 | 24.06 | 44.09 | 75.5 |
| tokens | CPython | 153.26 | 60.58 | 34.40 | 97.48 | 1.99 | 19.40 | 86.0 |
| tokens | Bella | 183.03 | 84.90 | 32.68 | 115.38 | 8.27 | 26.70 | 80.9 |
| markdown | CPython | 384.69 | 122.91 | 30.71 | 286.42 | 42.03 | 25.54 | 82.4 |
| markdown | Bella | 447.83 | 152.40 | 32.72 | 211.38 | 160.23 | 43.50 | 54.5 |
| nothing | CPython | 38.35 | 17.97 | 28.82 | 0.00 | 0.01 | 9.52 | 75.2 |
| nothing | Bella | 35.57 | 18.33 | 31.53 | 0.00 | 0.00 | 4.04 | 88.6 |

| Driver | Ir B/C | Wall B/C | CP prefix | CP prefix ms | CP compile | CP marshal | CP warm | Warm ms | B/warm Ir |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| slugs | 1.50 | 2.34 | 74.94 | 34.12 | 0.00 | 9.01 | 94.47 | 42.18 | 1.49 |
| check | 1.36 | 1.56 | 222.56 | 82.93 | 90.57 | 15.22 | 143.47 | 56.08 | 2.20 |
| sales | 1.40 | 1.51 | 98.25 | 43.36 | 0.86 | 9.59 | 99.36 | 44.34 | 1.82 |
| toml | 0.67 | 0.80 | 405.48 | 119.69 | 265.43 | 15.91 | 156.07 | 70.77 | 1.78 |
| tokens | 1.19 | 1.40 | 146.61 | 56.25 | 37.83 | 10.64 | 107.60 | 49.85 | 1.70 |
| markdown | 1.16 | 1.24 | 340.54 | 172.13 | 178.17 | 20.18 | 209.35 | 77.71 | 2.14 |

| Driver | Warm to driver | Warm imports | Warm run | Warm exit | Warm start | Default compile whole |
| --- | --- | --- | --- | --- | --- | --- |
| slugs | 32.76 | 30.70 | 14.80 | 16.20 | 63.47 | 0.00 |
| check | 29.96 | 83.98 | 8.64 | 20.89 | 113.94 | 90.57 |
| sales | 31.48 | 43.72 | 5.70 | 18.46 | 75.20 | 22.24 |
| toml | 30.62 | 94.21 | 6.97 | 24.27 | 124.83 | 265.43 |
| tokens | 34.39 | 53.47 | 1.99 | 17.75 | 87.87 | 37.83 |
| markdown | 30.73 | 113.17 | 40.04 | 25.41 | 143.90 | 181.03 |
| nothing | 28.84 | 0.00 | 0.01 | 9.52 | 28.84 | 0.00 |

| Bella minus warm CPython | Start | Run | Exit | Total |
| --- | --- | --- | --- | --- |
| slugs | 38.65 | 0.67 | 7.40 | 46.73 |
| check | 120.72 | 41.54 | 10.36 | 172.62 |
| sales | 64.72 | 8.87 | 8.34 | 81.93 |
| toml | 85.36 | 17.09 | 19.82 | 122.27 |
| tokens | 60.19 | 6.28 | 8.95 | 75.43 |
| markdown | 100.20 | 120.19 | 18.08 | 238.47 |
| nothing | 2.68 | <0.01 | -5.49 | -2.80 |

| Driver | CPython full -X importtime, top five self µs, noisy minima |
| --- | --- |
| slugs | enum 1621, argparse 1525, _collections_abc 1116, functools 1116, collections 1115 |
| check | pycodestyle 29242, inspect 2876, configparser 2540, enum 1572, _collections_abc 1127 |
| sales | humanize.number 3818, humanize 2133, fractions 1954, enum 1740, humanize.i18n 1328 |
| toml | tomlkit.items 37449, tomlkit.container 18073, tomlkit.parser 13163, tomlkit.api 3770, typing 3651 |
| tokens | itsdangerous.serializer 3692, typing 3127, itsdangerous.timed 2146, itsdangerous.signer 2013, enum 1627 |
| markdown | mistune 15972, mistune.block_parser 12233, mistune._inline.emphasis 9870, mistune.inline_parser 9048, mistune.list_parser 8384 |

### Module census

| Driver | Linked py | Early py | Quiet py | Late py | Unentered py | Early prelude | Quiet prelude | Net early | Largest net early bodies |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| slugs | 159 | 30 | 15 | 3 | 126 | 26 | 15 | 82.13 | _collections_abc 9.85, enum 7.73, os 4.92, collections 4.56, pathlib._os 4.02 |
| check | 164 | 46 | 27 | 0 | 118 | 30 | 14 | 214.54 | pycodestyle 62.31, configparser 14.91, tokenize 14.63, inspect 10.34, _collections_abc 9.96 |
| sales | 180 | 37 | 29 | 6 | 137 | 33 | 10 | 119.16 | fractions 21.02, _collections_abc 9.61, enum 7.68, random 5.76, os 4.71 |
| toml | 176 | 58 | 42 | 0 | 118 | 32 | 26 | 189.65 | tomlkit._utils 19.98, typing 15.21, inspect 14.52, tomlkit.items 13.25, _collections_abc 9.82 |
| tokens | 179 | 47 | 31 | 0 | 132 | 39 | 25 | 127.69 | typing 12.06, _collections_abc 9.59, enum 7.76, re 4.98, os 4.71 |
| markdown | 186 | 71 | 45 | 1 | 114 | 34 | 23 | 223.77 | typing 15.58, mistune.block_parser 11.59, inspect 10.25, _collections_abc 9.59, prelude_ast 9.38 |

### Attribution

Inclusive at startup

| Measure | slugs | check | sales | toml | tokens | markdown |
| --- | --- | --- | --- | --- | --- | --- |
| regex compiler | 0.31 | 49.30 | 19.10 | 25.12 | 9.60 | 44.38 |
| class builder | 33.13 | 69.34 | 39.18 | 76.08 | 47.99 | 78.54 |
| type creation | 14.60 | 25.14 | 16.05 | 36.58 | 22.31 | 31.27 |
| enum metaclass | 3.17 | 8.62 | 3.17 | 10.84 | 3.17 | 8.68 |
| dataclass processor | 0.00 | 0.00 | 0.00 | 2.81 | 0.00 | 30.79 |
| registration | 0.00 | 23.23 | 0.00 | 0.00 | 0.00 | 0.00 |
| function creation | 3.87 | 4.94 | 4.90 | 6.15 | 5.18 | 6.05 |
| constant init | 5.72 | 8.67 | 6.40 | 8.21 | 6.86 | 11.19 |
| dict set | 5.88 | 8.95 | 6.70 | 9.25 | 7.32 | 10.96 |
| tuple creation | 0.72 | 1.89 | 1.00 | 1.91 | 1.04 | 2.12 |
| name table | 5.55 | 9.62 | 6.70 | 10.58 | 7.37 | 10.89 |
| intern | 9.76 | 15.45 | 11.21 | 15.86 | 12.72 | 19.39 |
| GC trials | 8.06 | 8.30 | 8.20 | 12.16 | 11.74 | 13.32 |

Calls at startup

| Measure | slugs | check | sales | toml | tokens | markdown |
| --- | --- | --- | --- | --- | --- | --- |
| regex compiler calls | 2 | 32 | 5 | 9 | 9 | 39 |
| class builder calls | 244 | 441 | 255 | 516 | 318 | 491 |
| type creation calls | 269 | 474 | 281 | 552 | 344 | 531 |
| enum metaclass calls | 9 | 12 | 9 | 15 | 9 | 12 |
| dataclass processor calls | 0 | 0 | 0 | 1 | 0 | 4 |
| registration calls | 0 | 30 | 0 | 0 | 0 | 0 |
| function creation calls | 4667 | 5785 | 5742 | 7267 | 6144 | 7092 |

Inclusive during run

| Measure | slugs | check | sales | toml | tokens | markdown |
| --- | --- | --- | --- | --- | --- | --- |
| regex compiler | 3.53 | 4.03 | 0.00 | 0.88 | 0.00 | 144.11 |
| GC trials | 0.00 | 4.77 | 0.00 | 0.00 | 0.00 | 6.16 |
| binder | 0.27 | 1.37 | 0.59 | 0.75 | 0.40 | 0.72 |
| intern | 1.45 | 0.76 | 0.78 | 0.54 | 0.10 | 2.54 |
| type creation | 0.50 | 0.00 | 0.80 | 0.00 | 0.10 | 0.00 |

Whole process inclusive

| Measure | slugs | check | sales | toml | tokens | markdown |
| --- | --- | --- | --- | --- | --- | --- |
| regex compiler | 3.84 | 53.32 | 19.10 | 26.00 | 9.60 | 188.49 |
| class builder | 33.98 | 69.34 | 40.70 | 76.08 | 48.16 | 78.54 |
| type creation | 15.10 | 25.14 | 16.84 | 36.58 | 22.41 | 31.27 |
| enum metaclass | 3.17 | 8.62 | 3.17 | 10.84 | 3.17 | 8.68 |
| dataclass processor | 0.00 | 0.00 | 0.00 | 2.81 | 0.00 | 30.79 |
| registration | 0.00 | 23.23 | 0.00 | 0.00 | 0.00 | 0.00 |
| function creation | 4.10 | 5.02 | 5.32 | 6.26 | 5.22 | 6.10 |
| constant init | 6.96 | 8.67 | 6.90 | 8.21 | 6.86 | 11.21 |
| dict set | 6.88 | 9.30 | 7.25 | 9.50 | 7.52 | 11.61 |
| tuple creation | 0.86 | 2.54 | 1.19 | 2.03 | 1.15 | 3.50 |
| name table | 5.83 | 9.81 | 6.99 | 10.78 | 7.48 | 15.07 |
| intern | 11.24 | 16.23 | 12.01 | 16.42 | 12.85 | 21.96 |
| GC trials | 19.10 | 26.36 | 21.95 | 33.22 | 23.43 | 38.79 |
| throw | 5.47 | 28.27 | 8.76 | 13.08 | 6.63 | 45.63 |
| rethrow | 0.99 | 3.25 | 0.97 | 2.07 | 1.62 | 2.40 |
| unwind search | 6.45 | 31.45 | 9.71 | 15.13 | 8.23 | 47.94 |
| unwind resume | 5.08 | 28.61 | 8.77 | 12.90 | 6.59 | 51.66 |
| binder | 2.10 | 6.05 | 2.85 | 5.15 | 3.30 | 5.66 |
| key hashing | 6.04 | 8.84 | 6.69 | 9.11 | 7.07 | 11.69 |

Startup

| Measure | slugs | check | sales | toml | tokens | markdown |
| --- | --- | --- | --- | --- | --- | --- |
| throw calls | 152 | 680 | 268 | 398 | 222 | 503 |
| rethrow calls | 23 | 103 | 23 | 68 | 49 | 69 |
| regex compiler calls | 2 | 32 | 5 | 9 | 9 | 39 |

Startup inclusive

| Measure | slugs | check | sales | toml | tokens | markdown |
| --- | --- | --- | --- | --- | --- | --- |
| throw | 3.85 | 22.28 | 8.10 | 12.10 | 6.06 | 15.53 |
| unwind resume | 3.42 | 22.77 | 8.18 | 12.04 | 6.18 | 15.63 |
| GC trials | 8.06 | 8.30 | 8.20 | 12.16 | 11.74 | 13.32 |

Run

| Measure | slugs | check | sales | toml | tokens | markdown |
| --- | --- | --- | --- | --- | --- | --- |
| throw calls | 54 | 177 | 22 | 37 | 14 | 761 |
| rethrow calls | 9 | 22 | 10 | 7 | 4 | 18 |
| regex compiler calls | 8 | 8 | 0 | 1 | 0 | 11 |

Run inclusive

| Measure | slugs | check | sales | toml | tokens | markdown |
| --- | --- | --- | --- | --- | --- | --- |
| throw | 1.63 | 5.99 | 0.66 | 0.99 | 0.57 | 30.09 |
| unwind resume | 1.66 | 5.84 | 0.59 | 0.85 | 0.41 | 36.03 |
| GC trials | 0.00 | 4.77 | 0.00 | 0.00 | 0.00 | 6.16 |

Exit

| Measure | slugs | check | sales | toml | tokens | markdown |
| --- | --- | --- | --- | --- | --- | --- |
| throw calls | 0 | 0 | 0 | 0 | 0 | 0 |
| rethrow calls | 0 | 0 | 0 | 0 | 0 | 0 |
| regex compiler calls | 0 | 0 | 0 | 0 | 0 | 0 |

Exit inclusive

| Measure | slugs | check | sales | toml | tokens | markdown |
| --- | --- | --- | --- | --- | --- | --- |
| throw | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| unwind resume | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| GC trials | 11.03 | 13.29 | 13.75 | 21.06 | 11.69 | 19.31 |

Run self by symbol group

| Measure | slugs | check | sales | toml | tokens | markdown |
| --- | --- | --- | --- | --- | --- | --- |
| exception | 3.53 | 12.75 | 1.48 | 2.02 | 1.06 | 66.11 |
| GC | 0.00 | 3.86 | 0.00 | 0.00 | 0.00 | 4.72 |
| refs | 0.80 | 2.91 | 1.10 | 1.60 | 0.62 | 7.69 |
| alloc | 0.71 | 1.79 | 0.67 | 0.63 | 0.32 | 3.59 |
| regex | 0.49 | 1.44 | 0.06 | 0.09 | 0.10 | 12.74 |
| I/O | 0.01 | 0.11 | 0.02 | 0.01 | 0.01 | 0.01 |
| global | 0.26 | 1.06 | 0.53 | 0.59 | 0.26 | 2.72 |
| method | 0.10 | 0.28 | 0.10 | 0.30 | 0.09 | 1.11 |
| attribute | 0.52 | 1.29 | 0.53 | 3.21 | 0.23 | 3.87 |
| calls | 1.01 | 4.03 | 1.68 | 2.88 | 0.98 | 9.95 |
| dict | 1.27 | 1.40 | 0.67 | 0.64 | 0.21 | 1.91 |
| list | 0.10 | 0.29 | 0.08 | 0.09 | 0.06 | 1.09 |
| text | 1.89 | 1.94 | 1.62 | 1.35 | 0.51 | 7.06 |
| imports | 0.06 | 0.00 | 0.08 | 0.00 | 0.00 | 0.02 |
| class | 0.09 | 0.01 | 0.13 | 0.04 | 0.02 | 0.08 |
| hash/memory | 1.15 | 1.67 | 1.05 | 0.96 | 0.63 | 5.92 |
| generated | 0.36 | 3.04 | 1.11 | 2.60 | 0.65 | 0.98 |
| other | 3.11 | 12.32 | 3.67 | 7.04 | 2.50 | 30.65 |

Whole self by symbol group

| Measure | slugs | check | sales | toml | tokens | markdown |
| --- | --- | --- | --- | --- | --- | --- |
| exception | 11.64 | 60.06 | 18.58 | 28.21 | 14.93 | 99.35 |
| GC | 20.06 | 28.03 | 22.76 | 35.01 | 24.37 | 39.85 |
| refs | 6.09 | 15.85 | 8.53 | 13.73 | 8.76 | 21.91 |
| alloc | 9.88 | 16.21 | 11.31 | 16.49 | 12.01 | 21.00 |
| regex | 0.62 | 8.49 | 2.55 | 2.53 | 0.79 | 16.78 |
| I/O | 0.09 | 0.19 | 0.10 | 0.09 | 0.09 | 0.09 |
| global | 1.75 | 5.57 | 2.82 | 4.49 | 2.68 | 7.47 |
| method | 0.27 | 1.22 | 0.53 | 1.03 | 0.51 | 2.09 |
| attribute | 5.98 | 11.70 | 7.41 | 14.44 | 7.87 | 16.06 |
| calls | 7.18 | 20.66 | 10.43 | 18.52 | 11.19 | 28.59 |
| dict | 11.16 | 16.94 | 11.97 | 18.07 | 13.04 | 21.04 |
| list | 0.55 | 1.55 | 0.68 | 1.12 | 0.70 | 2.33 |
| text | 15.78 | 25.34 | 18.58 | 24.33 | 18.46 | 34.19 |
| imports | 0.80 | 1.11 | 0.95 | 1.36 | 1.08 | 1.53 |
| class | 2.54 | 4.16 | 2.73 | 5.11 | 3.14 | 4.90 |
| hash/memory | 13.91 | 21.96 | 15.89 | 22.93 | 17.06 | 29.54 |
| generated | 2.71 | 9.50 | 5.00 | 8.68 | 4.90 | 8.20 |
| other | 30.18 | 67.54 | 40.47 | 62.22 | 41.46 | 92.89 |

Whole throws by caller path

| Measure | slugs | check | sales | toml | tokens | markdown |
| --- | --- | --- | --- | --- | --- | --- |
| SubPattern | 10 | 212 | 83 | 118 | 21 | 835 |
| Weakref | 73 | 74 | 88 | 102 | 73 | 73 |
| Tokenizer | 10 | 40 | 5 | 10 | 9 | 50 |
| Regex cache | 8 | 38 | 3 | 8 | 7 | 48 |
| Mapping get | 21 | 24 | 21 | 31 | 21 | 24 |
| Translate | 0 | 64 | 0 | 0 | 0 | 38 |
| remaining | 84 | 405 | 90 | 166 | 105 | 196 |

First throw inclusive, excluding later resume

| Measure | slugs | check | sales | toml | tokens | markdown |
| --- | --- | --- | --- | --- | --- | --- |
| SubPattern cost | 0.41 | 8.76 | 3.45 | 4.90 | 0.87 | 34.61 |
| Weakref cost | 1.50 | 1.52 | 1.81 | 2.08 | 1.50 | 1.50 |
| Tokenizer cost | 0.25 | 1.00 | 0.12 | 0.25 | 0.22 | 1.25 |
| Regex cache cost | 0.18 | 0.88 | 0.07 | 0.18 | 0.16 | 1.11 |
| Mapping get cost | 0.42 | 0.48 | 0.42 | 0.62 | 0.42 | 0.48 |
| Translate cost | 0.00 | 1.28 | 0.00 | 0.00 | 0.00 | 0.76 |


## What is expensive

Across one run each the outer class builder carries 346.8 M and the regex compiler 300.4 M. Exception handling has 232.8 M in the self classification and GC trials carry 162.9 M inclusive. Calls and binding have about 96.6 M self. They overlap. Most clearly, the first throw alone accounts for 34.61 M on the SubPattern path in Markdown. There are 1,279 SubPattern throws out of 3,288 in total, plus 483 first weak-reference hash misses. Removing these two kinds of C++ throw addresses a large part of that mechanism without changing Python-visible exception semantics. No broad lowering of exception semantics was assumed.

The raw rank-one self functions are a stripped libgcc unwind helper on slugs, check and Markdown, load_global on sales (0.52 M), type_lookup_slow on TOML (1.60 M) and memset on tokens (0.39 M). In Markdown the first six self entries are exception machinery. The top inclusive entry there, the recursive context of invoke_moving, reports 1,510.5 M in a 160.23 M interval. Its own work in that context is about 2.17 M. Optimizing based on the larger number would target the wrong code.

## Reproduction

Run in this worktree with the supplied cache, from the repository root. The cache keys in measure.py identify the six binaries used. They include the original source checkout's paths in metadata. A tagged binary beside the program is the fallback if a key is absent. wbuild needs the targets/vendor directory on PYTHONPATH. The reference runs use the exact environment and argument arrays in measure.py. Run each line to completion before the next, in a fresh raw directory. The CSV files are generated with the tables. The last table goes at the end of this report.

```sh
PYTHONPATH="$PWD/targets/vendor" PYTHONHASHSEED=0 PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1 BELLA_FIDELITY=exact BELLA_TYPED=on taskset -c 0,1 .venv/bin/python val/wbuild.py prof bench/nothing.py targets/drivers/*.py
.venv/bin/python val/profile/measure.py python imports split warm warm_split cost bodies throws
.venv/bin/python val/profile/tables.py
```

## Files

* val/REPORT.md records the measurements, limits and ranked work.
* val/profile/measure.py runs the binaries, builds prefix controls from the drivers and checks outputs, including check's expected exit 1.
* val/profile/analyse.py reads compressed Callgrind records and reconstructs phases and nested body costs.
* val/profile/tables.py generates the numerical tables, grouping rules and estimates.
* val/profile/test_profile.py tests the parser and body accounting.
* val/profile/functions.csv contains all ranked symbols, groups, instruction and call counts for both systems.
* val/profile/modules.csv contains the per-unit initialization and reuse census.

Generated profiling traces, prefixes and timing logs from val/profile/raw are archived locally under build/worker5-profile/raw. Tagged executables and emitted C++ from bench and targets/drivers are under build/worker5-profile/tagged. These are scratch files. To regenerate the tables directly from that archive in this worktree use `PYTHONPATH=val/profile .venv/bin/python -c 'from pathlib import Path; import analyse; analyse.RAW=Path("build/worker5-profile/raw"); import tables; tables.main()'`. The wrapper also writes its normal build cache. No compiler, runtime, driver, specification, expectation or baseline source changed.

## Commands and outcomes

Run from the root with .venv/bin/python. Related invocations are grouped. Commands below omit CPU affinity where it only restricts scheduling. No wrapper for a suite or corpus was run.

* `valgrind --version` and `.venv/bin/python -V` returned valgrind-3.28.1 and Python 3.15.2.
* `BELLA_FIDELITY=exact BELLA_TYPED=on taskset -c 0,1 .venv/bin/python val/wbuild.py prof bench/nothing.py targets/drivers/*.py` built empty and slugs and stopped on missing pycodestyle without vendor on PYTHONPATH. wbuild forces 14 jobs, so its CPU affinity was restricted to two processors. Two serial profiling processes ran concurrently while it waited for the build slot. I did not synchronize the instant that wait ended with the running profiles, so there may have been brief overlap above two cores.
* `PYTHONPATH=$PWD/targets/vendor PYTHONHASHSEED=0 PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1 BELLA_FIDELITY=exact BELLA_TYPED=on taskset -c 0,1 .venv/bin/python val/wbuild.py prof targets/drivers/cli_tricky_check.py targets/drivers/data*.py targets/drivers/service*.py` returned built prof.
* Pilot `valgrind --tool=callgrind` on slugs under CPython, then Bella with m_main and module entry/return triggers, gave 100,857,139, 141,266,909 and 141,286,697 Ir respectively. The relative interpreter path caused site warnings in the CPython pilot. All recorded data use the absolute path. The final body run uses entry triggers and nested spans because combining before and after patterns omitted some boundaries.
* `.venv/bin/python val/profile/measure.py python imports` completed seven full programs and six prefixes. `.venv/bin/python val/profile/measure.py split` completed all seven CPython phase traces. `.venv/bin/python val/profile/measure.py warm` and `.venv/bin/python val/profile/measure.py warm_split` completed all seven private-cache controls.
* `.venv/bin/python val/profile/measure.py bodies` completed all six. An earlier `measure.py bella` pilot finished six, then failed to find the pending empty executable. There was a Valgrind debug-pipe cleanup warning for sales. Subsequent runs disable vgdb. The pilot tag was replaced by cost, with a working flush boundary.
* `PYTHONPATH=val/profile .venv/bin/python -c 'from measure import measure;measure("cli_easy_slugs","cost")'`, then `PYTHONPATH=val/profile .venv/bin/python -c 'from measure import measure,run_targets; [measure(n,"cost") for n in list(run_targets.load_targets())[1:]]'` (loop written as a for statement), then `PYTHONPATH=val/profile taskset -c 0 .venv/bin/python -c 'from measure import measure;measure("nothing","cost")'` measured the phase split. All seven passed. `.venv/bin/python val/profile/measure.py throws` passed for all six. Each pass checked recorded bytes and status. Reproduce the individual cost invocations together with `.venv/bin/python val/profile/measure.py cost`.
* `.venv/bin/python val/profile/analyse.py cli_easy_slugs cli_tricky_check` and the same command with `data_easy_sales data_tricky_toml service_easy_tokens service_tricky_markdown` passed nesting checks. Python diagnostics using Profile, read and phases inspected raw stacks, throw sites, aggregate Ir and per-symbol counts. The first tables.py run detected an extra nested import after tokens' prefix. Inspection of cost.21 showed the driver's Clock classes running, so the prefix boundary stays at the fifth import.
* `DEBUGINFOD_URLS='' gdb -q -nx -batch -iex 'set debuginfod enabled off' -iex 'set index-cache enabled off' -ex 'set disable-randomization off' -ex 'starti' -ex 'p (void*)main' --args build/compiled/cli_easy_slugs-*/cli_easy_slugs` on the cached slugs program could not trace the process (ptrace blocked). Automatic approval of the retry failed. No data-use result from GDB.
* `.venv/bin/python val/profile/test_profile.py` passed two initial, then four final tests. `.venv/bin/ruff check val/profile/*.py` passed. `.venv/bin/python -m mypy val/profile/*.py` initially found re-export and variable-type errors, corrected, then passed all four files.
* `.venv/bin/python -u val/profile/tables.py > val/profile/raw/measured.md` passed all phase totals, nesting and throw reconciliations. `callgrind_annotate --inclusive=yes --auto=no --threshold=100 val/profile/raw/service_tricky_markdown.cost.24` initially hit a closed grep pipe, rerun successfully. Python assertions checked 59,151,771 total, 50,759,629 regex compiler and 10,699,382 initial throw Ir against that part, 36 lists of 30 and 1,392 unique target/unit rows. All passed.

* `taskset -c 0 .venv/bin/python val/profile/measure.py verify` checked the newly built local copies with Callgrind. All seven matched bytes and status. Whole Ir in registry order was 141,220,922 / 316,358,755 / 181,385,650 / 278,264,628 / 182,991,079 / 447,700,830 and 35,588,714 for nothing. A Python check of the verify and cost logs confirmed all seven differ by less than 0.1%. Repeated ruff, mypy and four unit tests passed.

* The archive command in Files was run with `> build/worker5-profile/recheck.md`, followed by `cmp build/worker5-profile/raw/measured.md build/worker5-profile/recheck.md`. The two numerical reports compared byte for byte equal.

## Not finished or not run

Data-only reuse and native-only module bodies have no count. The import boundary has the binding limitation above. Per-phase wall time inside the processes, hardware counters, cache misses, peak memory, continuous workloads, different inputs, alternate hash seeds, native CPython raise counts, Nuitka, optimizations and their actual savings were not measured. No new runtime or pass was implemented. Compiler unit suites, conformance, broad targets checks, nightly query, make test and make check were not run.

## Questions left open

No change to the specification or L2 is required for measurement. Which bytecode cache state should future phase 2.5 comparisons publish? The standard harness suppresses writes and an empty vendor cache changes TOML by about 258 M Ir. Both states are recorded here. Whether an optimization can eliminate an internally consumed IndexError without changing observable lifetimes or GC points needs a proof and review, given section 9 and the measured SubPattern path. No new L2 rule or deviation is assumed.

## Outside the task

No output divergence observed on these fixed seed-zero inputs. The supplied binaries retain their build checkout's absolute paths. The wrapper used from the worktree root needs PYTHONPATH for the vendor imports and can rebuild path-dependent units. The path difference was visible in strings for slugs and in the different link keys. The target harness already sets that variable.

## Ranked steps

The order uses summed projected Ir savings for one invocation of each target. Each estimate scales a measured cost by the stated assumed removable fraction. These are engineering scenarios, with no speedup measured. A path can turn out to be unprofitable. Halving the assumed coverage halves the saving. Effects overlap, so the rows cannot be added. In particular removing throws in the regex compiler will also reduce dispatch, unwinding and collection. Low-risk lookup work could be tried ahead of the two larger, higher-risk projects.

1. **Specialize the regex compiler's common sequence loop. High risk.** CPython Lib/re/__init__.py 332–375 checks two caches, then _compiler.py 757–783 parses and emits pattern code. SubPattern at _parser.py 168–171 supplies indexing but no iterator. Bella's runtime/src/ops.cpp 2392–2404 advances SeqIt by calling getitem until IndexError. That reaches the list subscript and index_in throw at 1947. Target an L2 or lower guarded library loop over an exact unmodified SubPattern with ordinary list data. At each step preserve the live index and current list, and guard class, special methods, data access, builtin dependencies and loss of the original path. On failure resume with the same iterator state. Prove that the terminal access is an internally consumed miss, including traceback lifetime, tracing exclusions, implicit exception context, GC triggers and recursion accounting. Otherwise retain normal execution. Then specialize the Tokenizer indexing hot path under corresponding proofs. Keep public caches, flags, warnings, dynamic plugins, rebinding and pattern identities intact. A replacement that simply embeds precompiled patterns would need much stronger proofs about skipped Python effects. The 20% of outer compiler cost is anchored by 53 M in first throws on SubPattern alone across all six plus later resumes. Actual eligibility of these sites is unknown.
2. **Reduce GC traversal overhead. High risk.** runtime/include/bella/object.hpp 4034–4127 and 4282 onward already walk plain containers directly during mark and black scan. Other objects fill a scratch vector. White scan and restoration revisit children. Extend the direct visitor to high-volume PyFunction and class edges in runtime/src/core.cpp 510 onward and visit_class, including closure and globals ordering. Consider a reusable ordered child range for repeated white walks while code cannot run. Keep every collection and the exact edge multiset, order, weak callbacks, resurrection and finalization. Start in refmodel, compare against children_of with BELLA_CHECK_GC_WALK, then check exit ordering against section 9. The scenario saves one fifth of trial_deletion, leaving its count and root processing intact. Exit alone has 11–21 M in those trials. The share of non-container edges and scratch memory cost remain unmeasured.
3. **Index the immutable CPython name table. Low risk.** runtime/src/call.cpp 2324–2344 caches scope ranges in a hash map but still hashes scope bytes and binary-searches the range by substring for cpython_find. Generate a scope ID and a direct index for known names alongside tools/cpython_names.py's table. Verify full bytes on a hit and keep the existing search on misses and dynamic scopes. Cache only the immutable metadata answer. Descriptor dispatch and mutable class dictionaries must still be checked in their own order. Exhaustively compare all generated entries, unknown names, aliases and denial reasons. The scenario replaces half of cpython_find inclusive work, allowing for verification and fallback. Static hit rate and code size were not measured.
4. **Reduce ordinary class setup. High risk.** runtime/prelude/build_class.py 114 onward updates bases, chooses the metaclass, calls prepare, validates the namespace, calls the body and invokes the metaclass. runtime/src/types.cpp 1332 onward checks bases and the winning metaclass before type_new. Add a guarded runtime path for exact type, ordinary bases and default preparation, avoiding generic argument packing and redundant resolution only while the original bindings remain valid. Preserve the fresh mapping, body, class cell, MRO checks, __set_name__, __init_subclass__, errors and decorator order. Check guards again around arbitrary code without replaying the body. ABCs, enum, dataclasses, special bases and custom metaclasses need the generic route unless independently proven. 8% models roughly a third of outer build_class cost eligible and a quarter saved there. Eligibility was not counted. The outer builder includes expensive nested effects.
5. **Specialize positional calls in general library code. Medium to high risk.** runtime/include/bella/runtime.hpp invoke_moving builds a Handed record. runtime/src/call.cpp invoke_other and bind (334 onward) handle dynamic descriptors, transferred arguments, keyword/default cases and errors. Extend the guarded direct-call path from pipeline/l4/lower.py to hot untyped call sites with exact function, live code, matching positional arity and no stars or keywords. Initialize the frame from the handed arguments. Preserve the callable's count, argument release order, frame visibility, recursion checks, default changes and tracing of errors. Fall back before any ownership transfer. Model 18% of calls self, roughly half eligible at one third saved, never the recursively inflated inclusive count. The arity distribution was not measured.
6. **Streamline exact-string dict insertion. High risk.** object.hpp probe and insert_new already short-circuit identity and exact strings. Specialize the no-dummy, combined, exact-string insertion path for known interned names, sharing a successful probe with the insert while the version and resize conditions stay valid. Preserve growth points, layout, order, cell updates, hash, and re-entrant equality on fallback. Change the reference model first. Assume 15% of dict self. The frequency of qualifying insertions was not measured.
7. **Share repeated name interning. Medium risk.** pipeline/backend/cpp.py 506 onward generates per-unit initialization. object.hpp 654 onward hashes a string view and inserts into the intern table on miss. Emit shared lazy pointer slots for identical identifier bytes across units and use the ordinary interner on the first access. Keep runtime-created names, encoding, identity and allocation failure order. BELLA_NAME already caches within a site. Test for executable size and extra static initialization before adopting. Assume 15% of intern inclusive. Duplicate names across actually initialized units were not counted.
8. **Avoid the first weakref hash miss throw. Medium risk.** runtime/prelude/_weakref.py 132–143 catches AttributeError from the unset _hash slot. For the known exact storage path use runtime/src/ops.cpp optional_state (1626) via a prelude intrinsic, distinguish unset from a stored value and retain the current dead-target, cached class-hash and fallback paths. Preserve attribute hooks, exception state, target retention and hash errors. Model 80% of initial __cxa_throw cost on that stack and no credit for later unwind. The share using the guarded storage path is unknown.

Projected **millions of instructions removed** and **percent of Bella whole** follow. The percentage in the first column is the assumed reduction of the cost identified above.

| Candidate and assumed fraction | slugs | check | sales | toml | tokens | markdown | Sum M |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Regex compiler 20% | 0.77 (0.5%) | 10.66 (3.4%) | 3.82 (2.1%) | 5.20 (1.9%) | 1.92 (1.0%) | 37.70 (8.4%) | 60.07 |
| GC traversal 20% | 3.82 (2.7%) | 5.27 (1.7%) | 4.39 (2.4%) | 6.64 (2.4%) | 4.69 (2.6%) | 7.76 (1.7%) | 32.57 |
| Static name table 50% | 2.92 (2.1%) | 4.90 (1.6%) | 3.49 (1.9%) | 5.39 (1.9%) | 3.74 (2.0%) | 7.53 (1.7%) | 27.98 |
| Class construction 8% | 2.72 (1.9%) | 5.55 (1.8%) | 3.26 (1.8%) | 6.09 (2.2%) | 3.85 (2.1%) | 6.28 (1.4%) | 27.74 |
| Call and bind 18% | 1.29 (0.9%) | 3.72 (1.2%) | 1.88 (1.0%) | 3.33 (1.2%) | 2.01 (1.1%) | 5.15 (1.1%) | 17.38 |
| Exact keys 15% | 1.67 (1.2%) | 2.54 (0.8%) | 1.80 (1.0%) | 2.71 (1.0%) | 1.96 (1.1%) | 3.16 (0.7%) | 13.83 |
| Interning 15% | 1.69 (1.2%) | 2.43 (0.8%) | 1.80 (1.0%) | 2.46 (0.9%) | 1.93 (1.1%) | 3.29 (0.7%) | 13.61 |
| Weakref hash 80% | 1.20 (0.8%) | 1.22 (0.4%) | 1.45 (0.8%) | 1.67 (0.6%) | 1.20 (0.7%) | 1.20 (0.3%) | 7.93 |
