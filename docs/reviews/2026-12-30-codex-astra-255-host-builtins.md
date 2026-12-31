# A255 independent review of bb6e7ee4 against b0edfe3f

Read CLAUDE.md first and used the local 3.15.2 pin offline. Both trees are git archives under this directory to contain staging and cache writes. No targets, suites or native builds. Point 6 accepts. The entire two-tree diff lists 35 paths, all pipeline Python and test files, none in runtime, pipeline/l4, pipeline/backend, tools, docs or conformance.

Point 1 uses the exact keep path in pipeline.slice.run_cpp -> build._build (1158–1172), via program_types and to_cpp directly. No compiler or linker needed. Initial git diff --stat -- pipeline/examples/out was empty.

## 1. Emitted text

**Accept.** `emit.py` run from each archive with the default oracle, seed 0, normal filename and namespace, using find_program_modules and the same warning decision as _build. It calls the emitter up to the exact string written by keep. The emitter can query preprocessor macros, no object build. `head.emit` and `parent.emit` give byte counts, typed row counts, SHA-256 and direct example comparisons. `diff -rq cpp-head cpp-parent` was empty. All six (collatz, fact_big, fib, loops, mandelbrot, methods) also match the tracked files. Larger witnesses C-3-41 (generator state machine, 439943 bytes), C-3-80 (pattern stores, 436698), C-3-129 (throw/close, async delegation, 168896) include classes. No text normalization. `git diff --stat -- pipeline/examples/out` remained empty.

## 5. Pins and census (interim)

Ran `cases.sh` from head, one case per harness invocation with C-…_ filter, -P and type reporting for eval2. `harness` shows PASS 1/1 and exit 0 on all 13. None of the nine eval1 gains is in eval1-baseline.txt. None of the four eval2 gains is in eval2-baseline.txt.

| Cases | eval1 | eval2 | Already in eval2 baseline |
|---|---|---|---|
| C-3-110, C-3-112, C-6-26, C-6-43 | pass | pass | no |
| C-3-13, C-3-21, C-3-22, C-3-99, C-6-09 | pass | not requested | yes |

Add the corresponding filenames from `harness` to each pass baseline. Section 8, name binding (line 172) requires the six new reports. The first call of other in nested yields strings. The inner call therefore passes a string and an int to other, and nested builds pairs of strings. In swapped_inside the existing iterator keeps yielding ints but a fresh inner lookup yields strings, so ("inner", j) holds two strings. The oracle's static range types cannot predict these. The checked output passes. Keep plain line 30 and add exactly these lines from `census` to types-baseline.txt, sorted with existing rows.
    
```
C-6-43_range_given_another_object_in_the_builtins.py: nested, line 37: a str where the oracle's type is int
C-6-43_range_given_another_object_in_the_builtins.py: nested, line 38: a str where the oracle's type is int
C-6-43_range_given_another_object_in_the_builtins.py: nested, line 38: a tuple where the oracle's type is tuple[int, int]
C-6-43_range_given_another_object_in_the_builtins.py: other, line 17: a tuple where the oracle's type is tuple[int, ...]
C-6-43_range_given_another_object_in_the_builtins.py: swapped_inside, line 50: a str where the oracle's type is int
C-6-43_range_given_another_object_in_the_builtins.py: swapped_inside, line 50: a tuple where the oracle's type is tuple[str, int]
```

**Cold wrap is a regression.** test_observed_compiles checks all streams and status. Its 2/4 were allowances for extra host callbacks with their warnings intact, while CPython's pin is exactly (0, "compile\n", "x:1: UserWarning: callback\n"). On this parent I actually see 0/1 callbacks, both successful, so the count pin was already stale. HEAD gives one each but exits 70 on both. The immediate E-01 is correct for a missing key, but section 8 requires the dry run to see this definition-time call. The module body imports h unconditionally. The hook's saved compile on those bytes is stageable. Do not waive E-01, guess that a hook forwards, or execute arbitrary returned native code.

`trial.jsonl` gives CPython, parent L1/L2, HEAD L1/L2 and a scratch experiment L1/L2, in order. `trial.py` is the tested edit to pipeline/staging/dryrun.py: replace compile=_REAL_COMPILE in the two frozen loaders by a dispatcher. Keep _REAL_COMPILE for tooling, startup and the default staging wrapper. During a program body, dispatch a changed builtin to the actual hook, raising NameError if missing. The hook's saved _compile then records the exact key for __main__:wrap; leave _loader_exec and replay's key and result checks intact. Both experimental legs give exactly CPython's tuple. Pin first == second == ref == observed(1) specifically for wrap, leaving prof and mon alone. Use a fresh cache when testing.

## 2. Mechanism

`mechanism.py` and `mechanism.log` exercise the pin and list the launchers' imported pipeline files, including optional type checking. With a private globals entry whose len returns 81, the outer function, nested def, lambda, class body, method, eager comprehension, generator expression, eval with implicit or explicit globals, and exec in a fresh dictionary all use 81. After rebinding the entry to a dictionary giving 82, the already-made outer and its inlined comprehension still use 81. New functions, class, genexpr and eval against the now changed globals see 82. Exec with an empty dictionary inherits the caller's 81. Module execution itself is an existing frame, so top-level initialization must happen before the program runs. This supports the ordering in host.py and the imports before defs.

L1 run.py gives __main__ the live module. modules.py gives imports its dict. eval1.Interpreter.load and eval2._Runtime use the live dictionary for program fallthrough, the private one for the prelude. Templates made in empty host namespaces (e.g. frontend.annotation_text) inherit the caller's builtins. Methods, genexprs, annotation entries and L2 factories created with FunctionType over program globals get program builtins. The PEP 695 and import helpers supply explicit namespaces. Staged text runs in the supplied or module namespace. `probes/late.py` prints `42 (42, 42, [42], 42) 42 42 0` on all legs including an earlier function and a saved len. In `stagelive.py`, after staging is initialized, exec's defined function and eval both print 91 in all three processes. See `repair.jsonl`, `more.jsonl`. Each tri.py row stores the program stem then CPython, eval1, eval2 triples of exit, stdout, stderr.

### Coverage

The 22 guarded importers are l1/{captures,code_objects,constants,coroutines,eval1,frontend,modules,run,staged,wf}, l2/{bound,eval2,grammar,lifetimes,lower,resolve,views,wf}, passes/{manager,spec}, quiet and typevocab. host sets its own entry. The files with function definitions in the launcher processes without this binding are

* `pipeline/omissions.py` (phase1_omissions) and optionally `pipeline/oracle_apart.py` (program_types_apart) run before the first program statement. No later calls from the evaluator. The oracle itself and the file-error diagnostic are child processes.
* `pipeline/staging/run.py` runs after program code on the first staged call in program mode (l1/run.py stage_program). This is reachable. The closure-mode setup instead runs before the program.
* `pipeline/staging/boot/_staged_warnings.py` runs during replay, including after staging is initialized. This is reachable. Its explicit getattr(builtins, kind/name) is a second problem even if its function builtins are isolated.

No launcher imports from tools or validation. Package initializers, l2/run.py and l1/grammar.py have no written defs. L1 grammar does get generated dataclass methods. Ordinary generated initializers use captured setters and factories. The staging annotation helper actually invoked is private. Merely appearing in modules.TOOLING does not imply an import.

### Library interoperability

* host._functions copies the ordinary dataclasses namespace, cloning only fields, is_dataclass, _is_dataclass_instance, replace and _replace. _FIELD, _FIELD_CLASSVAR, _FIELD_INITVAR, MISSING, KW_ONLY, Field, InitVar and the decorator are identical. A frozen slotted ordinary dataclass with ClassVar, keyword-only required InitVar and computed init=False field returns just x,y, replacement recomputes y=12 and both invalid replacements give identical TypeErrors. No sentinel split in frontend, L1 call rewriting, L2 _retyped, bound, views, lifetimes or wf. Classes and user hooks keep their own function environments.
* The concrete AST nodes used here are shared from _ast. Legacy slice, Index, ExtSlice, Suite, AugLoad, AugStore and Param differ. The visitor base classes differ too. Neither side requires a visitor to be an instance of the other base. An ordinary visitor traversed a private tree, and private unparse and literal_eval handled ordinary nodes. host.walk uses the same breadth-first order. No pipeline check against those compatibility classes.
* Private dis.Instruction differs and fails ordinary isinstance, but the lists compare equal. frontend consumes names, offsets, positions, arguments and exception entries structurally. Private contextmanager produces its own manager type over a real generator. Both experimental managers were abstract context managers and ran cleanup. quiet_compile and L2 suppress only need the protocol. Path objects of the two implementations even compare unequal for the same path. run.py rekeys system.typed with HostPath, matching modules.py. No crossing required in the tested uses. With len, getattr, isinstance and type simultaneously None the tested private dataclass functions, unparse, literal_eval, dis and Path.resolve still worked.
* `timing.log` times only import pipeline.l1.run, ten fresh processes per archive, alternating order after one warm-up each. Median elapsed 835.75 ms parent, 1006.89 ms HEAD (+20.5%). Median process CPU 253.58 vs 297.56 ms (+17.3%). Loaded host with concurrent sweep, warm bytecode, seed 0. Wall time was noisy.

## 3. Other mutation routes

`probes/dicts.py` gets 10 through builtins.__dict__, 20 through vars(builtins), then NameError naming len after deletion. Swapping sys.modules["builtins"] for a synthetic module makes a new import see it (True, 30) while old and newly defined functions still see the original table (1, 2). All three agree. Neither dictionary writes nor this sys.modules assignment is an E-06 rebinding. This uses a plain ModuleType, not creation of a second native built-in module via its spec or reimport after deletion (E-04).

`rebind.py` and `delete.py` directly bind/delete the module's __builtins__. CPython prints 0 30 and 0 0. Both evaluators correctly refuse both at line 2 with E-06 and exit 70. `g_rebind.py` and `g_delete.py` do the same via globals(). Both are outside the guarantee under E-06. CPython again prints 0 30 and 0 0. Both evaluators print 0 0 for each, as described in section 4. Full outcomes in `more.jsonl`.

### Scope pins (5a)

`scope.py` reran just the four batches, comparing actual lines with both the old L1 exception substitution and the shared expected result. Labels and counts in `scope.log`. Batch 0 has 14 stale lines of 278, batch 1 has 23/278, batch 2 has 18/277 and batch 3 has 14/277. Every one pinned RL-1516, changing the first quoted x to ValueError for stage/* and */method. Zero mismatches on either leg after dropping only test_scope_resolution.py:90–93, keeping D-68 and D-71. Keep VALUE, FORWARDREF and cell tuples intact. Also remove the same override at test_reductions:218–219. This extra Python reduction would fail too. In `formats.jsonl` both match the reference's two single-key dictionaries, ZeroDivisionError and the final stringified dictionary. The original warning test helper (its own flags) also reproduces the wrap result above, see `exact_wrap` in parent, HEAD and experiment order.

### Reachable host leaks (2 and 3)

All the following are ordinary definition-time calls and restore the changed name in finally. Exit 0, no stderr on each HEAD comparison. These are surviving instances of the class of defect this change addresses.

* `probes/stage.py` sets len=None before exec('print(88)'). `early.py` sets dict=None before eval('88'). Reference 88, both evaluators TypeError in both programs. No stage artefact made. stage_program calls staging.run.program_artefact inside the program, including ordinary path, environment, key, cache and subprocess code. Binding only the caller's builtins cannot isolate these transitive calls.
* `stage_warn.py` stages first with exec('pass'), then sets len=None around exec('if'). SyntaxError becomes TypeError on both. `warningkind.py` substitutes RuntimeError for builtins.SyntaxError, with the same warm-up. SyntaxError becomes RuntimeError on both. The compiler's own exception lookup must remain private. `extra.jsonl` and `more.jsonl` contain the results. Private-load the replay functions with host builtins for evaluator use, resolve exception and warning categories in the host snapshot, while continuing to put the live dict into guest namespaces. That change in the scratch archive gives the expected errors in both cases (trial_repair.jsonl).

For the first two, keep staging lazy and move program_artefact (key construction, cache validation and spawning included) to a fresh helper process, starting it with saved low-level functions and no unprotected library call in the launcher. Pass the original script path, omissions, safe-path and optimize flags. Return the binary path or the existing tool/empty dry-run outcome. No temporary mutation of guest builtins. `stage_trial.py` tests that boundary on this host. `trial_stage.jsonl` confirms 88 in both cases on both legs. This is feasibility evidence, not a production patch. In particular a production implementation needs to preserve process/error handling and keep the mechanism invisible to the program.

## 4. Repairs

### Failed item stores

`probes/stores.py` retains all five exceptions, then clears the list. `sites.py` enables coroutine sites around the same synchronous code. `astores.py` uses async with and async for inside a coroutine. The box is a tuple. Each iterator makes a fresh object, so no extra reference from a collection obscures the result. See `repair.jsonl` and parent `repair_old.jsonl`. All exit 0 with empty stderr. Eval2 matches CPython throughout.

| Target | CPython | HEAD eval1 |
|---|---|---|
| with/async with | drop with, exit TypeError, handler with | matches, including sites enabled (parent dropped at clear) |
| for | drop for, handler for | handler, retained 5, then at clear after the unpacked values |
| async for | drop for, handler for | matches (parent dropped at clear) |
| a, *box[0], z and a, *b, box[0] | drop star then its handler, drop last then its handler | both handlers before either drop, then last, star at clear in sync and async |
| box[0] += D('rhs') | drop rhs, drop aug, handler aug | matches sync and async |

A genuinely suspending index in `susp.py` gives pause, del, aexit, handler, done everywhere. But `awaitstore.py` (box[0] = await new()) gives handler, del, done on L1 instead of del, handler, done. `order.py` makes every unconsumed unpacked object observable. CPython/L2 drop 0,2,1,3,4 then enter the handler. L1 enters it first, then drops 4,3,2,1,0. See `head_order.jsonl`.

The direct ItemTarget and site helper changes are correct, but clearing only the innermost frame misses callers on the retained exception. The loop and starred failures predate this change. For complete coverage wrap L.For's assign in finally deleting v (eval1.py:1725), and clear value in _Frame.__setitem__ in finally. In TupleTarget (1667), drop the original RHS right after unpack, take each element out of its list before assigning, clear the local in finally and release pending elements in store order on error. Keep _store_order. A reversed stack of store indices with pop() avoids quadratic front removal. `repairs_trial.py` demonstrates the reference order, including clearing the remaining starred list in native list destruction order. `trial_repair.jsonl` matches all these store probes.

### Retained annotations

`annotations.py` calls annotationlib.call_annotate_function on the entry itself, in STRING, FORWARDREF, VALUE, STRING order, then repeats after changes. On all legs STRING keeps T and list[T]. FORWARDREF and VALUE follow int to str. After deletion FORWARDREF produces ForwardRef('T') and list[ForwardRef('T')], VALUE raises NameError, STRING still works. Two annotation entries share the same token cell. A sibling nonlocal change to 5, deletion and change to 7 affect both, including a lambda and comprehension. `annclass.py` also agrees on class vs enclosing lookup. `alias.py` sees the live len replacement 987. L1's plain function may survive del until cyclic collection. `collected.py` checks the owner weakref is dead after collection and still gets all the same format results (full three-way match in more.jsonl).

**A shared cell still has two sources of truth.** `cells.py` sets the retained entry's __closure__[0].cell_contents to B. The two annotations say B, but eval1's owner and ordinary nested reader say A A (CPython and L2 B B). After deleting cell_contents L1 still reads A and nonlocal del succeeds. CPython/L2 see an empty cell and NameError. `celldrop.py` shows why a second reference matters. CPython/L2 drop, set, empty, then {'x': 'again'}. L1 reports set, after False, drop, then the same dictionary. Section 3 includes closure cells. The new _annotation_cell at eval1.py:509 copies scope.vars, and the store/delete updates only propagate in one direction.

Move the captured binding out of the ordinary local mapping into one authoritative cell and consult it for local and enclosed reads, writes, deletes and snapshots. Preserve UnboundLocalError vs NameError on empty and class/synthetic handling. Never mirror the old value in vars. `cells.jsonl` contains reference, HEAD pair, then corrected scratch pair. `repairs_trial.py` plus `final_trial.py` tests the approach. The first experiment's hasattr check on an empty cell raised ValueError, so the second catches ValueError on cell_contents explicitly. Both final scratch legs match both programs.
