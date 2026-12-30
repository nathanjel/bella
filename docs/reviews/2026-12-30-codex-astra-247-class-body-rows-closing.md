# A247 · Closing check of b0edfe3f against 28296822

Read CLAUDE.md, the w173c account and A244. The review covers A244 verdicts 2 and 3, the open annotation question and the change boundary. CPython 3.15.2, PYTHONHASHSEED=0, bytecode writes and core dumps disabled. Offline. No builds, suites or corpus executions. Evidence paths below are relative to val/a247/.

## Change boundary

The commit changes six files. Two under tools/bella_lint (checks.py, scopes.py), two under tools/tests (comprehension_scopes.py, test_bella_lint.py) and the two pipeline/tests registered departure files. No compiler, runtime, specification or register change.

## Kept observations

`bash val/a247/run.sh prog` ran the test's source with the same mypy header. `pins.py` extracts literals and just `_expected` from the test, compares the program and pins with the parent via git show, and writes `pins.tsv`. No builder imported. All three printed 177 lines. The reference satisfied every pin, L2 matched its complete expected output, and L1 and L2 both matched the compiled pins throughout rows 36–145. This verifies expectations and evaluator results only. I did not run a binary.

* The only program edit is an insertion of 333 lines after source line 469. Old pins survive unchanged. Rows 36–84 also match A244's reference and expected class results line for line (33 departures, 16 controls).
* Rows 85–145 exactly exhaust the 32 new DEPARTURES pairs and 29 new CONTROLS entries. Each control must occur in reference output and is copied unchanged to the compiled comparison. There are no evaluator exceptions here. The test checks the new length, includes the final deletion control in the L1 slice and qualifies the class claims in its docstring.
* No shape in A244's list is absent. Rows 85–109 cover the earlier nested def, lambda and property, classmethod, both inner classes, list and generator in the method, sibling generator and lambda, deferred alias and annotation, increment, setter and readback, local, nonlocal, global, class and function type parameters, assignment, read, declaration, prior target and outer generator. Rows 110–131 add packs, ParamSpec, constraint, self and forward uses, nested expressions, generic bodies and keyword, builtin, private bound, same-named enclosing parameter for all three declarations, nonlocal and earlier/generator variants. Rows 132–145 vary the additional class use, including order, value default, decorator, base, annotation, plain use, first and inner iterables, assignment and deletion.
* Row 97 gives `NameError 37` versus `38 38`. Row 98 gives `99 99` on both sides. Row 99 gives the enclosing variable as 37 versus 99. Row 122 compares by identity and gives `builtin` versus `parameter` for len.
* The protective class-use comparisons each get their own class, e.g. ReadBefore, ReadBetween and ReadAfter. Literal isolation of **every** new control is incomplete. Row 98 shares Readers with the earlier reads and increment. The increment can change the very cell the setter test observes. Rows 116–121 share MoreParameters with departures, including three observations in one Nested alias. Rows 128–129 share BeforeTarget and 130–131 share AfterGenerator. The compiler analyzes all these uses together within each shared class.

## Linter replay and live oracle

`scans.py` calls `.venv/bin/python -m tools.bella_lint --no-strict-types --select D-68` with explicit lists of files. I used the original samples and reference/control observations in A244's TSV. `matrix.tsv` keeps A244's expected sites beside today's complete CLI sites. `compare.py` separates the two auxiliary sites below before checking exact one-based line and column and the absence of other diagnostics.

**99 of 99 changed reads warned exactly. Zero of 146 unchanged reads warned.** All seven misses now warn in both orders. These are the marked sites in the corresponding r_ samples.

| Form | _before | Other order |
|---|---|---|
| inner | 6:33 | 7:33 |
| layer | 7:33 | 8:33 |
| sibling | 5:16 | 6:16 |
| defer | 5:24 | 6:24 |
| ann | 6:26 | 7:26 |
| methodann | 6:26 | 7:26 |
| augment | 7:17 | 8:17 |

The CLI emits 101 warnings. A244 already includes the later annotation's warning at r_note_post.py:5:13 on the comprehension. The one addition to its expected lists is the earlier field at r_note.py:5:16. I forced both fields in `details.py`. The earlier one raises NameError, the later one returns 53, and both evaluators give 37 in each case. Both warnings are justified.

**Private names and messages.** At details.py:18:19 the private bound in K now warns when P targets `_K__x`. CPython raises NameError and both evaluators return K's first parameter. A target spelled `__x` in the enclosing class or placing the declaration first gives that parameter everywhere and no warning. At 30:19 CPython returns len itself and both evaluators return the parameter. At 37:13 the warning identifies the redirected store and the immediate int(y) is silent. The sibling read at 39:25 raises before the call on CPython and gives 99 after it, with outer y still 37. The evaluators read 37 before and 99 after, with outer y now 99. The new messages in checks.py:207–215 get these A244-5 cases right. The reader warning is conditional on reading before a write. The parameter message accounts for builtins. See below for limits on those claims.

**Test review.** Read the live oracle without running the sweep. The tests now specify 5,255 reader, 883 parameter and 20 write cases. Observations still come from the running interpreter with and without the triggering comprehension, now including the enclosing variable for writes. The generators vary additional class uses independently of the observed alias or argument, include the missed forms, private-name and builtin identity checks, and mark sites independently. check_target requires exact positions, target, message and no surplus findings. For the assignments it distinguishes an augmented failure from the same return with a changed enclosing value. The separate tests cover straight-line readback and sibling timing. Parameter cases generally assert that a difference exists and check its site, without pinning every possible changed value. The kept program supplies concrete value pins.

## Independent traversal checks

`new.py` generated thirty.py and its control, with five independent functions per group. `check.sh` uses the runner commands in run.sh, CPython on the version with the candidate comprehensions replaced by None, and the same linter CLI on the original. `thirty.tsv` records every site and all observations. L1 and L2 agree with the controls throughout.

| Group | Changed | Exact warnings | Unchanged and silent |
|---|---:|---:|---:|
| Two nested classes, including intervening locals | 3 | 3 | 2 |
| Generator inside lambda inside method | 2 | 2 | 3 |
| Nested function argument, return and bound | 3 | 3 | 2 |
| Nested class method declaring nonlocal | 4 | 3 | 1 |
| Enclosing generic function's parameter | 3 | 3 | 2 |
| Inner class comprehension with the same target | 3 | 3 | 2 |

All 16 changed reads (including the implicit augmented read) and the simple store were located exactly. All 12 unchanged cases were silent. **One redirected write was missed.** At thirty.py:248:25, a method in K declares nonlocal y and executes `return (y := 99)`. All three runners return 99, but CPython leaves outer y at 37 and the control and both evaluators give 99. There is no diagnostic. The inner class's y = 81 does not bind the method's nonlocal. The new marker pass at scopes.py:148–161 covers Assign and AugAssign only.

### Additional checks of the changed traversal and wording

* **Conflicting diagnoses through an inner class.** In `edges.py:3–11`, C captures y in a comprehension, then K has a plain same-target comprehension followed by `a: y` and `type A = y`. CPython returns 53 twice without any cell write. Both evaluators return 37 twice. D-68 at 7:13 identifies the changed annotation lookup correctly. The new traversal adds empty-cell diagnostics at 8:16 and 9:22. Their prediction of NameError before a write is false. In `variants_run.py`, keeping only K's comprehension still gives 53 twice, keeping only C's raises NameError, and removing both gives 37 twice. The exclusion set globals_after in scopes.py:408–410, 425 and 448 belongs to one invocation of `_class_targets`. The outer walk does not see the inner class's lookup decision.
* **Immediate readback still warned.** In `edges.py:17–18,26–27`, after `nonlocal y` and `y = 99`, both `return (lambda v=y: v)()` and `return next(i for i in [y])` give 99 everywhere. The enclosing observation gives 37 versus 99. The stores correctly warn, but so do the unchanged loads at 18:30 and 27:37. There is no intervening call. `_readbacks` at scopes.py:100–102 skips the entire lambda or generator expression, including the default or first iterable evaluated immediately in the caller.
* **Wrong site for other nonlocal writes.** In `edges.py:35–36,52–53`, `for y in [99]: return y` and a standalone `(y := 99)` followed by `return y` each produce 99 with outer 37 versus 99 with outer 99. Each gets only a reader diagnostic at the unchanged return. The binding sites are silent. The no-comprehension control agrees with both evaluators throughout edges.py.
* **New wording still overpromises.** In `edges.py:39–46`, neither module nor builtins defines missing. The assignment `Dynamic.missing = 81` precedes forcing the lazy alias. CPython, the control and both evaluators return 81. The message at 41:23 says CPython raises NameError if neither module nor builtins defines it and the compiled side reads the parameter. Both claims need the condition that the class namespace has not already supplied a value. Removing the attribute write gives NameError versus the parameter. See the last four rows of `variants_run.ref`, .l1 and .l2. This tests the changed text, without requiring the linter to predict arbitrary class mutations.

### File scans

The pinned interpreter's sysconfig stdlib is the pinned interpreter's `lib/python3.15`. Recursive .py enumeration excluding directories named test or tests gave 694 files outside site-packages and 404 inside it. All **1,098 library files and 442 conformance/cases files** were linted. Each group exited 0 with empty stdout and stderr. Zero warnings to adjudicate. See scan.log and the stdlib, site and cases .files and .lint files. No case program was executed. Separately, kept.lint has 65 class-section sites (33 original, 32 added), including the increment and store and no immediate return warning.

## The enclosing type parameter

**A warning on the open field would be true.** See details.py:44–59 and own.tsv. With module y = 53, forcing the field of `class C[y]` after `[y for y in ()]` gives 53 on CPython. Without the comprehension CPython returns the parameter. The identity pair is `False True` on CPython and `True True` on both evaluators. With no module y, CPython raises NameError, while both evaluators return the parameter. With len it reads the builtin, while both evaluators again return the parameter. All three are silent. tools/tests/test_bella_lint.py:475 requires silence on this shape.

`own.py` and `own_control.py` cover 41 cases with the class's own type parameter and one with an enclosing generic function's parameter. Both evaluators match every control. The class cases give **16 silent differences**, 11 accurately diagnosed differences and 14 silent agreements.

* After either a plain or a captured list target, seven direct reads silently give 53 instead of the parameter. These are a field, ordinary alias value, method argument, method return, alias parameter bound, generic method type default and nested generic class constraint. Set and dict field variants add two more misses. The extra generic-function case, a field in a class inside `def outer[y]()`, is silent too.
* Moving each of the seven annotations before the plain target keeps the parameter. Before a captured target they raise NameError and warn correctly. A method body and an alias's nested lambda keep the parameter for a plain target and raise and warn for a captured one, in both orders. A generator replacing the field's list, a protective direct read and a direct class value read all agree and stay silent.
* scopes.py:441–452 checks whether the **child declaration** introduces the parameter. For a free use of an enclosing parameter, globals_after blocks the cell warning and from_function at 394–401 excludes the type-parameter table. The lost binding therefore gets no diagnostic.

## Outside this review

* The pre-existing L1/L2 differences remain at output lines 147–150, 158–162 and 169–172, all outside the class slice.
* The linter could already flag a lazy alias whose class attribute is set before evaluation. The new message for that site is assessed above.

## Verdicts

1. **hold** — The A244 matrix passes. Share inner annotation lookup decisions with the outer reader walk so edges.py:8–9 lose the false cell diagnoses. Visit immediate lambda defaults and first iterables in `_readbacks`. Mark nonlocal NamedExpr and for targets as writes, propagate their values to the immediate readbacks and keep the augmented read at its target. Add exact-site live controls for thirty.py:248 and edges.py:3–55. Qualify the parameter message with class-namespace precedence before describing module, builtin, exception and compiled fallback.
2. **hold** — All shapes and two-sided pins are present. Give the 11 shared new controls their own classes. Split MoreParameters' six controls, separate method and class in both BeforeTarget and AfterGenerator, and move the setter and its sibling read into a dedicated class with its own enclosing y, retaining the paired observation of that variable. `isolated.py` demonstrates this split. Its 12 output lines match rows 98–99, 116–121 and 128–131 on all three runners with no pin changes.
3. **hold** — Replace the silence assertion at test_bella_lint.py:475 with an exact warning at the affected read. When a class-visible reference changes from free to global, resolve its enclosing binding through type-parameter tables too. Report CPython’s changed lookup and Bella’s preserved parameter at the read and add the later field, alias, annotation, bound, default and constraint cases with the controls above. Preserve the existing empty-cell warnings for genuine cell reads.
4. **accept** — Only the six in-scope files changed.
