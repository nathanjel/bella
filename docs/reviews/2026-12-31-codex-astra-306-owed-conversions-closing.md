| Closing check at 26362c35 | Verdict | Evidence |
| --- | --- | --- |
| RL-491 | Pass | 39/39 A301 and 8/8 new. Replacement made after catch. |
| RL-484 removed | Pass | Published function and blocked-module behaviour restored. |
| RL-485 | Pass | 240/240 rows, byte-identical |
| Kept sweep | Hold | 20 ambiguous same-class ordering rows. Output cleanup, red rows and eight evaluator differences verified. |
| Scans and ordinary path | Pass | 19 prelude, 1 rethrow, both C++ standards. No extra ordinary work. |

## Scope and method

I reviewed 26362c35 over 722a31ad against published 790cdc87. I read CLAUDE.md first and used the local CPython 3.15.2 with seed 0, core limit zero and bytecode writes disabled. No network or CI lookup. All evidence paths below are under val/a306 unless qualified.

The wrapper writes beside its input. I compared local copies of directory.py, foreign.py, releases.py and levels.py with A301 using cmp. Fresh references from `.venv/bin/python -P -s` agree byte for byte with A301's three .ref files. The sibling foreign.py is on PYTHONPATH for directory.py. I used TMPDIR here and redirected pipeline.build.BUILD here with cachepath/sitecustomize.py for wbuild and localcache.py for pytest. I copied the prelude texts and runtime archive selected by the current build keys into the local cache and added cached standard library objects for pytest. No runtime source substitution.

## Source and ordinary work

* runtime/src/imports.cpp:2966–2991. The repair closes the catch before checking `it.get().is_unset()`. The try block covers only `it = iter(names.get())`. A non-TypeError goes through `rethrow(e)` inside the handler. For a TypeError or subclass the handler ends with it unset. Once the handler has released the caught error, the unset branch reads both fully qualified type names from `locals` and `names` and raises a fresh TypeError. Both owning Refs are in scope. Only the success path clears `names` and constructs a list from the iterator `it`. Errors in listing or sorting escape unchanged.
* The exact dict branch is source-identical to 790cdc87, down to list construction and the shared sort. For other locals returning an exact list, runtime/include/bella/runtime.hpp:704 inlines exactly the old Kind::List and no-attributes predicate. The keys callable is now a temporary released at the end of the invocation expression, earlier than the old named Ref. The result goes straight into names. No extra lookup, iteration, conversion, unset test or sort runs on either ordinary path.
* `git diff 790cdc87 -- runtime/prelude/_warnings.py` has only the _setup_context hunk. The 610 bytes from `def _already_warned` to just before `def _update_registry` compare equal to published.txt from git show. The 72 registry rows, call and test attribution are gone. The tracked RL-484 mentions are TODO.md:1450, docs/phase1-final-round.md B7 and docs/reviews/review-log.md:1142 (Open). None claims a fix. The only changed tracked files relative to publication are the two runtime files and the kept test pair.

## Kept sweep

prog.py is pipeline/tests/owed_conversions.txt. CPython and `.venv/bin/python pipeline/l2/run.py val/a306/prog.py` both exited 0 with empty stderr. Of 532 lines, 64 are RL-485, 15 RL-491, 90 RL-504 and 363 RL-505.

**Incidental built-in messages remaining in prog.ref — none.** At the sites A301 identified, the 23 TypeErrors and 9 OverflowErrors for RL-485 and the 164 TypeErrors and 68 OverflowErrors for RL-505 have no generated args. The 21 RL-504 overflows show the fields left by the failed assignment. The other 69 RL-504 rows still compare the two formatted strings. The 47 LookupError tuples are hook-supplied index/end labels. Lines 70, 72 and 73 use the program's own keys, iter and second payloads. Lines 66–67, 71, 74–75 and 76–79 test RL-491 wording. The only other diagnostic comparisons are explicitly labelled at 64, 290, 411 and 532.

**Red evidence.** The wrapper has no runtime override. I used val/w187-repair-REPORT.md's pre-edit comparison at 722a31ad. Its only two failures were 74 and 75, both still saying D and Output. The current reference requires ChangedMapping and ChangedResult on 74 and Renamed and Output on 75. The release log alone would have missed this.

**Evaluator.** Comparing prog.ref with prog.l2 gives exactly the eight one-based differences asserted in test_owed_conversions.py. The test zips strictly and checks the actual differing text, normalising only the evaluator's source line on 61 and 62.

| Line | CPython | Actual eval2 |
| --- | --- | --- |
| 61 | Level 3, ordinary, `<sys>` line 0 | eval2.py line 1520 |
| 62 | Level 3, unmatched prefix, `<sys>` line 0 | eval2.py line 1520 |
| 66 | D.keys() replacement naming int | Generic int iteration TypeError |
| 67 | D.keys() replacement naming NoneType | Generic NoneType iteration TypeError |
| 71 | D.keys() replacement naming Broken | Original TypeError('iter') |
| 73 | Second iteration raises TypeError('second') | Empty list |
| 74 | Both drops before renamed replacement | Handler sees TypeError with Payload before both drops |
| 75 | Both drops before renamed replacement | Handler sees Fail('inner') before both drops |

pipeline/l2/eval2.py:1520 calls the program body. Line 371 uses sorted(ns.keys()), accounting for the raw first error and missing second iter.

### Ordering gap

The new start and end hooks work. When both would raise LookupError, the start records `index` and the end would record `end`. The named message rows establish prefix before category at valid level 1, and object versus reason at valid positions 1 and 2. They do not establish which failure wins when the level or a position also raises TypeError without a hook.

At `values[11]` and `values[12]` (`1.5` and `"1"`), **20 ordering rows** retain only an empty hook log and TypeError with no payload. See ordering.txt for the exact rows paired by label with val/a301/kept.ref. The input labels distinguish cases, but cannot distinguish two possible outcomes of the same call.

| prog.ref lines | Competing failures | CPython's first failure |
| --- | --- | --- |
| 36, 39 | Invalid level, prefix and category | Level |
| 252–254, 259–261 | Encode, modes reason / object / object+reason | End / object / object |
| 373–375, 380–382 | Decode, same modes | End / start / end |
| 494–496, 501–503 | Translate, same modes | End / object / object |

For example, line 373 calls UnicodeDecodeError with end 1.5 and reason 3. CPython rejects end (A301 line 441). Rejecting reason first would still give `505 UnicodeDecodeError 11 reason [] ('TypeError', None)`. Line 411 uses valid end 2, so it only tests reason versus buffer. The same issue at line 36 would hide a prefix error winning over the float level. Other inputs exercise general conversion order, but these particular same-class cases lose their previous distinction.

## Rebuilt A301 programs

`BELLA_ORACLE=off .venv/bin/python val/wbuild.py a306 val/a306/{directory,releases,levels}.py` completed. Each binary exited 0 with empty stderr. cmp of each .out against its fresh .ref passed.

* directory.py 34/34 including traceback lines, retained cause on non-TypeError, outer context, second iteration and all four argument checks.
* releases.py 5/5, giving 39/39 together. The former misses now say ChangedMapping and ChangedResult for arg and Renamed and Output for exc. In each case the error or argument finaliser precedes output release and the handler.
* levels.py 240/240 across module, function, nested and class scopes. The repair leaves _setup_context as in 722a31ad. At the signed minimum with omitted or empty prefixes the charge is `<sys>` line 0.

## Eight new RL-491 rows and the RL-484 control

I built probe.py via the same wrapper and tag. Its first eight rows match CPython exactly, including the complete error tuple and finaliser order. The wording is `<mapping>.keys() must return an iterable, not <result>`. The result finaliser sets both qualnames to TooLate. That name never appears in the error.

| Row | Mapping | Result | Observation |
| --- | --- | --- | --- |
| name | Namespace | Result | Changing both short names leaves qualnames intact |
| qual | A.Scope | B.Keys | Both new qualnames visible |
| module | left.Namespace | right.Result | Both new prefixes visible |
| subclass | Scope | final.Container.Keys | Failure's own destructor ran |
| traceback | Namespace | Result | The held TypeError's traceback keeps self alive past the handler. Clearing just that traceback drops the result synchronously. |
| cause | late.Namespace | FromCause | The original explicit cause releases its argument before formatting |
| suppress | Suppressed | x.Result | The first error was raised from None inside a RuntimeError handler |
| nested | Scope | final.Container.Keys | Failure was raised with an explicit cause inside nested handlers |

Every replacement has exact type TypeError, cause None and suppression false. Context is None on the first six rows, the actual handled RuntimeError on suppress and the innermost handled LookupError on nested. The comparison tests identity.

The ninth row is a control for the exclusion. With warnings blocked, version `2**100` and `warn_explicit` at `<string>` line 1, the binary returns normally and prints `<string>:1: UserWarning: m` to stderr. The registry holds version 0 and the ('m', UserWarning, 1) key set to True. CPython raises OverflowError without displaying anything and leaves only version 0. This matches the published behaviour in val/w187-REPORT.md (before line 57). The CPython difference remains with the author. See probe.ref, probe.out and probe.err.

## Project checks

The scans use `.venv/bin/python val/wtest.py pipeline/tests -k prelude` and the corresponding `-k rethrow`. I also ran the kept module through wtest. All three use `-n 0 -o addopts= -p val.a306.localcache` and separate local `--basetemp` paths to keep pytest serial and its products here. For imports.cpp, pipeline/build.py:100,497 gives `-Iruntime/include` for this unit.

| Run | Result | Log |
| --- | --- | --- |
| prelude | 19 passed, 3,658 deselected | prelude.log |
| rethrow | 1 passed, 3,676 deselected | rethrow.log |
| pipeline/tests/test_owed_conversions.py | 2 passed including the full 532-line compiled comparison | kept.log |
| `g++ -std=c++26 -fsyntax-only -Iruntime/include runtime/src/imports.cpp` | Exit 0, no diagnostics | c++26.log |
| Same with `-std=c++23` | Exit 0, no diagnostics | c++23.log |

HEAD stayed at 26362c35. Both tracked and staged diffs against HEAD were empty.

## Exact change to lift the hold

Change only pipeline/tests/owed_conversions.txt. In the two exception handlers below, give the following TypeError cases their own labelled message comparison in place of the ordinary `failure(exc)` result. Keep the existing hook log and row labels.

1. In stack_level (lines 74–79), when `mode == "faults"` and `type(level) in (float, str)`, use `("level/prefix/category message", type(exc).__name__, exc.args)`.
2. In constructors (lines 229–239), when `mode in ("reason", "object", "object+reason")` and `type(n) in (float, str)`, use `("position/object/reason message", type(exc).__name__, exc.args)`.

Limit both branches to TypeError. Leave all other failures structured and keep the four existing named checks. This makes the selected argument observable in those 20 calls while preserving the 532-line count and all eight evaluator positions. Rerun both kept tests. No runtime change or RL-484 work is needed to lift this hold.

hold
