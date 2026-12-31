# A246 · Closing review of w175

Reviewed 03a55e47..6e896f5e. Read CLAUDE.md, the step account, all six changed files, the review log's sorting rule and RL-319, RL-1147, RL-1020, dialect §4 and the pinned Language Reference (compound_stmts.rst, lines 1867–1965). The reference here is .venv CPython 3.15.2. No network or suites. Probes, raw observations and comparisons live beside this report. All paths below are relative to val/a246 unless indicated. Build refusals are checked at the shared frontend, before code generation. A runtime stop is distinguished from a catchable Python exception.

**Verdict.** Hold the defaults and super() changes. Accept the import boundary and the remaining changes. All three Bella legs reproduce the missing pattern captures and the three newly admitted wrong exceptions below.

## 1. Generic functions

The main repair works in the scope and order tests. The standalone C-3-142 output matches the recorded ten lines on CPython and both evaluators. The compiled probe generic.py contains the case verbatim at lines 9–70. The other lines log individual expression evaluations, applications and forced reads. All three Bella legs match the ten recorded lines exactly. See generic.cp, generic.l1, generic.l2, generic.bin and order.txt (static instructions of the pinned host compiler, no tracing).

* For recorded, decorator expressions 1 and 2 each see the module's 53. Then pos 53, walrus 54 (stores seen), kw1 54, kw2 53. Both applications see a function named recorded, type parameter T, defaults (53, 54) and keyword defaults c=54 and d=53, in order 2 then 1. The required keyword need has no entry. The first call returns (53, 54, 54, 8, 53). Reading annotations then logs a and return, both the type parameter. Reading the bound and type default logs int then bool.
* Creation order is also checkable without a hook. In order.txt offsets 656/672 call the decorators' factories, 688–760 the defaults, 778 the generic helper and 786/794 the decorators, then 802 binds recorded. In the helper the type variable and its lazy default precede creation of the annotation function and the user function, then the defaults and type parameters are attached. In the L1 rendering the private helper **definition** comes earlier, its **call** has the original defaults as arguments, and the type_params operation and real definition are in its body. The helper packages the defaults inside instead of accepting CPython's tuple and dict. No user expression runs there a second time.
* In the raising keyword default the first decorator expression and earlier walrus both run. The old binding failed=99 remains, saved=53 survives, absent remains absent on first definition. No later default, annotation, bound, application or new user function. The failing call at offset 1190 precedes the helper call at 1226.
* Regular's generic method, async method, ordinary function and lambda see the class's 84. The private attribute and mangled keyword give (31, 31) and _Private__b. The nested definition reads nonlocal 93 and local 7, writes 94 through nonlocal, then its lambda reads 95. A separate captured cell gives 22 at definition and 24 at call. The module async definition sees 53. The class decorator expression sees 53, base and keyword see the class T, confirmed by identity in __init_subclass__. Both read[U] and same[T] default to the class's actual T, even with the repeated spelling. Class bases and keywords stay inside the generic helper. Only discovery of typing for generic classes was added in closed_world.py.
* Explicit parameters _default4 and _default5 and type parameters _default1, `*_default2` and `**_default3` work. CPython, L2 and C++ show signature (_default4=11, *, _default5=12), code names ('_default4', '_default5'), keyword key _default5, function locals ['a', 'b'] in function_locals, and traceback names ['<module>', 'fail'] on default failure. In default_locals.py the defaults themselves inspect locals(). CPython and L2 find T alone among the names tested at module, class and function scope. L1 matches at module and class scope, then stops at function locals(). No generated default appeared as a user key, parameter or traceback name. L1's introspection limits are recorded separately.

**Step finding G1.** A pattern binding is missing from the reserved names. In collision.py, a generic f[T](a=42) and a capture-only pattern `case _default1:` yield `42 ('a', '_default1')` and 23 (the same capture at module level read via globals) on CPython. Both evaluators print `42 ('a',)` and None. The parent rendering collision.old has no such synthetic name. In collision.new the new positional helper argument _default1 makes the resolver hide the program's binding everywhere in the module. The same test uses _default6 in generic.py to account for the earlier annotation temporaries and reserved names. The value 42 still passes correctly. This is lost program state, even in a module that never inspects code objects.

The 75-line L2 and compiled streams are identical. In both, only the three G1 observations differ from CPython (missing code name, missing global and missing module locals key). L1 reproduces all three differences before reaching the introspection controls. Both parent evaluators match CPython on collision.py and patterns.py. The latter exercises all three capture forms. With three defaults, `case [_default1, *_default2]` and `case {**_default3}` leave 11, [12] and {'test': 13} available by name on the parent. Both current evaluators return None for all three globals().get calls. See frontend.py:65–82 and pipeline/l2/resolve.py:452–475.

## 2. Zero-argument super()

RL-319 and RL-1147 retain a refusal when a bare call would read a deleted slot. A guarded path may stop with exit 70. Catching a different exception while continuing the program is an observable difference. The parent refused s39.py, s40.py and s41.py with “super() in a function that deletes its first argument” (old.log). All three now run to completion on both evaluators and in the compiled matrix. cells.log records the relevant code names.

* **S39.** The method defines erase with `nonlocal self` and `del self`, optionally calls it, saves super(), then does its own `del self`. With erase called, CPython raises RuntimeError at super(). Both evaluators raise UnboundLocalError. The method's own deletion makes this a newly admitted program. Counting DELETE_DEREF only in the caller misses mutation of the cell by the callee.
* **S40.** The class stores factory=super. Inside the method `super=__class__.factory`, `def get(): return super`, `del self`, `p=super()` raises RuntimeError on CPython and UnboundLocalError on both evaluators. The name super is only in co_cellvars, omitted from the prefilter at frontend.py:1317. Even a definite deletion bypasses the intended refusal.
* **S41.** In s41.py a conditional del self followed by `match False` with `case _deleted0: pass` overwrites the new guard. s41.new shows both stores. CPython gives super on the live path and RuntimeError on the deleted path. Both evaluators give super and UnboundLocalError. This is the same missing name reservation as G1. The guard name in matrix.py is _deleted10.

### Receiver matrix

Use matrix.py with argument `imports` for the regular runs and with one of `2 7 8 10 22 26 29` individually to take a guarded path. S31–38 are separate files s31.py through s38.py. Pairs are d=0 / d=1. A single value applies to both. U is UnboundLocalError, R is RuntimeError, T is TypeError. A proxy is a returned super object. The receiver is positional-only.

* B means a shared frontend build refusal, `Unsupported: super() after deletion of the first argument`. Both evaluator commands exit 70 before executing any program code. No binary attempted for a frontend rejection.
* G means runtime exit 70 with `bella: refused: super() after deletion of the first argument`. The program's except Exception catches the reference error and cannot catch this stop.

| S | Shape | CPython | L1 | L2 | C++ |
|---|---|---|---|---|---|
| 1 | Save proxy then delete | 17 | 17 | 17 | 17 |
| 2 | Conditional deletion then bare | 17/R | 17/G | 17/G | 17/G |
| 3 | Deleting branch returns | 17/3 | 17/3 | 17/3 | 17/3 |
| 4 | Delete then super().m | U | U | U | U |
| 5 | Delete then super().m() | U | U | U | U |
| 6 | Conditional then method call | 17/U | 17/U | 17/U | 17/U |
| 7 | Zero or one loop deletion then bare | 17/R | 17/G | 17/G | 17/G |
| 8 | Bare at loop top, deletion at bottom | 17/R | 17/G | 17/G | 17/G |
| 9 | Save in try, delete in finally | 17 | 17 | 17 | 17 |
| 10 | Conditional in try, bare in finally | 17/R | 17/G | 17/G | 17/G |
| 11 | Delete after return | 17 | 17 | 17 | 17 |
| 12 | Delete, rebind to other instance, bare identity | True | True | True | True |
| 13 | Delete, rebind to 1, method call | T | T | T | T |
| 14 | Renamed receiver, save first | 17 | 17 | 17 | 17 |
| 15 | Cell, save first | 17 | 17 | 17 | 17 |
| 16 | Cell, delete then method call | U | U | U | U |
| 17 | Cell, delete and rebind | True | True | True | True |
| 18 | Classmethod, save and check cls | True | True | True | True |
| 19 | Classmethod, delete then attribute | U | U | U | U |
| 20 | Staticmethod, nested function saves before del arg | 17 | 17 | 17 | 17 |
| 21 | No-argument nested function after outer deletion | R | R | R | R |
| 22 | Mangled __this, conditional then bare | 17/R | 17/G | 17/G | 17/G |
| 23 | Nested default saves proxy before deletion | 17 | 17 | 17 | 17 |
| 24 | Compound deletion then method | U | U | U | U |
| 25 | Delete, raise, method in handler | U | U | U | U |
| 26 | Conditional, bare in generic default | 17/R | 17/G | 17/G | 17/G |
| 27 | Parenthesized bound method | 17/U | 17/U | 17/U | 17/U |
| 28 | Loop deletion and break, else returns | 0/U | 0/U | 0/U | 0/U |
| 29 | Two guarded bare calls | 34/R | 34/G | 34/G | 34/G |
| 30 | Method in inlined comprehension | [17]/U | [17]/U | [17]/U | [17]/U |
| 31 | Definite deletion then bare | R | B | B | B |
| 32 | Same with cell | R | B | B | B |
| 33 | Mixed cell | proxy/R | B | B | B |
| 34 | Delete or rebind | proxy/R | B | B | B |
| 35 | Mixed compound delete | proxy/R | B | B | B |
| 36 | Delete then super().__class__ | R | B | B | B |
| 37 | Delete then getattr(super(), "m") | R | B | B | B |
| 38 | Delete in try, finally pass, bare after | R | B | B | B |
| 39 | Nested eraser, bare before own delete | 17/R | 17/U | 17/U | 17/U |
| 40 | super itself in a cell | R | U | U | U |
| 41 | Pattern overwrites guard | proxy/R | proxy/U | proxy/U | proxy/U |

The distinction is the pin's load instruction, not the mere presence of a dot. Compare S4–5 with S36. S2's public code names are ('self', 'd', 'other', 'p'), with no flag.

## 3. Import boundary

Section 4, E-06 covers “rebinding or deleting a module's `__builtins__`” and says “refused at compile time where the module's text binds or deletes it”. This is a syntactic check. Whether the import would succeed or the statement is reachable makes no difference. A package is itself a module. RL-1020 treats the installation of a child called `__builtins__` on its parent package as such a binding. The changed slice in visit_ImportFrom skips just an absolute root. visit_alias still checks what the statement binds.

Here H abbreviates `__builtins__`, M is catchable ModuleNotFoundError with name H, P is ModuleNotFoundError with name pkg and I is ImportError with name None (these scripts have no parent package). “ok” is normal completion. Each row has an ImportError handler. For functions the log marks the call before the handler runs. Results for I1–28 are identical across CPython, L1, L2 and C++ (matrix.imports.*, last 43 lines). No E-06 refusal is warranted on these scripts. Module identity stays unchanged and I24 adds the class key.

| I | Scope | Statement | All four |
|---|---|---|---|
| 1, 2 | function | from H import x / import H | M, M |
| 3, 4, 5 | function | import H as z / from H import x as z / as H | M, M, M |
| 6, 7, 8 | function | import H.x / import H.x as z / from H.x import y | M, M, M |
| 9, 10 | module | from H import x / same as z | M, M |
| 11, 12, 13 | module | import H as z / import H.x as z / from H.x import y | M, M, M |
| 14, 15, 16, 17 | class | import H / from H import x / from H import x as H / import H.x | M, M, M, M |
| 18 | function | global x then from H import x | M |
| 19, 20, 21 | function, function, module | from . import H as z / unaliased / as z | I, I, I |
| 22, 23 | module, if False | from H import x / import H as z | ok, ok |
| 24, 25 | class, function | import builtins as H / from builtins import len as H | ok, ok |
| 26, 27 | function, module | from H import H / from H import H as z | M, M |
| 28 | function | from os import H as b | ok |

I29–47 are standalone scripts. Both evaluators exit 70 before the first statement. The C++ path shares the same lower() rejection (new.log), so these have no runtime result on any Bella leg. The diagnostics in importlog and new.log are ``E-06: <action> `__builtins__` (rebinding a module's builtins is excluded) (line N)``. A means “importing as”, G “a global declaration of”, S “importing a submodule named”. S is covered by the package rule above. I36 is the existing conservative global-declaration check.

| I | Scope and statement | CPython | L1, L2, build | E-06 covers it? |
|---|---|---|---|---|
| 29, 30 | module import H / import H.x | M, M | A | yes, both bind H |
| 31 | module from H import x as H | M | A | yes |
| 32, 33 | module from os import H / import builtins as H | ok, ok | A | yes |
| 34 | function global H then import H | M | G | yes |
| 35 | class global H then from H import x as H | M | G | yes |
| 36 | function global H then from H import x | M | G | no, only x would be bound |
| 37, 38 | function from .H import x / from ..H.x import y | I, I | S | yes, potential package write |
| 39, 40 | function from pkg.H import x / import pkg.H as z | P, P | S | yes, potential package write |
| 41, 42 | module if False with import H / from H import x as H | ok, ok | A | yes, textual |
| 43, 44 | module del H / H={} | ok, ok | deleting / assigning to | yes |
| 45 | module from . import H | I | A | yes |
| 46 | module from H import H | M | A | yes |
| 47 | module from H.H import x | M | S | yes, second component |

Extra module star-import check (star.py) yields M on CPython and both evaluators. The absolute root now reaches import execution. No new E-06 escape found.

## 4. Other lowering

lower.py loads the parent frontend and closed_world directly from git show in a separate interpreter, with the original module names and paths. Both versions use pipeline/l1/pretty.py render. Byte comparisons of plain1 through plain5 (.old vs .new) are equal individually at 61, 354, 131, 74 and 111 bytes, and together at 731 bytes in plain.py. These are lowering inputs for mixed defaults, a decorated annotated def, async def, closure with lambdas and generator with walrus. No C++ build used for this comparison. othercontrols.py, including ordinary super, deletion without super, match, comprehension and normal import, is identical at 1,581 bytes.

There **are** changes outside the three literal source patterns. They are consistent with the repair.

* Reserving all type parameter names changes synthetic spellings even for a type alias. In alias_run.py, `type A[_alias2] = int`, the parent returned the overwritten _alias2 (TypeVar on both parent evaluators). HEAD returns _alias3 (TypeAliasType, matching CPython). Similarly param.py, `class C[_params0]: pass`, gets _params1 for the tuple. The additional dependency on typing for a generic class is visible in old.log vs new.log, even without a generic method. It adds a discovery edge, no user import statement.
* Implicit deletion at the end of `except ValueError as self` before bare super() in deletion.py is now caught. CPython raises RuntimeError. The parent lowered it and HEAD refuses it with B. This is the intended deleted-slot boundary.
* The remaining changes are the pass documentation and evidence, the case, its recorded result and focused tests. No unrelated regression found. The census of 242 and the socket failures are the worker's observations. No corpus or suite was rerun for this review.

## Reproduction and limits

From the repository root, with core size zero, bytecode writes disabled, TMPDIR under val/a246, PYTHONHASHSEED=0 and BELLA_ORACLE=off, compare.py runs `.venv/bin/python -P -s FILE`, `.venv/bin/python -P pipeline/l1/run.py FILE` and the corresponding l2 command. The only three builds were `.venv/bin/python val/wbuild.py b val/a246/NAME.py` for receivers, generic and matrix, in that order. Each preflight df -h . showed 87G available. Build logs, emitted main units and binaries are beside this report. verify.py checks the saved observations, including the case against its recorded JSON. compare1.log is an earlier exploratory run. compare2.log covers the final generic source before the binary was ready. No tracked changes or git state changes.

The first receivers-b stopped as designed on its opening guarded row. The embedded generic declaration shifted the temporary to _deleted3, so _deleted0 did not overwrite it. Matrix repeats the receiver tests, uses the actual generated spelling in S41, uses integer 1 for the invalid receiver in S13 and includes imports. checkbin.py and binlog verify all seven runtime stops against the exact CPython output prefix and the evaluator streams. C++ and both evaluators agree byte for byte on all eight matrix runs. The 103-line run differs from CPython only at S39–41.

## Outside this review

* I36, `def f(): global __builtins__; from __builtins__ import x` then f(), raises ModuleNotFoundError on CPython. Both parent and current frontends refuse the declaration under E-06.
* control.py, plain `def f(a=1,*,b=2): return sorted(locals())`, gives signature (a=1, *, b=2), locals ['a', 'b'] on CPython and L2. L1 shows `(*args, **kwargs)` and stops at locals().
* control.py, `def fail(): raise ValueError` called in a module try, gives traceback names ['<module>', 'fail'] on CPython and L2. L1 shows interpreter frames.
* rebind.py, `self=None` then `super().m()` twice at one site, gives AttributeError then TypeError on CPython, AttributeError twice on L1/L2 even without del (also seen with del in the initial S13 variant).

## Closing decisions

1. **hold** — Generic defaults. In _identifiers reserve each non-None MatchAs.name, MatchStar.name and MatchMapping.rest before generating names. Add capture-only regression rows for module globals and function code names. Require collision.py and patterns.py to retain all captures on all three legs.
2. **hold** — Deleted first argument. Apply the same reservation for the guard. Include co_cellvars in the super prefilter. For a method with its own first-slot deletion, treat a nested deletion through that free cell as a possible deletion at bare calls, or conservatively refuse such bare calls at build until exact. Keep S15 and S17's read-only captures working. Require S39–41 to produce RuntimeError or the named refusal on deleted paths, never a catchable UnboundLocalError, and keep the supported live paths exact.
3. **accept** — Local imports and the E-06 boundary.
4. **accept** — Other lowering. The wider changes identified above introduce no demonstrated regression.
