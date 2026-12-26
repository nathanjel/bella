# Batch B integration review

Reviewed 96f11260 against 8f8783d6. The implementation diff is 8f8783d6..0ff37701. The later names list is present in the tested tree. No separate parents for the steps exist in this history, so attribution below distinguishes shared paths from changes specific to one feature by reading the diff and testing the base. I cannot prove that a defect arose during conflict resolution.

The reference is the pinned CPython 3.15.2, seed zero, -P -s. L1 and L2 mean the default program evaluators. C++ uses the local GCC 16.2.1 development compiler with the oracle off. Both builds use git archives, the worktree wbuild.py copied into each archive, the original build slot manager and private build and temporary directories. The local C source supplied the line references below. Lib/types.py and inspect.py come from the pinned interpreter because the source subset lacks Lib/types.py. All file references in this report are relative.

**Verdict**

The compiled program met the stated contract on all 820 generated rows. Both evaluators can silently run operations that must stop. L1 also exposes private layout and charges one driver warning to the wrong line. See the ranked findings at the end.

## Scope of a stop

E-02 still describes all code.replace calls as excluded and code equality as identity only. E-07 describes function construction. Section 7 still describes running a coroutine as future work. I used the narrower contract in this review and the new tests for supported copies, assignments and drives. I counted a stop only for the specified operation, exit 70 and the precise stdout prefix before it. CPython can continue on many of these inputs. D-02 allows repr addresses, D-08 covers built-in wording, D-19 covers compiled code lifetimes, D-20 covers the allocation-trace hint and D-27 covers presentation without warnings. Tests compare address-free representations, exception classes, StopIteration.value and recorded warning categories, sources and locations. A code hash is tested by equality and set cardinality, since the runtime uses identity-derived hashes and CPython hashes bytecode. No frame or bytecode contents are inspected.

## Inherited evaluator flags

Small control in flags.py

```python
def p(): pass
async def c(): await p()
for f in (p,c):
    print(f.__code__.co_flags, f.__code__.co_name)
```

| Leg | First line | Second line |
|---|---|---|
| CPython | 3 p | 131 c |
| L1, both revisions | 16777247 __bella_l1__ | 131 c |
| L2, both revisions | 19 p | 147 c |
| C++ | 3 p | 131 c |

Python/compile.c:1429–1458 sets CO_NESTED from the lexical scope and CO_COROUTINE for c. L1 make_function exposes the ordinary host wrapper's flags and names even after Body.attach. L2 _Runtime.make fixes the nesting bit for both generator kinds but leaves plain functions and already-native suspending coroutines inside the translation factory. Same results on the base, so neither step introduced this. E-02 explicitly includes co_flags and co_name.

## Unused features, emitted text

emit.py called each archive's pipeline.build.to_cpp on identical input and filename with namespace bella::m_main. A recursive byte comparison of cpp-old and cpp-new found all ten main units identical. Examples were collatz, fact_big, fib, loops, mandelbrot and methods. Cases were C-3-01, C-3-02, C-3-03 and C-3-05. This measures untyped emission, separately from the linked runtime.

## Where the steps meet

I read the six-file diff saved in merge.diff, plus the guards in code_objects.py, coroutines.py and ops.cpp. The tests in test_types_coroutine.py run with_async_generators.txt as a full-output protocol test and async_generator_code.txt as ten separate operations on a suspended stream. The former exercises a marked pause on both sides of yield, bridges, throw and close, async iteration, a factory and shared nested definitions. The latter checks self, closure, invalid and delete, three cross-body stops and three replacement stops. The ordinary sweep also checks bit changes and assignment order. I replayed both meeting files with baseline.py on all four legs. The 218,304 stdout bytes of with_async_generators matched, as did stderr and exit status. All ten async_generator_code outcomes matched the test's rules on every Bella leg (existing.log and existing-new.log). These tests use direct calls and ordinary attribute targets.

| Code | Async-generator need | Marked-generator need | Merged result |
|---|---|---|---|
| L1 suspension_code, make_function, Interpreter.__init__, run_genexpr and function invocation | A real async def with a yield and resumable frame, correct binding, one ag_code per definition | A real def with a yield, including a lambda, a reusable original for each body and a private copy for the marked function | Distinct prefix and kind, dead yield and common layout work. The node identity cache does not mark its template. Generator expressions retain a separate entry. The plain wrapper still leaks host metadata. |
| L1 _Suspensions.expr, _Frame.callee, Interpreter.expr and assign, async_turn | Native await and async iteration, restricted athrow and aclose, ag_code with program layout | Permit marked await and direct __anext__ results, check replace and __code__ | async_turn gets a marked generator directly and a driver through its await protocol. Ordinary direct operations work. The suspension path emits raw attributes, method calls and some targets. This misses both sets of guards. |
| L2 _Runtime.make and __init__, _Translator.function and MakeFunction, _check_slots | Force a native async generator, even with no reachable yield, and a bare return | Keep a native generator, correct flags, body identity across copies and public slot layout | Both kinds share the corrected flags cache and registration. The synthetic coroutine wrapper is reserved for non-suspending coroutines. Existing native coroutine metadata is left alone. Body is carried in a trailing constant. |
| L2 operation and call translation, shared code_objects and coroutines helpers | Apply the async stops at both method and ordinary calls | Check code reads, assignment and bound or unbound replace, allow native await | Direct calls agree. Indirect invocation behind a host callable bypasses the checks. |
| runtime.hpp Code, CodeObject, is_function_of, Generator, AsyncDriver and AsyncSend | Keep the async state and drive owner distinct from any delegate, preserve the static code | Remember the original body and installed record separately and miss a direct-call guard on a copy | Separate fields. The new drive bits do not encode the mark. The code guard still compares record pointers. No shared mutable flag between generator kinds. |
| generator.cpp constructors, make_generator, get-code accessors in types.cpp | Keep the original async code, including while awaiting marked code | Capture the currently installed record at creation, independent of later stores | Only make_generator switches to fn->code. The other constructors still take the static record, valid because copies are restricted. gen_code returns the saved record for all three kinds. |
| generator.cpp await_iterator, gen_await, gen_anext, gen_delegate_to and gen_delegate_step | Drive asend as an iterator, distinguish await tokens from source yields | Accept 0x100 only on an actual generator, allow it to yield from a native coroutine | Checks both kind and flag. GET_ANEXT shares conversion with await. Native send handles the marked generator, driver methods handle AsyncSend. A bare async generator is neither an iterator nor an awaitable. |
| generator.cpp resume, save_handled, restore_handled, send_ex, throw_current, gen_close, gen_uncaught, async_drive, init_generator | Preserve handled exceptions and ag_running across await, unwrap the tagged result, distinguish async exhaustion | Preserve ordinary generator return, throw, close and PEP 479 while marked | State and exceptions follow the kind. The empty-stack shortcuts leave handling zero. Driver throw and close differ from the generator's own unsupported athrow and aclose. |
| core.cpp register_deaths, register_traversals, full_hash and generator.cpp finalization | Visit the owner and send value, warn on unused drivers only | Avoid a native coroutine warning for a marked product, hash equal copies alike | Separate destruction paths and tag checks. full_hash uses the original body and the mark. ops.cpp:870–879 compares body and flags. These changes are adjacent, with no common branch that classifies an async generator as marked. |
| types.cpp code_replace, set_fn_code, co_filename and init_types | Keep ag_code accessible, reject copying it and cross-body installation | Accept only generator copies with unchanged flags or 0x100 added, validate free count before body | The kind mask excludes 0x200. The setter accepts own code for all kinds. Filename caching follows the original. Registration of replace makes the guard relevant to every code object. |

CPython Objects/genobject.c:975–981,1110–1141,1224–1235,1315,1764 distinguishes product kind, code and awaitability. Objects/codeobject.c:2502–2548,2591–2618,2756–2833 covers equality, hash inputs and replacement. Objects/funcobject.c:655–705 checks the closure before changing code. Python/bytecodes.c:1643–1656,1724–1744,1851–1891 separates iteration, await, send and yield. Lib/types.py:311–327 returns native or marked functions unchanged and marks ordinary generator functions. Lines 338–352 wrap other callables and pass through an async generator result. A function with the async-generator bit alone cannot take the mark branch.

## Product observations

probe.py and verify.py checked all four legs. The five returning probes in verified.log agreed byte for byte.

- In hash, the original and unchanged copy form one equality and hash class, the marked copy and its copy form another. The async code equals neither and the product holds its function's exact code. The key lines were `2 2`, `True True True True True` and `False False True`.
- In rename, the installed code kept the names gen, ag and get and flags 291, 515 and 131. Each function and its subsequent product used the changed name renamed and qualified name outer.renamed, including in repr. Only the marked generator and native coroutine products were awaitable. Objects/genobject.c:1110–1141 copies the function names and selects the kind separately. Lib/inspect.py:305–344,373–379 checks the function bits and product protocol.
- In classmethod, decorating a class, its callable instance and the bound async-generator method gave `Class False`, `async_generator False` and `async_generator False` for product type and awaitability. A decorated factory returning an async generator and the decorated async-generator function itself also pass the result through unchanged in kind. The wrapper is a plain function.
- In warn, dropping a fresh marked product gave zero warnings. Dropping unused __anext__ and asend drivers gave `RuntimeWarning True 55` and `RuntimeWarning True 56`. True means the source is the async generator. Objects/genobject.c:141–149 checks CO_COROUTINE, which the mark does not set. Lines 2094–2099 test the driver's initial state.
- In cross.py the running delegate retained its marked code (307) after restoring the function's original, even across a store of the sibling stream's identical ag_code. Send delivered (3, 11), throw delivered (3, -1), and close returned None. The next await of a fresh unmarked product failed with TypeError. The closed stream instead gave StopAsyncIteration. Objects/genobject.c:1224–1235,1912–1938,1974–2008,2032–2089 specifies the conversion and driver states. This probe also used bound generator, async-generator and coroutine methods.

## Differential probes outside the direct matrix

For the small variants below, edges.py takes the row name as its argument. It prints `before` immediately before the operation and `end` only after success, with DeprecationWarning filtered for the incompatible-kind CPython assignments. A slash in the tables separates output lines. A stop means exit 70 and the named feature on stderr, after exactly the indicated prefix. No exception text is part of the oracle.

### A suspended target skips the L1 assignment check

Reduced from edges.py foreign. The setup for this and subsequent rows is

```python
import types, warnings
warnings.simplefilter("ignore", DeprecationWarning)
async def ag(): yield 2
async def get(x): return x
@types.coroutine
def marked(): yield 3
print("before", flush=True)
```

```python
async def swap():
    (await get(ag)).__code__ = marked.__code__
    print(ag.__code__ is marked.__code__)
try: swap().send(None)
except StopIteration: pass
print("end")
```

CPython and L1 print `before / True / end`. L2 and C++ print `before` then stop at `function.__code__ assignment`. The two bodies have zero public free variables. Objects/funcobject.c:672–705 checks the counts, warns on a kind change and installs the new code. E-07 requires the narrower Bella stop here. Both bodies now use suspension_code with a single private closure cell. L1 _Suspensions.stmt and target (eval1.py:1057–1062,1127–1130) emit a native attribute store if the target contains await. That path misses Interpreter.assign and code_objects.store. This is a C-7-115 guard gap on the common host representation. An unsuspended target stops correctly.

### Direct assignment through a descriptor or object.__setattr__ skips both evaluators' checks

Replace the swap block above with either first line, followed by the two prints.

```python
type(ag).__code__.__set__(ag, marked.__code__)  # descriptor
# object.__setattr__(ag, "__code__", marked.__code__)  # object
print(ag.__code__ is marked.__code__)
print("end")
```

Both rows print `before / True / end` on CPython, L1 and L2. Same reference and required E-07 stop as for swap. code_objects.callee handles setattr, but these invocations call the host setter directly. C++ prints `before` and stops at `function.__code__ assignment` in both cases. Both calls reach set_fn_code there. C-7-115, shared evaluator boundary.

### Async-generator method calls can pass the required stop

Use ag and get from above. The close row reduces to the following after the before marker.

```python
async def close():
    (await get(ag())).aclose().close()
try: close().send(None)
except StopIteration: pass
print("end")
```

For throw replace the expression in close with the one in the table. The two partial rows run their expression directly after importing functools, then print end.

| Row and expression | CPython | L1 | L2 |
|---|---|---|---|
| close, `(await get(ag())).aclose().close()` | before / end | before / end | before, stop async_generator.aclose |
| throw, `ag().athrow(await get(KeyError())).close()` | before / end | before / end | before, stop async_generator.athrow |
| partialclose, `functools.partial(ag().aclose)().close()` | before / end | before / end | before / end |
| partialthrow, `functools.partial(ag().athrow, KeyError())().close()` | before / end | before / end | before / end |

C++ prints only `before` and stops at `async_generator.aclose` on both close rows and `async_generator.athrow` on both throw rows. Objects/genobject.c:1728–1752,2502–2520 makes a driver which CPython can close. The requested C-3-132 boundary is the call creating it. L1 _Suspensions.expr:1036–1041 directly calls methods except replace when the expression suspends. Even its _Frame.callee checks code_objects alone. Both evaluators check the immediate callee in coroutines.py:160–162, missing a method invoked inside partial. The mechanism is specific to the async step. Ordinary direct calls stop correctly.

### Indirect async code replacement

```python
import functools
async def ag(): yield 2
print("before", flush=True)
print(functools.partial(ag.__code__.replace)().co_flags)
print("end")
```

CPython, L1 and L2 print `before / 515 / end` (partial). C++ prints `before` and stops at `code.replace`. Objects/codeobject.c:2756–2833 copies unchanged fields. E-02 still excludes that operation on async code. The C-7-115 helper code_objects.callee sees partial instead of the bound method. Direct calls including a saved alias and types.CodeType.replace stop in both evaluators. The separate spelling `ag.__code__.__replace__()` also prints 515 on all three Python legs (replace). CPython binds it to the same implementation at Objects/codeobject.c:2873. C++ prints `before` and stops at `code.__replace__`. Bella has a separate pre-existing BYTECODE entry for it in runtime/src/call.cpp:2510. I distinguish that older spelling from the new check on replace.

### An awaited attribute chain exposes a private free variable in L1

The layout row uses the same ag, get and before marker.

```python
async def layout():
    print((await get(ag)).__code__.co_freevars)
try: layout().send(None)
except StopIteration: pass
print("end")
```

CPython, L2 and C++ print `before / () / end`. L1 prints `before / ('.run',) / end`. ag has no enclosing function. Python/assemble.c:563–570 and Objects/codeobject.c:1716–1722,2668–2672 expose free names from the compiled scope. E-02 includes this field. C-7-115 attaches the public layout, but _Suspensions.expr:1030–1031 emits a native attribute load for a suspended receiver. That loses the filtering in code_objects.read and exposes the new suspension_code cell name. A normal read in an async generator returns the program layout.

### An unused driver inside a marked generator warns on the decorator in L1

drop.py, with the original line numbers

```python
import types, warnings
async def ag(): yield 1
@types.coroutine
def f():
    (yield).__anext__()
with warnings.catch_warnings(record=True) as w:
    warnings.simplefilter("always")
    b=f()
    next(b)
    try: b.send(ag())
    except StopIteration: pass
    print(w[0].category.__name__,w[0].lineno)
```

CPython, L2 and C++ print `RuntimeWarning 5`. L1 prints `RuntimeWarning 3`. In cross.py the same difference is 9 versus 7 and all warning sources are the generator itself. Objects/genobject.c:2094–2099 warns only for an INIT driver. Python/_warnings.c:1580–1587 uses stack level 1 and lines 1065–1070 take the running frame's line. The category and source are right. The location is visible through warnings, independent of presentation deviations. The interaction needs both steps. L1 _Suspensions.block:1069–1076 supplies statement lines only for its coroutine path. A marked generator has coroutine=False and the synthetic entry starts on the decorator line. A normal statement discarding a driver in a marked generator agrees (probe.py warnmark).

## Generated matrix

gen.py writes matrix.py. rows.py expands 23 functions × seven operations, plus one callable instance and the two generator-method refusals, at each of five sites. Total 820. Shape indices 0–3 are ordinary top-level plain, generator, coroutine and async-generator definitions. 4–7 are methods with explicit receiver, 8–11 nested, 12–15 closing over z, 16–17 closing lambdas and 18–19 module lambdas (plain and yielding). 20 is a plain factory returning an async generator, 21 a coroutine with await, 22 an async generator with await and 23 an instance with an async-generator __call__. Defaults are used throughout. cross.py adds bound methods.

Each row does one decoration, unchanged replacement and installation, marked replacement and installation, self-store, foreign generator store, foreign async-generator store or foreign marked store. The operation runs at module level, inside a coroutine, before or after a source yield in an async generator, or inside a marked generator. Afterward the row checks predicates and metadata and calls a common probe with a fresh product for each drive. It exercises await, ordinary and marked yield from, async for, __anext__, asend, send, throw and close. A free-count mismatch must raise ValueError before checking body provenance. Reference mismatched-kind DeprecationWarnings are filtered by the program so they cannot obscure the stop point.

solo.py launches one reference or compiled process per row. fork.py uses pipeline.l1.run.main at levels 1 and 2, forking one process per row **before** the program runs. This amortizes lowering, with L2 prepare also done once. Each child has its own globals, argv and streams and runs the normal _run_program. compare.py compares whole status, stdout and stderr tuples on supported rows. For excluded operations it checks CPython's exact prefix including the first yield when applicable, the required name and status. Raw results are in leg0 through leg3 by index-operation-site. check_meta.py accounts for all differing lines of returning rows. The completed matrix follows.

| Leg | Reference matches | Different returning rows | code.replace | function.__code__ assignment | aclose | athrow |
|---|---:|---:|---:|---:|---:|---:|
| CPython | 820 | 0 | 0 | 0 | 0 | 0 |
| L1 | 285 | 100 | 170 | 255 | 5 | 5 |
| L2 | 335 | 50 | 170 | 255 | 5 | 5 |
| C++ | 385 | 0 | 170 | 255 | 5 | 5 |

All 435 expected stops reached the intended checkpoint on all three Bella legs. C++ matched the reference on every supported row. The only differing lines in the 385 returning rows were the inherited control above, extended to other function shapes. L1 exposed plain function flags and synthetic code names on shapes 0, 4, 8, 12, 16, 18 and 20. L2 added nesting or lost method flags for 0, 4, 18, 20 and 21, including the same wrong bit on cr_code for 21. No mismatched drives, copy comparisons or predicates among those rows.

The 16 fresh command-line replays in controls.py matched the forked evaluator results exactly, including stderr. The December 26 decision on types.coroutine (docs/DECISIONS.md:2647) explicitly approves narrowing E-02 and E-07. D-03 does not excuse a different value or a changed call result. D-67's escaping StopIteration in a generator lambda is outside these rows.

## Print-only cost

tiny.py contains `print(1)`. Both generated files compare byte for byte equal. cost.sh and repeat.py run Valgrind with --tool=callgrind --vgdb=no --collect-atstart=no and --toggle-collect=bella::m_main::module_body*. Each program printed 1. I read self Ir from callgrind_annotate and inclusive Ir from the collected totals. The first pair varied for inclusive counts, so I ran ten further trials per revision, alternating order.

| Revision | Binary bytes | Module self Ir, all 12 | Inclusive median Ir | Inclusive range |
|---|---:|---:|---:|---:|
| 8f8783d6 | 45,509,856 | 228 | 7,514 | 7,479–7,629 |
| 96f11260 | 45,529,576 | 228 | 7,513 | 7,492–7,738 |

Growth is 19,720 bytes (0.0433%). No change in module self instructions. The one-instruction difference of inclusive medians is smaller than the variation within either build. This measures the print statement including its module setup, excluding process startup and shutdown. Raw totals are in repeat.log.

## Findings in order of importance

1. **Cross-body code assignment can succeed on the evaluators.** Both miss the descriptor and object setter routes. L1 additionally misses a target reached through await. This allows program execution with a different function body where E-07 requires an immediate stop. The compiled setter stopped all three.
2. **The evaluators can run unsupported async methods and code replacement.** Both miss calls through partial. L1 also misses athrow and aclose when an argument or receiver suspends. This leaves evaluator tests able to pass paths a binary cannot execute. The compiled methods stopped at the expected checkpoint.
3. **L1 exposes a synthetic free variable** through the result of await. This is a wrong value on a supported public field. A program testing closure shape can take a different branch.
4. **L1 puts the unused-driver warning on the decorator** when the driver is dropped in a yielding expression of a marked generator. This is the clearest issue at the intersection. Its recorded line can affect warning filters.
5. **Existing metadata differences** remain on plain functions and L2 suspending coroutines. These explain every returning matrix difference. The base already has the control failure. The alternate __replace__ spelling also has a pre-existing exclusion in C++.

I found no compiled failure on the requested supported paths or on the named stops tested. The observed cost for a program using neither feature was binary growth with unchanged module self instructions.

### Limits

The tree records the features together. I did not run either original standalone review branch. Each matrix row groups result protocols on fresh products after one operation at one site, so the drives share the function and process within a row. The additional expression probes are targeted, not an exhaustive enumeration of callable adapters or suspension positions. I checked hash relations, not raw numeric hashes, and removed addresses from repr at the source. The unused-program comparison uses untyped emission. I did not run a typed build, the full conformance suite, CI or the pinned GCC image. All checks used local files with no network or git-state changes.
