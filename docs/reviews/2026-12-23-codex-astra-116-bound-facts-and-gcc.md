# Worker 32 — bound facts and GCC

**Leave the compiler unchanged.** GCC did not add tests on the three hot paths. The extra instructions are register copies, spills and branch padding. The inline helper leaves the fib and dicts hot paths unchanged. The builtin variant saves padding in fib but adds 791,933 instructions in mandel, versus a 20,709-instruction difference between repeat runs. Neither passes the adoption criterion.

The checked experiment passed 81/81 cases in C-2, C-6 and C-9 and both specified targets. An intentionally empty slot stopped with the local's name. The two existing bound test modules passed all 130 tests. Experiments, the checking switch and their tests live only under val/. No shipped switch or change in behaviour.

## Paths executed

The pass changed three view checks and one counted load in fib. All four occur below boxed_0. The guarded typed path returns before that label. Both 300,000-iteration counted range loops are also identical in the generated C++. The changes are in the unused boxed loops and one post-loop load in each function. None of the changed checks dominates the typed loop or the recursive call.

GCC 16.2.1 20261029 (Red Hat), project flags including -O1 and -Wa,-mbranches-within-32B-boundaries, Valgrind 3.28.1. Ranges are hexadecimal and end-exclusive. The annotated .asm files in val/bound32/evidence.zip give a count beside every instruction. The counts include recursive contexts and exclude inclusive call-edge costs. For loops, addresses executed more than 100 times separate the hot code from setup and exit. Prefixes like cs count with their instruction. Padding includes xchg %ax,%ax.

| function | off range [start,end) | on range | self off | self on | change in hot code |
|---|---|---|---:|---:|---|
| f_fib_body | 2104965..2105f5d | 2096da5..20982db | 101699285 | 103923956 | +1589050 mov, +635621 nop |
| f_strings | 2114a4e..2118666 | 20a693a..20aa562 | 95100183 | 95400183 | -600000 mov, +900000 nop |
| f_dicts | 2110e1d..2114a4e | 20a2e4c..20a693a | 126055133 | 127249128 | +300000 mov, +894001 nop |

The proposed explanation is refuted here. The exact-int arm of fib takes all 635621 calls. The off build's boxed entry 2104b4f and its n zero test at 2104b60 have zero hits. On adds two copies at each recursive result's release of the function reference (20972d0 and 20974bd mov %esi,%r15d, 20972e5 and 20974ce mov %r15d,%eax) plus 2097332 mov %rax,%r15 at the second global load. Each executes 317810 times. Off loads and decrements in %r15d directly. The extra nopl at 2097038 after setle runs 635621 times. Other padding moves around with zero net change. 5 × 317,810 + 635,621 = 2,224,671. There are exactly 11441166 test, 9534305 je and 6991825 jne in both, with no change in any hot opcode total except mov and padding.

strings spends 95099920 -> 95399920 in its loop. Off executes four padding instructions per iteration, on seven (20a72fc, 20a79d7, 20a7b37, 20a7e5d, 20a823c, 20a839c, 20a873d). On avoids four moves around hex but gains the spill and reload of the list tag mask at 20a8899 and 20a87c0. The balance is +1/iteration. The same 263 instructions run outside the loop by count.

dicts spends 126054908 -> 127248909 in its loop. On spills the tagged counter at 20a4d32 mov %rax,-0x230(%rbp), 300000 times. Padding 2409999 -> 3304000 (including 20a3f9b, 299000 times and 20a4d9e, 300000 times). Six fewer instructions outside it. The whole row varies also in called functions. No net test or branch change in either hot loop. The assembler pads branch boundaries under PROGRAM_FLAGS. No bound proof in the fallback can justify dropping an earlier typed-path test.

The dicts process used 3,863,819 fewer instructions with the pass on despite its own function costing 1,193,995 more. A Str const* keyed std::_Hashtable used 4,226,898 fewer. In the first-read control that table used 4,207,055 more than on, with identical annotated assembly in f_dicts. Whole-process differences can include allocation and pointer-dependent costs. The two-run noise estimate does not capture every source of variation.

## Full builds, whole-process Callgrind Ir

All builds used this tree. Off is BELLA_BOUND=off. On is the current compiler. Repeat reruns the same On binaries. Helper uses rt::known_bound with [[assume(!value.is_unset())]]. Direct uses if (slot.get().is_unset()) __builtin_unreachable() at every marked load. Both reach program, staged, annotation, library and prelude units. The final two columns are changes from On. Noise is the absolute difference between On and Repeat divided by On.

One unpinned Callgrind process at a time, PYTHONHASHSEED=0, one repetition per benchmark. Row names and results agreed with CPython 3.15.2, excluding the timing field. Both drivers ran with targets.run_targets.env_for(0), targets as cwd and the target manifest arguments. All runs agreed with the recorded stdout, stderr and status. Each total was checked against both the .cg file and the Valgrind log.

| Row | Off | On | Repeat | Helper | Direct | Noise | Helper Δ | Direct Δ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| fib | 187,915,850 | 190,113,002 | 190,074,337 | 190,001,313 | 188,707,965 | 0.0203% | -0.0587% | -0.7391% |
| strings | 658,161,753 | 658,437,174 | 658,350,324 | 658,113,678 | 658,024,091 | 0.0132% | -0.0491% | -0.0627% |
| dicts | 1,012,781,339 | 1,008,917,520 | 1,008,439,101 | 1,011,472,561 | 1,008,876,567 | 0.0474% | +0.2532% | -0.0041% |
| loop | 217,024,156 | 216,805,041 | 216,820,410 | 216,864,441 | 216,819,829 | 0.0071% | +0.0274% | +0.0068% |
| methods | 492,886,683 | 492,471,698 | 492,807,093 | 492,735,152 | 492,729,613 | 0.0681% | +0.0535% | +0.0524% |
| sort | 435,770,081 | 435,524,432 | 435,650,675 | 435,581,580 | 434,324,206 | 0.0290% | +0.0131% | -0.2756% |
| json | 246,796,111 | 246,196,541 | 246,176,173 | 246,134,431 | 246,111,607 | 0.0083% | -0.0252% | -0.0345% |
| mandel | 256,949,611 | 241,998,340 | 242,019,049 | 242,025,627 | 242,790,273 | 0.0086% | +0.0113% | +0.3272% |
| nbody | 222,172,283 | 219,528,680 | 219,520,864 | 219,551,463 | 218,841,501 | 0.0036% | +0.0104% | -0.3130% |
| spectral | 82,458,617 | 81,690,853 | 81,716,905 | 81,699,906 | 81,586,906 | 0.0319% | +0.0111% | -0.1272% |
| matmul | 100,344,725 | 98,835,810 | 98,900,930 | 98,862,276 | 98,696,826 | 0.0659% | +0.0268% | -0.1406% |
| collatz | 103,783,818 | 98,919,203 | 98,924,601 | 98,904,224 | 98,858,188 | 0.0055% | -0.0151% | -0.0617% |
| sieve | 104,543,135 | 98,477,674 | 98,516,124 | 98,480,751 | 98,075,955 | 0.0390% | +0.0031% | -0.4079% |
| words | 66,066,010 | 66,289,641 | 66,307,603 | 66,266,220 | 65,949,263 | 0.0271% | -0.0353% | -0.5135% |
| cli_easy_slugs | 116,488,788 | 116,185,133 | 116,174,300 | 116,275,296 | 116,171,314 | 0.0093% | +0.0776% | -0.0119% |
| service_tricky_markdown | 370,670,131 | 369,999,021 | 369,634,549 | 369,711,336 | 369,165,123 | 0.0985% | -0.0778% | -0.2254% |

For fib and dicts, the helper and On have identical instructions and relocations in the object files. Their self counts stay 103,923,956 and 127,249,128. In strings, two additional moves and three fewer padding instructions per iteration save 300,000. The whole dicts process grows by 2,555,041, including 1,586,152 in _mi_malloc_generic.

Direct saves 1,271,241 padding instructions in fib. Its mov and test totals do not improve. It saves 300,001 instructions in strings and one outside the dicts loop. The whole dicts gain is below noise. In mandel the self count is 185,545,851 for both runs of On and the helper, 186,364,028 for Direct. The hot code adds 1,582,636 unconditional jumps and loses 764,538 padding instructions. That function alone regresses by 818,177.

## Main unit controls

Only the generated main unit for rows.py changed in these four builds. Dependencies stayed at On. Each ran fib, strings and dicts under Callgrind. All checksums agreed.

| Main unit control | fib self | strings self | dicts self | fib total | strings total | dicts total |
|---|---:|---:|---:|---:|---:|---:|
| [[assume(nonzero)]] | 103923956 | 95400183 | 127249128 | 190076570 | 658388029 | 1008606960 |
| __builtin_unreachable on zero | 102652715 | 95100182 | 127249127 | 188832408 | 658137096 | 1008070542 |
| [[assume(object or small or float word)]] | 103923956 | 95400183 | 127249128 | 190012269 | 658409849 | 1008294412 |
| [[assume(nonzero)]] first marked read per local per emitted function | 103923956 | 95400183 | 127249128 | 190099478 | 658429367 | 1013735520 |

The three attribute forms give identical annotated assembly to On for all three functions. Stating all the tags or repeating the assertion gives no evidence of an advantage. The first-read experiment keeps only the first written mark per local per emitted function, 52 sites versus 93. It tests omission, without inferring dominance after a store or join. The builtin control gives the same self counts as full Direct.

## Safety

A false assumption would introduce undefined behaviour. Obj::is_unset tests word == 0. is_object additionally checks the low tag bits. A marked load can be a pointer, a small integer or a float word. No particular tag is proved.

* pipeline/build.py runs bound after lifetimes and views. wf2.check(lifetimes=True) runs before emit_module. _Checker.bound independently verifies name eligibility and rejects marks in unreachable loop else suites. _needed follows demands backwards through joins, loop edges, moves, deletion and cleanup to parameters and successful stores.
* eval2 is a separate test leg. It checks every marked Let and Do, tracks hidden-slot occupancy independently of None and remembers BrokenBound even if caught.
* test_bound.py plants false marks across control flows, name kinds and every unmarked read in C-9-27. test_bound_hidden.py exercises moves, cleanup, failed patterns and reraises and bypasses wf2 to test eval2.
* The isolated helper replaces the removed view test at the load and returns the slot word for counted reads. BELLA_CHECK_BOUND=on in probe.py selects a check and abort in that same helper. The define is in the runtime, vendored, allocator, prelude, library and program unit flags. The probe source, mode and check state distinguish text, link and binary note keys through _ways. The checked and unchecked main C++ matched before preprocessing. The direct variant was measured separately. No production assumption was installed.

## 1. Files added and why

No tracked files edited. All kept work is local validation material. The archives use worktree-relative paths.

- val/REPORT.md — findings, measurements, verification and disposition.
- val/bound32/probe.py — isolated helper, checking build and alternative statements under private build keys.
- val/bound32/test_proposal.py — standalone checks of the emitted counted and view forms, unmarked and pass-off cases, keys and flags. Written before the probe.
- val/bound32/measure.py — sequential Callgrind driver with reference and recording comparisons.
- val/bound32/disasm.py — join symbol ranges and objdump instructions to Callgrind self counts.
- val/bound32/counts.py — compare exclusive function costs and opcode frequencies.
- val/bound32/check.py — negative check, target runner and separate preparation of checked case binaries.
- val/bound32/controls.py — main-module controls with unchanged dependencies.
- val/bound32/direct.py — full direct variant, with its own keys.
- val/bound32/evidence.zip — 180 entries including the running report, scripts, reference results, emitted C++, assembly with execution counts, logs and checked case results.
- val/tmp/bound32-raw.zip — scratch copies of the binaries and profiles, plus temporary assembly from the cold-build timeouts. The normal build cache is left alone.

## 2. Checks and results

Commands ran from the worktree root. Below, PY is .venv/bin/python, V is val/bound32, DRIVERS is targets/drivers/cli_easy_slugs.py targets/drivers/service_tricky_markdown.py. The per-process commands are in the archived logs. The common flags were valgrind --tool=callgrind --dump-instr=yes --compress-pos=no --callgrind-out-file=... --log-file=... . Commands repeated without a change of result are listed once.

- g++ --version, valgrind --version, .venv/bin/python -V — GCC 16.2.1, Valgrind 3.28.1, CPython 3.15.2.
- BELLA_BOUND=off PY val/wbuild.py off bench/rows.py — built off first.
- TMPDIR="$PWD/val/tmp" PY - (oracle.program_types, build.to_cpp on/off for both row files), diff -u, sed and rg of the previews — 26 bound and 67 load_fast calls off in rows.py, zero on. typed2.py had 132 and 89 off, zero and one on.
- PY V/measure.py cpython — ran PYTHONHASHSEED=0 PY -P -s on the 14 rows and used the target environment for both drivers. All passed.
- PY val/wbuild.py on bench/rows.py — built on.
- PY V/measure.py off,on fib strings dicts — six passed.
- PY val/wbuild.py on val/typed2.py and BELLA_BOUND=off PY val/wbuild.py off val/typed2.py — both built. cmp of all four emitted files against the previews matched.
- PYTHONPATH="$PWD/targets/vendor" BELLA_BOUND=on PY val/wbuild.py on DRIVERS — two built.
- PYTHONPATH="$PWD/targets/vendor" BELLA_BOUND=off PY val/wbuild.py off DRIVERS — two built.
- PY V/measure.py off,on loop methods sort json mandel nbody spectral matmul collatz sieve words cli_easy_slugs service_tricky_markdown — 26 passed.
- PY V/measure.py on.repeat — 16 passed.
- PY V/test_proposal.py — failed before implementation, missing probe. Passed afterwards, including BELLA_CHECK_BOUND=on PY V/test_proposal.py.
- PYTHONPATH="$PWD/targets/vendor" PY V/probe.py bench/rows.py val/typed2.py DRIVERS — four built. rg -c 'rt::known_bound' bench/rows-known.cpp gave 93.
- PY V/measure.py known — 16 passed.
- BELLA_CHECK_BOUND=on PYTHONPATH="$PWD/targets/vendor" PY V/probe.py bench/rows.py DRIVERS — three built. cmp bench/rows-{known,checked}.cpp matched. strings bench/rows-checked found the diagnostic.
- BELLA_CHECK_BOUND=on PY V/check.py bad targets C-2- C-6- C-9- — negative test stopped by SIGABRT with "bella: BELLA_CHECK_BOUND: unbound local 'misplaced_name' marked bound". targets/run_targets.py check --target cli_easy_slugs --target service_tricky_markdown --runner "drivers/{name}-checked {argv}" passed both. Cold compilation hit the 120-second harness timeout. Initial counts 3/9, 5/45, 13/27, exit 1.
- BELLA_CHECK_BOUND=on PY V/check.py warm C-2- C-6- C-9- >val/bound32/families.log 2>&1 — prepared all binaries before conformance/harness.py check --filter PREFIX --runner ..., preserving the case timeout and argv. grep passed confirmed 9/9, 45/45, 27/27. Exit 0.
- PY val/wtest.py pipeline/tests/test_bound.py pipeline/tests/test_bound_hidden.py — 130 passed.
- PY V/controls.py — four builds, 12 rows passed. rg -c and cmp confirmed the site counts and identical annotated assembly of the three attribute controls. cmp and sha256sum of rows-attribute and rows-on differed as complete binaries.
- PYTHONPATH="$PWD/targets/vendor" PY V/direct.py — four built and 16 passed. cmp bench/rows-{unreachable,direct}.cpp matched. rg of the decimal prelude confirmed the builtin there.
- PY V/disasm.py TAG — off on, on.repeat, known, attribute, unreachable, tags first, direct. nm -CS --defined-only and objdump -d --no-show-raw-insn -C with symbol start and stop. All counted instructions matched. The first read of known-dicts was before profile completion and was discarded. Reran after completion.
- nm -CS build/compiled/units/rows-????????????????.o and objdump -dr -C over .text [174e5,18a1b) and [2358c,2707a) of rows-2426f387a416d18c.o and rows-a07d32e09c7e421b.o — identical fib and dicts bodies. awk, sed, diff and Python counters over executed instructions gave the move and padding changes above.
- PY V/counts.py off on fib strings dicts, repeated for on vs on.repeat, known, unreachable and direct — exclusive counts sum to whole profiles. PY V/counts.py on first dicts — 4,818,000 more overall, zero hot change.
- PY V/counts.py on direct mandel and PY V/counts.py on on.repeat mandel, PY - using disasm.disasm for f_mandel in typed2-on and typed2-direct — confirmed the regression inside mandel.
- PY - comparing each log's Collected to profile totals — all 80 full-build entries agree.
- .venv/bin/ruff check val/bound32/*.py — clean, including the final eight files.
- PY -m mypy val/bound32/*.py — only val/slots.py:12, an unannotated _KEPT in the supplied wrapper. PY -m mypy --follow-imports=silent val/bound32/*.py passed all eight. Earlier subsets also passed after correcting an implicit re-export in check.py.
- PY - using zipfile.ZipFile.testzip() and file sizes before collecting temporary outputs — passed. The small archive has 180 entries including 29 annotated disassemblies and the original progress notes. The scratch archive has 122 entries including 92 raw Callgrind profiles.
- git diff --stat, git diff --check and git status --short — no tracked diff, only the original untracked .venv and val/ entries.

## 3. What is not finished

No outstanding measurement or requested check. No candidate met the gate. The production emitter, build switches, pipeline tests and design documents were deliberately left unchanged. The checking mode is available in the experiment only. No new conformance case was needed. Full suites, full corpus, remaining four targets, CI query and new-case recording and lint were not run.

## 4. Questions not decided

None. The measurements require no new L2 rule, deviation or choice of CPython behaviour.

## 5. Outside the task

The supplied val/slots.py:12 has no type annotation on _KEPT under strict mypy. In this tree pipeline/tests/test_throw_memory.py injects BELLA_CHECK_UNWIND. The experiment used BELLA_CHECK_WORDS as the build flag example. The bound pass description is in docs/l2.md section 5 and docs/emitter.md. I did not find the named paragraph in this checkout of docs/design.md. The previously reported test_loop_edge.py digest issue was not run.
