# A229 closing verification

Review at a3743e5f against 06fb07eb, limited to A220 B–D, the bounded decoder and scope comparisons, kept rows and requested scans. Read CLAUDE.md first. Offline, no nightly query. All new data and temporary files are rooted here. Core dumps disabled. Initial free space 122 GiB.

**One item remains open.** A220 B-1 through B-3, C-1 through C-4 and D-1 through D-4 are repaired in the reviewed scope. B-4's stronger property check is in place. The register, specification and CLI explanation still omit the nested NameError result that five kept rows require. That is the only reason for the hold.

## Environment and scans

CPython 3.15.2, seed 0, slot wrappers with private TMPDIR and redirected pipeline.build.BUILD. Private cache seeded with links to pre-existing content-addressed inputs. Nothing removed in the shared build tree. No reference-image or corpus run. `locale -a` has 39 entries. C, C.utf8 and en_US supply ASCII, UTF-8 and ISO-8859-1. No EUC-JP, GB18030 or KOI8-R available.

All three changed runtime translation units passed `g++ -std=c++23 -fsyntax-only -Iruntime/include -Iruntime/src` individually with empty diagnostics (syntax.log). The two other runtime files are Python preludes.

The requested `val/wtest.py pipeline/tests -k "rethrow or prelude"` selection passed all 19 tests. Wrapper wall 349.182 s (scans.log).

## A220 B, diagnostics

The original shapes.py was copied here and run with its 43 generated sources and one CLI invocation. See shapes.log and lint.txt. B-1 now gives one D-71 per missed input. B-2 and B-3 give none on the six spurious reads. The deliberately delayed lambda still gets the conditional warning. The current CLI `--explain D-71` (explain) still promises only UnboundLocalError in its summary. The register at docs/deviations.toml:464–469 and docs/dialect-spec.md:280 remain unchanged in the six commits. The diagnostic in rules.py:149–150 has both outcomes.

## Kept rows and B-4

One run of `val/wtest.py pipeline/tests/test_registered_departures.py` passed both tests. The exact prefix and input are in registered.py. I saved the 63-line reference and the test's own compiled executable output in registered.cp and registered.be. Status zero and empty stderr. `rowcheck.py` verified the complete expected transformation and unique labels. It then substituted the CPython answer into the compiled comparison one line at a time (rowcheck.log). FAIL there means the substitution was detected.

Every new departure fails that substitution. Seven added equal lines still pass, by design. Six are controls and one prints only the comprehension result in the assignment case. The latter is not evidence of a write on its own. The very next line, 33, independently requires 37 on CPython and 81 compiled. Reverting that behavior fails. The modified property call control also agrees. The equal controls compare to the live reference and would not detect a common change on both sides. The ten new D-68 differences and D-72 read each require literal, unequal answers. Missing registered labels also fail.

| Line and label | CPython | Compiled | Substitution detected |
|---|---|---|---|
| 19 child after a list comprehension | `[7] NameError` | `[7] 37` | yes |
| 20 child before a list comprehension | `NameError [7]` | `37 [7]` | yes |
| 21 child inside a list comprehension | `NameError` | `[37]` | yes |
| 22 child after a set comprehension | `[7] NameError` | `[7] 37` | yes |
| 23 child after a dict comprehension | `{7: 7} NameError` | `{7: 7} 37` | yes |
| 24 child after a list, not captured | `[7] NameError` | `[7] 37` | yes |
| 25 the function reads too, then its child | `37 [7] 37` | `37 [7] 37` | no |
| 26 child after a generator expression | `[7] 37` | `[7] 37` | no |
| 27 another comprehension reads after it | `[7] UnboundLocalError` | `[7] [37]` | yes |
| 28 another comprehension reads before it | `[37] [7]` | `[37] [7]` | no |
| 29 a dict comprehension reads after a set comprehension | `[7] UnboundLocalError` | `[7] {2: 37}` | yes |
| 30 a generator expression reads after it | `[7] NameError` | `[7] [37]` | yes |
| 31 the function reads too, then another comprehension | `37 [7] [37]` | `37 [7] [37]` | no |
| 32 a nested function assigns the name | `[7]` | `[7]` | no |
| 33 the enclosing function's variable after the nested assignment | `37` | `81` | yes |
| 34 child reads a global | `[7] 70` | `[7] 70` | no |
| 35 lambda reads a global | `[7] 70` | `[7] 70` | no |
| 57 property read, six runs of one place | `x True False, None False True, None False True, None False True, None False True, None False True` | `x True False, x True False, x True False, x True False, x True False, x True False` | yes |
| 58 property called, six runs of one place | `None False True, None False True, None False True, None False True, None False True, None False True` | `None False True, None False True, None False True, None False True, None False True, None False True` | no |

**B-4 partially repaired.** D-72 now checks both `e.obj is RAISING` and `e.obj is None`. The table shows the specialization difference and the call control. D-71's first five positives give CPython `no error [7] ['cell'] 7` (dict uses `{1: 7}`) vs compiled `UnboundLocalError 37`. All five nested positives print `no error [7] ['cell'] 7` vs `NameError 37`. Both outside nested controls print UnboundLocalError on CPython and compiled, NameError on L2. Uncaptured and generator controls both print `UnboundLocalError 37`, late gives `no error [7] ['int']`, enclosing y stays 37. The document and CLI explanation omission described above survives.

D-74 temporary read gives `finaliser [36, 31], handler [36, 31]` vs `finaliser [31], handler [36, 31]`. Clearing gives `finaliser [36, 31], handler []` vs `finaliser [31], handler [36]`. Both named controls give `handler [44, 31], finaliser [44, 31]`. L2 takes the CPython temporary answers. D-75 gives `exception cause handler` vs `cause exception handler`, class control `exception cause handler` on both.

D-19's separate failed_native_module_state.py was rebuilt and replayed. Each six-line stream matches A220's corresponding saved bytes. Both print `failed, _asyncio in sys.modules: False` and `alive: [True, True, True]`. CPython then prints `finalised token1`, `finalised token2`, `alive after a collection: [False, False, False]`, `the last line`. Compiled prints `alive after a collection: [True, True, True]`, `the last line`, `finalised token2`, `finalised token1`. No new executable rows for D-73, D-76 or D-77 in this range.

## Original B reproductions

The generated shapebatch.py and its two complete outputs are byte-identical to A220's source, b.cp and b.be respectively. Both exits zero and both stderr streams empty. All 27 differing rows have D-71. Of 16 agreements only delayed retains it under the explicitly conditional policy. This is the original A220 set, separate from the 600 above.

* **B-1 repaired.** lamdefault, lamkw and geniter give `['cell'] [7]` vs `[] UnboundLocalError`. genbody gives `['cell'] [([7], 7)]` vs `[] UnboundLocalError`. Each now gets D-68 and one D-71. The marked lambda defaults and first iterable are in the evaluating parent, the generator body in its own function.
* **B-2 repaired.** shadow, defaultcapture, genfirst, walruscap and hidden give `[] UnboundLocalError` on both, no D-71. Parameter, default, generator first iterable, lambda assignment and unrelated sibling no longer manufacture the two required links.
* **B-3 repaired.** walrusread gives `['tuple'] [7]` on both with no D-71. delayed gives `[] [7]` on both. Its warning now qualifies the prediction with “where it runs before the binding clause”.
* **B-4 remaining counterexample.** `shapes/lamread.py` prints `['cell'] [7]` vs `[] NameError`, as do genread and nestedread. The register used by `tools/bella_lint/__main__.py:72–79` promises UnboundLocalError. The minimal operation from lamread is a call of the capturing lambda in the filter itself. The following strips the unused dictionary and result collection from the example.

```py
def outer():
    y = 37
    def work():
        nonlocal y
        try:
            print([7 for i in [1] if (lambda: y)() for y in [7]])
        except NameError as e:
            print(type(e).__name__)
    work()
outer()
```

For the reduction nested_min.py, CPython prints `[7]` and L1 prints `NameError`. The CLI gives D-71 at 6:47 (nested_min.log). The compiled evidence is the original lamread and the five test rows above. The smallest check for the documentation defect itself is `.venv/bin/python -m tools.bella_lint --explain D-71`.

## Original C and D reproductions, observed results

Used the original A220 sample catalogs and TZif files in place, its fixture.c rebuilt here, unchanged copies of edge.py and more.py, and the report's C-1 and D-1 statements in probe.py. UTC0 at entry, LANGUAGE empty, each mode in a fresh process. The C failure and wide-result doubles apply only to selected child processes. In the following rows the quoted output is common to CPython and compiled.

* **C-1 repaired.** en_US, domain None and then explicit sample, LC_TIME, LC_MESSAGES, LC_ALL each print `time`, `messages`, `word` in order (catalog.cp/be).
* **C-2 repaired.** Both query and numeric in C print `conv RuntimeWarning ('failed to get LC_CTYPE locale',)`. The nl_langinfo control prints `info RuntimeError ('failed to get LC_CTYPE locale',)`. Both intervening encoding checks print `ANSI_X3.4-1968`.
* **C-3 repaired.** In msg under C, C.utf8 and en_GB.iso885915 both textdomain and bind print `OSError (0, 'Error')`.
* **C-4 repaired.** For F(0) with __index__ returning 1, args in C prints `set 'C'`, `dc 'abc'`, `nl_langinfo ValueError ('unsupported langinfo constant',)`. The full 56 lines agree.
* **D-1 repaired.** `len(time.strftime("abc%3000Yé%3000Y", time.gmtime(0)))` prints `6004` in C, C.utf8, en_US and en_GB.iso885915.
* **D-2 repaired.** wide in C prints `%a ValueError ('character U+110000 is not in range [U+0000; U+10ffff]',)`, `%b [55296]`, `%c [1114111]`.
* **D-3 repaired.** With tz4, dt first prints `tz None`. localtime and datetime each print `'a\udcc3\udca9'` in C, `'a\xe9'` in C.utf8 and `'a\xc3\xa9'` in en_GB.iso885915.
* **D-4 repaired.** With tz3 both print `set UnicodeDecodeError ('utf-8', b'A\xa3Z', 1, 2, 'invalid start byte')`, `tz 0 0 0 ('UTC', 'UTC')`, `other -3600 -7200 1 ('before',)`. The short report version thus gives `0 -3600 ('before',)`. With tz4 both print `set None`, the same original module line and `other -3600 -7200 1 ('a\xe9', 'abc')`.

The C-3 zero control in more.py err gives `errno0 'Success'` on both. All three more.py comparisons (err-C, modbad, modgood) differ only on its independent pre-import line `early True` vs `early False`, already recorded by A220. The complete reproducer for that line is `import os, sys` then `print("time" in sys.modules)`. This precedes tzset and the injected errors. All three processes on each side exited zero with empty stderr. The failure paths, category fixture, zone replacement and wide checks also have retained process coverage in pipeline/tests/test_locale_text.py and locale_text/edges.txt.

## Decoder and callers, source comparison

I compared runtime/src/posix.cpp:1064–1134 with the supplied CPython 3.15.2 Python/fileutils.c:146–201,484–591,623ff and Objects/unicodeobject.c:3962–4015. On this glibc build the C-string entry computes strlen, selects current_locale=1 and bypasses the filesystem/UTF-8 mode decision. Only the sized entry can detect a NUL inside a supplied length. These callers take C strings. The runtime exposes strict and surrogateescape directly.

* CPython sizes, allocates, converts and validates. Bella first converts to 128 wchar_t units. A return below 128 proves termination and those units must validate. Exactly 128 restarts with a sizing call and count+1 allocation, including at the exact boundary. Failure or invalid wide text discards the partial result. Both multibyte paths reject a surrogate or a code point above U+10FFFF.
* Both fallbacks start from byte zero with zeroed mbstate_t and strlen+1 including the terminator. A good conversion keeps state and advances by the consumed byte count. Zero stops. Error, incomplete or invalid wide character means strict UnicodeDecodeError with encoding `locale`, original bytes, byte offset i to i+1, reason `decoding error`. Escaping instead appends U+DC00 plus the unsigned offending byte, clears the state and retries one byte later. This includes a bad tail after a valid prefix. The final UCS-4 copy permits surrogateescape output and checks the unsigned maximum. Allocation policies differ (explicit PyMem limits vs STL allocation). No exhaustion test or claim for other libc implementations.
* The strict users include setlocale results, localeconv text, nl_langinfo (including joined ALT_DIGITS/ERA), gettext, domains and codesets. The guarded CTYPE changes use the item's category. The numeric and monetary query exception differs from nl_langinfo by design. Nonempty getencoding, struct_time and datetime zones, resolver strings and GNU strerror_r's returned pointer use surrogateescape. The 100-byte local buffer need not be that pointer (fileutils.c:3183–3210). The two tokenizer edits save the errno integer before allocating. strftime on this host copies wide output. tzname publication uses strict UTF-8. Neither is a substitute for testing the multibyte decoder.

### Repaired operations against the C

* C-1 matches Modules/_localemodule.c:866 for a supplied category. p_gettext now prioritizes category and passes the nullable domain unchanged, then strictly decodes. The distinct no-category, null-domain branch still uses gettext.
* C-2 matches _localemodule.c:218 and fileutils.c:2967. Both localeconv guards request RuntimeWarning as an exception. The nl_langinfo guard requests RuntimeError.
* C-3 matches _localemodule.c:883–934 and Python/errors.c:827–850. _from_errno saves the code, checks pending signals on Linux EINTR and substitutes Error only for zero at the exception boundary. EINTR checked by inspection.
* C-4 matches Modules/clinic/_localemodule.c.h:29,195,372 and Objects/longobject.c:690 for the indexed float. The three conversions go through _number_index then signed C-int bounds, without excluding float subclasses.
* D-1 matches the glibc format loop in Modules/timemodule.c:822–963. One 1024-unit initial capacity for the call, each nonempty ASCII run stops at NUL or non-ASCII, growth doubles on zero while below 256 times this run's length, capacity survives even a zero result. Literal copying stops at the next percent.
* D-2 matches Objects/unicodeobject.c:1602–1636,1914–1960 on the wide path. append_wide rejects the first unsigned UCS-4 value above the maximum. An isolated surrogate is legal here.
* D-3 matches Modules/_datetimemodule.c:6779–6820. With tm_zone, keep tm_gmtoff and decode the non-null name with current-locale surrogateescape. Null stays absent.
* D-4 matches the import destination and publication order in timemodule.c:1168–1187,1857–1907. The public call imports time before tzset, uses the returned module dictionary, publishes timezone, altzone and daylight, then the strict UTF-8 pair from at most nine bytes per name. Failure leaves the previous pair. This is exact for replacement. It is not complete identity of init_timezone in all conditions. Bella samples CLOCK_REALTIME and checks both localtime results, the C uses time(NULL) and ignores their return codes. Deleting the module entirely and reimporting remains the separate E-04 stop.

## Bounded decoder run

One set of 400 distinct NUL-free byte strings per installed requested encoding from data.py, fixed seed 229. Empty and 65,536 ASCII bytes, truncated endings, internal high bytes, invalid continuations, overlong forms, both surrogate ranges, U+10FFFF and four-byte encodings above it including F4 90 80 80, five and six byte forms, and combinations after ASCII and multibyte prefixes including 126–129 wide units. Stateful behavior has only source coverage here.

The local C double bytes.c returns the selected raw C string only to nl_langinfo(ABDAY_1), localeconv().currency_symbol and GNU strerror_r(45678) for os.strerror. It does no conversion or recording. The probe selects the row after startup. Both sides use the real active locale. No external catalog. Each run prints the encoding, then the full escaped result or all five UnicodeDecodeError fields. replay.py also checks the row IDs, successes against the source bytes decoded with the indicated encoding, and error objects, codec, width and reason. Both strict callers have equal results per row. Files bytes-*.cp and bytes-*.be agree byte for byte, status zero and empty stderr.

| LC_ALL | Distinct inputs | Strict errors per caller | Surrogateescape successes | Differences across all three |
|---|---:|---:|---:|---:|
| C.utf8 | 400 | 322 | 400 | 0 |
| en_US | 400 | 0 | 400 | 0 |
| C | 400 | 375 | 400 | 0 |

All 3,600 paired calls agree. No decoder difference to reduce. The C fixture can be rebuilt with `gcc -shared -fPIC bytes.c -ldl -o bytes.so` here. data.py regenerates records. probe.py modes are bytes, cat and width.

## Kept sweep

One `val/wtest.py tools/tests/test_bella_lint.py -k 'test_comprehension_scopes or test_nested_readers or test_other_uses' --durations=3` run, all three passed. Pytest call durations 13.94 s for 402, 17.06 s for 648 and 72.72 s for 1,944 (including the test's 120 no-comprehension controls). These ran with parallel workers. Wrapper wall 573.868 s including slot wait, user 49.847 s, system 1.770 s. See sweep.log. The kept tests run CPython as their oracle. The separate 600 below use live L1 as well.

## Independent D-68 / D-71 round

`matrix.py` and `replacements.py` generate the 600 comparable programs. `round/` contains the exact batches, both outputs and CLI site reports. `summary.py` checks uniqueness after removing the distinguishing function names and printed tags, and checks against the 2,994 kept sources. Each of 25 families has 24 programs (list/set/dict, two starred unpackings putting y in the fixed or starred position, bare or lambda capture, direct or in a lambda keyword default). Functions have separate names and reset their inputs. I ran each batch on the pinned interpreter with -P -s, on -P pipeline/l1/run.py and through -m tools.bella_lint --select D-68,D-71. Each row prints observations, caught error type if any, and enclosing y. The programs are deterministic with fixed singleton iterables. The async cases drive the coroutine to completion. The linter gets credit only on executed programs whose outputs differ, with a separate comparison of early cell reads.

Two preliminary batch attempts, locals.py and locals_free.py, each stopped on L1 with status 70 and first stderr line `bella: refused: locals() inside a function is not modelled by eval1 yet (line 8)`. Dropped both. The 600 include 24 class namespace reads and 24 async function snapshots in the supported scopes (eval1.py:2683ff). No refusal counted as an agreement or difference.

The complete breakdown is in summary.log. It includes a nonlocal bridge, intervening class locals, outer and inner match bindings, local, nonlocal and nested walrus assignments in comprehensions, three-deep nesting with and without repeated target, immediate and default reads, lambda-local shadows, a later generator and another comprehension, and async clauses. On this checkout the analysis tags source positions, compares the inlined symtable to one with generator scopes, follows reference free uses and separately checks captured cells and load order. D-71 is conditional for potentially deferred uses.

| Classification | Programs |
|---|---:|
| CPython and L1 differ, reported | 312 |
| Agree, unreported | 240 |
| Agree, reported (false positives) | 0 |
| Differ, unreported, intervening global | 24 |
| Known class-body comprehension followed by class annotation, counted apart | 24 |

Outside the known clause, the raw output criterion gives 24 false negatives in 576. All reduce to one L1 lookup difference already noted by w160. There are **zero misses attributable to a comprehension binding** in this round. The 312 reported programs have 324 D-68 sites (two in each of 12 same-name nested cases). Exactly the 48 CPython early cell observations have D-71. No report on the lambda-local early shadow. Class annotation rows give 53 vs 37 and are excluded from findings as requested.

Small reproducer for all 24 raw misses (global_min.py, global.log), CPython prints 53, L1 prints 37, CLI silent. Delete the bracketed line (global_control.py) and all three results persist. A D-68 warning would misidentify the cause. No evaluator change is requested by this review.

```py
y=53
def outer():
    y=37
    def work():
        global y
        [y for y in [7]]
        print((lambda:y)())
    work()
outer()
```

## Cost of the lint gate

One paired measurement on the shared machine, published first. I copied the six files from `git show 3acf5cc3:tools/bella_lint/<file>` under published/, used the same wrapper, Makefile, interpreter and current dependencies and inputs on both legs, and ran `.venv/bin/python val/wmake.py bella-lint` in each root. PY prefixed the same interpreter with /usr/bin/time so the gate measurement excludes the slot queue. Both exited 0 after checking 434 cases and six drivers (cost.log).

| Linter | Gate wall | User | System | Wrapper wall with queue |
|---|---:|---:|---:|---:|
| 3acf5cc3 | 40.13 s | 23.89 s | 0.10 s | 1445.307 s |
| a3743e5f | 62.05 s | 27.56 s | 0.12 s | 292.445 s |

The observed increase is 21.92 s wall (54.6%) and 3.69 s CPU (15.4%). The wrappers spent very different times waiting. The difference between CPU and wall even within the gate makes the single wall ratio a noisy estimate.

## Review artifacts

Free space at build checks was 121–122 GiB. Probe builds used val/wbuild.py with BELLA_ORACLE=off for untyped inputs. Both test modules and the scan selection used val/wtest.py with only the selections described. Private binaries, C doubles, generated C++, temporary test files and build cache removed. Sources, logs and outputs remain here. The published linter source copy remains without the temporary links to the worktree. No tracked diff at the end of the review.

## Decision

The only remaining A220 acceptance condition in scope is B-4's D-71 wording. To lift it, update the D-71 summary and observable in docs/deviations.toml and the corresponding row of docs/dialect-spec.md. State that a direct early read raises UnboundLocalError in a compiled program and a read through a function, generator expression or nested comprehension made inside raises NameError. CPython supplies a cell when that early read executes. Keep this claim about compiled behavior distinct from L1's nested comprehension exception. Verify `.venv/bin/python -m tools.bella_lint --explain D-71` shows both names and the three nested triggers, and check the wording against registered.cp/be lines 41–50. The shipped diagnostic and executable rows already distinguish these outcomes. This is a documentation change checkable within two hours.

hold
