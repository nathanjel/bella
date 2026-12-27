# A167 · Third-round evaluator verification

Local CPython 3.15.2, seed zero, fresh processes. B = 8f8783d6 (published), R2 = 4df2a79b, R3 = 21cbb9f1. R1 = 393d6e88 where needed to date a change. L1 precedes L2. A shared result means both were run. S = SyntaxWarning, U = UserWarning, Bₓ = BytesWarning. Silence and exit zero are implicit unless specified. Paths below are relative to this review or the repository. No build or network.

**Hold publication.** The 154-row no-loss claim survives. A new [context-aware program](own/control.py) outside it catches SyntaxError on both R3 legs where CPython and R2 print ok. [The counter](own/double.py) shows the invalid escape delivered twice. The single-interruption filter leak is fixed for delivery, but set-return interruption still changes an initially absent binding.

To reproduce the regression from the repository root, run [double.py](own/double.py) or substitute [control.py](own/control.py) in these commands.

```sh
export PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$PWD/val/a167/own" TMPDIR="$PWD/val/a167/tmp"
prog="$PWD/val/a167/own/double.py"
.venv/bin/python -X context_aware_warnings=1 -P -s "$prog"
for tree in B R2 R3; do
    for level in l1 l2; do
        .venv/bin/python -X context_aware_warnings=1 "val/a167/$tree/pipeline/$level/run.py" "$prog"
    done
done
```

## Protocol

I used git archive for all four trees, each with its own staging directory. [matrix.py](matrix.py) is the w110 generator with worker count adjusted, checked against w115 and the A161 program files. [review.py](review.py) runs A161's [new](new/) and [prior](p/) programs, including their literal historical line numbers. [The table](reruns.tsv) gives CPython and each leg at B, R1, R2 and R3. In TSVs an equals sign means identical status and both full streams before shortening. Other cells show status if nonzero, stdout separated by vertical bars and warning headers or error classes after a slash. A dash means no stdout. In column headings the last digit of a tree name identifies L1 or L2, so R31 is R3 on L1. U123 abbreviates three UserWarnings at x lines 1, 2 and 3. Repeated summaries can differ in traceback or echo. The comparison runs use the pin with the program directory on PYTHONPATH, bytecode writes disabled and -P -s on the reference. Historical output paths differ across trees. I use the same reference file for a given row. No comparisons depend on warning message prefixes alone.

The [75 A161 combinations](reruns.tsv) yielded 37, 33, 26 and 51 exact triples per leg on B, R1, R2 and R3. No exact R2 triple was lost in this set. These are literal source runs. Historical line numbers can miss all the live events.

## 1 · Interrupting the manager

**Delivery repaired in R3. Exact restoration still fails.** [mon89](new/mon89.py) raises ValueError on the first line after the write while importing [h](new/h.py), then issues S at x3. CPython and B show S3. R2 prints caught alone. R3 gives S3 with the literal old number because it no longer hits. [leak](new/leak.py) via tracing gives U1 S3, U1 S3, caught U1, U1 S3 in that order. Both awareness modes agree. The R2 gap was a second try after the write. R3 puts set and yield inside one try, disarming before conditional reset and again in recovery.

I read the numbered R3 source and enumerated the actual events before choosing each index. Normal line events are 94, 95, 96, 97, 98, 99, 100, 102, 104, 105. The C pairs are get at 94, set at 99, get at 104 and reset at 105. Monitoring also reports construction at 95. Byte offsets are 42, 64, 116, 192, 244 on this pin. A throwing body adds the outer handler. [interrupt.py](interrupt.py) and [sweep.py](sweep.py) adapt A161's direct test, targeting the actual wrapped code object, one position per interpreter. I tested normal return and KeyError, with and without a recorder, with both awareness settings. The test checks propagation, binding identity including absence, module and effective filter identity and contents, and delivery of S9 on stderr or in the recorder. B and CPython have no such manager.

| Direct single interruption | normal | throwing | lost S | changed binding |
|---|---:|---:|---:|---:|
| R1 | 120 | 124 | 64 | 64 |
| R2 | 176 | 220 | 16 | 28 |
| R3 | 200 | 252 | 0 | 12 |

[Event log](sweep.log) and [counts](count.py). R3 propagated all 452 interruptions and preserved both lists. At the C return from set, the variable is already written and Python has no token yet. The profiler and monitoring each exposed this six times. R3 leaves None bound in eight trials and the global context in four. An existing aware recorder is restored by identity. This also happened in R2. The separate lost and retry routes force a profile failure at set return or before reset to reach the recovery lines. Their 196 and 248 index trials include events preceding the forced failure and disabled profiler events. Respectively 64 and 52 leave an inactive wrapper, none lose S. These are additional stress cases, excluded from the single-interruption counts.

[Profile reduction](p/leak2.py) raises on the return from set. CPython and B give U1, R1 caught alone, R2 and R3 caught U1. The [binding check](own/events.py) also compares membership before and after the interruption.

[Retargeted sources](moved/) and [results](moved.tsv) use after-set and yield 100 and reset 105. The CPython, B and R2 legs have no event at these new sites. For leak, errleak and leak21 they give U1 S3 and R3 prints caught plus U1 S3. For mon89 they give S3 and R3 prints caught plus S3. These agree with the direct manager sweep in both modes.

The retargeted trace observer adds one trace and U1 on L1 or two on L2 to the U2 S3 seen on CPython, B and R2. [The actual launcher sweep](real.py) uses [events](own/events.py) with and without awareness. For every event on a clean import I repeated the import in a fresh process, raising ValueError at just that index. [Log](real.log) includes discovery runs at index zero. Each mode gave 10 line, 8 profile and 20 monitoring positions on L1 and twice those on L2 because it ran two spans. All 228 printed caught and showed S3. Exactly 12 changed absent to present, the profile and monitoring returns from set in each span. No other position changed identity.

[Smallest binding probe](own/presence.py) and [results](presence.tsv). CPython goes False to False with NoneType and S3. B does the same in plain mode, True to True with _GlobalContext and S3 in aware mode. R1 goes False to caught to True with SimpleNamespace and loses S3. R2 and R3 go False to caught to True with NoneType in plain mode or _GlobalContext in aware mode, both delivering S3.

## 2 · Filter subclasses and missing export

**Closed in R3.** [iterate](new/iterate.py) assigns a list subclass whose iterator raises ValueError to warnings.filters and prints the result of eval of a literal identity. CPython, B, R1 and R3 print True with S at string line 1. R2 prints ValueError alone. [missing](new/missing.py) deletes only the accelerator's filters attribute and has the same split with AttributeError. [iterhook](new/iterhook.py) emits U1 in a Unicode finder with the same subclass. CPython and B show U1, R1 is silent, R2 refuses with 70, R3 shows U1. Base list concatenation reads the slots directly and the fallback is evaluated only on AttributeError.

## 3 · BytesWarning from a mapping pattern

**The extra R2 host warning is closed in R3.** [The two-line case](new/mainbytes.py) matches zero against a mapping pattern containing "a" and b"a". At -b CPython gives one Bₓ at sys line 0, B at frontend 1752, R1 at 1753, R2 at 3236 and 1753, R3 at 1753. At -bb all exit 1 BytesWarning with different frames. The check at 1753 compares keys separately. The module-specific ignore suppresses the warning from the host compile at 3236. [skipbytes](new/skipbytes.py) promotes Bₓ to an error and puts the pattern only in an untaken dry-run text. At both flags CPython, R1 and R3 print ok, B and R2 print caught.

| Program | CPython | B | R1 | R2 | R3 |
|---|---|---|---|---|---|
| [import](new/impbytes.py), either flag | bootstrap 491 twice | 3235 twice, 1752 | 1753 | 3236 twice, 1753 | 1753 |
| [exec](new/execbytes.py), -b | program 4 twice | [] plus stderr 1752 | [] | 3236 twice, 1753 | [] |
| exec, -bb | program 4 twice | exit 1 BytesWarning | [] | 3236 twice, 1753 | [] |
| [caught import](new/byteserr.py), -b | bootstrap 491 | 3235, 1752 | 1753 | 3236, 1753 | 1753 |
| caught import, -bb | BytesWarning | BytesWarning | BytesWarning | BytesWarning | BytesWarning |

Numbers alone are frontend lines. Both legs agree. The missing program diagnostics and attribution differences are older. The kept callback test confirms an explicit program Bₓ still reaches its recorder.

## 4 · Context-aware catches

**The original crossing rows close in R3. A nearby case now changes control flow.** With -X context_aware_warnings=1, the [minimal entry](new/enter_min.py) opens a catch in a Unicode finder and promotes U to an error. [Minimal exit](new/exit_min.py) closes one there. Conditional reset on context identity preserves the program's replacement. All cells below apply to both evaluators.

| Aware case | CPython | B | R1 | R2 | R3 |
|---|---|---|---|---|---|
| enter_min | caught | U3 | 70 | U3 | caught |
| exit_min | U3 | caught | caught | caught | U3 |
| [enter1](new/enter1.py) | [1,2,3] | [1,2] | 70 | [1,2] | [1,2,3] |
| [enter0](new/enter0.py) | end U123 | end U12 | 70 | end U12 | end U123 |
| [exit1](new/exit1.py) | [1] | [1,3,4] | [3,4] | [1,3,4] | [1] |
| [exit0](new/exit0.py) | end U1 | end U134 | end U34 | end U134 | end U1 |

### A new R3 regression on both legs

[double.py](own/double.py) is the smallest counting case. Run with context awareness enabled. The finder starts a recording catch with an always filter while decoding the named escape. The same text then contains an invalid escape.

```python
import sys, warnings as w
w.simplefilter("ignore", SyntaxWarning)
box = w.catch_warnings(record=True)
logs = []
class F:
    def find_spec(self, name, *args):
        if name == "unicodedata":
            logs.append(box.__enter__())
            w.simplefilter("always")
sys.meta_path.insert(0, F())
exec(r"v='\N{SPACE}\q'")
box.__exit__(None, None, None)
print(len(logs[0]))
```

[Counts](reduce.tsv) are **1** on CPython, B and R2, refusal 70 on R1 and **2** on R3. Without awareness all print 1. [origin](own/origin.py) replaces recording with a stack sampler. [Observed frames](origin.tsv) for S1 are none of the selected frames on CPython, ordinary stderr on B, 70 on R1, `_lower` on R2, then **`_lower` and `replay` via `before_text`** on R3. In l1/staged.py lines 89–97, lower runs inside the guard. frontend.py lines 3503 and 3221 perform the AST-only compile. staged.py line 126 later calls before_text. The catch replaces the guard before the host parser finishes. R2's reset incidentally hid the replay under the outer ignore filter. R3 correctly preserves the catch but now delivers both. This is a staged program warning, outside the imported-module decision.

[control](own/control.py) makes the first showwarning install an error rule for S. [Output](follow.tsv) is ok on CPython, ok with S1 on B, refusal 70 on R1, ok on R2 and **caught SyntaxError on R3** (stdout caught). The first delivery changes the second one into an exception. With an ignore rule instead, [once](own/once.py) prints shown once on CPython, R2 and R3. B shows S1 and R1 refuses. The fix needs to preserve the catch while keeping the host parse from delivering the program diagnostic early.

[record_exit](new/record_exit.py) gives 0 and U1 on aware CPython and R3, 1 and silence on B, R1 and R2. [primed_filters](p/primed_filters.py) gives prime then hook on CPython, prime then U1 on B, R2 and R3, prime alone on R1. The latter is a remaining C cache limit, alongside firstprime and match below. A genuine [same-category callback](p/samecat.py) still loses S1 on every evaluator and [inner](p/inner.py) still loses the nested import's parser S. CPython gives lookup, parser S and U2 on inner. All evaluator legs give lookup and U2.

## 5 · Startup codec path

**Closed in R3.** [sitecustomize](startup/sitecustomize.py) prepends a single-file directory to encodings.__path__. [startup](startup/startup.py) wraps subprocess.run to count the omissions supplied at the first eval of zero. I used [A161's cold driver](fixed.py), distinct staging keys per leg. [Outputs](fixed.tsv) are 0 on CPython, 43 then 0 on B and R1, 12 then 0 on R2, 43 then 0 on R3. The extra count belongs to the instrumentation. R2 moved the computation into the parent and looked at the first search path entry. R3 lists the directory of the installed package file. The kept test also compares the ordered names.

## 6 · Reentrant digit limit

**Cache regression closed in R3.** A161's [cache.py](cache.py) directly imports typevocab. A compile audit hook relaxes the limit from 640 to unlimited during the first parse of list enclosing 650 nines. Disarm, restore 640 and parse again. [B](B.cache) and [R3](R3.cache) return 650, ValueError, then ValueError after clearing where possible. [R1](R1.cache) and [R2](R2.cache) give 650, 650, ValueError. R2's sampled limit fixes changes between calls only. All return false from `well_formed` for this input. R3 still has three hits and seven misses on the short repeated sample, capped at 128 after 160 further names.

For an actual launcher comparison, [digit](digits/digit.py) uses a [one-shot startup hook](digits/sitecustomize.py) and imports each tree's parser. The reference uses B's uncached implementation because CPython has no such API. [Results](digit.tsv) are 650 then ValueError on CPython, B and R3, 650 twice on R1 and R2. [Raw ast control](digits/ref.py) gives 650 then SyntaxError, which parse maps to ValueError. R3 bypasses caching beyond 320 characters. Even 320 hex digits convert to fewer than 640 decimal digits. The limit cannot affect the ordinary short string key by this route.

## The 154 rows

[Fresh results](matrix.tsv) · [comparison](checkmatrix.py) · [counts](counts.log) · [losses](loss.tsv) · [programs](rows/). The generator matches A155 and A158 apart from work order and concurrency. The 1,078 primary cells are one fresh process per row and leg, SHA-256 over the representation of status and both complete streams, before any shortening. Non-equal cells show the first differing stdout line, err for differing warning headers, a different status or raw for a difference omitted from the summary.

| Exact of 154 | B | R2 | R3 | lost from B | lost from R2 |
|---|---:|---:|---:|---:|---:|
| L1 | 29 | 38 | 38 | 6 | 0 |
| L2 | 66 | 112 | 112 | 9 | 0 |

**Both claims hold within this matrix.** Refusals per leg were 9, 7, 7. No R2 exact row changed. Among already inexact rows 81 L1 and one L2 raw results differ between R2 and R3, with no change in displayed snapshots or warning summaries. I [reran those 82](pathcheck.py) and rehashed each result twice. [Every raw repeat](pathcheck.log) matched its R3 digest, then matched the R2 digest after replacing just the archive root in both streams. This check is separate from exact scoring.

The 15 losses span 11 sources. Both legs lose call, fn and fold held-rec SUT plus dual held always to ignore. Only L1 loses gen post always and once. Only L2 loses gen and dual held-rec CTWES, dual always to default and once to always or default. The once case moves the identity diagnostic to the later eval. The original published behavior is documented in RL-1567, the parser-only import decision in RL-1570.

I checked the attribution separately. I reran the original main files on CPython with [alternate helper files](variants/) on PYTHONPATH. Only the unused generator-warning expression was replaced, leaving the dual helper's parser warning and line intact. After mapping that helper directory back to the original, every lost leg matched the complete new reference including registry state. R2 and R3 also have identical full digests on all those legs. These extra controls do not enter the exact counts.

[Onset](onset.log) gives R1 equals reference, R1 equals R3, and R1 equals R3 after shortening. All 15 losses already occur in R1 with identical full output to R3.

## What the pin reads from quiet.py

I used Python/_warnings.c in the supplied 3.15.2 source and Lib/_py_warnings.py from the installed pin, absent from the partial source tree. C line numbers and Lib line numbers below refer to those files. In particular, even with context awareness disabled the accelerator consults its variable. The Python helpers then use the global context.

**`_ContextFilters.__init__`** (25). C 318–338 requires a list and 467–473 uses raw slots. Base list addition gives C the private ignore entries followed by the program's actual entries without subclass iteration or reflected addition. It is a snapshot. The list retained for writes belongs to the program. C compares a plain string pattern exactly (176–195), so the conditional BytesWarning rule names just pipeline.l1.frontend. The SyntaxWarning rule has no such qualifier.

**`remove`** (29). Lib 322–329 removes an existing equal tuple before a front insertion and handles ValueError. Delegation reaches the actual program list and its override, as the Python helper should. C does not call remove.

**`insert`** (32). Lib 330 inserts at program index zero after removal. The private prefix is absent from that list. The next warning sees the change and Lib 334 handles the version increment.

**`__contains__`** (35). Lib 332 tests for duplicates when appending. It sees only the program's entries, so a private ignore cannot prevent a program insertion.

**`append`** (38). Lib 333 appends to the program's own list, preserving order and subclass behavior. A search already in C over the copy cannot see that append, unlike the pin's repeated size check on the live list.

**`__delitem__`** (41). Lib 340 deletes the full slice on reset. It clears the program list and Lib 341 advances the version. The next owner lookup still adds the private prefix.

**`_CompileContext.__init__`** (46). C 303–315 retrieves only the binding. Nested wrappers keep the underlying program context and record the owner thread. The compiler binding itself is visible to copy_context. [shadow](new/shadow.py) prints False on CPython, False on B in plain mode and True on B in aware mode, True on both legs at R1 through R3 in both modes.

**`_filters`** (51). C 551–590 searches a non-None context list alone and goes straight to defaultaction on a miss. It checks a line registry before the search (around 845), and consults once state separately. The wrapper obtains the prior context's list or the current module list, returning it directly on other threads or after disarm. Invalid non-lists reach C's validation. During an active search the copy can miss edits, as in [match](new/match.py), caught on CPython, U1 on B, R2 and R3, silence on R1. When the module is absent the accelerator export can differ from C's cached pointer (343–361). Looking up the module here also bypasses C's pointer update. [firstprime](new/firstprime.py) gives hook then after on CPython, U1 U2 on B, U2 on R1, hook then U2 on R2 and R3. Those limits survive.

**`log`** (71). Lib 89–95 and 133–136 check whether the active log is non-None. The previous context supplies the actual log, including an empty one. No prior context means no aware recording. In ordinary mode catch_warnings replaces the display implementation instead (707–719).

**`_record_warning`** (75). Lib 135–136 invokes this after the log check. Delegating to the previous context appends the original message to the program log as in Lib 63–64.

**`copy`** (78). Lib 103–108 and 703–715 copy the current context on aware entry, sharing any existing log and slicing the filters (57–61). The program context or the pin's global context is copied without the ignore entries. This is correct for the catch. Its new binding also removes protection from the rest of that same host compile, as double.py demonstrates.

**`quiet_compile`** (87). Lib 732 writes the saved context on exit. Conditional reset preserves such writes, and disarm removes suppression from copies, including those restored after a span. The wrapper itself need not disappear. No filter version increment comes from set/reset. A lost token cannot restore absence using a new set. [Additional profiler trials](recovery.log) use [monitoring](recovery.py) to force the initial failure so profiling remains enabled on the rare get, retry reset and recovery set calls and returns. All 16 deliver S9, and only the two returns from retry reset restore absence.

## Independent probes beyond the counting regression

1. **Crossing catch.** [late](own/late.py) records U5 and then emits S6 after leaving the catch. Aware CPython and R3 give [5] and S6, B gives [] and U5, R1 refuses at 70, R2 gives [] and U5 S6. [cross](own/cross.py) adds the invalid escape. CPython records S at [2,5], R3 at [2,2,5], both showing S6. B records [2] and shows S2 S5, R2 records [2] and shows S2 S5 S6, R1 shows S2 and refuses. See [extra](extra.tsv).
2. **Thread during the span.** [worker](own/worker.py) passes a copied context to a thread started in the finder. Its event completed before the finder returned on all legs. The worker emits S1, the parent S2. With awareness CPython, R2 and R3 print True and [1,2], B and R1 print True and [2]. The owner check works here.
3. **Foreign close.** [close](own/close.py) advances a program generator in the finder and closes it from a saved copy after the span. Aware CPython, R2 and R3 record [1,2], B and R1 [2]. [Direct suspension](foreign.py) also puts the manager itself across a yield. With a copied Context, R1 through R3 all raise ValueError on close and retain the binding. R1 loses S3, R2 and R3 deliver it. With an empty Context R3 avoids ValueError and delivers S3 but the original binding remains. The copied case passes the identity check despite using the wrong Context for the token. [Control](foreign.log) uses nullcontext for CPython and B, both restored with S3. No actual evaluator with-body here suspends.
4. **Dictionary display.** [Main](own/dict_main.py), [import](own/dict_imp.py) and [exec](own/dict_exec.py) use {"a": 0, b"a": 1} under an always recorder with -b and -bb. On both flags CPython and all L2s record one Bₓ at program line 4, helper line 1 or string line 1 respectively. All L1s record one at the generated bella display line 1. This predates R1.
5. **Set display.** [Main](own/set_main.py), [import](own/set_imp.py) and [exec](own/set_exec.py) use {"a", b"a"} in the same grid. The CPython and L2 results follow the dictionary case. L1 gives eval1.py line 1768 on B or 1775 subsequently. A third constant changes when the comparison occurs.

[Startup-filter controls](plain.tsv) use no recorder, trying import and exec separately. For both two-item displays -b gives ok plus a warning at the same respective locations as above, -bb prints caught on all legs. The bare [dictionary](own/h_dict.py) and [set](own/h_set.py) under -bb exit 1 BytesWarning on every leg. The three-item helper and exec controls also print caught on all legs at -bb.

### Folding a three-item set

The [one-line case](own/h_triple.py) is `v = {"a", b"a", 1}`. With -b CPython shows one Bₓ at sys line 0. Both B legs show frontend 444 then the respective evaluator's frozenset construction (1766 or 133). R1 and R3 show frontend 443 then 1773 or 133. R2 adds frontend 3236 first. Under -bb all exit 1 with BytesWarning. Frontend 443 is share_frozen, outside check_compile. The evaluator rebuilds the folded set at execution.

Under the recorder, [main](own/triple_main.py) has an empty log on CPython under -b, one evaluator record on all other legs and the same earlier frontend stderr. With -bb all exit 1 before recording. [Import](own/triple_imp.py) under either flag gives one bootstrap record on CPython, three records on B and R2, two on R1 and R3, at the same sites as the plain case. [Exec](own/triple_exec.py) gives one record at program line 4 on CPython. R3 and R1 give staged.py 70 and the evaluator construction, R2 also gives 3236 and 443. B under -b gives staged.py 92 and the evaluator construction plus 444 on stderr, under -bb exit 1 BytesWarning. [Hidden](own/hidden.py) with this display only in a dry-run text prints ok on CPython and caught on all evaluator legs under both flags. The artifact is unmarshalled before guarded lowering. This loss predates the repair.

[folded](own/folded.py) changes the filter to error before building the three-item set. Under -b CPython warns before execution and prints ok. Both evaluator legs at every revision print caught, with frontend 444 on B, 443 on R1 and R3, and 3236 then 443 on R2. With -bb all exit 1 BytesWarning. This older difference affects control flow without a staging call.

## Kept coverage

I ran HEAD's module and its entire fixture directory in the R3 archive first, then copied those two test inputs into the R2 and B archives. Each run used the pin from the archive root with `-m pytest -q -n 6 -p no:cacheprovider pipeline/tests/test_evaluator_warnings.py` and its own new TMPDIR. [Driver](tests.sh), [exit codes](tests.status), [R3](R3.tests), [R2](R2.tests), [B](B.tests). The project already adds -q. I counted progress markers and checked failure names independently.

R3 passes 151. R2 passes 128 and fails 23. The 23 separate cleanly by finding.

| A161 | Kept test and R2 failures | Gaps |
|---|---|---|
| 1 | test_interrupt_compiler_only_events, leak, monitor_set and saved_interrupt in both modes (6) | leak2 checks delivery after set return but never binding presence. No full event sweep. |
| 2 | test_filter_lookup_and_crossing_catches, iterate, iterhook and missing in both modes (6) | No private cache or live-search mutation check. |
| 3 | test_bytes_warning, two key pairs times two flags (4) | test_bytes_callback protects the program callback. No display, artifact load or ordinary mapping counts. |
| 4 | test_filter_lookup_and_crossing_catches, aware enter_min, exit_min, enter1 and exit1 (4) | Missing the same-text parser warning after entry. |
| 5 | test_codec_path (1) | Checks ordered list in a cold child launch. |
| 6 | test_digit_reentry, read and unparse (2) | No assertion on saved context membership. |

**Yes, two expectations need a local explanation.** test_factory_audit (85) documents L2's extra factory, but silently expects exit 1 and a traceback heading alone for L1. Only test_audit_hook explains L1's recursion. test_import_probes (135) says real source warns once and the fold probe must allow import. It expects no stderr at all from the evaluators without saying the helper's real generator warning is intentionally omitted. test_parser_only explains the policy elsewhere. The remaining special expectations name or explain the differing events, line attribution, refusal or missing diagnostic. All six primary findings have kept rows. They do not establish the stronger restoration claim.

[Failures by name](tests.tsv). B passes 48 and fails 103. Of the 103, 14 interruption cases and test_reset_on_error import pipeline.quiet, absent in B, so 15 are ModuleNotFoundError before exercising the implementation. B passes codec_path and the two digit reentry tests, as expected from the isolated query and lack of cache.

## Cost

[bench.py](bench.py) · [per-process samples](bench.log). I timed a fresh launcher including waited children, user plus system CPU from RUSAGE_CHILDREN in a serial driver. The log gives CPU then elapsed milliseconds. I excluded warmups (index −1), alternated B and R3 within each pair and reversed the first revision for successive pairs. [The small program](own/small.py) prints eval of 1+1. All 80 measured processes produced 2 and matched CPython on both streams and status. Other work was running on the host.

| 20 samples per cell | B CPU total s | R3 CPU total s | B median ms | R3 median ms | paired median change ms |
|---|---:|---:|---:|---:|---:|
| L1 | 14.084 | 12.546 | 707.1 | 631.3 | −74.7 |
| L2 | 23.256 | 21.834 | 1165.4 | 1090.1 | −72.2 |

**Typed L2 passes the 10% limit.** I used the same archived C-3-95_a_name_gone_and_a_nested_check.py for each launcher with BELLA_CHECK_TYPES=1. Each process, including warmups, matched the reference's 15 lines, empty stderr and exit zero. The first comparison measured three pairs. I separately measured two pairs against R2 to check the change to the cache in this round.

| Comparison | earlier median CPU s | R3 median CPU s | change |
|---|---:|---:|---:|
| B to R3 | 64.771 | 16.043 | −75.2% |
| R2 to R3 | 16.030 | 15.876 | −1.0% |

These are whole-process observations on this case. The largest R3 time in the second comparison was 16.059 s and the smallest R2 time was 15.946 s. Even that comparison is within 1%. The small sample cannot establish a general speedup.

## A161 disposition

1. **Not closed under the requested restoration check.** R3 fixes the persistent filter. A set-return exception still leaves a formerly absent binding present.
2. **Closed in R3.** Neither subclass iteration nor the eager private fallback changes the program now.
3. **Closed in R3 for the reported host compile.** The extra mapping warning and dry-run-only exception disappear. Older program diagnostic differences remain.
4. **Closed in R3 for the original crossing rows.** The related live-search and native-cache differences remain open. The new duplicate below prevents a general closure claim.
5. **Closed in R3.** The customized codec search path no longer changes the cold omissions list.
6. **Closed in R3 for reentrant parsing.** A second parse rejects the over-limit input. The separate extra binding in a saved context persists from R1 in plain mode.

## New findings in priority order

1. **R3 regression on both legs.** With aware catch entry in the Unicode finder, [one invalid escape is recorded twice](own/double.py). A [first-warning filter change](own/control.py) turns ok into caught. The first warning escapes during lowering and the second comes from replay. The 154 rows and the kept tests miss this.
2. **Older control-flow difference on both legs.** [A three-item set](own/folded.py) can raise a catchable BytesWarning under -b after the reference already warned at compile time. The [staged variant](own/hidden.py) also fails before execution. Two-item dict and set displays retain an older L1 location difference.
3. **Direct manager limitation.** [Closing in a copy](foreign.py) still raises ValueError on R3 even though closing in an empty context no longer raises. Both leave the original binding. I found no yielding evaluator span, and the program-generator case passed.

## What I did not get to

I did not exhaust arbitrary repeated interruptions, thread schedules or other host compile inputs. The foreign-close manager test is synthetic. I tested this local pin and the two program-mode launchers. No closure-mode or full corpus run, compiled build, remote CI, network or production changes.
