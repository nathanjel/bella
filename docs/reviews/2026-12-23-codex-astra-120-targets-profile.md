# Worker 46 • instruction and throw measurements
Tree f7b355c46ff781cf9be4984cd415c6e0d6b5efe2. No compiler edits. Valgrind 3.28.1. Nuitka not installed (.venv/bin/python -m nuitka --version). Collection starting under val/w46/.

Collection uses `build_all.py` from the repository root with the slot acquired via val/slots.py exactly as val/wbuild.py does. This preserves the absolute run_filename and main_file as in the actual harness and keeps artifacts out of drivers/. Controls retain the top-level import statements in source order. The throw probe sample.cpp exercises three fresh throws each rethrown once. Trial Callgrind dumps showed all six catches. measure.py requests boundaries on fresh throw and rethrow entry, and begin_catch and end_catch return, with 32 caller contexts for __cxa_throw only.

First checked trace, cli_easy_slugs, matched the recording natively and under Valgrind. reader.py and stats.py reconcile self Ir with Callgrind's 116,252,894. There are 81 fresh throws, 4,910,175 Ir in unwind intervals. Ten old-protocol list ends. The checked CPython C paths for sequence iteration, list and str indexing and dict misses are recorded below with the final analysis.

Diagnostic reference.py ran all six with the pinned interpreter's sys.monitoring RAISE callback and compared output. All matched. re/_parser.py:171 raised IndexError 212 and 835 times on check and markdown respectively, matching the prior session's deltas. This diagnostic is separate from the seven-process timings. The additional launcher, import caches and events on propagation make these Python counts evidence for sites, not a way to count Bella throws.

Second native comparison cli_tricky_check succeeded including its expected exit 1. Its Callgrind run is in progress. Both queues use measure.py in series within each queue, at most two concurrent profiles. The launcher reports a sys.prefix spelling warning for ../../.venv, the child processes use the normalized absolute .venv path. The checked stderr streams contain no launcher warning.

The current reporting scripts pass Ruff and mypy. They are being tested against the remaining traces as they finish. Collection is still running. No conformance corpus, large suites or compiler modifications.

The checked slugs, check and sales profiles account for 116,252,894, 259,481,404 and 150,342,874 Ir. The respective fresh throw counts are 81, 610 and 138. Removing the measured SubPattern list-end class leaves 71, 398 and 55. Counts include process init and teardown. At this checkpoint all three traces have a site and category for every throw.

## How to reproduce

Work at the repository root on the named tree, using a fresh val/w46 output directory containing the scripts. measure.py deliberately refuses to overwrite an existing profile. The main build log is build.log. Run `.venv/bin/python val/w46/build_all.py`. The two queues described at the end can run as builds finish or serially after the build. They invoke measure.py for one binary at a time. Each program uses targets/run_targets.py load_targets(), cwd targets/, env_for(0) and the target's argv. Each control inherits the corresponding argv. The build child also uses env_for(0), including targets/vendor on PYTHONPATH. It sets TMPDIR within val/w46 and calls the same slot code as wbuild. The compiler manages its usual build/compiled cache. No changes were made to the compiler, recordings or benchmark inputs.

Each target gets seven direct binary runs and seven fresh .venv/bin/python -P -s processes. The minimum uses perf_counter around subprocess.run including pipes and wait, excluding comparisons and file writes. Both series and the profile compare stdout and stderr byte for byte and exit against the authoritative 3.15.2 metadata, including exit 1 for check. The controls must be silent and exit 0. No CPU pinning. Exactly one Callgrind process per target and control. All use --tool=callgrind --dump-instr=no --collect-jumps=no. Valgrind diagnostics use a separate log. measure.py saves the executable SHA-256, which stats.py verifies against the same binary after profiling.

Run `.venv/bin/python val/w46/stats.py` after collection, then `.venv/bin/python val/w46/hot.py` and `.venv/bin/python val/w46/report.py`. All generated analysis tables below and the TSV exports come from this last command. sources.json preserves the Python mappings from the build cache. shapes.json contains the manually reviewed text for that mapping. The optional diagnostic `.venv/bin/python val/w46/reference.py` records Python raise events. For additional detail the full profiles are *.cg.zst, readable with zstdcat.

## Reading the measurements

* Ir counts executed guest instructions. One run each, one x86-64 Xeon D-2141I host, heavy concurrent builds. Counts are more stable than elapsed times. Neither counts nor seven-run minima predict performance elsewhere. Different paths, inputs, allocator state, random module initialization, host environment or versions can change counts. Shares over all six weight each instruction equally.
* The import controls and nothing include exit. Total minus control is a paired difference, including changes to teardown and initialization. To separate these, the target trace also supplies a bound. The first segment that enters m_main::module_body ends inside the driver's imports. Subtract the partial incoming module_body edge from cumulative Ir there to get process work before the driver. Charge the driver's direct init_constants, module_started, namespace_cells and runtime_call edges to startup. The generated driver body is checked to have only imports on runtime_call, with matching call counts. Charge only unambiguous post-import edges such as invoke, function construction and global reads to work. All residual module self and mixed edges are “unsplit”. Each lower bound can increase by at most that amount. After-driver work is the rest outside the body, including exit. Imports triggered later by program actions stay with the program.
* The function tables use full Callgrind names, with identical labels pooled. Self is exclusive. Inclusive is self plus outgoing edge Ir, including continuation pieces with zero new calls at dump boundaries. Inclusive costs overlap, especially in recursive cycles. Neither inclusive rows nor independent optimization ceilings should be summed. Full per-symbol and caller/callee values accompany each profile. The Python ranking pools f_ symbols by emitted name across targets, combines clone suffixes, distinguishes the drivers, and includes prelude functions implementing Python builtins. Module bodies and constant initializers are in the full tables. Direct helper counts and edge Ir pool overloads by short name, excluding emitted-to-emitted calls. A helper can serve several expressions in one function. Inline work stays in the caller, so these edges do not give line-level timings.
* categories.py is the ordered name rule. short() removes bella:: and anonymous-namespace prefixes and drops arguments. First regex wins. Hex-only symbols wholly inside unwind intervals count as exception machinery. The residue is explicit. “Other” is split among named operations, class setup, globals, library and loader work. Emitted Python outside specifically named subsystems is separate. Generic comparisons, C++ hashing, memory operations and generic item dispatch are not apportioned to the containers that may have used them. Inlined polls, line stores, small-integer arithmetic, per-container loops and reference operations cannot be peeled out of caller self. The signal row is only visible out-of-line work. Each *.self.tsv shows the decision for each symbol.
* Target profiles add --combine-dumps=yes --separate-callers32=__cxa_throw --dump-before=__cxa_throw --dump-before=__cxa_rethrow --dump-after=__cxa_begin_catch --dump-after=__cxa_end_catch. reader.py accumulates each segment from throw or rethrow entry through return from begin_catch, including landing pads, frame cleanup and intervening end_catch calls. It keeps stacks of active unwinds and caught exceptions so a rethrow follows the original throw. Only the innermost active unwind receives each segment. Costs of constructing the error before the throw, running the handler and teardown after catching are excluded. This measures C++ transfer, not all cost of Python errors. Named destructor self is a subset, with inlined cleanup in other rows. Address-only code includes stripped libgcc routines. No interpolation by frequency.
* Fresh means __cxa_throw. A new C++ transfer of an existing Python object counts again. __cxa_rethrow counts separately. The test trace demonstrates the distinction. The consumer is identified from the context and the final catching symbol, checked against the source. events.tsv retains every event and up to 32 callers, including clone frames and the complete observed catch list. Adjacent repeated names can be a cold clone of the same function. The site table pools events with identical first three short frames, nearest emitted frames, category and last handler. A name alone cannot distinguish multiple loads in the same function.

All 13 builds succeeded. Native target comparisons passed, and the first five profiles match the recordings. TOML has 250 throws, of which 118 are the old-protocol class. The Python Sequence.__iter__ loop in list(fields) style consumption, here list(again["project"]["dependencies"]), catches one separate IndexError. Tokens has 106 throws including 21 old-protocol ends. bench/nothing.py measured 30,586,581 Ir.

## Python evidence and boundaries

The C paths below are in val/cpython-src/tree/Python-3.15.2. The Python line references are to the installed pinned Lib unless a repository path is given.

* re/_parser.py lines 168–171 accepts slices and otherwise returns self.data[index]. Objects/listobject.c:3722 and 696 use list_item and PyErr_SetObject(IndexError) for the invalid index. Python/errors.c:152 normalizes immediately with _PyErr_CreateException. Objects/iterobject.c:53 calls PySequence_GetItem then clears IndexError or StopIteration and drops the sequence. So there is a real Python error on this normal end. In the compiler loop the consumer unpacks pairs but the terminal throw belongs to advancing the sequence. A second consumer builds a sequence for list slice assignment.
* re/_parser.py:243 catches IndexError around decoded_string[index]. Objects/unicodeobject.c:13812 and 11707 call unicode_getitem and PyErr_SetString with IndexError. Python/errors.c:298 then 152 create the instance. This is a local parser test for end of text, independent of SubPattern iteration.
* re/__init__.py:337 directly indexes _cache2 by a tuple, then catches KeyError. enum.py:288 probes the value map. Objects/dictobject.c:3756–3780 first checks __missing__ on a subclass, then Python/errors.c:258 explicitly calls KeyError(key). This differs from a plain dict.get miss. os._Environ also remaps the resulting KeyError. Its second raise is separately counted.
* inspect.py:2477 and 2489 try obj.__signature__ and obj.__partialmethod__. CPython monitoring recorded 30 AttributeError events at each line for check. Objects/object.c:1997 creates AttributeError for an unsuppressed miss. PyObject_GetOptionalAttr at 1393 can suppress construction on generic, type and module misses. A Python hook can still raise, as typing.py:1330 does. An internal C++ AttributeError from execute in runtime/include/bella/object.hpp:2823–2845 can precede the actual Python error.
* In check, targets/vendor/pycodestyle.py lines 451, 476, 816, 1009 and 1457 iterate regex matches. The callable iterator at Objects/iterobject.c:224 returns NULL on sentinel equality. The comprehension at pycodestyle.py:166 consumes OrderedDict values. Objects/odictobject.c:1740 and 1812 stop on no next key. The tokenize prefix loops use Modules/itertoolsmodule.c:2186 and 2946, where product and permutations roll over to stopped and NULL. None needs a Python StopIteration for ordinary exhaustion. Python/bltinmodule.c:1776–1792 distinguishes next with a default from next without one. A no-default next in Bella's implementation of a CPython C iterator is not necessarily observable in CPython. For example pairwise calls tp_iternext directly at Modules/itertoolsmodule.c:347. In Bella its internal next and subsequent transfer of the same error both call __cxa_throw.
* The meaning of “yes” is that CPython creates an exception for the corresponding path. CPython can execute a different sequence of probes. Frozen bootstrap, optional modules, importer caches, environment and C versus prelude implementations make a one-to-one trace comparison inappropriate. sys.monitoring.RAISE in reference.py can also see propagation. It is independent supporting evidence.
* The old-protocol change described by the other session is not applied here. The residual is arithmetic on these traces. All cost ceilings below apply only to the indicated charged component. They assume that the full charged work could disappear, before replacement checks and fallbacks. They are intentionally loose where eligibility cannot be recovered from a symbol. C++ unwind ceilings leave out named destructor work. They are not elapsed-time predictions. Any new compiler rewrite needs the repository's model, case and validation process.

Objects/moduleobject.c:1391–1409 calls a module's __getattr__ and clears AttributeError when suppression was requested. A plain optional miss with no hook can return NULL directly. The 114 import attribute probes comprise 36 direct bootstrap _spec_from_module misses, six FrozenImporter type misses and 72 module hook raises. Python/import.c:3974 and 4053–4069 delegate to _find_and_load. The pinned _find_and_load_unlocked raises ModuleNotFoundError at frozen line 1242 for a missing spec, as recorded by reference.py. This corresponds to runtime/prelude/bootstrap.py:993. Missing modules in the two environments need not coincide.

## Result on this tree

All six full programs matched the authoritative stdout, stderr and exit both normally and under Callgrind. All seven controls passed. Total **1,278,336,970 Ir**. Summing the bounded in-process measurements gives **895,676,712 Ir (70.07%)** attributable to startup, **231,457,945 (18.11%)** attributable to program work, **151,046,369 (11.82%)** after the driver and just **155,944 (0.0122%)** within the driver that cannot be split. Import-only whole processes total 1,039,504,002 Ir including teardown. The category for the import system counts its own code only. Most startup cost appears under the work of the imported modules, object machinery and runtime. Unassigned self is 1.20% pooled and at most 1.38% for any target.

**2,276 fresh throws**, 405 rethrows, **131,473,238 Ir (10.28%)** in the measured unwind intervals. The old-protocol class alone is 1,279 fresh throws and 79,570,106 Ir (6.22%). It leaves **997 fresh throws and 51,903,132 Ir (4.06%)** in all other classes. The 1,279 comprise 1,234 regex compiler loop ends and 45 slice materializations. The emitted SubPattern.__getitem__ entry's own body accounts for only 2,984,812 Ir across all calls. Its callees and the later unwinding explain why optimizing by emitted self alone would miss this path. The exceptions category and unwind intervals measure different things. One includes exception setup outside transfer. The other includes cleanup and loader work inside transfer.

No observed fresh throws were attributable to a defaulted next, zip, enumerate, membership or ordinary iterable unpack exhaustion, a dict.get implementation miss, int parsing, NotImplemented from hashing or comparison, a codec failure or native regex backtracking. The plugin failure was invalid unpack arity after rsplit, not normal exhaustion. The token driver exercised bad and expired tokens. Its eight C++ throws include propagation of existing Python errors. The CLI driver's deliberate SystemExit(1) matches the recording. The Markdown renderer's 14 missing methods cause 14 internal lookup transfers and 14 Python AttributeError transfers before its registered-method fallback. No extra throws for these were imputed to CPython.

The most expensive single transfer path is already covered by the other session's proposed change. Beyond that work, I would examine the collector's trial-deletion loop first among the general changes and the four ordinary prelude iterator ends first among the remaining iterator changes. The former has the largest measured self budget of the new proposals. The latter have a direct CPython end signal and an identifiable consumer. The ranked list below uses measured component ceilings. In particular there is no count of actually redundant temporary releases. The destructor ceiling covers all calls to that function and could yield very little. Recheck guard hit rates and costs before choosing between changes with similar budgets.

## Tables

The subsets in the operation detail include str_* helpers plus intern, siphash13, Str construction and indexing. Other selected categories show names over 20,000 pooled Ir and every named signal helper. runtime/src/ops.cpp:2337 dispatches range, tuple, list and other builtin iterator kinds inside a single iterator_next switch, and :2486 routes for_next to that switch or iternext. The binary has no per-case call edges. These costs remain pooled. Named prelude iterator steps and generator resumptions are shown separately when visible. The rules table and full TSV are the exact mapping.

### Process times in ms, minimum of seven

Generated by `.venv/bin/python val/w46/report.py`.

| Target | CPython | Bella |
|---|---|---|
| cli_easy_slugs | 91.708 | 97.628 |
| cli_tricky_check | 433.413 | 617.993 |
| data_easy_sales | 204.793 | 408.384 |
| data_tricky_toml | 592.704 | 430.024 |
| service_easy_tokens | 61.463 | 76.930 |
| service_tricky_markdown | 114.367 | 132.273 |

Nuitka not installed. bench/nothing.py took 30,586,581 Ir including exit.

### Startup and work in Ir

Generated by `.venv/bin/python val/w46/report.py`.

| Target | Total | Imports control | Control % | Total − control | Before driver | Driver import calls | Startup ≥ | % ≥ | Work ≥ | % ≥ | Unsplit | After driver |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cli_easy_slugs | 116,252,894 | 99,433,462 | 85.53% | 16,819,432 | 28,063,037 | 55,770,094 | 83,862,718 | 72.14% | 13,958,734 | 12.01% | 15,208 | 18,416,234 |
| cli_tricky_check | 259,481,404 | 217,159,046 | 83.69% | 42,322,358 | 28,166,867 | 164,123,580 | 192,291,087 | 74.11% | 42,816,070 | 16.50% | 29,819 | 24,344,428 |
| data_easy_sales | 150,342,874 | 134,484,425 | 89.45% | 15,858,449 | 28,327,226 | 88,064,963 | 116,428,707 | 77.44% | 13,524,797 | 9.00% | 19,480 | 20,369,890 |
| data_tricky_toml | 230,029,310 | 205,881,456 | 89.50% | 24,147,854 | 28,494,676 | 145,168,206 | 173,663,610 | 75.50% | 22,663,142 | 9.85% | 32,025 | 33,670,533 |
| service_easy_tokens | 152,684,068 | 144,099,382 | 94.38% | 8,584,686 | 28,238,434 | 95,740,465 | 124,023,003 | 81.23% | 7,794,770 | 5.11% | 22,507 | 20,843,788 |
| service_tricky_markdown | 369,546,420 | 238,446,231 | 64.52% | 131,100,189 | 28,276,228 | 177,130,647 | 205,407,587 | 55.58% | 130,700,432 | 35.37% | 36,905 | 33,401,496 |

### Self Ir by first matching rule

Generated by `.venv/bin/python val/w46/report.py`.

| Category | slugs | check | sales | toml | tokens | markdown | Combined |
|---|---|---|---|---|---|---|---|
| Exceptions | 5,314,163 (4.57%) | 34,209,535 (13.18%) | 9,237,695 (6.14%) | 14,769,010 (6.42%) | 7,272,753 (4.76%) | 62,363,054 (16.88%) | 133,166,210 (10.42%) |
| Collector | 14,726,205 (12.67%) | 21,864,890 (8.43%) | 16,651,733 (11.08%) | 26,441,007 (11.49%) | 17,974,757 (11.77%) | 31,052,467 (8.40%) | 128,711,059 (10.07%) |
| Calls and frames | 9,242,254 (7.95%) | 25,792,492 (9.94%) | 13,446,976 (8.94%) | 23,470,218 (10.20%) | 14,244,492 (9.33%) | 34,642,940 (9.37%) | 120,839,372 (9.45%) |
| Refcounts and death | 10,035,412 (8.63%) | 24,837,666 (9.57%) | 13,540,041 (9.01%) | 22,056,043 (9.59%) | 14,101,651 (9.24%) | 34,003,953 (9.20%) | 118,574,766 (9.28%) |
| Strings | 13,241,232 (11.39%) | 21,818,932 (8.41%) | 15,450,859 (10.28%) | 20,533,498 (8.93%) | 15,494,241 (10.15%) | 30,027,834 (8.13%) | 116,566,596 (9.12%) |
| Other • generic operations | 9,233,911 (7.94%) | 16,767,531 (6.46%) | 11,958,360 (7.95%) | 15,602,815 (6.78%) | 12,185,798 (7.98%) | 23,786,327 (6.44%) | 89,534,742 (7.00%) |
| Attributes and caches | 6,511,513 (5.60%) | 16,664,423 (6.42%) | 9,002,625 (5.99%) | 19,504,379 (8.48%) | 9,571,852 (6.27%) | 22,419,507 (6.07%) | 83,674,299 (6.55%) |
| Allocation | 9,202,863 (7.92%) | 15,062,654 (5.80%) | 10,607,274 (7.06%) | 15,047,135 (6.54%) | 11,214,294 (7.34%) | 19,565,541 (5.29%) | 80,699,761 (6.31%) |
| Other • class and runtime setup | 7,530,055 (6.48%) | 13,892,461 (5.35%) | 9,295,943 (6.18%) | 14,827,989 (6.45%) | 10,092,833 (6.61%) | 19,453,000 (5.26%) | 75,092,281 (5.87%) |
| Other • loader and libc | 9,068,406 (7.80%) | 11,872,574 (4.58%) | 9,850,113 (6.55%) | 12,360,112 (5.37%) | 10,304,315 (6.75%) | 14,389,460 (3.89%) | 67,844,980 (5.31%) |
| Dictionaries | 8,342,838 (7.18%) | 12,337,842 (4.75%) | 8,724,588 (5.80%) | 12,789,929 (5.56%) | 9,562,731 (6.26%) | 15,414,005 (4.17%) | 67,171,933 (5.25%) |
| Emitted Python | 3,118,876 (2.68%) | 9,094,335 (3.50%) | 5,394,252 (3.59%) | 9,657,366 (4.20%) | 4,852,096 (3.18%) | 8,996,258 (2.43%) | 41,113,183 (3.22%) |
| Other • globals and modules | 3,050,679 (2.62%) | 7,188,831 (2.77%) | 4,297,314 (2.86%) | 6,424,147 (2.79%) | 4,266,736 (2.79%) | 9,538,968 (2.58%) | 34,766,675 (2.72%) |
| Regex | 642,718 (0.55%) | 8,802,746 (3.39%) | 2,545,698 (1.69%) | 2,537,134 (1.10%) | 793,265 (0.52%) | 16,875,526 (4.57%) | 32,197,087 (2.52%) |
| Iteration | 926,940 (0.80%) | 5,719,422 (2.20%) | 1,495,782 (0.99%) | 2,674,809 (1.16%) | 1,508,610 (0.99%) | 5,705,587 (1.54%) | 18,031,150 (1.41%) |
| Lists and tuples | 1,359,936 (1.17%) | 4,104,967 (1.58%) | 1,805,005 (1.20%) | 2,896,247 (1.26%) | 1,879,631 (1.23%) | 5,350,904 (1.45%) | 17,396,690 (1.36%) |
| Other • C++ library | 2,240,244 (1.93%) | 2,953,141 (1.14%) | 2,485,848 (1.65%) | 3,182,161 (1.38%) | 2,526,543 (1.65%) | 3,632,654 (0.98%) | 17,020,591 (1.33%) |
| Unassigned | 1,132,578 (0.97%) | 2,971,975 (1.15%) | 1,641,413 (1.09%) | 2,571,503 (1.12%) | 1,938,597 (1.27%) | 5,083,633 (1.38%) | 15,339,699 (1.20%) |
| Integers | 196,253 (0.17%) | 1,298,689 (0.50%) | 1,231,584 (0.82%) | 612,322 (0.27%) | 634,511 (0.42%) | 3,882,677 (1.05%) | 7,856,036 (0.61%) |
| Import system | 741,280 (0.64%) | 855,046 (0.33%) | 894,997 (0.60%) | 1,097,431 (0.48%) | 1,020,694 (0.67%) | 1,253,936 (0.34%) | 5,863,384 (0.46%) |
| Other • data types | 148,923 (0.13%) | 894,641 (0.34%) | 578,656 (0.38%) | 796,825 (0.35%) | 484,197 (0.32%) | 1,844,117 (0.50%) | 4,747,359 (0.37%) |
| I/O and encoding | 239,354 (0.21%) | 467,917 (0.18%) | 199,857 (0.13%) | 170,950 (0.07%) | 753,191 (0.49%) | 257,773 (0.07%) | 2,089,042 (0.16%) |
| Signals and lines | 6,261 (0.01%) | 8,694 (0.00%) | 6,261 (0.00%) | 6,280 (0.00%) | 6,280 (0.00%) | 6,299 (0.00%) | 40,075 (0.00%) |

### Hottest emitted Python functions by combined self

Generated by `.venv/bin/python val/w46/report.py`.

| Source | Self Ir | Construct and cost | Direct helper calls | Direct edge Ir |
|---|---|---|---|---|
| `re/_parser.py:240 Tokenizer.__next` | 4,912,570 | Read position, subscript decoded text and advance. Escapes add another read and concatenate. Caught IndexError on exhaustion. | `decref` 53,297, `incref` 42,117, `std::uncaught_exceptions` 20,792, `getitem` 10,965, `__memcmp_avx2_movbe` 9,699 | `getitem` 6,501,837, `decref` 493,388, `std::uncaught_exceptions` 374,256 |
| `re/_parser.py:511 _parse` | 3,648,710 | Regex token loop. Calls tokenizer helpers, tests literals and sets, indexes tokens and emits operations. Recursive branches inflate call edges. | `Ref::~Ref` 234,064, `is_exact_str` 46,079, `incref` 45,170, `load_global` 20,855, `invoke_moving` 19,438 | `invoke_moving` 145,504,574, `invoke_method_moving` 16,021,484, `getitem` 14,044,134 |
| `re/_parser.py:168 SubPattern.__getitem__` | 2,984,812 | Test isinstance(index, slice), subscript self.data and optionally construct a subpattern. Includes old-protocol end throws. | `decref` 24,569, `load_global` 18,252, `incref` 16,453, `Ref::~Ref` 10,232, `invoke_moving` 9,377 | `getitem` 54,093,851, `_Unwind_Resume` 10,098,643, `invoke_moving` 9,612,951 |
| `re/_compiler.py:39 _compile` | 2,525,323 | Iterate and unpack opcode pairs, dispatch, emit and recurse. for_next includes subscript exhaustion. | `Ref::~Ref` 170,333, `incref` 31,492, `load_global` 19,696, `invoke_moving` 15,549, `decref` 15,150 | `invoke_moving` 387,378,927, `for_next` 90,954,262, `Ref::~Ref` 2,016,987 |
| `runtime/prelude/builtins.py:438 _wraps` | 2,077,486 | Four attribute names in a loop. Dynamic getattr then setattr and finally release each value. | `decref` 45,255, `Ref::~Ref` 10,344, `load_global` 10,344, `invoke_other` 10,344, `for_next` 6,465 | `invoke_other` 10,936,672, `load_global` 676,870, `decref` 398,036 |
| `re/_parser.py:178 SubPattern.getwidth` | 2,049,824 | Walk opcode tuples, update integer bounds, recursively ask child widths and cache the pair. | `Ref::~Ref` 96,607, `load_global` 19,480, `decref` 15,472, `incref` 13,155, `std::uncaught_exceptions` 6,376 | `invoke_method_moving` 4,097,586, `invoke_moving` 2,510,099, `compare` 1,723,795 |
| `re/_parser.py:261 Tokenizer.get` | 1,801,918 | Save lookahead, load and call the private advance method, return saved token. | `decref` 20,901, `load_method` 6,967, `invoke_method_moving` 6,967, `detail::new_site` 12, `getattr_site` 6 | `invoke_method_moving` 9,019,762, `load_method` 2,196,379, `decref` 148,444 |
| `runtime/prelude/build_class.py:123 build_class` | 1,283,205 | Check bases, prepare namespace, call class body then metaclass. Includes expanded-argument dispatch. | `Ref::~Ref` 111,221, `incref` 21,883, `invoke_moving` 7,861, `load_global` 6,489, `std::uncaught_exceptions` 4,600 | `invoke_moving` 179,827,102, `call_ex` 78,603,939, `Ref::~Ref` 3,210,572 |
| `re/_parser.py:256 Tokenizer.match` | 1,275,003 | Compare lookahead and call advance on equality. | `decref` 14,739, `__memcmp_avx2_movbe` 2,008, `invoke_method_moving` 1,750, `load_method` 1,750, `compare` 158 | `invoke_method_moving` 3,066,410, `load_method` 553,024, `compare` 204,136 |
| `re/_compiler.py:248 _optimize_charset` | 1,010,372 | Loop over character-set operations, mark bitmap entries and compress runs. Integer indexing and comparisons. | `Ref::~Ref` 33,140, `for_next` 7,067, `setitem` 5,433, `incref` 4,568, `decref` 4,461 | `invoke_moving` 7,131,778, `setitem` 6,964,646, `invoke_method_moving` 1,841,885 |
| `runtime/prelude/builtins.py:359 property.__get__` | 935,802 | Check instance, fetch getter and invoke with that instance. | `Ref::~Ref` 68,368, `incref` 12,814, `load_global` 8,536, `invoke_moving` 8,536, `bind` 4,278 | `invoke_moving` 8,536,933, `bind` 886,290, `Ref::~Ref` 735,133 |
| `runtime/prelude/builtins.py:337 property.__init__` | 890,944 | Slice positional args, unpack keywords, set fields and fetch optional getter doc. | `Ref::~Ref` 72,804, `incref` 16,104, `load_global` 13,308, `invoke_moving` 10,512, `std::uncaught_exceptions` 1,864 | `invoke_moving` 6,954,742, `Ref::~Ref` 1,120,198, `load_global` 626,036 |
| `runtime/prelude/_opcode.py:46 _arguments` | 831,138 | Call keyword unpacker for one opcode and take tuple element zero. | `decref` 12,936, `std::uncaught_exceptions` 6,468, `Ref::~Ref` 6,468, `bind` 3,234, `load_global` 3,234 | `invoke_moving` 2,831,834, `bind` 656,502, `decref` 585,354 |
| `re/_parser.py:164 SubPattern.__len__` | 766,731 | Load self.data and dispatch len. | `decref` 5,786, `load_global` 2,893, `invoke_other` 2,893, `detail::possible_root` 26, `detail::new_site` 6 | `invoke_other` 702,999, `load_global` 193,831, `decref` 70,692 |
| `runtime/prelude/builtins.py:240 _new_receiver` | 749,825 | Check first positional argument, call type and issubclass twice for constructor guards. | `Ref::~Ref` 64,525, `incref` 11,125, `load_global` 8,900, `invoke_moving` 6,675, `bind` 2,225 | `invoke_moving` 2,358,680, `load_global` 578,768, `Ref::~Ref` 533,743 |
| `re/_parser.py:452 _parse_sub` | 740,690 | Parse alternatives into a list, compare common prefixes and merge character sets. Recursive parse calls dominate edges. | `decref` 9,704, `Ref::~Ref` 4,150, `load_global` 2,074, `truth` 1,663, `incref` 1,360 | `invoke_method` 1,024,003, `getitem` 901,848, `getattr_site` 765,505 |
| `re/_parser.py:176 SubPattern.append` | 671,284 | Load self.data, resolve append, call it with the opcode pair. | `decref` 7,086, `load_method` 2,362, `invoke_method_moving` 2,362, `detail::new_site` 12, `getattr_site` 6 | `invoke_method_moving` 1,078,055, `load_method` 392,092, `decref` 66,271 |
| `runtime/prelude/builtins.py:251 _slot_receiver` | 604,718 | Index first positional argument and check type against owner for descriptor calls. | `Ref::~Ref` 46,347, `incref` 6,621, `load_global` 4,414, `invoke_moving` 4,414, `bind` 2,207 | `invoke_moving` 1,560,349, `bind` 441,400, `Ref::~Ref` 427,934 |
| `enum.py:343 EnumDict.__setitem__` | 603,846 | Test reserved names, update member state, delegate dict assignment. Repeated helper calls and string tests. | `Ref::~Ref` 46,330, `incref` 9,825, `load_global` 4,219, `invoke_moving` 2,925, `std::uncaught_exceptions` 2,740 | `invoke_moving` 7,685,448, `invoke_method_moving` 1,010,388, `load_method` 767,965 |
| `runtime/prelude/_random.py:58 _init_by_array` | 581,895 | Two loops over state. Integer shifts, xor, products and masks between list indexing and stores. | `binary` 5,344, `incref` 4,373, `Ref::~Ref` 2,569, `load_global` 2,504, `decref` 1,784 | `binary` 1,010,536, `invoke_moving` 961,531, `load_global` 90,705 |
| `runtime/prelude/builtins.py:419 _property_new` | 545,220 | Validate constructor receiver, allocate property instance, call six field setters. | `Ref::~Ref` 37,280, `load_global` 9,320, `invoke_moving` 7,456, `bind` 932, `std::uncaught_exceptions` 932 | `invoke_moving` 4,669,884, `Ref::~Ref` 552,228, `bind` 431,879 |
| `runtime/prelude/_opcode.py:51 _int` | 507,738 | Call index conversion and compare with signed C int bounds. Repeated binding and temporary costs. | `bind` 3,234, `std::uncaught_exceptions` 3,234, `load_global` 3,234, `detail::enter_hidden_frame` 3,234, `invoke_moving` 3,234 | `invoke_moving` 776,160, `bind` 407,484, `FrameGuard<2ul>::~FrameGuard` 155,232 |
| `runtime/prelude/builtins.py:430 _one_callable` | 503,328 | Check keyword truth, call len and return argument zero. | `Ref::~Ref` 35,952, `incref` 5,136, `bind` 2,568, `std::uncaught_exceptions` 2,568, `truth` 2,568 | `invoke_moving` 1,122,853, `bind` 521,304, `Ref::~Ref` 297,978 |
| `runtime/prelude/_weakref.py:116 ReferenceType.__new__` | 499,468 | Subclass and arity guards, index arguments, call weakref reuse or creation routine. | `Ref::~Ref` 35,816, `load_global` 8,712, `incref` 6,776, `invoke_moving` 6,776, `bind` 968 | `invoke_moving` 4,920,592, `load_global` 501,012, `Ref::~Ref` 459,004 |
| `collections/__init__.py:361 namedtuple` | 443,639 | Validate names in loops, intern fields and construct the tuple subclass. Helper and string method dispatch. | `Ref::~Ref` 21,497, `decref` 3,100, `load_global` 2,275, `incref` 2,125, `release_held` 1,548 | `invoke_moving` 7,362,619, `invoke_method_moving` 2,415,072, `intrinsic_call` 620,803 |
| `runtime/prelude/builtins.py:551 classmethod.__get__` | 438,538 | Resolve owner and callable then create a bound method. | `Ref::~Ref` 24,060, `std::uncaught_exceptions` 4,010, `load_global` 4,010, `invoke_moving` 4,010, `bind` 2,005 | `invoke_moving` 1,463,397, `bind` 409,006, `Ref::~Ref` 210,890 |
| `re/_parser.py:113 SubPattern.__init__` | 435,664 | Store state, existing or new list, and width. Three attribute sites and argument binding. | `decref` 5,446, `setattr_site` 4,461, `bind` 985, `build_list` 985, `detail::new_site` 18 | `setattr_site` 761,641, `bind` 213,745, `decref` 195,589 |
| `typing.py:1332 _BaseGenericAlias.__setattr__` | 431,759 | Test name and membership, dispatch a super setter or forward to the origin. | `Ref::~Ref` 27,246, `incref` 2,814, `load_global` 1,876, `invoke_moving` 938, `intrinsic_call` 938 | `invoke_method_moving` 1,369,680, `load_method` 1,182,511, `invoke_moving` 1,146,937 |
| `enum.py:78 _is_private` | 397,925 | Build private-name prefix, call string tests and compare suffix. | `Ref::~Ref` 15,625, `decref` 2,415, `intrinsic_call` 1,610, `load_global` 1,610, `invoke_moving` 1,610 | `invoke_method_moving` 1,121,137, `invoke_moving` 520,030, `intrinsic_call` 479,686 |
| `<frozen importlib._bootstrap>:1205 _find_and_load_unlocked` | 397,473 | Partition module name, probe sys.modules, find a spec and invoke loaders recursively. Bella source in runtime/prelude/bootstrap.py at 948. | `Ref::~Ref` 33,671, `incref` 6,265, `load_global` 2,271, `truth_here` 1,638, `load_method` 1,490 | `invoke_moving` 2,533,767,647, `invoke_method_moving` 2,657,683, `raise_type` 1,563,128 |

### Emitted function self Ir per target

Generated by `.venv/bin/python val/w46/report.py`.

| Emitted name | slugs | check | sales | toml | tokens | markdown |
|---|---|---|---|---|---|---|
| `mod_re_0_1parser::f_Tokenizer_next` | 26,670 | 1,128,387 | 728,923 | 355,119 | 62,232 | 2,611,239 |
| `mod_re_0_1parser::f_parse` | 35,583 | 789,772 | 303,728 | 325,548 | 68,405 | 2,125,674 |
| `mod_re_0_1parser::f_SubPattern_getitem` | 24,996 | 623,730 | 175,290 | 245,570 | 44,034 | 1,871,192 |
| `mod_re_0_1compiler::f_compile` | 25,607 | 504,713 | 159,986 | 240,518 | 44,457 | 1,550,042 |
| `prelude_builtins::f_wraps` | 284,398 | 332,579 | 313,297 | 401,647 | 337,423 | 408,142 |
| `mod_re_0_1parser::f_SubPattern_getwidth` | 22,065 | 423,191 | 110,773 | 184,768 | 34,663 | 1,274,364 |
| `mod_re_0_1parser::f_Tokenizer_get` | 10,090 | 542,176 | 326,534 | 113,676 | 23,336 | 786,106 |
| `prelude_build_class::f_build_class` | 142,318 | 235,208 | 149,715 | 302,695 | 188,019 | 265,250 |
| `mod_re_0_1parser::f_Tokenizer_match` | 13,662 | 176,493 | 82,903 | 130,343 | 28,135 | 843,467 |
| `mod_re_0_1compiler::f_optimize_charset` | 11,882 | 145,216 | 55,622 | 128,845 | 52,643 | 616,164 |
| `prelude_builtins::f_property_get` | 34,821 | 129,429 | 61,329 | 486,405 | 57,378 | 166,440 |
| `prelude_builtins::f_property_init` | 79,486 | 81,220 | 121,092 | 193,084 | 197,536 | 218,526 |
| `prelude_opcode::f_arguments` | 0 | 277,046 | 0 | 277,046 | 0 | 277,046 |
| `mod_re_0_1parser::f_SubPattern_len` | 8,981 | 136,976 | 51,116 | 66,751 | 15,341 | 487,566 |
| `prelude_builtins::f_new_receiver` | 87,620 | 98,404 | 108,177 | 152,324 | 140,866 | 162,434 |
| `mod_re_0_1parser::f_parse_sub` | 12,031 | 152,384 | 44,078 | 72,812 | 17,785 | 441,600 |
| `mod_re_0_1parser::f_SubPattern_append` | 4,821 | 187,738 | 25,846 | 54,799 | 7,360 | 390,720 |
| `prelude_builtins::f_slot_receiver` | 70,418 | 79,186 | 87,132 | 123,026 | 113,710 | 131,246 |
| `mod_enum::f_EnumDict_setitem` | 67,933 | 121,655 | 67,933 | 156,737 | 67,933 | 121,655 |
| `prelude_random::f_init_by_array` | 0 | 0 | 581,895 | 0 | 0 | 0 |
| `prelude_builtins::f_property_new` | 48,555 | 49,725 | 73,710 | 118,170 | 121,680 | 133,380 |
| `prelude_opcode::f_int` | 0 | 169,246 | 0 | 169,246 | 0 | 169,246 |
| `prelude_builtins::f_one_callable` | 68,796 | 80,556 | 75,852 | 97,412 | 81,732 | 98,980 |
| `prelude_weakref::f_ReferenceType_new` | 75,336 | 76,368 | 91,828 | 105,264 | 75,336 | 75,336 |
| `mod_collections::f_namedtuple` | 17,896 | 127,508 | 25,331 | 117,129 | 9,385 | 146,390 |
| `prelude_builtins::f_classmethod_get` | 44,981 | 71,803 | 56,117 | 72,370 | 61,768 | 131,499 |
| `mod_re_0_1parser::f_SubPattern_init` | 5,823 | 81,764 | 28,015 | 38,722 | 8,738 | 272,602 |
| `mod_typing::f_BaseGenericAlias_setattr` | 0 | 0 | 0 | 130,613 | 146,198 | 154,948 |
| `mod_enum::f_is_private` | 52,277 | 74,380 | 52,277 | 92,334 | 52,277 | 74,380 |
| `prelude_bootstrap::f_find_and_load_unlocked` | 47,630 | 48,347 | 58,579 | 74,219 | 73,425 | 95,273 |

### Throw census

Generated by `.venv/bin/python val/w46/report.py`.

| Target | Fresh | Old protocol | Remaining | Rethrows | Unwind Ir | Total % |
|---|---|---|---|---|---|---|
| cli_easy_slugs | 81 | 10 | 71 | 32 | 4,910,175 | 4.22% |
| cli_tricky_check | 610 | 212 | 398 | 125 | 33,818,610 | 13.03% |
| data_easy_sales | 138 | 83 | 55 | 33 | 8,791,312 | 5.85% |
| data_tricky_toml | 250 | 118 | 132 | 75 | 14,154,219 | 6.15% |
| service_easy_tokens | 106 | 21 | 85 | 53 | 6,805,073 | 4.46% |
| service_tricky_markdown | 1091 | 835 | 256 | 87 | 62,993,849 | 17.05% |

### Old protocol consumers

Generated by `.venv/bin/python val/w46/report.py`.

| Target | Consumer | Throws | Ir |
|---|---|---|---|
| cli_easy_slugs | for in re._compiler._compile | 10 | 654,795 |
| cli_tricky_check | for in re._compiler._compile | 204 | 12,738,506 |
| cli_tricky_check | slice assignment via list_extend | 8 | 506,839 |
| data_easy_sales | for in re._compiler._compile | 82 | 5,068,482 |
| data_easy_sales | slice assignment via list_extend | 1 | 85,220 |
| data_tricky_toml | for in re._compiler._compile | 116 | 7,243,709 |
| data_tricky_toml | slice assignment via list_extend | 2 | 126,013 |
| service_easy_tokens | for in re._compiler._compile | 20 | 1,248,521 |
| service_easy_tokens | slice assignment via list_extend | 1 | 85,548 |
| service_tricky_markdown | for in re._compiler._compile | 802 | 49,724,976 |
| service_tricky_markdown | slice assignment via list_extend | 33 | 2,087,497 |

### Fresh throws / unwind Ir

Generated by `.venv/bin/python val/w46/report.py`.

| Class | slugs | check | sales | toml | tokens | markdown | Throws | Ir | CPython object |
|---|---|---|---|---|---|---|---|---|---|
| Sequence end • SubPattern list | 10 / 654,795 | 212 / 13,245,345 | 83 / 5,153,702 | 118 / 7,369,722 | 21 / 1,334,069 | 835 / 51,812,473 | 1279 | 79,570,106 | Yes. IndexError at re/_parser.py:171. Cleared by the sequence iterator. |
| Regex • Tokenizer str end | 10 / 288,308 | 40 / 1,129,890 | 5 / 148,677 | 10 / 289,074 | 9 / 260,978 | 50 / 1,413,720 | 124 | 3,530,647 | Yes. IndexError at re/_parser.py:243, caught locally. |
| Import • optional attribute | 11 / 661,566 | 12 / 699,989 | 12 / 692,602 | 40 / 1,594,969 | 11 / 660,920 | 28 / 1,234,190 | 114 | 5,544,236 | Direct missing loads raise AttributeError. Optional lookup can bypass creation, a Python __getattr__ can still raise. |
| Regex • FIFO dict miss | 8 / 236,611 | 38 / 1,105,697 | 3 / 87,822 | 8 / 232,297 | 7 / 205,470 | 48 / 1,402,203 | 112 | 3,270,100 | Yes. KeyError at re/__init__.py:337, caught locally. |
| Enum • missing value key | 4 / 191,942 | 30 / 1,318,793 | 4 / 191,210 | 39 / 1,714,646 | 4 / 191,786 | 30 / 1,319,467 | 111 | 4,927,844 | Yes. KeyError at enum.py:288 during alias detection. |
| Caught attribute read | 6 / 415,702 | 66 / 3,630,925 | 6 / 336,021 | 4 / 250,571 | 4 / 249,866 | 18 / 944,701 | 104 | 5,827,786 | Yes for ordinary missing loads. Directly caught AttributeError. |
| Import • module unavailable | 13 / 1,506,172 | 0 / 0 | 10 / 1,204,168 | 10 / 1,200,264 | 14 / 1,611,383 | 10 / 1,198,777 | 57 | 6,720,764 | Yes for the failed Python import, ModuleNotFoundError. Available modules differ. |
| End • finditer callable → for | 0 / 0 | 50 / 2,966,095 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 50 | 2,966,095 | No. Normal C iterator exhaustion. |
| End • product → for | 0 / 0 | 33 / 1,989,358 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 33 | 1,989,358 | No. Normal C iterator exhaustion. |
| End • OrderedDict → comprehension | 0 / 0 | 30 / 1,779,952 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 30 | 1,779,952 | No. Normal C iterator exhaustion. |
| I/O probe | 4 / 216,852 | 25 / 1,857,897 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 29 | 2,074,749 | Yes on a failed OS operation, OSError or subclass. |
| Other caught dict subscript | 4 / 124,351 | 7 / 204,576 | 2 / 60,786 | 2 / 67,594 | 2 / 59,180 | 10 / 308,665 | 27 | 825,152 | Yes. KeyError on missing subscript, including before os remaps it. |
| Internal attribute miss | 2 / 80,675 | 0 / 0 | 4 / 143,485 | 2 / 80,881 | 2 / 80,655 | 16 / 509,062 | 26 | 894,758 | No additional object. C++ sentinel translated by the outer lookup. |
| Typing hook • hasattr | 0 / 0 | 0 / 0 | 0 / 0 | 5 / 364,758 | 11 / 760,830 | 9 / 627,579 | 25 | 1,753,167 | Yes. typing._BaseGenericAlias.__getattr__ explicitly raises AttributeError. |
| Typing hook • getattr default | 0 / 0 | 0 / 0 | 0 / 0 | 5 / 330,125 | 11 / 725,534 | 9 / 592,960 | 25 | 1,648,619 | Yes. Same explicit raise, then suppressed. |
| End • permutations → for | 0 / 0 | 24 / 1,445,671 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 24 | 1,445,671 | No. Normal C iterator exhaustion. |
| Environment key translation | 4 / 224,222 | 7 / 376,617 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 11 | 600,839 | Yes. os._Environ remaps the KeyError to the original key. |
| End • pairwise input → next, no default | 0 / 0 | 10 / 373,908 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 10 | 373,908 | No. C pairwise asks the iterator slot directly. |
| End • pairwise → for | 0 / 0 | 10 / 773,781 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 10 | 773,781 | No. Normal C iterator exhaustion. |
| Translation fallback | 3 / 112,985 | 6 / 215,509 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 9 | 328,494 | Yes. gettext.translation raises FileNotFoundError. |
| Token validation | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 8 / 446,608 | 0 / 0 | 8 | 446,608 | Yes. BadSignature, BadTimeSignature and SignatureExpired. Reraising reuses the exception. |
| Missing tuple index | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 8 / 343,350 | 8 | 343,350 | Yes. dataclasses searches co_freevars for __class__ and catches ValueError. |
| Import • from name | 1 / 67,958 | 1 / 68,583 | 1 / 68,422 | 1 / 68,612 | 1 / 67,851 | 1 / 67,912 | 6 | 409,338 | Yes on missing from-import, ImportError. |
| Driver exit | 1 / 128,036 | 1 / 123,834 | 1 / 139,760 | 1 / 122,391 | 1 / 149,943 | 1 / 125,658 | 6 | 789,622 | Yes. sys.exit raises SystemExit. |
| End • tuples → chain next, no default | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 6 / 237,898 | 6 | 237,898 | No. Source or active tuples in dataclasses._create_slots. |
| Missing list index | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 4 / 176,830 | 4 | 176,830 | Yes. mistune searches rules for an insertion point and catches ValueError. |
| End • reversed → list | 0 / 0 | 1 / 95,799 | 0 / 0 | 1 / 95,726 | 0 / 0 | 1 / 83,204 | 3 | 274,729 | No. Normal C iterator exhaustion. |
| Generator close | 0 / 0 | 3 / 107,607 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 3 | 107,607 | GeneratorExit, one logical close with several C++ transfers. |
| End • TOML generator → next, no default | 0 / 0 | 0 / 0 | 0 / 0 | 3 / 287,034 | 0 / 0 | 0 / 0 | 3 | 287,034 | Yes. _ArrayItemGroup.__bool__ catches StopIteration. |
| End • generator → chain next, no default | 0 / 0 | 2 / 192,236 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 2 | 192,236 | No for a normal generator return without a value in the C chain. |
| End • groupby input → next, no default | 0 / 0 | 0 / 0 | 2 / 87,131 | 0 / 0 | 0 / 0 | 0 / 0 | 2 | 87,131 | No. Normal C iterator exhaustion. |
| End • map → chain next, no default | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 2 / 95,765 | 2 | 95,765 | No. dataclasses collects inherited slots using set(chain.from_iterable(map(...))). |
| End • chain → set | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 2 / 128,896 | 2 | 128,896 | No. Internal C iterator step. |
| End • chain → filterfalse → for | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 2 / 273,366 | 2 | 273,366 | No. C filterfalse consumes the C chain internally. |
| End • source tuple → chain next, no default | 0 / 0 | 1 / 49,836 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 1 | 49,836 | No. Internal C iterator step. |
| End • chain → str.join | 0 / 0 | 1 / 66,712 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 1 | 66,712 | No. Normal C iterator exhaustion. |
| End • text → csv next, no default | 0 / 0 | 0 / 0 | 1 / 50,848 | 0 / 0 | 0 / 0 | 0 / 0 | 1 | 50,848 | No. Internal C iterator step. |
| End • csv → DictReader next → list | 0 / 0 | 0 / 0 | 1 / 147,967 | 0 / 0 | 0 / 0 | 0 / 0 | 1 | 147,967 | Yes. DictReader calls Python next without a default. |
| End • grouper → for | 0 / 0 | 0 / 0 | 1 / 95,463 | 0 / 0 | 0 / 0 | 0 / 0 | 1 | 95,463 | No. Normal C iterator exhaustion. |
| End • groupby → for | 0 / 0 | 0 / 0 | 1 / 71,758 | 0 / 0 | 0 / 0 | 0 / 0 | 1 | 71,758 | No. Normal C iterator exhaustion. |
| Numeric conversion | 0 / 0 | 0 / 0 | 1 / 111,490 | 0 / 0 | 0 / 0 | 0 / 0 | 1 | 111,490 | Yes. statistics._convert catches TypeError from Decimal. |
| End • TOML array → Sequence.__iter__ → list | 0 / 0 | 0 / 0 | 0 / 0 | 1 / 85,555 | 0 / 0 | 0 / 0 | 1 | 85,555 | Yes. Array.__getitem__ raises IndexError. This is a Python iterator loop, outside the old-protocol change. |
| Invalid plugin | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 1 / 97,173 | 1 | 97,173 | Yes. Missing separator causes unpack to raise ValueError, handled by render. |

### Self inside unwind intervals

Generated by `.venv/bin/python val/w46/report.py`.

| Class | _Unwind_* | Personality | begin_catch | Named destructors | Address only | Rest |
|---|---|---|---|---|---|---|
| Sequence end • SubPattern list | 11,339,751 | 2,253,305 | 34,533 | 147,085 | 60,636,445 | 5,158,987 |
| Regex • Tokenizer str end | 537,295 | 124,718 | 3,348 | 4,340 | 2,690,714 | 170,232 |
| Import • optional attribute | 706,185 | 294,264 | 4,212 | 10,752 | 4,148,334 | 380,489 |
| Regex • FIFO dict miss | 486,042 | 152,318 | 3,024 | 5,712 | 2,472,738 | 150,266 |
| Enum • missing value key | 744,218 | 147,632 | 5,994 | 5,328 | 3,781,162 | 243,510 |
| Caught attribute read | 874,022 | 212,813 | 5,238 | 3,878 | 4,449,846 | 281,989 |
| Import • module unavailable | 807,627 | 390,524 | 3,078 | 18,242 | 5,081,761 | 419,532 |
| End • finditer callable → for | 442,320 | 81,152 | 1,350 | 5,650 | 2,310,073 | 125,550 |
| End • product → for | 288,391 | 56,793 | 891 | 5,115 | 1,553,193 | 84,975 |
| End • OrderedDict → comprehension | 264,970 | 48,852 | 810 | 4,710 | 1,378,050 | 82,560 |
| I/O probe | 280,189 | 90,489 | 1,269 | 14,947 | 1,548,765 | 139,090 |
| Other caught dict subscript | 117,571 | 40,805 | 729 | 993 | 629,067 | 35,987 |
| Internal attribute miss | 114,936 | 38,742 | 1,404 | 104 | 699,308 | 40,264 |
| Typing hook • hasattr | 239,253 | 71,521 | 1,350 | 2,275 | 1,328,204 | 110,564 |
| Typing hook • getattr default | 238,428 | 44,050 | 1,350 | 2,275 | 1,253,975 | 108,541 |
| End • permutations → for | 212,134 | 40,554 | 648 | 3,552 | 1,120,527 | 68,256 |
| Environment key translation | 80,014 | 28,048 | 297 | 1,672 | 451,068 | 39,740 |
| End • pairwise input → next, no default | 53,493 | 12,877 | 270 | 570 | 291,108 | 15,590 |
| End • pairwise → for | 111,262 | 25,000 | 270 | 1,420 | 606,314 | 29,515 |
| Translation fallback | 44,344 | 14,615 | 243 | 1,665 | 237,021 | 30,606 |
| Token validation | 39,357 | 45,149 | 216 | 1,240 | 335,268 | 25,378 |
| Missing tuple index | 49,457 | 12,903 | 216 | 576 | 265,962 | 14,236 |
| Import • from name | 26,955 | 51,576 | 162 | 384 | 321,576 | 8,685 |
| Driver exit | 40,972 | 121,877 | 162 | 770 | 605,705 | 20,136 |
| End • tuples → chain next, no default | 33,137 | 10,795 | 162 | 342 | 184,095 | 9,367 |
| Missing list index | 24,899 | 7,121 | 108 | 272 | 137,254 | 7,176 |
| End • reversed → list | 32,405 | 22,355 | 81 | 402 | 210,229 | 9,257 |
| Generator close | 13,676 | 9,205 | 135 | 55 | 79,839 | 4,697 |
| End • TOML generator → next, no default | 41,399 | 12,677 | 162 | 756 | 219,246 | 12,794 |
| End • generator → chain next, no default | 27,201 | 9,410 | 108 | 146 | 147,725 | 7,646 |
| End • groupby input → next, no default | 11,137 | 5,623 | 54 | 114 | 67,077 | 3,126 |
| End • map → chain next, no default | 11,223 | 8,242 | 54 | 114 | 72,740 | 3,392 |
| End • chain → set | 17,697 | 6,337 | 54 | 226 | 99,531 | 5,051 |
| End • chain → filterfalse → for | 38,155 | 9,803 | 108 | 514 | 213,835 | 10,951 |
| End • source tuple → chain next, no default | 5,449 | 4,402 | 27 | 57 | 38,333 | 1,568 |
| End • chain → str.join | 8,942 | 3,481 | 27 | 113 | 51,630 | 2,519 |
| End • text → csv next, no default | 4,539 | 6,349 | 27 | 57 | 38,385 | 1,491 |
| End • csv → DictReader next → list | 18,495 | 10,174 | 54 | 217 | 112,338 | 6,689 |
| End • grouper → for | 12,634 | 5,590 | 54 | 127 | 73,376 | 3,682 |
| End • groupby → for | 8,965 | 4,441 | 27 | 111 | 55,717 | 2,497 |
| Numeric conversion | 11,761 | 10,862 | 27 | 353 | 84,963 | 3,524 |
| End • TOML array → Sequence.__iter__ → list | 10,774 | 4,702 | 27 | 122 | 65,547 | 4,383 |
| Invalid plugin | 6,410 | 12,580 | 27 | 256 | 72,217 | 5,683 |

### Sites pooled across targets

Generated by `.venv/bin/python val/w46/report.py`.

| Class | Caller ← parent ← grandparent | Nearest Python ← next | Last catch | Throws | Ir |
|---|---|---|---|---|---|
| Sequence end • SubPattern list | raise_index_error ← list_subscript ← getitem | mod_re_0_1parser::f_SubPattern_getitem ← mod_re_0_1compiler::f_compile | iterator_next | 1234 | 76,678,989 |
| Enum • missing value key | raise ← dict_subscript ← getitem | mod_enum::f_proto_member_set_name ← mod_enum::f_EnumType_new | mod_enum::f_proto_member_set_name | 111 | 4,927,844 |
| Regex • FIFO dict miss | raise ← dict_subscript ← getitem | mod_re::f_compile_2 ← mod_re::f_compile | mod_re::f_compile_2 | 109 | 3,181,846 |
| Regex • Tokenizer str end | raise_index_error ← str_subscript ← getitem | mod_re_0_1parser::f_Tokenizer_next ← mod_re_0_1parser::f_Tokenizer_get | mod_re_0_1parser::f_Tokenizer_next | 71 | 1,992,104 |
| Caught attribute read | raise_attribute_error ← raise_attribute_error ← generic_getattr | mod_inspect::f_signature_from_callable ← mod_inspect::f_Signature_from_callable | mod_inspect::f_signature_from_callable | 60 | 3,191,541 |
| Sequence end • SubPattern list | raise_index_error ← list_subscript ← getitem | mod_re_0_1parser::f_SubPattern_getitem ← mod_re_0_1parser::f_SubPattern_setitem | iterator_next | 45 | 2,891,117 |
| Regex • Tokenizer str end | raise_index_error ← str_subscript ← getitem | mod_re_0_1parser::f_Tokenizer_next ← mod_re_0_1parser::f_Tokenizer_match | mod_re_0_1parser::f_Tokenizer_next | 41 | 1,150,797 |
| Import • module unavailable | raise_type ← prelude_bootstrap::f_find_and_load_unlocked ← invoke_kw_moving | prelude_bootstrap::f_find_and_load_unlocked ← prelude_bootstrap::f_find_and_load | mod_ntpath::module_body | 40 | 4,989,062 |
| Import • optional attribute | raise_attribute_error ← raise_attribute_error ← module_getattr | prelude_bootstrap::f_spec_from_module ← prelude_bootstrap::f_setup | prelude_bootstrap::f_spec_from_module | 36 | 2,634,937 |
| End • product → for | raise_type ← prelude_itertools::f_product_next ← invoke | prelude_itertools::f_product_next ← mod_tokenize::f_all_string_prefixes | for_next | 33 | 1,989,358 |
| End • OrderedDict → comprehension | raise_type ← prelude_collections::f_odict_iterator_next ← invoke | prelude_collections::f_odict_iterator_next ← mod_pycodestyle::f_get_parameters | for_next | 30 | 1,779,952 |
| Typing hook • hasattr | raise_type ← mod_typing::f_BaseGenericAlias_getattr ← invoke | mod_typing::f_BaseGenericAlias_getattr ← mod_typing::f_collect_type_parameters | optional_getattr | 25 | 1,753,167 |
| Typing hook • getattr default | raise_type ← mod_typing::f_BaseGenericAlias_getattr ← invoke | mod_typing::f_BaseGenericAlias_getattr ← mod_typing::f_is_unpacked_typevartuple | optional_getattr | 25 | 1,648,619 |
| End • permutations → for | raise_type ← prelude_itertools::f_permutations_next ← invoke | prelude_itertools::f_permutations_next ← mod_tokenize::f_all_string_prefixes | for_next | 24 | 1,445,671 |
| I/O probe | raise ← raise_errno ← fio_init_slot | prelude_io::f_open ← mod_configparser::f_RawConfigParser_read | mod_configparser::f_RawConfigParser_read | 18 | 1,512,821 |
| Internal attribute miss | Ref execute<Instance> ← bool with_attribute_storage<instance_member ← object_getattribute | mod_mistune_0core::f_BaseRenderer_get_method ← mod_mistune_0renderers_0html::f_HTMLRenderer_render_token | bool with_attribute_storage<instance_member | 14 | 428,287 |
| Caught attribute read | raise_attribute_error ← raise_attribute_error ← bool with_attribute_storage<instance_member | mod_mistune_0core::f_BaseRenderer_get_method ← mod_mistune_0renderers_0html::f_HTMLRenderer_render_token | mod_mistune_0core::f_BaseRenderer_get_method | 14 | 695,017 |
| Import • optional attribute | raise_type ← mod__1collections_1abc::f_getattr ← invoke | mod__1collections_1abc::f_getattr ← mod_os::module_body | module_getattr | 12 | 372,999 |
| Regex • Tokenizer str end | raise_index_error ← str_subscript ← getitem | mod_re_0_1parser::f_Tokenizer_next ← mod_re_0_1parser::f_Tokenizer_init | mod_re_0_1parser::f_Tokenizer_next | 12 | 387,746 |
| Import • module unavailable | raise_type ← prelude_bootstrap::f_find_and_load_unlocked ← invoke_kw_moving | prelude_bootstrap::f_find_and_load_unlocked ← prelude_bootstrap::f_find_and_load | mod_pathlib_0_1os::module_body | 10 | 1,012,441 |
| Other caught dict subscript | raise ← dict_subscript ← getitem | mod_os::f_Environ_getitem ← mod__1collections_1abc::f_Mapping_get | mod_os::f_Environ_getitem | 10 | 300,228 |
| Environment key translation | raise_type ← mod_os::f_Environ_getitem ← invoke | mod_os::f_Environ_getitem ← mod__1collections_1abc::f_Mapping_get | mod__1collections_1abc::f_Mapping_get | 10 | 547,091 |
| End • finditer callable → for | raise_type ← prelude_iterating::f_callable_iterator_next ← invoke | prelude_iterating::f_callable_iterator_next ← mod_pycodestyle::f_comparison_to_singleton_resume | for_next | 10 | 598,255 |
| End • finditer callable → for | raise_type ← prelude_iterating::f_callable_iterator_next ← invoke | prelude_iterating::f_callable_iterator_next ← mod_pycodestyle::f_extraneous_whitespace_resume | for_next | 10 | 591,960 |
| End • pairwise input → next, no default | raise ← b_next ← call_builtin | prelude_itertools::f_pairwise_next ← mod_pycodestyle::f_missing_whitespace_after_keyword_resume | prelude_itertools::f_pairwise_next | 10 | 373,908 |
| End • pairwise → for | reraise_as_is ← i_raise_as_is ← call_builtin | prelude_itertools::f_pairwise_next ← mod_pycodestyle::f_missing_whitespace_after_keyword_resume | for_next | 10 | 773,781 |
| End • finditer callable → for | raise_type ← prelude_iterating::f_callable_iterator_next ← invoke | prelude_iterating::f_callable_iterator_next ← mod_pycodestyle::f_whitespace_around_comma_resume | for_next | 10 | 591,960 |
| End • finditer callable → for | raise_type ← prelude_iterating::f_callable_iterator_next ← invoke | prelude_iterating::f_callable_iterator_next ← mod_pycodestyle::f_whitespace_around_keywords_resume | for_next | 10 | 591,960 |
| End • finditer callable → for | raise_type ← prelude_iterating::f_callable_iterator_next ← invoke | prelude_iterating::f_callable_iterator_next ← mod_pycodestyle::f_whitespace_around_operator_resume | for_next | 10 | 591,960 |
| Other caught dict subscript | raise ← dict_subscript ← getitem | mod_dataclasses::f_FuncBuilder_add_fns_to_class ← mod_dataclasses::f_process_class | mod_dataclasses::f_FuncBuilder_add_fns_to_class | 10 | 316,991 |
| I/O probe | raise_type ← prelude_posix::f_fail ← invoke_moving | prelude_posix::f_fail ← prelude_posix::f_stat | mod_genericpath::f_exists | 9 | 455,449 |
| Translation fallback | raise_type ← mod_gettext::f_translation ← invoke_moving | mod_gettext::f_translation ← mod_gettext::f_dgettext | mod_gettext::f_dgettext | 9 | 328,494 |
| Missing tuple index | raise_new ← tuple_index_m ← call_builtin | mod_dataclasses::f_update_func_cell_for_class ← mod_dataclasses::f_add_slots | mod_dataclasses::f_update_func_cell_for_class | 8 | 343,350 |
| Import • optional attribute | raise_new ← type_getattribute ← type_getattr | prelude_bootstrap::f_FrozenImporter_resolve_filename ← prelude_bootstrap::f_bella_import_external | prelude_bootstrap::f_FrozenImporter_resolve_filename | 6 | 545,773 |
| Caught attribute read | raise_attribute_error ← raise_attribute_error ← module_getattr | mod_encodings::f_search_function ← prelude_codecs::f_lookup | mod_encodings::f_search_function | 6 | 448,084 |
| Caught attribute read | raise_attribute_error ← raise_attribute_error ← module_getattr | mod_os::f_get_exports_list ← mod_os::module_body | mod_os::f_get_exports_list | 6 | 390,184 |
| Import • optional attribute | raise_type ← mod__1collections_1abc::f_getattr ← invoke | mod__1collections_1abc::f_getattr ← mod_io::module_body | module_getattr | 6 | 224,656 |
| Import • from name | raise ← import_from ← runtime_call | mod_io::module_body ← prelude_bootstrap::f_FrozenImporter_exec_module | mod_io::module_body | 6 | 409,338 |
| Internal attribute miss | Ref execute<Instance> ← getattr_impl ← getattr_site | mod_pathlib::f_PurePath_drive ← prelude_builtins::f_property_get | getattr_impl | 6 | 189,603 |
| Caught attribute read | raise_attribute_error ← raise_attribute_error ← getattr_impl | mod_pathlib::f_PurePath_drive ← prelude_builtins::f_property_get | mod_pathlib::f_PurePath_drive | 6 | 270,992 |
| Driver exit | raise ← sys_exit ← call_builtin | m_main::module_body | run_program | 6 | 789,622 |
| Other caught dict subscript | raise ← dict_subscript ← getitem | mod_enum::f_Enum_new ← mod_enum::f_EnumType_call | mod_enum::f_Enum_new | 6 | 179,234 |
| End • tuples → chain next, no default | raise ← b_next ← call_builtin | prelude_itertools::f_chain_next ← prelude_itertools::f_filterfalse_next | prelude_itertools::f_chain_next | 6 | 237,898 |
| Import • optional attribute | raise_type ← mod__1collections_1abc::f_getattr ← invoke | mod__1collections_1abc::f_getattr ← mod_pathlib::module_body | module_getattr | 5 | 151,098 |
| Internal attribute miss | Ref execute<Instance> ← getattr_impl ← getattr_site | mod_pathlib::f_PurePath_str ← prelude_io::f_fspath | getattr_impl | 5 | 245,360 |
| Caught attribute read | raise_attribute_error ← raise_attribute_error ← getattr_impl | mod_pathlib::f_PurePath_str ← prelude_io::f_fspath | mod_pathlib::f_PurePath_str | 5 | 323,809 |
| Caught attribute read | raise_attribute_error ← raise_attribute_error ← generic_getattr | mod_functools::f_update_wrapper ← prelude_functools::f_partial_call | mod_functools::f_update_wrapper | 4 | 321,044 |
| Import • optional attribute | raise_type ← mod_typing::f_getattr ← invoke | mod_typing::f_getattr ← mod_tomlkit_0api::module_body | module_getattr | 4 | 140,148 |
| Import • optional attribute | raise_type ← mod__1collections_1abc::f_getattr ← invoke | mod__1collections_1abc::f_getattr ← mod_tomlkit_0items::module_body | module_getattr | 4 | 120,591 |
| Import • optional attribute | raise_type ← mod_typing::f_getattr ← invoke | mod_typing::f_getattr ← mod_tomlkit_0items::module_body | module_getattr | 4 | 132,220 |
| Missing list index | raise_new ← list_index_m ← call_builtin | mod_mistune_0core::f_Parser_insert_rule ← mod_mistune_0core::f_Parser_register | mod_mistune_0core::f_Parser_insert_rule | 4 | 176,830 |
| Import • module unavailable | raise_type ← prelude_bootstrap::f_find_and_load_unlocked ← invoke_kw_moving | prelude_bootstrap::f_find_and_load_unlocked ← prelude_bootstrap::f_find_and_load | mod_shutil::module_body | 3 | 308,778 |
| Regex • FIFO dict miss | raise ← dict_subscript ← getitem | mod_re::f_compile_2 ← mod_re::f_prefixmatch | mod_re::f_compile_2 | 3 | 88,254 |
| End • reversed → list | raise_type ← prelude_iterating::f_reversed_next ← invoke | prelude_iterating::f_reversed_next ← mod_collections::f_namedtuple | for_next | 3 | 274,729 |
| Import • optional attribute | raise_type ← mod_typing::f_getattr ← invoke | mod_typing::f_getattr ← mod_tomlkit_0_1types::module_body | module_getattr | 3 | 99,162 |
| End • TOML generator → next, no default | raise ← set_stop_iteration ← next_slot | mod_tomlkit_0items::f_ArrayItemGroup_bool ← mod_tomlkit_0items::f_Array_group_values_locals_comp919 | mod_tomlkit_0items::f_ArrayItemGroup_bool | 3 | 287,034 |
| Import • module unavailable | raise_type ← prelude_bootstrap::f_find_and_load_unlocked ← invoke_kw_moving | prelude_bootstrap::f_find_and_load_unlocked ← prelude_bootstrap::f_find_and_load | mod_hashlib::module_body | 3 | 313,250 |
| Token validation | raise_type ← mod_itsdangerous_0timed::f_TimestampSigner_unsign_3 ← mod_itsdangerous_0timed::f_TimedSerializer_loads | mod_itsdangerous_0timed::f_TimestampSigner_unsign_3 ← mod_itsdangerous_0timed::f_TimedSerializer_loads | mod_itsdangerous_0timed::f_TimedSerializer_loads | 3 | 150,747 |
| Caught attribute read | raise_attribute_error ← raise_attribute_error ← generic_getattr | mod_functools::f_update_wrapper ← mod_functools::f_lru_cache_locals_decorating_function | mod_functools::f_update_wrapper | 2 | 144,036 |
| End • generator → chain next, no default | raise ← set_stop_iteration ← next_slot | prelude_itertools::f_chain_next ← mod_configparser::f_CommentSpec_init | prelude_itertools::f_chain_next | 2 | 192,236 |
| Import • optional attribute | raise_type ← mod__1collections_1abc::f_getattr ← invoke | mod__1collections_1abc::f_getattr ← mod_tomlkit_0api::module_body | module_getattr | 2 | 60,281 |
| Import • optional attribute | raise_type ← mod__1collections_1abc::f_getattr ← invoke | mod__1collections_1abc::f_getattr ← mod_tomlkit_0_1utils::module_body | module_getattr | 2 | 60,281 |
| Import • optional attribute | raise_type ← mod_typing::f_getattr ← invoke | mod_typing::f_getattr ← mod_tomlkit_0container::module_body | module_getattr | 2 | 66,203 |
| Import • optional attribute | raise_type ← mod__1collections_1abc::f_getattr ← invoke | mod__1collections_1abc::f_getattr ← mod_tomlkit_0_1types::module_body | module_getattr | 2 | 60,276 |
| Import • optional attribute | raise_type ← mod_typing::f_getattr ← invoke | mod_typing::f_getattr ← mod_tomlkit_0parser::module_body | module_getattr | 2 | 66,348 |
| Token validation | raise_type ← mod_itsdangerous_0signer::f_Signer_unsign ← invoke | mod_itsdangerous_0signer::f_Signer_unsign ← mod_itsdangerous_0timed::f_TimestampSigner_unsign_3 | mod_itsdangerous_0timed::f_TimestampSigner_unsign_3 | 2 | 130,175 |
| Token validation | raise_type ← mod_itsdangerous_0timed::f_TimedSerializer_loads ← invoke_kw_method_moving | mod_itsdangerous_0timed::f_TimedSerializer_loads ← m_main::f_handle | m_main::f_handle | 2 | 109,412 |
| End • map → chain next, no default | raise ← b_next ← call_builtin | prelude_itertools::f_chain_next ← mod_dataclasses::f_add_slots | prelude_itertools::f_chain_next | 2 | 95,765 |
| End • chain → set | raise_type ← prelude_itertools::f_chain_next ← invoke | prelude_itertools::f_chain_next ← mod_dataclasses::f_add_slots | for_next | 2 | 128,896 |
| End • chain → filterfalse → for | raise_type ← prelude_itertools::f_chain_next ← invoke | prelude_itertools::f_chain_next ← prelude_itertools::f_filterfalse_next | for_next | 2 | 273,366 |
| Other caught dict subscript | raise ← dict_subscript ← getitem | mod_os::f_Environ_getitem ← mod_shutil::f_get_terminal_size | mod_os::f_Environ_getitem | 1 | 28,699 |
| Environment key translation | raise_type ← mod_os::f_Environ_getitem ← invoke | mod_os::f_Environ_getitem ← mod_shutil::f_get_terminal_size | mod_shutil::f_get_terminal_size | 1 | 53,748 |
| I/O probe | raise_type ← prelude_posix::f_fail ← invoke_moving | prelude_posix::f_fail ← prelude_posix::f_get_terminal_size | mod_shutil::f_get_terminal_size | 1 | 58,297 |
| Import • optional attribute | raise_type ← mod__1collections_1abc::f_getattr ← invoke | mod__1collections_1abc::f_getattr ← mod_configparser::module_body | module_getattr | 1 | 41,125 |
| Import • optional attribute | raise_type ← mod_optparse::f_getattr ← invoke | mod_optparse::f_getattr ← mod_pycodestyle::module_body | module_getattr | 1 | 38,081 |
| End • source tuple → chain next, no default | raise ← b_next ← call_builtin | prelude_itertools::f_chain_next ← mod_configparser::f_CommentSpec_init | prelude_itertools::f_chain_next | 1 | 49,836 |
| End • chain → str.join | raise_type ← prelude_itertools::f_chain_next ← invoke | prelude_itertools::f_chain_next ← mod_configparser::f_CommentSpec_init | for_next | 1 | 66,712 |
| I/O probe | raise_type ← prelude_posix::f_fail ← invoke_moving | prelude_posix::f_fail ← prelude_posix::f_stat | mod_genericpath::f_isfile | 1 | 48,182 |
| Generator close | gen_raise_pending ← gen_raise_pending ← mod_tokenize::f_generate_tokens_from_c_tokenizer_resume | mod_tokenize::f_generate_tokens_from_c_tokenizer_resume ← mod_pycodestyle::f_Checker_check_all | mod_tokenize::f_generate_tokens_from_c_tokenizer_resume | 1 | 16,371 |
| Generator close | mod_tokenize::f_generate_tokens_from_c_tokenizer_resume ← resume ← gen_close | mod_tokenize::f_generate_tokens_from_c_tokenizer_resume ← mod_pycodestyle::f_Checker_check_all | mod_tokenize::f_generate_tokens_from_c_tokenizer_resume | 1 | 12,598 |
| Generator close | gen_rethrow ← mod_tokenize::f_generate_tokens_from_c_tokenizer_resume ← resume | mod_tokenize::f_generate_tokens_from_c_tokenizer_resume ← mod_pycodestyle::f_Checker_check_all | gen_close | 1 | 78,638 |
| Import • optional attribute | raise_type ← mod__1collections_1abc::f_getattr ← invoke | mod__1collections_1abc::f_getattr ← mod_random::module_body | module_getattr | 1 | 30,301 |
| End • text → csv next, no default | raise ← b_next ← call_builtin | prelude_csv::f_reader_next ← mod_csv::f_DictReader_next | prelude_csv::f_reader_next | 1 | 50,848 |
| End • csv → DictReader next → list | raise_type ← prelude_csv::f_reader_next ← invoke | prelude_csv::f_reader_next ← mod_csv::f_DictReader_next | for_next | 1 | 147,967 |
| End • groupby input → next, no default | raise ← b_next ← call_builtin | prelude_itertools::f_groupby_step ← prelude_itertools::f_grouper_next | prelude_itertools::f_groupby_step | 1 | 49,881 |
| End • grouper → for | raise_type ← prelude_itertools::f_grouper_next ← invoke | prelude_itertools::f_grouper_next ← mod_statistics::f_sum | for_next | 1 | 95,463 |
| End • groupby input → next, no default | raise ← b_next ← call_builtin | prelude_itertools::f_groupby_step ← prelude_itertools::f_groupby_next | prelude_itertools::f_groupby_step | 1 | 37,250 |
| End • groupby → for | raise_type ← prelude_itertools::f_groupby_next ← invoke | prelude_itertools::f_groupby_next ← mod_statistics::f_sum | for_next | 1 | 71,758 |
| Numeric conversion | raise_type ← prelude_decimal::f_from_object_exact ← invoke_moving | prelude_decimal::f_from_object_exact ← prelude_decimal::f_Decimal_new | mod_statistics::f_convert | 1 | 111,490 |
| Internal attribute miss | Ref execute<Instance> ← getattr_impl ← getattr_site | mod_pathlib::f_PurePath_str ← prelude_posix::f_path | getattr_impl | 1 | 31,508 |
| Caught attribute read | raise_attribute_error ← raise_attribute_error ← getattr_impl | mod_pathlib::f_PurePath_str ← prelude_posix::f_path | mod_pathlib::f_PurePath_str | 1 | 43,079 |
| Import • optional attribute | raise_type ← mod_typing::f_getattr ← invoke | mod_typing::f_getattr ← mod_tomlkit_0_1utils::module_body | module_getattr | 1 | 33,029 |
| Import • optional attribute | raise_type ← mod__1collections_1abc::f_getattr ← invoke | mod__1collections_1abc::f_getattr ← mod_tomlkit_0container::module_body | module_getattr | 1 | 30,182 |
| Import • optional attribute | raise_type ← mod__1collections_1abc::f_getattr ← invoke | mod__1collections_1abc::f_getattr ← mod_tomlkit_0exceptions::module_body | module_getattr | 1 | 30,213 |
| Import • optional attribute | raise_type ← mod_typing::f_getattr ← invoke | mod_typing::f_getattr ← mod_tomlkit_0source::module_body | module_getattr | 1 | 33,139 |
| End • TOML array → Sequence.__iter__ → list | raise_index_error ← list_subscript ← getitem_m | mod_tomlkit_0items::f_Array_getitem ← mod__1collections_1abc::f_Sequence_iter_resume | mod__1collections_1abc::f_Sequence_iter_resume | 1 | 85,555 |
| Import • module unavailable | raise_type ← prelude_bootstrap::f_find_and_load_unlocked ← invoke_kw_moving | prelude_bootstrap::f_find_and_load_unlocked ← prelude_bootstrap::f_find_and_load | mod_hmac::module_body | 1 | 97,233 |
| Token validation | reraise ← reraise ← mod_itsdangerous_0timed::f_TimedSerializer_loads | mod_itsdangerous_0timed::f_TimedSerializer_loads ← m_main::f_handle | m_main::f_handle | 1 | 56,274 |
| Import • optional attribute | raise_type ← mod_typing::f_getattr ← invoke | mod_typing::f_getattr ← mod_mistune::module_body | module_getattr | 1 | 41,238 |
| Import • optional attribute | raise_type ← mod_typing::f_getattr ← invoke | mod_typing::f_getattr ← mod_mistune_0block_1parser::module_body | module_getattr | 1 | 33,206 |
| Import • optional attribute | raise_type ← mod_typing::f_getattr ← invoke | mod_typing::f_getattr ← mod_mistune_0core::module_body | module_getattr | 1 | 33,210 |
| Import • optional attribute | raise_type ← mod_typing::f_getattr ← invoke | mod_typing::f_getattr ← mod_mistune_0_1inline_0delimiters::module_body | module_getattr | 1 | 33,206 |
| Import • optional attribute | raise_type ← mod_typing::f_getattr ← invoke | mod_typing::f_getattr ← mod_mistune_0helpers::module_body | module_getattr | 1 | 33,206 |
| Import • optional attribute | raise_type ← mod_typing::f_getattr ← invoke | mod_typing::f_getattr ← mod_mistune_0util::module_body | module_getattr | 1 | 33,206 |
| Import • optional attribute | raise_type ← mod_typing::f_getattr ← invoke | mod_typing::f_getattr ← mod_mistune_0list_1parser::module_body | module_getattr | 1 | 33,232 |
| Import • optional attribute | raise_type ← mod_typing::f_getattr ← invoke | mod_typing::f_getattr ← mod_mistune_0inline_1parser::module_body | module_getattr | 1 | 33,232 |
| Import • optional attribute | raise_type ← mod_typing::f_getattr ← invoke | mod_typing::f_getattr ← mod_mistune_0_1inline_0emphasis::module_body | module_getattr | 1 | 33,236 |
| Import • optional attribute | raise_type ← mod_typing::f_getattr ← invoke | mod_typing::f_getattr ← mod_mistune_0_1inline_0links::module_body | module_getattr | 1 | 33,245 |
| Import • optional attribute | raise_type ← mod_typing::f_getattr ← invoke | mod_typing::f_getattr ← mod_mistune_0markdown::module_body | module_getattr | 1 | 33,241 |
| Import • optional attribute | raise_type ← mod_typing::f_getattr ← invoke | mod_typing::f_getattr ← mod_mistune_0plugins::module_body | module_getattr | 1 | 33,241 |
| Import • optional attribute | raise_type ← mod_typing::f_getattr ← invoke | mod_typing::f_getattr ← mod_mistune_0renderers_0html::module_body | module_getattr | 1 | 33,245 |
| Import • optional attribute | raise_type ← mod_typing::f_getattr ← invoke | mod_typing::f_getattr ← mod_mistune_0plugins_0formatting::module_body | module_getattr | 1 | 33,241 |
| Import • optional attribute | raise_type ← mod_typing::f_getattr ← invoke | mod_typing::f_getattr ← mod_mistune_0plugins_0footnotes::module_body | module_getattr | 1 | 33,386 |
| Import • optional attribute | raise_type ← mod_typing::f_getattr ← invoke | mod_typing::f_getattr ← mod_mistune_0plugins_0table::module_body | module_getattr | 1 | 33,241 |
| Import • optional attribute | raise_type ← mod_typing::f_getattr ← invoke | mod_typing::f_getattr ← mod_mistune_0plugins_0task_1lists::module_body | module_getattr | 1 | 33,381 |
| Invalid plugin | raise_new ← unpack ← mod_mistune_0plugins::f_import_plugin | mod_mistune_0plugins::f_import_plugin ← mod_mistune::f_create_markdown | m_main::f_render | 1 | 97,173 |

### Candidate ceilings across all targets

Generated by `.venv/bin/python val/w46/report.py`.

| Rank | Construct | Ceiling Ir | Share | Charged symbol or interval | Guard and change |
|---|---|---|---|---|---|
| 1 | Sequence end • SubPattern list | 74,287,056 | 5.81% | `Named unwind ABI + address-only interval self` | Separate existing work. Require the exact-list terminal subscript certificate. Preserve the IndexError effects visible to finalisers, sequence release and the iterator exhausted state. Retain custom __getitem__ behavior. |
| 2 | Cycle scans | 31,661,726 | 2.48% | `detail::trial_deletion` | Specialize marking for small graphs that fit the existing saved-edge limit. Use a single reserved scratch area with identical traversal, count restoration and unreachable order. Retain the overflow walk and the same collection points. Only the main scan body is budgeted. |
| 3 | Temporary cleanup | 23,522,889 | 1.84% | `Ref::~Ref` | Extend the existing lifetime proof to eliminate destructors only for proven empty moved-from temporaries. Keep every possible last release and unwind cleanup in order. |
| 4 | Repeated global reads | 22,734,446 | 1.78% | `load_global` | Use a validated reuse of the cell index only across an effect-free region. Guard layout and dict version, exclude lazy imports, and still share each returned value at the same point. Retain the full builtin fallback. |
| 5 | Repeated intern probes | 21,517,763 | 1.68% | `intern → std::_Hash_bytes` | Use emitter-proved literal identity and length to supply a precomputed table hash for stable bytes. Compare all bytes on collisions. Preserve first-use construction, table ownership, Python hash and insertion order. Only direct intern hash calls, including any dynamic names that cannot benefit. |
| 6 | Builtin metadata lookups | 18,369,960 | 1.44% | `cpython_find` | Generate a direct row index for statically known scope and name pairs against the pinned names table. Check bytes on dynamic paths and retain missing-name and refusal behavior. |
| 7 | Dict subscript and insertion | 17,704,996 | 1.39% | `detail::probe` | Split out a compact loop for exact str and a dict known to contain only exact str keys. Preserve perturbation, dummy reuse, hash and identity tests. Bail before user comparison or split-table transitions. The current loop already guards exact str equality. |
| 8 | Positional function entry | 15,346,954 | 1.20% | `bind` | Extend plain entries to certified exact arity calls with no stars, keywords, keyword-only parameters or variadics. Guard callee and code identity. Preserve handed ownership, argument destruction and frame timing. Fall back before taking anything. |
| 9 | Ordinary instance reads | 8,853,694 | 0.69% | `getattr_impl` | For monomorphic sites validate the lookup plan before dispatch. Check type version, descriptor identity and instance layout. Keep descriptor calls, fallback hooks and missing-name errors on the original path. |
| 10 | Builtin iterator ends | 7,803,174 | 0.61% | `Four C-style ends, same unwind rule` | Give the prelude an exhaustion return channel for exact callable sentinel, product, permutations and ordered dict iterator slots. Only a certified normal end can take it. Preserve comparison callbacks and mutation errors, release order, explicit __next__ and next without a default. |
| 11 | Regex • Tokenizer str end | 3,358,307 | 0.26% | `Named unwind ABI + address-only interval self` | Certify a local exact-str index and exact IndexError handler. Carry the Python error directly into that handler with context, traceback and handled state. Fall back for custom indices, subclasses or an altered handler. |
| 12 | Regex • FIFO dict miss | 3,116,138 | 0.24% | `Named unwind ABI + address-only interval self` | For an exact dict subscript in a matching local try, route a miss directly to the handler after hashing and comparing once. Preserve the Python KeyError, the original key, traceback and exception state. Propagate comparison errors normally. |

### Name rules in precedence order

Generated by `.venv/bin/python val/w46/report.py`.

| Category | Regular expression |
|---|---|
| Import system | `^prelude_bootstrap(?:_external)?::\|^(?:import_\|call_bootstrap\|register_modules\|.*_import\b\|find_module\|load_module\|i_bella_(exec\|find)\|.*_module_spec)` |
| Regex | `^(?:mod_re(?:::\|_0)\|prelude_sre::)\|(?i:sre_\|_sre\|^sre\b\|regex)` |
| I/O and encoding | `^(?:mod_(?:encodings\|codecs\|io)\|prelude_(io\|posix\|codecs\|locale\|binascii\|zlib\|json))[_:]\|^(?:io_\|i_(?:io\|posix\|codec\|locale\|json\|binascii)\|utf\|decode\|encode\|codec\|set_locale\|.*_stream\|read_\|write_\|file_\|fopen\|fread\|fwrite\|fclose\|fflush\|inflate\|deflate)` |
| Iteration | `^prelude_(?:iterating\|itertools)::\|^prelude_.*_iterator_next\|::f_.*_resume$` |
| Emitted Python | `^(?:m_main\|mod_\|prelude_)` |
| Signals and lines | `(?i:signal\|check_pending\|^look$\|^line_\|set_line\|trace_line\|sigaction\|sigprocmask)` |
| Exceptions | `(?i:^_+unwind\|^__gxx\|^__cxa_(?!atexit\|finalize\|guard)\|^_dl_find_object\|^raise\|_error\b\|exception\|pyerror\|traceback\|check_match\|_catch\|exc_info\|^reraise\|^throw\|^__dynamic_cast)` |
| Allocation | `^_*mi_\|^operator (?:new\|delete)\|^_*malloc\|^_*calloc\|^_*realloc\|^_*free\b\|^posix_memalign\|^std::__new_allocator` |
| Collector | `GcList\|^detail::(?:list_\|each_\|visit\|.*garbage\|.*weakref\|trial_\|collector\|.*root\|.*reachable\|.*buffer\|unlist\|children\|mark_\|.*tracked\|.*collect\|walk\|hook_of)\|^(?:register_traversals\|visit_\|.*collect_cycles\|run_collection\|gc_\|.*trial_deletion)\|^void detail::visit` |
| Refcounts and death | `(?i:incref\|decref\|dealloc\|finaliz\|register_deaths\|^detail::(?:release_\|bury\|clear_\|dies_plainly)\|^void detail::release\|^Ref::\|^clear_module\|^weakref\|::~(?!Frame\|Stack)\|^.*_release$)` |
| Iteration | `(?i:^iterator\|^iter(?:_\|$)\|_iter(?:_\|$)\|^for_\|generator\|^gen_\|^resume\|^.*_next(?:_\|$)\|^next$\|^unpack$\|^zip_\|^enumerate_\|^map_next)` |
| Attributes and caches | `(?i:attr\|^state_\|^optional_state\|type_lookup\|lookupplan\|store_cached\|store_entry\|descr\|site\|field_at\|^load_method\|slot_cell\|^slot$\|^slot_\|^plan_at\|^Ref execute\|^getset\|^set_member\|^check_member\|^get_native\|^classattrs\|^bind_found\|^refuse_(?:absent\|shadowed))` |
| Calls and frames | `(?i:^onearg\|^arity\|^name_arg\|invoke\|^call(?:_\|$)\|_call\b\|^bind\|^type_call\|builtin\|^b_\|^i_\|^with_first\|^enter_init\|^check_positional\|^positional_only\|^wrapper_checks\|frame\|stackvalues\|^pyfunction\|^make_function\|^function_\|^method_\|^.*_keywords\|^args::\|^.*fastcall)` |
| Dictionaries | `(?i:dict\|^detail::(?:probe\|insert_new\|rebuild\|.*entry\|.*index\|find_key\|.*table\|.*resize)\|^sharedkeys\|^build_map\|^exact_str_get)` |
| Strings | `(?i:^str(?:::\|_\|$)\|^.*_str$\|^unicode\|^intern\|^siphash\|^cps_of\|^is_identifier\|^codepoint\|^format\|^.*_format$\|^.*_join\b\|^ascii\|^literal_str\|basic_string\|^_*strlen\|^_*strcmp\|^_*strncmp\|^.*char_traits\|^.*_repr$)` |
| Lists and tuples | `(?i:^list\|^tuple\|_list\b\|_tuple\b\|^build_list\|^build_tuple\|^islt\|^sort_)` |
| Integers | `(?i:^int(?:_\|$\|::\|view)\|^big_binary\|^bn::\|^twos_complement\|^long_\|^as_int\|bigint\|_integer\|^small_\|^bool_\|^.*_int$\|^divmod\|^bit_length)` |
| Other • globals and modules | `(?i:global\|^namespace\|module\|^namemap\|^layout\|^.*cell\|^rooted_namespace)` |
| Other • class and runtime setup | `(?i:^class\|_class\|type_\|^types\|^object_\|^real_isinstance\|^isinstance\|^is_subclass\|^issubclass\|^c_type\|^c3$\|^solid_base\|base_\|^init_\|^.*slot\|^lay_out\|^present_\|^mark_\|^fill_\|^order_as\|^cpython_\|^register_\|^refuse\|^hide_\|^note_\|^bootstrap_\|^make_sys\|^run_\|main\|^allocate_instance\|^heap$\|^overrides\|^new_is\|constructor\|^a_abc)` |
| Other • generic operations | `(?i:^.*item$\|^native_\|^cmp\|^compare\|^order\|^equal\|^less\|^truth\|^test\|^.*hash\|^secret$\|^contains\|^check_sequence\|^sequence\|^slice\|^binary\|^unary\|^number\|^rich\|^as_\|^size\|^obj::\|^container\|^len$\|^add\|^multiply\|^subtr\|^divide\|^power\|^inplace\|^is_)` |
| Other • data types | `(?i:^lookkey$\|^resize$\|^setobject\|^translate_m\|mpd_\|decimal\|^set_(?:add\|contains\|merge\|update\|pop\|discard)\|^float\|bytes\|^complex\|^range\|date\|^time\|^buffer\|^memoryview\|^sha\|^blake)` |
| Other • C++ library | `std::\|__gnu_cxx\|^operator\|^__cxx\|^__cxa_guard\|^__once` |
| Other • loader and libc | `^_*dl_\|^_*rtld\|^_*mem\|^_*libc\|^_*tls\|^_*start\|atexit\|^__\|^_GLOBAL\|^_init\|^_fini\|^do_lookup\|^_.*exit\|^_.*static_initialization\|^_.*link\|^_.*locale\|^\(below main\)\|^pthread\|^clock_\|^getenv\|^_.*printf\|^_.*scanf\|^_.*errno\|^_.*alloc\|^_.*time\|^swapcontext` |

### Operation detail, self Ir

Generated by `.venv/bin/python val/w46/report.py`.

| Category | Name | slugs | check | sales | toml | tokens | markdown | Combined |
|---|---|---|---|---|---|---|---|---|
| Strings | `intern` | 2,256,012 | 3,341,665 | 2,439,014 | 3,341,426 | 2,621,874 | 4,537,466 | 18,537,457 |
| Strings | `Str::index` | 1,191,786 | 1,535,320 | 1,441,850 | 1,640,484 | 1,343,760 | 2,276,594 | 9,429,794 |
| Strings | `str_new` | 861,054 | 1,125,856 | 1,094,466 | 1,366,606 | 1,093,039 | 1,430,879 | 6,971,900 |
| Strings | `siphash13` | 801,918 | 1,080,714 | 812,499 | 954,315 | 791,808 | 1,444,350 | 5,885,604 |
| Strings | `str_hash` | 346,146 | 511,992 | 375,970 | 528,362 | 399,962 | 650,040 | 2,812,472 |
| Strings | `str_subscript` | 77,036 | 318,463 | 159,524 | 231,928 | 92,146 | 569,569 | 1,448,666 |
| Strings | `Str::Str` | 99,197 | 267,431 | 90,031 | 153,933 | 185,687 | 412,758 | 1,209,037 |
| Strings | `str_join` | 56,833 | 217,060 | 71,893 | 242,997 | 55,973 | 354,604 | 999,360 |
| Strings | `str_from_codepoint` | 32,175 | 125,483 | 80,274 | 98,928 | 35,982 | 271,811 | 644,653 |
| Strings | `str_contains` | 6,262 | 163,568 | 46,421 | 69,902 | 6,536 | 255,662 | 548,351 |
| Strings | `str_lt` | 51,279 | 65,563 | 47,388 | 47,388 | 48,123 | 57,888 | 317,629 |
| Strings | `str_replace_m` | 21,990 | 50,175 | 8,417 | 18,854 | 1,379 | 108,648 | 209,463 |
| Strings | `str_mod` | 14,894 | 55,244 | 13,915 | 20,241 | 10,899 | 35,870 | 151,063 |
| Strings | `str_from_codepoints` | 13,016 | 32,323 | 11,756 | 21,159 | 16,847 | 38,683 | 133,784 |
| Strings | `str_splitlines_m` | 10,700 | 0 | 0 | 0 | 28,757 | 32,938 | 72,395 |
| Strings | `str_of` | 5,602 | 13,316 | 5,878 | 12,032 | 5,380 | 24,202 | 66,410 |
| Strings | `str_ascii` | 160 | 12,669 | 626 | 12,429 | 182 | 12,701 | 38,767 |
| Strings | `str_startswith_m` | 1,736 | 5,110 | 1,610 | 9,562 | 8,582 | 11,326 | 37,926 |
| Strings | `str_repr` | 8,803 | 1,687 | 2,989 | 11,264 | 3,267 | 8,302 | 36,312 |
| Strings | `str_rpartition_m` | 2,828 | 3,276 | 3,654 | 4,298 | 4,452 | 5,404 | 23,912 |
| Strings | `str_isidentifier_m` | 414 | 7,406 | 1,564 | 4,232 | 230 | 9,476 | 23,322 |
| Strings | `str_translate_m` | 0 | 11,476 | 0 | 0 | 0 | 6,637 | 18,113 |
| Strings | `str_lower_m` | 5,453 | 6,455 | 878 | 878 | 878 | 1,639 | 16,181 |
| Strings | `str_argument` | 2,175 | 4,500 | 1,050 | 660 | 270 | 5,220 | 13,875 |
| Strings | `str_new_m` | 1,489 | 1,489 | 1,489 | 6,206 | 1,489 | 1,489 | 13,651 |
| Strings | `str_encode_m` | 2,455 | 5,159 | 1,956 | 1,037 | 1,748 | 1,037 | 13,392 |
| Strings | `str_upper_m` | 0 | 9,180 | 0 | 0 | 2,745 | 360 | 12,285 |
| Strings | `str_format_m` | 0 | 1,487 | 0 | 0 | 5,520 | 4,448 | 11,455 |
| Strings | `str_split_m` | 1,148 | 1,400 | 1,260 | 1,638 | 1,414 | 4,046 | 10,906 |
| Strings | `str_endswith_m` | 154 | 854 | 28 | 2,128 | 2,534 | 3,108 | 8,806 |
| Strings | `str_isascii_m` | 164 | 328 | 861 | 41 | 82 | 4,715 | 6,191 |
| Strings | `str_from_bytes` | 558 | 752 | 558 | 558 | 652 | 652 | 3,730 |
| Strings | `str_strip_m` | 224 | 238 | 0 | 1,176 | 420 | 1,568 | 3,626 |
| Strings | `str_utf8` | 309 | 1,641 | 309 | 309 | 309 | 309 | 3,186 |
| Strings | `str_find_m` | 364 | 1,176 | 182 | 98 | 98 | 630 | 2,548 |
| Strings | `str_str_m` | 320 | 380 | 1,000 | 300 | 280 | 260 | 2,540 |
| Strings | `str_contains_slot` | 276 | 690 | 345 | 276 | 276 | 276 | 2,139 |
| Strings | `str_isdigit_m` | 0 | 0 | 0 | 0 | 0 | 2,057 | 2,057 |
| Strings | `str_isspace_m` | 0 | 68 | 680 | 0 | 0 | 493 | 1,241 |
| Strings | `str_len_slot` | 92 | 506 | 230 | 92 | 92 | 92 | 1,104 |
| Strings | `str_rstrip_m` | 0 | 994 | 0 | 0 | 0 | 98 | 1,092 |
| Strings | `str_format_field` | 0 | 0 | 1,042 | 0 | 0 | 0 | 1,042 |
| Strings | `str_lstrip_m` | 70 | 924 | 0 | 42 | 0 | 0 | 1,036 |
| Strings | `str_partition_m` | 0 | 0 | 0 | 84 | 84 | 574 | 742 |
| Strings | `str_rfind_m` | 70 | 196 | 70 | 98 | 98 | 182 | 714 |
| Strings | `str_isalnum_m` | 0 | 0 | 0 | 0 | 0 | 672 | 672 |
| Strings | `str_take` | 180 | 0 | 0 | 71 | 0 | 284 | 535 |
| Strings | `str_maketrans_m` | 0 | 0 | 341 | 0 | 0 | 0 | 341 |
| Strings | `str_format_dunder` | 0 | 0 | 84 | 0 | 0 | 0 | 84 |
| Strings | `str_rsplit_m` | 0 | 0 | 0 | 0 | 0 | 70 | 70 |
| Strings | `str_isdecimal_m` | 0 | 17 | 0 | 0 | 0 | 0 | 17 |
| Strings | `str_repr_of[abi:cxx11]` | 6 | 0 | 0 | 0 | 0 | 0 | 6 |
| Lists and tuples | `tuple_new` | 418,568 | 1,335,042 | 603,717 | 1,013,232 | 572,910 | 1,875,506 | 5,818,975 |
| Lists and tuples | `list_append` | 174,719 | 581,231 | 251,036 | 404,957 | 236,399 | 825,866 | 2,474,208 |
| Lists and tuples | `list_extend` | 131,645 | 259,837 | 140,944 | 223,650 | 162,571 | 383,815 | 1,302,462 |
| Lists and tuples | `Tuple::Tuple` | 92,815 | 299,554 | 130,397 | 221,046 | 135,508 | 349,771 | 1,229,091 |
| Lists and tuples | `list_new` | 73,613 | 258,669 | 88,024 | 169,177 | 102,824 | 281,981 | 974,288 |
| Lists and tuples | `tuple_steal` | 76,258 | 249,145 | 102,488 | 175,526 | 120,727 | 213,431 | 937,575 |
| Lists and tuples | `tuple_subscript` | 74,832 | 240,320 | 87,247 | 150,149 | 114,129 | 233,895 | 900,572 |
| Lists and tuples | `list_append_m` | 18,240 | 184,840 | 50,360 | 85,960 | 32,920 | 429,440 | 801,760 |
| Lists and tuples | `tuple_items_contain` | 89,235 | 106,519 | 110,546 | 110,252 | 135,680 | 114,644 | 666,876 |
| Lists and tuples | `sequence_tuple` | 36,327 | 126,412 | 41,475 | 89,006 | 52,914 | 105,126 | 451,260 |
| Lists and tuples | `list_sort_m` | 39,914 | 56,840 | 37,684 | 35,614 | 42,232 | 58,816 | 271,100 |
| Lists and tuples | `list_contains` | 32,349 | 76,553 | 31,360 | 38,988 | 31,591 | 46,308 | 257,149 |
| Lists and tuples | `islt` | 37,486 | 48,506 | 34,878 | 34,412 | 34,906 | 42,041 | 232,229 |
| Lists and tuples | `list_subscript` | 16,828 | 33,990 | 24,113 | 22,336 | 16,148 | 81,476 | 194,891 |
| Lists and tuples | `list_to_tuple` | 10,577 | 44,244 | 12,634 | 27,445 | 24,187 | 74,193 | 193,280 |
| Lists and tuples | `build_tuple` | 8,760 | 34,788 | 13,992 | 26,070 | 12,318 | 55,860 | 151,788 |
| Lists and tuples | `tuple_hash` | 2,190 | 13,590 | 4,174 | 11,298 | 4,134 | 61,496 | 96,882 |
| Lists and tuples | `empty_tuple` | 7,598 | 22,878 | 9,478 | 16,498 | 13,738 | 20,798 | 90,988 |
| Lists and tuples | `build_list` | 3,792 | 16,956 | 4,656 | 8,028 | 4,860 | 20,478 | 58,770 |
| Lists and tuples | `tuple_copy` | 4,432 | 16,492 | 15,650 | 6,079 | 5,328 | 8,512 | 56,493 |
| Lists and tuples | `c_tuple` | 1,645 | 24,628 | 1,504 | 8,178 | 6,110 | 12,502 | 54,567 |
| Lists and tuples | `c_list` | 1,250 | 5,900 | 2,000 | 6,850 | 4,850 | 16,800 | 37,650 |
| Lists and tuples | `tuple_new_m` | 329 | 25,811 | 329 | 329 | 329 | 329 | 27,456 |
| Lists and tuples | `List::List` | 2,034 | 6,786 | 2,034 | 2,358 | 1,728 | 9,432 | 24,372 |
| Integers | `as_int` | 43,192 | 356,969 | 243,100 | 166,486 | 157,169 | 780,188 | 1,747,104 |
| Integers | `int_from_bytes` | 33,456 | 111,510 | 44,598 | 44,608 | 55,730 | 724,580 | 1,014,482 |
| Integers | `IntView::IntView` | 10,345 | 133,534 | 114,869 | 55,271 | 17,250 | 335,453 | 666,722 |
| Integers | `int_from_digits` | 21,195 | 63,776 | 28,464 | 28,128 | 35,175 | 413,567 | 590,305 |
| Integers | `int_binary` | 5,946 | 54,628 | 190,288 | 18,010 | 194,902 | 92,235 | 556,009 |
| Integers | `int_fits_i64` | 16,764 | 110,218 | 32,202 | 52,292 | 38,376 | 235,378 | 485,230 |
| Integers | `is_int` | 10,995 | 81,092 | 53,884 | 39,675 | 24,162 | 185,249 | 395,057 |
| Integers | `big_binary` | 3,740 | 51,896 | 136,071 | 22,301 | 5,897 | 155,104 | 375,009 |
| Integers | `make_int` | 5,302 | 41,781 | 112,420 | 19,156 | 9,010 | 114,852 | 302,521 |
| Integers | `int_index_of` | 4,432 | 42,302 | 11,446 | 37,640 | 28,638 | 164,270 | 288,728 |
| Integers | `int_is_negative` | 3,368 | 49,140 | 12,884 | 21,252 | 5,040 | 134,076 | 225,760 |
| Integers | `bn::mul` | 2,070 | 35,875 | 56,216 | 14,884 | 3,032 | 89,815 | 201,892 |
| Integers | `bn::sqr` | 2,268 | 32,805 | 11,467 | 15,957 | 3,402 | 93,226 | 159,125 |
| Integers | `int_new_m` | 9,305 | 17,930 | 11,587 | 14,551 | 12,294 | 89,358 | 155,025 |
| Integers | `bn::basecase_sqr` | 1,932 | 27,945 | 10,000 | 13,593 | 2,898 | 79,491 | 135,859 |
| Integers | `bn::from_decimal` | 15,232 | 16,723 | 22,017 | 16,723 | 22,631 | 17,797 | 111,123 |
| Integers | `long_indices` | 1,638 | 23,058 | 5,796 | 9,954 | 2,268 | 65,646 | 108,360 |
| Integers | `bn::sub` | 1,209 | 18,119 | 17,908 | 7,819 | 1,734 | 42,780 | 89,569 |
| Integers | `bn::add` | 1,011 | 15,317 | 22,660 | 6,291 | 2,002 | 40,046 | 87,327 |
| Integers | `twos_complement` | 43 | 43 | 55,773 | 43 | 129 | 4,678 | 60,709 |
| Integers | `BigInt::BigInt` | 1,188 | 5,962 | 26,598 | 4,752 | 2,222 | 9,900 | 50,622 |
| Iteration | `unpack` | 174,557 | 1,839,064 | 537,103 | 625,761 | 309,908 | 2,396,372 | 5,882,765 |
| Iteration | `iterator_next` | 378,797 | 1,252,488 | 450,811 | 929,980 | 508,991 | 1,575,505 | 5,096,572 |
| Iteration | `for_next` | 125,430 | 464,649 | 149,568 | 302,766 | 185,160 | 555,075 | 1,782,648 |
| Iteration | `iter` | 61,989 | 297,769 | 82,295 | 183,345 | 99,671 | 352,744 | 1,077,813 |
| Iteration | `Iterator::Iterator` | 59,155 | 251,268 | 73,958 | 156,747 | 91,713 | 306,228 | 939,069 |
| Iteration | `std::__detail::_Prime_rehash_policy::_M_next_bkt` | 87,224 | 100,076 | 95,867 | 114,095 | 102,754 | 111,680 | 611,696 |
| Iteration | `prelude_itertools::f_product_next` | 0 | 139,887 | 0 | 0 | 0 | 0 | 139,887 |
| Iteration | `resume` | 1,456 | 35,657 | 3,466 | 31,102 | 26,444 | 28,072 | 126,197 |
| Iteration | `mod_tomlkit_0items::f_SingleKey_init_locals_genexpr_resume` | 0 | 0 | 0 | 123,018 | 0 | 0 | 123,018 |
| Iteration | `mod_pycodestyle::f_missing_whitespace_resume` | 0 | 121,845 | 0 | 0 | 0 | 0 | 121,845 |
| Iteration | `mod_pycodestyle::f_break_around_binary_operators_resume` | 0 | 118,578 | 0 | 0 | 0 | 0 | 118,578 |
| Iteration | `mod_pycodestyle::f_ambiguous_identifier_resume` | 0 | 93,753 | 0 | 0 | 0 | 0 | 93,753 |
| Iteration | `gen_next` | 1,076 | 27,102 | 2,558 | 21,482 | 19,084 | 20,828 | 92,130 |
| Iteration | `Generator::Generator` | 1,188 | 38,664 | 2,268 | 15,768 | 5,940 | 17,712 | 81,540 |
| Iteration | `mod_mistune_0core::f_Parser_compile_sc_locals_genexpr_resume` | 0 | 0 | 0 | 0 | 0 | 74,458 | 74,458 |
| Iteration | `b_iter` | 3,675 | 34,616 | 3,871 | 8,232 | 4,018 | 9,408 | 63,820 |
| Iteration | `prelude_itertools::f_permutations_next` | 0 | 63,363 | 0 | 0 | 0 | 0 | 63,363 |
| Iteration | `mod_collections::f_namedtuple_locals_genexpr_resume` | 2,141 | 18,307 | 2,818 | 16,847 | 1,203 | 20,705 | 62,021 |
| Iteration | `prelude_collections::f_odict_iterator_next` | 0 | 60,808 | 0 | 0 | 0 | 0 | 60,808 |
| Iteration | `void std::vector<unsigned long, std::allocator<unsigned long> >::_M_assign_aux<__gnu_cxx::__normal_iterator<unsigned long const*, std::span<unsigned long const, 18446744073709551615ul>::__iter_tag> >` | 591 | 10,662 | 15,420 | 4,404 | 1,236 | 28,482 | 60,795 |
| Iteration | `mod_pycodestyle::f_explicit_line_join_resume` | 0 | 60,411 | 0 | 0 | 0 | 0 | 60,411 |
| Iteration | `mod_pycodestyle::f_Checker_generate_tokens_resume` | 0 | 51,713 | 0 | 0 | 0 | 0 | 51,713 |
| Iteration | `mod_pycodestyle::f_whitespace_around_named_parameter_equals_resume` | 0 | 47,767 | 0 | 0 | 0 | 0 | 47,767 |
| Iteration | `mod_hmac::f_genexpr_2_resume` | 0 | 0 | 0 | 0 | 45,976 | 0 | 45,976 |
| Iteration | `mod_hmac::f_genexpr_resume` | 0 | 0 | 0 | 0 | 45,976 | 0 | 45,976 |
| Iteration | `prelude_itertools::f_product_new` | 0 | 41,202 | 0 | 0 | 0 | 0 | 41,202 |
| Iteration | `range_iter` | 635 | 8,106 | 1,960 | 4,339 | 1,252 | 23,821 | 40,113 |
| Iteration | `mod_pycodestyle::f_whitespace_before_parameters_resume` | 0 | 37,516 | 0 | 0 | 0 | 0 | 37,516 |
| Iteration | `mod_pycodestyle::f_missing_whitespace_after_keyword_resume` | 0 | 35,383 | 0 | 0 | 0 | 0 | 35,383 |
| Iteration | `gen_die` | 507 | 14,316 | 904 | 5,963 | 2,526 | 6,521 | 30,737 |
| Iteration | `b_next` | 0 | 22,525 | 2,823 | 1,869 | 0 | 3,153 | 30,370 |
| Iteration | `mod_enum::f_EnumType_iter_locals_genexpr_resume` | 4,247 | 5,608 | 4,247 | 5,608 | 4,247 | 5,608 | 29,565 |
| Iteration | `prelude_itertools::f_pairwise_next` | 0 | 28,364 | 0 | 0 | 0 | 0 | 28,364 |
| Iteration | `mod_pycodestyle::f_whitespace_before_comment_resume` | 0 | 27,803 | 0 | 0 | 0 | 0 | 27,803 |
| Iteration | `mod_pycodestyle::f_break_after_binary_operator_resume` | 0 | 26,346 | 0 | 0 | 0 | 0 | 26,346 |
| Iteration | `prelude_itertools::f_permutations_new` | 0 | 26,088 | 0 | 0 | 0 | 0 | 26,088 |
| Iteration | `std::vector<unsigned long, std::allocator<unsigned long> >::vector<__gnu_cxx::__normal_iterator<unsigned long const*, std::span<unsigned long const, 18446744073709551615ul>::__iter_tag>, void>` | 124 | 4,216 | 15,066 | 848 | 186 | 5,456 | 25,896 |
| Iteration | `mod_inspect::f_Signature_init_locals_genexpr_resume` | 0 | 25,462 | 0 | 0 | 0 | 0 | 25,462 |
| Iteration | `make_generator` | 363 | 11,814 | 693 | 4,818 | 1,815 | 5,412 | 24,915 |
| Iteration | `mod_pycodestyle::f_break_before_binary_operator_resume` | 0 | 24,220 | 0 | 0 | 0 | 0 | 24,220 |
| Iteration | `gen_raise_pending` | 272 | 6,591 | 648 | 5,840 | 5,008 | 5,232 | 23,591 |
| Iteration | `mod_mistune_0core::f_BaseRenderer_iter_tokens_resume` | 0 | 0 | 0 | 0 | 0 | 21,273 | 21,273 |
| Iteration | `mod_mistune_0markdown::f_Markdown_iter_render_resume` | 0 | 0 | 0 | 0 | 0 | 21,094 | 21,094 |
| Iteration | `iter_slot` | 225 | 9,150 | 500 | 3,475 | 1,300 | 5,675 | 20,325 |
| Dictionaries | `detail::probe` | 2,102,263 | 3,362,151 | 2,287,621 | 3,431,490 | 2,490,241 | 4,031,230 | 17,704,996 |
| Dictionaries | `detail::insert_new` | 1,879,227 | 2,587,550 | 1,887,290 | 2,579,717 | 2,024,075 | 3,217,587 | 14,175,446 |
| Dictionaries | `detail::rebuild` | 1,510,252 | 1,977,828 | 1,514,387 | 1,944,753 | 1,619,427 | 2,420,560 | 10,987,207 |
| Dictionaries | `dict_set` | 874,904 | 1,197,401 | 929,659 | 1,241,972 | 976,548 | 1,460,196 | 6,680,680 |
| Dictionaries | `dict_get` | 613,046 | 1,035,236 | 743,343 | 1,177,362 | 830,662 | 1,296,471 | 5,696,120 |
| Dictionaries | `exact_str_get` | 356,107 | 506,384 | 377,913 | 724,408 | 456,417 | 816,370 | 3,237,599 |
| Dictionaries | `dict_take_all` | 240,973 | 325,949 | 250,766 | 377,022 | 281,659 | 391,990 | 1,868,359 |
| Dictionaries | `dict_copy` | 120,287 | 167,446 | 132,448 | 195,466 | 140,196 | 191,230 | 947,073 |
| Dictionaries | `void detail::free_object<DictObject>` | 76,833 | 123,313 | 77,694 | 143,271 | 107,589 | 165,031 | 693,731 |
| Dictionaries | `DictObject::DictObject` | 60,884 | 102,016 | 64,524 | 116,016 | 86,000 | 133,656 | 563,096 |
| Dictionaries | `SharedKeys::note` | 39,175 | 90,163 | 42,380 | 97,882 | 58,439 | 167,392 | 495,431 |
| Dictionaries | `dict_merge_dict` | 88,156 | 89,877 | 39,550 | 41,734 | 41,335 | 163,761 | 464,413 |
| Dictionaries | `dict_store` | 51,233 | 85,638 | 55,405 | 90,741 | 64,228 | 87,361 | 434,606 |
| Dictionaries | `dict_set_hashed` | 66,722 | 72,919 | 29,167 | 30,453 | 30,540 | 121,844 | 351,645 |
| Dictionaries | `build_map` | 27,218 | 56,748 | 26,029 | 59,083 | 36,946 | 73,300 | 279,324 |
| Dictionaries | `detail::probe_dict` | 15,047 | 103,179 | 16,778 | 43,123 | 22,506 | 68,422 | 269,055 |
| Dictionaries | `dict_new` | 27,168 | 47,264 | 28,416 | 53,664 | 39,344 | 63,232 | 259,088 |
| Dictionaries | `class_dict_of` | 29,398 | 42,838 | 31,036 | 51,898 | 33,432 | 50,434 | 239,036 |
| Dictionaries | `dict_get_m` | 14,571 | 36,326 | 28,544 | 25,082 | 21,470 | 95,290 | 221,283 |
| Dictionaries | `dict_kind_of` | 16,258 | 38,516 | 17,098 | 41,324 | 18,042 | 38,301 | 169,539 |
| Dictionaries | `dict_merge` | 17,223 | 27,327 | 13,937 | 35,347 | 31,928 | 40,210 | 165,972 |
| Dictionaries | `dict_optional_subscript` | 4,801 | 37,829 | 8,085 | 13,197 | 6,857 | 41,065 | 111,834 |
| Dictionaries | `build_map_at` | 7,504 | 21,304 | 8,422 | 17,980 | 14,614 | 37,892 | 107,716 |
| Dictionaries | `dict_update` | 14,283 | 19,431 | 12,977 | 23,360 | 13,599 | 24,036 | 107,686 |
| Dictionaries | `std::vector<DictObject::Entry, std::allocator<DictObject::Entry> >::operator=` | 11,894 | 19,266 | 12,312 | 22,344 | 14,364 | 22,496 | 102,676 |
| Dictionaries | `std::pair<bool, Obj> detail::instance_storage<DictInstance>` | 2,848 | 4,383 | 6,240 | 56,241 | 2,900 | 3,763 | 76,375 |
| Dictionaries | `dict_update_arg` | 8,490 | 12,435 | 14,394 | 15,644 | 8,858 | 13,197 | 73,018 |
| Dictionaries | `dict_pop_m` | 6,058 | 8,922 | 6,234 | 11,580 | 9,941 | 16,317 | 59,052 |
| Dictionaries | `dict_subscript` | 2,133 | 18,758 | 3,318 | 6,278 | 2,925 | 20,357 | 53,769 |
| Dictionaries | `type_dict` | 4,480 | 9,982 | 4,620 | 11,634 | 5,530 | 11,186 | 47,432 |
| Dictionaries | `dict_key_hash` | 5,760 | 9,440 | 4,608 | 9,152 | 5,648 | 10,512 | 45,120 |
| Dictionaries | `dict_pop` | 4,613 | 8,013 | 5,021 | 8,699 | 5,865 | 9,645 | 41,856 |
| Dictionaries | `dict_clone_into` | 4,916 | 7,923 | 4,446 | 8,430 | 5,029 | 9,476 | 40,220 |
| Dictionaries | `dict_setdefault_m` | 8,647 | 8,589 | 2,206 | 5,852 | 5,252 | 7,052 | 37,598 |
| Dictionaries | `resolved_dict_item` | 3,547 | 4,668 | 5,089 | 9,126 | 5,523 | 7,865 | 35,818 |
| Dictionaries | `DictView::DictView` | 3,307 | 8,370 | 3,624 | 6,642 | 4,417 | 7,209 | 33,569 |
| Dictionaries | `proxy_exact_dict` | 3,344 | 6,446 | 3,366 | 8,096 | 3,960 | 7,700 | 32,912 |
| Dictionaries | `dict_items_m` | 3,195 | 5,715 | 3,600 | 5,715 | 4,455 | 6,030 | 28,710 |
| Dictionaries | `Ref expose_dict<Instance>` | 684 | 3,491 | 653 | 4,619 | 8,313 | 7,629 | 25,389 |
| Dictionaries | `dict_new_m` | 1,202 | 5,324 | 2,318 | 5,804 | 1,879 | 7,821 | 24,348 |
| Signals and lines | `__libc_sigaction` | 3,414 | 3,414 | 3,414 | 3,414 | 3,414 | 3,414 | 20,484 |
| Signals and lines | `sigaction` | 1,308 | 1,308 | 1,308 | 1,308 | 1,308 | 1,308 | 7,848 |
| Signals and lines | `signals_fini` | 994 | 994 | 994 | 994 | 994 | 994 | 5,964 |
| Signals and lines | `_PyPegen_byte_offset_to_character_offset_line` | 0 | 1,968 | 0 | 0 | 0 | 0 | 1,968 |
| Signals and lines | `i_signals` | 311 | 311 | 311 | 311 | 311 | 311 | 1,866 |
| Signals and lines | `_GLOBAL__sub_I__ZN5bella10mod_signal11module_bodyEPNS_6ModuleE` | 0 | 386 | 0 | 0 | 0 | 0 | 386 |
| Signals and lines | `handle_signals` | 48 | 56 | 48 | 56 | 56 | 64 | 328 |
| Signals and lines | `__bsd_signal.part.0` | 54 | 54 | 54 | 54 | 54 | 54 | 324 |
| Signals and lines | `check_signals` | 28 | 92 | 28 | 32 | 32 | 36 | 248 |
| Signals and lines | `look_for_signals` | 28 | 35 | 28 | 35 | 35 | 42 | 203 |
| Signals and lines | `signals_init` | 33 | 33 | 33 | 33 | 33 | 33 | 198 |
| Signals and lines | `signal` | 20 | 20 | 20 | 20 | 20 | 20 | 120 |
| Signals and lines | `fill_signal` | 11 | 11 | 11 | 11 | 11 | 11 | 66 |
| Signals and lines | `look_for_signals_now` | 8 | 8 | 8 | 8 | 8 | 8 | 48 |
| Signals and lines | `_GLOBAL__sub_I__ZN5bella14prelude_signal11module_bodyEPNS_6ModuleE` | 4 | 4 | 4 | 4 | 4 | 4 | 24 |

### cli_easy_slugs by self

Generated by `.venv/bin/python val/w46/report.py`.

| Function | Self | Self % | Inclusive |
|---|---|---|---|
| `std::_Hash_bytes(void const*, unsigned long, unsigned long)` | 4,754,985 | 4.09% | 4,754,985 |
| `bella::detail::trial_deletion(std::vector<bella::Object*, std::allocator<bella::Object*> > const&, bella::detail::GcList&)` | 3,922,478 | 3.37% | 10,905,954 |
| `operator new[](unsigned long)` | 3,023,113 | 2.60% | 5,141,878 |
| `mi_free_small` | 2,568,931 | 2.21% | 2,609,814 |
| `bella::intern(std::basic_string_view<char, std::char_traits<char> >)` | 2,256,012 | 1.94% | 10,378,256 |
| `bella::detail::probe(bella::DictObject*, bella::Obj, long)` | 2,102,263 | 1.81% | 2,113,776 |
| `__memcpy_avx_unaligned_erms` | 2,085,630 | 1.79% | 2,085,630 |
| `bella::(anonymous namespace)::cpython_find(std::basic_string_view<char, std::char_traits<char> >, std::basic_string_view<char, std::char_traits<char> >)` | 2,046,858 | 1.76% | 2,229,571 |
| `bella::detail::insert_new(bella::DictObject*, bella::Obj, long, bella::Obj, unsigned long)` | 1,879,227 | 1.62% | 4,477,702 |
| `bella::detail::visit(bella::Obj, std::vector<bella::Object*, std::allocator<bella::Object*> >&)` | 1,865,055 | 1.60% | 1,870,100 |
| `bella::Ref::~Ref()` | 1,801,183 | 1.55% | 5,786,664 |
| `bella::decref(bella::Object*)` | 1,747,844 | 1.50% | 8,373,936 |
| `0x000000000001c050` | 1,700,648 | 1.46% | 1,700,648 |
| `__memcmp_avx2_movbe` | 1,629,104 | 1.40% | 1,629,104 |
| `bella::detail::rebuild(bella::DictObject*, unsigned long, bool)` | 1,510,252 | 1.30% | 2,097,043 |
| `bella::load_global(bella::Module*, bella::Layout*, unsigned long, bella::Str const*)` | 1,487,317 | 1.28% | 1,665,482 |
| `bella::invoke_moving(bella::Obj, std::initializer_list<bella::Obj>, unsigned long, bool)'2` | 1,442,799 | 1.24% | 487,316,236 |
| `std::__detail::_Hash_node_base* std::_Hashtable<std::basic_string_view<char, std::char_traits<char> >, std::pair<std::basic_string_view<char, std::char_traits<char> > const, std::unique_ptr<bella::Str, std::default_delete<bella::Str> > >, std::allocator<std::pair<std::basic_string_view<char, std::char_traits<char> > const, std::unique_ptr<bella::Str, std::default_delete<bella::Str> > > >, std::__detail::_Select1st, std::equal_to<std::basic_string_view<char, std::char_traits<char> > >, std::hash<std::basic_string_view<char, std::char_traits<char> > >, std::__detail::_Mod_range_hashing, std::__detail::_Default_ranged_hash, std::__detail::_Prime_rehash_policy, std::__detail::_Hashtable_traits<true, false, true> >::_M_find_before_node_tr<std::basic_string_view<char, std::char_traits<char> > >(unsigned long, std::basic_string_view<char, std::char_traits<char> > const&, unsigned long) const [clone .isra.0]` | 1,425,600 | 1.23% | 1,959,252 |
| `bella::invoke_other(bella::Obj, bella::Args)'2` | 1,423,287 | 1.22% | 208,851,325 |
| `bella::detail::list_append(bella::Object*, bella::detail::GcList&)` | 1,297,801 | 1.12% | 1,970,585 |
| `bella::bind(bella::PyFunction*, bella::Args, std::initializer_list<bella::Ref*>)` | 1,252,651 | 1.08% | 1,894,981 |
| `bella::Str::index()` | 1,191,786 | 1.03% | 1,192,072 |
| `__memset_avx2_unaligned_erms` | 1,116,539 | 0.96% | 1,116,539 |
| `bella::(anonymous namespace)::full_hash(bella::Obj)` | 1,066,578 | 0.92% | 2,738,145 |
| `_dl_lookup_symbol_x` | 1,050,544 | 0.90% | 2,206,339 |
| `bella::detail::each_plain_child<bella::detail::trial_deletion(std::vector<bella::Object*, std::allocator<bella::Object*> > const&, bella::detail::GcList&)::{lambda(bella::Object*)#2}&>(bella::Object*, bella::detail::trial_deletion(std::vector<bella::Object*, std::allocator<bella::Object*> > const&, bella::detail::GcList&)::{lambda(bella::Object*)#2}&)::{lambda(bella::Obj)#1}::operator()(bella::Obj) const` | 927,184 | 0.80% | 1,175,809 |
| `bella::(anonymous namespace)::type_new_builtin(bella::Obj, bella::Args)` | 876,908 | 0.75% | 11,530,000 |
| `bella::dict_set(bella::DictObject*, bella::Obj, bella::Obj)` | 874,904 | 0.75% | 6,908,836 |
| `bella::str_new(std::basic_string_view<char, std::char_traits<char> >)` | 861,054 | 0.74% | 2,442,514 |
| `do_lookup_x` | 838,947 | 0.72% | 1,155,795 |
| `bella::(anonymous namespace)::siphash13(unsigned long, unsigned long, unsigned char const*, unsigned long)` | 801,918 | 0.69% | 801,918 |
| `std::pair<std::__detail::_Node_iterator<std::pair<std::basic_string_view<char, std::char_traits<char> > const, std::unique_ptr<bella::Str, std::default_delete<bella::Str> > >, false, true>, bool> std::_Hashtable<std::basic_string_view<char, std::char_traits<char> >, std::pair<std::basic_string_view<char, std::char_traits<char> > const, std::unique_ptr<bella::Str, std::default_delete<bella::Str> > >, std::allocator<std::pair<std::basic_string_view<char, std::char_traits<char> > const, std::unique_ptr<bella::Str, std::default_delete<bella::Str> > > >, std::__detail::_Select1st, std::equal_to<std::basic_string_view<char, std::char_traits<char> > >, std::hash<std::basic_string_view<char, std::char_traits<char> > >, std::__detail::_Mod_range_hashing, std::__detail::_Default_ranged_hash, std::__detail::_Prime_rehash_policy, std::__detail::_Hashtable_traits<true, false, true> >::_M_emplace_uniq<std::basic_string_view<char, std::char_traits<char> >&, std::unique_ptr<bella::Str, std::default_delete<bella::Str> > >(std::basic_string_view<char, std::char_traits<char> >&, std::unique_ptr<bella::Str, std::default_delete<bella::Str> >&&)` | 777,446 | 0.67% | 2,069,943 |
| `bella::incref(bella::Obj)` | 774,933 | 0.67% | 774,933 |
| `__strlen_avx2` | 741,098 | 0.64% | 741,098 |
| `std::__cxx11::basic_string<char, std::char_traits<char>, std::allocator<char> >::basic_string(std::__cxx11::basic_string<char, std::char_traits<char>, std::allocator<char> >&&)` | 729,405 | 0.63% | 729,405 |
| `_mi_page_free_collect(mi_page_s*, bool)` | 698,533 | 0.60% | 712,217 |
| `bella::(anonymous namespace)::getattr_impl(bella::Obj, bella::Str const*, bool, bella::Site*)` | 698,463 | 0.60% | 6,353,809 |
| `bella::detail::children_of(bella::Object*, std::vector<bella::Object*, std::allocator<bella::Object*> >&)` | 691,463 | 0.59% | 5,852,046 |
| `std::__detail::_Hash_node_base* std::_Hashtable<std::basic_string_view<char, std::char_traits<char> >, std::pair<std::basic_string_view<char, std::char_traits<char> > const, unsigned long>, std::allocator<std::pair<std::basic_string_view<char, std::char_traits<char> > const, unsigned long> >, std::__detail::_Select1st, std::equal_to<std::basic_string_view<char, std::char_traits<char> > >, std::hash<std::basic_string_view<char, std::char_traits<char> > >, std::__detail::_Mod_range_hashing, std::__detail::_Default_ranged_hash, std::__detail::_Prime_rehash_policy, std::__detail::_Hashtable_traits<true, false, true> >::_M_find_before_node_tr<std::basic_string_view<char, std::char_traits<char> > >(unsigned long, std::basic_string_view<char, std::char_traits<char> > const&, unsigned long) const [clone .isra.0]` | 673,054 | 0.58% | 971,753 |
| `bella::dealloc(bella::Object*)` | 634,842 | 0.55% | 5,685,715 |

### cli_easy_slugs by inclusive

Generated by `.venv/bin/python val/w46/report.py`.

| Function | Self | Self % | Inclusive |
|---|---|---|---|
| `bella::invoke_moving(bella::Obj, std::initializer_list<bella::Obj>, unsigned long, bool)'2` | 1,442,799 | 1.24% | 487,316,236 |
| `(below main)` | 38 | 0.00% | 223,750,947 |
| `bella::invoke_other(bella::Obj, bella::Args)'2` | 1,423,287 | 1.22% | 208,851,325 |
| `bella::call_builtin(bella::Builtin*, bella::Obj, bella::Args)'2` | 555,093 | 0.48% | 171,215,725 |
| `bella::invoke_method_moving(bella::Obj, std::initializer_list<bella::Obj>, unsigned long, bool)'2` | 200,656 | 0.17% | 139,763,253 |
| `bella::import_level(bella::Obj, bella::Obj, bella::Obj, long)'2` | 16,033 | 0.01% | 135,815,619 |
| `bella::(anonymous namespace)::call_bootstrap(char const*, std::initializer_list<bella::Obj>)'2` | 5,055 | 0.00% | 135,223,177 |
| `bella::invoke_kw_moving(bella::Obj, std::initializer_list<bella::Obj>, std::initializer_list<bella::Str const*>, unsigned long, bool)'2` | 18,223 | 0.02% | 132,669,131 |
| `bella::invoke(bella::Obj, bella::Args)'2` | 108,046 | 0.09% | 132,186,854 |
| `bella::runtime_call(char const*, bella::Obj, bella::Module*, std::initializer_list<bella::Obj>, std::initializer_list<bella::Str const*>, std::initializer_list<bella::Obj>)'2` | 38,234 | 0.03% | 130,449,003 |
| `bella::prelude_bootstrap::f_find_and_load(bella::PyFunction*, bella::Args)'2` | 32,248 | 0.03% | 128,839,521 |
| `bella::import_name(bella::Obj, bella::Obj, bella::Obj, bella::Obj, bella::Module*, bella::Obj)'2` | 11,387 | 0.01% | 128,577,053 |
| `bella::import_module_level(bella::Obj, bella::Obj, bella::Obj, bella::Obj, long)'2` | 1,243 | 0.00% | 128,439,995 |
| `bella::prelude_bootstrap::f_find_and_load_unlocked(bella::PyFunction*, bella::Args)'2` | 39,600 | 0.03% | 128,096,856 |
| `bella::prelude_bootstrap::f_load_unlocked(bella::PyFunction*, bella::Args)'2` | 35,045 | 0.03% | 125,759,977 |
| `0x000000000001e740` | 23 | 0.00% | 116,252,894 |
| `__libc_start_main@@GLIBC_2.34` | 2,529 | 0.00% | 113,371,032 |
| `main` | 42 | 0.00% | 107,579,633 |
| `bella::run_main(int, char**, bella::Ref (*)(bella::Module*), char const*, char const*, std::initializer_list<bella::PreludeModule>, std::span<bella::ModuleEntry const, 18446744073709551615ul>)` | 18 | 0.00% | 107,579,282 |
| `bella::on_main_stack(int (*)(void*), void*)` | 133 | 0.00% | 107,579,264 |
| `bella::call_ex(bella::Obj, bella::Obj, bella::Obj, unsigned int)'2` | 31,652 | 0.03% | 107,460,330 |
| `swapcontext` | 54 | 0.00% | 107,335,661 |
| `bella::(anonymous namespace)::enter_main_stack(unsigned int, unsigned int)` | 20 | 0.00% | 107,335,607 |
| `bella::run_main(int, char**, bella::Ref (*)(bella::Module*), char const*, char const*, std::initializer_list<bella::PreludeModule>, std::span<bella::ModuleEntry const, 18446744073709551615ul>)::{lambda(void*)#1}::_FUN(void*)` | 14 | 0.00% | 107,334,452 |
| `bella::(anonymous namespace)::run_program(int, char**, bella::Ref (*)(bella::Module*), char const*, char const*, std::initializer_list<bella::PreludeModule>, std::span<bella::ModuleEntry const, 18446744073709551615ul>)` | 114,286 | 0.10% | 107,334,438 |
| `bella::i_bella_exec(bella::Obj, bella::Args)'2` | 3,579 | 0.00% | 106,657,384 |
| `bella::prelude_bootstrap::f_call_with_frames_removed(bella::PyFunction*, bella::Args)'2` | 15,180 | 0.01% | 97,352,056 |
| `bella::invoke_moving(bella::Obj, std::initializer_list<bella::Obj>, unsigned long, bool)` | 15,439 | 0.01% | 83,273,028 |
| `bella::invoke_other(bella::Obj, bella::Args)` | 147,479 | 0.13% | 79,206,951 |
| `bella::invoke(bella::Obj, bella::Args)` | 21,722 | 0.02% | 75,874,489 |
| `bella::call_builtin(bella::Builtin*, bella::Obj, bella::Args)` | 85,155 | 0.07% | 75,861,286 |
| `bella::prelude_bootstrap::f_LoaderBasics_exec_module(bella::PyFunction*, bella::Args)'2` | 5,865 | 0.01% | 73,749,575 |
| `bella::invoke_method_moving(bella::Obj, std::initializer_list<bella::Obj>, unsigned long, bool)` | 50,488 | 0.04% | 72,857,686 |
| `bella::m_main::module_body(bella::Module*)` | 988 | 0.00% | 69,773,623 |
| `bella::invoke_kw_moving(bella::Obj, std::initializer_list<bella::Obj>, std::initializer_list<bella::Str const*>, unsigned long, bool)` | 2,710 | 0.00% | 68,864,945 |
| `bella::import_level(bella::Obj, bella::Obj, bella::Obj, long)` | 2,619 | 0.00% | 68,486,063 |
| `bella::(anonymous namespace)::call_bootstrap(char const*, std::initializer_list<bella::Obj>)` | 866 | 0.00% | 68,448,053 |
| `bella::prelude_bootstrap::f_find_and_load(bella::PyFunction*, bella::Args)` | 6,985 | 0.01% | 68,437,357 |
| `bella::prelude_bootstrap::f_find_and_load_unlocked(bella::PyFunction*, bella::Args)` | 8,030 | 0.01% | 68,323,942 |
| `bella::import_module_level(bella::Obj, bella::Obj, bella::Obj, bella::Obj, long)` | 256 | 0.00% | 68,067,787 |

### cli_tricky_check by self

Generated by `.venv/bin/python val/w46/report.py`.

| Function | Self | Self % | Inclusive |
|---|---|---|---|
| `0x000000000001c050` | 13,624,268 | 5.25% | 13,624,268 |
| `std::_Hash_bytes(void const*, unsigned long, unsigned long)` | 6,765,955 | 2.61% | 6,765,955 |
| `operator new[](unsigned long)` | 5,215,820 | 2.01% | 8,025,656 |
| `bella::detail::trial_deletion(std::vector<bella::Object*, std::allocator<bella::Object*> > const&, bella::detail::GcList&)` | 5,156,388 | 1.99% | 14,501,669 |
| `bella::load_global(bella::Module*, bella::Layout*, unsigned long, bella::Str const*)` | 5,075,218 | 1.96% | 5,577,191 |
| `bella::decref(bella::Object*)` | 5,021,781 | 1.94% | 20,289,311 |
| `bella::Ref::~Ref()` | 4,988,872 | 1.92% | 14,817,631 |
| `mi_free_small` | 4,628,562 | 1.78% | 4,685,645 |
| `bella::invoke_moving(bella::Obj, std::initializer_list<bella::Obj>, unsigned long, bool)'2` | 4,404,565 | 1.70% | 1,339,456,762 |
| `bella::invoke_other(bella::Obj, bella::Args)'2` | 4,332,082 | 1.67% | 431,149,787 |
| `_Unwind_Find_FDE` | 4,226,900 | 1.63% | 6,450,104 |
| `0x000000000001e470` | 4,055,692 | 1.56% | 4,055,692 |
| `bella::bind(bella::PyFunction*, bella::Args, std::initializer_list<bella::Ref*>)` | 3,669,856 | 1.41% | 5,647,599 |
| `0x000000000001d4e0` | 3,605,630 | 1.39% | 24,852,084 |
| `bella::detail::probe(bella::DictObject*, bella::Obj, long)` | 3,362,151 | 1.30% | 3,397,180 |
| `bella::intern(std::basic_string_view<char, std::char_traits<char> >)` | 3,341,665 | 1.29% | 15,024,029 |
| `__memcpy_avx_unaligned_erms` | 3,325,071 | 1.28% | 3,325,071 |
| `bella::(anonymous namespace)::cpython_find(std::basic_string_view<char, std::char_traits<char> >, std::basic_string_view<char, std::char_traits<char> >)` | 3,183,519 | 1.23% | 3,470,185 |
| `__memcmp_avx2_movbe` | 2,596,162 | 1.00% | 2,596,162 |
| `bella::detail::insert_new(bella::DictObject*, bella::Obj, long, bella::Obj, unsigned long)` | 2,587,550 | 1.00% | 5,974,992 |
| `std::__detail::_Hash_node_base* std::_Hashtable<std::basic_string_view<char, std::char_traits<char> >, std::pair<std::basic_string_view<char, std::char_traits<char> > const, std::unique_ptr<bella::Str, std::default_delete<bella::Str> > >, std::allocator<std::pair<std::basic_string_view<char, std::char_traits<char> > const, std::unique_ptr<bella::Str, std::default_delete<bella::Str> > > >, std::__detail::_Select1st, std::equal_to<std::basic_string_view<char, std::char_traits<char> > >, std::hash<std::basic_string_view<char, std::char_traits<char> > >, std::__detail::_Mod_range_hashing, std::__detail::_Default_ranged_hash, std::__detail::_Prime_rehash_policy, std::__detail::_Hashtable_traits<true, false, true> >::_M_find_before_node_tr<std::basic_string_view<char, std::char_traits<char> > >(unsigned long, std::basic_string_view<char, std::char_traits<char> > const&, unsigned long) const [clone .isra.0]` | 2,440,530 | 0.94% | 3,355,481 |
| `bella::detail::visit(bella::Obj, std::vector<bella::Object*, std::allocator<bella::Object*> >&)` | 2,425,131 | 0.93% | 2,430,495 |
| `bella::incref(bella::Obj)` | 2,116,728 | 0.82% | 2,116,728 |
| `bella::detail::rebuild(bella::DictObject*, unsigned long, bool)` | 1,977,828 | 0.76% | 2,752,100 |
| `bella::detail::list_append(bella::Object*, bella::detail::GcList&)` | 1,932,242 | 0.74% | 2,963,258 |
| `bella::unpack(bella::Obj, std::span<bella::Ref, 18446744073709551615ul>, int)` | 1,838,928 | 0.71% | 3,208,488 |
| `bella::(anonymous namespace)::full_hash(bella::Obj)` | 1,814,391 | 0.70% | 4,314,780 |
| `__strlen_avx2` | 1,805,830 | 0.70% | 1,805,830 |
| `bella::(anonymous namespace)::getattr_impl(bella::Obj, bella::Str const*, bool, bella::Site*)` | 1,680,065 | 0.65% | 19,995,483 |
| `bella::call_builtin(bella::Builtin*, bella::Obj, bella::Args)'2` | 1,646,172 | 0.63% | 351,348,647 |
| `bella::dealloc(bella::Object*)` | 1,579,979 | 0.61% | 13,958,482 |
| `bella::type_of(bella::Obj)` | 1,574,771 | 0.61% | 1,654,576 |
| `bella::Str::index()` | 1,535,320 | 0.59% | 1,535,336 |
| `bella::type_lookup(bella::ClassObject*, bella::Str const*)` | 1,465,685 | 0.56% | 2,012,743 |
| `bella::decref(bella::Obj)` | 1,377,167 | 0.53% | 13,807,387 |
| `__memset_avx2_unaligned_erms` | 1,366,484 | 0.53% | 1,366,484 |
| `bella::tuple_new(std::initializer_list<bella::Obj>)` | 1,335,042 | 0.51% | 2,308,579 |
| `bella::(anonymous namespace)::sre_ucs1_match(bella::(anonymous namespace)::SRE_STATE*, unsigned int const*, int)` | 1,321,791 | 0.51% | 1,991,419 |
| `bella::detail::possible_root(bella::Object*)` | 1,271,099 | 0.49% | 1,526,005 |
| `bella::detail::each_plain_child<bella::detail::trial_deletion(std::vector<bella::Object*, std::allocator<bella::Object*> > const&, bella::detail::GcList&)::{lambda(bella::Object*)#2}&>(bella::Object*, bella::detail::trial_deletion(std::vector<bella::Object*, std::allocator<bella::Object*> > const&, bella::detail::GcList&)::{lambda(bella::Object*)#2}&)::{lambda(bella::Obj)#1}::operator()(bella::Obj) const` | 1,260,155 | 0.49% | 1,591,200 |

### cli_tricky_check by inclusive

Generated by `.venv/bin/python val/w46/report.py`.

| Function | Self | Self % | Inclusive |
|---|---|---|---|
| `bella::invoke_moving(bella::Obj, std::initializer_list<bella::Obj>, unsigned long, bool)'2` | 4,404,565 | 1.70% | 1,339,456,762 |
| `(below main)` | 38 | 0.00% | 510,110,159 |
| `bella::invoke_other(bella::Obj, bella::Args)'2` | 4,332,082 | 1.67% | 431,149,787 |
| `bella::invoke(bella::Obj, bella::Args)'2` | 461,674 | 0.18% | 378,991,971 |
| `bella::call_builtin(bella::Builtin*, bella::Obj, bella::Args)'2` | 1,646,172 | 0.63% | 351,348,647 |
| `bella::invoke_method_moving(bella::Obj, std::initializer_list<bella::Obj>, unsigned long, bool)'2` | 992,386 | 0.38% | 304,760,569 |
| `0x000000000001e740` | 23 | 0.00% | 259,481,404 |
| `bella::invoke_kw_moving(bella::Obj, std::initializer_list<bella::Obj>, std::initializer_list<bella::Str const*>, unsigned long, bool)'2` | 40,204 | 0.02% | 258,503,369 |
| `__libc_start_main@@GLIBC_2.34` | 2,583 | 0.00% | 256,599,601 |
| `bella::import_level(bella::Obj, bella::Obj, bella::Obj, long)'2` | 23,530 | 0.01% | 252,214,441 |
| `bella::(anonymous namespace)::call_bootstrap(char const*, std::initializer_list<bella::Obj>)'2` | 5,549 | 0.00% | 251,352,165 |
| `main` | 42 | 0.00% | 250,246,007 |
| `bella::run_main(int, char**, bella::Ref (*)(bella::Module*), char const*, char const*, std::initializer_list<bella::PreludeModule>, std::span<bella::ModuleEntry const, 18446744073709551615ul>)` | 18 | 0.00% | 250,245,652 |
| `bella::on_main_stack(int (*)(void*), void*)` | 133 | 0.00% | 250,245,634 |
| `swapcontext` | 54 | 0.00% | 249,996,052 |
| `bella::(anonymous namespace)::enter_main_stack(unsigned int, unsigned int)` | 20 | 0.00% | 249,995,998 |
| `bella::run_main(int, char**, bella::Ref (*)(bella::Module*), char const*, char const*, std::initializer_list<bella::PreludeModule>, std::span<bella::ModuleEntry const, 18446744073709551615ul>)::{lambda(void*)#1}::_FUN(void*)` | 14 | 0.00% | 249,994,843 |
| `bella::(anonymous namespace)::run_program(int, char**, bella::Ref (*)(bella::Module*), char const*, char const*, std::initializer_list<bella::PreludeModule>, std::span<bella::ModuleEntry const, 18446744073709551615ul>)` | 114,234 | 0.04% | 249,994,829 |
| `bella::runtime_call(char const*, bella::Obj, bella::Module*, std::initializer_list<bella::Obj>, std::initializer_list<bella::Str const*>, std::initializer_list<bella::Obj>)'2` | 64,842 | 0.02% | 246,043,876 |
| `bella::prelude_bootstrap::f_find_and_load(bella::PyFunction*, bella::Args)'2` | 34,818 | 0.01% | 245,035,789 |
| `bella::prelude_bootstrap::f_find_and_load_unlocked(bella::PyFunction*, bella::Args)'2` | 41,501 | 0.02% | 244,262,849 |
| `bella::import_name(bella::Obj, bella::Obj, bella::Obj, bella::Obj, bella::Module*, bella::Obj)'2` | 17,153 | 0.01% | 244,170,688 |
| `bella::import_module_level(bella::Obj, bella::Obj, bella::Obj, bella::Obj, long)'2` | 1,856 | 0.00% | 244,079,671 |
| `bella::call_ex(bella::Obj, bella::Obj, bella::Obj, unsigned int)'2` | 69,140 | 0.03% | 242,750,347 |
| `bella::prelude_bootstrap::f_load_unlocked(bella::PyFunction*, bella::Args)'2` | 48,900 | 0.02% | 242,196,221 |
| `bella::prelude_bootstrap::f_call_with_frames_removed(bella::PyFunction*, bella::Args)'2` | 19,090 | 0.01% | 221,012,813 |
| `bella::invoke_moving(bella::Obj, std::initializer_list<bella::Obj>, unsigned long, bool)` | 15,321 | 0.01% | 220,503,038 |
| `bella::i_bella_exec(bella::Obj, bella::Args)'2` | 5,839 | 0.00% | 213,905,882 |
| `bella::invoke(bella::Obj, bella::Args)` | 24,102 | 0.01% | 210,207,429 |
| `bella::invoke_other(bella::Obj, bella::Args)` | 350,990 | 0.14% | 209,367,848 |
| `bella::invoke_method_moving(bella::Obj, std::initializer_list<bella::Obj>, unsigned long, bool)` | 40,147 | 0.02% | 208,957,350 |
| `bella::m_main::module_body(bella::Module*)` | 965 | 0.00% | 206,970,109 |
| `bella::call_builtin(bella::Builtin*, bella::Obj, bella::Args)` | 236,133 | 0.09% | 203,358,750 |
| `bella::prelude_bootstrap::f_LoaderBasics_exec_module(bella::PyFunction*, bella::Args)'2` | 10,695 | 0.00% | 188,812,975 |
| `bella::call_ex(bella::Obj, bella::Obj, bella::Obj, unsigned int)` | 42,491 | 0.02% | 175,868,410 |
| `bella::import_level(bella::Obj, bella::Obj, bella::Obj, long)` | 2,167 | 0.00% | 170,316,478 |
| `bella::(anonymous namespace)::call_bootstrap(char const*, std::initializer_list<bella::Obj>)` | 736 | 0.00% | 170,284,637 |
| `bella::prelude_bootstrap::f_find_and_load(bella::PyFunction*, bella::Args)` | 5,825 | 0.00% | 170,275,320 |
| `bella::invoke_kw_moving(bella::Obj, std::initializer_list<bella::Obj>, std::initializer_list<bella::Str const*>, unsigned long, bool)` | 1,978 | 0.00% | 170,274,054 |
| `bella::prelude_bootstrap::f_find_and_load_unlocked(bella::PyFunction*, bella::Args)` | 6,846 | 0.00% | 170,178,842 |

### data_easy_sales by self

Generated by `.venv/bin/python val/w46/report.py`.

| Function | Self | Self % | Inclusive |
|---|---|---|---|
| `std::_Hash_bytes(void const*, unsigned long, unsigned long)` | 5,194,048 | 3.45% | 5,194,048 |
| `bella::detail::trial_deletion(std::vector<bella::Object*, std::allocator<bella::Object*> > const&, bella::detail::GcList&)` | 4,593,459 | 3.06% | 12,375,198 |
| `operator new[](unsigned long)` | 3,615,075 | 2.40% | 5,914,071 |
| `0x000000000001c050` | 3,364,390 | 2.24% | 3,364,390 |
| `mi_free_small` | 3,039,687 | 2.02% | 3,079,781 |
| `bella::Ref::~Ref()` | 2,661,759 | 1.77% | 7,890,819 |
| `bella::decref(bella::Object*)` | 2,591,656 | 1.72% | 11,049,515 |
| `bella::load_global(bella::Module*, bella::Layout*, unsigned long, bella::Str const*)` | 2,525,438 | 1.68% | 2,720,936 |
| `bella::(anonymous namespace)::cpython_find(std::basic_string_view<char, std::char_traits<char> >, std::basic_string_view<char, std::char_traits<char> >)` | 2,447,448 | 1.63% | 2,659,422 |
| `bella::intern(std::basic_string_view<char, std::char_traits<char> >)` | 2,439,014 | 1.62% | 11,076,400 |
| `__memcpy_avx_unaligned_erms` | 2,321,760 | 1.54% | 2,321,760 |
| `bella::detail::probe(bella::DictObject*, bella::Obj, long)` | 2,287,621 | 1.52% | 2,310,323 |
| `bella::detail::visit(bella::Obj, std::vector<bella::Object*, std::allocator<bella::Object*> >&)` | 2,172,379 | 1.44% | 2,177,536 |
| `bella::invoke_moving(bella::Obj, std::initializer_list<bella::Obj>, unsigned long, bool)'2` | 2,165,323 | 1.44% | 656,530,522 |
| `bella::invoke_other(bella::Obj, bella::Args)'2` | 2,108,814 | 1.40% | 230,172,196 |
| `__memcmp_avx2_movbe` | 1,938,056 | 1.29% | 1,938,056 |
| `bella::detail::insert_new(bella::DictObject*, bella::Obj, long, bella::Obj, unsigned long)` | 1,887,290 | 1.26% | 4,499,988 |
| `bella::bind(bella::PyFunction*, bella::Args, std::initializer_list<bella::Ref*>)` | 1,802,552 | 1.20% | 2,633,034 |
| `std::__detail::_Hash_node_base* std::_Hashtable<std::basic_string_view<char, std::char_traits<char> >, std::pair<std::basic_string_view<char, std::char_traits<char> > const, std::unique_ptr<bella::Str, std::default_delete<bella::Str> > >, std::allocator<std::pair<std::basic_string_view<char, std::char_traits<char> > const, std::unique_ptr<bella::Str, std::default_delete<bella::Str> > > >, std::__detail::_Select1st, std::equal_to<std::basic_string_view<char, std::char_traits<char> > >, std::hash<std::basic_string_view<char, std::char_traits<char> > >, std::__detail::_Mod_range_hashing, std::__detail::_Default_ranged_hash, std::__detail::_Prime_rehash_policy, std::__detail::_Hashtable_traits<true, false, true> >::_M_find_before_node_tr<std::basic_string_view<char, std::char_traits<char> > >(unsigned long, std::basic_string_view<char, std::char_traits<char> > const&, unsigned long) const [clone .isra.0]` | 1,630,347 | 1.08% | 2,260,321 |
| `bella::detail::rebuild(bella::DictObject*, unsigned long, bool)` | 1,514,387 | 1.01% | 2,084,019 |
| `bella::Str::index()` | 1,441,850 | 0.96% | 1,442,156 |
| `bella::detail::list_append(bella::Object*, bella::detail::GcList&)` | 1,292,532 | 0.86% | 1,857,583 |
| `bella::(anonymous namespace)::full_hash(bella::Obj)` | 1,234,479 | 0.82% | 3,438,873 |
| `__memset_avx2_unaligned_erms` | 1,138,368 | 0.76% | 1,138,368 |
| `bella::incref(bella::Obj)` | 1,135,246 | 0.76% | 1,135,246 |
| `bella::str_new(std::basic_string_view<char, std::char_traits<char> >)` | 1,094,466 | 0.73% | 3,240,472 |
| `_dl_lookup_symbol_x` | 1,052,668 | 0.70% | 2,214,382 |
| `__strlen_avx2` | 1,024,431 | 0.68% | 1,024,431 |
| `_Unwind_Find_FDE` | 994,960 | 0.66% | 1,533,715 |
| `bella::(anonymous namespace)::type_new_builtin(bella::Obj, bella::Args)` | 987,545 | 0.66% | 12,883,531 |
| `0x000000000001e470` | 969,927 | 0.65% | 969,927 |
| `bella::dict_set(bella::DictObject*, bella::Obj, bella::Obj)` | 929,659 | 0.62% | 7,266,739 |
| `bella::detail::each_plain_child<bella::detail::trial_deletion(std::vector<bella::Object*, std::allocator<bella::Object*> > const&, bella::detail::GcList&)::{lambda(bella::Object*)#2}&>(bella::Object*, bella::detail::trial_deletion(std::vector<bella::Object*, std::allocator<bella::Object*> > const&, bella::detail::GcList&)::{lambda(bella::Object*)#2}&)::{lambda(bella::Obj)#1}::operator()(bella::Obj) const` | 923,237 | 0.61% | 1,256,798 |
| `bella::(anonymous namespace)::getattr_impl(bella::Obj, bella::Str const*, bool, bella::Site*)` | 901,810 | 0.60% | 12,414,618 |
| `0x000000000001d4e0` | 869,673 | 0.58% | 6,052,916 |
| `bella::call_builtin(bella::Builtin*, bella::Obj, bella::Args)'2` | 858,490 | 0.57% | 189,095,572 |
| `do_lookup_x` | 842,991 | 0.56% | 1,161,714 |
| `bella::dealloc(bella::Object*)` | 825,016 | 0.55% | 7,244,482 |
| `bella::decref(bella::Obj)` | 822,207 | 0.55% | 7,793,601 |
| `bella::(anonymous namespace)::siphash13(unsigned long, unsigned long, unsigned char const*, unsigned long)` | 812,499 | 0.54% | 812,499 |

### data_easy_sales by inclusive

Generated by `.venv/bin/python val/w46/report.py`.

| Function | Self | Self % | Inclusive |
|---|---|---|---|
| `bella::invoke_moving(bella::Obj, std::initializer_list<bella::Obj>, unsigned long, bool)'2` | 2,165,323 | 1.44% | 656,530,522 |
| `(below main)` | 38 | 0.00% | 291,682,645 |
| `bella::invoke_other(bella::Obj, bella::Args)'2` | 2,108,814 | 1.40% | 230,172,196 |
| `bella::call_builtin(bella::Builtin*, bella::Obj, bella::Args)'2` | 858,490 | 0.57% | 189,095,572 |
| `0x000000000001e740` | 23 | 0.00% | 150,342,874 |
| `__libc_start_main@@GLIBC_2.34` | 2,781 | 0.00% | 147,461,076 |
| `bella::invoke_method_moving(bella::Obj, std::initializer_list<bella::Obj>, unsigned long, bool)'2` | 373,554 | 0.25% | 144,862,881 |
| `bella::invoke(bella::Obj, bella::Args)'2` | 204,074 | 0.14% | 144,711,563 |
| `main` | 42 | 0.00% | 141,242,745 |
| `bella::run_main(int, char**, bella::Ref (*)(bella::Module*), char const*, char const*, std::initializer_list<bella::PreludeModule>, std::span<bella::ModuleEntry const, 18446744073709551615ul>)` | 18 | 0.00% | 141,242,280 |
| `bella::on_main_stack(int (*)(void*), void*)` | 133 | 0.00% | 141,242,262 |
| `swapcontext` | 54 | 0.00% | 140,991,379 |
| `bella::(anonymous namespace)::enter_main_stack(unsigned int, unsigned int)` | 20 | 0.00% | 140,991,325 |
| `bella::run_main(int, char**, bella::Ref (*)(bella::Module*), char const*, char const*, std::initializer_list<bella::PreludeModule>, std::span<bella::ModuleEntry const, 18446744073709551615ul>)::{lambda(void*)#1}::_FUN(void*)` | 14 | 0.00% | 140,990,170 |
| `bella::(anonymous namespace)::run_program(int, char**, bella::Ref (*)(bella::Module*), char const*, char const*, std::initializer_list<bella::PreludeModule>, std::span<bella::ModuleEntry const, 18446744073709551615ul>)` | 114,240 | 0.08% | 140,990,156 |
| `bella::import_level(bella::Obj, bella::Obj, bella::Obj, long)'2` | 20,278 | 0.01% | 133,856,566 |
| `bella::(anonymous namespace)::call_bootstrap(char const*, std::initializer_list<bella::Obj>)'2` | 5,679 | 0.00% | 133,085,368 |
| `bella::invoke_kw_moving(bella::Obj, std::initializer_list<bella::Obj>, std::initializer_list<bella::Str const*>, unsigned long, bool)'2` | 21,481 | 0.01% | 130,622,879 |
| `bella::prelude_bootstrap::f_find_and_load(bella::PyFunction*, bella::Args)'2` | 36,948 | 0.02% | 126,684,117 |
| `bella::prelude_bootstrap::f_find_and_load_unlocked(bella::PyFunction*, bella::Args)'2` | 45,161 | 0.03% | 125,904,056 |
| `bella::runtime_call(char const*, bella::Obj, bella::Module*, std::initializer_list<bella::Obj>, std::initializer_list<bella::Str const*>, std::initializer_list<bella::Obj>)'2` | 51,792 | 0.03% | 124,988,719 |
| `bella::prelude_bootstrap::f_load_unlocked(bella::PyFunction*, bella::Args)'2` | 44,010 | 0.03% | 123,352,588 |
| `bella::import_name(bella::Obj, bella::Obj, bella::Obj, bella::Obj, bella::Module*, bella::Obj)'2` | 14,556 | 0.01% | 123,063,845 |
| `bella::import_module_level(bella::Obj, bella::Obj, bella::Obj, bella::Obj, long)'2` | 1,518 | 0.00% | 122,856,351 |
| `bella::invoke_moving(bella::Obj, std::initializer_list<bella::Obj>, unsigned long, bool)` | 19,222 | 0.01% | 115,084,027 |
| `bella::invoke_other(bella::Obj, bella::Args)` | 139,363 | 0.09% | 111,857,400 |
| `bella::call_builtin(bella::Builtin*, bella::Obj, bella::Args)` | 71,807 | 0.05% | 111,071,610 |
| `bella::invoke(bella::Obj, bella::Args)` | 23,094 | 0.02% | 108,864,627 |
| `bella::m_main::module_body(bella::Module*)` | 1,511 | 0.00% | 101,645,758 |
| `bella::invoke_method_moving(bella::Obj, std::initializer_list<bella::Obj>, unsigned long, bool)` | 94,855 | 0.06% | 99,793,339 |
| `bella::invoke_kw_moving(bella::Obj, std::initializer_list<bella::Obj>, std::initializer_list<bella::Str const*>, unsigned long, bool)` | 2,170 | 0.00% | 98,160,411 |
| `bella::import_level(bella::Obj, bella::Obj, bella::Obj, long)` | 2,970 | 0.00% | 98,127,968 |
| `bella::(anonymous namespace)::call_bootstrap(char const*, std::initializer_list<bella::Obj>)` | 1,321 | 0.00% | 98,085,058 |
| `bella::prelude_bootstrap::f_find_and_load(bella::PyFunction*, bella::Args)` | 10,465 | 0.01% | 98,065,613 |
| `bella::prelude_bootstrap::f_find_and_load_unlocked(bella::PyFunction*, bella::Args)` | 13,418 | 0.01% | 97,885,503 |
| `bella::prelude_bootstrap::f_load_unlocked(bella::PyFunction*, bella::Args)` | 14,726 | 0.01% | 97,212,468 |
| `bella::import_module_level(bella::Obj, bella::Obj, bella::Obj, bella::Obj, long)` | 320 | 0.00% | 97,104,760 |
| `bella::call_ex(bella::Obj, bella::Obj, bella::Obj, unsigned int)` | 4,620 | 0.00% | 96,522,949 |
| `bella::prelude_bootstrap::f_call_with_frames_removed(bella::PyFunction*, bella::Args)` | 5,290 | 0.00% | 96,500,776 |
| `bella::runtime_call(char const*, bella::Obj, bella::Module*, std::initializer_list<bella::Obj>, std::initializer_list<bella::Str const*>, std::initializer_list<bella::Obj>)` | 7,921 | 0.01% | 95,582,263 |

### data_tricky_toml by self

Generated by `.venv/bin/python val/w46/report.py`.

| Function | Self | Self % | Inclusive |
|---|---|---|---|
| `std::_Hash_bytes(void const*, unsigned long, unsigned long)` | 6,758,475 | 2.94% | 6,758,475 |
| `bella::detail::trial_deletion(std::vector<bella::Object*, std::allocator<bella::Object*> > const&, bella::detail::GcList&)` | 6,147,709 | 2.67% | 18,146,646 |
| `0x000000000001c050` | 5,590,219 | 2.43% | 5,590,219 |
| `operator new[](unsigned long)` | 5,153,689 | 2.24% | 8,226,044 |
| `mi_free_small` | 4,551,146 | 1.98% | 4,615,448 |
| `bella::decref(bella::Object*)` | 4,131,211 | 1.80% | 18,524,204 |
| `bella::Ref::~Ref()` | 4,102,020 | 1.78% | 12,853,686 |
| `bella::invoke_moving(bella::Obj, std::initializer_list<bella::Obj>, unsigned long, bool)'2` | 3,803,614 | 1.65% | 1,507,023,863 |
| `bella::invoke_other(bella::Obj, bella::Args)'2` | 3,782,903 | 1.64% | 623,577,121 |
| `bella::load_global(bella::Module*, bella::Layout*, unsigned long, bella::Str const*)` | 3,761,413 | 1.64% | 15,690,139 |
| `__memcpy_avx_unaligned_erms` | 3,595,899 | 1.56% | 3,595,899 |
| `bella::(anonymous namespace)::cpython_find(std::basic_string_view<char, std::char_traits<char> >, std::basic_string_view<char, std::char_traits<char> >)` | 3,541,026 | 1.54% | 3,870,297 |
| `bella::detail::probe(bella::DictObject*, bella::Obj, long)` | 3,431,490 | 1.49% | 3,676,444 |
| `bella::intern(std::basic_string_view<char, std::char_traits<char> >)` | 3,341,426 | 1.45% | 14,881,123 |
| `bella::bind(bella::PyFunction*, bella::Args, std::initializer_list<bella::Ref*>)` | 3,246,222 | 1.41% | 4,727,913 |
| `bella::detail::visit(bella::Obj, std::vector<bella::Object*, std::allocator<bella::Object*> >&)` | 3,120,599 | 1.36% | 3,125,750 |
| `bella::detail::list_append(bella::Object*, bella::detail::GcList&)` | 2,709,864 | 1.18% | 4,115,835 |
| `__memcmp_avx2_movbe` | 2,667,167 | 1.16% | 2,667,167 |
| `bella::detail::insert_new(bella::DictObject*, bella::Obj, long, bella::Obj, unsigned long)` | 2,579,717 | 1.12% | 5,881,691 |
| `std::__detail::_Hash_node_base* std::_Hashtable<std::basic_string_view<char, std::char_traits<char> >, std::pair<std::basic_string_view<char, std::char_traits<char> > const, std::unique_ptr<bella::Str, std::default_delete<bella::Str> > >, std::allocator<std::pair<std::basic_string_view<char, std::char_traits<char> > const, std::unique_ptr<bella::Str, std::default_delete<bella::Str> > > >, std::__detail::_Select1st, std::equal_to<std::basic_string_view<char, std::char_traits<char> > >, std::hash<std::basic_string_view<char, std::char_traits<char> > >, std::__detail::_Mod_range_hashing, std::__detail::_Default_ranged_hash, std::__detail::_Prime_rehash_policy, std::__detail::_Hashtable_traits<true, false, true> >::_M_find_before_node_tr<std::basic_string_view<char, std::char_traits<char> > >(unsigned long, std::basic_string_view<char, std::char_traits<char> > const&, unsigned long) const [clone .isra.0]` | 2,477,540 | 1.08% | 3,434,914 |
| `bella::type_lookup_slow(bella::ClassObject const*, bella::Str const*)` | 2,453,978 | 1.07% | 2,474,678 |
| `bella::(anonymous namespace)::getattr_impl(bella::Obj, bella::Str const*, bool, bella::Site*)` | 2,012,982 | 0.88% | 22,040,398 |
| `bella::detail::rebuild(bella::DictObject*, unsigned long, bool)` | 1,944,753 | 0.85% | 2,679,838 |
| `bella::(anonymous namespace)::full_hash(bella::Obj)` | 1,931,624 | 0.84% | 4,530,264 |
| `bella::incref(bella::Obj)` | 1,830,093 | 0.80% | 1,830,093 |
| `_Unwind_Find_FDE` | 1,712,318 | 0.74% | 2,607,025 |
| `bella::Str::index()` | 1,640,484 | 0.71% | 1,640,500 |
| `0x000000000001e470` | 1,599,023 | 0.70% | 1,599,023 |
| `bella::(anonymous namespace)::type_new_builtin(bella::Obj, bella::Args)` | 1,534,949 | 0.67% | 27,465,113 |
| `bella::call_builtin(bella::Builtin*, bella::Obj, bella::Args)'2` | 1,525,545 | 0.66% | 549,359,447 |
| `bella::type_lookup(bella::ClassObject*, bella::Str const*)` | 1,511,873 | 0.66% | 2,627,246 |
| `__strlen_avx2` | 1,508,726 | 0.66% | 1,508,726 |
| `bella::type_of(bella::Obj)` | 1,460,097 | 0.63% | 1,500,312 |
| `0x000000000001d4e0` | 1,441,615 | 0.63% | 10,103,985 |
| `__memset_avx2_unaligned_erms` | 1,383,464 | 0.60% | 1,383,464 |
| `bella::dealloc(bella::Object*)` | 1,370,800 | 0.60% | 12,932,728 |
| `bella::str_new(std::basic_string_view<char, std::char_traits<char> >)` | 1,366,606 | 0.59% | 3,881,883 |
| `bella::detail::each_plain_child<bella::detail::trial_deletion(std::vector<bella::Object*, std::allocator<bella::Object*> > const&, bella::detail::GcList&)::{lambda(bella::Object*)#2}&>(bella::Object*, bella::detail::trial_deletion(std::vector<bella::Object*, std::allocator<bella::Object*> > const&, bella::detail::GcList&)::{lambda(bella::Object*)#2}&)::{lambda(bella::Obj)#1}::operator()(bella::Obj) const` | 1,331,854 | 0.58% | 1,677,804 |
| `bella::detail::unlist(bella::Object*)` | 1,286,733 | 0.56% | 2,255,300 |
| `bella::decref(bella::Obj)` | 1,270,765 | 0.55% | 12,771,522 |

### data_tricky_toml by inclusive

Generated by `.venv/bin/python val/w46/report.py`.

| Function | Self | Self % | Inclusive |
|---|---|---|---|
| `bella::invoke_moving(bella::Obj, std::initializer_list<bella::Obj>, unsigned long, bool)'2` | 3,803,614 | 1.65% | 1,507,023,863 |
| `bella::invoke_other(bella::Obj, bella::Args)'2` | 3,782,903 | 1.64% | 623,577,121 |
| `bella::invoke(bella::Obj, bella::Args)'2` | 418,135 | 0.18% | 551,639,584 |
| `bella::call_builtin(bella::Builtin*, bella::Obj, bella::Args)'2` | 1,525,545 | 0.66% | 549,359,447 |
| `bella::invoke_method_moving(bella::Obj, std::initializer_list<bella::Obj>, unsigned long, bool)'2` | 801,562 | 0.35% | 530,129,647 |
| `bella::invoke_kw_moving(bella::Obj, std::initializer_list<bella::Obj>, std::initializer_list<bella::Str const*>, unsigned long, bool)'2` | 32,888 | 0.01% | 483,027,902 |
| `bella::import_level(bella::Obj, bella::Obj, bella::Obj, long)'2` | 44,963 | 0.02% | 457,792,316 |
| `bella::call_ex(bella::Obj, bella::Obj, bella::Obj, unsigned int)'2` | 101,695 | 0.04% | 456,622,336 |
| `bella::(anonymous namespace)::call_bootstrap(char const*, std::initializer_list<bella::Obj>)'2` | 9,644 | 0.00% | 455,148,924 |
| `(below main)` | 38 | 0.00% | 450,878,229 |
| `bella::prelude_bootstrap::f_find_and_load(bella::PyFunction*, bella::Args)'2` | 49,128 | 0.02% | 448,756,874 |
| `bella::prelude_bootstrap::f_find_and_load_unlocked(bella::PyFunction*, bella::Args)'2` | 67,373 | 0.03% | 447,491,857 |
| `bella::prelude_bootstrap::f_load_unlocked(bella::PyFunction*, bella::Args)'2` | 61,125 | 0.03% | 444,126,003 |
| `bella::runtime_call(char const*, bella::Obj, bella::Module*, std::initializer_list<bella::Obj>, std::initializer_list<bella::Str const*>, std::initializer_list<bella::Obj>)'2` | 100,402 | 0.04% | 440,724,233 |
| `bella::import_name(bella::Obj, bella::Obj, bella::Obj, bella::Obj, bella::Module*, bella::Obj)'2` | 32,704 | 0.01% | 438,447,182 |
| `bella::import_module_level(bella::Obj, bella::Obj, bella::Obj, bella::Obj, long)'2` | 3,470 | 0.00% | 438,204,567 |
| `bella::i_bella_exec(bella::Obj, bella::Args)'2` | 7,475 | 0.00% | 411,907,356 |
| `bella::prelude_bootstrap::f_call_with_frames_removed(bella::PyFunction*, bella::Args)'2` | 28,060 | 0.01% | 403,810,958 |
| `bella::prelude_bootstrap::f_LoaderBasics_exec_module(bella::PyFunction*, bella::Args)'2` | 14,490 | 0.01% | 368,277,567 |
| `0x000000000001e740` | 23 | 0.00% | 230,029,310 |
| `__libc_start_main@@GLIBC_2.34` | 2,799 | 0.00% | 227,147,430 |
| `main` | 44 | 0.00% | 220,315,863 |
| `bella::run_main(int, char**, bella::Ref (*)(bella::Module*), char const*, char const*, std::initializer_list<bella::PreludeModule>, std::span<bella::ModuleEntry const, 18446744073709551615ul>)` | 18 | 0.00% | 220,315,506 |
| `bella::on_main_stack(int (*)(void*), void*)` | 133 | 0.00% | 220,315,488 |
| `swapcontext` | 54 | 0.00% | 220,061,029 |
| `bella::(anonymous namespace)::enter_main_stack(unsigned int, unsigned int)` | 20 | 0.00% | 220,060,975 |
| `bella::run_main(int, char**, bella::Ref (*)(bella::Module*), char const*, char const*, std::initializer_list<bella::PreludeModule>, std::span<bella::ModuleEntry const, 18446744073709551615ul>)::{lambda(void*)#1}::_FUN(void*)` | 14 | 0.00% | 220,059,820 |
| `bella::(anonymous namespace)::run_program(int, char**, bella::Ref (*)(bella::Module*), char const*, char const*, std::initializer_list<bella::PreludeModule>, std::span<bella::ModuleEntry const, 18446744073709551615ul>)` | 114,206 | 0.05% | 220,059,806 |
| `bella::invoke_moving(bella::Obj, std::initializer_list<bella::Obj>, unsigned long, bool)` | 15,321 | 0.01% | 181,405,824 |
| `bella::invoke_method_moving(bella::Obj, std::initializer_list<bella::Obj>, unsigned long, bool)` | 32,148 | 0.01% | 171,354,384 |
| `bella::invoke_other(bella::Obj, bella::Args)` | 378,510 | 0.16% | 171,095,511 |
| `bella::invoke(bella::Obj, bella::Args)` | 58,585 | 0.03% | 168,892,368 |
| `bella::m_main::module_body(bella::Module*)` | 1,013 | 0.00% | 167,864,101 |
| `bella::call_builtin(bella::Builtin*, bella::Obj, bella::Args)` | 212,164 | 0.09% | 167,656,394 |
| `bella::invoke_kw_moving(bella::Obj, std::initializer_list<bella::Obj>, std::initializer_list<bella::Str const*>, unsigned long, bool)` | 4,241 | 0.00% | 152,570,001 |
| `bella::import_level(bella::Obj, bella::Obj, bella::Obj, long)` | 2,187 | 0.00% | 151,349,986 |
| `bella::(anonymous namespace)::call_bootstrap(char const*, std::initializer_list<bella::Obj>)` | 736 | 0.00% | 151,314,071 |
| `bella::prelude_bootstrap::f_find_and_load(bella::PyFunction*, bella::Args)` | 5,825 | 0.00% | 151,304,810 |
| `bella::prelude_bootstrap::f_find_and_load_unlocked(bella::PyFunction*, bella::Args)` | 6,846 | 0.00% | 151,208,712 |
| `bella::import_module_level(bella::Obj, bella::Obj, bella::Obj, bella::Obj, long)` | 216 | 0.00% | 150,929,616 |

### service_easy_tokens by self

Generated by `.venv/bin/python val/w46/report.py`.

| Function | Self | Self % | Inclusive |
|---|---|---|---|
| `std::_Hash_bytes(void const*, unsigned long, unsigned long)` | 5,478,846 | 3.59% | 5,478,846 |
| `bella::detail::trial_deletion(std::vector<bella::Object*, std::allocator<bella::Object*> > const&, bella::detail::GcList&)` | 4,649,721 | 3.05% | 13,184,548 |
| `operator new[](unsigned long)` | 3,772,874 | 2.47% | 6,233,492 |
| `mi_free_small` | 3,212,623 | 2.10% | 3,260,750 |
| `bella::Ref::~Ref()` | 2,725,381 | 1.78% | 8,544,214 |
| `bella::(anonymous namespace)::cpython_find(std::basic_string_view<char, std::char_traits<char> >, std::basic_string_view<char, std::char_traits<char> >)` | 2,632,944 | 1.72% | 2,877,399 |
| `bella::intern(std::basic_string_view<char, std::char_traits<char> >)` | 2,621,874 | 1.72% | 11,829,603 |
| `bella::decref(bella::Object*)` | 2,585,574 | 1.69% | 11,705,135 |
| `bella::detail::probe(bella::DictObject*, bella::Obj, long)` | 2,490,241 | 1.63% | 2,517,414 |
| `__memcpy_avx_unaligned_erms` | 2,478,730 | 1.62% | 2,478,730 |
| `0x000000000001c050` | 2,454,255 | 1.61% | 2,454,255 |
| `bella::invoke_other(bella::Obj, bella::Args)'2` | 2,392,891 | 1.57% | 391,930,755 |
| `bella::load_global(bella::Module*, bella::Layout*, unsigned long, bella::Str const*)` | 2,367,839 | 1.55% | 2,585,269 |
| `bella::invoke_moving(bella::Obj, std::initializer_list<bella::Obj>, unsigned long, bool)'2` | 2,279,630 | 1.49% | 905,028,170 |
| `bella::detail::visit(bella::Obj, std::vector<bella::Object*, std::allocator<bella::Object*> >&)` | 2,195,044 | 1.44% | 2,200,391 |
| `bella::detail::insert_new(bella::DictObject*, bella::Obj, long, bella::Obj, unsigned long)` | 2,024,075 | 1.33% | 4,768,968 |
| `__memcmp_avx2_movbe` | 2,007,854 | 1.32% | 2,007,854 |
| `bella::bind(bella::PyFunction*, bella::Args, std::initializer_list<bella::Ref*>)` | 1,956,506 | 1.28% | 3,074,376 |
| `std::__detail::_Hash_node_base* std::_Hashtable<std::basic_string_view<char, std::char_traits<char> >, std::pair<std::basic_string_view<char, std::char_traits<char> > const, std::unique_ptr<bella::Str, std::default_delete<bella::Str> > >, std::allocator<std::pair<std::basic_string_view<char, std::char_traits<char> > const, std::unique_ptr<bella::Str, std::default_delete<bella::Str> > > >, std::__detail::_Select1st, std::equal_to<std::basic_string_view<char, std::char_traits<char> > >, std::hash<std::basic_string_view<char, std::char_traits<char> > >, std::__detail::_Mod_range_hashing, std::__detail::_Default_ranged_hash, std::__detail::_Prime_rehash_policy, std::__detail::_Hashtable_traits<true, false, true> >::_M_find_before_node_tr<std::basic_string_view<char, std::char_traits<char> > >(unsigned long, std::basic_string_view<char, std::char_traits<char> > const&, unsigned long) const [clone .isra.0]` | 1,799,726 | 1.18% | 2,513,166 |
| `bella::detail::rebuild(bella::DictObject*, unsigned long, bool)` | 1,619,427 | 1.06% | 2,223,307 |
| `bella::detail::list_append(bella::Object*, bella::detail::GcList&)` | 1,594,176 | 1.04% | 2,369,597 |
| `__memset_avx2_unaligned_erms` | 1,388,345 | 0.91% | 1,388,345 |
| `bella::(anonymous namespace)::full_hash(bella::Obj)` | 1,351,263 | 0.89% | 3,080,460 |
| `bella::Str::index()` | 1,343,760 | 0.88% | 1,343,760 |
| `bella::incref(bella::Obj)` | 1,139,843 | 0.75% | 1,139,843 |
| `bella::str_new(std::basic_string_view<char, std::char_traits<char> >)` | 1,093,039 | 0.72% | 3,099,363 |
| `bella::(anonymous namespace)::type_new_builtin(bella::Obj, bella::Args)` | 1,084,613 | 0.71% | 17,195,975 |
| `_dl_lookup_symbol_x` | 1,050,698 | 0.69% | 2,207,051 |
| `bella::(anonymous namespace)::getattr_impl(bella::Obj, bella::Str const*, bool, bella::Site*)` | 993,923 | 0.65% | 10,899,111 |
| `__strlen_avx2` | 990,370 | 0.65% | 990,370 |
| `bella::dict_set(bella::DictObject*, bella::Obj, bella::Obj)` | 976,548 | 0.64% | 7,536,125 |
| `bella::detail::each_plain_child<bella::detail::trial_deletion(std::vector<bella::Object*, std::allocator<bella::Object*> > const&, bella::detail::GcList&)::{lambda(bella::Object*)#2}&>(bella::Object*, bella::detail::trial_deletion(std::vector<bella::Object*, std::allocator<bella::Object*> > const&, bella::detail::GcList&)::{lambda(bella::Object*)#2}&)::{lambda(bella::Obj)#1}::operator()(bella::Obj) const` | 974,689 | 0.64% | 1,310,845 |
| `bella::call_builtin(bella::Builtin*, bella::Obj, bella::Args)'2` | 941,732 | 0.62% | 346,828,196 |
| `bella::dealloc(bella::Object*)` | 866,264 | 0.57% | 7,910,842 |
| `bella::decref(bella::Obj)` | 850,980 | 0.56% | 8,567,630 |
| `do_lookup_x` | 839,333 | 0.55% | 1,156,353 |
| `_mi_page_free_collect(mi_page_s*, bool)` | 834,613 | 0.55% | 851,423 |
| `bella::dict_get(bella::DictObject*, bella::Obj)` | 830,662 | 0.54% | 2,806,021 |
| `bella::type_of(bella::Obj)` | 826,114 | 0.54% | 839,544 |
| `bella::type_lookup(bella::ClassObject*, bella::Str const*)` | 817,018 | 0.54% | 1,192,135 |

### service_easy_tokens by inclusive

Generated by `.venv/bin/python val/w46/report.py`.

| Function | Self | Self % | Inclusive |
|---|---|---|---|
| `bella::invoke_moving(bella::Obj, std::initializer_list<bella::Obj>, unsigned long, bool)'2` | 2,279,630 | 1.49% | 905,028,170 |
| `bella::invoke_other(bella::Obj, bella::Args)'2` | 2,392,891 | 1.57% | 391,930,755 |
| `bella::call_builtin(bella::Builtin*, bella::Obj, bella::Args)'2` | 941,732 | 0.62% | 346,828,196 |
| `bella::invoke(bella::Obj, bella::Args)'2` | 211,905 | 0.14% | 327,426,228 |
| `(below main)` | 38 | 0.00% | 296,467,800 |
| `bella::invoke_method_moving(bella::Obj, std::initializer_list<bella::Obj>, unsigned long, bool)'2` | 391,539 | 0.26% | 294,196,376 |
| `bella::import_level(bella::Obj, bella::Obj, bella::Obj, long)'2` | 29,207 | 0.02% | 291,110,249 |
| `bella::(anonymous namespace)::call_bootstrap(char const*, std::initializer_list<bella::Obj>)'2` | 9,592 | 0.01% | 289,960,427 |
| `bella::invoke_kw_moving(bella::Obj, std::initializer_list<bella::Obj>, std::initializer_list<bella::Str const*>, unsigned long, bool)'2` | 30,824 | 0.02% | 288,139,210 |
| `bella::runtime_call(char const*, bella::Obj, bella::Module*, std::initializer_list<bella::Obj>, std::initializer_list<bella::Str const*>, std::initializer_list<bella::Obj>)'2` | 59,333 | 0.04% | 282,045,024 |
| `bella::import_name(bella::Obj, bella::Obj, bella::Obj, bella::Obj, bella::Module*, bella::Obj)'2` | 19,684 | 0.01% | 280,133,123 |
| `bella::import_module_level(bella::Obj, bella::Obj, bella::Obj, bella::Obj, long)'2` | 2,202 | 0.00% | 279,957,019 |
| `bella::prelude_bootstrap::f_find_and_load(bella::PyFunction*, bella::Args)'2` | 48,499 | 0.03% | 279,738,062 |
| `bella::prelude_bootstrap::f_find_and_load_unlocked(bella::PyFunction*, bella::Args)'2` | 65,987 | 0.04% | 278,615,687 |
| `bella::call_ex(bella::Obj, bella::Obj, bella::Obj, unsigned int)'2` | 70,586 | 0.05% | 277,833,473 |
| `bella::prelude_bootstrap::f_load_unlocked(bella::PyFunction*, bella::Args)'2` | 57,050 | 0.04% | 275,130,886 |
| `bella::prelude_bootstrap::f_call_with_frames_removed(bella::PyFunction*, bella::Args)'2` | 28,980 | 0.02% | 250,373,356 |
| `bella::i_bella_exec(bella::Obj, bella::Args)'2` | 5,657 | 0.00% | 243,518,190 |
| `bella::prelude_bootstrap::f_LoaderBasics_exec_module(bella::PyFunction*, bella::Args)'2` | 11,040 | 0.01% | 211,560,978 |
| `0x000000000001e740` | 23 | 0.00% | 152,684,068 |
| `__libc_start_main@@GLIBC_2.34` | 2,772 | 0.00% | 149,802,188 |
| `main` | 42 | 0.00% | 143,539,047 |
| `bella::run_main(int, char**, bella::Ref (*)(bella::Module*), char const*, char const*, std::initializer_list<bella::PreludeModule>, std::span<bella::ModuleEntry const, 18446744073709551615ul>)` | 18 | 0.00% | 143,538,692 |
| `bella::on_main_stack(int (*)(void*), void*)` | 133 | 0.00% | 143,538,674 |
| `swapcontext` | 54 | 0.00% | 143,284,652 |
| `bella::(anonymous namespace)::enter_main_stack(unsigned int, unsigned int)` | 20 | 0.00% | 143,284,598 |
| `bella::run_main(int, char**, bella::Ref (*)(bella::Module*), char const*, char const*, std::initializer_list<bella::PreludeModule>, std::span<bella::ModuleEntry const, 18446744073709551615ul>)::{lambda(void*)#1}::_FUN(void*)` | 14 | 0.00% | 143,283,443 |
| `bella::(anonymous namespace)::run_program(int, char**, bella::Ref (*)(bella::Module*), char const*, char const*, std::initializer_list<bella::PreludeModule>, std::span<bella::ModuleEntry const, 18446744073709551615ul>)` | 114,206 | 0.07% | 143,283,429 |
| `bella::invoke_moving(bella::Obj, std::initializer_list<bella::Obj>, unsigned long, bool)` | 16,105 | 0.01% | 117,092,820 |
| `bella::invoke_other(bella::Obj, bella::Args)` | 209,364 | 0.14% | 112,188,171 |
| `bella::call_builtin(bella::Builtin*, bella::Obj, bella::Args)` | 100,740 | 0.07% | 110,882,342 |
| `bella::invoke(bella::Obj, bella::Args)` | 18,650 | 0.01% | 109,521,772 |
| `bella::invoke_method_moving(bella::Obj, std::initializer_list<bella::Obj>, unsigned long, bool)` | 39,422 | 0.03% | 107,261,288 |
| `bella::m_main::module_body(bella::Module*)` | 1,325 | 0.00% | 103,601,846 |
| `bella::invoke_kw_moving(bella::Obj, std::initializer_list<bella::Obj>, std::initializer_list<bella::Str const*>, unsigned long, bool)` | 4,521 | 0.00% | 103,232,494 |
| `bella::import_level(bella::Obj, bella::Obj, bella::Obj, long)` | 1,789 | 0.00% | 101,922,825 |
| `bella::(anonymous namespace)::call_bootstrap(char const*, std::initializer_list<bella::Obj>)` | 866 | 0.00% | 101,900,254 |
| `bella::prelude_bootstrap::f_find_and_load(bella::PyFunction*, bella::Args)` | 6,405 | 0.00% | 101,881,439 |
| `bella::prelude_bootstrap::f_find_and_load_unlocked(bella::PyFunction*, bella::Args)` | 7,438 | 0.00% | 101,776,634 |
| `bella::call_ex(bella::Obj, bella::Obj, bella::Obj, unsigned int)` | 11,795 | 0.01% | 101,526,169 |

### service_tricky_markdown by self

Generated by `.venv/bin/python val/w46/report.py`.

| Function | Self | Self % | Inclusive |
|---|---|---|---|
| `0x000000000001c050` | 25,803,397 | 6.98% | 25,803,397 |
| `std::_Hash_bytes(void const*, unsigned long, unsigned long)` | 8,537,178 | 2.31% | 8,537,178 |
| `_Unwind_Find_FDE` | 7,679,229 | 2.08% | 11,741,064 |
| `0x000000000001e470` | 7,385,599 | 2.00% | 7,385,599 |
| `bella::detail::trial_deletion(std::vector<bella::Object*, std::allocator<bella::Object*> > const&, bella::detail::GcList&)` | 7,191,971 | 1.95% | 21,367,204 |
| `bella::decref(bella::Object*)` | 7,191,498 | 1.95% | 28,385,623 |
| `bella::load_global(bella::Module*, bella::Layout*, unsigned long, bella::Str const*)` | 6,920,154 | 1.87% | 7,489,826 |
| `operator new[](unsigned long)` | 6,867,072 | 1.86% | 10,430,886 |
| `bella::Ref::~Ref()` | 6,848,400 | 1.85% | 21,635,626 |
| `bella::invoke_other(bella::Obj, bella::Args)'2` | 6,709,171 | 1.82% | 868,702,911 |
| `0x000000000001d4e0` | 6,589,681 | 1.78% | 46,308,998 |
| `mi_free_small` | 6,144,287 | 1.66% | 6,230,862 |
| `bella::invoke_moving(bella::Obj, std::initializer_list<bella::Obj>, unsigned long, bool)'2` | 5,993,055 | 1.62% | 3,067,254,212 |
| `__memcpy_avx_unaligned_erms` | 4,618,877 | 1.25% | 4,618,877 |
| `bella::intern(std::basic_string_view<char, std::char_traits<char> >)` | 4,537,466 | 1.23% | 20,505,185 |
| `bella::(anonymous namespace)::cpython_find(std::basic_string_view<char, std::char_traits<char> >, std::basic_string_view<char, std::char_traits<char> >)` | 4,518,165 | 1.22% | 4,975,811 |
| `bella::detail::probe(bella::DictObject*, bella::Obj, long)` | 4,031,230 | 1.09% | 4,101,333 |
| `std::__detail::_Hash_node_base* std::_Hashtable<std::basic_string_view<char, std::char_traits<char> >, std::pair<std::basic_string_view<char, std::char_traits<char> > const, std::unique_ptr<bella::Str, std::default_delete<bella::Str> > >, std::allocator<std::pair<std::basic_string_view<char, std::char_traits<char> > const, std::unique_ptr<bella::Str, std::default_delete<bella::Str> > > >, std::__detail::_Select1st, std::equal_to<std::basic_string_view<char, std::char_traits<char> > >, std::hash<std::basic_string_view<char, std::char_traits<char> > >, std::__detail::_Mod_range_hashing, std::__detail::_Default_ranged_hash, std::__detail::_Prime_rehash_policy, std::__detail::_Hashtable_traits<true, false, true> >::_M_find_before_node_tr<std::basic_string_view<char, std::char_traits<char> > >(unsigned long, std::basic_string_view<char, std::char_traits<char> > const&, unsigned long) const [clone .isra.0]` | 3,562,118 | 0.96% | 4,821,475 |
| `bella::detail::visit(bella::Obj, std::vector<bella::Object*, std::allocator<bella::Object*> >&)` | 3,431,877 | 0.93% | 3,438,212 |
| `bella::bind(bella::PyFunction*, bella::Args, std::initializer_list<bella::Ref*>)` | 3,400,641 | 0.92% | 5,207,563 |
| `__memcmp_avx2_movbe` | 3,297,505 | 0.89% | 3,297,505 |
| `bella::detail::insert_new(bella::DictObject*, bella::Obj, long, bella::Obj, unsigned long)` | 3,217,587 | 0.87% | 7,331,175 |
| `bella::incref(bella::Obj)` | 3,040,711 | 0.82% | 3,040,711 |
| `__strlen_avx2` | 2,785,546 | 0.75% | 2,785,546 |
| `bella::detail::list_append(bella::Object*, bella::detail::GcList&)` | 2,773,332 | 0.75% | 4,215,980 |
| `bella::mod_re_0_1parser::f_Tokenizer_next(bella::PyFunction*, bella::Args)` | 2,611,239 | 0.71% | 6,556,454 |
| `bella::type_of(bella::Obj)` | 2,437,676 | 0.66% | 2,650,576 |
| `bella::detail::rebuild(bella::DictObject*, unsigned long, bool)` | 2,420,560 | 0.66% | 3,372,307 |
| `bella::unpack(bella::Obj, std::span<bella::Ref, 18446744073709551615ul>, int)` | 2,393,244 | 0.65% | 3,551,542 |
| `0x000000000001ba80` | 2,371,122 | 0.64% | 2,371,122 |
| `bella::(anonymous namespace)::full_hash(bella::Obj)` | 2,348,998 | 0.64% | 6,136,425 |
| `bella::Str::index()` | 2,276,594 | 0.62% | 2,276,938 |
| `bella::type_lookup(bella::ClassObject*, bella::Str const*)` | 2,234,960 | 0.60% | 2,826,737 |
| `bella::(anonymous namespace)::getattr_impl(bella::Obj, bella::Str const*, bool, bella::Site*)` | 2,156,708 | 0.58% | 21,405,559 |
| `bella::load_method(bella::Ref&, bella::Str const*, bella::Site*)` | 2,087,904 | 0.56% | 8,435,784 |
| `bella::call_builtin(bella::Builtin*, bella::Obj, bella::Args)'2` | 2,080,425 | 0.56% | 651,713,859 |
| `bella::decref(bella::Obj)` | 2,012,856 | 0.54% | 19,943,594 |
| `bella::dealloc(bella::Object*)` | 1,994,861 | 0.54% | 18,823,551 |
| `bella::is_subclass(bella::ClassObject*, bella::ClassObject*)` | 1,992,440 | 0.54% | 2,015,730 |
| `__gxx_personality_v0` | 1,926,249 | 0.52% | 3,831,708 |

### service_tricky_markdown by inclusive

Generated by `.venv/bin/python val/w46/report.py`.

| Function | Self | Self % | Inclusive |
|---|---|---|---|
| `bella::invoke_moving(bella::Obj, std::initializer_list<bella::Obj>, unsigned long, bool)'2` | 5,993,055 | 1.62% | 3,067,254,212 |
| `bella::invoke_method_moving(bella::Obj, std::initializer_list<bella::Obj>, unsigned long, bool)'2` | 1,726,898 | 0.47% | 1,074,617,739 |
| `bella::invoke_other(bella::Obj, bella::Args)'2` | 6,709,171 | 1.82% | 868,702,911 |
| `bella::invoke(bella::Obj, bella::Args)'2` | 814,124 | 0.22% | 793,299,434 |
| `(below main)` | 38 | 0.00% | 730,150,576 |
| `bella::call_builtin(bella::Builtin*, bella::Obj, bella::Args)'2` | 2,080,425 | 0.56% | 651,713,859 |
| `bella::invoke_kw_moving(bella::Obj, std::initializer_list<bella::Obj>, std::initializer_list<bella::Str const*>, unsigned long, bool)'2` | 37,154 | 0.01% | 557,442,613 |
| `bella::import_level(bella::Obj, bella::Obj, bella::Obj, long)'2` | 36,762 | 0.01% | 553,632,897 |
| `bella::(anonymous namespace)::call_bootstrap(char const*, std::initializer_list<bella::Obj>)'2` | 11,334 | 0.00% | 551,532,437 |
| `bella::call_ex(bella::Obj, bella::Obj, bella::Obj, unsigned int)'2` | 98,785 | 0.03% | 548,944,866 |
| `bella::prelude_bootstrap::f_find_and_load(bella::PyFunction*, bella::Args)'2` | 56,731 | 0.02% | 544,985,933 |
| `bella::runtime_call(char const*, bella::Obj, bella::Module*, std::initializer_list<bella::Obj>, std::initializer_list<bella::Str const*>, std::initializer_list<bella::Obj>)'2` | 95,750 | 0.03% | 544,183,235 |
| `bella::prelude_bootstrap::f_find_and_load_unlocked(bella::PyFunction*, bella::Args)'2` | 86,325 | 0.02% | 543,110,134 |
| `bella::import_name(bella::Obj, bella::Obj, bella::Obj, bella::Obj, bella::Module*, bella::Obj)'2` | 25,022 | 0.01% | 541,759,619 |
| `bella::import_module_level(bella::Obj, bella::Obj, bella::Obj, bella::Obj, long)'2` | 2,726 | 0.00% | 541,578,148 |
| `bella::prelude_bootstrap::f_load_unlocked(bella::PyFunction*, bella::Args)'2` | 71,720 | 0.02% | 539,091,373 |
| `bella::prelude_bootstrap::f_call_with_frames_removed(bella::PyFunction*, bella::Args)'2` | 34,040 | 0.01% | 513,995,782 |
| `bella::i_bella_exec(bella::Obj, bella::Args)'2` | 9,097 | 0.00% | 505,509,598 |
| `bella::prelude_bootstrap::f_LoaderBasics_exec_module(bella::PyFunction*, bella::Args)'2` | 18,630 | 0.01% | 473,485,210 |
| `0x000000000001e740` | 23 | 0.00% | 369,546,420 |
| `__libc_start_main@@GLIBC_2.34` | 2,961 | 0.00% | 366,664,622 |
| `main` | 42 | 0.00% | 359,676,801 |
| `bella::run_main(int, char**, bella::Ref (*)(bella::Module*), char const*, char const*, std::initializer_list<bella::PreludeModule>, std::span<bella::ModuleEntry const, 18446744073709551615ul>)` | 18 | 0.00% | 359,676,450 |
| `bella::on_main_stack(int (*)(void*), void*)` | 133 | 0.00% | 359,676,432 |
| `swapcontext` | 54 | 0.00% | 359,419,712 |
| `bella::(anonymous namespace)::enter_main_stack(unsigned int, unsigned int)` | 20 | 0.00% | 359,419,658 |
| `bella::run_main(int, char**, bella::Ref (*)(bella::Module*), char const*, char const*, std::initializer_list<bella::PreludeModule>, std::span<bella::ModuleEntry const, 18446744073709551615ul>)::{lambda(void*)#1}::_FUN(void*)` | 14 | 0.00% | 359,418,503 |
| `bella::(anonymous namespace)::run_program(int, char**, bella::Ref (*)(bella::Module*), char const*, char const*, std::initializer_list<bella::PreludeModule>, std::span<bella::ModuleEntry const, 18446744073709551615ul>)` | 114,248 | 0.03% | 359,418,489 |
| `bella::invoke_moving(bella::Obj, std::initializer_list<bella::Obj>, unsigned long, bool)` | 15,846 | 0.00% | 321,392,704 |
| `bella::invoke_other(bella::Obj, bella::Args)` | 110,474 | 0.03% | 318,816,417 |
| `bella::invoke(bella::Obj, bella::Args)` | 21,966 | 0.01% | 315,252,028 |
| `bella::invoke_method_moving(bella::Obj, std::initializer_list<bella::Obj>, unsigned long, bool)` | 33,683 | 0.01% | 311,577,875 |
| `bella::m_main::module_body(bella::Module*)` | 1,148 | 0.00% | 307,868,696 |
| `bella::mod_re_0_1compiler::f_compile(bella::PyFunction*, bella::Args)'2` | 1,393,442 | 0.38% | 262,570,326 |
| `bella::call_builtin(bella::Builtin*, bella::Obj, bella::Args)` | 608,021 | 0.16% | 239,509,651 |
| `bella::prelude_bootstrap::f_find_and_load(bella::PyFunction*, bella::Args)` | 6,988 | 0.00% | 184,165,284 |
| `bella::invoke_kw_moving(bella::Obj, std::initializer_list<bella::Obj>, std::initializer_list<bella::Str const*>, unsigned long, bool)` | 2,545 | 0.00% | 184,140,293 |
| `bella::prelude_bootstrap::f_find_and_load_unlocked(bella::PyFunction*, bella::Args)` | 8,948 | 0.00% | 184,037,232 |
| `bella::prelude_bootstrap::f_load_unlocked(bella::PyFunction*, bella::Args)` | 9,836 | 0.00% | 183,555,382 |
| `bella::import_level(bella::Obj, bella::Obj, bella::Obj, long)` | 1,874 | 0.00% | 183,361,405 |

## 1. Files

- `val/REPORT.md` — report, methods, results and inventory.
- `val/w46/__pycache__/categories.cpython-315.pyc` — Interpreter cache for measurement code.
- `val/w46/__pycache__/hot.cpython-315.pyc` — Interpreter cache for measurement code.
- `val/w46/__pycache__/measure.cpython-315.pyc` — Interpreter cache for measurement code.
- `val/w46/__pycache__/reader.cpython-315.pyc` — Interpreter cache for measurement code.
- `val/w46/__pycache__/report.cpython-315.pyc` — Interpreter cache for measurement code.
- `val/w46/__pycache__/stats.cpython-315.pyc` — Interpreter cache for measurement code.
- `val/w46/__pycache__/steps.cpython-315.pyc` — Interpreter cache for measurement code.
- `val/w46/__pycache__/test_profile.cpython-315-pytest-9.2.0.pyc` — Interpreter cache for measurement code.
- `val/w46/__pycache__/throws.cpython-315.pyc` — Interpreter cache for measurement code.
- `val/w46/build.log` — Build cache paths and progress.
- `val/w46/build_all.py` — Generate import controls and build with the shared slot.
- `val/w46/categories.py` — Ordered self-cost rules.
- `val/w46/checks.log` — Final verification output.
- `val/w46/cli_easy_slugs` — Exact binary measured.
- `val/w46/cli_easy_slugs.bella.err` — Checked stderr.
- `val/w46/cli_easy_slugs.bella.exit` — Checked status.
- `val/w46/cli_easy_slugs.bella.out` — Checked stdout.
- `val/w46/cli_easy_slugs.cg.zst` — Compressed profile.
- `val/w46/cli_easy_slugs.cpp` — Driver emission used for attribution.
- `val/w46/cli_easy_slugs.cpy.tsv` — Pinned CPython raise events.
- `val/w46/cli_easy_slugs.edges.tsv` — Direct calls and edge Ir.
- `val/w46/cli_easy_slugs.json` — Seven timings per system for targets or one control run, and binary digest.
- `val/w46/cli_easy_slugs.log` — Callgrind diagnostics and total.
- `val/w46/cli_easy_slugs.profile.err` — Checked stderr.
- `val/w46/cli_easy_slugs.profile.exit` — Checked status.
- `val/w46/cli_easy_slugs.profile.out` — Checked stdout.
- `val/w46/cli_easy_slugs.python.err` — Checked stderr.
- `val/w46/cli_easy_slugs.python.exit` — Checked status.
- `val/w46/cli_easy_slugs.python.out` — Checked stdout.
- `val/w46/cli_easy_slugs.self.tsv` — Full self and inclusive costs with category.
- `val/w46/cli_easy_slugs.stats.zst` — Validated costs and edges.
- `val/w46/cli_easy_slugs_imports` — Exact binary measured.
- `val/w46/cli_easy_slugs_imports.bella.err` — Checked stderr.
- `val/w46/cli_easy_slugs_imports.bella.exit` — Checked status.
- `val/w46/cli_easy_slugs_imports.bella.out` — Checked stdout.
- `val/w46/cli_easy_slugs_imports.cg.zst` — Compressed profile.
- `val/w46/cli_easy_slugs_imports.cpp` — Driver emission used for attribution.
- `val/w46/cli_easy_slugs_imports.json` — Seven timings per system for targets or one control run, and binary digest.
- `val/w46/cli_easy_slugs_imports.log` — Callgrind diagnostics and total.
- `val/w46/cli_easy_slugs_imports.profile.err` — Checked stderr.
- `val/w46/cli_easy_slugs_imports.profile.exit` — Checked status.
- `val/w46/cli_easy_slugs_imports.profile.out` — Checked stdout.
- `val/w46/cli_easy_slugs_imports.py` — Import-only control source.
- `val/w46/cli_easy_slugs_imports.run` — Timing and comparison log.
- `val/w46/cli_easy_slugs_imports.stats.zst` — Validated costs and edges.
- `val/w46/cli_tricky_check` — Exact binary measured.
- `val/w46/cli_tricky_check.bella.err` — Checked stderr.
- `val/w46/cli_tricky_check.bella.exit` — Checked status.
- `val/w46/cli_tricky_check.bella.out` — Checked stdout.
- `val/w46/cli_tricky_check.cg.zst` — Compressed profile.
- `val/w46/cli_tricky_check.cpp` — Driver emission used for attribution.
- `val/w46/cli_tricky_check.cpy.tsv` — Pinned CPython raise events.
- `val/w46/cli_tricky_check.edges.tsv` — Direct calls and edge Ir.
- `val/w46/cli_tricky_check.json` — Seven timings per system for targets or one control run, and binary digest.
- `val/w46/cli_tricky_check.log` — Callgrind diagnostics and total.
- `val/w46/cli_tricky_check.profile.err` — Checked stderr.
- `val/w46/cli_tricky_check.profile.exit` — Checked status.
- `val/w46/cli_tricky_check.profile.out` — Checked stdout.
- `val/w46/cli_tricky_check.python.err` — Checked stderr.
- `val/w46/cli_tricky_check.python.exit` — Checked status.
- `val/w46/cli_tricky_check.python.out` — Checked stdout.
- `val/w46/cli_tricky_check.run` — Timing and comparison log.
- `val/w46/cli_tricky_check.self.tsv` — Full self and inclusive costs with category.
- `val/w46/cli_tricky_check.stats.zst` — Validated costs and edges.
- `val/w46/cli_tricky_check_imports` — Exact binary measured.
- `val/w46/cli_tricky_check_imports.bella.err` — Checked stderr.
- `val/w46/cli_tricky_check_imports.bella.exit` — Checked status.
- `val/w46/cli_tricky_check_imports.bella.out` — Checked stdout.
- `val/w46/cli_tricky_check_imports.cg.zst` — Compressed profile.
- `val/w46/cli_tricky_check_imports.cpp` — Driver emission used for attribution.
- `val/w46/cli_tricky_check_imports.json` — Seven timings per system for targets or one control run, and binary digest.
- `val/w46/cli_tricky_check_imports.log` — Callgrind diagnostics and total.
- `val/w46/cli_tricky_check_imports.profile.err` — Checked stderr.
- `val/w46/cli_tricky_check_imports.profile.exit` — Checked status.
- `val/w46/cli_tricky_check_imports.profile.out` — Checked stdout.
- `val/w46/cli_tricky_check_imports.py` — Import-only control source.
- `val/w46/cli_tricky_check_imports.run` — Timing and comparison log.
- `val/w46/cli_tricky_check_imports.stats.zst` — Validated costs and edges.
- `val/w46/collect.sh` — Collect summaries as profiles finish.
- `val/w46/data_easy_sales` — Exact binary measured.
- `val/w46/data_easy_sales.bella.err` — Checked stderr.
- `val/w46/data_easy_sales.bella.exit` — Checked status.
- `val/w46/data_easy_sales.bella.out` — Checked stdout.
- `val/w46/data_easy_sales.cg.zst` — Compressed profile.
- `val/w46/data_easy_sales.cpp` — Driver emission used for attribution.
- `val/w46/data_easy_sales.cpy.tsv` — Pinned CPython raise events.
- `val/w46/data_easy_sales.edges.tsv` — Direct calls and edge Ir.
- `val/w46/data_easy_sales.json` — Seven timings per system for targets or one control run, and binary digest.
- `val/w46/data_easy_sales.log` — Callgrind diagnostics and total.
- `val/w46/data_easy_sales.profile.err` — Checked stderr.
- `val/w46/data_easy_sales.profile.exit` — Checked status.
- `val/w46/data_easy_sales.profile.out` — Checked stdout.
- `val/w46/data_easy_sales.python.err` — Checked stderr.
- `val/w46/data_easy_sales.python.exit` — Checked status.
- `val/w46/data_easy_sales.python.out` — Checked stdout.
- `val/w46/data_easy_sales.run` — Timing and comparison log.
- `val/w46/data_easy_sales.self.tsv` — Full self and inclusive costs with category.
- `val/w46/data_easy_sales.stats.zst` — Validated costs and edges.
- `val/w46/data_easy_sales_imports` — Exact binary measured.
- `val/w46/data_easy_sales_imports.bella.err` — Checked stderr.
- `val/w46/data_easy_sales_imports.bella.exit` — Checked status.
- `val/w46/data_easy_sales_imports.bella.out` — Checked stdout.
- `val/w46/data_easy_sales_imports.cg.zst` — Compressed profile.
- `val/w46/data_easy_sales_imports.cpp` — Driver emission used for attribution.
- `val/w46/data_easy_sales_imports.json` — Seven timings per system for targets or one control run, and binary digest.
- `val/w46/data_easy_sales_imports.log` — Callgrind diagnostics and total.
- `val/w46/data_easy_sales_imports.profile.err` — Checked stderr.
- `val/w46/data_easy_sales_imports.profile.exit` — Checked status.
- `val/w46/data_easy_sales_imports.profile.out` — Checked stdout.
- `val/w46/data_easy_sales_imports.py` — Import-only control source.
- `val/w46/data_easy_sales_imports.run` — Timing and comparison log.
- `val/w46/data_easy_sales_imports.stats.zst` — Validated costs and edges.
- `val/w46/data_tricky_toml` — Exact binary measured.
- `val/w46/data_tricky_toml.bella.err` — Checked stderr.
- `val/w46/data_tricky_toml.bella.exit` — Checked status.
- `val/w46/data_tricky_toml.bella.out` — Checked stdout.
- `val/w46/data_tricky_toml.cg.zst` — Compressed profile.
- `val/w46/data_tricky_toml.cpp` — Driver emission used for attribution.
- `val/w46/data_tricky_toml.cpy.tsv` — Pinned CPython raise events.
- `val/w46/data_tricky_toml.edges.tsv` — Direct calls and edge Ir.
- `val/w46/data_tricky_toml.json` — Seven timings per system for targets or one control run, and binary digest.
- `val/w46/data_tricky_toml.log` — Callgrind diagnostics and total.
- `val/w46/data_tricky_toml.profile.err` — Checked stderr.
- `val/w46/data_tricky_toml.profile.exit` — Checked status.
- `val/w46/data_tricky_toml.profile.out` — Checked stdout.
- `val/w46/data_tricky_toml.python.err` — Checked stderr.
- `val/w46/data_tricky_toml.python.exit` — Checked status.
- `val/w46/data_tricky_toml.python.out` — Checked stdout.
- `val/w46/data_tricky_toml.run` — Timing and comparison log.
- `val/w46/data_tricky_toml.self.tsv` — Full self and inclusive costs with category.
- `val/w46/data_tricky_toml.stats.zst` — Validated costs and edges.
- `val/w46/data_tricky_toml_imports` — Exact binary measured.
- `val/w46/data_tricky_toml_imports.bella.err` — Checked stderr.
- `val/w46/data_tricky_toml_imports.bella.exit` — Checked status.
- `val/w46/data_tricky_toml_imports.bella.out` — Checked stdout.
- `val/w46/data_tricky_toml_imports.cg.zst` — Compressed profile.
- `val/w46/data_tricky_toml_imports.cpp` — Driver emission used for attribution.
- `val/w46/data_tricky_toml_imports.json` — Seven timings per system for targets or one control run, and binary digest.
- `val/w46/data_tricky_toml_imports.log` — Callgrind diagnostics and total.
- `val/w46/data_tricky_toml_imports.profile.err` — Checked stderr.
- `val/w46/data_tricky_toml_imports.profile.exit` — Checked status.
- `val/w46/data_tricky_toml_imports.profile.out` — Checked stdout.
- `val/w46/data_tricky_toml_imports.py` — Import-only control source.
- `val/w46/data_tricky_toml_imports.run` — Timing and comparison log.
- `val/w46/data_tricky_toml_imports.stats.zst` — Validated costs and edges.
- `val/w46/events.tsv` — Every throw and handler chain.
- `val/w46/files.py` — Generate this inventory.
- `val/w46/hot.log` — Function mapping and edge audit.
- `val/w46/hot.py` — Map hot symbols to Python Code records.
- `val/w46/measure.py` — Check, time, profile and compress.
- `val/w46/mypy.log` — Type check log.
- `val/w46/nothing` — Exact binary measured.
- `val/w46/nothing.bella.err` — Checked stderr.
- `val/w46/nothing.bella.exit` — Checked status.
- `val/w46/nothing.bella.out` — Checked stdout.
- `val/w46/nothing.cg.zst` — Compressed profile.
- `val/w46/nothing.cpp` — Driver emission used for attribution.
- `val/w46/nothing.json` — Seven timings per system for targets or one control run, and binary digest.
- `val/w46/nothing.log` — Callgrind diagnostics and total.
- `val/w46/nothing.profile.err` — Checked stderr.
- `val/w46/nothing.profile.exit` — Checked status.
- `val/w46/nothing.profile.out` — Checked stdout.
- `val/w46/nothing.run` — Timing and comparison log.
- `val/w46/nothing.stats.zst` — Validated costs and edges.
- `val/w46/queue.sh` — Serialize jobs within each profile queue.
- `val/w46/reader.py` — Parse call edges and reconstruct nested unwind intervals.
- `val/w46/reference.log` — CPython diagnostic comparisons.
- `val/w46/reference.py` — Check CPython exception sites under monitoring.
- `val/w46/replay.log` — Second parse and validation of all thirteen profiles.
- `val/w46/report.py` — Generate all analysis tables and audit exports.
- `val/w46/sample` — Compiled rethrow probe.
- `val/w46/sample.cg.1.zst` — Compressed first probe dump.
- `val/w46/sample.cg.10.zst` — Compressed first probe dump.
- `val/w46/sample.cg.11.zst` — Compressed first probe dump.
- `val/w46/sample.cg.12.zst` — Compressed first probe dump.
- `val/w46/sample.cg.2.zst` — Compressed first probe dump.
- `val/w46/sample.cg.3.zst` — Compressed first probe dump.
- `val/w46/sample.cg.4.zst` — Compressed first probe dump.
- `val/w46/sample.cg.5.zst` — Compressed first probe dump.
- `val/w46/sample.cg.6.zst` — Compressed first probe dump.
- `val/w46/sample.cg.7.zst` — Compressed first probe dump.
- `val/w46/sample.cg.8.zst` — Compressed first probe dump.
- `val/w46/sample.cg.9.zst` — Compressed first probe dump.
- `val/w46/sample.cg.zst` — Compressed first probe dump.
- `val/w46/sample.cpp` — Three-throw rethrow probe.
- `val/w46/service_easy_tokens` — Exact binary measured.
- `val/w46/service_easy_tokens.bella.err` — Checked stderr.
- `val/w46/service_easy_tokens.bella.exit` — Checked status.
- `val/w46/service_easy_tokens.bella.out` — Checked stdout.
- `val/w46/service_easy_tokens.cg.zst` — Compressed profile.
- `val/w46/service_easy_tokens.cpp` — Driver emission used for attribution.
- `val/w46/service_easy_tokens.cpy.tsv` — Pinned CPython raise events.
- `val/w46/service_easy_tokens.edges.tsv` — Direct calls and edge Ir.
- `val/w46/service_easy_tokens.json` — Seven timings per system for targets or one control run, and binary digest.
- `val/w46/service_easy_tokens.log` — Callgrind diagnostics and total.
- `val/w46/service_easy_tokens.profile.err` — Checked stderr.
- `val/w46/service_easy_tokens.profile.exit` — Checked status.
- `val/w46/service_easy_tokens.profile.out` — Checked stdout.
- `val/w46/service_easy_tokens.python.err` — Checked stderr.
- `val/w46/service_easy_tokens.python.exit` — Checked status.
- `val/w46/service_easy_tokens.python.out` — Checked stdout.
- `val/w46/service_easy_tokens.run` — Timing and comparison log.
- `val/w46/service_easy_tokens.self.tsv` — Full self and inclusive costs with category.
- `val/w46/service_easy_tokens.stats.zst` — Validated costs and edges.
- `val/w46/service_easy_tokens_imports` — Exact binary measured.
- `val/w46/service_easy_tokens_imports.bella.err` — Checked stderr.
- `val/w46/service_easy_tokens_imports.bella.exit` — Checked status.
- `val/w46/service_easy_tokens_imports.bella.out` — Checked stdout.
- `val/w46/service_easy_tokens_imports.cg.zst` — Compressed profile.
- `val/w46/service_easy_tokens_imports.cpp` — Driver emission used for attribution.
- `val/w46/service_easy_tokens_imports.json` — Seven timings per system for targets or one control run, and binary digest.
- `val/w46/service_easy_tokens_imports.log` — Callgrind diagnostics and total.
- `val/w46/service_easy_tokens_imports.profile.err` — Checked stderr.
- `val/w46/service_easy_tokens_imports.profile.exit` — Checked status.
- `val/w46/service_easy_tokens_imports.profile.out` — Checked stdout.
- `val/w46/service_easy_tokens_imports.py` — Import-only control source.
- `val/w46/service_easy_tokens_imports.run` — Timing and comparison log.
- `val/w46/service_easy_tokens_imports.stats.zst` — Validated costs and edges.
- `val/w46/service_tricky_markdown` — Exact binary measured.
- `val/w46/service_tricky_markdown.bella.err` — Checked stderr.
- `val/w46/service_tricky_markdown.bella.exit` — Checked status.
- `val/w46/service_tricky_markdown.bella.out` — Checked stdout.
- `val/w46/service_tricky_markdown.cg.zst` — Compressed profile.
- `val/w46/service_tricky_markdown.cpp` — Driver emission used for attribution.
- `val/w46/service_tricky_markdown.cpy.tsv` — Pinned CPython raise events.
- `val/w46/service_tricky_markdown.edges.tsv` — Direct calls and edge Ir.
- `val/w46/service_tricky_markdown.json` — Seven timings per system for targets or one control run, and binary digest.
- `val/w46/service_tricky_markdown.log` — Callgrind diagnostics and total.
- `val/w46/service_tricky_markdown.profile.err` — Checked stderr.
- `val/w46/service_tricky_markdown.profile.exit` — Checked status.
- `val/w46/service_tricky_markdown.profile.out` — Checked stdout.
- `val/w46/service_tricky_markdown.python.err` — Checked stderr.
- `val/w46/service_tricky_markdown.python.exit` — Checked status.
- `val/w46/service_tricky_markdown.python.out` — Checked stdout.
- `val/w46/service_tricky_markdown.run` — Timing and comparison log.
- `val/w46/service_tricky_markdown.self.tsv` — Full self and inclusive costs with category.
- `val/w46/service_tricky_markdown.stats.zst` — Validated costs and edges.
- `val/w46/service_tricky_markdown_imports` — Exact binary measured.
- `val/w46/service_tricky_markdown_imports.bella.err` — Checked stderr.
- `val/w46/service_tricky_markdown_imports.bella.exit` — Checked status.
- `val/w46/service_tricky_markdown_imports.bella.out` — Checked stdout.
- `val/w46/service_tricky_markdown_imports.cg.zst` — Compressed profile.
- `val/w46/service_tricky_markdown_imports.cpp` — Driver emission used for attribution.
- `val/w46/service_tricky_markdown_imports.json` — Seven timings per system for targets or one control run, and binary digest.
- `val/w46/service_tricky_markdown_imports.log` — Callgrind diagnostics and total.
- `val/w46/service_tricky_markdown_imports.profile.err` — Checked stderr.
- `val/w46/service_tricky_markdown_imports.profile.exit` — Checked status.
- `val/w46/service_tricky_markdown_imports.profile.out` — Checked stdout.
- `val/w46/service_tricky_markdown_imports.py` — Import-only control source.
- `val/w46/service_tricky_markdown_imports.run` — Timing and comparison log.
- `val/w46/service_tricky_markdown_imports.stats.zst` — Validated costs and edges.
- `val/w46/shapes.json` — Reviewed Python constructs.
- `val/w46/slugs.run` — Timing and comparison log.
- `val/w46/sources.json` — Resolved source locations.
- `val/w46/stats.log` — Reconciliation results.
- `val/w46/stats.py` — Validate totals and save summaries.
- `val/w46/steps.py` — Calculate candidate ceilings.
- `val/w46/tables.md` — Generated tables included here.
- `val/w46/test_profile.py` — Test phase accounting and saved results.
- `val/w46/throws.py` — Assign throws to constructs and handlers.
- `val/w46/trial.cg.zst` — Compressed profile.
- `val/w46/trial.log` — Probe Callgrind totals.

## 2. Commands and results

Run from the root unless a cd is shown. Commands are grouped by check, including the failures during development.

- `git rev-parse HEAD` returned f7b355c46ff781cf9be4984cd415c6e0d6b5efe2. `valgrind --version` returned valgrind-3.28.1. `valgrind --tool=callgrind --help` showed caller separation and dump triggers. `df -h .` showed sufficient space. `uptime` showed variable load, at one check above 70.
- `.venv/bin/python -m nuitka --version` and `python -m nuitka --version` both returned No module named nuitka. Not installed.
- `.venv/bin/python val/w46/build_all.py > val/w46/build.log 2>&1` exited 0 with 13 builds. slots.held() is the lock operation from val/wbuild.py. The main sources were read from their original paths.
- From val/w46, `TMPDIR=$PWD g++ -O2 sample.cpp -o sample` succeeded. `valgrind --tool=callgrind --dump-instr=no --collect-jumps=no --separate-callers24=__cxa_throw --dump-before=__cxa_throw --dump-before=__cxa_begin_catch --dump-before=__cxa_rethrow --callgrind-out-file=sample.cg ./sample` returned 2,847,191 Ir. `../../.venv/bin/python measure.py sample > trial.log 2>&1` returned 2,847,203 Ir with the final triggers. `zstd -q --rm sample.cg* trial.cg` compressed the probe dumps.
- `.venv/bin/python val/w46/measure.py cli_easy_slugs > val/w46/slugs.run 2>&1` passed native and profile comparisons.
- `bash val/w46/queue.sh cli_tricky_check data_tricky_toml service_tricky_markdown cli_tricky_check_imports data_tricky_toml_imports service_tricky_markdown_imports` exited 0. Six profiles passed.
- `bash val/w46/queue.sh data_easy_sales service_easy_tokens cli_easy_slugs_imports data_easy_sales_imports service_easy_tokens_imports nothing` exited 0. Six profiles passed.
- `.venv/bin/python val/w46/reference.py > val/w46/reference.log 2>&1` returned six OK results. C and Python source reads used rg and sed at the files and lines in the evidence section.
- `.venv/bin/python val/w46/reader.py cli_easy_slugs` inspected a partial run. `.venv/bin/python val/w46/stats.py cli_easy_slugs` validated the completed trace. `bash val/w46/collect.sh > val/w46/stats.log 2>&1` validated the next twelve. `.venv/bin/python val/w46/stats.py cli_easy_slugs_imports data_easy_sales_imports service_easy_tokens_imports` and `.venv/bin/python val/w46/stats.py nothing` passed. `.venv/bin/python val/w46/stats.py > val/w46/replay.log 2>&1` re-read all thirteen successfully, including binary digest, segment totals, first driver segment and catch count checks. Zero in the control throw columns of this log means no throw instrumentation.
- `.venv/bin/python val/w46/hot.py > val/w46/hot.log` resolved 30 records. `.venv/bin/python val/w46/report.py` produced tables.md, events.tsv and the twelve target self and edge exports. Python stdin checks using stats.load, reader.short, throws.category and csv.DictReader inspected unmatched stacks, consumers, startup sums and counts. Final totals 2,276 throws, 405 rethrows and 131,473,238 Ir. No unclassified throws.
- `.venv/bin/python -m pytest val/w46/test_profile.py` first passed the three-throw test, then passed both tests with all saved traces. No new builds.
- For the following commands P denotes the Bash expansion `val/w46/{categories,measure,reader,build_all,stats,test_profile,reference,hot,report,throws,steps,files}.py`. `.venv/bin/ruff format P` formatted analysis scripts. `.venv/bin/ruff check P` passed after fixing imports, loop captures and the diagnostic exec annotation. `.venv/bin/ruff check --ignore F401 val/w46/*_imports.py` passed. Every import in these controls is deliberately unused.
- `.venv/bin/python -m mypy P` reports one existing error in val/slots.py:12. `.venv/bin/python -m mypy --follow-imports=silent P` passed all 12 files after resolving script imports and completing the reporting modules. `MYPYPATH=targets/vendor .venv/bin/python -m mypy --follow-imports=silent val/w46/*_imports.py` passed all six controls.
- `zstd -qt val/w46/*.zst` exited 0. `.venv/bin/python val/w46/files.py` initially encountered a profile still being written, then listed the completed inventory. `git status --short --untracked-files=no` and `git diff --stat` showed no tracked changes. The compiler and checkers also maintained their usual generated caches. The inventory covers the report and all worker artifacts.
- CI lookup not run under the no-network instruction. Large suites, corpus, make targets-compiled, conformance recording and Nuitka timings not run.

## 3. Not finished

No outstanding builds, traces or comparisons. The exact instruction dividing imports from the following driver statements is bounded as described above. Inlined operations and iterator switch arms have no separate symbols. More precise line or switch-arm attribution would require different instrumentation. No optimization implemented.

## 4. Undecided questions

None. No changes proposed to the dialect or deviations.

## 5. Outside the task

The existing val/slots.py:12 has no type annotation for _KEPT. Strict mypy follows the import and reports var-annotated. Left untouched. No target output mismatch observed.
