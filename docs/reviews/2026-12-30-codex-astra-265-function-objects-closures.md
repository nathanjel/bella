| Point | Verdict | Evidence |
| --- | --- | --- |
| 1 Calls | accept | 390 × 16 plus 30 property reads and seven extra cases, zero current differences |
| 2 Template | hold | The L1 template reports a successful line as the failing line |
| 3 Closures | hold | Direct cells pass, mixed lookup identity and unbound names regress |
| 4 L2 | hold | Exception lookups and closure construction change generated work |
| 5 Speed | accept | All five L1 medians improve by 11–34% |
| 6 Kept tests | accept | Five parent failures, six current passes, whole output |

# Independent review of f1fb0d6

CPython 3.15.2, seed 0. I read CLAUDE.md and the two worker accounts. Local Python only. No CI lookup, builds, corpora, targets, debugger, tracing or core files.

## Setup and evidence

I copied pipeline to before/pipeline and replaced l1/eval1.py, l1/code_objects.py and l2/eval2.py with git show HEAD~1 versions (bcc2e087). The runners also need bella.toml, manifest.toml and runtime/prelude, copied unchanged. The new tests stay in both trees. From the checkout root, use `.venv/bin/python -P val/a265/generate.py` and `.venv/bin/python -P val/a265/run.py calls frames life meta`. Other independent probes use the same command with the basenames edge_calls, extra, libs, lambda_life, cells, indirect, regress, nocells, scalar, factory and handler. The driver runs one child at a time with the pinned executable, -P -s for CPython, -P pipeline/l1/run.py or -P pipeline/l2/run.py for the evaluators, and an absolute program path. Versions old1 and old2 run in before/. Files named PROGRAM.LEVEL.out, .err and .status hold the complete streams and exit codes. Comparison requires success, empty stderr and identical stdout bytes. Bytecode cache writes disabled and TMPDIR under this directory.

## 1. Calls

**Accept.** Independent generator, seed 265. I enumerated positional count, positional-only prefix, default suffix, both variadic switches, keyword-only count and all keyword-only default subsets. I shuffled and drew without replacement, allowing room for a receiver. 390 layouts up to six slots, 30 each of plain, bound, static, class, lambda, nested capturing, generator, coroutine, async generator, constructor, callable instance, property getter and decorated forwarding function. I invoked the descriptor itself for an extra 30 property reads. The decorated defaults change on the original. The bodies expose all user arguments, including both variadics, and the nested function's extra capture. I drove suspensions to their result or first yield.

Each gets 16 calls (indices 0–15 in calls.py), covering empty, eight positional, exact, keyword-only invocation including positional-only names, unknown and near-match names, duplicate by position and duplicate across mappings, non-string key, multiple expansions, mixed binding, replacement/mutation/removal of defaults and calls after removal. Each exception row has type and the three parts of partition('()') on its message, preserving all characters. In a pilot the 30 callable-instance duplicate-mapping diagnostics contained object addresses (tags 10 + 13i, i=0…29, call 6). I defined a deterministic repr on those instances, then reran every leg without output filtering.

All 6,270 rows are identical across CPython, both evaluators and both parents. **Differing rows — none.** This sweep verifies binding and transfer. It does not by itself discriminate the old binder.

The sweep contains 2,412 successes and 3,858 TypeErrors. All 390 succeed on the exact call, after installing defaults, after mutating defaults or supplying the first argument, and on the exact call after clearance. edge_calls.py adds seven rows, all matching on both current versions. **Older, fixed** — only its first row differs on old L1. A dict subclass in __kwdefaults__ lies in __contains__ and __getitem__. Old L1 reported missing keyword-only alpha. CPython, new L1 and both L2 versions return (1,2,3,13). The other six cover changed qualname with suggestion, positional-only and excess-argument diagnostics, mangled names and captured parameters named like template internals.

## 2. Template

**Hold.** In frames.py CPython and both L2 versions show module:15, outer:11, leaf:8 for the division, and only module:15 for the wrong call. See frames.*.out for every filename, frame name and line, including internal ones.

* **Older** — L1 leaks the evaluator stack and loses the program module frame. Previously 18 frames on division (including __bella_l1__:614, call:1987 twice) and 8 on binding (ending bind_arguments:730). Now 18 and 5.
* **Step's own** — the template now impersonates user frames. Alongside eval1.py run:695 twice, it emits frames.py outer:11 and **leaf:6**, a successful addition two lines before the failing division. This follows the fixed return-run line in _plain_template and replacement of co_filename and co_firstlineno in make_function. Filtering just eval1.py or looking for a literal <function> fails. A caught exception read via traceback.extract_tb is sufficient. The wrong call enters no template.
* Both requested recursion depths return True on all five legs. The probe asserts sys.getrecursionlimit() exceeds 900, without changing it. The runners raise the host limit to at least 20,000 (pipeline/l1/run.py). This measures the two requested thresholds only.

meta.py prints the full flags word, names, base filename, first line, variable/free/cell tuples, all three argument counts and nlocals, plus function name, qualname, module, doc, attribute dict, wrapped presence, annotations, type parameters, globals identity and copy identity for nine definitions. All 23 rows match on new L1. **Older, fixed on L1** — six ordinary rows used __bella_l1__, eval1.py:612, flags 0x100001f and zero argument counts. For example fun now gives 0x400000f and 2,1,1,6 including nlocals. **Older, L2** — fun 0x1f vs 0x400000f, build and lambda 0x13 vs 0x3, meth 0x13 vs 0x8000003. Both comparisons of code by identity and equality (across a call and across two closures), copy and pickle by global name succeed. Generator/coroutine frame presence before start, after yield for the generator, and absence after close agree. E-02 excludes inspecting frame attributes, so these are only presence checks.

life.py disables automatic cycle collection. **Older, partly fixed** — a top-level function now dies at del (formerly only after gc.collect). A returned nested def still survives to collection in both L1 versions. Its defining scope retains the def and its callback retains the scope. A local in that escaping scope also drops only at collection, after caller 50 and caller end. CPython and both L2 versions release it before caller 50. A simple local drops before caller 17 everywhere. **Older** — deleting or rebinding a fresh argument gives the right unbound/value result but its finalizer runs after the body's next print on both L1 versions, before it on CPython and L2. These older gaps are distinct from the new false source location.

lambda_life.py separates scope retention from the removed self-reference. A returned lambda with a capture but no local binding to itself now dies immediately. Old L1 needed collection. **Older, fixed.**

libs.py matches all 16 rows on both new evaluators and old L2. **Older, fixed on L1** — partial and wraps previously advertised (*args, **kwargs), now (y=2, *, z=9) and (x: int, /, y=2, *, z=3). The slotted dataclass previously raised TypeError, now its inherited method returns 5. All versions preserve the wrapped identity and metadata, singledispatch selection, cache hits/misses (1/2), contextmanager yield and cleanup, plain and frozen dataclass super calls, frozen write rejection, enum, NamedTuple, abstract rejection and concrete override. extra.py adds future annotations, methods under decorators and a nested class, a comprehension lambda, and comparison of distinct definitions. All rows agree on L1 after. Both L2 versions still give 0x13 for all eight flag words, missing future and method bits and adding nesting in some cases (**older**).

## 3. Closures

**Hold on the requested no-worsening test.** Direct semantics pass. In cells.py all 26 rows, including tuple identity on repeated reads and getattr, agree on both current versions. No free variable gives None. In order ('A','b','z') the contents are [5,7,3]. Four other functions share b, including the lambda below middle and deeper. A write of 16 is seen by the still-running outer scope, first, second and the deep lambda. After a nonlocal store all see 32 including the saved cell. Deletion empties it (ValueError on contents, NameError with name b on call), a nonlocal store restores 64, and a never-assigned cell is empty. Lambdas made inside both a list comprehension and generator expression share the target, changing from 2 to 99 across each group. Child.get holds Child. Derived.get has ('AA','__class__','zz'), index 1 points to the replacement, the method returns that owner and super reaches the base to give 24.

**Older, fixed** — old L1 exposed four implementation cells even for box, old L2 exposed twelve there. My writes guard against overwriting a private cell in a parent run. An exploratory extra locals() snapshot was refused by L1. The final test reads b directly in the enclosing scope on all legs. Old L1 fails the slotted call, old L2 succeeds with thirteen cells instead of three. nocells.py adds a slotted async method, with no explicit closure read by the test. Both parents raised TypeError, both new versions return 10.

### Where the host still sees a wrapper

indirect.py prints name sets for nonlocals, globals, builtins and unbound. g references helper(), len(x) and x.field. Just passing this function to inspect.getclosurevars suffices. Under CPython the four sets are {x}, {helper}, {len}, {field}.

* **Older** — both parents and both new versions lose helper and len. The step repairs nonlocals, formerly implementation names as well as or instead of x. The remaining fields still come from the host disassembly in code_objects._getclosurevars. L1 unbound goes from {call} to empty, missing field both times. L2 retains field among helper names.
* **Step's own** — L2 now adds base_exception to g.unbound, and both base_exception and capture to outer.unbound. Even returning 17 in extra.py now gives four spurious names instead of three. In regress.py, a program testing membership of just those two names prints (False,False) on CPython and old L2, (True,True) on new L2. L1 can also lose a previously correct answer. For a body returning obj.call, the old helper happened to use the same name. CPython and old L1 print ['call'], new L1 prints []. This was accidental correctness, still a change a program can see.
* **Older** — reading via operator.attrgetter('__closure__')(f), object.__getattribute__(f,'__closure__') or types.FunctionType.__closure__.__get__(f) bypasses code_objects.read. Each returns the same native cells as the other two. For outer and g respectively CPython gives None and [29]. Old L1 gave four private cells on each, new L1 gives one callback each. Old and new L2 give eleven cells each on this example, with 29 last for g. A program needs one of these actual host lookups instead of direct access or normal getattr.
* **Step's own** — combining any one of these paths with a direct read now violates identity. In regress.py, three comparisons using is go from (True,True,True) on both parents and CPython to (False,False,False) on both evaluators. The older content error cannot explain away the new mixed-path result. No frame or bytecode introspection is used by this witness.

## 4. Generated L2

**Hold on the literal invariance claim.** scalar.py, factory.py and handler.py contain no closure access. All five versions agree on each complete output, respectively ('inc',5), ('plus',7) and ('ratio',6,None). I obtained the actual Python source from eval2.compile_module using the runner's lowering sequence. Run `.venv/bin/python -P val/a265/emit.py before` and again with after. Each PROGRAM.before.txt and PROGRAM.after.txt pair and PROGRAM.diff is preserved. before.ops and after.ops are static instruction listings of the host translation. No execution tracing.

**Step's own** — these are all the text changes, grouped by repeated line. The first three substitutions below occur even with no closure in the program.

```diff
- def _l2_factory(..., _l2_K, _l2_BE, _l2_h0, ...):
+ def _l2_factory(..., _l2_K, _l2_closure, _l2_h0, ...):
- except _l2_BE as _l2_u:
+ except _l2_R.base_exception as _l2_u:
- except _l2_BE:
+ except _l2_R.base_exception:
```

handler.py also changes the handler with target _l2_x3 the same way. factory.py alone adds

```python
nonlocal _l2_closure
# in make, after defining plus
_l2_c3 = _l2_R.capture(_l2_c3, {'n': _l2_t1})
```

| Generated source | Changed exception sites including module | Entry COPY_FREE_VARS before → after |
| --- | ---: | --- |
| scalar | 4 | inc 2 → 1 |
| factory | 6 | make 3 → 3, plus 3 → 3 |
| handler | 11 | ratio 2 → 1 |

There is no new closure projection on a normal successful call to inc or an already-created plus. Their two new LOAD_ATTR base_exception instructions each belong to exception handling. The successful arithmetic path avoids them. However, ratio(0) exercises the extra attribute lookup even though the program handles the exception. Each invocation of make now builds a mapping and calls capture. At eval2.py 143–153 and 1051–1053 this allocates the public tuple and cell and reconstructs the host function. It runs once per definition, hence once per call of this factory, even without reflection. Separately, the existing code_callee call now reaches a changed type and identity test in shared code_objects.callee. It returns early for ordinary Python functions. The L2 source alone does not establish a total cost for dispatch. The unbound-name changes in §3 and the async fix in nocells.py give observable changes beyond the text.

## 5. Speed

**Accept.** bench.py before and bench.py after use the same pinned interpreter with seed 0, selecting the corresponding pipeline through sys.path. See bench.before and bench.after for the imported file paths and all five process_time samples per row. I used run_source once per version and timeit.Timer with process_time, excluding startup and lowering. The first three calls are the worker's exact functions, 20,000 calls per sample. The final two are complete L1 workloads, once per sample. The loop itself runs under L1, calling add(i,1) 200,000 times. I separately asserted 17,711 and 200,000 as results.

| Median CPU | Before | After | Change |
| --- | ---: | ---: | ---: |
| f() µs/call | 8.975 | 7.053 | −21.42% |
| g() µs/call | 13.999 | 9.763 | −30.26% |
| h(1,2,3,c=4,k=5) µs/call | 15.898 | 10.525 | −33.80% |
| fib(22) s | 2.76668 | 2.45159 | −11.39% |
| loop() s | 5.67307 | 4.64674 | −18.09% |

All medians improved. One after-loop sample was 7.826 s, the other four were 4.569–4.655 s. The table retains all five as requested. This is a shared-host measurement of L1, with no speed claim for L2.

## 6. Kept tests

**Accept.** kept.py called the unmodified parameterized test functions directly for every combination in each tree. This keeps only the driver and one child running. See kept.log for all twelve results. Before and after use the same new tests. The before tree has the three implementation files byte-checked against HEAD~1.

| Program | Old L1 | Old L2 | New L1 and L2 |
| --- | --- | --- | --- |
| function_signatures | stdout assertion fails | pass | pass |
| function_closures | AttributeError on is_module | TypeError catching a non-exception class | pass |
| function_closure_slots | TypeError in Record super | TypeError in AsyncRecord super | pass |

The closure failures are meaningful. A write to cell zero on the old evaluators overwrites a Scope or BaseException. The slots cases expose the wrong class on the respective failing legs. The old L2 signature pass is expected for an L1 binder change.

The two drivers run the same temporary file first with the pin and then with a specific runner. They require status zero and empty stderr on each invocation, then assert got == want on the entire stdout string. No prefix, sorting, stripping, baseline or reusable expected-output cache. There is one qualification. Text mode normalizes line endings and the drivers have no independent nonempty-output check. I separately regenerated the programs with the tests' own _program helpers and checked nonempty, byte-for-byte equality on the three current legs, with status and stderr checks (kept_bytes.py, kept_bytes.log). Signatures gave 114,216 bytes in 2,429 lines, closures 3,664 in 103, slots 210 in 9.

**Step's own coverage limits.** Whole-output comparison covers only what is printed. The signature fixture reports a type for many results, closes generators and coroutines without observing results, and could count a TypeError in a body as a call failure. Its generated successful calls do print transferred values. The closure fixture prints selected descriptions and nonlocals, and checks direct/getattr identity. It would miss the regressions in regress.py. Neither driver compares caught traceback frames. Passing tests therefore give real evidence for their specific rows, with room for false confidence about unprinted behavior.

## Final decisions

1. **accept** — no wrong rows on either current evaluator.
2. **hold** — remove the template and interpreter frames from the traceback exposed to the program. At exception propagation, use the actual L1 statement and call-site positions to supply one program frame per active source scope. Preserve the caller-only stack on binding failure. Keep frames.py as a whole-output regression requiring module:15, outer:11, leaf:8 and only module:15 for TypeError. The older lifetime issues merit separate fixes.
3. **hold** — make the three indirect lookup routes return the same public tuple or None as direct access for functions and bound methods. Derive getclosurevars name sets from the original body's references with live global and builtin resolution, excluding evaluator helpers. Keep the existing live nonlocals. Require indirect.py and regress.py to match CPython on both evaluators, including mixed identity, call, base_exception and capture.
4. **hold** — keep the original exception binding and handler loads. Move public tuple construction to first observation, reusing the existing native cells by name and preserving identity on later reads. Avoid adding capture and a second FunctionType on ordinary lexical definitions that previously needed neither. Preserve the native class cell for dataclasses. Verify the three text diffs contain only necessary closure access, with no new operations on the factory call or handled exception paths, and retain the async fix.
5. **accept** — all five median changes clear the 5% slowdown limit.
6. **accept** — five effective before failures and six current passes, with full current stream equality verified independently.
