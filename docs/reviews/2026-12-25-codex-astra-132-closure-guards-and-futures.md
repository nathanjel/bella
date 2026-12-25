# A132 independent conformance review

Review in progress. Pinned Linux CPython 3.15.2, seed 0. Scanner at 0d899458 compared with its parent obtained by git show. Runtime under review is the uncommitted futures and _interpreters step relative to HEAD. All paths below are relative to val/a132 unless otherwise noted. No lock regeneration or network.

## Whole-program runs

From the repository root, `source val/a132/env`, `build_probe fut`, then `.venv/bin/python val/a132/compare.py fut surface states callback wait map`. The shell helper checks df, sets BELLA_ORACLE=off and invokes val/wbuild.py a132. The build cache uses local reflink copies of content-keyed entries. compare.py runs the pin with -P -s, both default evaluators and the executable with identical arguments, and saves status, stdout and stderr in results/*.json.

All five fut.py runs matched on all four legs, including 45,536 bytes of state output. The generator in states runs all 64 length-three sequences of cancel, set_running_or_notify_cancel, set_result, set_exception on Future and a subclass, including illegal transitions. Every prefix polls both accessors at zero. Pending raised TimeoutError immediately. The callback runs include exceptions before and after completion, log level and exception class, nested registration and an escaping KeyboardInterrupt. wait covers empty inputs, each state, duplicates and mixed completions, all three return modes and an invalid mode, plus as_completed, zero timeouts and waiter cleanup. map covers a synchronous submit, positional and keyword calls, unbuffered and buffered iteration, invalid buffers, failure, generator close, shutdown and both context exits. surface walks the public _base inventory including re-exports, constants, errors, LOGGER, the named tuple and generic specialization. No worker was started.

## Scanner evidence

The generator and hook run via `.venv/bin/python -P -s val/a132/gen.py` after sourcing env. previous.py is d91f08f from `git show HEAD~1:tools/closure.py`. Each generated directory contains the exact input. Each was loaded by filename in its own pinned -P -s process. hook.py records the caller filename, line and absolute import request before delegating, including cache hits, attempted imports and dotted prefixes. The comparison unit is a distinct (case, line, target), counting repeated loop calls once. Only the scanned file's own calls count. An error after a call does not erase it. observations.jsonl has full traces and completion status. misses.tsv gives every missing or dead site and both verdicts. For ordinary generated inputs I used the ntpath importer identity and its actual omitted set {nt, _winapi}, blocked as in D-20. The +impl rows add the ledger's optional cpython fact. The current manifest does not enable that fact. Tests of other sibling contents point only the scanner's STDLIB_DIR at a local tree, using the exact package path check. They test the algorithm under changed inputs, separately from the installed pin.

### G1. Platform writes through aliases still leave stale facts

```py
import sys
def set_it(m): setattr(m, 'platform'.lower(), 'win32')
set_it(sys)
if sys.platform == 'win32': import math
```

The pin requests math. Both scanners mark it dead, also in deferred bodies. _unwritten_facts skips a computed setter whose first argument is a name outside its top-level alias set. A parameter, a local import, an unpacked alias, a comprehension variable or a match capture can be the real module. Even shorter, replace the middle two lines with `vars(sys).update(platform='win32')`. That call, a saved setter, argument unpacking, direct __setattr__, writing via a saved dict or its __setitem__ all escape the syntax test. os.name behaves likewise. Older defect, partially repaired for direct stores including annotated and augmented stores, literal setattr, simple module aliases and direct dictionary subscripts. The same issue **newly** kills edges for the opt-in implementation comparison. For example

```py
import sys
i = sys.implementation
k = 'name'
setattr(i, k, 'pypy')
if sys.implementation.name == 'pypy': import math
```

The parent keeps this guarded. The new evaluator knows the nested module reference but the invalidator's alias set does not include i.

### G2. Rebinding the name can bypass both passes

```py
import sys
from types import SimpleNamespace
if (sys := SimpleNamespace(platform='win32')): pass
if sys.platform == 'win32': import math
```

The hook sees math. Both scans say dead. _ModuleEnv handles the branches but never applies stores in the test. The same lost store occurs inside a simple assignment's right hand side, including a comprehension or consumed generator, and inside a function default. A standalone walrus expression and an ordinary for target lose the fact correctly. Binding via globals() also escapes. A called function or executed class containing `global sys` and assigning that namespace invalidates final but leaves the subsequent module guard stale. These are older for sys.platform and os.name, newly exposed for opt-in implementation.name and for flags inferred from import failure. The detailed table distinguishes top-level, loop, class and deferred cases.

### G3. A cached omitted module makes both new deductions false

```py
import sys
getattr(sys, 'modules')['nt'] = sys
try: import nt
except ImportError: pass
else: import math
```

Case 0970 completes on the pin. The cache wins before lookup, so line 5 runs. HEAD says dead, the parent eager. For the flag alone, initialise `f=True`, replace `pass` by `f=False` and replace the last line by `if f: import math`. HEAD says dead, the parent guarded. Cases 0827–0828 and 0830 show both errors together, including via `vars(sys)['modules']` and `attrgetter`. The scanner disables this proof for the literal attribute or import alias (0826 and 0829), but misses computed access. This affects the ordinary omission set, without adding any platform facts. A different module can also seed the cache (1010–1011 use an explicitly supplied omission set). These are scanner counterexamples with synthetic texts, not a claim that the installed ntpath performs the write.

### G4. The installed asyncio initializer can take the dead Windows branch

```py
import sys, types
p = types.ModuleType('asyncio.threads')
p.__all__ = ('threads', 'sys')
p.threads = p
p.sys = types.SimpleNamespace(platform='win32')
sys.modules[p.__name__] = p
import asyncio
```

This driver (1013) runs the **actual pinned** `asyncio/__init__.py`. The star at line 23 supplies both the package global needed to construct the combined export list and a replacement for the initializer's `sys`. The real sys.platform remains linux. At line 45 the hook records `asyncio.windows_events`, then its own platform check raises ImportError. In 1014 a second cache entry supplies that module with a self-export named `windows_events`, and the entire import succeeds. Both sites (package prefix and leaf on the same line) are dead at HEAD and guarded in the parent. The earlier unmodified cold import 1007 succeeds with no miss. The new proof assumes that the loaded sibling has the exports of its file, which the cache need not guarantee.

### G5. A literal tuple can be replaced without an ast.Name store

In the substitute asyncio tree, the smallest pair I used is

```py
# asyncio/__init__.py
x = False
from .peer import *
if x: import math
```

```py
# asyncio/peer.py
x = True
__all__ = ()
globals()['__all__'] = ('x',)
```

Case 1031 completes and imports math. HEAD dead, parent guarded. An ordinary `from .leaf import names as __all__` with `names=('x',)` in leaf.py suffices too (1029). Alias names, match captures (1030), handler targets cleared on exit (0989) and decorated definitions (0994–0995) are stored outside ast.Name. A helper can publish into the namespace (1032). There is also a separate effect even with accurate literal exports. In 1002, fetching an exported name calls the sibling's __getattr__, which mutates sys.platform. The star fails to invalidate sys, exposing G1 across a module boundary.

Cases 1015–1028 complete with no miss for a tuple, list, tuple/list concatenation, += of a name, append, extend, conditional definition or addition, explicit deletion, a definition following imports, no definition, and two nested stars. The unknown cases fall back to forgetting public names. Cases 1034–1043 pair an empty tuple with a hidden update. Only the exact package name and initializer path enable the new narrowing. A same-named off-path package, another package, a child module and a different name at the matching path all keep the guard. The local tree substitutes the scanner's library root only for the path-matching experiments. No installed sibling source was edited.

### G6. A function can read a builtin before the inferred flag exists

```py
def use():
    if len: import math
use()
try: import nt
except ImportError: len = False
```

Case 1263, no cache manipulation and no platform override. The function runs before the handler, so its global lookup finds the builtin. CPython imports math. HEAD dead, parent lazy. Moving the call after the handler (1264) makes the deduction correct. The scanner applies the final environment to the body regardless of when the call occurs. A plain later assignment has the same underlying problem in both versions.

The 198 probe cases 1044–1241 combine single, aliased, multi-statement, comma, dotted, from and suppressed imports with nine handler forms, each with and without finally. There is no missed import in that grid. In particular a wrong handler or a re-raise can end execution, and finally still runs. HEAD prunes the else for one matching named handler and one plain omitted import, including an alias. It infers the flag only for a sole simple assignment of True, False or None, with no exception target or finally. See also 0678–0821 for exception targets, tuples and except*. Cases 1242–1262 check a previously defined reader, early and late calls, duplicate assignments and both cache spellings. Multiple explicit bindings keep the reader uncertain. The hidden cache still defeats the proof, including with finally (1262). A reader of an otherwise unbound flag after cached success raises NameError in 1249 and 1256.

### G7. Direct writes leave builtin membership stale

```py
import sys
sys.builtin_module_names = ()
if 'posix' not in sys.builtin_module_names: import sys
```

Case 2040 completes. Both versions mark line 3 dead. This is a second request for a cached module. Cases 2053–2054 reverse the membership test or compute the setter key. In 0661–0662 math is requested and then fails to load. The invalidator changes the facts dictionary but membership uses the separate builtin_present and builtin_absent sets. This older issue survives even when the store is syntactically obvious.

### Reductions for G1 and G2 and the implementation-name comparison

These inputs isolate the failing guard from the surrounding generator contexts. Each executes the last import. HEAD says dead in all four.

```py
# 2035, G1, parent dead
import sys
vars(sys).update(platform='win32')
if sys.platform == 'win32': import math
```

```py
# 2037, G2, parent dead
x = False
y = (x := True)
if x: import math
```

```py
# 2038, G1 with the optional fact, parent guarded
import sys
vars(sys.implementation).update(name='pypy')
if sys.implementation.name == 'pypy': import math
```

```py
# 2039, G2 with an inferred flag, parent guarded
try: import nt
except ImportError: f = False
y = (f := True)
if f: import math
```

2058–2059 also reduce the computed setter through an alias and a replacement sys for the optional fact. For a direct store (0000) or an augmented store (2052), HEAD correctly keeps a site the parent killed.

All 768 simple comparison cases completed without a missed site (1265–1648 and 1650–2033). They cross two fact settings, four spellings of the comparison string, six ways to obtain the value and sixteen comparisons. With the optional fact, direct access and module-level aliases of the object or name decide equality and inequality against third names, including reversed operands, negation and a decisively false link in a chain. Both cpython and bella remain possible as D-16 requires. Tuple membership, identity, ordering, a function-local alias, a from-import and platform.python_implementation() stay undecided here. There is no independent failure in the simple third-name test. Its new misses depend on stale input as in G1/G2 or the driver in 1009.

### G8. A boolean expression used as a value loses its operand

```py
if (0 or 2) == 2: import math
```

Both versions say dead in 2041 and in 2042 with `1 and 2`. The evaluator returns True for the inner expression where Python returns 2. That also explains 0663–0664, 0967 and the two implementation-name cases 1649 and 2034. In `(sys.implementation.name or 'x') == 'cpython'` the second operand alone makes the inner truth certain. Its value is still the first operand on the pin. This fails even without the optional fact.

### G9. Star fallback can overlook explicit private exports

```py
# __init__.py
_x = False
from .peer import *
if _x: import math
```

```py
# peer.py
_x = True
__all__ = ['_x']
```

Cases 1005 and 2056. Both scanners mark math dead. A list falls outside the tuple proof. The fallback invalidates public names only, while an explicit export list can include private names. This is older than the asyncio special case.

### G10. Other old guard errors in the saved inputs

Each example completes. Both versions classify the import dead.

* 2043 uses `x=10000` followed by `if x is 10000: import math`. The two AST constants have different identities during the scan. The pin shares the compiled constant. This is a pin observation, with a SyntaxWarning.
* 2044 enters the import on the second iteration. The scanner uses the first entry's value throughout.
* 2050 uses a comprehension variable shadowing a false module global. The conditional expression sees the local value on the pin.
* 2046 is the older form of G6. Replace its try and handler with `len=False`. Both versions apply that later binding too early.

```py
# 2044
x = False
while True:
    if x: import math; break
    x = True
```

```py
# 2050
x = False
[__import__('math') if x else None for x in [True]]
```

### G11. Literal imports in expressions skipped by the visitor

Both versions omit the following sites entirely. Each block below is independent.

```py
# 0668, match guard
match 1:
    case _ if __import__('math'): import errno
```

```py
# 0671, evaluated annotation
def f(x: __import__('math')): pass
f.__annotations__
```

```py
# 0672, evaluated type parameter bound
class C[T: __import__('math')]: pass
C.__type_params__[0].__bound__
```

```py
# 0673, exception selector
try: raise KeyError
except __import__('builtins').KeyError: import math
```

The absent request in 0673 is builtins. The body import is present. In 0672 the hook also records two implicit requests for typing at line 1, one distinct site. This accounts for the fifth absent site. I separate that interpreter-generated request from the four explicit literal calls.

### Scanner totals

The extended generator preserves 0000–1012 and adds the cases through 2059. The observations now also store both scanners' classifications. I checked the parent file against `git show HEAD~1:tools/closure.py`. Of 2,060 runs, 1,990 completed. The others include deliberately uncaught exceptions. Of 5,218 distinct requested sites, **404 were dead and 5 absent** in the current scan. These 409 rows span 403 programs. They include repeated variations, dotted prefixes and failed attempts. 225 dead and all 5 absent were already missed by the parent. Of the 179 newly dead, the parent had 121 guarded, 51 lazy and 7 eager. 104 of the 179 require the added implementation fact. The remaining 75 include simulated package trees and driver cases. These counts measure the test corpus, not distinct defects or failures in 179 installed modules.

**Kept but unobserved, 2,096.**

## Whole-program follow-up

### F1. The first read of a pool name reaches its named stop

I checked all 31 saved lazy.py runs in results/lazy-*.json. CPython and both evaluators agree throughout. The three pools are thread, process and interpreter. On each, getattr returns the executor class and hasattr returns True on the pin. importlib.import_module returns the submodule and plain __import__ returns concurrent. In all twelve compiled runs the output matches up to that operation, then the executable exits 70 with `bella: not implemented: importing 'concurrent.futures.<pool>' (the standard library: step 3b)`. inspect.getmembers forces interpreter first and stops there. These are the declared pool boundaries in manifest.toml. No worker ran. The dir and module dictionary probes agree, and copying or deep-copying each unforced proxy itself raises TypeError without importing its pool.

### F2. Substituting a pool module works

For each pool, lazy.py cache installs a types.ModuleType with a unique sentinel under the executor name before the first read. Both import APIs with the submodule requested return that exact module. Resolving the executor stores the sentinel in the package, and deleting the module cache entry leaves the resolved binding intact. A module missing the name gives ImportError, then succeeds after the attribute is added. A prior None cache entry gives ModuleNotFoundError and replacement allows a retry. All nine runs agree across the four legs, including identities. This is a legitimate successful resolution from the cache.

### F3. Exception copies agree. Pickling stops at the module import

After sourcing env, I used `build_probe more` (94 GB available) and `.venv/bin/python val/a132/compare.py more copy pickle`. See results/more-copy.json and results/more-pickle.json. For CancelledError, InvalidStateError, BrokenExecutor, TimeoutError and _base.Error, copy.copy of an instance returns its original class on all legs. The class-only pickle round trips agree on the pin, L1 and L2 for protocols 0–5. TimeoutError comes back as OSError for 0–2 and TimeoutError for 3–5. Each other class survives all six. The compiled run exits 70 on importing pickle (step 3b), before any round trip. Section 7 places pickle in P2+. There is no compiled pickle class result to compare.

The exact saved-file count for F1–F3 is **30** lazy.py runs (correcting 31 above), plus two more.py runs. The 30 include the earlier pickle probe.

### I1. A named stop can precede an ordinary main-interpreter error

```py
import _interpreters as a
a.run_string(0, '\0')
```

With a NUL in the script the pin raises SyntaxError in the main interpreter. The compiled program exits 70 with `bella: not implemented: _interpreters.run_string (subinterpreters)`. For the measured leading-NUL variant use `a.run_string(0, '\0pass')` (matrix 527). A minimal wrong-type case is `a.call(0, None)` (283). The pin raises TypeError and the executable stops by name. No second interpreter is needed for either error.

| Pin error | Calls with ID 0 that stopped by name | Matrix rows |
|---|---|---|
| TypeError | exec (7), run_func (10), call (9), set___main___attrs (1) | e.g. 279, 281, 283, 529 |
| ValueError | exec and run_func on a function requiring an argument, set___main___attrs on an empty dict or a NUL key | 309, 311, 392, 530 |
| SyntaxError | exec and run_string with leading, embedded or trailing NUL | 219, 225, 525–528 |

These **37** ordinary errors depend on reaching validation after ID lookup. For example, changing the ID in row 219 from 0 to 1 (220) gets InterpreterNotFoundError first. The distinction matters for disposition. The requested cutoff is needing a second interpreter. The comment at the top of runtime/src/interpreters.cpp places the current stop earlier, before looking up any ID. By that narrower implementation contract I saw no premature stop in argument parsing or ID conversion. I1 is the observable difference under the requested cutoff.

Separately, 22 calls on the main interpreter reached InterpreterError on the pin (including destroy(0), restricted get_config and attempts to execute while already running). Another 63 requests for nonexistent IDs reached InterpreterNotFoundError. All stopped by the correct name compiled. These interpreter-state errors are separate from the 37 ordinary errors.

### I2. No compiled operation returned silently

The pin does sometimes accept surprising input. For example, `a.new_config(gil='own\0bad')` returns SimpleNamespace without error, while `a.new_config('legacy\0bad')` raises ValueError (520–521). The compiled program stops on the first and raises ValueError on the second. A NUL-containing string is also an ordinary object for is_shareable (96), and a list is legal as a truth argument to list_all (497). Across 19 successful reference calls in the matrix, the compiled program always stopped by name. I found **zero silent compiled returns**, including in a separate set of 18 well-shaped compiled calls, one per module function. The successful fake-pool cases in F2 are separate from these operations.

### Reproducing the native checks

Source env as above. The existing api-a132 was byte-identical to the completed executable in the local build cache. I restored its missing user execute permission. To rebuild use build_probe api and build_probe more separately, checking free space for each. Run `.venv/bin/python -P -s val/a132/check_api.py`. The driver rechecks the saved pin observations, compares function, index and error or result class, checks the exact exit 70 and stderr at each stop and restarts at the next row. api.tsv gives the comparison per call. The input to a particular row can be run with e.g. `.venv/bin/python -P -s val/a132/more.py matrix 219 220` and `val/a132/more-a132 matrix 219 220`. The upper index is exclusive. results/api-isolated.json holds individual fresh-process replays of the 78 stops other than missing IDs. results/api-stops.json holds the 18 compiled controls.

There are 226 arity, 307 ID, 320 type, 302 configuration and 533 further matrix rows. Of **1,688** comparisons (including four buffer type/descriptor checks), 1,547 matched exception classes, 141 stopped with the correct operation name, and none returned a different error class. The stops break down as 37 ordinary errors, 22 InterpreterError, 63 InterpreterNotFoundError and 19 pin successes. The 18 controls are additional. I tested extra, missing and unknown arguments, bad types and protocols, signed 64-bit limits and larger integers, NUL-containing strings, dictionary and tuple arguments, configuration fields, and failing truth/index conversions. For no-argument functions a wrong type or value necessarily also violates arity. For is_shareable any single object is legal.

## Final scanner rerun

### G12. Replacing the importer through setattr defeats the omitted-import proof

```py
import builtins
setattr(builtins, '__import__', lambda *a: 1)
try: import nt
except ImportError: pass
else: import math
```

Case 2060. Both import statements call the replacement and return normally. These are executed requests with a supplied answer, not module loads from disk. HEAD marks math dead, the parent eager. D-35 covers calls to a replaced importer from Python text. The direct attribute store in 0831 disables pruning. A call to setattr is invisible to the check for an attribute node.

A recording importer loses control when the input replaces it. I added a profile callback in hook.py for these two replacement probes to record the replacement's own calls. It recovered three requests in 0831. I then reran every input, including 2060. The following **final totals supersede the earlier scanner totals**. final.log, observations.jsonl and misses.tsv refer to this run.

| Measure | Final count |
|---|---:|
| Programs / completed normally | 2,061 / 1,991 |
| Distinct requested sites | 5,224 |
| Programs with a miss | 404 |
| Dead / absent | 405 / 5 |
| Missed by both versions | 230 |
| Newly dead, previously guarded / lazy / eager | 121 / 51 / 8 |
| Newly dead with manifest facts / optional implementation fact | 76 / 104 |
| Kept but unobserved | 2,093 |

## Completion checks

The standalone two-line I1 reproducer is nul.py. I checked disk space (92 GB available), built it with build_probe nul, and confirmed the uncaught SyntaxError on the pin (exit 1) and the named run_string stop (exit 70) with empty stdout on both. See results/nul-.json. The standalone run is additional to the matrix.

`.venv/bin/python -P -s val/a132/verify.py` reconciles the final traces and scanner verdicts with every row of misses.tsv, checks the 37 four-leg recordings (five fut, thirty lazy, two more), and checks the native counts, individual replays and named controls. It passed. The review is complete for the scope below.

## Findings in order of importance

1. **G4, installed asyncio.** An ordinary cache substitution changes which platform branch the installed initializer takes. HEAD drops an executed standard-library import which the parent kept. The successful run in 1014 is the strongest concrete example.
2. **I1, native error ordering.** On the main interpreter 37 ordinary errors become hard stops. The minimal NUL script and wrong callable need no second interpreter. The implementation currently stops at ID lookup. No error-class mismatch was found before that point.
3. **G3, G6 and G12, omitted imports.** Computed cache access or a replacement importer can make the else reachable. A previously called function can see a builtin before a handler binds its flag. These are new misses under the ordinary manifest facts.
4. **G1, G2 and G7, stale guard values.** Older alias, rebinding and builtin membership problems remain. HEAD repairs many direct writes but newly exposes stale values to the inferred flag and opt-in implementation-name proofs. Simple implementation-name comparisons alone passed.
5. **G8, G10 and G11, older scanner issues.** Operand values, iteration, scope, identity and skips in expression traversal produce independent misses, including a one-line constant guard.
6. **G5 and G9, sibling export analysis.** Hidden changes to a tuple definition and import side effects expose new misses in substitute asyncio trees. The private-name fallback is older. The special rule stayed within its intended package and path.
7. **F1–F3 and I2, expected boundaries.** All three uncached pools and pickle stop by name. Cached substitutes and exception copies agree. Every native operation reached its named stop in the separate controls. No compiled native call silently succeeded.

## What was not checked

* No second interpreter was created. No real worker, pool execution, cross-interpreter transfer, concurrent scheduling or main-interpreter reference-count manipulation was attempted. Positive nonexistent IDs test lookup failure only.
* Native comparisons cover error and result classes and the stop diagnostic. They do not establish equality of exception text, traceback details, return contents, or all argument combinations. The native matrix compared the pin with C++ only. L1 and L2 were checked for the futures runs.
* Compiled pickle round trips and execution beyond the three pool stops could not be observed. No pickle byte comparison was made.
* Scanner results measure scan_module against executed requests from the selected file. They do not establish that the whole build loses a module reachable elsewhere. No alternate platform, other Python version, exhaustive syntax or mutation search, full installed-library sweep, closure regeneration, target builds or repository-wide suite was run. The modified sibling texts and the opt-in implementation fact are experiments. The ordinary cold installed asyncio import had no miss.
* The work was offline. No CI or remote checks were made. No tracked files, Git state or library sources were changed.
