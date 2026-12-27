# A158 · Evaluator warning review

**I would hold this repair.** It fixes the stale native warning caches. No previously matching matrix row regressed beyond the decided import policy. But a program's import hook can now lose an exception while CPython resolves a Unicode name in a staged string. Both HEAD evaluators handled that exception correctly. See [the reduction](p/errhook.py), section 3 and the callback table in section 5.

[Final comparison](matrix.tsv) · [Independent classification](independent.tsv) · [Programs](p/) · [Priority order](#findings-in-priority-order)

I tested the Python launchers under CPython 3.15.2. Parent means 36bc61cd, HEAD means 8f8783d6 and tree means the uncommitted repair. Each matrix leg and program comparison uses a new interpreter. The comparison includes exit status and separate output streams.

## 1. The native fallback repair works on the reduced losses

In the tables below, a single cell per revision means L1 and L2 independently gave that result. I show warning category, file and line or a short identifier, omitting source echoes. Empty means status zero with neither output stream. The linked sources under [p](p/) are the reproductions.

```python
import _warnings
_warnings.warn_explicit("lost", SyntaxWarning, "x", 1)
```

[early.py](p/early.py) gives SyntaxWarning at x line 1 in CPython and both repaired evaluators. HEAD is silent on both. The launcher's literal call placeholder no longer installs its ignore list in the accelerator. In Python/_warnings.c lines 541–589, the first match on the context list bypasses the module lookup and cache assignment at 343–362. Ignore also bypasses the separate default and once lookups. The repair never needs to put a module back to achieve this.

A stronger check is [codecprime.py](p/codecprime.py). Set a private once registry for UserWarning, default ignore, prime with inner and warm, register a codec search that tests module identity and warns again, execute the bytes and check both caches after removal. CPython and tree print True, show UserWarning at a lines 0 and 4 and keep both keys in the private registry at version 1, native empty. Both HEAD legs print False, show 0,1,2,3,4 (2 and 3 RuntimeWarning), and leave only inner privately and both keys natively. Decoding before the quiet span and eliminating the swap both matter.

## 2. A lost staged diagnostic survives this change

```python
import warnings, sys
del sys.modules["warnings"]
import warnings
eval("1 is 1")
```

[gone.py](p/gone.py) gives one SyntaxWarning at &lt;string&gt; line 1 in CPython. HEAD and tree are silent on both legs. The subprocess recorder restores the module dictionary in staging/diagnostics.py but the second import redirected _py_warnings._wm. Replay cannot supply an absent record. In contrast [onlydefault.py](p/onlydefault.py) primes default ignore, deletes warnings and evaluates the same text without reimporting. CPython and tree are silent while both HEAD legs show SyntaxWarning. Isolating the harness avoids the implicit fresh module at first staging.

## 3. New on both legs — a real import hook loses its warning

[meta.py](p/meta.py) needs no audit hook, thread, inspection of compiler frames or access to a private variable.

```python
import sys, warnings
class Finder:
    def find_spec(self,name,*args):
        if name=="unicodedata":
            print("lookup")
            warnings.warn_explicit("hook", UserWarning,"x",1)
sys.meta_path.insert(0,Finder())
eval(r"'\N{SPACE}'")
warnings.warn_explicit("after", UserWarning,"x",2)
```

All five print lookup once. CPython and both HEAD legs show UserWarning x lines 1 and 2. Both repaired legs give only 2. The Unicode name escape makes the parser import unicodedata. Moving source_text out protects decoding the bytes but the subsequent lower still runs Python under ignore-all. HEAD's outer guard ignores SyntaxWarning only. This is a real program callback with a corresponding CPython event. No subsequent cache corruption is necessary.

## 4. New on both legs — a trace exception can leave ignore-all installed

[leak.py](p/leak.py), with h.py containing just `x = 0`, targets the unprotected line after the set. [leak21.py](p/leak21.py) targets the reset itself.

```python
import sys, warnings
def trace(frame,event,arg):
    if event=="line" and frame.f_code.co_name=="quiet_compile" and frame.f_lineno==18:
        raise ValueError
    return trace
sys.settrace(trace)
try:
    import h
except ValueError:
    print("caught")
sys.settrace(None)
warnings.warn_explicit("after",UserWarning,"x",1)
```

CPython and both HEAD legs show UserWarning x line 1. Tree L1 and L2 print caught, then silence, on **both** variants. This is deliberate interruption at a compiler line. It proves a persistent failure distinct from a warning issued inside the span. At quiet.py:18 the token exists outside the protected body. At 21 the trace exception preempts cleanup. A finally around the yield covers ordinary compile errors only.

[leak2.py](p/leak2.py) raises on the profiler's c_return from set, without line numbers, with the same loss. In [errleak.py](p/errleak.py) the exception instead lands at the protected yield, line 19. Tree prints caught **and** gives the warning. CPython and HEAD give the warning alone in all three controls.

## 5. More program code inside the span

These are controlled variations of section 3. See [more2](more2.log), [more3](more3.log), [second](second.log) and [last](last.log). The finder synchronizes each event with the parser so the same event occurs in CPython. Each prints lookup once. In the first rows x1 and x2 mean UserWarning at x lines 1 and 2. Links give the complete small programs.

| Change to the finder | CPython | HEAD L1 and L2 | Tree L1 and L2 |
|---|---|---|---|
| [error filter, catch UserWarning](p/errhook.py) | caught | caught | no caught |
| [path hook on a fresh path entry instead](p/path2.py) | x1 x2 | x1 x2 | x2 |
| [signal.raise_signal and handler](p/sigprobe.py) | x1 x2 | x1 x2 | x2 |
| [release T whose __del__ warns](p/final.py) | x1 x2 | x1 x2 | x2 |
| [gc.collect with start callback](p/collect.py) | x1 x2 | x1 x2 | x2 |
| [discard f() from async def f](p/corowarn.py) | RuntimeWarning line 7, hint, x2 | same | x2 |
| [import h_parser containing an invalid escape](p/inner.py) | SyntaxWarning line 1, x2 | x2 | x2 |
| [start a thread, join after eval](p/threadlater.py) | x1 x2 | x1 x2 | x1 x2 |
| same with -X thread_inherit_context=1 | x1 x2 | x1 x2 | x2 |
| [pass copy_context explicitly](p/copiedlater.py) | x1 x2 | x1 x2 | x2 |

The nested import shows an older loss even of the parser warning owed under RL-1570. Its own _parse is outside its local guard but still inside the outer one. A copied context keeps the private filter after the caller resets its token. The thread itself never resets the caller's token. Joining in the finder can block import progress, so the measurements above join outside it.

[prof.py](p/prof.py) counts C calls of compile during `import h` and issues x1 on each. [mon.py](p/mon.py) uses sys.monitoring CALL. Both give the following counts, plus a visible x2 on all legs. [wrap.py](p/wrap.py) interposes on builtins.compile with the same counts, omitting x2.

| Calls / x1 warnings | CPython | HEAD L1 | HEAD L2 | Tree L1 | Tree L2 |
|---|---|---|---|---|---|
| Each mechanism | 1/1 | 2/2 | 4/4 | 2/1 | 4/1 |

These extra calls belong to the evaluator. Only the original parse is visible through warnings on the tree. [trace.py](p/trace.py) traces the yield line. CPython and HEAD give x2 only. Tree prints trace once on L1 and twice on L2 and gives x2 only. Unlike the genuine Unicode lookup, those extra trace events have no CPython counterpart.

## 6. Rebinding a builtin defeats the guard itself

[changew.py](p/changew.py) is the whole trigger.

```python
import builtins, warnings
builtins.Warning=UserWarning
eval("1 is 1")
```

CPython and HEAD L1/L2 give one SyntaxWarning at &lt;string&gt; line 1. Tree L1 gives two and tree L2 three. The category in quiet.py:17 is looked up afresh for each entry. UserWarning does not cover SyntaxWarning. This reopens both the original check and generated translation. Capture the original category at compiler import. [built.py](p/built.py) substitutes `import h_sub` for eval. CPython gives h_sub.py line 1. Both HEAD legs and tree L1 give h_sub.py then &lt;fold&gt;. Tree L2 adds another h_sub.py. This tests mutation of builtins, outside ordinary typed program use.

## 7. The 154 programs

[Independent labels](independent.tsv) were written before opening W108's table. [matrix.py](matrix.py) uses A155's identical row sources and helper directory copied here, seed 0, bytecode writes disabled for measured interpreters, that directory on PYTHONPATH, -P -s on the reference. Each of the 1,078 runs was a new process. [out](out/) holds a digest of status and both complete text streams before display shortening, snapshots and warning headers. [examine.py](examine.py), [classes.py](classes.py) and [cross.py](cross.py) inspect, label and join by name. Parent and HEAD came from git archive, tree from the working files. The only HEAD overlays for pytest were test inputs.

| Per 154 | Exact L1 | Exact L2 | Exit 70 L1 | Exit 70 L2 |
|---|---:|---:|---:|---:|
| Parent | 0 | 0 | 7 | 7 |
| HEAD | 29 | 66 | 9 | 9 |
| Tree | 31 | 75 | 7 | 7 |

The proposed regression check against parent is vacuous for complete rows. All 308 parent results differ. Even against HEAD, all six L1 and nine L2 lost matches are solely the agreed import rule. The 308 exact / differing verdicts on each revision agree with W108. This says nothing about callbacks outside the matrix.

Overlapping repaired classes follow. Frame is the old L1 caller location (94), main the missing main code-generator warning (5 per leg), import the decided suppression including once and error effects (30 each). Dry is a missing staged record (50 directly visible each, 51 including the masked case below). Import-error is refusal on parser SyntaxError (2 each), rescan a dry-run parse with a later error filter (1 each), unstaged a dry-run-only warning skipping a later text (4 each). The row labels distinguish combinations.

The only classification delta was gen_prime_once_default_UUSTCWE on both legs. I initially marked import and on L1 also frame. W108 adds recorder. CPython emits the identity warning at import and suppresses the identical eval warning through once. Tree lacks the import key and gives no eval warning either. The binary has **zero** diagnostics. In [control.py](control.py) restoring warnings._set_module(warnings) in a separate scratch recorder gives one eval entry and both legs now show the &lt;string&gt; warning. It also restores [gone.py](p/gone.py) on both. I accept W108's extra class as a masked defect. The independent TSV retains my initial labels. All 616 parent and HEAD checkpoint entries also match the implementer’s table.

### Reductions for the classes and repaired losses

| Program and change | CPython | HEAD L1 | HEAD L2 | Tree L1 and L2 |
|---|---|---|---|---|
| [where](p/where.py), record two warn calls | 3,4 version 1 | eval1.py 214 once, v1 | same as CPython | L1 still 214, L2 still 3,4 |
| [initial_float](p/initial_float.py), literal identity then explicit warning | Syntax then User | empty | empty | User only |
| [dup](p/dup.py), record import of function returning None[0] | h_sub.py | h_sub.py, &lt;fold&gt; | same as L1 | empty list |
| [dup_error](p/dup_error.py), error only for fold | h_sub.py, ok | 70 | 70 | ok |
| [caught](p/caught.py), import invalid escape under error | SyntaxError caught | 70 | 70 | 70 |
| [warnlater](p/warnlater.py), ignore at import then error | caught | 70 | 70 | 70 |
| [unused_error](p/unused_error.py), dry-only errored text | done | 70 | 70 | 70 |
| [untaken](p/untaken.py), dry-only identity then remove module | User x1 | empty | empty | User x1 |
| [pinned](p/pinned.py), block reimport then warn and eval | User x1, Syntax | empty | empty | same as CPython |
| [exception](p/exception.py), error on User | raised, Syntax | empty | empty | same as CPython |
| [onlystage](p/onlystage.py), folded identity then deletion | Syntax x2 | same | empty | same as CPython |
| [l2](p/l2.py), import identity then deletion | helper, Syntax x1 | same | helper | Syntax x1 |

The refusal on caught comes from ModuleSystem.lowered converting SyntaxError to Refused, warnlater from scan.py:139, unused_error from reaching an unrecorded text. All three are older. L1's __bella_call__ frame still changes both attribution and deduplication. The identity probe and L2 translation no longer prime an ignore fallback.

[Final matrix](matrix.tsv) includes the recorder control. Parent and HEAD columns give the first differing snapshot, stderr if only that stream differs, or the refusal status. An equals sign means exact. The names, full programs under [rows](rows/) and per-leg records preserve the sequential probes. The first display can import the module and change the next probe.

## 8. Compile boundaries and indirect calls

I read the changed sites and searched the production Python sources, including calls through the staging helpers and aliases. The distinction below is for the default program launchers.

| Path | Inside quiet | Outside and why |
|---|---|---|
| l1/eval1.py | Import-star and per-name templates, literal placeholder, runtime prelude lowering, async and generator parse and factory compile, display lambda, PEP 695 template | exec/eval of existing code for imports, replaced call, factories, display and type objects. Calls and import machinery must see program filters. |
| l1/frontend.py | Fold probe, generated annotation function, with template, check_compile including set probes, replacement source | _parse at 3221 uses ONLY_AST for main and imported sources. Annotation exec uses code. The main has no separate real code-generator warning pass. |
| l1/staged.py | All of lower for eval, exec, single and code built by staged compile | Decode before entry, well-formedness after exit. compile_outcome and text invoke replay or before_text at the call. The enclosing lower also covers indirect callbacks and annotation exec. |
| l2/eval2.py | Generated translation parse, line repair and compile at 1259 | Code extraction and execution, program calls and warning replay stay out. |
| typevocab.py | ast.parse on misses | unparse of AST nodes and cached immutable results. |

I found no unguarded explicit compile of generated evaluator text on the normal path. The wide staged boundary and callback interruption are real issues. The main's ONLY_AST parse is correct for parser diagnostics. Its subsequent check_compile suppresses the **only** generator pass. The 2026-11-21 decision acknowledges this evaluator baseline limitation. Under the requested main-program standard it remains a mismatch, independent of RL-1570.

* inspect uses flag constants and iscoroutinefunction here, without signature text evaluation. dis.get_instructions receives a code object. frontend:1752 gives ast.literal_eval an AST key, so neither helper compiles a string.
* The compiler's dataclass definitions run at module initialization. The later fields, is_dataclass and replace calls use existing classes. dataclasses' method-generating exec uses ordinary generated definitions at import. I found no warning-producing generated default text. Typing casts and type declarations do not request forward-reference evaluation. functools' cache wrapper does not compile types.
* re and string.Template compile patterns with the regex engine. The evaluator's templatelib is the interpolation API. I found no codeop path here. Loader compilation of host library source is separate from generated templates. I found no warning that primed the stale lists through these helpers on the launch paths tested. subprocess does have a live warning path below.
* build, closed_world, exclusions, the separate type oracle, standalone staging boot replay and the child dry run's scans, annotation compiles and diagnostic recording do not share the program interpreter's caches. The last group can still change replay data, as section 2 shows. The shared boot/_staged_warnings helper reissues explicit warnings outside quiet.
* No evaluator caller yields or awaits from a with-body. The one yield in quiet.py belongs to contextmanager. Generator templates contain suspension syntax but only their compilation is guarded. In [generator.py](p/generator.py), a generator advanced by the finder suspends, then resumes in a new Context after eval. All print True for reset. CPython and HEAD give x1, x2 and x3. Tree gives x2 and x3. A suspended **program** generator did not move the compiler's token. Ordinary error unwinding also passed the kept nested reset test.

[metawarn.py](p/metawarn.py) uses warnings.warn itself. CPython and HEAD L2 show UserWarning line 6, HEAD L1 gives eval1.py line 214, and tree loses it on both. All then give x2. [audit.py](p/audit.py) uses the kept compile hook on 86 under once. CPython shows inner and after with both keys privately. HEAD L2 shows both with both keys natively. Tree L2 shows only after with only that native key. Both L1s exit 1 with a traceback heading and no reported exception class. This is the known L1 hook-entry problem. The filter can therefore alter exceptions, callback counts and registry contents even where later filtering is correctly restored.

## 9. Startup, flags and coroutine versions

[flags2.log](flags2.log) and [exact.log](exact.log) cover separate new processes with the same option on the reference and the evaluator hosts. [exactflags.py](p/exactflags.py) compares both whole filter lists, their identity relation, both module memberships and the program registry. For this probe HEAD and tree both agree with CPython.

| Setting | warnings and _py_warnings before → after first explicit UserWarning | List and registry result |
|---|---|---|
| none | absent → present | five native filters, version 0, one key, shown |
| -W error or PYTHONWARNINGS=error | present → present | error first, version 1 only, raised |
| -W ignore or PYTHONWARNINGS=ignore | present → present | ignore first, version 1 only, silent |
| -X dev | present → present | extra default first, version 1, one key, shown |
| PYTHONWARNINGS=once | present → present | once first, version 1, two keys, shown |

[absent.py](p/absent.py) inserts eval("0") between snapshots. CPython and tree give False False, False False, True True 0. Both HEAD legs give False False, True True, True True 0. All give x1. The launcher's removal before main parsing also matters. [parser.py](p/parser.py) contains one invalid escape. All show that SyntaxWarning normally. HEAD prints False False, CPython and tree True True. Under error CPython exits 1 with SyntaxError and both evaluator revisions refuse at 70. Under ignore they all print True True without warning. Under dev they all show it.

[main.py](p/main.py) uses only `1 is 1` and a membership print. CPython gives SyntaxWarning and True. Both revisions give False without warning. Under error CPython stops with SyntaxError, both evaluator revisions run and print True. Under dev all print True but only CPython warns. [imported.py](p/imported.py) imports the dual helper. Normally CPython shows lines 2 and 1, HEAD neither and tree 2. Under dev or environment once HEAD shows both. Under error CPython catches SyntaxError and both revisions refuse. [stage.py](p/stage.py) instead evaluates the warned comparison. All five agree across the requested settings, including catching SyntaxError under error.

[checks.log](checks.log) contains C-7-127 (32 output lines), C-8-33 (100), C-9-28 (46), all three staged test programs and all 29 coroutine runner combinations. Each matched on all four evaluator legs using the coroutine test's address mask and uncaught-frame rule. [checks.py](checks.py) runs the Python comparisons only. C-9-28 exercises filtering but does not print the registry version. [prime.py](p/prime.py) does. Its seeded entry survives at version 0, size 2. The default, once, ignore and always rows give versions 2,3,4,5 and cumulative counts 1,2,2,4. A startup warning option or dev advances the sequence by one on all five. For the unraisable under error I compared version rows and category, since the object identity in raw stderr varies.

A cross-check missing from the kept suite is the **same warning site before and after lazy lowering**. [newprime.py](p/newprime.py) discards a coroutine twice around staging and import. All give just one RuntimeWarning and print 0 True twice. [regen.py](p/regen.py) does it under a recorder around import and a translated folded comparison. All print count 1 version 2 twice, also with context-aware warnings enabled. In contrast [corowarn.py](p/corowarn.py) loses the unawaited warning during lowering itself.

[maincase.log](maincase.log) checks the direct show branch of C-8-19. With the digit limit disabled or 700, the 17 CPython warnings become eight on each evaluator. At the first statement CPython and tree have warnings, HEAD does not. At 640 all show seven warnings before CPython's SyntaxError (1) or the evaluators' refusal (70).

As a dynamic check on section 8, [inventory.py](inventory.py) installs a host audit observer around the real launcher in a scratch driver. Between program markers it saw exactly two open compile events per leg, the two program module parses. The import templates, checks, generator, async, PEP 695, dictionary display, staged and L2 compiles that ran were quiet. The staging binary even contained six collections.namedtuple lambdas which underwent quiet lowering. See [L1 events](inventory1.log) and [L2 events](inventory2.log).

## 10. The extra process

[omissions.py](omissions.py) compared ordered results directly with phase1_blocked in the parent. All eight gave the same 43 unique names. I used a foreign working directory with a raising conformance.py and pipeline package on the path, default options, -I, -P -s, -O, -X dev, -W error, environment error plus optimization, and relative PYTHONPATH. Running [local/test.py](local/test.py) there normally and under -I printed 0 False on CPython and both repaired legs, 0 True on both HEAD legs. The child changes to ROOT, inserts dot first and uses -I. The harness is loaded by file. Its codec listing already asks another -I interpreter. Neither program-local decoy ran. This tests query isolation, not whether a program can itself import a package called pipeline over the already loaded compiler.

### A new failure before staging

[relative.py](p/relative.py) runs from this review's directory.

```python
import os, sys
sys.executable=os.path.relpath(sys.executable)
try:
    print(eval("0"))
except Exception as e:
    print(type(e).__name__)
```

CPython and both HEAD legs print 0. Both repaired legs print FileNotFoundError. The executable is valid from the caller's directory. The new subprocess changes cwd before resolving it. The list therefore cannot always be obtained on inputs where the old parent succeeded.

[extra.py](p/extra.py) injects CalledProcessError only for the new query. CPython and HEAD print 0, tree prints CalledProcessError on both. [fail.py](p/fail.py) sets the executable to false, which breaks even HEAD's inner codec query. CPython is silent and all evaluators print CalledProcessError. Without the handler [retry.py](p/retry.py) exits 1 on all evaluators, CPython 0. [child.py](p/child.py) names a missing executable and catches FileNotFoundError on all evaluators, CPython prints ok. The stage callback handles DryRunFailed only. A nonzero query exit propagates through check=True and the child stderr is captured. This can change program control flow. A successful answer is blindly split into lines. Even an empty list would serialize to a newline and come back as one empty name. That hypothetical is outside this manifest.

### A library warning reaches the program

[clean.py](p/clean.py) under -X warn_default_encoding prints False with no warning in CPython. Both HEAD legs print True and give EncodingWarning at harness.py:131. Both repaired legs print True and give it at l1/run.py:53. subprocess text mode selected the default encoding. Showing this warning imports warnings. With -W error::EncodingWarning added, [local/test.py](local/test.py) prints 0 True in CPython, and both revisions on both legs exit 1 with EncodingWarning.

The new site matters even where HEAD finished. [encoding.py](p/encoding.py) under -X warn_default_encoding uses this program filter.

```python
import warnings
warnings.filterwarnings("error", category=EncodingWarning, module=r"(__main__|pipeline\.l1\.run)$")
try:
    print(eval("0"))
except EncodingWarning:
    print("caught")
```

CPython prints 0. HEAD L1 and L2 print 0 with the harness warning. On cold staging HEAD L1 also gave a warning at staging/run.py:98. Tree L1 and L2 print caught with no stderr. The launcher can change a result through library calls even without a compile callback. Supply explicit encoding for the query and account for the existing subprocess calls on a cache miss. See [extra.log](extra.log) and [omissions.log](omissions.log).

### Cost and alternative

[bench.py](bench.py) timed [clean.py](p/clean.py), one untimed warmup per cell, then 20 fresh processes per cell in alternating HEAD/tree order with the staged artefact warm. Durations include the whole launcher. Each output and status was checked.

| Leg | HEAD total s | Tree total s | HEAD median ms | Tree median ms | Median paired increase ms |
|---|---:|---:|---:|---:|---:|
| L1 | 15.63 | 19.60 | 750 | 989 | 192 |
| L2 | 21.32 | 22.78 | 1094 | 1124 | 75 |

The shared host was noisy. A second 20-pair series gave paired increases of 257 and 160 ms wall, 98 and 104 ms CPU including waited descendants. [First series](bench.log), [repeat](cpu.log). These are whole-revision differences. The query adds one interpreter even on a hit. It still launches the pre-existing codec-list interpreter. A program with no staging call in program mode does neither.

I tested a version with **no child for the omissions** in [makecontrol.py](makecontrol.py). Read manifest.toml with explicit UTF-8 and enumerate the interpreter's own encodings directory directly, subtracting compiled codec names and taking the sorted union with omissions. It produced the same list. Both legs matched CPython for clean, onlydefault, the extra-process fault injection, C-7-127 and coroutine exit/other ([control.log](control.log)). The dry run itself remains separate. It did not fix the callback or recorder losses.

For production, share a small list-building function with the harness. Capture the standard codec directory or listing before user mutations, and keep the harness's interpreter query when it targets a different interpreter. Simply importing the harness earlier binds ThreadPoolExecutor at harness.py:61, resolving exactly the lazy attribute C-7-127 inspects. The scratch version assumes the same interpreter, an unmodified encodings path and the on-disk library used here.

## 11. Type parsing

[cache.py](cache.py) and [cache.log](cache.log) show three hits for the three repeated good strings, seven total misses after also submitting two bad strings twice, and three entries. Both malformed strings raised ValueError each time. The 128-entry limit held over 160 further names. Results are nested immutable tuples of strings. No retained error or changed well-formed vocabulary answer surfaced.

The statement that text is the only input needs a qualification. Parse `"list[" + "9"*650 + "]"` at digit limit 1000, then change the limit to 640. A warm call returns the old 650-digit argument. Clear the cache and it raises ValueError. Raising the limit again succeeds immediately. This is a genuine parse-level difference for an invalid vocabulary type. well_formed is False in both states. A hit also skips a host parse and any corresponding hook. I found no ordinary compiler type for which this changes validation.

## 12. Kept coverage

I copied the new tests and fixtures onto the archived HEAD sources. The repair's staged test module now retains only two Python-only diagnostic tests plus three build tests. I selected the two and the full new evaluator module, with pytest cache disabled. [HEAD](head.tests) had 59 failures and 7 passes, [tree](tree.tests) 66 passes. The 59 include the reset unit test whose module does not exist on HEAD. Of the 63 process tests, 58 went red on HEAD. The five green controls were startup, staged, two removal combinations and private ignore. The missing module on HEAD causes ModuleNotFoundError in the reset test. The audit test pins a divergence, including the L1 heading-only failure. The three build tests were deselected. Their generated sweep, effects and plain programs were run independently on each evaluator, with 1,768, 153 and 4 reference lines respectively.

I also ran the **removed** two parametrizations unchanged on each revision. Both pass [at HEAD](head.old), both fail [on tree](tree.old). The old test required the helper's code-generator warning in addition to its parser warning. The split between staged and imported assertions implements RL-1570. The new initial_float expectation also strips a real main warning, which should be identified as the older evaluator limitation.

The clear untested A155 loss is section 7, [gone.py](p/gone.py). The pinned-None test prevents the very reimport that breaks the recorder. A deletion followed by a successful reimport and then a real staged warning needs a separate regression. The files also do not directly assert A155's two warn sites and deduplication, catchable import parser error, late rescan, dry-only skipped text or the generated-factory audit event. The old order-change control and the complete generated-expression survey are not reproduced by the eight helper probes. A useful additional case for this repair is [errhook.py](p/errhook.py), which distinguishes suppression of a program exception from a harmless difference in hosting events.

## Findings in priority order

1. **Both repaired evaluators can silently skip a program exception or warning on a real parser callback.** The Unicode lookup reproduces this without compiler introspection. Never-awaited warnings, signal and GC callbacks are affected too. I would hold publication for this result.
2. **An interrupted context entry or exit can silence later, unrelated warnings.** The line and profiler probes show the persistent effect. A normal exception inside the guarded body unwinds correctly.
3. **Changing builtins.Warning reopens compiler diagnostics.** A stable captured warning category is a small, independent correction.
4. **The new child introduces catchable failures, a new EncodingWarning site and measurable per-run cost.** A shared direct list computation is viable on this pin.
5. **The historical matrix claim holds.** The fallback repair and filter-version preservation are real. Missing main generator warnings, lost reimport diagnostics, refusal paths and L1 caller attribution remain older mismatches. Parser-only imports are intentional.

## Limits

I tested the default program launchers and focused controls. No compiled build, network or CI lookup, full corpus, closure-mode launch, exhaustive host expression search or full type-oracle run. I did not force every possible asynchronous interruption or prove a general callback isolation design. The two thread probes that joined inside the finder timed out on all five legs, including CPython. The results used above join after eval. The first flag and callback batches overlapped an accidental local signal.py shadow. I renamed the helper and used the clean reruns (flags2, more2, more3, second and last). The separate exception reduction was rerun in more3. The controls are scratch experiments only.
