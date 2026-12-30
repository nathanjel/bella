# A223 · Nested directives, independent review

Reviewed da7f507e and e4f8549c against 3acf5cc3. Read CLAUDE.md first. Offline, no nightly query. The pinned interpreter reports CPython 3.15.2. Local g++ reports Fedora GCC 16.2.1, so native runs are local evidence. No corpus or whole suite.

The build path is hardcoded in pipeline/build.py. To confine writes, I used private source trees under this directory, the checkout virtual environment, a private TMPDIR and the checkout slot manager. For the sweep and case builds I invoked pipeline.build.build inside val/wtest.py to remove each executable immediately. This uses the compiler and slot manager called by val/wbuild.py and omits the copy of the binary and main C++ beside each source. The batch tree reused local content-keyed build artifacts. The kept test had its own build tree. Core limit zero. At start df showed 118G free. The first measurement starts with an empty private build directory.

## Findings at a glance

C-3-137 passes all three Bella legs. The kept test catches each of nine isolated reversions. Only C-3-137 changes emitted C++ in the comparison. Two holes remain in the class-to-annotation lookup covered by this review. An earlier eager comprehension changes CPython's class symbol table for a later alias, and the native annotation entry builder ignores a class binding when deciding whether to read a cell. Both have reduced pre-change witnesses. They are gaps in coverage of this resolution rule. I found no evidence that the commits introduced either one.

There are 3,282 reference runs and 3,282 runs on each evaluator. The twelve compiled programs produced 2,337 completed comparisons and eight observed refusals. Of the 937 unexecuted rows, 16 have further statically declined annotation entries. The native sample falls 663 completed comparisons short of 3,000. I respected the twelve-program cap and dropped each stopped program.

## Transcription audit

Line numbers refer to HEAD and val/cpython-src/tree/Python-3.15.2/Python. I read both git shows. The earlier resolver change is at 406–410, the later ones at 164–167, 415–417, 438–441 and 603–605.

* symtable.c 2227–2288 records the directive even without a use. Collecting both sets for the class is correct. Sorting does not preserve source order but these directives allocate no fast local and the free tuple is sorted. Function directives were already collected. CPython also sets DEF_GLOBAL on the module entry for a nested global (1589–1608). Bella's module takes its own statements and walrus globals (frontend.py 3539–43). The module's NAME vs GLOBAL distinction can matter with split globals and locals.
* analyze_name (669–785) checks explicit global, nonlocal, bound here, then class-entry global, class-entry bound unless nonlocal, enclosing bound, inherited global, default. The last two both yield GLOBAL_IMPLICIT. Bella 367–393 has that effective order for ordinary identifiers. Its hidden temporaries are handled first. No separate global set is necessary for the final classification. No type_params set is maintained. CPython removes local shadows from that set or adds type parameters and rejects nonlocal of a type parameter. Bella relies on the host compile in frontend.check_compile for that, conflicting directives, module nonlocal, source order and locations. On hand-built L1 the fallback SyntaxError and precedence are weaker. Class-entry bound has **two extra exemptions**, `__classdict__` and `__conditional_annotations__`, even for user spellings. The C check is on flags, with no spelling test.
* analyze_block (1153–1333) copies incoming bound and global **before** analyzing a class, then adds `__class__`, `__classdict__` and `__conditional_annotations__` to the child's bound. No class locals or class global removals flow into ordinary child functions. For other scopes it takes the sets **after** the directives and unions in function-like locals. Bella constructs the class set later from unmodified input, with the same effect. Subtracting s.globals only outside classes is correct. Subtracting every GLOBAL_EXPLICIT would wrongly cut off a lambda below a class-visible annotation that *inherited* the class decision. Module locals are excluded except compiler temporaries. C still passes the post-analysis type_params set. analyze_child_block (1347–1379) copies all four sets, including the free names accumulated so far. Bella copies bound and unions independent child returns, omitting sibling carry-in. C uses that carry-in in its free-set bookkeeping, including inline_comprehension, while update_symbols uses the child's own newfree.
* The entry is the defining class's **symbol table**, never the mapping or a blanket lexical parent. The new conditional is the C test (1269–78). Pass the current class or the existing entry only when the child has ste_can_see_class_scope. Type parameters directly in a class (1697), class-defined aliases including generic ones (2052), bounds and defaults inheriting the flag (2715), deferred class annotations without future annotations (2904), and function annotations in class or class-visible generic scopes (2950) qualify. Ordinary functions, lambda, generator expressions, comprehensions and another class body cut the link. A new class supplies its own entry to its children. Bella uses generated function flags, frontend.py 761, 889, 990, 1111, and suppresses future annotation lookups. Its generated scopes, storage of hidden parameters, and syntactic _uses_class_cell / _needs_classdict tests are not the C symbol walk.
* C 1281–1326 analyzes the comprehension as a child first. Only eager comprehensions outside a class-visible annotation parent are merged. It splices grandchildren, skips .0, merges flags and uses, drops free names supplied locally with no capturing child, treats special class names as implicit globals in a class unless needed below, and retains DEF_COMP_CELL. Bella keeps a helper and marks *every* non-generator comprehension inlined (frontend.py 2541), then reconstructs visible slot tables (resolve.py 450–557). This does not implement that exception or all flag and slot merging. D-68 covers a free read after the target is captured. Question 121 in DECISIONS.md covers D-71 for a target sharing the function's nonlocal. The local TOML ends at D-69. I found no general exception for users' three code tuples. D-34 concerns rewritten import machinery.
* C analyze_cells turns function-like locals captured below or in inlined_cells into cells. drop_class_free removes the three special names and sets flags. Bella additionally handles synthetic cells and relies on a frontend binding for the conditional set. update_symbols 1007–1119 sets DEF_FREE_CLASS for **every** existing symbol with a child free requirement when classflag is true. Both class and can_see_class are correct. Bella omits the redundant flag for FREE because that name is already in freevars. A class-visible local is converted to CELL before this test. For a missing symbol, C skips insertion if bound exists and lacks the name, without removing it from the propagated set. Bella drops it and also skips when bound is None (module). That is not literal equivalence even if ordinary lexical children cannot introduce an unbound free name.
* codegen.c 3295–3397 uses LOAD_FROM_DICT_OR_GLOBALS only with class visibility **and GLOBAL_IMPLICIT**. The changed GLOBAL_EXPLICIT path is correct. For DEREF loads the C test is class outside inlining or class visibility, including CELL. Scopes.ref uses ordinary cell for CELL, hardcodes `__conditional_annotations__` for FREE, and counts on helper scopes to avoid a class mapping inside comprehensions. These are additional differences from a literal transcription.

### First evaluator

Compared eval1.py 1343–1514, 1986–2004 with codegen_nameop and bytecodes.c 2008–2034, 2222–2250 and 2393–2422. Store and delete were unchanged in both commits.

| Branch | CPython operation and order | Assessment |
|---|---|---|
| Own global, or the new stop at an enclosing function global after skipping classes | LOAD_GLOBAL, module then builtins | Correct for ordinary names, including a removed module entry. A nearer function local or cell wins before reaching that stop. |
| Class, except own global | LOAD_NAME, mapping then globals then builtins for a class local or implicit global. LOAD_FROM_DICT_OR_DEREF, mapping then outer cell for a free name including explicit nonlocal | Correct to try the mapping even for nonlocal. Only KeyError permits fallback. A missing class local skips outer cells. Empty free cell raises NameError. |
| Annotation, after checking own locals | Class explicit global uses LOAD_GLOBAL. Otherwise try class mapping, then LOAD_FROM_DICT_OR_GLOBALS fallback if class-bound or implicit global, or LOAD_FROM_DICT_OR_DEREF fallback if free | The new tests before and after the mapping match those operations for ordinary names. This assumes classdict_scope exists, with an initialized classdict cell. |
| Ordinary local, captured variable, module | LOAD_FAST_CHECK or LOAD_DEREF locally, LOAD_DEREF from enclosing function, LOAD_NAME at module | Own missing local gives UnboundLocalError, a missing enclosing cell gives NameError. Inlining is simulated by finding the containing frame. Module lookup uses the same dictionary as globals for a normal script. |
| Writes, deletion and += | STORE_GLOBAL / DELETE_GLOBAL for global. STORE_DEREF / DELETE_DEREF for nonlocal or own cell. STORE_FAST / DELETE_FAST for other function locals. STORE_NAME / DELETE_NAME through class or module mapping | The destinations agree for ordinary names. No mapping fallback on a nonlocal write or delete. += loads first, so it can take a prepared value and write the result into the cell. DELETE_NAME replaces mapping failure with NameError. Bella catches Exception, narrower than C's any failure. |

Remaining limits of the walk include dictionary membership as a proxy for a statically resolved slot, _enclosing_binding skipping all classes and not checking a function global barrier (invalid ordinary nonlocals are already rejected), no parallel `__classdict__` cell branch beside `__class__`, a syntactic class_cell search for zero-argument super(), exclusion of class-body callers from the enclosing `__class__` lookup, and special handling of `__conditional_annotations__` before globals. Synthetic loads use temporaries. The method that supplies public code tuples uses the L2 resolver even in eval1, so a layout error common to both evaluators is not independent confirmation.

Two additional three-leg checks make the limits concrete. [inner.py](small/inner.py) reads `__class__` while the outer class cell is still empty. CPython and eval2 catch NameError. Eval1 reads module value 1 because the caller is a class. [mapping.py](small/mapping.py) makes `__delitem__` raise a direct BaseException subclass. CPython replaces it with NameError. Both evaluators expose Failure. These also occur on 3acf5cc3 ([inner.log](inner.log), [extra.log](extra.log), [before.log](before.log)). A further [special-name probe](small/special.py) failed in CPython itself, status 1, first line in extra.log, SystemError on compiler_lookup_arg for `__classdict__`. I excluded that probe from the comparisons. These checks are outside the numbered grid.

## Independent sweep

gen.py does not import the kept generator. Random seed 223155 after fixed Cartesian products. The initial 3,072 rows are distributed across twelve files. Six files acquired additional rows before their native builds. 523 refused inputs in refusals.json compare equal by exception type and msg with the one front end shared by all three Bella legs. counts records the number of statement scopes before expression suffixes. The reference and evaluator commands and return codes are in sides.py and sides.log. A pilot without a module fallback for `__classdict__` produced a front-end refusal on six batches per evaluator (pilot.log). implicit.py isolates it. The final sweep supplies a module sentinel of -101 for that name.

## Order-sensitive counterexample

[small/order.py](small/order.py) is sufficient, even with an empty iterable.

```python
x = 0
def f():
    x = 1
    class C:
        [x for x in ()]
        type A = x
    return C.A.__value__
print(f(), f.__code__.co_cellvars)
```

CPython gives `0 ()`. Both evaluators give `1 ('x',)`. The first difference is the selected namespace, the second is a spurious closure cell. The old evaluators give the same wrong answer (minima.log, base/ has both files from HEAD~2). Moving the comprehension after the alias or changing it to a generator expression gives 1 on all three interpreter runs. An explicit class nonlocal still selects 1, an explicit class global selects 0 at HEAD (small/controls.py).

symtable.c 805–932 copies an absent target's low flags into the class symbol table when it merges the eager comprehension, *between* child analyses at 1292. A later class-visible child sees DEF_BOUND at 750. The class dictionary lacks that target, so lookup falls through to the module. This is separate from changing the value of a captured target after a comprehension. The mixed alias makes the distinction precise. Its direct read must see the module, its lambda must still close over the enclosing function. A blanket addition to all class locals would change earlier children too.

[ordered.py](small/ordered.py) pins down when the merge must happen. For the two aliases in one class, CPython returns 1 for the earlier one and (0, 1) for the later direct read paired with a lambda. The evaluators give 1 and (1, 1). A class-body read anywhere, even later, already puts x in the original symbol table, preventing the copy. A deferred class annotation group first encountered before the comprehension keeps its initial resolution for both annotations. Move its first annotation after the comprehension ([deferred.py](small/deferred.py)) and CPython gives `({'b': 0}, ())`, both evaluators `({'b': 1}, ('x',))`. See [ordered.log](ordered.log) and [deferred.log](deferred.log) for these supplementary checks outside the grid.

extend.py adds 144 order and directive controls plus 66 class binding cases to the last six batches. Total 3,282 runs per complete leg. The 18 order-sensitive differences span list, set and dict with ordinary and generic alias, bound, default, method annotation and mixed generic alias. The three method cases also expose a STRING difference. The generator expression, reversed order, global and nonlocal controls have no such value difference.

### Reading the evidence

[Differences by cause](differences.md) indexes every affected ID, with [observations](mismatches.jsonl) and the complete row sources in rows.json. Each row is stored as levels, use and source. Prepend gen.PRE to a source to run it separately. The raw per-program files use suffixes ref, l1, l2 and native. The index suppresses the unstable address inside eval2's unexpected annotation strings. The comparison itself is exact.

F is a function, C a class and P a class prepared with 70. Suffixes g and n declare global and nonlocal, then r, w or d read, write or delete. A bare directive is unused unless required by the bottom operation. The other binding spellings are defined in gen.B. In expression suffixes L is lambda, G generator expression, Q list, S set and D dict. An x marks a binding and ! a guard before target assignment. Depth is counted in generated levels, with the final operation allowed to introduce helper scopes. The fixed products cover four outer bindings × fifteen inner function/class/prepared combinations × nine uses, three × fifteen × fifteen for the three-statement-scope reads, and separate annotation, capture, directive and method products. Invalid combinations go through the refusal check. The random tail fills the remaining rows without repeating a path. Seeds and order are explicit in gen.py. The main 3,072 contain 1,274 / 1,255 / 274 / 269 two / three / four / five level paths counting slash suffixes, excluding the internal scopes of an operation.

begin resets the module variable to 20. The log shows (cells, free names, varnames) for instrumented functions, then values, errors and each stored binding on the way out. Functions use 31 upwards, expression binders use 41 upwards, and the final item is the module value or gone. Class observations read the class's own dictionary. A declaration with no variable of its own is observed at the owner without injecting a read. Expressions record their bound targets inside the expression. Values like a module, class, exception, callable or type parameter are represented by stable names. Errors stop evaluation of the affected operation. The experiment observes accessible Python functions, including lambdas, methods and defaults, without reading hidden code constants. E-02 in dialect-spec.md explicitly admits all three requested tuples.

## Kept test sensitivity

test_refusals checks the partition counts and calls the shared lower. Four parametrizations take every fourth accepted program, yielding 212, 212, 211 and 211 rows. There are four calls to build with g++ installed and no builds for the 183 refusals. Each batch checks CPython first, eval1 then eval2 and finally native output. Its exception table checks the exact CPython lines before substituting the 12 registered Bella results.

All nine logical changes were detected. mutate.py restores each original branch by itself in mut/, runs the **actual** test_scopes for a batch containing a witness, and restores HEAD in a finally block. The test runner records the first unequal line. A sentinel in place of build would identify survival through both evaluators. It was never reached. These are sensitivity tests, separate from the complete cold and warm runs. See mutations.log and the nine .diff files.

| Reverted in isolation | Batch | First failure |
|---|---:|---|
| eval1 enclosing function stop | 1 | eval1 local/global/def reads 1 instead of 0 |
| eval1 prepared nonlocal lookup | 0 | eval1 local/prepared/default reads 1 instead of 88 |
| eval1 explicit class global in annotation | 3 | eval1 local/cglobal/alias reads 1 instead of 0 |
| eval1 bound class fallback | 1 | eval1 local/cdeleted/alias reads 1 instead of 0 |
| resolver class boundary | 2 | eval1 exits 1, first line `Traceback (most recent call last):`, missing nonlocal binding |
| resolver class directive collection | 2 | eval1 local/cnonlocal/global/def loses the x cell |
| resolver class entry propagation | 1 | eval2 local/cglobal/bound reads 1 instead of 0 |
| resolver annotation free forwarding | 2 | eval2 exits 1 during lowering. The test preserves only the tail of stderr, beginning mid-line in this case |
| resolver explicit global name reference | 3 | eval2 local/prepared_global/alias reads 88 instead of 0 |

## Conformance cases

The 15 prefixes in val/w161/cases already include C-3-137. The harness checked one case per prefix. Eval1 passes 5/15, eval2 13/15. All 15 compiled runs pass. C-3-137 passes on every leg. [Case-by-case results](case-status.md) match all three checked-in baselines and the worker's results. I used the exact case files, harness comparison and default typed build path in [test_fifteen.py](batch/val/test_fifteen.py). Each leg and prefix has its own .log and .err, including the reported program status and stderr where they differ. Harness failures themselves return 1.

* Both fail C-3-70 (exit 1, first stderr line `Traceback (most recent call last):`) and C-8-15 (eval1 refuses function locals, eval2 shows generated locals).
* Eval1 also differs in stdout for C-2-11, C-9-11, C-9-22 and C-9-26, and refuses function locals in C-6-39, C-6-47, C-8-03 and C-9-24 (70, first stderr line in each per-case log).

## Additional findings from the wider grid

### Staging is a second resolution path

The first native batches include explicit exit 70 stops. First stderr lines are saved unchanged in the numbered native.log files. No debugging or tracing used. [declined.json](declined.json) lists 24 declined method annotation entries by parent, source ID and reason, including entries a previous stop prevents the binary from reaching. These are build decisions, not 24 observed exits.

[small/declined.py](small/declined.py) demonstrates it with an enclosing assignment and a class assignment, [small/typeparam.py](small/typeparam.py) with a type parameter and a class assignment. CPython prints `{'t': 'x'}` for both. Calling evaluators_for_text on the two reduced sources at HEAD and with both files restored to 3acf5cc3 gives the [same refusal](stage-minima.log). After loading `__classdict__`, the entry builder expects LOAD_FROM_DICT_OR_DEREF x, whereas CPython actually uses LOAD_FROM_DICT_OR_GLOBALS x.

In pipeline/staging/annotations.py around 303–346 the class record stores an empty binding set and the global directives. _resolve tests owner.type_params then walks past classes. visit_Name (374–395) checks the visible class's explicit global but ignores its other bindings. This bypasses the repaired resolver. A class binding can suppress even a type-parameter closure in the annotation. The independent agreement check correctly declines an incorrect load sequence. Keep that check. The exit text labels this [P2+]. The functions/reflection row of docs/dialect-spec.md line 55 places STRING and FORWARDREF, even for an unbound name, in [P1]. Neither reproducer asks to evaluate annotation text. Three of the 24 declined entries follow an earlier eager comprehension and need the same ordered merge as the value path.

### Interpreter and layout findings

* In all 157 three-format rows eval1 raises ValueError for STRING. Eval2 returns a lowered expression in 126 (54 lcf, 32 lcg, 40 lg). Compare [small/format.py](small/format.py) and the existing open RL-1516. With missing names, eval1 also gives AttributeError in place of a ForwardRef in 14 of those rows ([small/forward.py](small/forward.py)). The evaluators use the host library with synthesized functions. Format results therefore include implementation details of those functions. These failures predate the change. The switch from a dictionary helper string to a global helper string is visible in minima.log for the explicit class global.
* 20 methods in eval1 read the module sentinel instead of the implicit `__classdict__` cell. [small/dictcell.py](small/dictcell.py) prints 0 in eval1 and 1 on CPython and eval2. Both evaluators reject [implicit.py](implicit.py) without a module sentinel, exit 70, with the first stderr line in minima.log. wf.py 288–300 recognizes only `__class__` as an implicit binding. A method needs the class dictionary cell even when no ordinary scope binds that spelling. The method controls reading `__class__` and using super() agree.
* 2352, 2710 and 2755 have the wrong co_varnames order. [small/layout.py](small/layout.py) gives ('t', 'x', 'y') on CPython and ('t', 'y', 'x') on the evaluators. A fast local first used inside an eager comprehension takes its slot at that use, even if its binding is later or annotation-only. _inlined_varnames includes the target t but omits the enclosing x at this site. scan_slots.py independently paired 6,030 ordinary function and lambda code objects by unique qualified name, leaving 41 unpaired and excluding compiler-only and generator scopes. Its 18 differences are these three and the 15 spurious x cells in the ordering grid. The three mixed aliases already have a genuine lambda capture.
* Eight simple post-capture reads ([small/capture.py](small/capture.py)) and one nested capture (2392, [small/nested.py](small/nested.py)) show D-68. The latter also changes the intermediate target read. Three early guards with a declared nonlocal ([small/nonguard.py](small/nonguard.py)) are D-71. I set those 12 aside. Three further guards (1995, 1999, 2003, [small/guard.py](small/guard.py)) have the same mechanism but **no nonlocal declaration**. CPython exposes a cell before the first assignment. Both evaluators raise UnboundLocalError. I record these separately because Question 121 says nonlocal and D-68 describes the later read, not this earlier one. Including that extension would give 15 departures. None of those counts includes the 18 class-order rows.

### Were the differences new?

For the evaluator differences I ran the same functions on the pre-repair files, in groups of up to forty. [baseline-diffs.log](baseline-diffs.log) and [before-rows.jsonl](before-rows.jsonl) cover 170/210 unequal eval1 results and 159/159 unequal eval2 results. None of those 329 had been a full match before. In 127 eval1 and 58 eval2 comparisons the normalized result stayed the same. The remaining 43 and 101 were all format probes. An improved cell layout or improved VALUE result can coexist with a wrong STRING result. Eval2's rendering also includes generated function numbers, which depend on batching. The old eval1 group prevl1120.py exited 1, first line `Traceback (most recent call last):`, before producing output. I dropped the program, leaving forty eval1 histories unknown.

## C++ comparison method

emit.py uses the typed build path through construction of every translation unit, including auxiliary entry points, imported modules, staged text and the main driver. It intercepts the list at the object compilation boundary, so no linker or runtime library build is needed for the comparison. old/ has HEAD sources except for git show HEAD~2:pipeline/l2/resolve.py. Both runs use the same source paths and filenames. Hashes and byte counts in new.jsonl and old.jsonl are keyed by program and unit. The six committed examples also get a direct byte comparison against examples/out on both runs. selected gives the forty case filenames in groups of ten class/annotation, ten closure and twenty other programs. C-3-137 is intentionally included as a positive control.

[units.log](units.log) records all 46 comparisons. Exactly one changed translation unit in 6,903 occurrences for the forty cases, and zero in 570 occurrences for the six examples. All six main units also matched the committed bytes. The one change is the C-3-137 module (81,773 → 82,128 bytes). [c137.diff](c137.diff) shows level handed through in_a_class and Declares, then rt::load_deref replacing rt::load_global at the method's line 72. Its class declares global level, the enclosing outer binds level. This is the intended repair. Entry points, driver and dependencies stayed equal.

### Timing and scope of builds

[Timing log](timing) for `.venv/bin/python val/wtest.py pipeline/tests/test_scope_resolution.py --durations=6` under BELLA_ORACLE=off. Both runs passed 5/5, four builds in each. Wall times include slot wait, startup and teardown. The first started from an empty private build directory and includes compiling runtime and dependencies. Concurrent C++ text comparison could populate shared lowering and staging intermediates during it. The second reused object caches. This is a loaded shared Fedora host, not a timing guarantee.

| Run | Wall | Slowest executable test | Refusals |
|---|---:|---:|---:|
| Cold | 34m 28.649s | 2056.58s | 2.73s |
| Warm | 1m 19.607s | 70.42s | 1.30s |

### Native execution ledger

The generated programs used the same slot-managed parametrized test approach as the kept test (batch/val/test_batch.py via val/wtest.py, two groups of six). For these untyped sweep programs only, I used BELLA_ORACLE=off and BELLA_PROGRAM_FLAGS=-O0 to reduce compilation work. Exact fidelity, normal library flags and local content-keyed dependencies. All twelve linked. The kept test, conformance cases and emission comparison use the default program flags. The scratch runs use a fresh disk check and remove executable directories and per-chain objects as they finish.

[Per-program outcomes](native-status.md) and [every ID's status](native-status.json). 2,337 outputs, eight observed exits 70 and 937 rows beyond the stops. The stopped IDs are 1086, 1087, 1094, 1270, 2164, 2245, 2919 and 3080. They account for eight of the 24 declined entries. The sixteen others have a known build refusal but no observed exit. No stopped program was restarted. For 2,326 complete native observations the output matches CPython. Of the eleven unequal outputs, four are D-68, three D-71, two early guards lacking the declaration, one slot order (2352) and one class merge (3074). In 3074 the class list comprehension binds 41, the generic alias then returns 20 in CPython and 31 in all three Bella legs. CPython's outer code has no x cell, Bella's does.

The evaluator totals are 210 unequal in eval1, 159 in eval2, 210 distinct across the observed legs including native stops. Counts by cause overlap. All three Python runs for the final inputs exited zero with empty stderr (sides.log for batches 0–5, more.log for the extended 6–11). The final 12 native programs include every source, but the order of the rows left the native run short of 3,000 complete comparisons. A missing output is not counted as a pass.


## Focused modules

I selected [28 filenames](modules) with [select_tests.py](select_tests.py) by filename or module docstring, treating line breaks as whitespace. This includes three matches on dependency closure. I included two additional modules run by the worker, test_exclusion_report and test_review_2026_11_24_a44. [requested.sh](requested.sh) and [rest.sh](rest.sh) index [focused](focused) from zero. The kept test is separate, as above.

I limited two corpus-dependent checks. The unmodified test_l2_resolve.py ran from a private root containing only the selected forty cases and also covered its seven library sources. For test_temp_slots I selected its standalone frame-size test under wtest. I also ran its per-module checker over those forty cases, preludes, examples and the twelve default standard library texts. [limited_slots.log](limited_slots.log) shows 114 texts, 193,821 assignments, 3,860 method loads and 130 chains with zero wrong and zero refused. The corpus test's minimum of more than 5,000 method loads would require a larger input. I did not claim a pass for that test.


The first two runs passed 27 and 35 checks ([casesA.log](casesA.log) and [casesB.log](casesB.log)), including the 15 case builds. [lexical.log](lexical.log) adds 136 passes from 18 modules. [library.log](library.log) adds 31 passes, including the selected test_temp_slots node. Altogether that gives 214 module checks plus the five kept checks, counting the kept test once. The two corpus restrictions above apply. All these wtest invocations exited zero. The separate generated sweep reported the eight native refusals as failures.

I removed the build trees and test binaries. The retained material is source, scripts, records of comparisons and logs under val/a223. The checkout has empty tracked and cached diffs.

## Decision

I would lift the hold on the nested-resolution repair after the following changes and verification.

1. In the resolver, merge an inlined comprehension's flags into the class entry at the CPython child-analysis position, only copying an absent symbol. Preserve the visibility of earlier annotation children and the original class lookup of any existing name. Do not merge a generator or inline inside a class-visible annotation scope. Give eval1 the same per-child binding decision when lookup misses in the class mapping. Preserve nested functions' access to the actual enclosing cell. Recheck the aliases in ordered.py, the first annotation in deferred.py and the no-cell result in order.py.
2. Use that same class-entry decision when staging annotationlib entry points. Collect the class's bindings, globals and nonlocals, including definition names. For a class-visible read of an otherwise unresolved name, a class global loads directly from globals. A bound class name without nonlocal uses the mapping then globals, even with an enclosing type parameter or function binding, and even when deleted. Only then consider enclosing cells. Keep checking the load sequence against CPython. Both reduced STRING examples must work and all 24 declined entries must be accounted for.
3. Keep four-leg tests for the counterexamples, their generator, position, explicit-directive and mixed-lambda controls, and the deleted and type-parameter staging cases. Verify at least 3,000 complete four-leg rows within twelve programs after the fix. Put potentially declining calls last or select them independently in the executable. Check C-3-137 and the unchanged-unit controls again.

This decision concerns how an ordinary name passes from a class to a class-visible scope. I would track the separate implicit-name, mapping-exception, evaluator annotation formatting and comprehension layout observations above independently. The 12 registered departures do not enter the decision.

hold
