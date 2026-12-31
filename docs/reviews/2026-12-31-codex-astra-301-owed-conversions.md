# A301 · Review of 722a31ad over 790cdc87

| Check | Verdict | Evidence |
|---|---|---|
| 1 · RL-491 | hold | 37 of 39 agree, two finaliser cases |
| 2 · RL-484 fallback | hold | 308 of 322 agree, including controls |
| 3 · RL-484 loaded | author decision | loaded.py |
| 4 · RL-485 | pass | 240 of 240 |
| 5 · RL-504 and RL-505 | pass | 1,974 of 1,974 |
| 6 · Ordinary cost | pass | unchanged common branches |
| 7 · Kept sweep | hold on output format | both tests pass, six eval2 differences reproduced |
| 8 · Scans and replacement | pass | both scans and both standards, chaining matches |

The scope is the last commit only. I read CLAUDE.md, the log entries, S22's reductions and all of w187-REPORT.md. No network or CI lookup. All runs used the local 3.15.2, seed 0, core limit 0, and the requested wrappers. For each new main, use `.venv/bin/python -P -s val/a301/NAME.py`, build with `BELLA_ORACLE=off .venv/bin/python val/wbuild.py now val/a301/NAME.py` and compare with `val/a301/NAME-now` using the same arguments. Outputs here are local review evidence. Wrapper-managed compiler caches use the project's normal locations.

## 1 · RL-491

**Hold on replacement timing.** In `releases.py`, the first three of five rows match. In `arg`, the first iteration raises TypeError(Payload()). Dropping the argument assigns both types new qualnames. In `exc`, the TypeError subclass's own finaliser changes the mapping's qualname. The replacement args differ even though both runs record the same visible order of finaliser calls.

| Row | CPython | Compiled |
|---|---|---|
| arg | ChangedMapping.keys() must return an iterable, not ChangedResult | D.keys() must return an iterable, not Output |
| exc | Renamed.keys() must return an iterable, not Output | D.keys() must return an iterable, not Output |

Python/errors.c:1219–1235 clears the first error **before** formatting. imports.cpp:2979–2982 formats while the caught PyError still owns that error. This is a step issue in the new wording path, with an exotic trigger. D-08 ordinarily allows message variation. RL-491 explicitly sets out to match this message.

**The other 34 rows all agree** in `directory.py` (30 namespace cases and four arities). For CPython only, prepend `PYTHONPATH="$PWD/val/a301"` so -P can find the sibling foreign.py. Compare directory.ref and directory.out. The optional argument `frames` produced frames.ref on CPython. Bella stops at tb_frame under E-02 (observed status 70), so the common comparison walks every tb_next and records tb_lineno. No frame introspection is needed for those numbers.

* Objects/abstract.c:2433–2468 uses `%T.%U() must return an iterable, not %T`. Objects/unicodeobject.c and Objects/typeobject.c:1694–1729 use the fully qualified type name. The `%.200s` in Objects/object.c:2220–2224 belongs to a later check on a successful return from PyMapping_Keys, which already returns a list. Neither 300-character name is shortened. runtime/src/core.cpp's fully_qualified_name agrees for all stable names tested. D and Result in `__main__` have no prefix. Imported types give foreign.Mapping and foreign.Result. The nested pair retains `local.<locals>.M` and `local.<locals>.R` after changing `__name__`. Assigning `__qualname__` gives Modified.Map and Modified.Result.
* TypeError and its subclass, even raised from KeyError, and an invalid iterator return produce a fresh TypeError. Context and cause are None, suppression is false, and the traceback has row line 104 and Body line 105 only. While handling RuntimeError, that outer error becomes the context. ValueError and a direct BaseException subclass keep their cause, suppression and __iter__ line 9. Missing keys raises AttributeError, a non-callable raises TypeError and the method's own Sub survives with line 71. A second iter raising Sub, a failing hint, a failing next and a failed comparison keep their original exceptions and lines 41, 48, 55 and 31.
* The exact list sorts in place. The list subclass's iterator supplies different values, and the subclass dies before sorting. Tuple, view, generator and getitem-only output sort correctly. The sequence receives indices 0, 1, 2 before release. A self-iterator sees iter twice. A redirected second iter yields a,d after sorting. The temporary keys callable dies before the first iter in releases.py.
* For sort, both runs record result iter, result finalisation, iterator iter, hint, next 1–4, iterator finalisation, then comparisons (1,3), (2,1), (1,2), (2,3), (2,3), (2,1). Deleting the sorted list releases 3,2,1. A failure at next 4 releases partial items 2,1,3 before the handler, then the traceback releases the iterator. Both two and three arguments use `dir expected at most 1 argument, got N`, and keywords take precedence with `dir() takes no keyword arguments`.

## 2 · RL-484 fallback

**Hold.** registry.py has 290 matching standard rows. Its 15 argument-selected runs add 32 rows, 14 differing, for **308 matches out of 322**. In each reg-ARG.ref and reg-ARG.out pair, the boolean after the exception is whether stderr received a warning. A tuple key is shown as text, category name and the remaining tuple, so an empty last tuple denotes the two-part key.

The simplest missed fallback uses `registry.py once`. The same failure occurs with the module absent (`gone-once`).

```python
import sys, _warnings
sys.modules["warnings"] = None
_warnings.filters[:] = [("once", None, Warning, None, 0)]
_warnings._onceregistry["version"] = 2**100
_warnings.warn_explicit("m", UserWarning, "<reg>", 23)
```

CPython raises OverflowError with args `('Python int too large to convert to C long',)` and no cause or context. Bella returns and displays the warning. **Both store version 0 and ('m', UserWarning) mapped to True** in _onceregistry. The second call is silent on both. The guard at _warnings.py:360 excludes the overflow because should_set is true. In `mutate`, a module filter's matcher changes the explicit registry version between the two checks. Both calls show the same difference and the same two-part key, with the three-part key cleared. These are missed cases of the older RL-484 defect.

### What matches

* Versions ±2**100, 2**63 and −2**63−1 reset the given registry and raise the OverflowError above for both APIs before any global filter runs. Only version remains, 0 or 1 after the explicit version bump. Within a LookupError handler, context is that LookupError. The absent-module run also matches all four overflow calls.
* The in-range endpoints, −1, both bools, float, str, huge int subclass and index object reset without overflow. No index hook fires. Exact 0 keeps the stale entry when current. A dict subclass with hostile overrides behaves like dict. Missing version resets. An omitted registry is created by warn, while explicit omission and None leave no registry. A list fails the registry check.
* For warn, invalid category 7 wins over a bad registry for plain text. For warn_explicit the bad registry wins, or 7 fails when called if the registry is valid. Both check registry validity before normalisation, then call the category constructor or stringify a Warning instance (ignoring the supplied category). Failing init or str leaves the huge version and stale key intact. Successful str runs before overflow.
* With blocked warnings and no context, the first overflow wins under default, once, module, always, error and ignore filters. Repeating from the same site gives display then suppression for default (three-part key), once and module (both keys), repeated display for always, repeated UserWarning for error and silence for ignore (version only for these three). Mutating sys.warnoptions alone after startup leaves the default behaviour unchanged. In-place edits of _warnings.filters exercise the C's cached list.

### Why the condition is incomplete

Python/_warnings.c:599–648 and Objects/longobject.c:673–683 convert only an exact int. Overflow gives −1 with an error set. The C resets the dict and restores the current version. **should_set selects a write**, with no exemption for overflow. The next operation that checks for an error depends on where the call came from.

* On the first lookup (should_set false), get_filter at 540–595 asks for context filters. An unset context or one bound to None means global filters. In get_warnings_filters at 343–350, failure to obtain the attribute with an error set propagates it. A missing or blocked module is sufficient here. In `obj`, a non-None stand-in lacking filters has the same CPython outcome. Bella instead shows the warning and adds both keys. The C tests the lookup result, so module identity alone is insufficient.
* With an actual context list, the global lookup is skipped. In `empty` and `ctx-unmatched`, get_default_action at 430–444 encounters the failure before key storage. CPython raises, then displays on retry. Bella displays, then suppresses. When a filter matches, `always`, `default`, `ctx-once` and `module` leave version alone, add the line key, or add both keys as appropriate on both sides. CPython raises OverflowError before display, Bella displays. These four second calls agree. The `error` filter raises UserWarning on both. In `ignore`, CPython reports SystemError naming warn_explicit with OverflowError as cause and context on the first call, while Bella returns silently. This last result belongs with the pending-error question in section 3.
* On the alternate lookup (should_set true, update_registry at 882–893), filtering is over. When the alternate key has been written, the display path at 745–755 checks the failure to obtain _showwarnmsg. A blocked or absent module gave the deterministic overflow in both once runs above. Raising at reset before the write would lose an observable key.

## 3 · Loaded warnings

`loaded.py` contains w187's probe and two calls, then variants selected by argument in separate processes. Each of the four CPython runs repeated **five times** from a fresh process with identical combined output each time, status 0. The repeated calls within a process differ only in the first case. See `loaded.<argument>.1` through `.5` and `.out` (empty argument for the original). Each call starts with a fresh huge version. I also ran the literal snippet extracted from the account via stdin five times. Each exact.1 through exact.5 matches the no-argument run.

| Argument | CPython, call 1 then 2 | Compiled |
|---|---|---|
| none, ignore | SystemError naming warn then len, cause OverflowError, registry size 1 | prints None twice, silent stderr |
| default | SystemError naming __import__ twice, cause and context OverflowError, size 2 | prints ('returned', 2) twice, two UserWarning messages at loaded.py line 18 with source |
| explicit, default filter | same as default | same return pairs, two UserWarning messages at `<x>` line 9 |
| error | UserWarning ('m',), no cause or context, size 1 twice | identical |

The SystemError args are a singleton, `('<built-in function NAME> returned a result with an exception set',)`. With filters available, Python/_warnings.c can continue at 857–918 with the conversion failure pending. Objects/call.c, _Py_CheckFunctionResult checks for a successful result accompanied by an error. The second ignore call demonstrates observation after warn itself. These are facts for the author's outstanding decision. This review does not recommend carrying a C error beyond a successful return.

## 4 · RL-485

All **240** rows of levels.py agree (levels.ref and levels.out). Each supplies source. The table gives the file and line fields on both sides. Numeric entries mean levels.py and that line. S means `<sys>` line 0.

| Level and prefixes | Module | Function | Nested | Class |
|---|---|---|---|---|
| minimum, omitted or () | S | S | S | S |
| minimum + 1, −1, 0, 1, True, False, omitted | 32 | 48 | 66 | 84 |
| same, () | 34 | 50 | 68 | 86 |
| 2 or Index returning 2, omitted or () | S | 54 | 72 | 74 |
| any of those levels including minimum, unmatched nonempty prefix | S | 54 | 72 | 74 |
| matching prefix ("",) at any valid level | S | S | S | S |
| 2**31 or 2**63 − 1 at any valid prefixes | S | S | S | S |

Index logs once. A tuple containing 1 raises TypeError before display for every in-range level. At 2**63 the argument raises OverflowError even with that tuple. Python/clinic/_warnings.c.h:131–139 performs index and ssize conversion. Python/_warnings.c:1197–1210 lifts the level to at least 2 for a nonempty tuple, then setup_context validates each prefix and predecrements at 1046–1054. At the minimum the observed result exhausts the stack unless the level was lifted first.

## 5 · RL-504 and RL-505

**1,974 of 1,974 rows identical**, 329 per class in positions.py (positions.ref and positions.out). The three built-ins and three subclasses with their own str calling super cover empty, single and three-element inputs, non-BMP text and high bytes. Both stderr streams also agree after removing CPython's directory prefix. Index returning True emits the same two DeprecationWarnings at lines 19 and 18.

* Fresh uninitialised positions read as exact int zeros. Construction logs index calls, converts bool, int subclasses and valid index results to exact ints, rejects non-int results, float and None and propagates the raising index. Assignment requires an integer directly, with no index callback. Both reject 2**63 and −2**63 − 1, including preservation of the old member after failed assignment.
* The triple faults fail first at start, then end if start converted, then reason after both convert. Decode checks its buffer after reason. The formats in Objects/exceptions.c:3725,3832,3954 parse two n arguments in order. Runtime bytes.cpp:2498–2560 uses unicode_set for members and size_argument for construction.
* The tests compare the full formatted string, positions and types on the same row. The valid single position uses the character or byte escape. Longer and out-of-bounds ranges print through end minus one, including 9223372036854775807 at minimum end. This matches the three str functions in Objects/exceptions.c and position_field and before in bytes.cpp. No change needed.

## 6 · Ordinary cost

* imports.cpp, b_dir keeps the same exact-dict branch, list construction and sort. No extra iteration there. A non-dict's exact list now goes through is_exact_list and the temporary keys callable ends with the invocation. Other outputs need the first iter and the release before listing.
* _warnings.py, _already_warned puts the new range check inside reset. With a current version there is no extra operation. Missing versions get one identity test. Stale values get a type test and exact ints up to two range comparisons. Only overflow can reach the new context and module checks.
* _setup_context still compares a positive level to zero and tests the frame and filename before the same walk. Only the nonpositive branch changes, replacing decrement and loop test with comparison to the minimum.

## 7 · Kept test

Both tests passed via wtest.py (kept.log). The 598 reference lines in kept.ref have no addresses or directory paths. The capture reduces filenames to basenames. **The sweep is not wholly structured under the requested criterion.** RL-484 prints classes and registry facts. RL-491 checks replacement and arity words directly and prints the program's own payloads. RL-504's successful str calls test the very text at issue. But printing exc.args also freezes built-in prose in conversion and ordering rows.

| owed_conversions.txt | Runtime-generated message rows | Example |
|---|---|---|
| 94, RL-485 | 23 TypeError and 9 OverflowError | output 81, invalid prefix tuple argument |
| 191, RL-504 | 21 OverflowError | output 157, oversized assigned end |
| 211, RL-505 | 164 TypeError and 68 OverflowError | output 244, reason type |

These 285 rows include some order probes where the wording identifies which argument failed. The repeated numeric overflow texts alone demonstrate the issue. User-supplied LookupError arguments are separate. D-08 allows variation in generated wording. A comparison of args still tests that wording.

**Parent.** val/wbuild.py takes a tag and programs. There is no runtime override for the two files. I did not edit or rebuild the parent. The full-output assertion would fail from w187's 13 pairs, eight registry lines (13–14, 21–22, 57–58, 61–62), level line 85 and directory lines 137, 138, 142, 144. The parent diff accounts for those exact paths.

**Second evaluator.** I copied the kept text to prog.py, ran CPython and pipeline/l2/run.py and compared all 598 lines. No stderr. All six held positions are genuine. The test compares the positions only, so another wrong value on one of them would also pass.

| Output lines | CPython → eval2 | Existing log coverage |
|---|---|---|
| 133, 134 | `<sys>` line 0 → eval2.py line 1520, both level 3 calls | RL-1533 explicitly covers walking beyond the program under eval2. RL-1621 covers eval1 only. |
| 137, 138 | D.keys() replacement → generic int and NoneType iteration errors | Same symptom as RL-491, whose entry records the compiled issue. No separate eval2 entry found. |
| 142 | D.keys() replacement naming Broken → original TypeError('iter') | Same first-iter family, no explicit evaluator entry found. |
| 144 | TypeError('second') → [] | No matching entry found. |

eval2.py:371 uses sorted(ns.keys()), accounting for the last four. Line 1520 calls the program body. RL-1945 covers the first evaluator's refusal in a function.

## 8 · Scans and C++ replacement

Ran `.venv/bin/python val/wtest.py pipeline/tests -k prelude` and the same with `-k rethrow`, adding `-n 0 -o addopts=` and separate --basetemp directories here to keep the tests serial. 19 passed with 3,658 deselected and 1 passed with 3,676 deselected. Ran `g++ -std=c++26 -fsyntax-only -Iruntime/include runtime/src/imports.cpp` and the C++23 equivalent, both exit 0 with no diagnostics. pipeline/build.py:497 uses this include directory for ordinary runtime units.

Yes, the catch follows the project's form. Compare json.cpp:635–646 and abc.cpp:169–179, both implementing PyMapping_Items. They catch PyError around iter, rethrow(e) for other exceptions and raise_new for TypeError including subclasses. JSON also releases the output before listing. abc.cpp retains it longer. The rethrow scan checks propagation of the caught error. A new exception goes through core.cpp's raise_new, raise_here and chain_exception, which takes the top **handled** exception. A pending iteration error is no such handler. The active and inactive cases in directory.py confirm this. Section 1 shows the lifetime issue the form can still leave.

## Outside this check

None observed beyond the requested points.

## Changes that lift the hold

1. **RL-491** · In b_dir keep the non-TypeError rethrow inside the catch. On TypeError let the catch end, with `it` still unset. Test `it.get().is_unset()` immediately afterwards and only then read both type names and raise the replacement, while names and locals are still held. Keep listing outside the catch. Add the two releases.py renaming rows.
2. **RL-484** · In the fallback, record overflow locally to this warning while restoring the version. For should_set true, write the alternate key before surfacing OverflowError, with no display. For the initial check, surface it before global filtering when the filters attribute is unavailable, including the stand-in case. For context filters with no match, surface it at a missing default action before the key write. For a matching display action, perform its normal registry writes and surface it before fallback output. Preserve the error action's UserWarning. Cover once, gone-once, mutate, obj, empty, ctx-unmatched and the matching display actions with both the first and repeated call. Handle the loaded and ignore pending-error observations as the separate author decision in section 3. No error state needs to survive a return for the deterministic repairs.
3. **Kept sweep** · At lines 94, 191 and 211 keep exception type, hook log, field state and user payloads. Remove incidental runtime-generated args. For ordering rows where two failures have the same class use distinct raising hooks or make the exact diagnostic a separately identified message check. Keep the explicit RL-491 wording tests and RL-504 formatting checks. Add the missed fallback and release regressions with CPython comparison, retaining independent visibility of the six eval2 differences.

hold
