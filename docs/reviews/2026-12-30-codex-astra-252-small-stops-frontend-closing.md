# A252 · Closing review of 52f9ac3e over 6e896f5e

**Both A246 holds are lifted.** No new discrepancy in the reviewed changes. The conservative refusal costs five entirely successful programs plus three mixed programs with a successful path in this matrix. The pinned standard library contains zero methods using the combination.

Read CLAUDE.md, all of A246 including its two closing holds, w175b's account, the commit diff and the local RL-319 and RL-1147 entries. Reference is .venv CPython 3.15.2. All paths to observations below are relative to val/a252. No network, suites, corpus, targets, debugger, tracing, core files or git writes. PYTHONHASHSEED=0, PYTHONDONTWRITEBYTECODE=1, BELLA_ORACLE=off, TMPDIR under this directory. build.sh uses val/wbuild.py with the shared slot and redirects pipeline.build.BUILD here via local/sitecustomize.py. First preflight showed 156G available.

## 1. Generic defaults

defaults.py is an independent combined probe. _tmp uses one module counter starting at zero across prefixes. A skipped spelling consumes its number. The first generic allocates _params0, so its first candidate is `_default1`. All three raw capture fields are now reserved before any generation. Key observations use string lookups and co_varnames so that an ordinary Name in the source cannot accidentally protect a capture.

Both parent evaluators lose the captures at suffixes 1, 4, 5, 8, 9 and 10 in globals and in the module functions' code names. They also lose Box's attributes 13–15 and method captures 13–15 and 18, maker's and inside's 21–23 and Deep's 26–27 (26 in the method). Current L1, L2 and C++ match all 13 CPython lines including the full reserved run 1–11 and near misses `_default01`, `_default1_` and `_default`. The first hidden argument is now _default12. See defaults.{old,new,cp,l1,l2,bin,pl1,pl2}. One, two and three defaults, required and optional keyword-only slots, class and enclosing T, positionals, overrides, walrus, for, exception target, import alias, global, nonlocal, class attribute and call keywords all retain their values.

ids.py makes 14 small files for CPython, L1 and L2, so every binding in isolation gets a real chance to collide at _default1. All agree. The twelve exact forms (including an isolated keyword, an unused declared global and all four patterns) advance both generated names to 2 and 3. Reserving 1 as a type parameter and 2–4 as captures moves them to 5 and 6. Near misses alone leave 1 and 2. See ids.log.

## 2. Deleted first argument of super()

receivers.py generates 64 standalone methods as cases/fNN.py. CPython's 87 calls are in cases/*.cp. group.py puts all methods the shared frontend accepts into mix.py, with a normal run and one argument per guarded stop. In rows 45–48 the combined program places the guards first so the parent's flags are exactly _deleted0 through _deleted3. The four patterns binding falsy values are a simple capture, a star, a mapping rest and an as-pattern. HEAD starts at _deleted4. A lambda or comprehension cannot contain a nonlocal declaration or del statement directly. Rows 13, 15 and 16 invoke a nonlocal eraser from a lambda, list comprehension and generator expression.

The shared lower() refuses 24 methods against 5 on the parent. See emit.old and emit.new. All 19 new refusals name `super() after deletion of the first argument`. The cost includes an unused eraser (29), erasing after saving the proxy (30 and 59), rebinding before the call (31), and an erasing branch returning early (58). The lexical test follows free variables through code constants without trying to prove which calls execute. Reading that cell or deleting a separate binding does not trigger the new refusal.

stdlib.py scanned every Python source under the pin's sysconfig stdlib outside test directories. Of 695 standard library sources, 472 functions with positional parameters or varargs contain a super call, including nested calls and explicit arguments. Zero even syntactically contain del of the first parameter or an exception target of that spelling. An independent compiled-code check covers 471 code objects with positional arguments and super in names, locals or cells, checking direct deletion and nested free-cell deletion. Zero candidates. The 404 additional sources in site-packages also give zero by either check. See stdlib.log. There is no demonstrated use of the refused combination in this installation.

### Receiver table

The inputs are flag 0 then 1 when paired. R is RuntimeError("super(): arg[0] deleted"), N is RuntimeError("super(): no arguments"), U is UnboundLocalError and T is TypeError. The programs catch exceptions to print their type, plus the RuntimeError message. Count success at the call itself, before the observation handler.

* B means Unsupported at the shared frontend, before a binary can be emitted. Both evaluator commands stop with exit 70 and empty stdout. “old” means already refused on 6e896f5e.
* G means exit 70 at runtime with `bella: refused: super() after deletion of the first argument`. The output before it must match CPython. An exception handler cannot catch this stop.
* = means the result matches CPython exactly. See individual.log, group.log, binary.log and verify.py for comparisons.

Of the newly refused programs five have no failing CPython call at all (29–31, 58–59). Three more lose a successful run (12, 15, 62). These eight programs lose nine successful calls, since both inputs to 58 succeed. Including the pre-existing mixed cell refusal at 40 makes ten successful calls lost in all. This is the conservative cost allowed for S39 by A246. A simple mixed local keeps the live path, including S41-style collisions. A read-only capture is allowed on its own and around a provably live call. Row 40 still has a separate, ambiguous direct deletion.

| Row | Method | CPython | Bella |
|---:|---|---|---|
| 1 | del before | R | B (old) |
| 2 | del after | 63 | = |
| 3 | plain branch | 63 / R | = / G |
| 4 | early return | 63 / 4 | = |
| 5 | loop top | 63 / R | = / G |
| 6 | loop exit | 63 / R | = / G |
| 7 | finally deletes | 63 | = |
| 8 | finally reads | 63 / R | = / G |
| 9 | del in finally then bare | R | B (old) |
| 10 | direct attribute | U | = |
| 11 | nested only | R | B |
| 12 | nested then own | 63 / R | B |
| 13 | nonlocal via lambda | R | B |
| 14 | class nonlocal | R | B |
| 15 | inlined comp erases | 63 / R | B |
| 16 | gen erases | R | B |
| 17 | nested through class | R | B |
| 18 | two free hops | R | B |
| 19 | nested except cleanup | R | B |
| 20 | super cell | R | B |
| 21 | super cell mixed | 63 / R | = / G |
| 22 | super cell saved first | 63 | = |
| 23 | reader only | True | = |
| 24 | reader rebound | True | = |
| 25 | reader never writes | 63 | = |
| 26 | lambda reads | True | = |
| 27 | own shadow | 63 | = |
| 28 | shadow cell | 63 | = |
| 29 | uninvoked eraser | 63 | B |
| 30 | eraser too late | 63 | B |
| 31 | repaired after nested | 63 | B |
| 32 | nonlocal attr | 63 / U | = |
| 33 | class method guard | 63 / R | = / G |
| 34 | class method nested | R | B |
| 35 | static valid guard | 63 / R | = / G |
| 36 | static wrong type | T | = |
| 37 | static no positional | N | = |
| 38 | varargs only | N | = |
| 39 | posonly and varargs | 63 / R | = / G |
| 40 | nested reader and mixed | 63 / R | B (old) |
| 41 | own except cleanup | R | B (old) |
| 42 | bare in comprehension | 63 / R | = / G |
| 43 | nested shadow in class | 63 | = |
| 44 | local self in class | 63 | = |
| 45 | guard simple | 63 / R | = / G |
| 46 | guard star | 63 / R | = / G |
| 47 | guard mapping | 63 / R | = / G |
| 48 | guard as | 63 / R | = / G |
| 49 | private receiver | R | B |
| 50 | compound first | R | B (old) |
| 51 | delete-rebind plain | 63 | = |
| 52 | super cell shadow erase | 63 | = |
| 53 | only read through class | True | = |
| 54 | comprehension shadow | 63 | = |
| 55 | lambda with own argument | 63 | = |
| 56 | nonlocal nested generic | R | B |
| 57 | ordinary named receiver | 63 / R | = / G |
| 58 | closure with early exit | 63 / 17 | B |
| 59 | nested class delayed | 63 | B |
| 60 | dead deletion | 63 | = |
| 61 | write nonlocal only | True | = |
| 62 | cell and nested erase | 63 / R | B |
| 63 | except branch | 63 / R | = / G |
| 64 | bare then guard | 126 / R | = / G |

### Verified outcomes

`.venv/bin/python -P val/a252/verify.py l1 l2 ids kept mix ind` passed. Both evaluators were run for every standalone source. All 24 frontend rejections had the exact name and empty stdout. The 42 ordinary observations in mix.py agree with the standalone CPython outputs, including U on the direct attribute loads in 10 and 32. The compiled mix-b matches all 42 lines as well. For each of the 16 guarded paths, both evaluators and the binary reproduce those 42 lines and stop before the reference's last line R. All 17 binary runs were checked for stdout, stderr and status. Nothing falls through into a catchable wrong exception.

stops.py independently took the compiler's to_cpp path on the 24 refusals. Each raised Unsupported with the exact message in stops.log. In parent.log both parent evaluators match the pin on all five entirely successful cases now refused. On 11, 12, 15, 20, 21, 62 and all four combined guard collisions they match the live observations and give U in place of R each time. This directly reproduces the three A246 failure modes, including the nonlocal eraser plus the method's own deletion in 12, the super cell in 20, and a simple capture overwriting the flag in 45.

## 3. Ordinary super emission

front.py loads the parent frontend from git show 6e896f5e:pipeline/l1/frontend.py under its original module name in a fresh process, or imports the current one. It calls pipeline.build.to_cpp with the main unit arguments from _build and the oracle off. Both plain.old.cpp and plain.new.cpp are 20,052 bytes, byte-for-byte identical (SHA-256 2dff38ce80ce6d2b0f30efa45aaf72dfdd047c083fa85ffb69abef9e723ca50d). plain.py covers a positional-only call, saved proxy, classmethod, reader and separate nested parameter. The wrapper output plain-b.cpp is also identical. CPython, both evaluators and the binary give `12 15 Child! True 20`.

The additional no-deletion control plain_clean.py exercises the constructor, reader, saved proxy, local super captured by a closure, property, classmethod, staticmethod, comprehension and nested function. C++ is identical between commits at 36,561 bytes, SHA-256 6660849bc1c633a3abe8b62d4045f2aeb7ee0cdfca4fc3e7d8e8b48ed8bdc627. Both evaluators match the pin.

## 4. Kept test

kept.py calls the four new cell cases, four guard checks and binding audit directly against both frontends. All nine fail against the parent and pass against HEAD. The parent raises nothing in the four cell cases. Each requires Unsupported and the full phrase `super() after deletion of the first argument` via regex. The pattern checks inspect synthetic membership. They would fail on the parent even where `match False` would skip the arm at runtime. The binding audit gains head, tail, field, rest and captured. Its other bindings and separate nonlocal assertion are controls.

kept_program.py is the test's own generated _program. The normal 118 lines match the pin on both current evaluators and the compiled program. Only line 2 differs on both parent evaluators and the binary built with the parent frontend. See kept_program.pbin. All five captures are absent from co_varnames and all five globals are None. The new `cells True 17` line and `hygiene 42` pass on the parent. The two cell successes deliberately protect the read-only rebind and disjoint shadow against over-refusal. Thus each regression check distinguishes the parent, but not every new row should fail there. The unchanged `_compare` delete run checks “first argument”, status 70 and the precise output prefix. The older build checks require Unsupported with the same substring. On HEAD the compiled program and both evaluators stop by name after the same 49 lines, before CPython reports RuntimeError. This guarded call is separate from the new structural guard tests.

The same loss is visible in the emitted code before running C++. In kept_program-p.emit the code_choose local names end with e. In kept_program-b.emit they include the five pattern names. compare_kept.py uses separate interpreters for the two frontends because both register the same compiler passes. Both emit-only outputs match the respective wrapper C++ files byte for byte.

## 5. Scope

git diff --stat HEAD^ HEAD shows only pipeline/l1/frontend.py and pipeline/tests/{small_stops_frontend.txt,test_small_stops_frontend.py}, 119 insertions and 8 deletions. The frontend edits are the identifier set, the cell walk, the super prefilter and the decision to refuse a bare call. No implementation edits outside that scope.

## Reproduction

Use the repository root and the environment above, with core size zero. run.py takes comma-separated legs and program stems with optional colon-separated arguments. For example, `.venv/bin/python val/a252/run.py cp,l1,l2,pl1,pl2 defaults`. cp invokes `.venv/bin/python -P -s FILE`, l1 and l2 invoke `.venv/bin/python -P pipeline/LEVEL/run.py FILE`, and pl1 and pl2 run the same evaluators with the parent frontend in memory. The leg suffix is stdout, with .err and .rc for stderr and status. DIFF in a log simply means different from the reference, including named stops.

Use `.venv/bin/python val/a252/batch.py cp,l1,l2 cases` for the individual programs and replace cases by mix for the combined runs. The separate `front.py old` and `front.py new` commands take full source paths. build.sh takes a stem and checks the free space in bytes after df -h . before invoking the wrapper. compact.py hard-links each identical binary copy to the cache inside this directory.

The first three builds were plain, defaults and mix, with 156G, 155G and 155G available. finish.log and binary.log contain the results. The kept program build uses the same generated input as the evaluators. build_kept.sh also invokes the wrapper with the parent frontend imported by oldmain/sitecustomize.py and the runtime cache from the current build.

The two kept-program preflights showed 155G and 154G available. The final separate control had 154G free. Review files occupy 748 MiB. Both the tracked working tree and index diffs remain empty. Six builds total. The final check `.venv/bin/python -P val/a252/verify.py l1 l2 bin mix ids ind kept` passed. The parent binary stdout is identical to both parent evaluator streams. See kept_build.log.

## Outside this review

In reflect.py a lambda deletes `read.__closure__[0].cell_contents` via delattr. At super(), CPython raises RuntimeError, both versions of L1 and L2 return a proxy, and the binary raises UnboundLocalError with identical C++ on both commits.

## Closing decisions

1. **accept** — Generic defaults retain all capture-only bindings on all three legs, including consecutive reserved suffixes.
2. **accept** — The three A246 failure modes now stop by name. Simple mixed paths retain the live call. The permitted conservative nested-cell refusal has the cost counted above.
3. **accept** — Ordinary super calls emit identical C++ across the two commits.
4. **accept** — The regression rows distinguish the parent. The successful cell controls pass on both revisions. All four new refusals pin the full diagnostic phrase.
5. **accept** — Only the frontend and the two kept-test files changed.
