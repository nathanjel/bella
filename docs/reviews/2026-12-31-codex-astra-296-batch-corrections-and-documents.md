| Scope | Verdict | Basis |
| --- | --- | --- |
| 1. Constructor stop site and tables | Pass | A289 item 1, all three checks and the site test pass. |
| 1. Actual wrapper type and regression | Pass | A289 item 2, the one-line reversal fails at the replacement assertion. |
| 2. RL-2103 through RL-2106 | Hold | Narrow the SIGINT claim and fix the indirect-access cross-reference. RL-2105 and RL-2106 pass. |
| 2. RL-2070 and RL-2071 outcome cells | Hold | RL-2070 passes. Specify the exact positional construction and mutations in RL-2071. |
| 2. Review index | Pass | Both summaries and both filed copies checked. |
| 2. Specification log | Pass | v1.16 follows E-05 and the preceding entries. |
| 2. DECISIONS | Hold | Switch entry passes. Qualify signal inheritance. |
| 2. TODO | Pass | Both updates agree with the outstanding work. |
| 2. Four messages | Hold | Correct 1, 3 and 4. Message 2 passes. |

## Scope and evidence

Read CLAUDE.md first. Offline review without builds. I read the tests that compile programs. Where I give compiled results I distinguish earlier runs from my source checks. My probes use CPython 3.15.2, `PYTHONHASHSEED=0 .venv/bin/python -P -s`, with bytecode writes disabled. The programs are beside this report.

The five entries from `git log --oneline -5` include an intervening first-evaluator change at HEAD~3. I read all five with `git show`. The relevant changes are HEAD~4 (interrupt), HEAD~2 (switch), HEAD~1 (table key), HEAD (integration). HEAD~3 is A286 part 2, already accounted for by the supplied publication baseline. I took RL-2102 and the existing A286 index entry as given. Both tracked and staged diffs were empty at the end.

## 1. Corrections after A289

**Site.** The final commit changes just the site in stops.tsv and the corresponding construction pointer in library-map.tsv, preserving the condition, message, standing, witnesses and the other prelude sites. The map uses its usual relative spelling `src/types.cpp:except_hook_args_new`. Both appear in docs/conformance.md at 631 and 1594. The present stop is at stops.tsv:207 (the setter inserted one earlier row since A289), map line 4. In runtime/src/types.cpp:4256–4267 the function checks the wrapper, missing sequence and certain positional lengths, then throws the exact registered NotImplemented at 4266. Line 4281 installs it for this table key. The prelude class has no such method left.

I ran `.venv/bin/python tools/render_conformance.py` separately with `--check` and `--stops-sweep` (both 0). The first reported references skipped. Only after `--check-references` explicitly required BELLA_LANGDEF (exit 1) did I set it, to an existing local directory with doc-3.15.2 and peps. The reference check then exited 0. I also ran `.venv/bin/python -m unittest pipeline.tests.test_conformance_tables.Tables.test_inventory_sites` (one pass).

**Wrapper.** The predicate at refmodel/objects.py:1001 is exactly A289's, including the name test and short circuit, matching the actual Builtin kind check at types.cpp:564. The new test at test_type_key.py:202–233 uses the same callable behavior as A289's slot.py. It checks the selected target by identity, first the replacement, then tuple's wrapper after deletion, plus three genuine wrappers. This model delegates execution to its callback.

`wrappers.py current` and `wrappers.py copy` each passed all ten tests by direct invocation. `wrappers.py old` used a separate copy of the same two files with only the predicate line restored. The previous nine passed, then line 226 failed (exit 1) because the impostor was not selected. The driver asserts the imported model's path.

**All native wrapper decisions in objects.py.** I searched the whole file for `__class__`, `isinstance`, `BuiltinFunctionType`, `__new__`, wrappers and allocator state.

| Lines | What a program can observe |
| --- | --- |
| 992–995, 998–1001 | Registration takes a native allocator only for a real wrapper. The former predicate could wrongly retain a supplied impostor across deletion in a model fixture. Ordinary programs cannot inject that initial fixture into native registration. |
| 1073–1074 | A program can assign an impostor. The previous predicate kept the native slot and skipped the replacement. Now it clears the override, so deletion follows base lookup. A real wrapper preserves an active native allocator. |
| 1006, 1078–1091, 2820, 2846–2848 | Deletion leaves slot history alone. Both initializer-cache selection and generic invocation use the same allocator. No further test of the wrapper's reported class. |
| 991, 2821, 2833, 2849, 2860, 2865 | These test the registration input container, initializer, callback result or descriptor, never native wrapper identity. Lines 3048–3055 and 3196 concern coroutine and finalizer wrappers. |

There is no second native wrapper predicate with the error. A separate, older model limitation is observable to a host fixture. In `wrappers.py side` the store causes zero property reads, but a versioned lookup hit at 1037 via TypeCache.check:227 asks whether the weakly held value is a RefObject. The actual call returning a string logs one class read. A callback returning the impostor itself also exposes the result check at 2849. Lines 226–227 and 247 test the cache's own weak reference or integer handle separately. These checks can run a host property, even one that raises. They do not recognize a wrapper or represent a compiled program asking a Python object's reported class. I would track that separately from A289.

## 2. Publication record

### Independent checks and counts

`runpin.sh` ran `pin.py` and the collision modes of the checked-in Python fixture. See `pin.log`. `runner.py` ran the five Python modes from the Runner test separately in each signal state (see `runner.log`). No compiled leg ran here.

`count.py` counted case-sensitive, non-overlapping literal occurrences and distinct files, recursively in all *.py files under sysconfig's stdlib (omitting test, idlelib and site-packages directories), the environment's purelib (also platlib) and targets/. A second search allowing whitespace around the punctuation found no additional spellings. This measures source text, without alias inference.

| Tree | Files | `vars(sys)` hits/files | `sys.__dict__` hits/files | `_ExceptHookArgs` hits/files |
| --- | ---: | ---: | ---: | ---: |
| Standard library | 634 | 0/0 | 1/1 | 3/1 |
| Packages | 993 | 0/0 | 0/0 | 0/0 |
| Targets | 77 | 0/0 | 0/0 | 0/0 |

Both rows' numbers check out. _py_warnings.py:499 uses the dictionary as globals. threading.py:1397 imports the native type under another name, 1403 defines a fallback and 1408 calls the fallback. No hit demonstrates either dictionary probe or a mutation of the native constructor.

### RL-2103 and the SIGINT entry

**Older, fixed.** The problem predates the configuration change. At conftest.py:33–34 a main-thread import finding SIG_IGN installs default_int_handler. It checks the current disposition, so it can also catch a plugin's earlier ignore. It does nothing to a different handler, a blocked mask, SIGQUIT or SIGHUP. I checked ignored QUIT and HUP across the import. The nohup rationale is consistent. The two launch paths in test_signals.py:120–143,225–226 explicitly choose dispositions, including for the HUP tests. A286 found no additional unprotected QUIT or HUP sender.

| SIGINT before exec | Raw ignored/caught bits after exec | Fresh CPython, then self-send |
| --- | --- | --- |
| Ignored | 1/0 | SIG_IGN, continued |
| Default | 0/0 | default_int_handler, KeyboardInterrupt |
| Caught | 0/0 | default_int_handler, KeyboardInterrupt |
| Ignored then conftest imported | 0/0 | default_int_handler, KeyboardInterrupt |

I used `/bin/cat /proc/self/status` to observe exec before any Python startup, and a separate exec of the pin for each handler. SIGINT was unblocked. A noninteractive background launch also gave SIG_IGN and continued. With SIGINT ignored, cancel, suppress and second timed out at my two-second limit. In signals.txt:21–27 the wait has no event setter in those modes and Runner cannot install its cancellation handler. Preinstalled and replace install their own handlers and complete. All five exited 0 after the import.

A286 part 1 accepts. Its negative control passed and the other two tests failed without the repair **when started ignoring SIGINT**. It ran the three new tests through six launch configurations. It identified test_input.py:114,205 and simple_queue/wait.txt:23 in addition to the Runner case by reading. It explicitly did not run those build tests. I count 5 Runner tests, 5 input, 4 queue and 3 new, hence 17. The dated timeout is recorded in conftest.py. The full-run circumstances, foreground test pass and 17-test pass are integrator statements. I could verify the count and CPython behavior independently, but found no record of those complete runs in the three reports.

**Hold on wording.** The ignore survives exec unless reset. Even in this very test two programs handle the interrupt. A test can also reset it before exec, or explicitly ignore it as test_inherited_interrupt.py does. Describe the inheritance and distinguish the evidence for the 17 tests.

* RL-2103, replace `leaves it ignored in every program its tests start, so a test that sends its program an interrupt waits for something that never happens` by `passes that disposition through exec unless it is reset, so a test relying on the default handler can time out`.
* RL-2103, replace `so a program the run starts finds the signal at its default` by `so exec restores the default if the handler is still installed`.
* RL-2103, replace `two of whose three tests fail without the repair` by `two of whose three tests fail without the repair when the run inherits SIGINT ignored`.
* RL-2103, replace ``those files, `test_asyncio_runner.py` and the new test pass when started with SIGINT ignored (17 tests)`` by ``the integrator reports that those files, `test_asyncio_runner.py` and the new test passed when started with SIGINT ignored (17 tests)``.
* DECISIONS, second entry, replace `so the programs its tests start find the signal at its default` by `so exec restores the default for programs started while that handler remains installed`. The entry correctly attributes this to the integrator and cites A286 for the repair.

### RL-2104, E-05, the specification log and the first DECISIONS entry

**Behavior verified.** A288 accepted all seven checks, including 15 pairs of fresh processes, and explicitly put two shared dictionary differences outside the comparison. I got 0.005, both builtins through both dictionary expressions, and both names in `dir(sys)`. On the pin, setting 0.01 returned None and the getter then gave 0.01. HEAD~2 removes the runtime's storage, setter and registration. The arity-checked getter at call.cpp:1781–1784 returns 0.005. The missing entries at 2654 and 2661 take the absent-attribute path at 2895, while imports.cpp:2879 onwards supplies missing names to `dir`. The raw dictionary lacks the keys. A288 measured KeyError and exit 1 for the subscript and None and exit 0 for get on both compiled programs. A replacement installed by the program can still be called.

The direct call, expression, from-import, getattr and hasattr all stopped with the exact quoted line and exit 70 in A288. The exclusion at pipeline/exclusions.py:48–50 covers static uses. A288 saw both build and lint report the direct forms at 5, 7 and 10, plus 26, 31 and 41. The kept test checks build notes at its own 11, 13 and 15 and compares the two names, the five refusals, dir and getter behavior. The linter test adds the positive setter and negative getter checks.

**Kind and destination.** The missing-key behavior is older for excluded names, newly applicable to the setter, which used to be in the dictionary. A288 calls the shared behavior older and reports no exotic finding of its own. As in the treatment of reflective access in RL-1448, the integrator can reasonably classify the specific indirect read of an excluded name as exotic. The dictionary itself is ordinary. Referring the class to the author with counts satisfies the log's opening.

**Hold on the cross-reference.** RL-1602 and RL-1607 concern imports missed by static discovery through aliases, class attributes, re-exports or a computed anchor. RL-1602's library example actually stops, and RL-1607's missing program modules give False or ModuleNotFoundError. Neither documents a dictionary lookup bypassing a registered exclusion. The integrator can group indirect accesses for discussion without describing these rows as examples of bypassed stops.

* RL-2104, replace `to the author with the stops passed by an indirect route (RL-1602, RL-1607)` by `to the author with excluded names read through module dictionaries`.

**Specification and attribution pass.** I searched DECISIONS for `setswitchinterval` and read the December 29 and 30 answers, especially 2797–2802 and 2811–2814. The author chose a named refusal and default getter on the 29th, rejecting a stored setting with no effect. On the 30th the author chose E-05 and supplied the exact clause at dialect-spec.md:79. Section 4's opening supplies the stop rule. The v1.16 sentence has the date and attribution form of v1.14–15 and adds no promise. The first DECISIONS entry accurately separates the decision from observed behavior, including the two dictionary exceptions. No approval of those exceptions is implied.

### RL-2070, RL-2071 and the new table-key rows

`check.py` verifies the old rows against review-log.md:2723–2724 and that only their outcomes change. A266 points 1 and 2 were holds based on pin executions and source inspection for Bella. Points 3–5 passed. A289 ran parent and repaired builds and lifted both original holds, retaining the two corrections in point 1 of this report.

**RL-2070 passes.** The earlier ordering discrepancy predates the false KeyError, which A266 correctly identified as the step's. In types.cpp:1814–1866 the same merge serves both type and instance directory queries. It snapshots all logical own keys in the measured order, includes later keys once, then checks live presence at each turn. The update paths at 630–668 preserve a replaced key's turn and remove a deleted position. The model tests cover both directions and reinsertion. I ran the Python fixture with both collisions. At n_fields the result was `ok True False` (thread present, late absent), at exc_type it was `KeyError thread`. A289 reproduces the former false exception on the parent. The changed cell correctly describes the merge. Message 3 misidentifies the reproducer, as detailed below.

**RL-2071 holds only on scope.** The earlier allocator lookup was old, the newly successful tuple allocations were the step's. Registration saves the native target at 1819. Lines 54–77, 564–590 and 1027 use the slot history in both direct wrapper safety and class dispatch. A Python replacement makes lookup follow the visible name from then on. The kept compiled test has separate explicit, class-call, Python replacement and valid modes. The model tests check selection, leaving actual exceptions and stops to the runtime.

I ran the following on the unchanged pin type, after deletion and after assignment of `tuple.__new__`, each state in a fresh process. T denotes `_thread._ExceptHookArgs`. A289's 42 comparisons isolate calls as well.

| Call | Pin in all three states | Repaired Bella per A289 |
| --- | --- | --- |
| `tuple.__new__(T, (1, 2, 3, 4))` | TypeError, unsafe wrapper | Same |
| `T()` | TypeError, missing sequence | Same |
| `T((1, 2, 3))` | TypeError, length 3 | Same |
| `T(items())` yielding twice | Iterated, then TypeError, length 2 | Stop 70 before iteration |
| `T(sequence=(1, 2, 3))` | TypeError, length 3 | Stop 70 |
| `T((1, 2, 3, 4))` and `T(sequence=(1, 2, 3, 4), dict={})` | T containing the four items | Stop 70 |

The old build made the **positional** tuple after the two specified mutations. A289's valid keyword call instead raised TypeError on that build. Also, a genuine replacement can return a value, and deleting it does not restore the native slot. I reproduced `replacement` then `(1, 2, 3)` and a successful four-item call after deleting the impostor. The outcome should say exactly which call and mutations were compared.

* RL-2071, replace ``A valid construction stops by name, now also after `__new__` is deleted or replaced, where the program before the repair made the tuple`` by ``The call `T((1, 2, 3, 4))` stops by name on the unchanged type and now also after either mutation above, where the previous build made the tuple``.

**RL-2105 passes.** Both defects arose in the repair. The unusual trigger does not move the model defect out of the step. A289's inventory test and `tools/stop_sites.py` failed. The report does not claim a separate invocation of the renderer sweep. I verified the latter failure by feeding HEAD~1's stops.tsv to the unchanged renderer in memory (`check.py`). It exited 1 with exactly the missing C++ and gone Python sites. The row names the correct logical site in both files, with the relative spelling in the library map noted above. A289's model log gives native twice and its slot log gives replacement then the short tuple on both sides. The actual fix and regression pass as described above.

**RL-2106 passes for the two specified mutations.** A289 calls this older incomplete validation, newly reached after mutation. Even the unmodified parent stops for both malformed inputs. The *change* after either mutation is real. Previously the generator ran and made a short tuple, and the keyword call raised the catchable `TypeError tuple() takes no keyword arguments`. Now both hit 4266. The row records the loss of the catchable error. A266 explicitly allowed the existing constructor refusal. The particular route newly reaching it requires modifying the private type, so the integrator's exotic classification and referral to the author with the native-name class and use count are reasonable. The constructor's general limit exists without mutation. Neither malformed call reopens the two allocation rejections A289 verified.

### Review index, TODO and publication hygiene

**Index passes.** The two insertions follow the assumed A286/A294 context and link to the exact filenames added. The local review launch records confirm gpt-6.3-astra and high effort for each. The filed A288 differs from its original only at line 80, shortening the absolute stdlib path. A289 matches its original. `check.py` verifies both added files byte-for-byte against the supplied copies. A288's acceptance and two shared observations and A289's two lifts plus two smaller holds are accurately summarized. A286 part 2's evaluator hold is separate from the accepted part 1.

**TODO passes.** At line 879 only the pending setter and E-05 work become done, with v1.16, A288 and open RL-2104. The remaining thread decisions agree with DECISIONS:2761–2814, including the deferred register and section 9. At 890 removing the two A266 rows from five leaves exactly A265's three open rows RL-2073–2075 (wrong line, closure routes, emitted text). RL-2106 is identified separately. The adjacent list of 22 is untouched.

**Hygiene passes.** I inspected all added publication lines and all four messages including trailers, also scanning with `check.py`. No worker number, worktree name, scratch or machine path or unpublished commit hash there. The Claude session URL and co-author trailer follow the existing published convention. I excluded the reports' own words and diff metadata from this check.

### Four proposed messages

1. **Hold.** The dated timeout, handler change, untouched QUIT/HUP and test description agree with the source, subject to the signal qualifications above. The old behavior depends on what the child does with SIGINT.
   * Replace `every program such a run's tests start then ignores the interrupt its test sends it` by `a child relying on CPython’s default handler can therefore wait indefinitely for an interrupt`.
   * Replace `so a program the run starts finds the signal at its default` by `so exec restores the default if that handler is still installed`.
   * Replace `two of its three tests fail without the change` by `two of its three tests fail without the change when the run inherits SIGINT ignored`.
2. **Pass.** The decision, forms, exact diagnostic, status, static reporting, getter and paired test agree with A288 and HEAD~2. C-7-28 drops five setter calls and the intervening read, retaining the default and arity check. Its JSON updates the spec field to the existing header and removes the corresponding stdout suffix. My direct pin run reproduced line 25, `False TypeError 0.005 TypeError`. The only other differences from the recorded output were lines 2 and 20 reporting my bytecode, safe-path and user-site flags. A288 records verification 2/2 and compiled 1/1. The inventory, sys map, derived tables and both name lists reflect the single new exclusion. The companion test edits remove setter checks from ordinary sys coverage and add exclusion, count and lint checks.
3. **Hold.** A289 explicitly distinguishes `object.__dir__(f)` from `dir(T)`. In types.cpp:1882–1902 the former copies the instance dictionary and obtains the reported class. The latter starts with an empty dictionary. Both share the merger, but only the former supplies the colliding instance key. The allocator calls, unchanged valid stop, site and actual-type correction are supported. The implementation account records green model tests and four seeds before the runtime edits. Its object-test log confirms the reported pass for that repair before A289. I found no separate post-integration object-test result in the supplied reports. Git alone cannot establish edit order. A289 ran model and focused tests, including 24 passes before the additional regression, and separately found the inventory failure.
   * Replace `dir(T) merged the type's own names by the runtime's table and checked a snapshot of the omissions: a key whose __eq__ assigns and deletes a name during the merge raised KeyError where CPython succeeds.` by `In object.__dir__(f), f reported T as its __class__. The merge used a snapshot of the omissions in table order. An instance key colliding with n_fields assigned and deleted T.thread during comparison, causing KeyError where CPython succeeds.`
4. **Hold only for consistency with RL-2104.** The four IDs, two open outcomes, two earlier fixes, two filed reports, version, decisions and TODO summary agree. Replace `to the author with the stops passed by an indirect route` by `to the author with excluded names read through module dictionaries`.

Message replacements above treat line wrapping as spaces. All holds concern publication wording. The two requested integration fixes are complete.

hold — correct RL-2103, RL-2104, the RL-2071 outcome, the SIGINT decision and messages 1, 3 and 4 before publication.
