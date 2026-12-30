# A238 closing verification

Reviewed 8af6eb22 offline against A236, using a1c45790 as the pre-repair list on the line from 06d1ead5. Read CLAUDE.md first. No nightly lookup, builds or broad runs. S means docs/dialect-spec.md, D a line of docs/DECISIONS.md, RL a finding in docs/reviews/review-log.md, C a line of docs/conformance.md, T a line of pipeline/tests/test_conformance_tables.py. Numbers on the left below are A236's old physical lines. Numbers on the right are current docs/conformance/stops.tsv lines unless qualified. “Done” means as specified.

## 1. Disposition

Matched condition words and checked diagnostic keys with [match.py](match.py). All 484 old messages survive. The intrinsic moved from builtins to the alias unit 275.1. Six splits (8, 28, 34, 43, 320, 403), sendmsg family dispatch and two build.py sites give 493. S outside the markers is byte-identical to a1c45790.

| Item | State | Evidence |
| --- | --- | --- |
| A1 28, 34 | Done | 29–30, 36–37. Function snapshots decided per D1294–1302, prepared class namespaces open separately. |
| 371 | Done | 377 import open, 376 discovery decided. Scope assessed below. |
| 388 | Done | 394 cites D679–82 for all three operator families and limits RL-1148. |
| 408, 411 | Done | 415, 418 blanket unit failures open, controls distinguished from the compile decision at 413. |
| 427 | Done | 434 second bootstrap separate from 378 unavailable body. |
| 432 | Differently, sound | 439 unresolved private data query. Neither loading nor original names decide it. No promised API established. |
| 24, 70, 257, 374–375, 440, 447, 485 | Done | 25, 74, 261, 380–381, 447, 454, 492 distinguish omissions, optional searches and codecs, flag the computed-miss conflict with a stale pointer (S164). |
| 384, 397, 416/480 | Done | 390 native descriptor write/delete, 403 residual decimal operands, 423/487 failed presentation. |
| 421/423, 464–465, 467, 482 | Done | 428/430 after deletion, 471–472 non-generic setter, 474 refused layout, 489 fields beyond native representation. |
| 44/63, 68 | Done | 48/67 share RL-1165 with the extra frame reference, 72 follows the live comprehension guard. |
| A2 366, 392/426/439/448 | Done | 372 type-check input, 398/433/446/455 secondary dispatch. |
| 387, 415, 481 | Done | 393 first-use cached _typing, 422 public StringIO allocation with custom MRO, 488 changed AST owner key. First and last await rulings. |
| 459–460 and surviving checks | Done | 466–467 explicitly unconfirmed, README lines 51–55 limit defensive claims. |
| A3 5, 14, 48, 53–57, 66 | Done | 5, 15, 52, 57–61, 70 cite D2211 plus TODO 1164–74 item (b). |
| 43 and 27/52 | Done | 46–47 distinguish scheduled function locals from class/module, 28 and 56 cover all scopes. Same frame guard. |
| 251, 228 | Done | 255 residual exporters only, 232 cites Dec 25 before lookup. |
| 237, 239–241 | Done | 241 untracking, 243–244 debug decisions. 245 surrogate report open alongside 461. |
| 401 | Done | 407 decided with 406, retains Question 80. |
| A4 106/108, 174 | Done | 110/112 decided pending E-07 reconciliation, 178 E-02 bytecode and explicit hash decision. |
| 403 | Done | 409 run-only E-01, 410 definition-time representation open with bytearray control. |
| 318–320 | Done | 323–325 only the bootstrap pair, 326 direct dictionary read decided by RL-419. |
| 337–338, 341, 348–352, 361 | Done | 343–344 valid extension, 347/354 ordinary paths, 355/357 existing source, 356 readable file, 358 valid source, 367 supported paths. Each cites the parent for other inputs. |
| A5 10–12, 379, 23 | Done | 11–13, 385 distinguish binding and format limits, 24 qualifies the 64 MiB control. |
| 30/36, 409–410, 42 | Done | 32/39, 416/417 separate mappings, frozen globals and extension. 45 preserves required TypeError, both False results and reverse traversal. |
| 47, 62, 67, 81 | Done | 51 allocator controls, 66 unobserved kernel failure, 71 implementation-specific helper, 85 startup decided D1463–70 with later control. |
| 378/399/428/429/476, 381 | Done | 384/405/435/436/483 tracked, 387 runtime-only. |
| 396/443/444 | Done | 402/450/451 mark safe controls, possible invalid access and identity branch. |
| 407, 412–413, 450/455, 454 | Done | 414 uses the actual builtins/exceptions.rst, 419–420 avoid inferring returns, 457/462 distinguish bad input and fallback, 461 qualifies truncation. |
| 410/461/472 and 475/478/479 | Done | 417/468/479 observed including public tokenizer path, 482/485/486 cite getstate and sequence patterns. |
| A6 seven locators | Differently, sound | 66/455 match posix.cpp 982/1302, 402 datetime.cpp 2365, 465–468 tokenizer.cpp 1417/1405/1085/1139 by function and words. |
| A6 build and bounds | Done | 493 to_cpp cites RL-417 and Nov 10 point 7, 494 prelude invariant internal. README search forms and limits, C1414–1432 separation and denominators. |
| B names, judgments, dates | Done | Name files and deviations.toml unchanged since a1c45790. Classification diff confined to D-18a/c coverage and make_sys locator. |
| B1 27/43/52 | Done | C11, 1434–36 and S links. C575/599/627 partial. D-34ac/ab remain module cases. |
| B1 10/11, 8, 4/5 | Done | C448/455 no-binding notes, C212 both orders and skipped deletion, C142 unchanged bases except custom mro, source only distinguished. |
| B2 D-18c | Differently, defective | classification.toml 1036 repeats “§8:181 ignores .start under” twice, reproduced at C2016 and C2354. S182 supports a single copy. |
| B3 and C evidence | Done | Reference version, relation, unverified ids and limits at S217–241, C1998–2002, 2048–52, 2134–37. |
| B4 locations, counts, references | Done | T141–244, 297–346, 423–465, 550–590. Symbol and sweep checks, updated totals, explicit required reference mode and skip notice. |
| B4 predicate assertions | Done for named examples, incomplete across splits | T92–132 checks both orders, conditional, locals scopes, eval/exec and E-06 notes. T262–296 checks bootstrap clause membership and generated rows against data. No independent paired expectations for 325/326 or 409/410. |
| C opening and separation | Done for summaries | S221 and C15 deny permission. C1474–1524 separate groups. Placement at the actual list assessed below. |
| C unit labels, pointers and totals | Done | C90/142/212/448/455/462/465, 575/586/594–595/599/627, 634/674/721/836. globals partial, shared callbacks, both class checks, both GC paths, entry_of and datetime_result. |
| C counts, use and names | Done | C11/17, 1414–1432, 1440, 2386, 2409 distinguish primary counts, units, roles, sites, patterns, snapshots and controls. |
| C short region and access | Done | S215–247 links to the detailed comparisons, stops and witnesses. Both outputs checked below. |

The three added witness references correspond to actual checks at test_asyncio_streams.py 217 (runner CORO), test_asyncio_sockets.py 200 (executor START) and test_asyncio_pipes.py 143 (fork_exec).

## 2. Standings and promises

[Recount](match.py) from the last field, including rows with the same message, gives decided 104, later 116, excluded 113, registered 63, open 31, internal 30, specified 15, unresolved 6, tracked 5, relay 4, observed 3, build 2 and runtime-only 1. Total 493. Two of the 31 have a recorded diagnostic decision.

### New standings

C1414 links to the README. A heading or an example alone does not give the rule for placing another row. S221 names groups without defining them.

| Standing | README | Generated companion | Placement by current line |
| --- | --- | --- | --- |
| unresolved | 36–37 | C1474 heading only | 393 first-use substitution affects a public alias. 402 bad datetime layout, 450 bad replacement and 451 identity encoder leave the native result unsafe to specify. 439 private withdata query awaits a scope ruling distinct from loading. 488 writable heap owner raises E-06 scope. All six fit. |
| tracked | 38–41 | C1485 heading only, C2386 concerns missing names | 384 needs _StringifierDict, 405 the backing _contextvars binding even indirectly, 435/436 the two private _imp helpers, 483 the offsets. The pickle route reaches 482 first. All five fit. |
| relay | 52–53 | Yes, C1414 | 398 registered handler → 225, 433 gc query → 241, 446 exporter flags → 445, 455 wait4 → 65. All secondary. |
| observed | 42–43 | C1501 heading only | 417 ChainMap as builtins, 468 invalid source through public tokenize, 479 successful write to a documented read-only attribute. All three are pin outcomes beyond the documented preconditions. |
| build | 51–52 | Partial at C1414, C1509 | 372 oracle input fits literally. 493 is a build limit but build.py 286–298 catches RecursionError around emit_module as well. “Before emission” is too narrow. |
| runtime-only | 38–41 | C1495 heading only | 387 needs the shim's own private _bella table. Correct. |

The definitions overlap at 439 (undocumented, but explicitly awaiting disposition) and at 402/450/451 (no defined result, only safe controls). Keeping the pending rulings in unresolved is reasonable. State that priority in the generated legend. The controls do not establish an observed result for the bad layout.

### Fresh check of each open condition

[Search terms and extraction](search.py) cover S including the author register, D and the review log, grouped by the current lines in the adjacent hits files. I also checked the containing decisions and the predicates at issue. S9 supplies the pin default within a promised operation. A diagnostic decision can settle inventory standing without changing the promise. In the following table “open” means I found no applicable exclusion, deferral, register permission or diagnostic decision for the indicated path.

| Row | Result | Promise and closest competing rule |
| --- | --- | --- |
| 9 | Open | S51,56,64,66. First slot still live. RL-319 and RL-1147 require an earlier deletion for this case. |
| 11 | Open | S51,63. Loading a top-level name in a function binds no child on a parent. D2003 and RL-1020 address that installation, S80 the actual binding. |
| 12 | **Decided** | S51,64,80 still protect a declaration without a write. But D1943 explicitly lists “any `global __builtins__`” and the refusal status. That predicate includes this case even though the example at test_builtins_binding.py 39 has an assignment. D2003 adds bindings and deletion without withdrawing this check. |
| 13 | Open | S55,138 generated fake-globals entry. A lambda is neither the scheduled comprehension (RL-1147) nor handwritten replay or evaluation of a text reference. |
| 24 | Open | S138 repetition, S184 detectable allocation failure. RL-1147/1284 list cases and D-37 extreme host sizes do not set a deque cap. |
| 30 | Open | S66,84,180. eval in the prepared class mapping, outside a comprehension. D1295–1300 distinguishes the function snapshot. |
| 32 | Open | Same staged eval promise. ChainMap is an ordinary mapping, outside the dict subclass decisions RL-1164/1166. |
| 37 | Open | S56,66,84,180. exec writes to class locals. D1300 and RL-409 cover function or comprehension cases. |
| 39 | Open | S66,84,180. Explicit non-dict mapping for exec, distinct from overridden dict item access. |
| 45 | Open | S66,127 include both checks. No hook or earlier success. Neither the manual's TypeError nor the pin's False is a stop. |
| 51 | Open | S56,66. Bad or absent allocator argument needs no subclass of super and no indirect frame lookup (RL-1147). |
| 66 | Open | S142 urandom. D979 and RL-521 on getrandom arguments do not decide the residual failure. D-37 concerns size. Failure response unmeasured. |
| 71 | Open | S142,182 includes this sys helper. S76 excludes frame introspection, D850 and RL-1165 address rebound metadata. Bad keyword is ordinary call validation. |
| 245 | Open | S154 and manifest 55/147 include mapped gc. S79 lists three queries, D1737 two debug flags. D1819 and RL-923 require shutdown reporting without a surrogate stop. |
| 377 | **Decided** | S63,164,168. The emitter document explicitly decides the import diagnostic. See below. |
| 385 | Open for the stated method | S55 STRING for generated annotations. RL-1809 expressly open. Read “other” as residual after duplicates, lambda and scheduled comprehensions. Only the method example is established. |
| 410 | Open | S66,75,84,180 and D2067–68 promise definition-time source. The residual is bytearray (bytes.cpp 23, staged.cpp 458–462). D937 covers AST, filename and failed rows, not this source. The pin accepts it, the manual does not expressly list it. dryrun.py 136 is an implementation limit, no explicit str/bytes-only staging policy found. |
| 414 | Open | S51,58,66. Ordinary deletion on a function presented as a built-in, ops.cpp 2043–55. RL-1147 schedules explicit object.__delattr__, S80 covers writes to built-in types. Neither covers this. |
| 415 | Open | S84,162,180 and D369–378. Whole eval refusal precedes branch selection. S53 postpones PEP 798 execution. The untaken branch illustrates the distinction. D937 covers compile. |
| 416 | Open | S66,84,180. 3.15 frozen globals supplied with builtins, outside RL-1164/1166's overrides and E-06 rebinding. |
| 418 | Open | S84,162,180. Refusing exec before even the first effect differs from stopping at a reached statement. Same boundary as 415. |
| 419 | Open | S66,67,143,170. Direct globals exit callback without Python caller. S76 acknowledges this context. D1295 assumes a frame. No return inferred. |
| 420 | Open | Same for locals, dir and vars. D949 concerns reporting callback failures. D1300 concerns comprehensions. Neither authorizes the stop. |
| 422 | Open | S56,59,66,142. Metaclass omits object, StringIO allocator succeeds. D-49 requires later mutation. RL-1043 concerns a base with no MRO. |
| 434 | Open | S63,168,174. Frozen alias check independent of refused body at imports.cpp 478–486. RL-257 covers uncompiled frozen names, E-04 a second built-in object, D-34 loader operations. |
| 457 | Open | S66,142,182 and S9 for invalid hook input. D-28 concerns suggestions, D955 the unraisable hook. No permission for process refusal on this direct call. |
| 461 | Open | S142,154,182. D1819/RL-923 describe the byte cut. No exception for a split multibyte character. |
| 462 | Open | S61,170,182. D1370 lists failed stderr and parser metadata. D-06 and D-28 vary report content. Ordinary SyntaxError in the native fallback remains uncovered. |
| 482 | Open | S59,66 plus S38 and D-66 explicitly preserve type sizes. D2107 and RL-592 support getstate. The later pickle module does not defer the method. |
| 485 | Open | S51 match on the bound method. D2469/RL-1178 explain its kind. No direct user flags read needed. |
| 486 | Open | S51,56,138 match on the generic subclass. No runtime type subscription beyond staging (S60) needed. No flags decision discharges sequence matching. |

### Two targeted checks

TODO 396–397 and D624–625 define 3b as generators and compiled imports. D740 expressly points to docs/emitter.md §4a. Neither the plan, docs/design.md, D nor manifest.toml schedules namespace-package support specifically. D1129–34 by itself is about discovery, RL-262 about precedence, D-34 about loader methods. **docs/emitter.md 735, 831, 844–847** puts “A namespace package is refused when imported” under “Decided here” in Imports (step 3b). Section 5's work list supplies no delivery commitment. This is stronger than the message alone. pipeline/closed_world.py 74 and runtime/src/imports.cpp 503–504 agree. Keep the underlying discrepancy visible. S63 expressly mentions packages with an initializer, also absolute, dotted and relative imports and any in-world name. S168 includes transitive imports. A namespace entry in the registry (build.py 1008) is neither an outside-world miss nor a changed-path search under S182.

[Pin probes](probe.py) with PYTHONHASHSEED=0 and .venv/bin/python -P -s gave [these results](probe.log). The explicit search root compensates for -P. Import of a directory containing part.py alone gave NamespaceLoader, __file__ None and the child value 17. Both super proxies retained the original receiver, with deletion later or skipped. Executing the deletion first gave RuntimeError, arg[0] deleted. frontend.py 1382–87 scans the function's own scope without ordering. RL-319, RL-1147 and TODO 1169 name the opposite order only.

[AST census](count.py), [output](count.log). The 904 non-test installed files occupy 58 directories below site-packages holding .py files directly. One lacks __init__.py (mypyc/lib-rt), **zero** have a sibling import. Including tests gives 993 files in 61 such directories, the same one and zero. I resolved absolute and relative Import/ImportFrom targets, including imports through a child, checking sibling files and neighbouring subtrees. No static import of that directory anywhere. The site-packages root itself is not a package. Dynamic imports are outside the count.

Counting def and async def independently, including positional-only first arguments, direct zero-argument super calls and Del names in deletion targets, excluding nested scopes from each body's count, gives **0 of 16,861** standard-library functions in 694 files and **0 of 17,076** package functions in 904 non-test files. Respectively 410/845 use super(), 2/0 delete their first positional argument. Including package tests gives 0 of 18,120. No parse failures. Neither rarity measure changes standing.

C7 calls the specification references source lines. On this tree S153, 161, 163, 179 and 181 are blank. The closure ledger, reached-statement rule, computed import rule, staging contract and environment are at 154, 162, 164, 180 and 182 respectively. The requested literal §8:181 for D-18c therefore needs a correction as well as deduplication.

## 3. Section 11 as printed

S215–247, **33 lines with markers, 31 inside**, 3,189 bytes including both markers and last newline. The author's table starts at 249. Close enough to the proposed size. [Independent calculation](recount.py) reads TSV and TOML directly and compares each cell to S. [Output](recount.log) includes all destinations.

| Part | Units | Promised | Available | Partial | Primary open |
| --- | ---: | ---: | ---: | ---: | ---: |
| Language | 415 | 293 | — | 31 | 4 |
| Library modules | 297 | 68 | 53 | 50 | 10 |
| Built-ins | 212 | — | 145 | 45 | 17 |
| Library topics | 1 | — | 0 | 0 | 0 |
| Final PEPs retained | 233 | 138 | — | 58 | 0 |

All cells agree with the files as they stand. The 68 explicitly promised modules comprise 36 present and 32 partial. All four dashes are appropriate. Primary assignments sum to 31. The PEP map has 334 provisions of 299 numbers, 66 numbers set aside. Of the 233 retained, 138 have only supported provisions, 28 only partial and 30 mixed dispositions. The other 37 comprise 17 later, 10 excluded, 10 background.

| Kind | Entries | Different | Conditional | Internal | Same | Unverified | Mixed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Requires | 4 | 3 | 0 | 0 | 0 | 0 | 1 |
| Open | 22 | 12 | 9 | 0 | 0 | 0 | 1 |
| Silent | 28 | 16 | 10 | 1 | 0 | 0 | 1 |
| Departs | 3 | 2 | 0 | 0 | 0 | 0 | 1 |
| Mixed | 16 | 8 | 3 | 0 | 0 | 0 | 5 |

All cells agree. Counted the 71 table ids plus D-19 and D-20 in S323/325. They equal the 73 TOML keys. Grouped 245 clauses independently by kind and relation within each entry, using mixed for a non-singleton set on each axis. Clause kinds are 14/79/111/41 in legend order. Relations are 160 different, 78 conditional, 2 internal, 0 same and 5 unverified. No entry is wholly unverified.

* S217 matches README 2–3, the interpreter and all 245 version fields. The local PEP snapshot lacks git metadata, so the hash and date are the documented pin, not independently authenticated here.
* S219 states the comparison hierarchy. Read it as local to these tables so it does not displace S9's CPython default. The column definitions, overlap, dashes and primary allocation are accurate. “Final PEPs” alone invites reading 233 as the entire repository. Two mixed numbers even combine only later and excluded provisions. Put “Retained Final PEPs” and the mixed-as-partial rule here, as at C11/985.
* S221 correctly reflects S211, separates private, unresolved and pin-only questions and denies permission from diagnostic decisions. The two misplacements affect the primary count, not the rule.
* S231 correctly distinguishes documentary choice from absence of a rule. The entries heading and following sentence explain mixed and unverified. “Open” in this table concerns documentary choice, independent of the inventory. To avoid reading 22 as another stop count, label the first column “Document judgment” and the second “Register entries”.
* S241 exactly lists the five unverified comparisons. D-21f alone departs, D-34ad is private, D-65b indirect and D-68d/e have measured reference results and inferred compiled results. The zero column is compatible with all five because the parent relations are mixed.
* S243–245 has 14 links, all resolved to headings listed below. No project name or first-person plural in the prose. “A compiled program” and the definite possessive for its result fit the surrounding specification. The generator path occurs only in comments.

## 4. Companion completeness

[Independent list comparison](lists.py) and [results](lists.log). All fourteen linked sections exist. I compared identifiers as multisets, including unit, condition, source and witness on every stop. Table widths agree.

| Target and line | Rendered against source |
| --- | --- |
| Counts by chapter 13 | 28/28 groups. All numeric columns and departure sets agree. |
| Language 48 and Library 468 | 415/415 and 510/510 units. |
| Final PEPs 983 | 334/334 provision rows, including the exact 66 set aside. |
| Possible gaps 1324 | 81/81 finding ids. |
| Stop inventory 1412 | 13/13 standings, 493/493 conditions, 359 distinct primary site/template pairs. Front end 25, build 2, execution 432, relays 4, defensive 30. |
| Unregistered comprehension stops 1434 | All three functions, four inventory predicates. 28 and 56 cover all scopes, 46/47 split locals. Links to scheduled and decided lists and names STOPS. |
| Open stops 1438 and Unresolved scope 1474 | 31/31 and 6/6. |
| Departures 1998 | 41/41 registered departure clause ids. |
| Entry index 2054 and Clause comparisons 2134 | 73/73 and 245/245. |
| Missing names 2384 | 16/16 owners, 75 owed and 38 tracked, exactly the 113 baseline names. |
| Additional names 2407 | 2/2 owners, all five extras. |

Other inventory tables agree too. C1485/1495/1501/1509/1516/1525 have 5/1/3/2/4/30, C1560/1681/1799/1867/1887 have 116/113/63/15/104.

**Placement fails for a direct reader.** The only gap paragraph is at C15, before the chapter summary. C1438 jumps straight to the column header at 1440. Someone following S244 to Open stops sees no warning there. Repeat the paragraph between that heading and the table.

## 5. Generator robustness

[Live log](live.log) with .venv/bin/python and BELLA_LANGDEF=val/langdef gives exit 0 for each of tools/render_conformance.py --check, --stops-sweep and --check-references.

[Copy experiment](shift.py) and [full log](shift.log). Independent copies of all 3,166 tracked files under tree/. Prefixed one LF to each of runtime/src/datetime.cpp and runtime/src/posix.cpp. Before rendering, check and sweep both passed. Render returned 0 and comparing every tracked file to the original found just those two leading bytes. The two output SHA-256 values were unchanged.

* docs/conformance.md `65df54cc337205dcd09a4b9aa26e972b257e540251fc7d1d61061fef9532e171`
* docs/dialect-spec.md `cd96df3128dee9f4a263f6b917a8c4aa53c89373424358ce3c14540c93ec6cc1`

The four raw locations in those sources advanced one each. All 370 extracted identities, dispatch and configuration sites, 81 witness modules, maps, clause data and stops remained identical. [Before](before.json) and [after](after.json) compare byte for byte with SHA-256 `7854293c0d53c0e99042f5fab0789e1d4c45d5d1823e77e4617ded8d2c2bb8b2`. This checks the inventory test inputs independent of line coordinates.

Removed one throw in the shifted copy, restored it, then added a different one alongside it. Each sweep exited 1 with exactly its own line.

```text
gone: runtime/src/posix.cpp:p_urandom os.urandom when getrandom fails
missing: runtime/src/posix.cpp:p_urandom A238 added stop (runtime/src/posix.cpp:983)
```

Restoring the shifted source returned the sweep to exit 0.

## 6. Five named files

Ran the requested command with BELLA_LANGDEF=val/langdef. [Result log](wtest.log), exit 0.

> 65 passed, 55 subtests passed in 22.20s

```sh
BELLA_LANGDEF=val/langdef .venv/bin/python val/wtest.py pipeline/tests/test_conformance_tables.py pipeline/tests/test_register_copies.py tools/tests/test_bella_lint.py pipeline/tests/test_closure_names.py pipeline/tests/test_excluded_names.py
```

To honor the no-build constraint I limited PATH to the virtual environment's bin directory. test_excluded_names.py 94–101 returns normally without g++, so pytest counts that test as passing even though its binary comparison did not run. PYTEST_ADDOPTS=-v restored the result line otherwise suppressed by two quiet options. Temporary files were confined to val/a238/tmp, bytecode writes disabled.

## Outside this verification

The older phase labels warrant a separate pass, e.g. C83 still describes async execution as P2+ while S52 and S162 say P4.

## Disposition and changes to lift the holds

These are inventory and publication corrections. No new deviation or implementation change follows.

**Data — hold**

| Current source | Required change |
| --- | --- |
| stops.tsv 12, language-map.tsv unit 273.1 | Move the declaration without a write to decided. Cite the Nov 25 Question 46 heading at D1943 and quote “and any `global __builtins__`”. Keep the successful pin result, the direct lowering witness and the distinction from a binding under E-06. Update the unit note to distinguish this diagnostic decision from the excluded assignment. |
| stops.tsv 377, language-map.tsv 305 (190.1) | Move import to decided. Cite the Nov 12 discovery entry D1133 “A namespace package, whose portions the registry does not keep, stops by name.” In the evidence explicitly give the independent import decision in docs/emitter.md §4a, “Decided here”, 831 and 847, linked from D740. Discovery alone would be insufficient. Replace “remains open” in 190.1. Retain the distinct discovery and changed-path cases. Do not assign future delivery to 3b. |
| Both moved rows | Clear the use fields as required by render_conformance.py 182–195. Keep witnesses and pin observations in the evidence. Result 106 decided, 29 open, still 493. Language 2 open, simple statements 1, import system 0. No other standing count changes. |
| classification.toml 994 and 1036 | Point D-18a and D-18c to §8:182 Environment. Give D-18c one copy of “§8:182 ignores .start under E-04 for site customisation (.start not named separately in §4)”. The old requested 181 now lands on a blank. |
| stops.tsv 25, 74, 261, 380–381, 447, 454, 492 | Change the computed-miss references in specification and notes from §7:163 to §7:164. |
| stops.tsv 241, 243–245, 468 | Cite the ledger at §7:154 in place of §7:153. |
| stops.tsv 30, 32, 37, 39, 410, 415, 418 | Staging is §8:180. On 415 and 418 also fix the reached-statement reference to §7:162. |
| stops.tsv 67, 70–71, 85, 457, 461–462 | Environment is §8:182. On 85 Development is §7:150. On 461 cite §7:154 as well for gc. |
| stops.tsv 57–61 and the corresponding unit references | Hashing and security is §7:149. Apply the same corrected destinations to the cited units in the companion maps, including 030.1 definition at §7:162 and the compile/eval/exec staging links at library-map.tsv 313, 320, 321. |

**Rendered text — hold**

* At C1414 or the six group headings, give the README placement rules in the generated text. Keep the existing relay definition. Explain pending rulings, undocumented CPython dependencies, runtime-private dependencies, pin-only outcomes, and input or compiler limits through emission. In README 51 replace “before emission” with “before executable code is produced” so row 493 fits. Keep the unresolved priority for pending rulings.
* Immediately below C1438 repeat the gap and no-permission paragraph. Keep it at the summary too.
* In S219/229 identify retained Final PEPs and count mixed dispositions as partial. In S233 distinguish register judgments from stop standings. Keep the evidence qualifications and all fourteen destinations.
* Regenerate both views from the corrected inputs. S225 ends in 2, C27/28 in 1/0, C1416–1430 in the two affected standing cells gives 106 and 29. C1444 and C1456 move to the decided list. Update C355/455 links, C1889 count and both D-18c displays. Leave the author's text outside the markers alone.

**Tooling — hold**

* Sweep and line stability pass. Complete A236 B4 in T110–139 with independent expected pairs for stops 325/326 (vars of the two modules registered D-34ab, direct dictionary read decided RL-419) and 409/410 (run-only excluded E-01, definition-time representation open). T265's membership test and a list compared to its own data cannot detect a swapped predicate.
* Update T297–303 to 106 decided and 29 open. T274 should require 269.1 open and the bare 273.1 declaration decided. T452–459 should require the decision link for 273.1, preserving the no-binding note. Check 190.1 has both decisions and no open import. At T343 check the warning inside the open section itself. Retain the reference-backed check and both-direction sweep.

**Data — hold · Rendered text — hold · Tooling — hold**
