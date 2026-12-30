# A242 independent closing review of 03a55e47

I compared HEAD with its parent, with w170 (178921ec, immediately before w171) and with 06d1ead5 (before the batch). I read CLAUDE.md and the opening rule of the review log. All runs here use the venv CPython 3.15.2, seed 0, -P and additionally -s for the reference. Runs are serial with bytecode writes and core dumps disabled. No network, builds, suites or corpora. The old launchers run from a git archive of pipeline excluding tests and examples, runtime/prelude, bella.toml and manifest.toml under base/. Results record status, stdout and stderr separately.

**Verdicts**  1 hold · 2 accept · 3 hold pending binary confirmation · 4 hold. The three named A239 failures are repaired. The remaining issues are changes elsewhere in the batch, including successful programs that now fail.

## A. The three reported regressions

[Status and output](runs.tsv), [A239 streams](repairs.jsonl), [A237 streams](slots.jsonl). Each cell below is stdout in line order. Every run in this table exited zero with empty stderr.

| Input | CPython | HEAD L1 | HEAD L2 |
|---|---|---|---|
| callback | 42 / 42 / 43 | same | same |
| rebind | 42 | same | same |
| binding | 42 / 42 / [0] | 42 / 42 / TypeError | 42 / 42 / TypeError |
| start | False False | False False | True False |
| focus/star | TypeError ['__iter__'] | same | same |
| extra/star, extra/unpack, extra/extend (each) | compare __iter__ / TypeError | same | same |
| extra/dict (double star) | {} | same | same |
| more/cmethod | entry / body / error | same | same |
| more/asynccexit | entry / body / TypeError | same | same |

The four A239 rows match the corresponding 06d1ead5 leg exactly. No replacement ran in callback. The first two binding results exercise the method constructor and an extended unpack. The last is range, discussed separately below.

* At eval1.py:24 both host functions become module globals. This includes the cold unpack path at 2653, plus import-from, import-star, suspension code, generator expressions, displays and the PEP 695 helper. In particular this also removes older callbacks. In [imports/main.py](imports/main.py) the base alone exposes compile and exec of the synthetic file `<bella import>` for the future import. Program name resolution still uses the program's globals and the live builtins dictionary.
* At 745 and 755 the saved MethodType is used only for the method-descriptor branch. The flag test, receiver, deferred call, fallback descriptor binding and exception cleanup are unchanged. The two A237 controls still reach the body before the exit call fails.
* In l1/run.py:151–152 and 191–194 the same L2 checking modes (1 and report) guard importing and using program_types_apart. The import is under the restricted path. At 254–260 only the coroutine-site branch imports the built-in gc before collecting. L2 already loaded gc independently at the base. This restores the launchers' old membership here.

### Calls through other modules

The saved names in eval1 do not cross module boundaries. In particular the pin's ast.py:46 implements ast.parse with a bare compile lookup. quiet_compile changes warning handling only. The table gives HEAD and 06d1ead5 line numbers, respectively. All inputs are small programs in this directory. [Direct runs](other.jsonl) cover the ordinary paths. For inputs capable of invoking staging I used [archived launchers](archive.py) so all program artefacts stay here. head/ is the same selection as base/ at 03a55e47. Both include the lock, runtime/shims, runtime/replaced and conformance/simulate for these runs.

**Three programs passed before the batch and fail now.** Each change predates the six-file HEAD diff.

| Input | CPython and both base legs | HEAD | Explanation |
|---|---|---|---|
| [alias.py](alias.py) | T | L1 T, L2 exit 1 LookupError | w161 part 3 (55e858d0) added eval2._pep695:475. The replacement forwards every call except one named `<generic>`. A lazy alias reaches this host compile while the program runs. |
| [imports/bytes_import.py](imports/bytes_import.py) with the directory of [child.py](imports/child.py) on PYTHONPATH | 1 | both exit 1 LookupError | w164 (88f47eb5) changed modules.py:61 to pass bytes to frontend._parse. The hook rejects bytes only with PyCF_ONLY_AST. CPython's loader requests ordinary code. The base requested an AST of str. |
| [scan_once.py](scan_once.py) | 1 | both exit 70 | The same w164 changed staging/dryrun.py:481 to pass bytes to scan.py:139. The dry-run program restores compile on the first scan of its own file and rejects bytes there. The base first scanned decoded text. |

[Alias history](step.jsonl), [child results](extra.jsonl), [scan failure](scan.jsonl). In the alias case the base already consulted mutable compile via eval2:1518 → eval1:2489 with `<__main__>`. [generic.py](generic.py) simply sets compile to None before `type T = int`. The reference prints T, both base legs fail, and now only L2 fails. Thus the dependence is old, the L2 site and the changed callback argument are new. Generics with no lazy expressions still delegate to the now protected L1 helper. Likewise neither the child parser nor the scanner first became mutable in w164. These controls distinguish the new inputs from a general failure on every call.

**Evaluator process.** Each [generation example](other.tsv) sets builtins.compile to None. A simple definition or expression suffices. On L1 each raises TypeError at both revisions. CPython and L2 print the indicated value.

| Site, HEAD / base | Small trigger after the store | Output |
|---|---|---|
| eval1.py:436 / 432 via ast.parse | [gen.py](gen.py), `def f(): yield 1` | 1 |
| eval1.py:1744 / 1717 via ast.parse | [expr.py](expr.py), `(x for x in [1])` | 1 |
| eval1.py:1737 / 1710 via ast.parse | [async_expr.py](async_expr.py), `(x async for x in f())` with an async generator defined first | async_generator |

For a child import the smallest shared driver is [imports/main.py](imports/main.py) with just the indicated import, PYTHONPATH set to imports/. The hooks print the input kind and filename then delegate via operator.call. This lets a later lookup run even if an earlier one already used a replacement. CPython itself consults compile and exec when loading uncached Python source. A blanket failure on import with either set to None would not isolate Bella's additional calls. The reference shows ordinary byte compilation and execution of each file. The evaluators show the following operations. All sites existed before the batch.

| Site, HEAD / base | Child contents or additional operation | Legs |
|---|---|---|
| frontend.py:3243 / 3236 | [pass](imports/child.py), AST request on bytes (str at base) | both |
| frontend.py:3258 / 3251 | same, check_compile on Module | both |
| frontend.py:366 / 366 | [x=1+2](imports/fold.py), Expression under `<fold>` | both |
| frontend.py:468 → 3258 / 468 → 3251 | [two reordered set displays](imports/sets.py), Module under `<set display>` | both |
| frontend.py:1156–1157 / same | [future annotations and an annotated parameter](imports/annotated.py), compile and exec under `<annotation>` | both |
| frontend.py:2164 / 2160 | [with in dead code](imports/manager.py), ast.parse of the with expansion | both |
| eval2.py:1422,1424 / 1318,1320 | [pass](imports/child.py), ast.parse of translated str under `<unknown>`, then compile of the adjusted Module | L2 |

The same frontend is reached for staged text via l1/staged.py:76,81,96 at both revisions, with L2 compiling the translated module on a miss. [staged.py](staged.py) sets compile to None around `exec('pass')` and restores it in finally. The dry-run process finishes with the original binding. Lowering in the evaluator process still fails with TypeError on both levels of both revisions. CPython prints 1. [dry_calls.py](dry_calls.py) forwards instead and exposes the extra L2 parse and compile on staged eval in [archive.jsonl](archive.jsonl).

**Dry-run process.** A first staged call starts a separate Python process on a cold cache. The store can be executed there too. Its module import finishes before the scan. [hit1.py](hit1.py) through [hit5.py](hit5.py) differ only in which invocation for the script or `<annotation>` raises. Each prints 1 on CPython. Both old and new evaluators exit 70 with the corresponding site visible in [stderr](hits.jsonl). The first two calls are via ast.parse.

| Input | HEAD | 06d1ead5 | Operation |
|---|---|---|---|
| [hit1](hit1.py) | scan.py:139 | 139 | parse the script for sites |
| [hit2](hit2.py) | annotations.py:564 | 535 | parse it for annotation owners |
| [hit3](hit3.py) | annotations.py:575 | 546 | compile source for the original code |
| [hit4](hit4.py) | annotations.py:443 | 415 | compile the future annotation template |
| [hit5](hit5.py) | annotations.py:601 | 562 | compile the generated evaluator |

[Even simpler scan](dry_scan.py) replaces compile with None before exec. [dry_exec.py](dry_exec.py) replaces exec with None before eval in a file with a future-annotated function. It reaches the exec half of annotations.py:443 / 415. Both print 1 on the pin and stop at 70 on all evaluator runs. The new compile at annotations.py:585 is guarded by `not replay`. evaluators_for_source passes replay=True. frontend.py:3441 / 3434 requires a replaced standard-library file, which the default program loader leaves to the host. The prelude and main parse happen before the program runs. diagnostics.py takes a bound compiler, and dryrun.py's explicit _REAL_COMPILE and _REAL_EXEC references were saved before the program. I found no further direct compiler or executor invocation in the named modules on these paths.

**Explicit builtin reads.** There is another distinction between calling a host compiler and recognising a program call. The _HOST_STATE tuples are captured at import, but eval1.py:2663 / 2680 and eval2.py:350 / 345 construct a fresh tuple from builtins.eval, exec and compile. [host.py](host.py) stores a single equality hook in both slots and calls locals(). Both levels at both revisions print compare locals twice before True. CPython prints only True. One slot alone gives one comparison. The subsequent `fn is builtins.compile` in staged_call (1886 / 1859 and 1531 / 1426) also reads the mutable attribute on a recognised staged call such as eval in dry_calls.py. That identity test itself calls no hook. [normal.py](normal.py) verifies the program can still import and explicitly call both replacements on HEAD, printing called twice as on CPython.

## B. Builtin calls and the D-80 test

[Full two-file diff from 178921ec](after_w170.diff). There are no hits for evaluator_callee, _class_call or _class_check in either evaluator. The only partial is the adjective in the L1 comprehension comment at 1023. L2 is byte-identical to w170. The entire L1 delta is the extended import and comment at 24, the saved constructor with its comment and two blank lines at 745–747, and the substitution at 755. Even the opening docstring is back. The two L1 paths (935, 2145) and L2's code_callee (120) use code_objects.callee, which special-cases code replacement and getattr/setattr, and passes the two predicates through. No callable wrapper or union or tuple walk from w171 remains.

test_async_define.py builds a four-element reference command, two five-element evaluator commands, and a singleton binary command. Thus len(cmd) == 1 selects exactly the binary here. The test compares status, the whole ordered output including events and the trailing newline, and stderr to fixed answers. It checks the reference independently. It would catch any change in those reference observables, a D-80 error replacing a host answer on either evaluator, or a host answer replacing the compiled error.

[Focused check](classcheck.py) ran the text fixture directly with its two additional arguments in separate processes, using only the constants and expected function copied from the test. [Results](classes.log) and [streams](classes.jsonl) match on all three Python legs. There are 77 ordinary lines plus two first-argument runs. Nineteen ordinary lines distinguish the two expected streams. For empty, base and raises in each predicate, the plain, before and nested rows differ. The after row short-circuits on int in both streams. The nineteenth is proxy-empty (class False versus the isinstance error). The extra runs require first False and first True on all Python legs. The binary must instead exit 70 with the named first-argument stop in stderr. That check does not demand an exact stderr or empty stdout, which does not let a successful CPython answer pass.

## C. Private ABC layout and the generated records

`git show 06d1ead5:runtime/src/abc.cpp | cmp - runtime/src/abc.cpp` succeeds. Both blobs are 52e8999f8e49a69e642144dd0105aa198ac95995. fill_abc at 404–414 sets heap_type with no prelude registration. call.cpp:2903–2909 tests static status or pointer membership in prelude_classes. A class statement spelling _abc_data in module _abc cannot confer either status. Its module is a separate attribute. Even a dotted name supplied to type() does not register a program class.

The layout, pattern and directory queries agree on that distinction. In types.cpp:2360–2429 flags come from the C base's heapflags with adjustments, offsets recurse to the base, sizes add slots to the C base's size, and collection flags are the class's writable flags. At 1761 dir uses the live dictionary for this class. At 2428–2434 registration can update its collection flags. The older final and `__new__` signature rows already had uses (core.cpp:32 and types.cpp:2720–2735). They are separate from w172's nine added records. A genuinely unused row cannot win a lookup for another key. call.cpp:2539–2549 compares the entire scope, separator and name even on a collision.

The numeric helpers themselves do not check c_type (call.cpp:2666–2678). For example table_has_own_allocator at types.cpp:850 can consult flags on the private type because its own builtin __new__ takes it outside statement_class (523–526, 827, 861). It tests bit 7, clear in 20992, so the added flags row does not change that answer.

**A rename makes the new records observable.** A program can rename an existing mutable C type. The key distinction is the identity of the renamed class. _ast.Add is exported by runtime/prelude/_ast.py and presented as native by imports.cpp:1090–1097 and types.cpp:4278–4287. Its original flags 22024 permit a write. set_type_name at 2090–2099 sets c->name to the supplied string verbatim, dots included, and leaves the class registered. table_name in call.cpp:2483 and the direct directory query use that changed name. See [rename.py](rename.py) below.

Before w172 there were no rows in the scope `_abc._abc_data:`. After the rename, merge_class_dict therefore fell back to the real attributes, including marker. Now the three new names make the table nonempty, suppressing marker. The new flags, sizes and offsets records also turn a missing metadata stop into an answer belonging to a different type. This is a new effect on a public AST node class. The general dependence on mutable names is older. These are source predictions pending the binary run.

**Kept test.** test_type_metadata.py:36–38 recomputes the reference tuple from the live private type on the test host. The pinned interpreter gives (20992, 48, 0, 0, 0). The binary tuple is fixed at (22016, 16, 0, 0, 0). Lines 80–94 require exactly one samples line whose first metadata tuple matches the reference. They replay it alone, require success, and check its entire line with the tuple replaced. All other complete lines compare literally. In type_metadata.txt the private value is sample 5 (scandir, traceback, Plain, Box and Generic precede it), type, MRO index 0. The type is final so this row has no second child tuple. The full-string replace is harmless here. This pins one matching row by value, without an independent assertion of its identity or a frozen CPython tuple. A second matching sample fails the count. I did not run the sweep.

## 4. Checking the four deferrals

[Runs of A239's own programs](history.jsonl) used each fixture's directory on PYTHONPATH. [Additional controls](step.tsv) include the w170 parent 29a4fc19 (before/) and w170 itself (step/) as well as 06d1ead5 and HEAD. The whole batch contains 23 commits after 06d1ead5 through HEAD. A pre-existing failure on one input does not establish that every related input already failed.

1. **Future import — older.** Both base launchers already executed the future import at lines 21 and 9 respectively, with PYTHONPATH in force. future/main.py prints only 17 on the pin. At both revisions both launchers print local future then exit 1 on missing all_feature_names. The path restriction comes too late for this import.
2. **Four L2 imports — older.** The same from-imports appear at eval2.py:1388–1391 in the base and 1492–1495 now. hooks/log.py gives finder child, child, done on CPython and current L1. Both L2 versions insert lifetimes.lifetimes, lower.to_l2, bound.bound, views.views under pipeline.l2 before child. The base also exposed builtins in both legs and pipeline.l2.eval2 at L2 shutdown. Those extra calls have gone. Both L2 versions print blocked in deny.py and finder pipeline.l2.bound then blocked in finder.py, where the pin and both L1 versions print child.
3. **Same-name local module — mixed, with a w170 regression.** gcprobe/main.py prints local then 29 on the pin. The base imports the local pathlib during startup (l1/run.py:32 and l2/run.py:16) and exits 1 because it has no Path. HEAD instead exits 0 printing None from the cached host module. [late.py](late.py) puts that same fixture on the path from inside the program. Both revisions then print None on both levels. This confirms older cache leakage. But the PYTHONPATH case now also loses files that used to work.
4. **Replaced builtins — mixed, with batch regressions.** binding.py's final `*args, = [0]` prints [0] on CPython and catches TypeError on every evaluator version tested with that fixture. Base eval1.py:2654 already used range(before). The old use happened after obtaining the iterator. This order matters. The opening rule in docs/reviews/review-log.md also explicitly gives replacing a builtin as an example of ordinary older code. Age alone would not justify labelling all such replacements exotic.

### Cases that passed before

* **Local module.** Set PYTHONPATH to [shadow/](shadow/). [subprocess.py](shadow/subprocess.py) contains only `value = 29`. [main.py](shadow/main.py) imports subprocess and prints `getattr(subprocess, "value", None)`. CPython, base and the w170 parent print 29. Both levels since w170 print None. Unlike the pathlib fixture, this module prints nothing during import and need not implement any launcher API for the base to succeed. The parent imported staging.run on the inherited path. w170 imports subprocess under the restricted path and leaves that host module in sys.modules when restoring the path. ModuleSystem.activate removes entries only in closure mode.
* **Unpack.** [range_bad.py](range_bad.py) assigns `builtins.range = {}.__getitem__`, tries `x, y = 0` and prints the caught class. CPython, base and the w170 parent print TypeError. Both levels from w170 print KeyError. The cold factory at eval1.py:2646 now looks up range before UNPACK_SEQUENCE ever sees 0. [range_del.py](range_del.py) instead deletes range and changes TypeError to NameError on HEAD. This is a new path even though a successful iterator acquisition could already expose range.
* **Exception handler.** [handle.py](handle.py) sets builtins.issubclass to None and catches ZeroDivisionError from 1/0. CPython and both base legs print 1. Both HEAD legs fail with TypeError. w168 (80fdbe04) replaced the old isinstance and MRO check at eval1.py:2465 with _matches → _except_classes, now 2476 and 2335–2337. L2's match delegates to it. The new validation invokes the replaced issubclass. This is independent of the removed w171 interception.

## For the integrator to run

I made no binary. These are the two small checks for the runtime question. The first is the discriminating regression check. [CPython output](rename.out) was measured on the pin.

```python
from _ast import Add
Add.marker = 1
Add.__name__ = "_abc._abc_data"
print("marker" in dir(Add))
print(Add.__flags__, Add.__basicsize__, Add.__itemsize__, Add.__dictoffset__, Add.__weakrefoffset__)
```

CPython prints

```text
True
22024 24 0 16 -32
```

I predict HEAD prints False then 20992 48 0 0 0. The first line independently tests a previously working observation even if the second stops on the old binary. The assignment of marker precedes the rename so it does not depend on mutability checks under the new key.

[Control program](private.py) for the private object and a program class with the same displayed module and name

```python
import abc
from collections.abc import Sequence
v = abc.ABC._abc_impl
t = type(v)
print(t.__flags__, t.__basicsize__, t.__itemsize__, t.__dictoffset__, t.__weakrefoffset__)
t.marker = 1
print("marker" in dir(t))
Sequence.register(t)
match v:
    case [*_]: print("sequence")
    case _: print("other")
class _abc_data:
    __module__ = "_abc"
    marker = 1
t = _abc_data
print("marker" in dir(t), t.__flags__, t.__basicsize__, t.__itemsize__, t.__dictoffset__, t.__weakrefoffset__)
```

[CPython](private.out) prints

```text
20992 48 0 0 0
True
sequence
True 22044 16 0 -1 -32
```

The agreed compiled difference is confined to the first line, 22016 16 0 0 0.

## Decisions

1. **A — hold.** All three specific A239 repairs work. To close the remaining batch paths, use a startup-bound host compile in eval2._pep695 and frontend._parse. In dryrun.py, after _program_modules and before scanning any sources, restore the tool’s own builtins.compile = _compile and builtins.exec = _exec for its remaining work, including annotation generation. These wrappers already delegate tool calls to the saved host functions. Capturing ast.parse alone would leave its compile lookup mutable. Protecting only the first scan would move the failure in scan_once.py to the next parse. Preserve byte decoding and the new alias semantics. Require alias.py to print T and bytes_import.py and scan_once.py to print 1 on both levels. The other older sites are listed separately for disposition under the review rule.
2. **B — accept.** The interception is gone and the kept test separates the answers correctly.
3. **C — hold.** Keep abc.cpp and the private sweep split. To remove the new collision exactly, drop only abc.ABC._abc_impl from the new samples.extend in tools/cpython_names.py, restore the base's explicit final and __new__ signature recording for that type, and regenerate cpython_names.inc. This restores the old directory result and old named metadata stop for the renamed C class. A fuller repair would use a stable original C key for metadata and preserve live additions in dir. Confirm the first line of rename.py is True and the private control has only its agreed difference.
4. **Classification — hold.** Keep the older future-import and L2 hook findings separate. Record the new cases as step defects. Capture range privately for unpack_iterable and the real issubclass for the evaluators' internal checks, leaving program lookups alone. Keep launcher dependencies on the restricted path and retain their private references. Before program imports, remove launcher-only cache entries shadowed by program files, including affected package children, preserving interpreter startup entries. Verify shadow/main, gcprobe/main, range_bad, binding and handle against the pin and keep the startup isolation controls passing. The additional compile cases are covered by decision 1.
