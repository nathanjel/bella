# A129 | Review of 75c83ae (RL-1433)

Read CLAUDE.md first. Parent 2004c76, worktree 3a654e1 (one later harness timeout fix). Paths and lines refer to the current compiler unless specified. The nightly GitHub status was unavailable from the sandbox. This is a focused review, with CPython 3.15.2 and host GCC 16.2.1, outside the reference image.

## 1. Source review (by reading)

### Which function is made

For `def f(a): return (x for x in a)`, the old operation sequence in f was make, store hidden _genN, load it, evaluate a, call genexpr. Now it is make, evaluate a, call genexpr. A bypassed operand makes nothing and a loop retest makes another function. Neither the result nor its iterator is the stored object in the old version.

* pipeline/l1/frontend.py 2382–87, 2402–04, 2412–24, 2455–74 still visit the first iterable in the parent and recursively hoist in the child for element, filters and later iterables. The synthetic store spelling, two parameters (.0 and private iterator), definition and intrinsic with a Name operand survive in L1. Only a comment changed here.
* pipeline/l2/resolve.py 91–124, 263–65 still build the whole child scope. Instead of binding the parent name and recording its use they register and recognize a per-scope declaration. Thus no local enters 344–48 or 522–28 for it. lower.py 212–15 skips even the declaration line, 505–07 makes the function for that operand, 173–99 passes the child's ordered free names as CellOf of the parent's own or forwarded cells. Previously the same maker ran at the statement (now 265), followed by an ordinary store and later load. Iterators still move on use (resolve.py 303–12).
* pipeline/l1/eval1.py 935–38 keeps the L1 node in private temps instead of a callable. 704–08 instantiates it on a same-scope synthetic lookup, 1300–33 uses the defining Scope as parent as before. 405–13 changes the wrapper's self-reference to a weak proxy for this helper only, breaking the cycle. 2030ff holds it through the call.

### Closure decisions (unchanged for source names)

| Case | Deciding lines and rule |
|---|---|
| Later assignment or earlier deletion | resolve.py 59–65, 338–68, 398–416, 522–40 analyzes the entire block. A child use promotes a local to a cell. Passing the cell needs no current value. Reading it in the element waits for iteration. A first iterable using the same name reads it immediately in the parent. |
| Class attributes and __class__ | 359–75, 386–412, 533–40, 561–67. First iterable can see the namespace. Ordinary class locals do not become bindings for the body of the expression. It sees outer cells (even through a class binding the same spelling) or globals. __class__ requests the special class cell, which may still be empty while executing the class. Class-aware annotation scopes are special. |
| Nested generator or lambda | frontend.py 1317–42, 2459, resolve.py 91–113, 148ff, 386–416. Each has its own function-like scope. Inner uses promote outer targets or pass through enclosing free cells. An expression in another's first iterable remains a sibling. |
| Inlined comprehension | resolve.py 118–46, 419–78, 481–519, lower.py 648–55. Analyze the helper separately and splice its names at the call. A captured induction variable needs a cell. Uses solely by inlined helpers do not force a public cell. |
| nonlocal / global in intervening function | resolve.py 105–09, 349–55, 376–88, 398–416. nonlocal forwards the existing cell. Explicit global removes the outer binding from the set available below. Walrus targets retain frontend.py 2425–43, 2467–70 and resolve.py 124–32. |

### Names, positions and checks

* Unchanged qualname comes from the original AST stack, frontend.py 1297–1303, 1317–42, 2466, resolve.py 99 and lower.py 158. Module has no prefix. Functions and lambdas add `.<locals>.`, classes and generator expressions add a dot. An inlined comprehension adds no component.
* The multiline operand keeps its own expression positions (frontend.py 2387, 2471–74, lower.py 483–88, 670–73, 74–80, 93–96). The first iterable's **evaluation** uses its own subexpression lines. The **iter call** in runtime/src/call.cpp 3172–76 runs at the restored intrinsic line, the generator expression's start, even in an argument below its caller. No new generator frame for that call in Bella. The outer call gets its own position back. Yield uses the element line and loop advancement the iterable line (frontend.py 2402–04, 2420–24). New difference is suppressing a premature declaration-line event, not changing either operand's location rule.
* Neither checker changed. pipeline/l1/wf.py 77–108, 203–27, 256–90 counts store or name as bound, walks the ordinary body with parameters and declarations, resolves the Name lexically (including lambda prelude and class skip rules). Lazy annotations have their existing exemption. No execution-order or one-use proof. pipeline/l2/wf.py 346–61 checks actual cell/free references, live operands, closure arity and nested code. There is now no corresponding local reference to check. It does not impose a special prohibition on such slots or require an adjacent genexpr call.
* Searched pipeline (including staging), validation and tools for _gen spellings, genexpr, prefix tests and synthetic handling. No remaining production reader expecting that store or slot found. pipeline/staging/scan.py 82 handles AST scope. pipeline/l2/eval2.py 619–20, 1150–84, 1377–78 handles the iterator and intrinsic. validation/unit.py 203–06, 235 handles the public parameter. pipeline/tests/test_genexpr_helper.py 44,60 tests collision and absence. Generic hidden-owner logic follows actual stores.

## 2. Differential programs

### Multiline frame positions

Ran lines.py on CPython, eval2 and compiled. The same six chains appear in all three (lines.ref, lines.now.l2, lines.now.cc).

| Failure | Direct assignment | Argument of print on 28 |
|---|---|---|
| ValueError making iterable | [23, 15] | [32, 15] |
| KeyError in __iter__ | [21, 12] | [30, 12] |
| TypeError on integer | [21] | [30] |

These are tb_lineno chains. Direct f_lineno and caller frame access are excluded by E-02 (docs/dialect-spec.md 76). The failing operation switches from the source call to the opening parenthesis for iteration, as predicted above.

### Matrix and execution

gen.py seed 129 fixes the order of 64 combinations per site, using shared compiled functions in rows0.py, rows1.py and module.py. Labels give site, trip count (0/1/3), kind (normal, raising __iter__, integer), use (full, part, unstarted discard, close after next, throw after next), depth (1/2/3 via nested first iterables), and deletion on turn 1. Each turn rebinds cap. The same generator also reads a fixed local and the loop target. hold keeps results across turns. Markers before and after the argument and at the site, constructor, __iter__, __del__, yields, finally, exception type and traceback lines are compared as text, without stripping any output. The site has its natural consumer for direct discard, unpacking, iteration and delegation. A local annotation and a short-circuited right operand stay unreachable. Failure before consumption has only one mode. Repeated loop heads and targets can run more than once per turn. suspend and callline use their own fixed-depth shapes. A preliminary three-manager with exceeded eval2's generated nesting limit, so the final matrix uses one manager.

Run driver run.sh uses the pinned interpreter, pipeline/l2/run.py and the supplied val/wbuild.py via slot.py. It redirects pipeline.build.BUILD to a private cache seeded with copies of reusable build products, obtains the real shared lock and caps worker counts. Before is git archive HEAD~2 with the same wbuild.py, using the original machine slot path. The driver records stdout and diagnostics separately and unlinks private executables after recording. Probes use mypy ignore-errors for ad hoc untyped programs.

### Extra traceback level in eval2 at an inlined comprehension

The synchronous matrix gave 3,480 exact agreements and 168 traceback-only differences on eval2. See now.l2.examples and compare.py. Element, filter, set and dict had 30 each, inner iterable 33, outer iterable 15. Example rows0.py 245, kind 1, n 1, depth 3 gave KeyError [245, 17] on CPython, [245, 245, 17] on eval2. A reduction in more.py (checks) gives 14 once versus twice.

```python
try:
    [(x for x in 0) for i in (0,)]
except TypeError as e:
    t = e.__traceback__
    while t:
        print(t.tb_lineno)
        t = t.tb_next
```

pipeline/l2/eval2.py 802–10 actually calls the inlined helper. Its generated frame has the program filename and globals, surviving strip at 343–75. Rule — an inlined comprehension should not contribute a separate traceback entry. Keep a real genexpr frame if iteration of its body has begun.

Parent eval2 rerun complete (rows0.prior, rows1.prior, module.prior). All three outputs match current eval2 byte for byte, including all 168 differences. Thus this traceback issue predates the step.

## 3. Code and locals

meta.py prints name, qualified name, varnames, nlocals, cellvars, freevars, argument count in that order, sorted locals keys and values produced. CPython and current compiled code agree on every printed field, including .0, all nested qualnames and the user variable _gen1. Keys before and after the assignment in f were ['_gen1', 'p'] then ['_gen1', 'g', 'p']. Capturing before a later assignment produced 8, 9. Reading after deletion raised NameError. nonlocal gave 11 twice and global 30 twice. The inlined induction variable i appears in both varnames and cells of f. The inner generator reads it late. For the class code itself E-02 prevents direct access from the running class. classinfo.py inspected CPython's compiler output externally. The class record at meta-now.cpp 63 has the same empty varnames, zero arguments, cells (__class__, __classdict__) and free k. The namespace before/after has only the extra g. For the method and yielding function see meta.ref lines 39–57.

pipeline/l2/resolve.py 419–47, 471–519 and lower.py 157–68 select public names separately. pipeline/l4/frames.py 55–77 excludes synthetic names and remaps .0, preserving a private physical iterator. runtime/src/types.cpp 2537–38, 4494–4503 exposes gi_code and these names and counts.

### A class-level generator reads an empty __class__ after class construction

```python
class C:
    g = (__class__.__name__ for x in (0,))
try: print(next(C.g))
except NameError: print("NameError")
```

CPython prints C. In meta.py the more general form should print (5, 'C', 0) and [(5, 'C', 1)]. Compiled prints class empty, the marker for NameError. Both eval2 revisions also hit NameError. frontend.py 1232–43 sets in_function for defs and lambdas, omitting GeneratorExp. At 1400–01, 1430–31 this omits the __classcell__ epilogue. resolve.py 389–94 later discovers the required cell but cannot add that epilogue. meta-now.cpp 1406–71 has no __classcell__ publication, and 1512 loads the empty cell. The scope rule in section 1 concerns allocation. Publication is a separate, pre-existing failure. Rule — a generator body directly in class code can request the class cell and should see its class after construction.

### Eval2 exposes its generated locals and arguments

```python
def f(): return (x for x in ())
print(f.__code__.co_nlocals)
print(f().gi_code.co_argcount)
```

CPython prints 0 then 1. more.py checks on eval2 gave 10 then 2 before and 7 then 2 after. In meta.py eval2 nlocals changed from 140 to 131 (f), 15 to 12 (lambda), 29 to 26 (method), 32 to 29 (stream), against 13, 1, 3, 1. It exposes fewer private names now, still too many. eval2.py 605–35 emits host defs, live flags and dead assignments. 1170–91 checks a filtered view but returns the host code with parameter aliases, leaving temporaries and helper freevars visible. Rule — the public code record should count only source locals and public parameters. The evaluator's extra names and argument predate this change.

more-checks.now.cc confirms the compiled reductions. Output 0, 1, NameError, 14, [1] None, (['p'], [3], ['p']) on separate lines. CPython differs only by C in place of NameError. In particular the lambda's before/after locals agree and the inlined comprehension contributes no extra compiled traceback entry. more-frame.ref reads () from gi_frame.f_locals['.0'] and more-names.ref reads () from gi_code.co_names. Current compiled runs stop with exit 70 at generator.gi_frame and code.co_names respectively (E-02, runtime/src/types.cpp 4494–4503, runtime/src/call.cpp 2494,2498). eval2 gives () and the host's internal operation names respectively. These are separate exclusion probes. gi_code itself works. No direct f_lineno in the dialect.

For await, more.sh runs more.py in separate processes with a label before advancing task. For 1 0 0 CPython prints the label, mark 0, new, iter, mark 1, del, [18, 19], finally, StopIteration, 67, each on its own line. Both Bella legs stop at running the coroutine task, before the operand (P-1, eval2.py 637–42). Async execution is outside phase 1.

## 4. Emitted text | method

The independent prediction in forward.py runs the archived parent compiler on saved type inputs in before/. It retains the old resolver, collects each skipped declaration during statement lowering, substitutes the maker specifically at the genexpr intrinsic's first argument, and filters only the corresponding varnames and hidden-set members from the completed L2 code. No other old lowering or backend behavior is replaced. Its predicted output must agree byte for byte with actual checked replay, including lines outside functions, order, symbols, cleanup and metadata. This direction tests sufficiency of the change from the old implementation. The prediction uses the archive's genexpr code records, independently of synthetic spelling.

classify.py compares complete unindented C++ definitions by linker spelling within each unit. It inventories entries, generator resumes and factories separately, checks intrinsic occurrences on both sides, and also checks non-definition differences. GNU diff -d -U0 counts the whole raw unit (including moved lines). The tap in tap/sitecustomize.py passively copies changed bytes at entry to tools/emitted_text.compare in the replay parent. Neither the compared bytes nor the result is replaced.

### Confirmed fix | a loop no longer owns the helper on a later suspension

```python
def a():
    for i in (1,): yield (i for x in (0,))
    yield
gen = a()
print(list(next(gen)), next(gen))
```

more.py checks gave [1] None on CPython, eval2 and current compiled. Ran reduction.py with both actual compilers. Parent checked emission raised InvalidControl, synthetic owner in inactive sibling. Parent unchecked mini-old.cpp 76, 105–09 and 138–48 binds _gen1 to slots[2], moves t4 there, shares it to t5 for the call, and only resets the slot at cleanup. mini-now.cpp 103–05 passes t4 directly. New checked and unchecked emissions are byte-identical. validation/control.py 896–927 checks for owners at cuts outside the folded loop. The lower.py and resolve.py changes in section 1 fix the cause. Rule — pass ownership of the private callable only as far as the expression needs it.

Current compiled outputs now complete for all synchronous batches, byte-identical to CPython (1,728 + 1,856 + 64). All 15 async invocations stopped by name on both Bella legs (including zero trips, since task itself has to resume). The compiled stop comes from pipeline/l4/frames.py 149.

### The literal claim about every differing function is too strong

The forward prediction (fw0.log, fw1.log) has 112 units, 192 changed C++ definitions matched by spelling, 175 with a genexpr intrinsic and 17 without. Of the 175, 52 are module bodies, 99 ordinary functions, 17 lambdas, six inlined comprehensions and one class body. checksites.py pairs all 265 old hidden stores with shares and traces the new maker temporary to the first argument of each intrinsic. An initial dry run of my predictor accidentally made a mutable set by subtracting dict_keys. That hid unrelated synthetics from the isinstance(frozenset) checks at pipeline/l2/bound.py 143–44 and pipeline/l4/layout.py 659–60. Discarded it and reran all 112 preserving frozenset. No compiler edits.

Here are all changed symbols without a direct genexpr call. The original source lines are in conformance/cases. The strings columns show the literal pool in old and new order. indirect.py compares references by matching values and checks the reordered assignments. Each line in this table is also a reduction to the two relevant texts.

| Unit and source line | C++ symbols | Old → new |
|---|---|---|
| C-7-33 typing_objects 46 | init_constants, f_lambda_33, f_genexpr_resume | K_35..36 ("__", "S") → ("S", "__") |
| C-7-34 json 70 | init_constants, f_lambda_94, f_genexpr_resume | K_138..139 ("__", "strict") → ("strict", "__") |
| C-7-42 bisect 23 | init_constants, f_comp1, f_genexpr_resume | K_40..41 ("_", "__") → ("__", "_") |
| C-7-58 scandir 72–73 | init_constants, f_lambda_7, f_lambda_8, f_genexpr_6_resume | K_62..65 ("_", "name", "x", "path") → ("name", "x", "path", "_") |
| C-8-13 the_path_finders_discovery 42 | f_genexpr, f_genexpr_resume, f_genexpr_2, f_genexpr_2_resume | first code .0/spec (8 slots), second .0/n (11) → first .0/n (11), second .0/spec (8) |

In the last case the source is `sorted(n for n in (spec.name for spec in PathFinder.discover(imppkg.sub.__spec__)) if n.startswith("imppkg.sub.d"))`. Swapping just the two symbol families matches both factories and resumes byte for byte. Of the 17, eight implement genexprs themselves. Nine are neither genexpr implementations nor callers. pipeline/l4/unit.py 268–74, 361–92, 475–500 assigns symbols and constants in traversal order. The new maker position changes that order. Rule — compare generated references with their definitions. Renumbering can change text in code that contains no generator expression.

### Additional scope and position checks while builds ran

**An intervening global is missed by eval1 only.** globalprobe.py and globalprobe.log, both eval1 trees.

```python
x = 30
def f():
    x = 11
    def g():
        global x
        return (x for i in (0,))
    print(next(g()))
f()
```

CPython and eval2 print 30. Both eval1 revisions print 11. The compiled equivalent in meta.py 25–30 gives 30 and [30] for two items as on CPython (globalprobe.py itself not separately compiled). eval1.py 722–23 checks only this scope's globals. The parent walk 757–92 skips class namespaces and checks function values and empty locals without honoring an intermediate global. Existing issue. Rule — an intervening explicit global cuts off more distant function bindings, as resolve.py 382–84 already does. Synthetic hygiene is unchanged (frontend.py 30–44). Assignment and deletion both visit targets at resolve.py 179–81 and 227–29.

**Caller observation.** As an additional CPython-only reference, frame_observer.py profiled lines.py externally. outer saw its caller at 23 and 32. __iter__ saw the module directly at 21 and 30. These confirm the traceback-based conclusions above. Profiling was not run on Bella (E-02).

### Parent binaries | visibility verdict

Compared actual parent and current compiled meta.py and more.py checks. Byte-identical stdout including NameError in both class probes. No compiled public field or locals change in either direction. The final physical slot vector in code_classes_locals_C is {3,5,7} before and {1,3,5} now, with exactly the same public fields (meta-old.cpp and meta-now.cpp). For all checked metadata, the only visibility change observed was eval2's private host locals. The compiled more.py stops for the two excluded attributes and 15 await cases were unchanged as well. Earlier standalone attempts on small.py, frame.py and names.py lacked the file-level mypy directive and were refused before compilation. Their current compiled results above use the combined more.py runs, where both revisions built.

Parent matrix builds completed too. compare.log and the four *.rows ledgers cover all 3,648 synchronous labels on both revisions. **All 3,648 compiled rows match on both trees.** The two revisions of eval2 show the same 168 differences. No old build fallback was needed. Removed the private build cache and binaries after recording. No files under the repository build/ were removed.

### Replay result

Ran `BELLA_CHECK_LAYOUT=on BELLA_JOBS=4 make emitted-text ARCHIVE=val/base64.zip ACTION=replay PY=.venv/bin/python` (replay.sh, replay.log). **Every emitted plan accepted.** 318.89 seconds, 828 entries. 467 C++ units (57 preludes, 6 examples, 353 cases, 51 imports), 360 input records, one unchanged frontend refusal C-3-14 PEP 798 comprehension unpacking, no plan there. Make exit 2 is the comparison reporting changed texts. 100 cases and 12 preludes changed, no other differences. 5,317 deleted and 3,748 added lines, 9,065 total. 9,535 definitions in those units match by symbol with identical bodies. The 192 changes are exactly those classified above. Outside definitions, multiset differences were confined to code records (67 each way). Whole-unit byte comparison also covers ordering.

**No unexplained text.** All 112 fresh units equaled the independent prediction (classify.log). Only after classification, baseline.py compared with val/w64/delta.zip, identical membership and bytes. Agrees with w64 on the units, sites and line counts. Its audit was not run. The finer-grained exception list above matters for claims about individual functions.

See [functions.tsv](functions.tsv) for old/new comments including source lines, counts on each side and classifications, [units.tsv](units.tsv) for per-unit totals and [deltas.diff](deltas.diff) for all changed lines. Each C++ entry is counted separately, without treating motion alone as a body edit.

<details>
<summary>All changed units and C++ definitions, by symbol</summary>

| Unit | Deleted | Added | Definitions |
|---|---:|---:|---|
| `case/C-2-05_a_comparison_decides_a_branch.cpp` | 175 | 112 | `f_by_closure_locals_comp156, f_by_expression_locals_comp126, f_by_filter_locals_comp132, f_comp165, module_body` |
| `case/C-2-07_a_truth_that_only_branches_read.cpp` | 15 | 12 | `f_truths` |
| `case/C-3-100_comprehension_adds.cpp` | 61 | 51 | `f_errors, module_body` |
| `case/C-3-117_the_identity_hash_of_a_number.cpp` | 76 | 52 | `f_main, f_shared` |
| `case/C-3-118_a_call_that_gives_a_function_its_positional_parameters.cpp` | 24 | 12 | `f_lambda_120, f_lambda_121, f_lambda_122, f_lambda_123` |
| `case/C-3-119_sum_over_a_list_or_a_tuple_and_the_iterator_it_leaves.cpp` | 12 | 6 | `f_lifetimes_locals_lambda_3, module_body` |
| `case/C-3-120_a_reflected_method_that_is_no_function.cpp` | 12 | 6 | `f_other, f_shared` |
| `case/C-3-121_a_set_looked_for_in_a_set.cpp` | 11 | 4 | `f_removal` |
| `case/C-3-123_a_sets_cursor_and_a_frozensets_hash.cpp` | 6 | 3 | `f_a_frozenset_met_by_another` |
| `case/C-3-16_except_star.cpp` | 7 | 3 | `module_body` |
| `case/C-3-22_forwardref_unbound_name.cpp` | 10 | 7 | `f_show` |
| `case/C-3-29_generators_and_comprehensions.cpp` | 10 | 4 | `f_make_genexp, module_body` |
| `case/C-3-40_tuple_subclasses.cpp` | 6 | 2 | `module_body` |
| `case/C-3-43_object_reduce.cpp` | 11 | 11 | `f_lambda_12, f_shown` |
| `case/C-3-45_str_subclasses.cpp` | 46 | 39 | `module_body` |
| `case/C-3-47_future_annotations.cpp` | 6 | 3 | `module_body` |
| `case/C-3-51_list_subclasses.cpp` | 6 | 2 | `module_body` |
| `case/C-3-53_str_beyond_ascii.cpp` | 82 | 63 | `module_body` |
| `case/C-3-55_property_staticmethod_classmethod_members.cpp` | 7 | 4 | `f_main` |
| `case/C-3-69_the_callables_own_slots.cpp` | 35 | 28 | `f_generic_lookup, module_body` |
| `case/C-3-71_the_iterators_own_methods.cpp` | 12 | 10 | `f_reduced, f_shape` |
| `case/C-3-73_a_mappingproxys_operators.cpp` | 6 | 3 | `f_public` |
| `case/C-3-76_the_state_of_a_built_in_type_has_no_name.cpp` | 56 | 42 | `f_comp70` |
| `case/C-3-78_a_slot_a_class_declares_again.cpp` | 6 | 3 | `module_body` |
| `case/C-3-81_a_generator_expressions_iterable.cpp` | 159 | 88 | `f_Body, f_a_failing_iter, f_an_iterator_given, f_closed_after_one, f_dropped_after_one, f_in_a_lambda_locals_lambda, f_kept_alive, f_listed, f_made_and_dropped, f_made_and_run, f_not_iterable, f_summed, f_two_loops, f_what_locals_shows, f_with_a_condition, module_body` |
| `case/C-3-91_template_strings.cpp` | 6 | 3 | `module_body` |
| `case/C-3-96_the_containers_repr.cpp` | 6 | 3 | `f_lambda_15` |
| `case/C-3-98_operator_turns.cpp` | 5 | 2 | `module_body` |
| `case/C-6-19_dict_view_sets.cpp` | 30 | 14 | `f_lambda_36, f_lambda_63, f_lambda_8, f_lambda_87, module_body` |
| `case/C-6-21_unicode_database_in_the_builtins.cpp` | 18 | 7 | `f_slotted, module_body` |
| `case/C-6-31_sort_direct_compares.cpp` | 39 | 24 | `f_comp37` |
| `case/C-6-33_a_dict_displays_table.cpp` | 5 | 2 | `module_body` |
| `case/C-6-35_an_ordinary_dicts_table.cpp` | 176 | 107 | `f_rooms` |
| `case/C-6-38_floats_in_every_place.cpp` | 234 | 181 | `f_operations, f_places` |
| `case/C-6-39_floats_seen_by_locals.cpp` | 15 | 12 | `f_shown` |
| `case/C-6-40_strs_compared_and_walked.cpp` | 474 | 395 | `f_main` |
| `case/C-6-41_a_for_over_range_where_it_stands.cpp` | 79 | 72 | `f_nested_arguments, f_the_ways_out` |
| `case/C-6-42_float_power_and_an_int_with_a_float.cpp` | 171 | 102 | `f_made, f_table, module_body` |
| `case/C-6-44_is_and_in_where_they_stand.cpp` | 135 | 104 | `f_loops, f_str_forms, f_table` |
| `case/C-7-103_datetime_as_the_c_module.cpp` | 6 | 3 | `f_lambda_9` |
| `case/C-7-105_decimal_as_the_c_module.cpp` | 6 | 2 | `f_context_fields` |
| `case/C-7-107_the_frames_of_functions_that_return_and_that_are_left.cpp` | 13 | 5 | `f_entries, f_warned` |
| `case/C-7-108_the_line_of_a_statement_written_over_several_lines.cpp` | 12 | 6 | `f_a_string, f_shows` |
| `case/C-7-109_the_escape_codecs.cpp` | 127 | 77 | `f_bytes_escapes, f_decoders, f_warned` |
| `case/C-7-10_files_and_os.cpp` | 20 | 5 | `module_body` |
| `case/C-7-110_the_character_map_codecs.cpp` | 29 | 8 | `module_body` |
| `case/C-7-111_utf_7.cpp` | 43 | 27 | `f_decoding` |
| `case/C-7-112_the_codecs_written_in_python.cpp` | 58 | 35 | `f_names, f_others, f_others_locals_repacked` |
| `case/C-7-18_collections_abc_types.cpp` | 6 | 3 | `module_body` |
| `case/C-7-25_functools.cpp` | 78 | 75 | `module_body` |
| `case/C-7-26_posix_and_os.cpp` | 10 | 3 | `module_body` |
| `case/C-7-27_re.cpp` | 6 | 2 | `module_body` |
| `case/C-7-28_sys_surface.cpp` | 6 | 2 | `module_body` |
| `case/C-7-29_codecs.cpp` | 12 | 6 | `f_rot_decode, f_rot_encode` |
| `case/C-7-30_io.cpp` | 13 | 4 | `module_body` |
| `case/C-7-31_passwd_locale.cpp` | 10 | 3 | `module_body` |
| `case/C-7-32_ast_nodes.cpp` | 176 | 169 | `module_body` |
| `case/C-7-33_typing_objects.cpp` | 102 | 99 | `f_genexpr_resume, f_lambda_33, init_constants, module_body` |
| `case/C-7-34_json.cpp` | 44 | 40 | `f_genexpr_resume, f_lambda_94, init_constants, module_body` |
| `case/C-7-38_math.cpp` | 78 | 74 | `module_body` |
| `case/C-7-40_csv.cpp` | 6 | 2 | `module_body` |
| `case/C-7-41_contextvars.cpp` | 24 | 12 | `f_lambda_137, f_lambda_138, f_lambda_139, f_lambda_140` |
| `case/C-7-42_bisect.cpp` | 54 | 50 | `f_comp1, f_genexpr_resume, init_constants, module_body` |
| `case/C-7-43_random.cpp` | 43 | 39 | `module_body` |
| `case/C-7-45_heapq.cpp` | 176 | 137 | `module_body` |
| `case/C-7-46_zlib.cpp` | 14 | 4 | `module_body` |
| `case/C-7-50_warnings.cpp` | 12 | 6 | `f_entries, module_body` |
| `case/C-7-51_warnings_frames.cpp` | 6 | 3 | `f_entries` |
| `case/C-7-52_importlib.cpp` | 52 | 42 | `module_body` |
| `case/C-7-58_scandir.cpp` | 140 | 109 | `f_genexpr_6_resume, f_lambda_7, f_lambda_8, init_constants, module_body` |
| `case/C-7-62_unclosed_file_warning.cpp` | 6 | 3 | `f_digits` |
| `case/C-7-66_wait_statuses_and_device_numbers.cpp` | 38 | 11 | `f_main` |
| `case/C-7-67_ownership_and_ids.cpp` | 17 | 6 | `f_main` |
| `case/C-7-68_file_system_and_configuration_limits.cpp` | 7 | 4 | `f_main` |
| `case/C-7-70_timers_and_the_scheduler.cpp` | 7 | 4 | `f_main` |
| `case/C-7-77_the_gc_module.cpp` | 6 | 3 | `module_body` |
| `case/C-7-79_utf16_utf32_codecs.cpp` | 142 | 80 | `f_shown, module_body` |
| `case/C-7-80_cmath.cpp` | 251 | 138 | `f_shown, module_body` |
| `case/C-7-81_unicodedata_database.cpp` | 202 | 119 | `module_body` |
| `case/C-7-82_suggestions.cpp` | 14 | 5 | `module_body` |
| `case/C-7-85_signals_inside_the_runtimes_own_work.cpp` | 6 | 3 | `f_second` |
| `case/C-7-94_the_facts_of_the_build.cpp` | 7 | 3 | `module_body` |
| `case/C-7-96_secrets.cpp` | 84 | 78 | `module_body` |
| `case/C-8-13_the_path_finders_discovery.cpp` | 65 | 59 | `f_genexpr, f_genexpr_2, f_genexpr_2_resume, f_genexpr_resume, module_body` |
| `case/C-8-15_locals_vars_and_dir_of_a_frame.cpp` | 10 | 4 | `f_under_other_names` |
| `case/C-8-16_the_variables_a_program_reads_at_its_start.cpp` | 7 | 4 | `f_again` |
| `case/C-8-17_the_encoding_of_the_standard_streams.cpp` | 7 | 4 | `f_again` |
| `case/C-8-18_a_literal_longer_than_the_limit_of_digits.cpp` | 7 | 4 | `f_again` |
| `case/C-8-19_the_compilers_warnings_at_each_start.cpp` | 7 | 4 | `f_again` |
| `case/C-8-24_a_programs_own_staged_texts.cpp` | 7 | 4 | `f_make_init` |
| `case/C-8-27_a_recursion_deeper_than_one_stack.cpp` | 6 | 3 | `f_rows` |
| `case/C-8-31_a_sequence_repeated_to_a_size_no_host_has.cpp` | 120 | 86 | `f_no_host_has` |
| `case/C-8-32_arguments_that_are_no_utf_8.cpp` | 7 | 4 | `f_second` |
| `case/C-9-13_the_steps_of_the_exit.cpp` | 7 | 4 | `f_again` |
| `case/C-9-14_when_a_module_dies.cpp` | 18 | 9 | `f_made, f_namespace, module_body` |
| `case/C-9-18_the_order_of_an_instances_attributes.cpp` | 173 | 131 | `module_body` |
| `case/C-9-19_rings_through_containers.cpp` | 6 | 3 | `f_counts` |
| `case/C-9-22_an_exception_while_locals_are_read.cpp` | 6 | 3 | `module_body` |
| `case/C-9-23_a_generators_locals_across_its_suspensions.cpp` | 9 | 3 | `f_run` |
| `case/C-9-24_locals_of_each_scope_and_their_snapshots.cpp` | 13 | 10 | `f_sharing` |
| `prelude/_ast.cpp` | 132 | 128 | `f_repr_depth` |
| `prelude/_csv.cpp` | 7 | 3 | `f_Dialect_new` |
| `prelude/_decimal.cpp` | 16 | 6 | `f_Decimal_as_tuple, module_body` |
| `prelude/_hmac.cpp` | 11 | 4 | `f_hmac_start` |
| `prelude/_struct.cpp` | 66 | 48 | `f_unpack_args` |
| `prelude/_suggestions.cpp` | 7 | 3 | `f_generate_suggestions` |
| `prelude/_typing.cpp` | 10 | 3 | `f_unpack_typevartuples` |
| `prelude/binascii.cpp` | 44 | 26 | `f_b2a_base32, f_strhex` |
| `prelude/bootstrap_external.cpp` | 69 | 50 | `f_ExtensionFileLoader_is_package, f_FileFinder_init, f_path_split` |
| `prelude/build_class.cpp` | 16 | 12 | `f_has_slot` |
| `prelude/memoryview.cpp` | 39 | 17 | `f_has_slot, f_hex_separator, f_memoryview_getitem, f_memoryview_setitem` |
| `prelude/templatelib.cpp` | 6 | 2 | `f_Template_values` |

</details>

## 5. Control checks

shapes.py sweeps the unmodified programs(2100) in order, compiles each as Python, then calls to_cpp with BELLA_CHECK_LAYOUT=on. It counts and delegates to the real validation.control.check, tracking diagnostics and unsupported inputs separately. A sample candidate has its own machine and a MakeFunction for <genexpr> in a block whose path is inside an actual loop body of that machine. A nearby child function alone does not qualify.

**Ran all 2,100 programs.** shapes.log gives 7,234 plans including 3,845 generator machines, 0 refused, 0 unsupported and 0 other errors in 579.2 s. 424 machines met the loop-site criterion. Seed 129 selects 200 distinct (zero-based program index, code path) pairs from that ordered list. There can be several machines per source.

Each baseline is checked and reprinted unchanged. For each row remove one member at a time from finals, loops, clears, live, flags or transfer. For empty owner lists insert one field (its index for live). For routes to rows change one destination, or drop it when only one row exists. Remove one loop unwind entry at a time, or insert one for an empty list. Sample up to five nonempty step unwind lists per machine and remove one member each. All edits start from the original. Check layout edits through validation/layout.py 115–19, 343–56 first. Check the plan against its inputs via validation/control.py 387ff, 532, 788–809, 896–927. Independently print with unit.unit and Emitter, bypassing validation only for that comparison. No text means printing the altered input failed. Full edit identifiers and outcomes are in mutations0.tsv through mutations3.tsv. An initial one-generator pilot is excluded from counts.

**Every text-changing alteration was refused.** totals.py verified that exactly the seeded sample was present and no edit identifier was repeated. All 840 non-printable transfer edits caused AssertionError only during the bypass comparison. They had already failed validation. For the other edits, the emitter consumes the concrete cleanup lists (pipeline/l4/body.py 145–56). Changing a checked planning input such as a step's unwind without replanning downstream need not alter the already derived code.

200 machines in 174 programs, 22,699 edits.

| Field | Edits | Refused by layout | Refused by control | Accepted | Text changed | Text identical | No text | Changed and accepted |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| clears | 8,610 | 0 | 8,610 | 0 | 8,610 | 0 | 0 | 0 |
| finals | 1,239 | 0 | 1,239 | 0 | 1,239 | 0 | 0 | 0 |
| flags | 38 | 0 | 38 | 0 | 38 | 0 | 0 | 0 |
| live | 1,137 | 0 | 1,137 | 0 | 0 | 1,137 | 0 | 0 |
| loop-unwind | 1,328 | 1,328 | 0 | 0 | 0 | 1,328 | 0 | 0 |
| loops | 2,132 | 0 | 2,132 | 0 | 2,132 | 0 | 0 | 0 |
| route | 3,255 | 0 | 3,255 | 0 | 0 | 3,255 | 0 | 0 |
| step-unwind | 1,000 | 1,000 | 0 | 0 | 0 | 1,000 | 0 | 0 |
| transfer | 3,960 | 0 | 3,960 | 0 | 3,069 | 51 | 840 | 0 |
| Total | 22,699 | 2,328 | 20,371 | 0 | 15,088 | 6,771 | 840 | 0 |

## Verdict and row totals

**No new compiled observable mismatch found in 75c83ae.** The inactive-sibling refusal is fixed in the reduction and absent from the shape sweep. The class-cell publication bug is real and older. The evaluator-only global lookup, traceback and host metadata issues above also predate the change. The new lowering reduces eval2's leaked internal names. All 112 text changes are accounted for. The stronger claim that every changed C++ body contains a genexpr call has the 17 exceptions listed above.

The 37 original positions are covered by splitting Boolean alternatives, conditional arms, default and annotation scopes and adding new positions (gen.py, plus more.py for await). 57 synchronous placements × 64 labels and 15 isolated coroutine invocations. A row is one labeled input. Matrix rows include zero trips and natural short circuits. The 168 differences are one extra eval2 traceback level each, subdivided by exception. Counts exclude separate diagnostic probes, failed setup attempts and the mutation sample. [compare.log](compare.log) and [baseline.log](baseline.log) record the comparisons.

| Leg | Generated | Equal to CPython | Extra NameError level | Extra KeyError level | Extra TypeError level | Other differences | Stop at running the coroutine task |
|---|---:|---:|---:|---:|---:|---:|---:|
| CPython 3.15.2 reference | 3,663 | 3,663 | 0 | 0 | 0 | 0 | 0 |
| eval2 before | 3,663 | 3,480 | 78 | 45 | 45 | 0 | 15 |
| eval2 current | 3,663 | 3,480 | 78 | 45 | 45 | 0 | 15 |
| Compiled before | 3,663 | 3,648 | 0 | 0 | 0 | 0 | 15 |
| Compiled current | 3,663 | 3,648 | 0 | 0 | 0 | 0 | 15 |

**Limits.** Both compiled revisions additionally stopped once each at generator.gi_frame and code.co_names in isolated exclusion probes. The await operand could not execute in Bella. No direct Bella frame introspection, no forced consumption where the source itself discards or delegates, no exhaustive Cartesian product of impossible or redundant choices, no full eval1 matrix, no multi-field corruption or execution of altered C++, no full repository suite or reference-image build. All five requested review areas were reached. No fixes or commits.
