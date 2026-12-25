# A136 guard review

**The change introduces false dead imports.** I found 15 newly missed sites across the extra cases. Fourteen reproduce without even the omission policy. The 170 tools tests pass. The shortest import-statement regression I found is more/0038.

```py
__module__=False
class C:
 if (__module__ or 2)!=2:import math
```

The hook sees math at line 3 and the module completes. HEAD says eager. The new scanner says dead. The class body sees its own module name. The scanner uses the module-level False and now propagates 2. See A6 for the scope issue and A5 for a function example.

[All extra misses](MISSES.md) · [Library edge comparison](precision.tsv) · [Repair removal matrix](MUTATIONS.md)

Independent, offline review of the uncommitted scanner against 0eb0f70e2bfb02b23393d9232e64a1169d22f91f. I read CLAUDE.md, both review logs, the tracked diff and the three new test files. All scratch paths here are relative to val/a136. before.py comes from `git show HEAD:tools/closure.py`. I use the manifest platform facts and the kept test's ntpath identity and omissions for standalone programs. The pin is Linux CPython 3.15.2. The unit is a distinct (input, line, absolute target), including attempted requests, cache hits and dotted prefixes.

The author's last 14-module comparison imports step1 as its baseline (val/w74/confirm.py). I compared directly against HEAD, including new sites. I separate tests of synthetic sibling files from single-module results.

## A1. New dead sites from preserving operands

```py
x=False
g=globals()
g |= {'x':True}
if (x or 2)==1: import math
```

small/0014, hook math at 4, completed. HEAD eager, working tree dead. The old evaluator conflated 2 and True, accidentally keeping this edge. The new one correctly returns 2 **given the wrong x**. Augmented assignment reads and mutates the saved dictionary even though the AST target is Store. The membership check in small/0005 is unnecessary. The same stale fact also kills a direct guard in both versions.

```py
import typing
typing.TYPE_CHECKING=True
if (None or typing).TYPE_CHECKING: import math
```

small/0017, math at 3, guarded → dead. Propagating the module reference activates a hardcoded False even when the file visibly changes that attribute. The direct form (0016) was already dead. In 0015 replacing sys in the cache then importing it again similarly defeats a propagated module reference. Another newly enabled comparison, `x is ...` after the same dictionary union with Ellipsis, changes guarded → dead (0026, math at 4). Singleton identity itself is sound on actual constants.

## A2. A plain class definition does not prove what the call returned

```py
import sys
class C: a=0
C.__new__=lambda c: sys
x=C()
setattr(x,'platform'.lower(),'win32')
if sys.platform=='win32': import math
```

small/0000, math at 6, dead → dead. The binding count and syntactically constant body permit a later change to C.__new__. The class can also stay plain while a function rebinds global x (0001, math at 9). _plain_instance checks top-level names per statement and the location of the use, missing the nested global store. Clearing the binding fact for x does not clear the separate sys.platform fact.

## A3. Namespace reads can return the namespace itself

```py
x=False
g=globals()
g['g'].update(x=True)
if x: import math
```

small/0002, math at 4, dead → dead. Membership in an ordinary dict is a read, but a subscript can yield the same mutable object. The pass marks the receiver read-only and ignores the result. Zero actual arguments via `vars(*())['x']=True` (0003, math at 3) bypasses the zero-argument check. A saved function imported as `from builtins import globals as g` (0004) escapes the ast.Name check. Neither is new.

## A4. Cache and importer writes can still make a probe succeed

```py
import sys
d=getattr(sys,'mod'+'ules')
d |= {'nt':sys}
try: import nt
except ImportError: pass
else: import math
```

small/0007, hook sys 1, nt 4, math 6, ok. Both mark math dead. _computed_dictionary_write requires a subscript store or a short list of method names. Dict union assignment needs neither. _may_supply_import does not fold the split string. The same union on a computed sys dictionary changes platform (0006, math 4 dead in both). The cache entry overrides the hook's None.

```py
import builtins
getattr(builtins,'set'+'attr')(builtins,'__im'+'port__',lambda *a: 1)
try: import nt
except ImportError: pass
else: import math
```

small/0008. The kept profiler sees nt 3 and math 5 reach the replacement, ok. Both scans say dead for math. There is no dictionary receiver and neither reflective name is a single literal.

## A5. A function can see an implicit module binding before a single assignment

```py
def f():
 if (__file__ or 2)!=2: import math
f()
__file__=False
```

neighbours/0188, math 2, lazy → dead, ok. No reflective call, foreign mutation, package substitution or optional fact. The final environment assumes that before the one source binding the lookup either fails or finds a known builtin. The loader already set __file__. The old Boolean result coincidentally kept this edge. The direct `if __file__:` version (0149) and the flag inferred from `try: import nt` with `except ImportError: __file__=False` (0150) are dead in both. The builtins dictionary visible at run time can also grow in this same module (`import builtins`, `builtins.flag=True`, 0185–0187). The __spec__ control is fixed because it also names a builtin module attribute. __cached__ raised NameError on this pin.

## A6. Class lookup has extra bindings and mangles private names

```py
__module__=False
class C:
 if __module__: import math
```

neighbours/0310, math 3 dead → dead. The class namespace is seeded by the interpreter. __qualname__, __firstlineno__, the __class__ cell and a metaclass's __prepare__ also defeat the assumption that _locals_of sees all bindings (0308–0312).

```py
__x=False
_C__x=True
class C:
 if (__x or 2)==1: import math
```

0269, math 4 eager → dead. The direct form small/0020 is dead in both. CPython looks up _C__x. The AST contains __x. This affects the new store analysis too.

```py
_C__x=False
class C:
 def f(self):
  def g(a=(__x:=True)): pass
  if _C__x: import math
C().f()
```

small/0025, math 5 dead in both. walrus_targets sees __x, so _names_in misses the local _C__x. A global declaration inside a method can also write the mangled module name (neighbours/0056). Ordinary defaults, decorators, global and nonlocal controls worked.

## A7. The builtin star proof can use the wrong export set

```py
import sys
_x=False
sys.__all__=('_x',)
sys._x=True
from sys import *
if _x: import math
```

neighbours/0147, math 6, dead → dead. The scanner asks its own unmodified builtin for exports. The scanned file can change them itself. A public name needs only the new attribute (0102). No helper module changes the facts. With a propagated Boolean operand the public example becomes a new miss (small/0027). The file-based unknown fallback itself kept the private list and tuple controls.

## A8. A literal __all__ is not a complete export proof

Synthetic package test, separate from the installed pin. In small/0018 the two files are

```py
# asyncio/__init__.py
x=False
from .peer import *
if x: import math
```

```py
# asyncio/peer.py
x=True
__all__=()
import sys
sys.modules[__name__].__dict__.update(__all__=('x',))
```

The hook sees asyncio and asyncio.peer at 2 then math at 3. Both scans say dead for math. The keyword to update is neither a Name nor a store to a literal subscript or attribute. A function's __globals__ and a computed key work too (0082–0086, 0128–0132). These inputs test changed sibling sources. The installed streams.py:1,12 uses only the literal tuple and a literal addition under AF_UNIX. reach.py compared the proof with the pin's actual seven exports including both Unix names. The sets agree. The exception checks the installed path, not the shape of the condition. Union over either path is sufficient for those immutable tuple additions.

## A9. A dictionary read method exposes its receiver

```py
import sys
sys.__dict__.get.__self__.update(platform='win32')
if (0 or sys).platform=='win32':import math
```

more/0045, math 3 guarded → dead. _unwritten_facts treats the attribute access to get, items, keys or values as a read immediately, even when the method is never called. Its __self__ is writable. The direct sys.platform form fails for all four methods before and after (more/0000–0003). Computed dictionary aliases, conditionals, a for binding, operator.setitem, __ior__ and dict.__init__ also escape, including for sys.builtin_module_names (neighbours/0215–0230, see exact rows below). With a supplied nt, the paired math and errno requests show that both the else and flag deductions fail in nine more programs (more/0022–0027, 0031–0033).

A cache substitution by the **initializer itself** bypasses the new asyncio switch (more/0034). Its peer file is just `__all__=()`. The executed text is

```py
import sys
x=False
sys.x=True
sys.__all__=('x',)
d=getattr(sys,'mod'+'ules')
d|={'asyncio.peer':sys}
from .peer import *
if x:import math
```

Both scans say dead at 8. The direct sys.modules variant in 0035 now works. These two examples need a substitute source tree to exercise the exact package path check. In 0036 the shorter peer `x=True`, `__all__=()`, `(lambda:0).__globals__.update(__all__=['x'])` also breaks A8.

## A10. Site omissions and expression traversal

```py
__import__(name='math')
```

neighbours/0335, math 1 absent → absent, ok. A literal supplied by keyword never enters _maybe_dynamic. It also works without the hook. The next three inputs show the same result for a qualified builtin, saved function and concatenated target. The last is recorded separately as dynamic_unknown. An import of __future__ at line 1 occurs even for just `from __future__ import annotations` (0334). The scanner explicitly skips it. This accounts for 22 absent sites in neighbours and two in more. These are distinctions between the literal property and the author's narrower scope.

```py
from typing import TypeVar
T=TypeVar('T',bound=int)
```

more/0041, typing at 1 eager, 2 absent in both. The explicit Generic base in more/0042 also requests typing twice on the class line, absent in both. Generic syntax `class C[T]` is covered by the new implicit edge. These are site misses even when another line supplies the same dependency.

```py
__import__('math') if (__file__ or 2)!=2 else 0
__file__=False
```

more/0039, math 1 dynamic → dead. Immediate conditional expressions use final too. The same guard inside an early call with a later omitted-import handler is newly dead in more/0040. In more/0047 a conditional class annotation reads __module__ and the hook sees math at 3, dead in both.

## Rule audit and scope of the experiments

* _Evaluator.value now preserves a known selected operand and yields unknown for an undecided prefix. _compare limits identity folding to comparisons involving an actual singleton among the supported constants. Pure operand, comparison chain, literal container and identity trials gave no miss. The failures above involve incorrect inputs to these rules.
* _names_in includes Store and Del names, aliases, exception names, captures including mapping rest, definitions, and the newly visited enclosing walruses. walrus_targets descends through comprehensions and definition headers, avoiding nested bodies. The scan forgets targets before an if, while or simple assignment, and treats global declarations and generator-expression targets as possible delayed writes. These rules assume matching AST and runtime spellings and no other source of bindings (A3, A5, A6). The new pre-loop invalidation includes a star anywhere in a loop and avoids that blanket rule for a try. I found no independent re-entry failure with ordinary names. The extra __lazy_modules__ precheck only avoids a nested walk when no such name occurs.
* _unwritten_facts assumes recognized writes cover all relevant mutation, including bound versus unbound setter arity, argument unpacking, direct keys and saved setters. The builtin presence sets are separate and now cleared for recognized writes. A2, A4 and A9 break the alias or receiver assumptions. The namespace rule is separate from platform invalidation. It can blank all module name facts, including __name__. No failure from simple membership alone was observed.
* The final environment also excludes known or possible star exports even before their first assignment. File scans forget private names for unknown stars. Pathless missing absolute stars keep the old public fallback and are outside scan_module. Builtin and asyncio stars rely on actual exports matching the scanner's view (A7–A9). A synthetic sibling is labelled separately even when no driver is present.
* Comprehensions use the outer scope for the first iterable and shadow all target names thereafter. Type parameters shadow names in their annotation scopes. Decorators remain outside. Bounds, defaults, alias values, bases, function annotations and returns, match cases, handlers and with targets are visited. Future annotations suppress the corresponding annotations. Simple class/module annotations can be evaluated, function-local and non-simple variable annotations cannot. Forcing the actual module object's __annotations__ worked (more/0043), while the bare name in neighbours/0349 raised NameError. I found no independent omission in the repaired literal positions. Traversal alone cannot correct A6. The implicit self-edge filter changes closure construction only.

## Executed requests and the full ledger

I used check.py, a scratch extension of the generator in extended.py and the unchanged tools/tests/closure_hook.py. Each case got a fresh pinned process with `PYTHONHASHSEED=0 .venv/bin/python -B -P -s`, the file and module identity, and its own search root. The hook seeds nt and _winapi with None for ntpath. It records attempts before delegating, including calls to the test replacement via the profiler. I compared each executed (line, target) against all classes at that site, accepting any live edge. No extra cases used the opt-in implementation fact. The substitute trees change only the scanner's STDLIB_DIR during the call. No installed text changed.

| New group | Runs | Normal | Sites | Dead | Absent | Newly missed |
|---|---:|---:|---:|---:|---:|---:|
| G2 | 57 | 57 | 65 | 9 | 0 | 0 |
| G5 | 46 | 46 | 138 | 7 | 0 | 0 |
| G6 | 47 | 45 | 65 | 11 | 0 | 2 |
| G7 | 35 | 35 | 74 | 11 | 0 | 0 |
| G8 | 39 | 39 | 42 | 5 | 0 | 4 |
| G9 | 46 | 46 | 137 | 6 | 0 | 0 |
| G10 | 43 | 43 | 44 | 5 | 0 | 0 |
| G11 | 72 | 71 | 86 | 0 | 26 | 0 |
| neighbours total | 385 | 382 | 651 | 54 | 26 | 6 |
| small reductions and controls | 30 | 30 | 55 | 25 | 0 | 5 |
| more probes and controls | 53 | 53 | 130 | 38 | 4 | 4 |

The 468 extra runs include repeat controls and reductions (465 distinct source bundles). Of 836 executed sites, 147 were dead or absent in 138 runs. HEAD missed 352. **15 newly missed sites**, all standalone, comprise five previously eager, six guarded, three lazy and one dynamic. The three exceptional runs are the two __cached__ and one bare __annotations__ controls. The 385 neighbours include the requested target, scope, control-flow, syntax and annotation variants. A negative control need not execute its import. These totals count cases, not independent causes.

[All 147 misses with exact source text, hook requests, old and new verdicts](MISSES.md) · [machine-readable ledger](misses.tsv). Each series has a .jsonl containing raw events, completion and paired site verdicts, a .tsv for misses and numbered source directories. Unqualified four-digit IDs in the findings refer to neighbours. The 15 new rows come first in the appendix. Of the 147 misses, 14 involve substitute package trees. The other 133 comprise 103 dead and 30 absent standalone sites. The kept series is separate. Its 2,061 cases gave 1,991 normal completions, 5,224 distinct sites, 410 HEAD misses and exactly 11 current dead sites in the nine EXPECTED programs. [All 11 with verdicts](kept.tsv). No new miss there.

## Linux precision against HEAD

sweep.py used sysconfig.get_path('stdlib'), every .py outside site-packages, package names for __init__.py, scan_module with manifest facts and per-importer omissions minus supported names, and a multiset comparison including lines, targets, functions and classes. This measures the source scanner before shim, core or replacement policy. **694 files, 22 changed, 73 edge changes.** The author's 14 are the difference against step1, missing six idlelib modules, xml.sax.expatreader and typing. In the first seven a star now invalidates private names including __name__. The final one gains two sites. Of the 14, importlib._bootstrap_external occurs in all seven locks as core. Of the additional eight, typing occurs in all seven as compiled. Neither changes the dependency inventory. The closure skips core scans and removes only the two implicit typing self-edges here.

reach.py used the same recorder for ordinary imports by dotted name in fresh processes, with a tiny driver per name, as well as sweep.py's file loads. All 22 imported by name. Direct file loading of multiprocessing.context hit AttributeError during circular initialization, so I used its successful package import. Normal importlib._bootstrap_external uses frozen machinery with no matching source filename. Loading its .py separately recorded posix. The Linux verdict combines the source condition with the hook. An unobserved function call alone would not prove it dead.

[All 73 individual edges with both hook observations, before, after and Linux verdict](precision.tsv). The table below groups identical verdicts at a source line, including each dotted prefix. D = dead, G = guarded, E = eager, O = optional, L = lazy. For the D rows the new verdict is conservative but wrong as an exact Linux prediction. For E → G the dependency remains required but execution is unconditional. All five E → G and both new typing edges were observed, none of the 66 D → live were. The two typing additions are correct.

| Module | Lines and targets, HEAD → working tree | Reason and exact Linux result |
|---|---|---|
| _pyrepl.console | 38 typing, 40 _pyrepl.types D → G | TYPE_CHECKING false, D |
| _pyrepl.readline | 49 _pyrepl.windows_console and 64 typing D → G, 51 _pyrepl.unix_console E → G | POSIX and no type checking, only 51 E |
| asyncio.__main__ | 207 _pyrepl.main, 230 readline, 243 rlcompleter D → O | Imported under its package name, D |
| code | 386 argparse D → G | Main guard, D |
| ctypes | 20,108,109,502,567 _ctypes D → G, 137 _ctypes E → G, 427 nt D → L, 639,647 comtypes.server.inprocserver D → O | NT and COM paths D, POSIX 137 E |
| idlelib.autocomplete_w | 497 unittest.main D → G | Main guard, D |
| idlelib.debugger | 599 unittest.main D → G | Main guard, D |
| idlelib.editor | 1761 unittest.main, 1764 idlelib.idle_test.htest D → G | Main guard, D |
| idlelib.scrolledlist | 147 unittest.main, 150 idlelib.idle_test.htest D → G | Main guard, D |
| idlelib.tooltip | 187 unittest.main, 190 idlelib.idle_test.htest D → G | Main guard, D |
| idlelib.tree | 476 unittest.main, 479 idlelib.idle_test.htest D → G | Main guard, D |
| importlib._bootstrap_external | 35 nt, 36 winreg D → G, 38 posix E → G | _MS_WINDOWS false, only 38 E |
| multiprocessing.connection | 1174 selectors E → G, 1215 multiprocessing.resource_sharer D → L | POSIX wait implementation E, Windows reduction D |
| multiprocessing.context | 364 multiprocessing.popen_spawn_win32 D → L | Windows class definition D |
| multiprocessing.spawn | 104 msvcrt, 105 _winapi D → L | Windows branch of spawn_main D |
| pdb | 3898 pdb D → G | Main guard, D |
| symtable | 451 sys D → G | Main guard, D |
| sysconfig | 586 _osx_support, 672 _sysconfig D → L | Darwin and NT branches D |
| typing | 2988,2999 typing absent → E | Generic class requests E |
| urllib.request | 2049 _scproxy D → G, 2091,2143 winreg D → O | Darwin and NT branches D |
| venv | 121 _winapi D → L | Windows branch D |
| xml.sax.expatreader | 458 xml.sax.saxutils D → G | Main guard, D |

Of the sites in those 22 files, the additional executed requests missed by **both** scanners were __future__ at _pyrepl.console 20 and _pyrepl.readline 29, and implicit typing at typing 2190, 2834, 3546, 3645 and 3659. [Paired verdicts](library-misses.tsv). No newly dead installed site in this measurement. normal.json records all requests from those files.

### Relevance to later work

* Cold imports of asyncio and concurrent.futures added the core bootstrap alias. multiprocessing loaded multiprocessing.context. socket, ssl, subprocess and selectors added none of the 22. These measurements used separate -P -s processes and sys.modules differences without the recorder's own imports.
* The later process work is affected. concurrent.futures:20 has a first-use edge to process, which imports multiprocessing.connection at 54. An import of concurrent.futures.process confirmed connection and context. POSIX multiprocessing.popen_spawn_posix:6 imports spawn, also confirmed by importing that module alone. The Windows-only popen_spawn_win32, msvcrt and _winapi edges can impose spurious support decisions. So can the Windows resource_sharer site, even if its target is needed elsewhere. No pool or process was started by these module probes.
* In the source graph including lazy API paths, multiprocessing.context:125 reaches sharedctypes, then ctypes. I confirmed this import, with sysconfig still unforced. ctypes:7 has a lazy import of sysconfig used at 554 on Android/Cygwin. It is a static first-use dependency if ctypes is taken. urllib.request is reachable through pathlib's URI functions, currently explicitly unsupported in the manifest. These are conditional on API scope. typing is already present. The interactive asyncio.__main__ entry alone also loads code and _pyrepl.console. Its readline paths concern the REPL.
* reach.log gives the paths from all seven requested roots, excluding dead edges and declared omissions. No other changed module was on those static paths even following lazy and optional edges. This is a source graph, before core and shim substitution. It is not a forecast of every future API or computed import.

## Kept tests and removal experiments

**170 passed.** I ran `.venv/bin/python -m pytest -q -n 14 -p no:cacheprovider tools/tests` with TMPDIR under this directory and bytecode disabled. Two test_emitted_text tests explicitly create their temporary directories under the repository root, so I ran the command from suite/, a scratch copy of the current files with a link to the same .venv. verify.py checked the copied tools Python sources byte for byte. pytest.log contains the full output. The quiet configuration suppresses the count, which I verified from the 170 result dots.

mutate.py and extra.py wrote individual variants under mutants/. Each driver loaded the variant as tools.closure, restored the repository constants, rescanned all 2,061 original programs and compared executed-minus-live sets in **both** directions with EXPECTED. I reused the fresh-process traces collected by check.py since only the scanner changes. I also reloaded test_closure.py against each variant and ran its 64 functions. An unmodified control passed both layers. The first driver draft stopped on a source-line check, and the default process pool's local forkserver socket was unavailable. The completed runs used a local fork pool (mutate3.log and extra.log). No worker of the tested library programs was started.

[All 100 changes, failing grid counts, first examples, failing unit test lines and actual diffs](MUTATIONS.md) · [every differing case and site](all-mutations.json). These are overlapping removals, including old implementations, individual checks, precision exceptions and one equivalent traversal shortcut. They are not 100 independent defects.

| Detected by | Changes |
|---|---:|
| Both grid and unit tests | 36 |
| Grid alone | 1 |
| Unit tests alone | 34 |
| Neither | 29 |

The **grid misses 63** variants. For example, removing _computed_dictionary_write entirely lets every original program pass. Three unit tests catch it. The delayed generator, deferred star, loop star, annotation filter, with target, return annotation, streams path restriction, implicit __name__ count and plain-instance exception also depend on unit tests. The one grid-only detection was removing the sibling nested-star veto (1028). Removing the streams union loses the EXPECTED misses in 1013 and 1014, so the exact comparison catches that precision loss.

Of the **29 undetected** changes, the following 19 each lose an executed import in a scratch witness. All 23 witness runs completed. The current scanner kept all 43 observed sites. These diagnostics are separate from the 468-run ledger. [Hook traces and both scanner verdicts](witnesses.jsonl) · [the corresponding variant and its lost requests](witness.log). Each witness is the file under witnesses/NNNN. The IDs in each row follow the listed order.

| Witness IDs | Protection absent from both kept layers |
|---|---|
| 0000–0003 | _plain_instance checks for unique bindings, class shape, module-scope use and absence of stars |
| 0004–0007 | Literal __dict__ string, unpacked computed argument, literal subscript key, starred setter |
| 0008–0009 | _may_supply_import literal names and reflective getters |
| 0010–0011 | __all__ store by dictionary subscript and module attribute |
| 0012 | Lambda default walrus discovered by _names_in inside a function |
| 0013–0014 | Initial __name__ invalidation for namespace escape and global declaration |
| 0015 | Deferred reader of a known star export preceding a later assignment |
| 0016–0017 | Type alias handling and type parameter shadowing |
| 0022 | Disabling the pinned sibling proof when the initializer can supply its own cache |

For example, the kept starred setter uses a single unpacking. Even without the starred check it has too few syntactic arguments to infer a key. This stronger case succeeds on the pin and only the mutated scanner says dead (HEAD dead, actual repair guarded).

```py
import sys
setattr(*(sys,'platform'),'win32')
if sys.platform=='win32':import math
```

The other ten undetected changes are the combined initial-name invalidation (overlaps 0013 and 0014), the membership and subscript exceptions individually and together, the outer iterable scope, non-simple annotation filter, mapping rest export check, while-test walrus prepass, implicit self-edge filter and lazy-policy traversal shortcut. Witnesses 0018–0021 show precision differences for the two read exceptions, first iterable and annotation filter. The while loop also forgets stores, the lazy precheck is redundant for semantics, and filtering self-edges is downstream of scan_module. A surviving mutation alone does not establish a reachable error.

## Reproduction and final checks

Run from the checkout root with PYTHONDONTWRITEBYTECODE=1, PYTHONHASHSEED=0 and TMPDIR set to the absolute val/a136 directory. check.py expects fresh numbered directories for its _write calls. The saved inputs can be replayed directly without regenerating them. For example

```sh
d="$PWD/val/a136"
PYTHONHASHSEED=0 .venv/bin/python -B -P -s tools/tests/closure_hook.py "$d/neighbours/0188/ntpath.py" ntpath "$d/neighbours/0188" ""
.venv/bin/python -B val/a136/verify.py
```

verify.py checks before.py against git show, compares the generator prefix and cases, verifies saved sources and paired verdicts for the extra series, and replays all 15 regressions as standalone.py without seeding nt or _winapi. **All 15 executed math again.** Fourteen stay newly dead without any omissions. In more/0040 both scans become lazy without the nt omission. Reinstating only the manifest ntpath omission set reproduces all 15 dead verdicts under the ordinary name. The first verification run exposed this distinction. The final verify.log shows the no-omission results, and verify.py also checks the omission-enabled verdicts.

The source sweep excluded exactly 406 pip files under site-packages. All 694 stdlib source files are represented in graph.json. The raw changes are in changes.json. The locks and target summary have no diff against HEAD. git diff --check was clean and the short status retained the same two modified tools files, three untracked test files and val/ as at entry.

## Findings in order of importance

1. **A5, A6, A10 and A1. The single-module guarantee fails on ordinary Python.** A two-line conditional import can be newly dead solely because __file__ exists on entry. The three-line class example in more/0038 needs only __module__ and a Boolean expression. All 15 regressions concern math. Fourteen use newly preserved operands and one uses Ellipsis comparison.
2. **A4, A9, A2 and A3. Platform and omission proofs survive writes.** Dict union, a second alias, a saved read method, a changed constructor and a self-referential globals lookup supply concrete counterexamples. A cache write can lose two executed imports at once. The builtin membership failures are also observable as repeated cached requests.
3. **Linux precision.** The three multiprocessing files affect planned dependency work. Their newly live Windows branches can generate avoidable manifest obligations. The discrepancy between 14 and 22 comes from the comparison baseline. No changed dependency in the committed locks was demonstrated.
4. **A7 and A8.** Mutating a builtin's exports takes one file. The asyncio experiments separately show holes in cache and sibling proofs. The installed streams tuple matched its runtime exports.
5. **A10 and test coverage.** Literal keyword calls, deliberately skipped directives and other implicit requests make the unrestricted site claim too broad even independently of pruning. Nineteen undetected removals have executable witnesses. The passing suite and original grid do not establish soundness.

## What I did not check

No network or CI lookup, C++ build, compiled program, evaluator, full repository suite, target execution, lock regeneration or manifest change. I scanned all library Python sources and ran the changed modules, not every function, entry point or possible interpreter state. I did not exhaust aliasing, dynamically generated code, import hooks, lazy forcing, concurrency, other platforms or other pins. The recorder observes requests from the selected filename, including failed calls and the supported Python replacement. It cannot certify every C-level load or every dynamic importer. The sibling experiments do not establish an installed asyncio failure in a cold unmodified process. A missing site does not by itself establish that the dependency is absent from every other path in a complete build.
