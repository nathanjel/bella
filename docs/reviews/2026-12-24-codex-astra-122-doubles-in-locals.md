# A122 · keep-w56 · 0d73eb301067

I reviewed the tagged tree exported under `val/a122/src`. The two later runtime edits are absent. I copied the worktree's content-keyed build cache into that tree, used the supplied wrappers there with the original shared slot module, and set TMPDIR under a122. The first pair of builds started early. Reference interpreter is .venv CPython 3.15.2. The repository's nightly query could not reach GitHub. All line numbers below refer to the tag.

## 1. Selection and event order, by reading

* l4/control.py 502–505,525 and 448–466 require a function, no inlined flag, an ancestor loop body, checked step locations and a contiguous block. This excludes suspending kinds, the loop's own else outside it, and inlined comprehension code. l2/views.py 48–54 and l3/doubles.py 75–159 require local refs and subtract cells, free and hidden names. Mapping lookups, captured locals and a comprehension's hidden slots cannot be cached. A surrounding function can still optimise its other locals. A helper call, locals(), exec, getitem, attribute access, branch, del, unrelated release or any other unrecognised row stops the scan. Control can enter another arm after it. An enclosing loop can include a try part or inner loop else.
* Starting at a local load, the scan tries at most 128 **L2 rows**, retaining a completed prefix at arithmetic publication, comparison with inputs released, or the special abs call. A float hint drives cost only. Ordinary inputs to + - * /, half-power, negation and six comparisons must be live snapshots or fitting exact literals. No unary plus, generic power, floor division or remainder. An augmented target is loaded in source order. The single-live-value test at a store prevents carrying a pending left operand through a walrus store. Lines and private drops may intervene. Each store empties the temporary set. A cached local double may remain for subsequent reads, backed immediately by the real slot.
* cpp.py 1120–1208 guards all first reads before effects, including reads later in the stretch. A missing, deleted or wrong-type input therefore runs the whole prefix ordinarily, with earlier stores, the actual failing load and its own line. First kills accept **float words** or Unset, more restrictive than any immediate word. An object with a finaliser goes through ordinary assignment, which installs the replacement before dropping the old owner. A hit releases only a word/Unset and publishes the new word at once. No user operation intervenes. A later locals snapshot, closure reading its cell, staged exec, comprehension or unwinding handler gets the published state.
* Each Line uses the ordinary statement emitter (cpp.py 1792). Misses restore counted private temps, keeping views backed by unchanged slots, then jump to that operation's ordinary label. No earlier line or store repeats. Division tests zero first, power requires positive base and pow_plain success. A comparison yields a bool or the normal truth destination. The callable for global abs is already loaded, tested by call.cpp 1865–1870 for the native unmodified function, and consumed before installing the result even if the physical slot is reused. Rebound Python code runs ordinarily with the caller line already set. No signal poll in the replaced arithmetic or native abs path was apparent. Resume, backedge, continue and backward break looks remain outside (cpp.py 13–22,1114). Signal delivery not run. sys._getframe().f_lineno not run, since call.cpp 1536–1538 explicitly stops for frame introspection (E-02). Traceback lines tested separately below.
* object.hpp 108–120 accepts +0 and magnitudes [2^-255, 2^257) except **positive** 2^-255. Negative 2^-255 fits. -0, subnormals, infinities and all NaNs miss. Both literal classifiers preserve the asymmetry. D-57 permits choosing a different NaN sign/payload only with two NaN operands.

## 2. Certificate

Pilot C-6-47, 163 single-field edits on six real arms. Removing an input or first kill gave “entry guards”, turning publication into a drop or clearing fit gave “wrong operation, publication or result guard”, and moving the miss gave “double continuation”. The standalone region printer fails on a missing cache name or miss label and asserts fit. This is separate from changing valid emitted text. Example in edges, first product row, replacing an L2 right operand by the left passed control but failed validation.operations with “expected ARITH with L2 operands”. Changing a Line row's number passed control and failed operations with “line at …”. These are the expected layers.

By reading, validation/doubles.py 25–127 derives reads, kills, operands' admissibility, kinds, guards, publications, restores and owner sets. It imports only Certificate from L3, no selector logic. It treats code metadata, layout (loop paths, reachability, frame, stack, views, truths, live sets) and L2 itself as inputs. Control 284–321,387–405 checks shape, coverage, enabled setting, fusion and splice. Ordinary rows are supplied, including operand mapping and line numbers. Operations validation 273–314 checks those independently before control in a checking build (cpp.py 550–569). Enabled loops also call control without that setting. The certificate stores no separate float type, operand pair, line number or comparison token. Control does not retrace oracle hints, profitability, the scan bound or the spelling of the global before an abs call. For the latter it checks an outside owned callable, exact move shape and runtime identity guard. These selection restrictions do not supply correctness premises.

Full run, mutate.py and edits.jsonl. The 57 prelude jobs, six examples, four requested cases and test_double_locals.program_text() yielded 43 distinct selected sites. Five in math.fsum, none in examples, 3/2/1/6 in C-2-05/6-38/6-39/6-47 and 26 in the differential. I counted a duplicated finally once. All 629 edits to the actual control records were reported. Of the 213 edits to inputs, operations caught every changed operand and line even where control accepted it. The 38 remaining changes altered the oracle type only and printed identical code. No unreported change in emitted text survived both checks. The final table counts the full run only.

## 3. Combined program

generate.py writes one rows.py. CPython 3.15.2, seed 0, -P -s, 8,132 lines in reference. I checked the actual C++ before the queued builds. The first version with mypy errors ignored provided too few type hints. I added a harmless seed += 1.0 at the front of arithmetic prefixes, regenerated the reference and reran the checked preview. The final preview has 386 fit checks and three native abs checks against zero off, 35 entries each in turn and spin, three in failures and ten in wide. The seed is separate from the operands. The comparisons and exceptional inputs therefore exercise selected sites even with few oracle facts. In particular rows.py 546,551,564 give /=, a late / with another product pending, and an unbound/deleted y. Lines 580,586 exercise finalisation and a walrus, 904 and 909 global and local abs. The callback prints its caller's line via traceback.extract_stack. The handlers print type, message, traceback line and all data locals, with the exception itself printed separately.

### Common stop at implicit exec, outside this change

The triggering line is rows.py 585, `exec("print('exec', x, cell, old)")` in observe. CPython prints `exec 4.0 2.0 4.0` and continues. Both binaries emitted the same first 8,039 lines as CPython and exited 70 at that line with `bella: not implemented: exec() in a function or class body, with the frame's locals (PEP 667; locals(): step 3b)`. Both generated files matched their checked previews. runtime/src/staged.cpp 106 explicitly stops when the implicit namespace is missing. This is unchanged from the parent. A function's implicit execution namespace should contain the local bindings as of that call. I repeated the combined file with only that call changed to supply globals(), locals() explicitly in full/rows.py. CPython output is byte-identical.

## 4. Replay

`BELLA_DOUBLE_LOCALS=off make emitted-text ARCHIVE=val/w56/all.zip ACTION=replay PY=.venv/bin/python` with BELLA_JOBS=3 completed in 218.72 s. All 824 members matched byte for byte, including the added case. I ran replay from the original root because the archived imported modules embed absolute filenames. The emitting Python code, inputs and preludes are unchanged between the tag and the worktree. The later C++ runtime sources are not compiled in replay. The on run uses the same replay driver with checking enabled and comparison extended to retain complete unified diffs (replay.py).

On, 824 members and exactly five differences, 259.43 s. Read every hunk in the five *.cpp.diff files.

| Unit | Python lines and events |
|---|---|
| prelude/math.cpp | fsum 857 checks t5 and t6 independently after their loads. fabs restores t6/t7 on miss and clears each callable before reusing its slot on success. 859–862 and 891–894 publish hi, yr, lo one at a time then compare lo. 867 compares x. Subscripts and swaps stay outside. u2 becomes u4. |
| case/C-2-05_a_comparison_decides_a_branch.cpp | 265,267,271 compare against 0, -1.5, 0.5, including the reversed operands. Write truth5 only, then join before branching. |
| case/C-6-38_floats_in_every_place.cpp | 53 publishes -kept to y. 54 checks already loaded t8 for abs, restores t9 on failure and consumes t8 before reuse. Neighbouring calls remain outside. |
| case/C-6-39_floats_seen_by_locals.cpp | 39 publishes total += step before any observer. |
| case/C-6-47_doubles_in_locals.cpp | 14–16 square/product/delta, 37–38 x and y (restore t5 on addition miss), 41 comparison, 45 negation, 53–55 both stores before checked division, 62–63 x then y. Cell store and print follow their regions. The handler variables are renumbered only. |

Besides computation there are the expected line writes, fit and exit tests, owner reconstruction on failure, slot updates, and native callable release. I found no intervening user operation, reordering or hidden poll. Off build of full/rows.py also matched the full 8,132-line reference.

### Completed combined run

full/rows.py printed **8,132 identical lines, 495,859 bytes** on CPython 3.15.2 and both tagged builds, empty compiled stderr, no exclusions from the byte comparison. The on C++ has 386 fit checks. NaNs were paired with 2.0 in both orders, checking each payload without invoking D-57's two-NaN choice. In the first failing turn a=4.0, b=27.0, x=9.0, i=0, y retained its sign and flag selected line 546 or 551. Both raised ZeroDivisionError, “division by zero”. The latter miss restores t10 and t13. The absent case saw UnboundLocalError on 564 after updating z and x. The first displaced Old finalised between “before 0” and “after”. The replacement callback saw 904 or 909. The 100 generated v slots and 145 additional updates split across ten regions. All values, hooks, comparison outcomes, control exits, observations and exception rows agreed.

## 5. Callgrind

The initial kernels.py used direct range(12000). Same stdout as CPython on all six runs. Recurrence took 4,284,434 → 1,704,434 Ir. The two add/subtract probes with integer and float y took 6,732,393 → 6,732,394 and 5,052,389 → 5,052,394. Their existing typed range bodies bypass the boxed loop (kernels-on.cpp 372–405,527–560). These tiny deltas do not measure an entry miss. I repeated with a range object supplied through a global in boxed/kernels.py.

### Six targets

Fresh whole-process Callgrind Ir, as in the worker's measure.py for targets. profiles.py held a shared slot and used the existing exact binaries, verifying both build pointers against the paths in the worker's pre-tag profile logs. I did not rebuild the six targets. All 12 invocations matched the pinned recordings on argv from targets.toml, seed 0, stdout, stderr and status. My counts follow.

| Target | Off | On | On − off | Change |
|---|---:|---:|---:|---:|
| cli_easy_slugs | 115,130,430 | 115,084,497 | −45,933 | −0.0399% |
| cli_tricky_check | 234,900,241 | 234,950,682 | +50,441 | +0.0215% |
| data_easy_sales | 144,832,061 | 144,845,826 | +13,765 | +0.0095% |
| data_tricky_toml | 222,243,620 | 222,035,517 | −208,103 | −0.0936% |
| service_easy_tokens | 150,588,894 | 150,550,835 | −38,059 | −0.0253% |
| service_tricky_markdown | 316,811,403 | 317,047,917 | +236,514 | +0.0747% |

I summed self instructions excluding call arcs and checked each total (tally.py, counts.log). The cached lowered modules and preludes have double labels in math.fsum, two Counter xor methods, Sniffer._guess_delimiter, four Random methods, Decimal.ln, Decimal.log10 and _ilog. None appears in these profiles. The cache has one driver object per target for the two builds. I see no evidence for a repeatedly missed entry here. In the increasing rows the largest named changes include type_lookup_slow (+42,736 for check, +19,255 for sales, +125,618 for markdown), refuse_shadowed (+38,789 for check), allocation and page collection (sales), and a pointer-keyed string table (+187,226 for markdown). Some anonymous addresses move with equal and opposite costs. Those counts are consistent with varying table/allocator work. They do not establish a stable speed loss. By reading the worker's separate targets-profile.log and repeat-profile.log, five signs reverse, including sales and markdown. My run was one fresh pair per target.

### Repeated entry miss costs about one instruction per iteration

Three functions in boxed/kernels.py, compiled together by val/wbuild.py per setting. Callgrind used `--collect-atstart=no --toggle-collect=*f_NAME(*` per function. All six runs matched CPython with empty stderr. Self-cost differences are entirely in the named functions (boxed/counts.log).

| Function and input | CPython = off = on | Off Ir | On Ir | Change |
|---|---|---:|---:|---:|
| recurrence(2.0, 3.0) | 0.30909090909090897 | 4,776,618 | 2,208,617 | −53.7619% |
| twice(2.0, 3.0) | 2.0 | 2,208,564 | 1,596,567 | −27.7102% |
| miss(2.0, 3) | 2.0 | 2,076,563 | 2,088,567 | +0.5781% |

Minimal contrast in this run is the same two lines `x = x + y`, `x = x - y` over the same 12,000 turns, changing 3.0 to 3 (boxed/kernels.py 11–21,26–28). The entry at boxed/kernels-on.cpp 373 tests x and y. Integer y never passes, so all ordinary arithmetic still runs at 398–403. Those checks and the resulting code layout cost a net 12,004 instructions. With both inputs float words, line 484 takes the fast arm, saving 611,997. The rule is to charge every guard on every entry, even when the previous iteration missed. A type hint cannot guarantee a hit.

## Edit results and scope

mutate.py called validation.control.check on each changed plan and separately called validation.operations.check for its input edits. For the differential program I also explicitly set BELLA_ORACLE=on as in the test, since importing pipeline.tests defaults it off. All 26 certificates and all 505 edit outcomes matched the initial run byte for byte (typed.log, typed.jsonl). No repeats counted.

I compared the actual double_region output including ordinary rows on a copy of the active emitter, bypassing validation only for that comparison. “Passed” means control did not report it. “Identical” is equivalent emitted text. “Changed, all” includes rejected edits. “Printer stopped” means no complete region was emitted, usually a missing name/label or assertion. These are counts of text changes, not claims that every different string changes semantics. A renamed label, for instance, can be equivalent. I did not compile malformed plans.

Start changed Region.at by one, extend added the next ordinary row wherever one existed, miss site moved the indexed destination, and miss label renamed it. Line index moved a line action, row line changed its printed number. Publication turned into a drop. Fit removed the operation guard. Operand substituted the left for a distinct right, separately in L2 and the ordinary row. Two L2 substitutions removed the required 0.5 exponent. Three ordinary substitutions in C-6-47 printed identically because two distinct reads already named the same backing slot (x*x twice and product-product). The other 38 identical passes are oracle hints.
 
| Edit | Made | Control rejected | Passed | Passed, identical | Passed, changed | Operations rejected | Changed, all | Printer stopped |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| drop input | 68 | 68 | 0 | 0 | 0 | 0 | 0 | 68 |
| add input | 42 | 42 | 0 | 0 | 0 | 0 | 42 | 0 |
| drop callable | 5 | 5 | 0 | 0 | 0 | 0 | 0 | 5 |
| start | 43 | 43 | 0 | 0 | 0 | 0 | 0 | 0 |
| extend | 28 | 28 | 0 | 0 | 0 | 0 | 13 | 0 |
| miss label | 64 | 64 | 0 | 0 | 0 | 0 | 64 | 0 |
| miss site | 64 | 64 | 0 | 0 | 0 | 0 | 0 | 64 |
| after | 43 | 43 | 0 | 0 | 0 | 0 | 0 | 0 |
| operation | 64 | 64 | 0 | 0 | 0 | 0 | 56 | 0 |
| fit | 64 | 64 | 0 | 0 | 0 | 0 | 0 | 64 |
| restore | 8 | 8 | 0 | 0 | 0 | 0 | 8 | 0 |
| drop output | 31 | 31 | 0 | 0 | 0 | 0 | 0 | 31 |
| L2 operand | 71 | 2 | 69 | 0 | 69 | 71 | 71 | 0 |
| row operand | 71 | 9 | 62 | 3 | 59 | 71 | 68 | 0 |
| publication | 56 | 56 | 0 | 0 | 0 | 0 | 56 | 0 |
| line index | 33 | 33 | 0 | 0 | 0 | 0 | 33 | 0 |
| row line | 33 | 0 | 33 | 0 | 33 | 33 | 33 | 0 |
| comparison kind | 15 | 15 | 0 | 0 | 0 | 0 | 0 | 0 |
| L2 float hint | 38 | 0 | 38 | 38 | 0 | 0 | 0 | 0 |
| duplicate input | 1 | 1 | 0 | 0 | 0 | 0 | 1 | 0 |
| Total | 842 | 640 | 202 | 41 | 161 | 175 | 445 | 232 |

**Agreed.** No new correctness defect found in keep-w56. The combined explicit-namespace run, all target outputs, all off archive members and the two checking layers agreed within the scope above. Every changed text accepted by control alone was rejected by the operations checker.

**Limits.** Both modes stop at the existing implicit-exec limitation. Live signal delivery and direct sys._getframe introspection were not run. The latter is excluded by E-02. I checked traceback and callback line numbers instead. Generator, coroutine, inlined helper and mapping exclusions were reviewed by reading. I did not run the full suite, rebuild the six existing target pairs, or assess the two later commits. The checker results concern these selected plans and edits, not a proof of every possible plan.
