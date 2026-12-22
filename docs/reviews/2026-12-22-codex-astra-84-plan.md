# Plan H review A84

CPython 3.15.2 only, no build. Scope is the identity and membership draft in `val/plan-h.diff`.

## 1. Identity at depth

`.venv/bin/python -P val/h_depth.py` printed the following with empty stderr.

```
16 plain (14, True, True, True) eq (15, True, True, True) del (True, True, True)
32 plain (30, True, True, True) eq (31, True, True, True) del (True, True, True)
60 plain (58, True, True, True) eq (59, True, True, True) del (True, True, True)
```

The plain recursion records the deepest zero-based index, both identity answers immediately after catching the failed recursive call, and whether a further empty function call failed there. The recursive equality records entries, the conjunction of the two identity answers after a failed comparison, the same failed-call control and the returned answer. Dropping the last reference one level short of the plain boundary records entry to the finalizer, both answers together and that same control. All three execute the identities at a depth where another Python call raises.

This tests Python recursion depth. The stronger evidence for the native check is the local CPython 3.15.2 source, `Python/bytecodes.c:3320–3328`. Disassembly gives `IS_OP 0` and `IS_OP 1`. Its implementation takes `Py_Is` on borrowed operands XOR the argument, selects the bool singleton and then pops right and left. No recursion check occurs in computing the answer. Deaths at the pops can still execute code.

`runtime/src/ops.cpp:822–828` checks the native frame address against a soft limit (`runtime.hpp:1245`) before switching. If that check trips, the old call can raise where the inline identity answers. Low Python limits alone do not reproduce it. This is the D-17 boundary, and the same observation applies to an exact-string branch bypassing that call. Qualify the unconditional “prints the same” in `is_in_on` accordingly. Otherwise the words, polarity and immortal answer agree, and `truth_here` short-circuits on either singleton. No new rule or unregistered difference found.

## 2. Three forms and control flow

I ran `val/h_forms.py` with `-P`, printed L2 through `pipeline.l2.pretty.module` after lifetimes and views, and inspected `to_cpp` with all eight combinations of IS_IN, TRUTHS and TYPED. CPython reached `if`, `elif`, `while`, `none`, `guard`, `caught`, `else`, `finally`, `with` and `temps`. The tail includes `True [False, False, True, True, False] 6`, then `start`, `between 3`, `z`, `end 4`.

Each pair of texts had 55 identity sites. I paired them in order and checked both operand strings, polarity, result destination for values and machine truths, the exact intervening operand clears, and the declaration and consuming branch for each new taken flag. All 220 pairs matched. Counts below are per typed setting. The two typed settings gave identical counts.

| TRUTHS | IS_IN off, compare | on, truth | on, taken | on, boxed value | on, remaining identity compare | on, in_here |
|---|---:|---:|---:|---:|---:|---:|
| on | 55 | 32 | 2 | 21 | 0 | 5 |
| off | 55 | 0 | 24 | 31 | 0 | 2 |

* Module and class conditions, if/elif, while, conditional expression, assert, comprehension filter, singleton pattern and guard, try body, handler type expression, handler, else, finally and with all have the direct condition form. For example `case None` becomes `ast.Is` in frontend.py:1769 and emits `truth3 = rt::is_here(t1.get(), rt::None());` before clearing t1. The finally test is present on normal and exceptional exits. Each runs once on its path. Lambda, comprehension element, class attribute, nested cell reads and returned values use a singleton when a value escapes. The cell test of `check(a) is True` clears the call result after the answer.
* `condition` wraps operands in truths. L2 `test` uses that result, while `decided` and value expressions can retain an operand. For the value `a is b is c`, L2 copies t110 on the false arm and releases it in each arm. The recognizer correctly declines to erase it. For the branch chain t125 has an immediate truth and release. C++ keeps the middle t2 for the second identity on success and clears it on failure. The mixed ordering/identity and membership/identity chains do likewise. The compound and/or/not test sets truth5 and truth7 on both incoming arms before copying them onward. A truth followed by another truth, copy or negation instead of the consuming If can require a boxed value with TRUTHS off. Qualify “only decides a branch” as the specific adjacent L2 window, including for membership.
* In `stream`, taken1 and taken3 are assigned after the appropriate resume and before the test. A resume inside an arm continues past the test. The negative membership assigns taken2 via the helper on success or `rt::test(t19)` on fallback. Both arms clear t17 then t14. No active path uses a skipped assignment.
* With typing on, `regions` emits boxed_11/after_10 and boxed_34/after_33. Between them with TRUTHS off, taken3 holds the identity before t2 is cleared and taken4 receives the membership answer on either path. No jump enters a window. With typing off there are no such jumps. `counted` also tests inside the boxed loop. L3 lower.py:193 accepts only the six orderings for typed comparison, so an identity itself has no separate typed implementation to fix.
* The general safeguard is that the window requires the truth of that exact temporary and its immediate release, and for a boxed truth an If consuming that truth. L2 wf with lifetimes removes released and consumed temporaries from the live set. Views have no owning clear. The region guard excludes internal labels and region ends, and machine truths exclude spans across barriers. New bool declarations lack initializers. I found no missing, duplicated or early release, stale read, unassigned flag, illegal jump or residual identity call. No emitter change indicated.

## 3. String membership

`.venv/bin/python -P val/h_members.py` printed the table with escaped operand text, runtime types, two answer bits (in, not in), and method events. The following groups reproduce its results. All three probes so far passed `.venv/bin/python -P -m mypy --strict`.

| Rows | CPython | Events | Optimized helper answers |
|---|---|---|---|
| empty, empty-wide, nul, high, low, both (pair present), slice, join, translate, decode, escape, intern, built, widen | 10 | none | yes |
| long, past-nul, pair, astral, high-astral, pair-longer, bad-byte, widen-miss | 01 | none | yes |
| all six subclasses solely as needles, including Fail and Answer | 10 | none | no |
| Plain, Slotted, Watch and initial Late containers with plain or Watch needle | 10 | none | no |
| Answer container with either needle | 01 | answer twice | no |
| Fail container with either needle | LookupError | fail once | no |
| existing Late instance before and after installing contains, then as needle | 01, 10, 10 | late twice only after installation as container | no |
| Slotted changed to Answer | 01 | answer twice | subclass, CPython-only assignment |
| exact str to Answer, Answer to exact str | TypeError | assignment failed | never tested |

No equality or hash hook ran. Only the first 22 rows have two exact strings. None of those called user code during either comparison or raised. The probe's `ask` emits `if (!rt::in_here<false>(a.get(), b.get(), truth14))` and the true specialization with the same argument order, each enclosing the corresponding general comparison, truth and clear. Without `__OPTIMIZE__` the helper always declines, even for these rows. State that qualification in the plan. With a taken flag the emitter also has a positive helper test and an else arm even when there are no owning releases.

The definition of `str_contains` is actually in **runtime/src/ops.cpp:630**, next to `contains`. The latter immediately uses it for exact str containers. The guard in runtime.hpp:611,1741 checks Kind::Str and absence of HAS_ATTRIBUTES on both objects. This flag marks subclass storage, independent of actual attributes. types.cpp:1423–1429 and object.hpp:2344–2352 show that even empty slots get a StrInstance with that flag. Changing the class dictionary does not change it. Bella stops general subclass reassignment by name in `set_class_of`. No way found for a custom container method to pass the guard.

The guarded calls cannot reach the non-string TypeError or the `name_arg` failure. Both inspect existing strings. The length-aware `std::string::find` searches cached generalized UTF-8 without a conversion, allocation or Python callback. A nonempty encoded needle cannot start at a continuation byte. Each code point has a unique encoding, including separate three-byte encodings for the two surrogate halves versus four bytes for the astral character (object.hpp:580). NUL is data. Empty needles match at offset zero.

Scope “raises nothing” to Bella's guarded search. CPython 3.15.2 `Objects/unicodeobject.c:11298–11353,2462ff` can allocate a temporary buffer to widen a narrower needle, for example in the widen rows, and report allocation failure. Bella already uses the same cached text search in the protocol. This resource caveat does not distinguish the two Bella paths. Correct the file reference and wording, retain the guard, add a late-override and empty-slots regression.

## 4. C-6-44

`.venv/bin/python -P conformance/cases/C-6-44_*.py` completed with 123 lines, 3,790 bytes, matching the recorded JSON stdout byte for byte. Seeds 0, 1 and 77 matched too. I found no unstable printed identity or other machine-dependent row. The aliases are deliberately shared, the fresh objects coexist, and the 0 and 1 in kinds are tested against singletons. The set contributes booleans only. Death events use short acyclic lifetimes before shutdown. `two temporaries | +a +b -b -a else` and `in a chain True | +a +b -a -b` distinguish immediate release from keeping the middle operand.

**Labels and reach**

* `two objects ... | body` and `class body True False none | -` show that Body's definition event leaked into the first test's log. Flush it immediately after class definition. `marker.eq` on “chain mixed” belongs to its explicit equality. The “yes” Loud instance in “an object's answer” is false just like “no” (`False True True False`). Give the two objects distinct truth values if those names are meant as answers.
* CPython disassembly at 361–363 shows tuple constants for both “list” and “tuple”, and a frozenset constant for “set”. Bella emits actual list construction for “list”. Bind mutable containers first for comparable protocol controls. At 278, `needle < hay in [hay]` never reaches its membership leg for the four supplied pairs. Add e.g. `("a", "ba")`. At 384 the only non-None item is marker, which is also items[0]. Add a second live marker so the elif has a false case.
* “typed beside” is genuine. It prints `[1000, 5, 1001, 6, 1048, 53]` and the C++ has regions for lines 178 and 185 with the first check after after_3. “counted” uses range_here. All 20 table lines end in True, and both generator conditions reach in_here with taken flags. The matrix really does cover the two surrogate halves, the pair and U+10000.
* “a container that answers” (`False True True | contains 'b' contains 'never there' contains 'b'`), Quiet, “both die”, membership “order”, “module” and all other_containers are value comparisons. They correctly exercise the general path but cannot catch a broken window. The actual subclass branches use Dying, which inherits the search. Even a helper wrongly accepting Shout could pass. The non-str needle only branches for the negative operator. In the default text the only inverted no-clear membership guard I found is that negative TypeError path. Add a successful exact-string pair of local views too.

**Suggested additions.** `val/h_controls.py` passes strict checking and supplies both view guards, exact calls in left-to-right order, and two owning operands on each fallback. CPython printed hit then miss on separate runs of check, each followed by `b ab exact contains bool -reply -hay -needle override box bool -reply -box -needle fallback` as list entries. The emitted positive guards clear t2 then t1 on both arms. Moving the overridden or object-valued answer into an actual condition makes call count, truth and finalization order observable. Also add the NUL, constructed strings and late replacement from question 3, and a small selection of question 2's missing assert, singleton pattern/guard, handler, finally, with, module condition, mixed branch chain and membership beside typed loops. These are coverage changes.

## 5. Tests

**Fix the reference program before building.** In `pipeline/tests/test_is_in_here.py:59,323–326`, the filtered list in `value` contains the live Loud marker. Its default repr includes an address. I ran the file's RUN string under CPython twice in separate processes. Both runs printed 63 lines, with eight address occurrences. Lines 2, 4, 5, 6, 8, 11 and 14 differed. Removing address digits alone made the outputs equal. The error is using D-02 output in a byte-for-byte assertion at 366. This can fail even with a correct compiler. The final `gone marker` is also left to shutdown. In memory I substituted `[type(item).__name__ for item in (x, y) if item is not None]` and appended `del marker` at the end of RUN. Two fresh runs then agreed on all 63 lines, ending in `gone marker`, and the SAMPLE shape test still passed. This preserves the filter and the expected identity count. I left the draft unchanged.

**Mutation results.** `.venv/bin/python -P val/h_mutations.py` runs only the two emission tests, caching the actual text and changing one SAMPLE configuration in memory. The original passed both. The columns below correspond to `test_the_text_with_the_step_is_the_text_without_it_rewritten` and `test_which_tests_are_answered_in_place`, respectively.

| Change to the emitted sample | Rewrite | Shape |
|---|---|---|
| Reverse needle and hay in the first helper | accepted | accepted |
| Change its false template argument to true | accepted | rejected |
| Give the helper truth5 instead of truth4 | accepted | accepted |
| Drop the first of two fast-arm clears | accepted | accepted |
| Drop the corresponding fallback clear | rejected | accepted |
| Test taken1 in place of taken2 in stream | accepted | accepted |
| Remove negation from x is not y | rejected | accepted |
| Exchange false and true between the first two membership guards | accepted | accepted |

1. **Rewrite test, lines 157–211.** `_memberships_unwrapped` discards polarity and operands at 173. It checks each fast clear's syntax but accepts an empty list and never compares its sequence with the fallback. The truth destination is discarded for machine bools. The fallback itself is well checked. `_unnumbered` also erases which taken flag a branch reads. Derive each expected helper call from the fallback operator, ordered arguments and actual truth target. Require exactly the fallback operand clears, excluding the comparison result clear, or zero when inverted. Check declaration, assignment and read together before normalizing identifiers. An aggregate lower bound on windows also allows individual eligible sites to disappear.
2. **Shape test, lines 221–237.** Counts permit offsetting polarity errors or a missing statement such as the fallback clear above. The single positive release regex proves only one identity site. Pin the selected calls and complete arms, including the fallback truth, result clear and consuming test. The filter lives in a separate code unit and the returned chain keeps its deciding value, so the comment at 227 promises more than the value count checks.
3. **Switch test, lines 240–257.** Removing `*_ways()` from `_link_key` alone would pass this test. It checks registration, settings, marker and pointer, never that consumer. Even distinct executables can follow solely from distinct object names. With fixed dummy object and library paths I evaluated the key functions directly. Switching off changed ways from `[]` to `[b'no is and in here']`, and changed the pointer, link key and prelude key. The current module lowering, prelude and link code all include ways (build.py:334,540,1250). Object keys depend on emitted bytes. Keep the fixed-input link comparison as a regression and test warm module reuse in both orders. The separate runtime-members tests already iterate over the switches for prelude keys. I did not invoke the build CLI.
4. **Build comparison, lines 342–366.** With the unstable reference fixed, a helper that accepts every str subclass as a container and ignores its override could still pass. RUN's Shout rows and its bad needles at 332–335 are arguments to print. The emitted code uses plain compare there. The generator table tests exact strings only. Make Shout a branch with a logged call, add a raising override and put a non-string needle in a condition. A helper returning false unconditionally would also preserve output and leave the expected calls in the text. An optimized helper test should check the handled flag and answer separately. The test only varies IS_IN, so an error specific to TRUTHS off can escape too. These are inspection results, not compiled runs.

## Verdict

The transformation is sound for the reviewed L2 and runtime paths. I found no unregistered semantic difference, bad release, stale read, missed identity or switch propagation defect. No new deviation or implementation change is indicated. Correct the plan's description of native stack limits, the optimized-only string guard and the location of the search.

Before building, make RUN deterministic and strengthen the membership checks. Verify operands, polarity, destination, both arms' releases and flag usage, and exercise an overriding subclass in a real branch. The current reference can reject correct output and the current text tests accept demonstrated wrong output. C-6-44 itself is stable. Its coverage gaps and label fixes are listed above. All five review programs are under `val/`. No build or compiled execution was performed.
