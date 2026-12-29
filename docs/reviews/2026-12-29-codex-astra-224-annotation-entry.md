# A224 — annotation entry review

**Recommendation — hold for privacy.** The two A220 import-hook mismatches are repaired. The shared runtime machine code is unchanged. The stronger privacy check fails on both revisions. [shim.py](shim.py) obtains the private function list, helper module and live dictionaries through a callable exposed by the shim. The older frame-local and evaluate-name defects have separate reductions below. I found no new silent mismatch on the tested import-hook path.

Baseline 3acf5cc3, intermediate 81c0b931, final c195cb1a. Read CLAUDE.md, both changes together, A220 part A and w158 both parts. Offline, pinned .venv CPython 3.15.2. No nightly lookup, corpus run or full project test run. Core limit zero. Artifacts and temporary files under val/a224. Initial disk check 101 GiB available.

The diff changes the frame module on synthetic invocations. The generated loads of both helper names still use M. The final imports.cpp change against baseline is a comment. Python/import.c at PyImport_Import takes PyEval_GetGlobals(), indexes `__builtins__` there (including mapping behavior), looks up `__import__` by key on dicts and attribute otherwise, and passes the same globals twice, [] and zero. The import result comes from the module registry.

## Hold — private objects reachable without a frame or import hook

shim.py is a standalone reproduction. CPython prints `absent`. Both 3acf5cc3 and c195cb1a print `<annotate entry points> True annotate_rt True`. This is independent of the repaired native import path and predates these commits.

```py
import annotationlib as a
def f(x:int): pass
s = vars(a).get('_bella')
if s is None:
    print('absent')
else:
    entry = s.annotate_with(f.__annotate__, {}).__self__[0]
    g = entry.__globals__
    print(g['__name__'], entry in g['_entries'], g['_rt'].__name__,
          vars(g['_rt']) is g['_rt'].load_global.__globals__)
```

runtime/src/imports.cpp i_bella_exec injects the `_bella` module into the visible namespaces of annotationlib and codeop. The ordinary annotationlib functions' `__globals__` refer to the same module dictionary. i_shim_annotate_with returns a Builtin whose bound object is a tuple of the private function, substitute mapping and cells. runtime/src/types.cpp builtin_bound and builtin_self publish that tuple. This returns the real cached entry function and its live globals, including the list of sibling entries, the helper module and its actual dict. No gc, tb_frame or code introspection is needed. The temporary frame Module is not in this tuple. Its constructor in core.cpp keeps the supplied mapping and optional builtins, registers no module name or serial and is scoped to the guard and namespace holders.

### Reachability by ordinary paths

private.py is the wider version of shim.py. Both sides report no annotate_rt, `<annotate entry points>` or `_bella` keys in sys.modules before or after and no `_rt`, `_entries`, `_bella` or annotate_rt in vars(builtins). The hook sees the substitute mapping. The ordinary f, `f.__annotate__`, get_annotations, call_annotate_function and `_StringifierDict.__missing__` have the dictionaries of their declared modules and the actual builtins dict as `__builtins__`. A missing-name ForwardRef has the original defining globals, f as owner and no longer retains its stringifier dict there. The visible globals() result is the stand-in with the original globals and owner and neither private key. The final lines differ as follows.

```diff
-shim NoneType
+shim module
+state tuple
+unit <annotate entry points> True True list True
+helper module annotate_rt True
```

The unit row verifies the supplied mapping's identity, builtins dict identity and entry membership. The helper row verifies the helper function's globals. The cached unit can therefore be obtained even though neither sys.modules nor the repaired hook advertises it. No path to the temporary Module object found in these checks. The retained traceback test exposed only metadata and mapping behavior. The review probes used no excluded frame or GC inspection.

## Method and reference

The local val/cpython-src/tree/Python-3.15.2/Lib subset lacks annotationlib.py. I used the pinned interpreter's own lib/python3.15/annotationlib.py (3.15.2, 20261026 build), lines 365–710 and 725–918, plus get_annotations. In FORWARDREF get_annotations first tries `__annotations__`. Direct call_annotate_function first calls the requested format. When the compiler declines it, the first FORWARDREF substitute is a fresh `_StringifierDict` of captured builtins overlaid by defining globals, retaining the original globals and owner separately. Valid closure cells are reused. Missing lookups append distinct `_Stringifiers` without inserting keys. Successful results change those objects in place to ForwardRef. NotImplementedError in the first re-run goes to VALUE. Another Exception retries with an empty mapping and placeholder cells, then evaluates references. BaseException outside Exception escapes. STRING probes format 2 on the original function, then uses a new empty mapping with placeholder cells and stringifies results. Its globals() syntax is normally rendered as text. No `__builtins__` key is inserted into the empty mapping by function creation.

To isolate writes I used a git archive of HEAD in head/ with the four val wrappers and spawn_start plugin copied unchanged, original slots.py and .venv linked, and links to immutable cached inputs (setup.py). The wrappers use the real slot locks. env.sh supplies local TMPDIR, no bytecode writes and hash seed zero. A test's scratch programs live outside this copy so conftest.py can clean them. Untyped probe commands use -P -s on the reference and BELLA_ORACLE=off on wbuild. Checks log df -h and gate builds at 60 GiB free. Review files are relative to val/a224. No checkout or index operations.

## Probe design

matrix.py puts a missing name before native imports, keeping get_annotations from satisfying FORWARDREF out of the VALUE cache. An all-defined function controls for that cache. The probes keep actual dictionaries alive and compare identity, owner, original globals, namespace snapshot, builtins, module name, closure and `__class__` values and ForwardRef metadata. On a typing import the hook increments marker, deletes gone, creates Bound and rebinds `_rt`, `_entries` and NotImplementedError. A second union separates two more reads. Lazy import and lazy from use fractions and decimal. The alias, bound and default are run through call_evaluate_function. The generic function has a bound and default on the same parameter. The separate evaluate probes use different parameters to avoid the documented one-key refusal in test_entry_points.py. throws.py checks nested calls, BaseException, ordinary arithmetic failure, raw tb_next/tb_lineno and traceback.extract_tb filename basenames, lines and names. retry.py retains each mapping via a subclass of `_StringifierDict` and raises LookupError to force the empty second pass. Outputs use stable names instead of addresses.

retained.py and handoff.py agree (6 and 9 lines). Stop from the hook leaves six traceback entries, run → get_annotations → _get_and_call_annotate → call_annotate_function → `__annotate__` → hook, lines 14, 1018, 1178, 836, 3, 9. Two invocations have distinct saved mappings. After return, setting `__unittest` in only the first saved mapping changes only that traceback's fifth membership test in unittest.TestResult._is_relevant_tb_level. Deletion restores all false. This checks retained globals without a frame read. In handoff.py the first typing import replaces `__builtins__` and `__name__` **in the stand-in only**, the next native import calls the new importer with the identical mapping twice and sees 'new', then the annotation reads its 77. All three invocations leave the defining module alone.

The initial matrix.py stopped at the `__class__` method, status 70, first stderr line saved verbatim in [matrix.err](matrix.err). Dropped. owners.py separates all remaining rows. For text selection the first baseline attempt included C-3-14, a P2+ unpacking comprehension. Emission driver status 1, first stderr line `Traceback (most recent call last):` (declined.log). Replaced that sample with C-3-48. The three complete wtest runs of pipeline/tests/test_import_attr.py each passed 7/7.

### Owners and implicit class cells

owners.py completed all 370 lines with status 0 and no stderr or differences (owners.cp, owners.after). Hooked reads of marker were 10 → 12 → 14, deleted gone became a ForwardRef and new Bound read 104. The snapshot still held 10. The next invocation was fresh. The two lazy imports also passed the same stand-in as both namespaces with their own fromlists. Unhooked marker stayed 10. User bindings with helper names and their changes showed through. Same result on both sides for the bound, default, alias and closure. validation/tests passed 247/247.

classcell.py reduces the declined method to the following program.

```py
import annotationlib as a
class C:
    def f(self, x: __class__): pass
print(a.get_annotations(C.f, format=a.Format.STRING)['x'])
```

CPython gives `__class__`. In the file, the two preceding reads (VALUE then cached FORWARDREF) give class C on both. Bella stops on STRING, status 70. First stderr line follows.

```
bella: not implemented: [P2+] annotationlib: the build declined the entry point of C.f.__annotate__: MISMATCH loads [('LOAD_DEREF', '__classdict__'), ('LOAD_FROM_DICT_OR_GLOBALS', '__class__')] differ from CPython's [('LOAD_DEREF', '__classdict__'), ('LOAD_FROM_DICT_OR_DEREF', '__class__')]
```

pipeline/staging/annotations.py `_resolve` skips the implicit class cell, so the static opcode comparison rejects the evaluator **before** the changed emitter or runtime can run it. This code is the same at baseline. Teach the resolver about the class-provided `__class__` closure and preserve class-dict precedence.

throws.py agreed on all 61 lines, including a nested re-run of the same function and of a different one. Both nested results refer to the second mapping, never to the first. In the BaseException hook case the entries have lines 32, 1018, 1178, 836, 5, 19. Raising inside the annotation goes through 32, 1018, 1178, 836, 7, 4. No helper entry appears. The alias and type-parameter names are checked separately below.

The switches selection passed its one test (test_await_token.test_switches, every internal switch off and then on). C-3-24, C-7-25 and C-7-33 also passed compiled (extra.log).

## Other differences in the existing evaluator

### Locals, vars and dir

minloc.py on both revisions produces `['_b', '_c', '_g', 'format']` for a bare function where the pin gives `['format']`.

```py
import annotationlib as a
def f(x: Missing, y: locals()): pass
print(sorted(a.get_annotations(f, format=a.Format.FORWARDREF)['y']))
```

local.py reproduces the worker's generic case with vars and dir added. The single line contains three copies of `['T', 'U', 'format']` on CPython and three copies of `['_b', '_c', '_g', 'format']` in both local.before and local.be. Replace locals() in minloc.py by vars() or dir() to isolate each observer. `_b` is the builtins mapping, `_c` the evaluator's name-to-cell dict and `_g` the substitute globals. The extra bindings expose evaluator state. For bodies building the result incrementally `_d` also exists. The frame change leaves this old behavior intact. runtime/src/call.cpp frame_locals and function_locals walk the evaluator's own varnames and slots. A fix needs the original frame layout for observers, with format (or .format on evaluate functions) and live cell contents in original free-variable order. Skip unbound cells and retain the current substituted cells. Exclude evaluator-only slots by role, since those spellings can also be user names. Supply this in entry-specific metadata/guard code, including retained frame snapshots. Filtering a syntactic locals() call would miss other observers. That also covers aliased builtins, vars(), dir() and consumers of the same snapshot. No global load change needed.

### Additional local snapshots

[views.py](views.py) checks three more contexts. The class uses a field annotated with Missing and a field annotated with locals(). The closure captures closed in another argument and returns vars(). The type alias body is (W, dir()). Here are all three differences.

| Line | Context | CPython | Bella |
|---|---|---|---|
| 1 | Class | `['__classdict__', 'format']` | `['_b', '_c', '_d', '_g', 'format']` |
| 2 | Closure | `['closed', 'format']` | `['_b', '_c', '_g', 'format']` |
| 3 | Type alias | `['.format', 'W']` | `['_b', '_c', '_g', 'format']` |

### Evaluate function names

mintrace.py on both revisions prints `__annotate__` instead of A.

```py
import annotationlib as a, traceback
type A = 1/0
try: a.call_evaluate_function(A.evaluate_value, a.Format.STRING)
except ZeroDivisionError as e: print(traceback.extract_tb(e.__traceback__)[-1].name)
```

The generated function is always named `__annotate__`. Tracebacks of evaluate functions must carry the original alias or type parameter's name. Keep the evaluator's calling convention separate from the frame metadata.

[alias.diff](alias.diff) records the six differing lines in full. Every row raises ZeroDivisionError. The only differing field is the final function name. VALUE agrees on all three. The outer entries are alias.py:6, annotationlib.py:730 and annotationlib.py:865 (FORWARDREF) or :791 (STRING).

| alias.py stdout line | Format | Last file and line | CPython | Bella |
|---|---|---|---|---|
| 2 | FORWARDREF | alias.py:2 | A | `__annotate__` |
| 3 | STRING | alias.py:2 | A | `__annotate__` |
| 5 | FORWARDREF | alias.py:3 | T | `__annotate__` |
| 6 | STRING | alias.py:3 | T | `__annotate__` |
| 8 | FORWARDREF | alias.py:3 | U | `__annotate__` |
| 9 | STRING | alias.py:3 | U | `__annotate__` |

For the other minimal variants of mintrace.py use `def g[T: 1/0, U = 1/0](): pass` and substitute `g.__type_params__[0].evaluate_bound` or `g.__type_params__[1].evaluate_default` for A.evaluate_value. Change the format for the other three rows.

### Staging limits

Each nonzero probe was dropped. implicit.py runs `def f(x: Missing, y: eval("marker + 1")): pass` with marker=41 and gets y through FORWARDREF. CPython prints 42. Bella exits 70 with first stderr line `bella: not implemented: E-01: eval at __main__:__annotate__ of a text the dry run did not stage (spec section 8)`. The synthetic evaluator does not have the original qualified site. The refusal explicitly identifies an unstaged lookup. runtime/src/staged.cpp also declines implicit function locals once the text is found.

staged.py uses the same expression with explicit globals(), after a generic union. The pin prints Missing, then `STRING eval('marker + 1', globals()) str`, then `FORWARDREF 42 _StringifierDict`. With a hook the last line becomes `FORWARDREF 81 _StringifierDict`. Bella matches the first two lines then exits 70 with first stderr line `bella: not implemented: eval() with globals of a dict subclass that overrides its item access (LOAD_GLOBAL and LOAD_NAME ask the mapping)`. This reaches the existing exact-stop check for `_StringifierDict.__missing__` in staged.cpp. Supporting it requires mapping-protocol loads that honor the subclass. These are explicit limits, separate from a hook receiving the wrong object.

### Staged code and retry control

explicit.py compiled a staged expression once and evaluated its code against dict(globals()) inside the annotation. All six lines agree, with 11 in the control and 81 under the hook. This verifies a staged evaluation with an explicit plain dictionary. In retry.py STRING's three empty stand-ins and the ordinary FORWARDREF attempts were observed. On accessing every registered module's `__dict__` the probe stopped at a separate runtime refusal, status 70, first stderr line `bella: not implemented: the namespace of _frozen_importlib as a whole (dir, vars, __dict__ or a function's __globals__: the runtime keeps names of its own in it, which CPython's module does not have)`. Dropped. The direct registry key observations in private.py do not require enumeration of private module dictionaries.

## Cost and build paths

cost.py reads the real archive records, resolves long names and compares member payloads byte for byte, regardless of key. cost.log contains both names, sizes and SHA-256 per pair. Archives 8bfa7a97b8b9f3de and e9554b3d9823bea0 have 126 identical pre-existing objects, all 43 old runtime/src C++ objects included. No changed function in any. Only imports changed key among the old members. The new annotate-7268c04d755ff4dd.o is 41,416 bytes. No startup or shutdown section. Its annotate_frame has 401 hot and 133 cold bytes in this host toolchain (host GCC 16.2.1, image pin 16.2.0).

pipeline/build.py SOURCES globs all runtime/src/*.cpp. _library_members adds these first, then vendor, allocator and prelude. _library_path keys on the ordered names. The driver links the whole archive first. Makefile slice calls pipeline.slice.run_cpp → build, forwarding cxx and std. object-test uses independent runtime/tests/object_differential.py and standalone object_reentrancy.cpp and object_state.cpp header tests. They do not link this library or require annotate_frame. Dockerfile COPY . . includes the new file (.dockerignore checked), make probes does not build the runtime and CMD make check builds through the driver. .github/workflows/ci.yml smoke invokes make slice CXXSTD=c++23 on this same path. Its integer and object checks are independent. There is no separate runtime source list to update.

weak.py also checked first-definition selection. All 35 weak definitions in annotate.o were already supplied by earlier members. Both libraries have the same 1,336 weak names and first sizes. The standalone command g++ -std=c++23 -fsyntax-only -Iruntime/include -Iruntime/src runtime/src/annotate.cpp returned 0 with no diagnostics (syntax.log).

## Linked size and shared work

For the unannotated plain.py (`print(42)`, same filename, same directory, same flags and hash seed), wbuild gave 45,922,448 bytes before and 45,922,784 after. **+336 bytes on disk** on this host. GNU size text +792, data and bss unchanged. In plain.before.size and plain.after.size the changes are .text +576, .rodata +64, .eh_frame_hdr +16, .eh_frame +96 and .gcc_except_table +40. The next segments still start at the old addresses, so alignment absorbs some of the growth. Both binaries printed 42. The added code is linked by --whole-archive even here. The emitter has only one call site template, inside a non-module function of a bella::annotate_ unit. No dynamic check on ordinary globals, imports or calls. Only invocation of one of those evaluators pays for dict validation and lookup, constructing a module and releasing it. This is a code-path statement. Linked addresses and alignment can shift and object equality is not a timing result.

plain.after.calls contains six jumps. All six originate **inside** annotate_frame (0x47ddc0 through 0x47df50) targeting internal offsets of itself or its cold part. No incoming calls. The before file has no hits. Entry-only reachability does not imply only annotationlib can request an invocation, as the shim reproduction shows.

## Generated C++

compare.py substitutes the baseline Emitter from git show HEAD~2:pipeline/backend/cpp.py in memory, uses the corresponding compiler bytes in cache keys and restores the old source list and imports.cpp for the baseline library. All other compiler sources outside tests are identical. In both processes the ordered member keys reproduced the actual archive filenames and matched ar t. The program text comparison intercepts `_object` before compilation and stops at `_link_key`. It uses normal typed builds and compares all (program, unit) keys and SHA-256 values, including main, imports, registry and staged texts. emit.log, before.units and after.units contain all 2,903 pairs, counting repeated dependencies per program. All 2,811 ordinary units agree, all 92 entry units change. The six ordinary example main texts also equal pipeline/examples/out byte for byte on both sides.

| Program | Ordinary unchanged | Entry changed |
|---|---:|---:|
| collatz, fact_big, fib, loops, mandelbrot, methods | 94 each | 1 each |
| C-3-65 | 210 | 9 |
| C-3-13 | 207 | 9 |
| C-3-21 | 205 | 9 |
| C-3-22 | 206 | 9 |
| C-3-67 and C-3-82 | 205 each | 9 each |
| C-3-03 and C-3-48 | 94 and 95 | 0 |
| C-3-42, C-3-43, C-3-44 and C-3-45 | 205 each | 8 each |

The last six mains have no annotations. The eight changed units in the last row belong to _collections_abc, _colorize, _py_warnings, annotationlib, token, traceback, typing and urllib.parse. Full C-3-65 entry units are [before.cpp](before.cpp) and [after.cpp](after.cpp), with the declaration and twelve guard changes in [entry.diff](entry.diff). For example,

```diff
+namespace bella { Ref annotate_frame(Obj globals); }
 ...
     [[maybe_unused]] rt::Module* M = fn->module;
 ...
     rt::bind_here(fn, args, {&format, &_g, &_c});
-    rt::MarkedFrameGuard frame(code_annotate, M, format, _g, _c, _b, _d);
+    Ref rerun = rt::annotate_frame(_g.get());
+    rt::MarkedFrameGuard frame(code_annotate, static_cast<rt::Module*>(rerun.get().object()), format, _g, _c, _b, _d);
 ...
         t1 = rt::load_global(M, GLOBALS, 2, S_NotImplementedError);
 ...
     t2 = rt::load_global(M, GLOBALS, 3, S_rt);
```

The description “no longer go through the global load” is inaccurate literally. The helpers still go through rt::load_global against M. There is no rerun-specific test in that loader. The Python-visible frame alone gets the new module. The local Ref precedes the guard, hence outlives it.

### Discarded scratch probe

An additional scratch snapshot probe snap.py (saved as snap.py.txt) was discarded on reference status 1, first stderr line `  File "val/a224/snap.py", line 17` (syntax error in my probe). The three observers were measured by local.py and views.py independently.

## Focused checks

- The original [annot.py](annot.py) and [mutate.py](mutate.py) from A220 agree in full on HEAD (7 and 2 lines). Four hook calls, fresh across invocations, no private keys, original marker 42. The mutation case gives str inside and int outside. [fallback.py](fallback.py) raises LookupError in the import hook on three consecutive FORWARDREF attempts. All three lines agree. The outer tuple holds three ForwardRefs. The hook's saved first-attempt mapping is fresh and has owner f.
- [tests.log](tests.log) records three passes of all seven import_attr tests, 247 validation tests, the switches test, then 298 passes across all 15 matching test modules (13 pipeline modules plus refmodel/tests/test_cases.py and tools/tests/test_closure.py). The deliberate C-8-19 SyntaxWarnings were the only warnings. The module list and selectors are in [tests.sh](tests.sh) and the log. [extra.log](extra.log) adds 25 passes covering fixtures mentioned outside the test modules and runtime member checks. No full-suite or corpus runner invoked.
- Raw comparison outputs use .cp for the reference, .be or .after for HEAD, .before for the baseline. Each completed comparison has a .diff. For the nonzero runs see more.log, owners.log, batch.log and the corresponding stderr files. The initial matrix and the individual retry probe stopped early. Only rows reached were compared. The first 18 lines of retry.py agreed. I removed the disposable checkout, binaries, objects and scratch caches after verification. The disposable checkout can be recreated with bash val/a224/prepare.sh from this checkout, using the existing archives and objects. The source of oldcpp.py and imports.cpp is git show 3acf5cc3 of the corresponding file.
- [All 17 selected cases passed](passed.txt) through wcase. These include the 14 matches for annotationlib, `__annotate__` or `__annotations__`, plus C-3-24, C-7-25 and C-7-33. C-3-23 is the required P2+ refusal. [cases.log](cases.log) records the first attempts. C-3-55 and C-3-56 each hit the build-inclusive timeout (wcase status 1, harness -1, first stderr line `timed out after 120 seconds`). Neither had reached program execution. No completed link note existed for either (before-recovery.log), and C-3-55's main object was still a .tmp. I used warm.py with wbuild's filename set to the absolute name that wcase uses, then the original wcase with its unchanged limit. Both passed ([finish.log](finish.log), [finish56.log](finish56.log)). objects.py also populated the object cache for C-3-65, 67, 82 and 99 using a slot, without running a program. Only wcase supplied the case verdicts.

## Decision

The globals repair itself passes A220, including its mutation test, and adds no instructions to shared loaders. The independent privacy requirement fails. To lift this hold, remove the Python-visible route to the private entry function and its state. Specifically, replace the injected `_bella.annotate_with` path with a compiler-only intrinsic used by the shim. Remove the annotation hooks from the dictionaries of **both** annotationlib and codeop. Keep the evaluator, globals and cells in native state that no Python callable publishes through `__self__` or reduction. Calling the evaluator directly from an intrinsic at the existing shim call sites would avoid returning a bound callable at all. Preserve exception boundaries and line numbers. Add regression checks for [shim.py](shim.py) and [private.py](private.py) including both shim namespaces, then rerun the hook and retained-traceback comparisons.

The older locals, evaluate-name and class-cell issues deserve separate fixes as described above. They do not account for the private entry leak. No change to a conformance expectation or the deviation register is needed for this review.

hold
