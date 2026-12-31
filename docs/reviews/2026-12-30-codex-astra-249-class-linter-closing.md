# A249 · D-68 conformance review

I compared 7a6074b0 with b0edfe3f after reading CLAUDE.md, A247 in full and the worker's account. I used the local CPython 3.15.2 offline with hash seed zero, bytecode writes and core dumps disabled. All evidence paths are relative to val/a249/. No builds or corpus execution.

## Change boundary

The six paths in the commit are checks.py and scopes.py in tools/bella_lint, comprehension_scopes.py and test_bella_lint.py in tools/tests, and the two registered_departures files in pipeline/tests. No changes to the specification, register, compiler implementation or runtime.

## Replay of the three holds

I ran replay.sh, then check.py. The latter uses git show and literal extraction without importing the build module. It constructs expected output independently from the pin values including the socket branch, AS_CPYTHON and SECOND_EVALUATOR. See check.log, pins.tsv and prog.{py,ref,l1,l2,lint}.

* The shared globals_after set is owned by _tables. The inner class records its lookup before the enclosing reader walk. In A247 edges.py the only warning on lines 3–11 is 7:13. Both forced results are 53 versus 37 in each evaluator. The four redirected assignments warn at 17:13, 26:13, 35:17 and 52:14. Each returns 99 but leaves 37 versus 99 outside. No extra load warning. The lazy alias at 41:23 still warns when all three return 81, as A247 allowed. The message now expressly gives class namespace precedence on both sides before specifying module, builtin, NameError and parameter fallback.
* The thirty.py replay has exactly the 18 differing targets and no warnings at the 12 agreements. In particular 248:25 is a write and 201:17 is the augmented read. _readbacks visits immediate lambda defaults and first iterables. _read_sites marks NamedExpr and loop stores and preserves the implicit augmented load. The live write variants reproduce the nested class with a local of the same name, standalone and returning walruses, for, first iterable and lambda default. The separate stacked and namespace tests check all four combinations each. These are equivalent small controls with independently computed coordinates in their own sources.
* All 99 old departure pairs and 47 old control strings survive by value. The other four pin objects are identical. The observations for rows 98–99 now come from Setter in writer with its own y. Rows 116–121 use LambdaAlias, ListAlias, GeneratorAlias, FunctionBody, ClassKeyword and MethodBody. Rows 128–131 use separate Method and Class variants of BeforeTarget and AfterGenerator. All 12 outputs match A247 isolated.py on each runner. Removing the 44 inserted rows reproduces the complete prior 177 lines for each runner.
* All 221 CPython lines satisfy the reference checks and all L2 lines match their expected values. Both evaluators match the compiled pins throughout rows 36–189. Rows 146–189 exhaust the 30 new departures and 14 new controls. No compiled result inferred beyond checking those pins.
* The silence assertion is replaced by an exact D-68 at 3:8 on y with the revised message. The new enclosing lookup skips class namespaces and finds enclosing type parameters. A247 own.py now has exactly 28 warnings on 28 differences and none on 14 agreements. That includes all 16 former class misses and the extra enclosing generic function. check.log lists each recovered position. The earlier capture cases still diagnose the empty cell. The three extra probes in details.py at 46:8, 53:8 and 58:8 distinguish module value, missing name and builtin from the parameter by identity.

## Tests and real-code scan

The requested pytest invocation exited 0 with 43 passing cases and test_table deselected (tests.log). observations runs concatenated generated sources on sys.executable with -P -s, parses each live tuple, and pairs it by name with a second run replacing the trigger with None. For writes the comparison includes the outer value, result and exception. The 20 forms times two owners, two orders and five surroundings give 400, retaining the old 20. The enclosing sweep has two owners, ten forms, six triggers and two orders plus missing and builtin, giving 242. The control checks identity, then the live answer selects the warning or silence. The message strings are fixed. check_target requires the whole list including rule, line, column, target and message. I found no loosened assertion against the parent. The earlier annotation string was factored out unchanged, the parameter wording updated, and the kept slice and output count extended.

scan.py enumerated the pinned sysconfig stdlib recursively, excluding directory components test and tests. The D-68 CLI returned 0 with empty stdout and stderr on 694 ordinary library files, 404 site-packages files and all 442 conformance/cases files. See scan.log and the three .files and .lint pairs. There was no warning to replay.

## Independent matrix

**The commit loses ten warnings at reads where CPython returns 62 and both evaluators return 91.** All ten still warn at the preceding store. Counting programs with any warning would miss the regression.

I generated 361 distinct standalone sources with matrix.py. Each ran separately under the requested CPython, L1 and L2 commands. The D-68 CLI took explicit filenames in groups. All completed without stderr. L1 and L2 agreed on every output. Each group has a source directory, a .json file of exact markers and three outputs per program, a .log and the complete .lint output. Run matrix.py once per group in the table from the repo root, then compare.py and parent.py with the pinned Python. The three forif observations were rechecked with an equality test (forif.log). The final generator includes it.

I recorded the one-based coordinates before linting. For reads I compared returned values or exception types, forcing lazy expressions and recognizing the parameter by identity (P). Future annotations were observed as stored strings. For stores I compared the enclosing or global variable separately, including deletion and handler cleanup. The augmented target counts once, including its initial read. A readback of 62 on both sides is an agreement even when the enclosing variable differs. The two output lines in extra capture the original store's destination before a callback overwrites it, then the subsequent read. I did not count the observer code as additional candidate sites.

[The complete matrix](matrix.tsv) gives use, expected warning site, all three measurements, status, actual position and exact wording. compare.py rejects any duplicate, surplus or displaced diagnostic. The established function rule reports at the comprehension binding the target, including an inner one. I give both counts because that site can be apart from the observed use. Each functions program has just one probed use.

| Group | Programs | Differing, warned / total at rule site | Agreeing, warned / total |
| --- | ---: | ---: | ---: |
| writes | 95 | 28 / 36 | 17 / 144 |
| reads | 72 | 26 / 26 | 0 / 46 |
| parameters | 84 | 48 / 48 | 4 / 36 |
| functions | 40 | 23 / 23 | 1 / 17 |
| extra | 26 | 16 / 26 | 0 / 26 |
| names | 20 | 10 / 10 | 10 / 10 |
| fallback | 24 | 6 / 11 | 6 / 13 |
| **All** | **361** | **157 / 180** | **38 / 292** |

**Strictly on the read or write token, 134 / 180 differing and 37 / 292 agreeing sites warned.** The other 24 warnings are all at the function comprehension. The first five groups alone give 141 / 159 and 22 / 269 at rule sites. The final two groups deliberately stress implicit class names and include differences also seen with a generator, so the raw totals do not attribute every mismatch to D-68.

The matrix varies list, set, dict, generator, capture, nesting, declaration order, method, lambda, defaults, nested classes, annotation timing, alias, generic class and function bounds, constraints and defaults, global and nonlocal, and direct class reads. Write variants include comprehension filters, if and while headers, for and starred unpacking, with, match, except as and del. See the group definitions for the exact combinations.

I also ran the same D-68 CLI on all 361 files using the parent's unmodified linter sources and its two TOML inputs under parent/, obtained with git show. Unchanged pipeline imports came from the workspace. [The site comparison](delta.tsv) separates what changed from what survived. There were 89 hits and 33 alarms in the parent. HEAD added 78 hits and 19 alarms, removed 14 alarms and 10 hits, and reworded three retained hits. The other 13 misses and 19 alarms were already present. No git checkout was needed.

### New silences

In [extra/walrus_hot.py](extra/walrus_hot.py) the relevant body is

```python
nonlocal coin
(coin := 62)
[touch() for i in (0,)]
return coin
```

The enclosing variable starts at 24. The method writes 62 to the class cell on CPython and to the outer variable on both evaluators. The separate enclosing function touch prints that variable and changes it to 91. CPython prints 24 then 62. L1 and L2 print 62 then 91. The parent warned at 13:20. HEAD warns at 11:14 alone. Replacing the triggering class list with a generator gives 62 then 91 everywhere and no warning. The same observations apply to every hot/control pair in this table.

| Program under extra/ | Store warned at HEAD | Differing read lost | Intervening operation |
| --- | --- | --- | --- |
| walrus_hot.py | 11:14 | 13:20 | list result calls touch |
| for_hot.py | 11:17 | 13:24 | dict value calls touch |
| if_hot.py | 11:17 | 13:24 | set result calls touch |
| while_hot.py | 11:20 | 13:24 | list filter calls touch |
| default_hot.py | 11:13 | 13:32 | list call before immediate lambda default |
| iter_hot.py | 11:13 | 13:37 | list call before first iterable |
| pair_hot.py | 11:22 | 11:60 | list call inside the same tuple |
| truth_hot.py | 16:17 | 16:46 | truth test invokes `__bool__` |
| compare_hot.py | 16:17 | 16:45 | equality invokes `__eq__` |
| destructure_hot.py | 16:17 | 16:50 | later loop target invokes `__setitem__` |

At scopes.py:192–195 the analysis has already converted eager comprehensions to generator expressions. Lines 106–109 visit only the first iterable. The call invalidation at 146–147 never sees the eager body or filter. A direct call, a call in a list literal and a call in the first iterable all give **both** correct diagnostics (call_hot, literal_hot and first_hot). Lines 110–134 and 155–174 also propagate a known value through truth and comparison dispatch and seed the loop body with all name targets even when another target runs code after them. The 10 missing reads were individually present in parent.lint.

### New warnings at agreements

The middle column lists each source file and the exact warning position. Lowercase l means plain list, uppercase L captured list. In fallback, 0 puts the alias after the comprehension and 1 before it.

| Directory | Program and site | Answer on all three |
| --- | --- | --- |
| parameters | field_mutated.py 5:15, param_mutated.py 5:28, result_mutated.py 5:23, alias_mutated.py 5:23 | 46 |
| names | `__module___aliasl.py` 5:20, `__module___aliasL.py` 5:20, `__module___fieldl.py` 5:11, `__module___fieldL.py` 5:11 | `__main__` |
| names | `__doc___aliasl.py` 5:20, `__doc___fieldl.py` 5:11 | shop |
| names | `__qualname___aliasl.py` 5:20, `__qualname___aliasL.py` 5:20, `__qualname___fieldl.py` 5:11, `__qualname___fieldL.py` 5:11 | 83 |
| fallback | `__module___l0.py` 4:19, `__module___L0.py` 4:19 | `__main__` |
| fallback | `__doc___l0.py` 4:19 | goods |
| fallback | `__qualname___l0.py` 4:19, `__qualname___L0.py` 4:19 | NameError |

These are all new type-parameter findings. At scopes.py:500–511 a symbol-table change suffices. The four explicit Box.coin mutations exercise the conditional warning that A247 allowed. There are also 15 agreements without such a mutation. The class already supplies its module or docstring in nine. In the other six both evaluators follow the observed module or missing-name result for `__qualname__`. The fallback programs print membership in the class dictionary before forcing the alias. Compare price_l0 and price_L0, which really give NameError versus P. The special names need individual controls. In particular a blanket suppression of `__doc__` would lose the observed None versus shop or goods differences in the captured cases.

### Message audit

* None of the 19 **new** agreement warnings makes a false unconditional CPython NameError prediction. The four writes to Box.coin and the nine module/docstring agreements take the first, class-namespace branch. The six `__qualname__` warnings match the CPython value or exception, but their stated parameter fallback on the Bella side conflicts with both evaluator observations (83 or NameError). This is evidence from the evaluators only. No binary was run.
* In the 17 unchanged write-group alarms the read really follows a write. The phrase “A read before a write raises NameError” does not predict an exception on that path. The ten newly missed reads also occur after a write. A message on the store alone says nothing about the later divergence.
* The three **retained** cell messages at `fallback/__module___L1.py`, `fallback/__doc___L1.py` and `fallback/__qualname___L1.py`, each 3:19, need care. There is no explicit cell write. CPython reads `__main__`, None and Store respectively, never NameError. The implicit class bindings matter. The message's empty-cell explanation does not describe these observed reads. L1 and L2 give `__main__`, goods and NameError respectively. These include two positional hits with a misleading explanation. The nine unconditional nested-function NameError predictions all came true. No other warning reversed a CPython value and an exception.

## Outside this review

* In writes/ the parent already missed with_hot.py 10:28 and with_inner.py 11:32, warning at the equal reads 11:24 and 12:28. Both return 62 with outer 24 versus 62.
* In writes/ match_hot.py 8:23 and match_inner.py 9:27 are silent with the same outer split and equal 62 reads warned at 8:37 and 9:41.
* In writes/ except_hot.py 8:34 and except_inner.py 9:38 are silent, while 8:47 and 9:51 warn on equal 62s. Cleanup leaves 24 versus an absent variable.
* In writes/ delete_hot.py 7:17 and delete_inner.py 8:21 silently raise NameError with outer 24 versus successful deletion.
* Equal 62 reads already warned in writes/filtered_hot.py 7:21, filtered_inner.py 8:25, genfilter_hot.py 7:25 and genfilter_inner.py 8:29 after the filter store.
* Other inherited equal 62 warnings in writes/ are cond_hot.py 7:44, afterfor_hot.py 8:20, defdefault_hot.py 8:24, afterfilter_hot.py 8:20, same_hot.py 7:50, postif_hot.py 8:20 and iterbody_hot.py 8:35.
* functions/default_3.py 5:9 claims a last-value read after the comprehension. Its only read is the earlier default at 4:26, giving 24 throughout.
* The retained warning at `fallback/__module___L1.py` 3:19 is the 19th inherited agreement warning. The three early alias messages are assessed above.
* In fallback/ the silent generator controls `__doc___g0.py` 4:19 and `__doc___g1.py` 3:19 give None versus goods even without inlining.
* In fallback/ `__qualname___g0.py` 4:19 and `__qualname___g1.py` 3:19 silently give Store versus NameError, and `__qualname___l1.py` 3:19 gives P versus NameError.
* The kept program retains its earlier L1/L2 differences outside the class slice at rows 191–194, 202–206 and 213–216.

## Verdicts

1. **accept** — All three A247 holds are lifted as prescribed. The exact sites and wording, independent classes, preserved old pins, 16 recovered forms and 44 additional pins check out.
2. **hold** — Preserve eager comprehension identity during readback analysis. Visit effects in eager result expressions, later iterables and filters, keeping true generator bodies deferred. Invalidate a known readback across potentially reentrant truth or comparison operations and later unpacking targets that can execute user code. Require both locations in each of the ten extra/ hot programs above, retaining silence in their controls and the existing immediate-readback tests. For the new parameter branch, account for the implicit class bindings before diagnosing a lost parameter. Add exact live controls for the 15 unmutated agreements listed above and suppress those warnings while retaining the actual differences, including the captured docstring cases. Keep A247's conditional wording and its explicit mutation control. The four analogous dynamic agreements are reported in the count without requiring general mutation prediction.
3. **accept** — No D-68 findings in the library or case scans.
4. **accept** — The 400 and 242 probes use live observations. No weakened parent expectations found.
5. **accept** — The commit stays within the six permitted files.
