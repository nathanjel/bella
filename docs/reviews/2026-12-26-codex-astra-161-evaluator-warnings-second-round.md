# A161 · Second-round evaluator review

The published base is 8f8783d6, round one 393d6e88 and round two 4df2a79b. I used the local CPython 3.15.2 and Python launchers only, offline.

**Hold publication.** A trace can still silence the next program SyntaxWarning. Round two also introduces a new exception on a list subclass accepted by C, and lets a host BytesWarning change control flow. A green test module misses all three.

[Prior programs and options](old.tsv) · [Callback grid](new.tsv) · [Compiler probes](more.tsv) · [Additional reductions](extras.tsv) · [Audit and legacy controls](other.tsv) · [Delayed threads](delay.tsv) · [Startup path](fixed.tsv) · [Historical matrix](matrix.tsv)

The TSVs give the reference followed by L1 and L2 for B, 1 and 2. Equals denotes agreement of status and both full streams. A different cell summarizes stdout with vertical bars for line breaks and stderr after a slash. It omits tracebacks and warning echoes. An identical-looking summary without an equals sign can differ in those details. For error rows with an unraisable coroutine I compare the categories and version rows in the prose. The underlying hashes include the raw unraisable text. Old reproductions live in [p](p/), new ones in [new](new/). [runs.py](runs.py), [make.py](make.py) and [tables.py](tables.py) record the protocols. The matrix uses its own snapshot notation.

## First reruns

I used one interpreter per cell, seed 0, bytecode writes off, the program directory on PYTHONPATH and -P -s on the reference. All three archived trees have their own staging directories. B, 1 and 2 below mean base, round one and HEAD. A single result per revision means the two evaluators independently gave it. Unless marked otherwise status is zero. U, S and R denote UserWarning, SyntaxWarning and RuntimeWarning. The program links and supplementary tables are part of the observations.

* [errhook](p/errhook.py) puts an error filter on U and issues it in a finder during Unicode name resolution. CPython, B and 2 print lookup then caught. 1 prints only lookup. **Closed in round two.** [collect](p/collect.py) and [final](p/final.py) give lookup and x1,x2 on CPython, B and 2 but only x2 after lookup on 1. [corowarn](p/corowarn.py) similarly regains the missing R at line 7 with its allocation hint. These are program events on the reference too.
* [early](p/early.py) just calls the accelerator with S at x1. CPython, 1 and 2 give S, B gives nothing. [codecprime](p/codecprime.py) prints same True, private inner and after keys, empty native registry and U at a0,a4 in CPython, 1 and 2. B prints same False, only inner privately, both natively and a0 through a4 including R at 2 and 3. **Closed in round one.**
* [changew](p/changew.py) rebinds builtins.Warning before a staged identity comparison. CPython, B and 2 give one S, 1 gives two on L1 and three on L2. **Closed in round two.** [built](p/built.py) instead imports the subscript helper. CPython gives S in h_sub, B adds S in fold, 1 repeats B on L1 and adds another h_sub on L2. 2 gives none, consistent with the parser-only import decision, still different from CPython.
* [extra](p/extra.py) injects CalledProcessError only for the new query. CPython, B and 2 print 0. Both 1 legs print CalledProcessError. **Closed in round two.** The independent dry run still needs a working executable. With [false](p/fail.py), CPython is silent, B and 1 print CalledProcessError and 2 refuses at 70. [missing](p/child.py) gives ok versus FileNotFoundError on all evaluator legs. These are cold runs.

## The 154 rows

**False against B. True against 1.** Fresh runs of the A158 [generator](matrix.py) and [comparison](compare.py) on the same [row sources](rows/) gave 1,078 results. [matrix.tsv](matrix.tsv) gives reference status then equality, first differing snapshot, stream or nonzero status. [out](out/) holds hashes of each complete status and both streams before display shortening, snapshots and headers. [matrixsummary.py](matrixsummary.py) computes the counts. I compared per row and leg, without subtracting decided differences.

| Exact of 154 | B | 1 | 2 | B exact lost at 2 | 1 exact lost at 2 | new vs 1 |
|---|---:|---:|---:|---:|---:|---:|
| L1 | 29 | 31 | 38 | 6 | 0 | 7 |
| L2 | 66 | 75 | 112 | 9 | 0 | 37 |

All 15 losses across [11 sources](loss.log) already differ at 1. The reference and B include the helper's generator S. Both later revisions drop it under RL-1570. Both legs lose call, fn and fold held-rec SUT plus dual always→ignore. L1 also loses gen post always and once. L2 also loses gen held-rec, dual held-rec, dual always→default and dual once→always and once→default. In the last row, the first identity warning moves from the helper to the subsequent eval because once no longer sees a prior key. No loss remains after allowing this decision. Refusals go from nine to seven to seven on each leg. The net gain alone would have hidden the policy change.

## Interruption and suspension

**Hold. The after-set leak is still present.** [interrupt.py](interrupt.py) directly exercises the shipped manager in fresh processes. [sweep.py](sweep.py) first discovers events and then raises at one event index per process. [sweep.log](sweep.log) has 176 normal and 220 exceptional-body trials across empty and recording contexts with awareness off and on. It checks binding presence and identity, module and effective filter identity and contents, delivery of a later S to stderr or the open recording, and propagating the injected exception. Trace includes generator calls, lines, exceptions and returns. Profiling adds C calls and returns. Monitoring includes lines, calls, C returns and generator transitions.

* At **line 89** a single line exception under tracing or monitoring leaves the owning wrapper live and loses the subsequent S in all 16 combinations. The effective list changes in aware mode. Ordinary underlying filters survive. In the pin's disassembly the entry range ends just before the NOP for the second try. The inner finally starts just after the NOP. Neither covers it. The outer owner cleanup also misses it. The kept test for leak selects the first try preceded by a line containing `token =`. That is line 87 after initialization to None, before set. It never tests 89.
* The other 12 non-identical results on those two paths are raises at the C return from set when previously unbound. The token has not reached Python. The binding becomes None or, with awareness, the global context. Both deliver S. A pre-existing aware recorder is restored exactly. The reset call, its return and the yield itself passed. No single interruption of an ordinary body exception caused another failure.
* The additional 172 lost-token trials include a profiler exception at set and then a targeted interruption (some indices precede the first failure). 56 leave a wrapper bound during recovery, but no lost later S there. The outer cleanup deactivates it. This is separate from the single-interruption failure. The direct driver tests the library, for which there is no corresponding compiler context in CPython or B.
* [suspend.py](suspend.py) deliberately puts a yield inside the with. While suspended in the same context both 1 and 2 hide x1 indefinitely while the generator is retained. Close in place removes the binding and gives x2. Close from a fresh thread raises ValueError on both, leaving the original binding in place. 1 loses x2 as well. 2 gives x2 because owner is cleared on the shared object ([observations](suspend.log)). No current evaluator with-body yields or awaits. Compiling a generator and suspending that generator in a program callback are different operations. [generator](p/generator.py) prints True and gives x1,x2,x3 in CPython, B and 2. 1 loses x1 only.

[leak with the moved line](new/leak.py) gives x1 U and x3 S in CPython, B and 1 (the target does not exist there), then caught and only x1 U on both 2 legs, with awareness off or on. [mon89](new/mon89.py) reduces it to x3 S versus caught and silence. The original [leak](p/leak.py) and [leak21](p/leak21.py) give x1 U in CPython, B and 2, caught alone in 1. Line 18 has moved to 89, line 21 to 92. [Retargeted reset](new/leak21.py) and [yield](new/errleak.py) now give caught and both warnings on 2 against just both warnings elsewhere. [leak2](p/leak2.py) requires no retargeting. CPython and B give U, 1 caught alone, 2 caught and U. Keep this recovery, but move the line test onto the actual gap.

## What the pin reads

I used Python/_warnings.c in the source snapshot and the pin's installed Lib/_py_warnings.py (the partial source tree lacks that file).

| Pin | quiet.py answer and consequences |
|---|---|
| C 303–362, 462–590 | The **only** context attribute is `_filters`. Absent or None selects module lookup with no import, falling back to the interpreter's cached list. A present context must supply a list. C reads raw slots and rechecks length. A miss goes directly to defaultaction. Lines 40–58 unwrap nested compiler contexts, prefer the old context's list, otherwise look up the current module and substitute the accelerator export. They take a snapshot with the S entry first on the owner thread. Other threads and expired copies get the underlying list. None of these context reads refreshes C's list cache. |
| C 402–455, 610–650, 841–897 | No context protocol for defaultaction, onceregistry, module registry or version. Registry checks can short-circuit before filtering. The unmatched default and global once (if no explicit registry) still use module/cache lookups. A real program mutation advances the version. The wrapper itself does not. |
| Python 49–114, 133–137, 320–341, 577 | Without awareness Python uses the global context even when C sees the overlay. With awareness it uses the bound object or global on LookupError. It reads `_filters`, `log` and calls `_record_warning(msg)` when log is non-None. Lines 60–66 forward both recording operations correctly for ordinary contexts. The global log normally is None. The Python warning search iterates the list. Python filter mutators use remove, insert, containment, append and slice deletion. Lines 15–37 forward exactly those operations. This is sufficient for ordinary mutations between emissions. |
| Python 52–83, 103–108, 702–737 | Aware entry calls `copy()`, sets a new binding and may assign `log` **on the copy**. Lines 68–73 delegate to the old or global context. Its copy slices filters and carries the old log. Thus even the ignore entry disappears during this inner catch. Exit sets the saved binding directly. Ordinary mode saves and slices module filters and restores hooks instead. No other context member is required. |
| quiet.py 84–107 | Saves the prior value in the caller's Context, sets a wrapper, resets the token, retries on failure if still current and clears the owner. Reset assumes the program has not itself changed the warnings binding. A copied Context retains the wrapper object even after its owner expires. |

### A catch crossing the boundary

[enter_min](new/enter_min.py) opens a catch in the finder, makes U an error and issues U after eval but before exit. With awareness CPython prints caught. B and 2 show x3 instead. 1 refuses at 70 (its object lacks copy). [exit_min](new/exit_min.py) opens before eval and exits in the finder. CPython shows x3. B, 1 and 2 print caught. Without awareness both reductions match on every leg. The unconditional reset discards the new catch or resurrects the exited one. A subsequent exit may even restore the expired wrapper. This affects filtering and program control flow with public APIs.

| Aware case | CPython | B | 1 | 2 |
|---|---|---|---|---|
| [enter, record](new/enter1.py) | [1,2,3] | [1,2] | 70 | [1,2] |
| [enter, no record](new/enter0.py) | end, U123 | end, U12 | 70 | end, U12 |
| [exit, record](new/exit1.py) | [1] | [1,3,4] | [3,4] | [1,3,4] |
| [exit, no record](new/exit0.py) | end, U1 | end, U134 | end, U34 | end, U134 |

### A new failure on both legs with no finder or private API

[iterate](new/iterate.py) is sufficient, including with awareness off.

```python
import warnings as w
class L(list):
    def __iter__(self): raise ValueError
w.filters=L(w.filters)
try: print(eval("1 is 1"))
except Exception as e: print(type(e).__name__)
```

CPython, B and 1 print True with one S. Both 2 legs print ValueError with no warning. Before it can ignore its **own** warning, the starred expansion executes program code that C would never call. Copying raw list slots with the base list operation would avoid this particular regression. [missing](new/missing.py) deletes only `_warnings.filters` with the public module intact and gives the same split with AttributeError. The default argument of getattr is evaluated even on a hit. [iterhook](new/iterhook.py) also loses a real U, changing x1 in CPython and B to silence at 1 and refusal at 2.

### Cache effects and same-category events

* [samecat](p/samecat.py) gives S at x1 in CPython, silence on every evaluator. [inner](p/inner.py) gives lookup, parser S and x2 U in CPython, lookup and only x2 U everywhere else. Both are older losses.
* [primed_filters](p/primed_filters.py) gives prime,hook in CPython, prime then visible U on B and 2, prime alone at 1. The native cached list after deletion can differ from the accelerator export. A second direction is [firstprime](new/firstprime.py). The callback is itself the first use of a replacement. CPython prints hook,after. B shows both warnings, 1 shows only the second, 2 prints hook but shows the second. The first lookup never seeds the C fallback at 2. Thus the list of limits is incomplete.

## Compiler-originated warnings outside the chosen category

**Yes, BytesWarning.** [The whole source](new/mainbytes.py) can be two lines.

```python
match 0:
    case {"a": _, b"a": _}: pass
```

With -b CPython warns once at &lt;sys&gt;:0. B warns at frontend.py:1752, 1 at 1753 and 2 at **3236 and 1753** on both legs. With -bb and no replacement filter all exit 1 with BytesWarning. No pattern ever runs against a mapping. The compile itself compares the keys. Python/codegen.c:6202–6226 calls PySet_Contains and PySet_Add on constants. The two keys collide and comparison warns twice under always. The front end's own duplicate check also does a linear membership test. [host.py](host.py) clears the recorder after ast.parse and compiles the AST alone, giving two BytesWarnings under both flags ([log](host.log)).

| Program | CPython | B | 1 | 2 |
|---|---|---|---|---|
| [import](new/impbytes.py), always under -b or -bb | bootstrap 491 twice | frontend 3235 twice and 1752 | 1753 | 3236 twice and 1753 |
| [exec](new/execbytes.py), always under -b | program line 4 twice | empty log, 1752 on stderr | empty log | 3236 twice and 1753 |
| same under -bb | program line 4 twice | exit 1 BytesWarning | empty log | 3236 twice and 1753 |
| [untaken](new/skipbytes.py), -b, error filter | ok | caught | ok | caught |

The last row is a control-flow regression from 1. Only the dry run reaches the match text. Its later lowering during eval("0") throws in the program at 2. B also gave caught. The narrowing in round two exposes both real and synthetic comparisons. Ignoring all BytesWarnings across the span would lose user callbacks again and would not cover the separate check on an ordinary import.

### Source audit

* In l1/frontend.py, 3221 parses the actual source with ONLY_AST. 3236 checks the full tree. The latter, fold at 366, annotation at 1156, with-template at 2153 and replacements at 3419 are guarded. The annotation exec takes code. The key literal_eval at 1752 receives a node. l1/staged.py:92–96 decodes before guarding the whole lower. Diagnostics replay and checks occur outside. No old grammar version is passed to these host compiles.
* In l1/eval1.py, 272,292,306 compile import and placeholder templates, 390 wraps prelude lowering, 438,449 and 1595,1605 build async and generator factories, 2155 builds display code and 2351 makes the type template. All are guarded. The exec and eval sites at 295,302,318,450,1606,2156,2360 use existing code. L2's translation parse and compile at eval2.py:1261–63 and typevocab.py:50 on misses are guarded. Calling the resulting code is outside.
* build.py, closed_world.py, exclusions.py and separate oracle work are outside the ordinary running launcher path. staging/scan.py, annotations.py and dryrun.py (including the saved compiler passed to diagnostics.recorded and parser_count) run separately, with their own filters or recording. staging/boot is a separate runner. The dry run can affect the available texts and diagnostics. It does not import the evaluator's temporary warnings binding.
* Direct paths from Parser/action_helpers.c, lexer and tokenizer helpers, Python/ast_preprocess.c and _PyCompile_Warn use S on this grammar. Parser/string_parser.c:47–50 has a DeprecationWarning path for feature versions below 12. Python/Python-ast.c:5278 concerns instantiating abstract AST types. I saw neither on generated evaluator inputs. [Old feature without ONLY_AST](new/feature.py) gives [SyntaxWarning] on all seven legs. [With ONLY_AST](new/featureast.py) CPython gives [DeprecationWarning] and all evaluators refuse at 70. This is a program request. Under -X dev the host sample gave the usual categories. Searching explicit warning calls alone misses the key comparison.

## Omissions and type parsing

[omit.py](omit.py) compared both ordered lists directly, in a foreign directory with raising conformance.py and pipeline package on the path. Default, -I, -P -s, -O, -X dev, -W error, environment error plus optimization, relative PYTHONPATH and a relative executable gave identical 43 unique names ([results](omit.log)). The sorted union and .py exclusion logic agree. The launcher inserts its own root for imports and reads the manifest and codec directory before program execution. The harness imports the helper under a temporary root and still asks the selected interpreter under -I. [relative](p/relative.py) prints 0 in CPython, B and 2 and FileNotFoundError in 1. Removing the extra process fixes that change of working directory.

Not universal. If startup code has already prepended the local directory to encodings.__path__, the same harness query still gives 43 and the local computation gives 13 here. This last control explicitly changes the path before the calculation. An ordinary program mutation after launcher startup is too late. Inserting a root also does not evict already loaded packages.

[cache.py](cache.py) calls typevocab directly ([log](cache.log)). The 650-digit list argument at limits 1000,640,640,0,649,650,0,640,1000 gives lengths 650,error,error,650,error,650,650,error,650 on B and 2. All errors are ValueError. 1 returns 650 throughout. Starting cold at 640 fails repeatedly then succeeds at zero. Errors consume no entries. Three ordinary successes repeated and two bad inputs repeated give three hits, seven misses and three entries on 1 and 2. After 160 more names both cap at 128. This closes A158 for changes **between** calls.

A smaller remaining race is deterministic with a compile audit hook. Begin at 640, let the hook raise the limit to unlimited during that parse, disarm it and set 640 again. The first call returns 650 on every revision. The second raises ValueError on B and returns 650 on 1 and 2. Clearing the cache restores ValueError. The key samples the limit before a reentrant parse. This is a cache defect from 1, limited here to text outside the valid vocabulary. well_formed stays false. There is no separate CPython typevocab API. The uncached pin parse provides the control.

## More checks of the context protocol

[actions](new/actions.py) uses a real finder, resetwarnings, duplicate appended filterwarnings, simplefilter, repeated warnings at lines 1,1,2, then registry probes after the span. With plain startup CPython and 2 give default 1,2, once 1, module 1, always 1,1,2, three caught errors and no ignore. B effectively gives 1,2 for each in ordinary mode, 1 loses the in-span deliveries. The reference and 2 versions go 3,6,9,12,15,18, then 20 for once both locally and globally and 21 for default. Both once dictionaries have the category pair key, the explicit one also has line keys 1 and 2. Default then has just its line-1 key. Startup error or dev shifts versions by one.

* A catch wholly inside gives [1] [with recording](new/within1.py) or end and U1 [without](new/within0.py) on CPython and 2. Plain B and 1 omit U1, aware B matches and aware 1 refuses. The crossing cases above also match on 2 when awareness is off. [record_exit](new/record_exit.py) isolates logging after exit under awareness. CPython prints 0 and shows x1. Every evaluator prints 1 without showing x1.
* [match](new/match.py) uses a filter's match method that appends an error rule then returns false. CPython catches U. B shows x1, 1 is silent, 2 shows x1. A fresh copy per warning cannot see changes **during** the same C search. The earlier helper module swap already changed this case. [synerr](new/synerr.py) shows caught versus silence on all evaluator legs for a genuine S under error.
* [copy](new/copy.py) and [task](new/task.py) save a Context or schedule a task in the finder and run it afterwards. CPython gives S or S then U. B agrees in ordinary mode and loses S in aware mode. 1 loses all, 2 matches both modes. [gen](new/gen.py) creates a generator inside and advances outside. All print 1 and give S. [shadow](new/shadow.py) still prints True for membership of the warnings variable in a saved Context on 1 and 2 against False on CPython and B. This is a new observable binding from 1 even though later warnings are delivered.
* [nested](new/nested.py) imports a clean module inside the finder before issuing U and importing the invalid escape. CPython gives U1, parser S, U2. B and 2 lose only S and 1 loses U1 too. [bodyerr](new/bodyerr.py) raises ValueError from the wrapper of the evaluator's AST compile. CPython only shows later S. All evaluator legs catch ValueError and show S, including with awareness. In contrast [escape](new/escape.py) raises in Unicode resolution. The reference exits 1 with SyntaxError and the evaluators refuse at 70. This is not a successful cleanup probe.
* [The retry sweep](retry.log) forces a profiler exception before reset to expose the recovery lines missed by an ordinary body exception. The 216 additional event-index runs include another interruption on line 96 or at its reset call. A second failure before retry can leave the wrapper bound but inactive. A raise on the return of that retry sees a restored binding. The same single-event line 89 loss occurs before this setup can run.

## Recorder and process boundary

In diagnostics.restore_recorder the dictionary snapshot restores the functions on the original module. Those functions consult a separate global in _py_warnings. Reimport can redirect it. The new call to _set_module repairs that pointer **in the recording child**. It does not repair or undo user modifications in the running process.

| Program | CPython | B | 1 | 2 |
|---|---|---|---|---|
| [gone](p/gone.py), delete and reimport | S | empty | empty | S |
| [again](new/again.py), ordinary repeat | True, S | same | same | same |
| [double](new/double.py), delete again | True, S | True only | True only | True, S |
| [both](new/both.py), evict both modules then import | True, S | same | same | same |
| [onlydefault](p/onlydefault.py), cached ignore, delete only | empty | S | empty | empty |
| [wm](new/wm.py), set _wm to None | AttributeError caught | 70 | 70 | AttributeError caught |
| [replace](new/replace.py), same with clean eval and identity check | True | 70 | 70 | True |

The -X warn_default_encoding results distinguish the library calls. [clean](p/clean.py) prints False in CPython and 2. B prints True with EncodingWarning at harness.py:131. 1 prints True with it at run.py:53. [encoding](p/encoding.py) prints 0 on CPython and 2, 0 with the harness warning on B, caught on 1. Adding -W error::EncodingWarning to the local test gives 0 True on CPython and 2, exit 1 EncodingWarning on B and 1. Plain and -I give 0 False on CPython, 1 and 2 against 0 True on B. [retry](p/retry.py) with a false executable is silent on CPython, exits 1 CalledProcessError on B and 1 and refuses at 70 on 2. Elimination of the omissions child changes which failure is seen first.

A launcher-level [startup control](startup/startup.py) wraps subprocess.run only to count the omissions handed to a cold dry run. The adjacent conformance and pipeline packages raise if imported. [fixed.py](fixed.py) gives each leg a separate staging key. With [sitecustomize](startup/sitecustomize.py) prepending the fixed single-file codec directory, CPython prints 0, B and 1 print 43 then 0, **2 prints 12 then 0**. This changes the actual dry-run input, even without an import in the test program. With no startup mutation or with -I the cold probes saw 43. The new dependency on the parent interpreter's codec path predates the first statement but follows site customization.

## Coverage and cost

I ran the HEAD tests and fixtures with each archived implementation from that archive's root, using the pin, `-m pytest -q -n 6 -p no:cacheprovider pipeline/tests/test_evaluator_warnings.py` and a fresh TMPDIR per revision. The archives keep all program staging writes in this review. [Failures by test](tests.tsv) lists every row failing anywhere. [Counts](testsummary.py) cross-check pytest progress against failure names.

| Revision | Passed | Failed |
|---|---:|---:|
| B | 37 | 82 |
| 1 | 73 | 46 |
| 2 | 119 | 0 |

B has six ModuleNotFoundError failures (reset and five interrupt tests) because quiet.py did not exist. The remaining 76 are substantive. The digit-limit test passes without caching on B, fails on 1, passes on 2. On 1 the original yield exception still passes. The profile return and reset fail there. The line-89 coverage gap is consequential even with a green suite.

* test_parser_only explicitly documents the import and main deviations. test_import_probes explains the real source warning and the fold rule but should state explicitly why the expected stderr is empty. test_audit_hook documents the L1 heading-only failure. test_factory_audit describes the extra L2 compilation but repeats that L1 expectation without its own explanation. test_observed_compiles and test_warn_caller explain extra calls and L1 coalescing. test_interrupt explicitly targets compiler-only events, though its comment overstates the positions reached. test_nested_parser, test_import_parser_error and test_dry_run_limits identify their differences. Ordinary program and option rows use the live CPython triple.
* The removed [combined program](new/original.py) still gives counts 1,2,4 on CPython and B, 1,2,3 on 1 and 2. The new split is deliberate. The A155 fallback, fold, codec, reimport, caller, rescan, skipped text and both audit paths now have representative tests. The full generated-expression sweep, matrix, order probes, exact startup list and flag grid, broken executable controls and direct omissions-list equality are absent from this module. The ordinary inherited-thread test does not guarantee that its warning waits for exit.
* Missing from these tests are a real program S or S error inside the finder, the replaced-list C cache cases, the actual after-set line, binding presence on lost-token recovery, crossing aware catches, a matcher editing the current list, unusual list iteration, the -b host warning, codec-path changes at startup, and reentrant digit-limit changes. The aware test checks a ContextVar write. It does not cover membership of the warnings variable in a saved copy.

[bench.py](bench.py) ran [clean](p/clean.py) with a warm staged artifact, one untimed sample per cell then 20 fresh pairs per leg, reversing order on successive pairs. B printed True, 2 and the reference False. Both streams and status were checked. [Measurements](bench.log) include the whole launcher. CPU includes waited children.

| Leg | B total s | 2 total s | B median ms | 2 median ms | paired median change ms | paired CPU change ms |
|---|---:|---:|---:|---:|---:|---:|
| L1 | 114.73 | 103.10 | 5849 | 5283 | −621 | −84 |
| L2 | 112.80 | 101.96 | 5623 | 4867 | −725 | −79 |

Other review processes and shared load overlapped these runs. CPU medians were 984 to 899 ms and 1164 to 1084 ms. This is a whole-revision comparison. It does not isolate a single helper's cost.

**Size judgment.** A plain context holding a one-entry list is enough for the historical fallback problem, as 1 demonstrates, and loses real callbacks. A static concatenation cannot follow simplefilter between emissions. A separate copy_context().run would isolate cleanup but also strand unrelated writes and invalidate caller tokens. C requires an actual list, ignores overridden item access and cannot consult a second list on a miss. For the passing callback and aware mutation rows I would keep the dynamic property, write forwarding, log/copy delegation and owner check. This part is close to the minimum for that approach. I would simplify the protected control flow so the set and yield are in one uninterrupted protected range and test the actual bytecode boundaries. That alone cannot distinguish the source of a warning, update C's private list pointer or preserve a catch crossing an unconditional reset. I found no smaller equivalent for the complete set of observations.

## Controls and flag grid

The callback grid includes -W error, -X dev, -X thread_inherit_context=1, -X context_aware_warnings=1 and awareness combined with error and dev. The six-action registry, balanced catches, copy, task and generator rows agree at 2 in all these settings. The aware crossing failures recur under error and dev. The nested import still loses S. An uncaught thread and main warning under error give exit 1 UserWarning with different traceback frames.

[delayed](new/delayed.py) uses an event to force the inherited thread to wait until after eval. The reference and 2 record [1,2] in all four inherited settings. B also does except with awareness, where it records [1]. 1 records nothing. Joining inside the finder is a different experiment. The original thread and copied programs [timed out](joins.log) on all seven legs with an 18-second bound. With a timed join, the reference still saw a pending thread and the evaluators saw a completed one. Scheduling makes this unsuitable as a warning oracle.

[checks.log](checks.log) compares CPython with B1, B2, round-one L1, L2, round-two L1, L2 in that order. C-7-127, C-8-33, C-9-28 gave 32,100,46 lines. The three staged sources gave 1768,153,4. All six legs agreed on these and the 29 coroutine combinations using A158's masking and uncaught-frame rules. [L1](inventory1.log) and [L2](inventory2.log) compile events between program markers show only the two actual source parses open. The rest were guarded. C-8-19 remains different. With 0 or 700 the reference gives 17 warnings and the evaluators eight. At 640 all show seven before SyntaxError (1) or refusal (70).

## A158 disposition by finding

Each line refers to the same-named source in the prior-program table unless linked separately. “Closed” refers to the reported loss, with remaining observable differences called out.

* **Closed, 1** — early and codecprime preserve the native fallback, codec module identity, default and private once state.
* **Closed, 2** — gone gives the one owed S. On [gen_prime_once](rows/gen_prime_once_default_UUSTCWE.py) the missing diagnostic returns as a staged S at 2. CPython and B give the identity S on import, 1 at neither point. Import policy still differs.
* **Closed, 1** — onlydefault stays silent. The unexpected B staging warning is gone.
* **Closed, 2** — meta, errhook, path2, sigprobe, final, collect and corowarn regain the program event lost only at 1.
* **Not closed** — leak with the line moved to 89 loses later S. It no longer loses U.
* **Closed for delivery, 2** — leak21 and leak2 restore both warning categories. Lost-token recovery can still change unbound to bound. errleak was already a passing unwinding control.
* **Closed, 2** — threadlater with inheritance, copiedlater and generator regain x1. The ordinary thread control already passed.
* **Not closed, older** — inner loses the nested parser warning under the outer guard.
* **Closed for delivery, 2** — prof, mon and wrap give one U per observed compile. CPython has one call, B and 2 have two/four, 1 has two/four but only one U. The moved trace probe gives one/two callback warnings at 2. Only the evaluator has that yield.
* **Closed, 2** — changew and built no longer expose extra compiler warnings after rebinding Warning. The helper generator warning remains outside the import policy. The stronger ign variant still gets AssertionError on every evaluator against caught on CPython.
* **Not closed, older** — where coalesces two sites at eval1.py:214 on L1. metawarn regains U at 2 but still attributes it there on L1. L2 agrees on both at 2.
* **Closed on L2, 2** — audit gets both private keys back. B used the native registry, 1 retained only after there. **Not closed on L1** — all give exit 1 with the traceback heading alone. [audit2](new/audit2.py) observes an additional L2 factory call as documented.
* **Closed, 1** — initial_float regains U, untaken and pinned regain later warnings, exception regains raised and S, onlystage and l2 regain the post-removal S on L2.
* **Closed for the synthetic fold, 1** — dup loses the extra fold and dup_error runs to ok. Both also lose CPython's real helper S by policy.
* **Not closed, older** — caught, warnlater and unused_error still refuse at 70 against SyntaxError caught, caught and done respectively.
* **Not closed, older** — main and initial_float still miss the main generator S. Error turns the reference main into SyntaxError while the evaluators continue.
* **Closed, 1** — absent no longer imports warnings on clean staging. parser keeps the warning-induced import. **Not closed** under error, where the parser refuses instead of exiting like CPython. imported retains parser S only, and still refuses instead of allowing a caught error.
* **No regression** — exactflags, stage, prime, newprime and regen preserve the startup, staged and repeated-site controls, including version and deduplication.
* **Closed, 2** — relative, extra and encoding recover. The added child and its cost disappear. **Changed** — fail and retry now reach cold dry-run refusal. child still sees FileNotFoundError.
* **Closed between calls, 2** — cache keys include the digit limit. The bounded successful-result behavior remains.
* **Partly closed** — the kept suite fills the main A158 coverage gaps, with the after-set test targeting the wrong try. The no-loss matrix claim is valid only versus 1 or after accounting for the import decision against B.

## New findings in priority order

1. **The interruption fix is incomplete and its regression test misses the live failure.** One trace or monitoring exception leaves a persistent S filter.
2. **Round two runs list-subclass code and eagerly touches a private fallback.** Both turn previously matching programs into caught exceptions.
3. **BytesWarning escapes a host compile.** With -b a dry-run-only text can change ok into caught again. An ordinary two-line match exposes the extra warning.
4. **Aware catches crossing a span lose or resurrect filters and recording.** This is older, but the second round still skips a catchable exception. Current-search mutation and missing native cache updates are additional limits.
5. **The omissions list can differ after startup path customization.** This is new at 2 and affects the dry-run input.
6. **A reentrant parse can cache a success under the wrong limit.** This persists from 1. I found no effect on a valid vocabulary type. Saved contexts also expose an extra binding from 1.

## What I did not get to

No compiled build, network or CI, full corpus, closure-mode run, or exhaustive grammar, scheduling and multi-interruption search. I did not attempt a production fix. The interpreter and on-disk library here are the only pin installation tested. A direct suspension test is synthetic because the current evaluator has no yielding with-body.
