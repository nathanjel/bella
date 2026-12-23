# Worker 16 | Remembering personality results
Read CLAUDE.md. Work is confined to this worktree. No network or CI lookup. Starting with existing throw profiles and a phase breakdown before implementation.

Before implementation, decoded the FDE augmentation pointers from readelf --debug-dump=frames and counted ULEB records in .gcc_except_table. In val/throw/probe-after the section is 1,034,526 bytes. f_measure has a 1,132 byte LSDA span (to the next LSDA, including padding), 1,105 bytes of call-site records, 155 records. call(initializer_list) 43/39/7. Both standalone invoke overloads lack an LSDA. getitem 117/113/19 plus cold 11/4/1. module_getattr 412/395/66 plus cold 32/17/3. In nothing-prof module_getattr, call, invoke and getitem have these same counts.

Wrote the four checking tests before implementation. CPython 3.15.2 returned 0 for exits, 12 for exit, 1 for uncaught, 0 for stop. Dropping the temporary during propagation reports ArithmeticError to unraisablehook before the original handler. Callgrind waiting for slot.

## Before building
Callgrind on build/worker5-profile/tagged/nothing-prof, second startup throw. Dumps 31 through 44 total 88,687 through begin_catch, hence 88,648 to entry. Search (25,989) and cleanup (28,729) inclusive personality Ir by frame in stack order. Resume revisits the frame at a different IP, shown separately.

|frame|search|cleanup|on resume|
|---|---:|---:|---:|
|raise|536|536| |
|raise_attribute_error|771|823|335|
|module_getattr|10462|10514|363|
|getattr_impl|13667|13719|2352|
|getattr_site|553|87| |

getattr_impl has 62 records (366 bytes, LSDA span 392), cold 52 (305, 328). The two large frames alone cost 48,362 Ir across both phases before their resumes. 54,718 total personality (33,556 in encoded reader), 54,631 eligible at most, leaving 34,017 plus lookup and replay. Handler cleanup at 87 Ir already restores directly.

libgcc_s offsets identified by objdump. uw_frame_state_for (1d4e0) 19 calls 26,362 inclusive, 4,046 self, including 38 CFA executions (1c050) 13,858 and 19 _Unwind_Find_FDE 7,024 (including 1,699 _dl_find_object). Context updates 1e470 14 calls 4,306. uw_init_context 1e8a0 costs 1,657 on raise and 1,642 on each of three resumes, including their frame work. __cxa_allocate_exception 37 before the interval, __cxa_throw 44,531 including RaiseException 44,468 (18 self), begin_catch 39, end_catch on rethrow 34 and final end_catch 1,528 (21 self, includes releases). These costs overlap. Removing one unnecessary cleanup saves one such restart plus revisiting the landing pad and context install (1ba80 costs 1,202 on the three resumes together). Eliminating a native frame also saves its search and cleanup CFA/FDE work (~1,387 each on average). The earlier core.cpp change does this for the raise helper. No generic way to skip the CFI work from a personality, which receives the computed context. Reusing computed frame states would require control of libgcc's unwinder and still need live registers. Building only personality memory.

## Implementation
Added runtime/src/unwind.cpp, Linux x86-64 LP64. ABI offsets via a local layout and byte copies. Four exact type_info identities. Unknown version, non-primary exception, extra phase flags (including handler and force), IP-before-instruction, unrepresentable result and non-identity adjustment are left with the library. Adjusted object and exception register are regenerated for the current throw. Table is 2 x 2048 entries of 56 bytes, 224 KiB per thread in executable TLS, zero-initialized, no synchronization needed in phase 4. ASLR changes no key within a run. No persistence. No code unloading today. Invalidate all threads' entries before dlclose or restrict sites to permanent mappings if that changes. pipeline/build.py links libbella.a first with whole-archive and dynamic libstdc++/libgcc_s. No static link mode. A static libstdc++ link would need to omit this member or change resolution (no RTLD_NEXT provider).

First gdb attempt in the sandbox set its breakpoint but ptrace was denied before start. Focused test wrapper queued. Ruff and mypy passed on the test.

Initial val/wtest.py (test_throw_memory, test_throw_cost, test_exception_release, test_traceback_lines) failed to compile in all nine tests. GCC 16 rejects __builtin_eh_return_data_regno in constexpr initializers. Changed both to inline functions. No expectations changed. Waited 78 minutes for this slot.

## Binding and probes
Native probe passed, including repeated throws of AttributeError, TypeError, NotImplemented, int, dependent rethrows and a foreign exception, also under ASan + UBSan with BELLA_CHECK_UNWIND. LD_DEBUG=bindings on probe and micro-new shows libstdc++.so.6 binding __gxx_personality_v0 CXXABI_1.3 to the executable and the executable looking the symbol up in libstdc++. nm -D micro-new has T at 0x6d70d0, readelf Type EXEC. A link probe wrapped _Unwind_GetIPInfo (the wrapper calls this in the executable), recording IPs in m_main::f_measure, f_leaf, f_descend, raise_index_error, getitem, invoke_moving and module_getattr. The native streambuf probe recorded 40 calls at three IPs in libstdc++ std::ostream::put. GDB resolves the wrapper symbol and sets a throw catchpoint and breakpoint. Baseline trace in val/mem/old.ips confirms the 13 frames above (use IP-1, in particular 0x43faa0 is just past the cold part of raise_attribute_error).

## Microbenchmarks
val/throw/batch.py with just routes 0,1,5 and N=1 then 101. f_measure intervals differenced and divided by 100. Depth 5 is four descend callers and leaf. Whole iteration includes the loop, normal work and Python handling. Per initial C++ throw divides that by the throw count, including work due to rethrows. Attribute has two throws and two rethrows per operation. Sequence end is caught in the iterator. Controls make no throws. Unwind includes RaiseException and Resume. Both main units identical (cmp). New f_measure 157 records in 1,124 bytes. No pinning.

|case|depth|throws/op|Ir/op before|after|Ir/throw before|after|unwind/op before|after|
|---|---|---:|---:|---:|---:|---:|---:|---:|
|list|local|1|50913|38479|50913|38479|42369|29793|
|list|1|1|83619|55968|83619|55968|72828|45186|
|list|5|1|196644|128248|196644|128248|176462|108092|
|dict|local|1|47756|36288|47756|36288|39191|27732|
|dict|1|1|81686|54683|81686|54683|70862|43731|
|dict|5|1|194711|126809|194711|126809|174496|106650|
|attribute|local|2|123618|85704|61809|42852|110778|72866|
|attribute|1|2|158205|104145|79102|52073|143106|89065|
|attribute|5|2|271188|176430|135594|88215|246740|151997|
|next|local|1|74830|46675|74830|46675|66122|38007|
|next|1|1|110268|65058|110268|65058|99326|54155|
|next|5|1|223231|137326|223231|137326|202960|117099|
|raise|local|1|33239|24026|33239|24026|25121|15917|
|raise|1|1|69539|42178|69539|42178|59183|31842|
|raise|5|1|182533|114481|182533|114481|162817|94809|
|sequence|local|1|87802|68284|87802|68284|79586|60077|
|sequence|1|1|88533|69135|88533|69135|79586|60206|
|sequence|5|1|89859|70462|89859|70462|79586|60206|
|getattr-default|local|0|1703|1676|–|–|0|0|
|getattr-default|1|0|1999|1972|–|–|0|0|
|getattr-default|5|0|3328|3301|–|–|0|0|
|hasattr|local|0|1755|1769|–|–|0|0|
|hasattr|1|0|2051|2067|–|–|0|0|
|hasattr|5|0|3380|3394|–|–|0|0|
|get|local|0|820|820|–|–|0|0|
|get|1|0|1114|1114|–|–|0|0|
|get|5|0|2443|2443|–|–|0|0|

## Targets
Same checkout and main text (byte-checked), exact typed builds. Only the unwind member varies. Target arguments, directory, environment, expected stdout, stderr and status from targets/run_targets.py and targets/expected. Checked each with BELLA_CHECK_UNWIND and profiled each old and new with Callgrind serially. Personality Ir counts only edges from libgcc. The last column of measure.log adds the nested call of the same symbol again. The table removes that overlap.

|target|throw|rethrow|whole old|whole new|saved|unwind old|unwind new|personality old|personality new|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|cli_easy_slugs|206|32|140334295|137671734|1.90%|10690699|8030082|3597451|945038|
|cli_tricky_check|857|125|312234453|297239696|4.80%|56078531|40232935|17863246|1999661|
|data_easy_sales|290|33|179772327|175496302|2.38%|16994999|12572541|5535339|1105457|
|data_tricky_toml|435|75|276056464|268875472|2.60%|25978738|18759025|8464280|1280143|
|service_easy_tokens|236|53|182065068|178269154|2.08%|13790630|10052842|4899180|1170802|
|service_tricky_markdown|1264|87|439900434|414393256|5.80%|91383768|66145474|28111660|3000974|
|Sum|3288|405|1530363041|1471945614|3.82%|214917365|155792899|68471156|9502075|

Wall ms, one warmup each then 20 per binary, alternating order in pairs, subprocess start to finish with output capture, unpinned shared machine. Median (min to max).
* cli_tricky_check old 133.803 (121.608 to 202.600)
* cli_tricky_check new 133.441 (118.613 to 192.153)
* service_tricky_markdown old 605.469 (302.749 to 752.655)
* service_tricky_markdown new 561.621 (282.726 to 778.996)

Saved 58,417,427 instructions overall, 59,124,466 in RaiseException + Resume (27.51%), 58,969,081 in personality including helpers. The current baseline includes both earlier workers' commits and has 214.9M unwind Ir vs the older census's 233M. No change in throw or rethrow counts. Markdown median fell 7.24%, check 0.27%. The samples vary too much to attribute a precise wall speedup. Non-throwing microbenchmarks differed by up to 27 instructions per operation with zero unwinder calls. invoke_moving has two LSDA records, 11 bytes in a span of 15, in micro-new. All 18 sets of micro dumps reconciled to their process totals.

All four object-test targets compile standalone programs against the object header, without linking runtime/src/unwind.cpp. The separate probe-san links the new source into a sanitized executable to cover that combination too.

## 1. Files changed or added
* runtime/src/unwind.cpp — personality wrapper, thread-local memory and BELLA_CHECK_UNWIND comparison.
* pipeline/tests/test_throw_memory.py — build checking archive from keyed source copy, compare status and output with CPython using D-06 for uncaught and assert exact exit 70 diagnostic separately.
* pipeline/tests/throw_memory/exits.txt — repeated handler, propagation, return, replacement, re-raise, finally, with and finaliser exits, generator close and throw, recursion and both end protocols.
* pipeline/tests/throw_memory/exit.txt — repeated SystemExit then process exit.
* pipeline/tests/throw_memory/uncaught.txt — repeated handler and uncaught traceback.
* pipeline/tests/throw_memory/stop.txt — unsupported attribute override at runtime.
* val/REPORT.md — findings and handoff.
* val/mem/slot.py — run a standalone measurement with slots.held().
* val/mem/phase.py — sum the second throw and break down the personality and unwinder.
* val/mem/tables.py — read ELF sections and count call-site records by FDE.
* val/mem/frames.gdb — live debugger commands for the baseline.
* val/mem/measure.py — run serial builds, probes, time samples, Callgrind and object tests in the machine slot. Uses pipeline.build directly as wbuild does, suppresses old binary pruning, and switches SOURCES for comparison without changing the checkout.
* val/mem/micro.py — val/throw/batch.py with measurement counts and depths selected.
* val/mem/native.sh — compile and run the standalone probes.
* val/mem/bind.sh — check the new program's bindings and debugger symbol.
* val/mem/probe.cpp — native exception, library stream, dependent and foreign exception probe.
* val/mem/trace.cpp — link probe recording site addresses through _Unwind_GetIPInfo.
* val/mem/oldtrace.cpp — log the old throw's phases and frame IPs.
* val/mem/summary.py — reconcile process totals and write the target tables.
* val/mem/results.md — generated target tables included above.
* val/mem/ARTIFACTS.tsv — one line per generated probe, binary, log and dump in val/mem. Normal build, checker and pytest caches and slot temporary files excluded.

## 2. Commands and results
* git status --short, git log -3 --oneline, git diff --check — started at 443b395, only val untracked initially. Diff check clean.
* .venv/bin/python -V — Python 3.15.2.
* ldd val/throw/probe-after, readelf -Wr /lib64/libstdc++.so.6, objdump -d on /lib64/libgcc_s.so.1 and /lib64/libstdc++.so.6 — dynamic GNU libraries, personality relocation and helper offsets as above.
* readelf -SW, readelf -wf and nm -nC on build/worker5-profile/tagged/nothing-prof, .venv/bin/python val/mem/tables.py build/worker5-profile/tagged/nothing-prof val/throw/probe-after and again on val/mem/micro-new — counts above.
* .venv/bin/python val/mem/slot.py valgrind --tool=callgrind --vgdb=no --dump-before=__cxa_allocate_exception --dump-before=__cxa_throw --dump-before=__gxx_personality_v0 --dump-after=__gxx_personality_v0 --dump-before=__cxa_begin_catch --dump-after=__cxa_begin_catch --dump-before=__cxa_end_catch --dump-after=__cxa_end_catch --callgrind-out-file=val/mem/base build/worker5-profile/tagged/nothing-prof — 35,579,729 total, second throw exactly reproduced. Callgrind takes the after trigger when both are given.
* .venv/bin/python val/mem/phase.py and with interval pairs 31 44, 30 30, 50 50, 56 56, 38 38, 40 40, 42 42 — phase, allocation, rethrow and release costs above.
* .venv/bin/python val/mem/slot.py gdb -nx -batch -x val/mem/frames.gdb build/worker5-profile/tagged/nothing-prof — sandbox ptrace denied. Used native tracing too.
* PYTHONHASHSEED=0 .venv/bin/python -P -s on each pipeline/tests/throw_memory/*.txt — exits 12, 0, 0, 1 in filename order.
* .venv/bin/python val/wtest.py pipeline/tests/test_throw_memory.py pipeline/tests/test_throw_cost.py pipeline/tests/test_exception_release.py pipeline/tests/test_traceback_lines.py — first run nine compile failures as above.
* PYTHONPATH="$PWD/targets/vendor" PYTHONHASHSEED=0 PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1 BELLA_FIDELITY=exact BELLA_TYPED=on .venv/bin/python -u val/mem/measure.py native buildmicro bind micro build targets object — failures [], complete output in val/mem/measure.log. Subcommands below.
* bash val/mem/native.sh — g++ probe and probe-san passed. LD_DEBUG=bindings, --wrap=_Unwind_GetIPInfo and LD_PRELOAD trace found frames as above. addr2line -Cfe build/worker5-profile/tagged/nothing-prof 0x43fa9f — cold raise_attribute_error.
* bash val/mem/bind.sh — LD_DEBUG=bindings, nm -D, readelf -h and gdb catch throw / break __gxx_personality_v0 resolved. cut and addr2line on micro.ips — generated and runtime sites confirmed. readelf -Ws on unwind object — 0x38000 TLS.
* valgrind --tool=callgrind --vgdb=no (arguments and exact loops in measure.py) — 18 micro processes and 12 target processes completed. cmp micro-old.cpp micro-new.cpp and inline Python dump-total and throw-count checks — all matched.
* .venv/bin/python val/mem/summary.py — 12 target totals reconciled, identical main C++ across the three builds of each, all six checking processes matched, both pairs of 20 warm samples recorded.
* make object-test-lockstep — passed 3000 and 3009 operations.
* make object-test-sanitized — passed 1020 and 1029 operations with ASan and UBSan.
* make object-test-reentrancy — header == CPython with ASan and UBSan.
* make object-test-state — header == model with ASan and UBSan.
* Same .venv/bin/python val/wtest.py invocation after the register fix — nine passed (four new, five existing), val/mem/retest.log. The uncaught comparison uses the existing conformance mask for D-06. CPython includes source echoes and Bella omits them. Stop checks the entire Bella diagnostic and the CPython success result separately.
* .venv/bin/ruff check pipeline/tests/test_throw_memory.py val/mem/*.py — all checks passed. The measurement helpers initially had lint errors, fixed with ruff check --fix, ruff format and explicit edits.
* .venv/bin/python -m mypy pipeline/tests/test_throw_memory.py — success, one file.
* .venv/bin/python -m mypy val/mem/{measure,phase,tables,slot}.py — initially missing annotations in the measurement scripts and _KEPT in supplied val/slots.py. Added local annotations. .venv/bin/python -m mypy --follow-imports=silent val/mem/{measure,phase,tables,slot,summary}.py — success, five files. micro.py is an untyped benchmark input, run with BELLA_ORACLE=off.
* .venv/bin/python val/mem/slot.py gdb -nx -batch with debuginfod disabled, catch throw, break __gxx_personality_v0 and run on val/mem/probe — escalated retry rejected by approval system with “approval request failed”. No live trace.

## 3. Not finished or not run
Live GDB execution not verified, as above. No full suites, conformance corpus, CI, baseline updates, or other targets run. No new conformance case. Static linking and unload not run. No other change outstanding.

## 4. Questions not decided
None. No language rule or deviation change.

## 5. Outside the task
No additional compiler defect observed. The longest wait for a worker slot exceeded the suggested 45 minutes. Shared-host timings varied substantially within both 20-pair runs.
