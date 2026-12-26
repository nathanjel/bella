# A152 review of C-7-115

**One wrong compiled result in the permitted operation.** The flag
change is visible as an exact XOR of the two code hashes. The pin
does not give that result. See [the four-line reproducer](hash.py).
The other difference in the independent sweep is the filename supplied
by the build helper. The coroutine protocol traces all matched.
[Raw rerun](raw.log) · [selector counts](counts.txt) · [whole traces](whole.log).

Working tree of 2026-12-26. CPython 3.15.2, PYTHONHASHSEED=0, -P -s.
Read CLAUDE.md first. Offline, no nightly query. All probes and scratch output
are local to val/a152. Run `source val/a152/env` from the root, then use .venv/bin/python
val/a152/build.py now val/a152/NAME.py. This runs val/wbuild.py with its
usual slot and redirects pipeline.build.BUILD here. Initial df -h . gave 81G.
Untyped probes have BELLA_ORACLE=off. No expectation or baseline edits.

I treat the two narrow permissions in the review request as the amendment
to E-02 and E-07. E-03 excludes auditing. Stops are counted separately.
Diagnostics are compared but only classes and names are reported.
D-01 to D-03 cover addresses and some immutable identities, D-08 covers
wording, D-19 covers compiled code retention. Frame and bytecode reads
remain excluded. The local C tree supplies the C references. Lib/types.py
is from the pinned interpreter.

## Reference checks

* Lib/types.py 259–303 forwards the generator protocol, 308–327 returns the
  function itself for native, marked and newly marked functions, 334–353
  wraps other callables and selects on their result.
* Python/bytecodes.c 3736–3746 uses GET_ITER with a yield-from argument here.
  Python/specialize.c 47–60 chooses the check at code creation. Python/ceval.c
  1140–1155 accepts self-iterators first, then checks only native coroutines.
  Objects/genobject.c 1226–1284 accepts marked generators directly but rejects
  one returned by __await__. Python/bytecodes.c 1651–1720 and Python/ceval.c
  3646–3666 distinguish await conversion, native re-entry and SEND.
* Objects/codeobject.c 2756–2832 constructs a fresh code object, 2518–2575
  compares flags and contents, 2591–2629 mixes fields and instructions.
  Objects/funcobject.c 655–705 checks type/deletion, free count and mismatched
  kinds before installing the supplied object.

## Evaluator findings

### Different answers for the same public layout

```python
import operator
def f(): yield 1
c = f.__code__
print(c.co_freevars == operator.attrgetter('co_freevars')(c))
```

CPython gives True. In meta.py the two values are () and () on the pin,
() and ('.run',) on L1, () and ('_l2_BE', '_l2_R') on L2, both before and
after a flagged copy. L1 also exposes ('.frame',) instead of () for the cells
by the second path. See Objects/codeobject.c 2692–2694, 2805–2832. The
private data predate the change. The inconsistency is new. HEAD used
ordinary lookup on both paths. The new code_objects.read handles
four field names, but a host attrgetter reads the host descriptor. The
same split affects functions without any use of types.coroutine (basic.py).
The ordinary function in L1 still has co_name `__bella_l1__` and both
evaluators expose private closure cells where `__closure__` should be None.
The actual calls, argument binding, iteration, genexpr and native return
in basic.py agree. See oldextra.log and the corresponding .ref/.l1/.l2 files.

### L2 loses the generator at coroutine creation

```python
import sys, types
async def task(): pass
def gen():
    c = task()
    print(c.cr_origin[0][2])
    c.close()
    yield 1
sys.set_coroutine_origin_tracking_depth(1)
next(gen())
types.coroutine(gen)
next(gen())
```

origin.py prints gen twice on CPython and L1. L2 prints gen then `<module>`.
Same on HEAD (oldextra.log). Objects/genobject.c 1145–1156 and 1541–1569
start with the creating frame. pipeline/l1/coroutines.py 49–63, 78–91
walks registered host code. L2 registers the initial generator code at
make, but the marked code is unequal and has no corresponding entry.

### Excluded function construction on evaluators

```python
import types
def g(): yield 1
print(type(types.FunctionType(g.__code__, globals())).__name__)
```

stopfn.py go prints function on CPython. Both evaluators exit 1 with
TypeError before printing, also on HEAD (old.log). Objects/funcobject.c
1105–1147 needs closure cells for a code object with free variables.
The source has none. The evaluator's private cells account for the difference.
This is outside E-07's new permission. The binary exits 70 naming function construction.

## Old expectations

* HEAD test_await_token.py required generator_based to print 1 on CPython.
  The other three had to exit 70 without stdout, naming types.coroutine or
  code.replace, and the evaluators had to name line 8. Now all must match
  exit 0, 1 and empty stderr. For s_proxy run it required 11 then end on
  CPython and compiled, and an empty-output types.coroutine stop on line 7
  in both evaluators. test_generator_wrapper now requires that successful
  trace everywhere.
* HEAD test_excluded_names.py put replace in BYTECODE and required a code.replace
  E-02 stop after start. The new READS entry requires start then read
  builtin_function_or_method while code:replace remains in the baseline.
  Removing the baseline entry would also remove this specific read row.
* Searched pipeline/tests and tools/tests for the names, diagnostics and
  readers of names-baseline.txt. test_missing_names.py still asserts exact
  list equality in test_the_names_the_runtime_lacks_are_the_listed_ones,
  including code:replace. test_small_names uses the list for skipping,
  test_store_refusals hardcodes a different descriptor. No other old stop
  assertion found.

## Audit of paths shared with ordinary programs

HEAD is 586fe187. I used git show and a local git archive under head/
for side-by-side runs, without changing the index or checkout.
archive.sh recreates that scratch tree. I removed the extracted snapshot
and temporary compilation caches after testing. emit.py
ran to_cpp under each tree. diff -qr on emit-old and emit-now was empty
for all six pipeline examples, C-3-15, 29, 41, 127 and 128, and bench.py.
These are untyped emissions, including ordinary functions, generator
suspensions and native coroutines. No emitter file changed.

size.cpp compiled twice with g++ -std=c++26 against the two runtime/include
trees gave the following byte counts.

| type | HEAD | this step |
|---|---:|---:|
| PyFunction | 152 | 152 |
| CodeObject | 32 | 48 |
| Generator (also native coroutine storage) | 232 | 232 |
| Code | 256 | 256 |

runtime.hpp adds body and filename only to CodeObject. The direct call
guard still compares code pointers. An installed copy misses that guard
until restoration. core.cpp and ops.cpp only change the CodeKind branches.
The original object is its own body representative. With no 0x100 bit the
hash reduces to the old pointer hash, and distinct original records remain
distinct. Staged equality still uses its group. types.cpp also changes
ordinary co_filename reads to cache the string (D-03 for identity). The
new assignment checks apply even to plain functions. generator.cpp takes
fn->code at creation instead of the emitted static record. They coincide
without replacement. The native operand branch in delegation still raises
TypeError in an unmarked generator. The await helper retains the native
path and checks marked generators, and the per-resume SEND code is unchanged.

## Whole-program protocol checks

case.py copies C-7-115. Its eleven lines (casepin.out) agree with the recorded
expectation and all three implementations, through wake 17. protocol.py
adds a callable instance, a partial, len, a non-callable, native and marked
functions, factories returning a generator, marked generator, native
coroutine, structural Generator, Generator plus Coroutine and scalar.
It calls and awaits the results, checks all five inspect predicates and
the ABCs, and drives the real and duck wrappers. The duck supplies its
own gi_frame value to check forwarding without inspecting a Python frame.
It checks both suspensions for send, throw and close across three parents
(ordinary yield from, marked yield from, native await) and two children
(marked and native). Of those 36 traces, only the six unmarked/native
ones reject conversion. A marked result from __await__ raises TypeError.
See Objects/genobject.c 430–504 and 625–714 for close and throw, and
Python/bytecodes.c 1676–1720 for SEND.

The same program marks inside a running generator, marks the function of a
suspended generator while a sibling shares the original code, restores and re-marks, and
checks shared nested code. The original instances keep their creation
code (Objects/genobject.c 69–76, 980 and 1226–1234). Dropping an unstarted
marked generator gives no warning (143–150 checks CO_COROUTINE).
The 3664 stdout bytes agree between the pin and binary, stderr empty.

Both evaluators have wider changes than the compiled runtime. L1 now
resolves every function and caches its code by node. It uses a native
generator entry with the public parameter list instead of the old plain
wrapper plus run_generator. Genexpr still has a separate helper. L2
attaches layout data to translated code and uses a cached generator code
with the intended flags. Both route calls, selected reads and code stores
through code_objects, and use host await instead of the former refusal.
The controls above do not establish that all ordinary observables are
unchanged. In particular direct code metadata has changed, mostly toward
CPython, while indirect lookup can still see the private layout.

## Generated boundaries

gen.py copies body.txt to boundary.py and writes the matrix in matrix() to rows.txt. The process driver is run.py.
The suffixes .ref, .l1, .l2 and .cpp on bare probe names are JSON-line
logs. Emitted C++ has a build tag before .cpp. Reproduce from the root with
the env file sourced, generate with .venv/bin/python val/a152/gen.py,
build with the build.py wrapper and tag now, and run .venv/bin/python
val/a152/run.py ref,l1,l2,cpp boundary. PYTHONPATH points to val/a152
so -P still finds peer152. Each selector has a fresh interpreter or binary.
The JSON lines contain selector, exit status, stdout and a diagnostic class
list or stop name. The whole-program comparisons in whole.py compare raw
bytes, including stderr. raw.py independently compared both compiled sweeps
again using the complete exit status and both raw byte streams, checking
the stop prefix and empty stdout for every 70. C-7-115 has 11 stdout lines. The account reports 10.
protocol.py has 297. Both match exactly on all three legs.

* 34 rows use the 17 non-flag keywords alone and paired with co_flags.
  The list comes from Objects/clinic/codeobject.c.h 191–200. co_flags
  itself appears alone throughout. 45 rows use empty, same and plus
  forms on 15 sources including peer152.foreign and the library's os.walk.
  The generator expression exposes gi_code. The class body is reachable
  through classmaker's co_consts on the pin, an E-02 access. Other
  comprehensions are inlined here.
* 128 rows OR or clear each bit 0–31 on unmarked and marked code, including
  no-ops. 21 rows read each co_* member or call the corresponding iterator
  method. 15 more cover operations, bad calls and method metadata.
* 96 stores/deletes cover eight targets by twelve values/actions, with
  both suspended and unstarted live generators in live. Six layout rows
  add a closure, mixed arguments, __class__, lambda, docstring and
  comprehension shadowing.
* The first binary imported pickle at startup, stopping all rows before
  the test. I moved the import into its branch (boundary-retry). The
  345 reference tuples are byte-identical across versions, and both
  evaluators were rerun on the moved pickle operation, both TypeError.
* L1 gave 208 exact, 116 replace and 16 assignment stops, 5 other answers.
  L2 gave 208 exact, 119 replace and 16 assignment stops, 2 other answers.
  All seven differences use E-02 bytecode access. The three class rows
  on L1 gave StopIteration looking for the class code. Both evaluators
  showed host co_names and co_stacksize. The pin prints () and 2, L1
  ('expr',) and 3, L2 ('strip', 'metadata', 'restore') and 5. Neither
  evaluator contains the original bytecode. HEAD already ran synthetic
  host bodies (eval1.run_generator and eval2._check_slots).

## Named stops

Each stop*.py defines run() and calls it only with the go argument.
With no argument the reference prints idle. stopcode.py uses actual
constructor fields from a trivial function on the pin so it reaches
the constructor without any earlier bytecode read. stopfn.py constructs
a generator function. stopreplace.py changes co_name. stopassign.py
installs the code of h into g (both zero free variables).

| selector with go | CPython | L1 | L2 | compiled, all 70 with no stdout |
|---|---|---|---|---|
| stopcode | code | code | code | creating an instance of built-in type code, E-02 |
| stopfn | function | TypeError | TypeError | creating an instance of built-in type function, E-07 |
| stopreplace | new | 70 code.replace | 70 code.replace | code.replace E-02 |
| stopassign | 2 | 70 function.__code__ assignment | 70 function.__code__ assignment | function.__code__ assignment E-07 |

All 16 idle runs succeeded with idle alone. The evaluator construction of
a code object matches the pin. The function case is explained above.
The build also named types.CodeType and types.FunctionType at the call
sites. HEAD types.cpp 2511–2514 refused every valid code assignment,
and its code type had no replace registration. Its constructor refusals
were already in place.

## Independent rerun of the author's selectors

sweep.py is the supplied sweep.txt. I ran the generator in
pipeline/tests/test_types_coroutine.py and compared each process's status,
stdout and diagnostic category independently, without using the expected
stop column to decide the result. For **each** of L1, L2 and compiled,
69 of 190 matched the pin, 117 stopped naming code.replace and 4 stopped
naming function.__code__ assignment. No different answers. The pin's
cross-kind assignment has a DeprecationWarning (funcobject.c 684–695).

The case also matches in both --modules closure runs (closure.py redirects
the staging cache locally), with empty stderr. The files branches, copies,
delegation and statements were copied directly from the four protocol
fixtures. All match exit, stdout (29, 63, 28 and 16 lines respectively)
and stderr everywhere. The last covers marked __aenter__, __aexit__ and
__anext__, exhaustion and the cause of failed conversion. The delegation
fixture includes the bare yield sleep0 shape, hand driven. The independent
driver checks 36 two-suspension paths in addition to those fixtures.
`generator:gi_frame` is still missing per names-baseline.txt, so real
frame introspection remains outside E-02.

Ruff --no-cache on the six pipeline files and case passed. lint.sh
reran dialect lint (411 case files and 6 drivers), cpython_names (13060),
opcode_tables, bootstrap_frames and shim_names --check, cold strict mypy
on C-7-115 and mypy on the six files. All passed. git diff --check clean.

## Compiled finding — marking changes the hash by exactly one bit

```python
def f(): yield 1
c = f.__code__
d = c.replace(co_flags=c.co_flags | 256)
print(hash(c) ^ hash(d) == 256)
```

hash.py prints **False** on CPython 3.15.2, L1 and L2, **True** on
the compiled leg. All exit 0. No address or actual pointer-derived hash
is printed. This is a new observable disagreement on the permitted idiom.
Objects/codeobject.c 2591–2629 folds the flags at 2616, then mixes the
first line, size and base instructions with further multiplies. Bella's
runtime/src/core.cpp 971–978 XORs the flag directly into the original
body's pointer hash. HEAD 971–976 already used pointer hashing for originals
but stopped at replace. D-01/D-02 cover ids and displayed addresses,
D-03 explicitly preserves value hashes, D-14 concerns seed compatibility,
and E-02's older exception concerns equality of distinct code objects.
None permits this boolean difference. Equal copies still work as dict keys.
Testing only hash equality, as the supplied suite does, misses this row.

The compiled results for the earlier evaluator findings are now in.
basic.py matches the pin throughout. meta.py prints () for all eight
layout reads, then matches method text signatures and doc presence before
inspect.signature reaches an E-01 stop in ast.parse. origin.py prints gen
twice. The L2 origin discrepancy and the split between descriptor and
direct reads are confined to evaluators in these tests. The two rewritten
await_token fixtures matched on all legs (whole.log).

## Callgrind

bench.py prints 1000 499500 on the pin and both binaries. cmp of
bench-old.cpp and bench-now.cpp is clean. count.sh uses
`valgrind --tool=callgrind --vgdb=no` with explicit output and log
files and callgrind_annotate --auto=no --threshold=100 in both modes.
These are Ir counts for 1000 calls and a loop over 1000 yielded integers.

| path | self HEAD | self now | inclusive HEAD | inclusive now |
|---|---:|---:|---:|---:|
| inc, total | 114000 | 114000 | 114000 | 114000 |
| calls, including the loop in the caller | 70206 | 70206 | 259350 | 259350 |
| loop over seq | 44220 | 44220 | 505092 | 504788 |
| seq resume, 1001 entries | 159227 | 159227 | 287306 | 287161 |
| seq factory | 77 | 77 | 666 | 520 |
| make_generator | 33 | 32 | 396 | 250 |
| native factory | 89 | 89 | 467 | 467 |

The ordinary function body takes 114 Ir per call. Self counts of the
loop and resume agree. The inclusive loop is 304 lower. The calling
tree accounts for it in the single factory call (146), iter (13) and
the single invoke_moving inside the resume (145). The factory's change
includes 1 fewer in make_generator itself and 145 fewer in allocation
under the constructor. This does not show a per-yield cost change.
Whole-process Ir was 29091659 versus 29083558, including startup.

Repeating Callgrind reproduced all reported self counts, including the
one-instruction factory helper difference, and both inclusive ordinary
call counts. The inclusive loop was 505092 versus 504774 on the repeat.
Whole-process Ir moved to 29091659 versus 29096147. Allocation and startup
variation make the totals unsuitable evidence of an across-the-board
speed change. old.tree/now.tree are from the first measurement and
old.out/now.out from the repeat.

## Complete compiled boundary results

table.py writes the comparison shown in counts.txt. Of 345 rows there
were **198 exact, 145 named stops and 2 different answers**. No crashes
or unclassified statuses. Stops were 116 code.replace, 16 function.__code__
assignment, 12 bytecode reads (including 3 class-body co_consts accesses)
and one import of pickle. CPython and both evaluators give TypeError for
pickle.dumps. copy.copy returns the code itself everywhere. The repr
shape check passes without exposing the address (Objects/codeobject.c
2490–2494). The dict containing both originals and their equal copies
has length two and the copies update the right keys.

| group | exact | stopped | different |
|---|---:|---:|---:|
| non-flag singles | 0 | 17 | 0 |
| pairs with flags | 0 | 17 | 0 |
| function kinds | 33 | 12 | 0 |
| set bit | 8 | 56 | 0 |
| clear bit | 57 | 7 | 0 |
| attributes | 11 | 9 | 1 |
| operations and bad calls | 9 | 5 | 1 |
| assignment and deletion | 74 | 22 | 0 |
| layout | 6 | 0 | 0 |

All generator sources, including lambda, instance, class and static
methods' functions, captured free variable, imported module, os.walk,
generator expression and already marked code gave the pin's answers.
The plain function, plain lambda and native coroutine stopped at replace.
Every store/delete answer agreed with CPython, including ValueError
before a body refusal when the number of free variables differs.

The full list of answering discrepancies follows.

1. `check gen hash` gives True compiled, False on each other leg.
   See hash.py above.
2. `attr gen co_filename` gives boundary.py True False compiled,
   boundary.py True True on each other leg. Minimal equivalent in
   boundary.py (the basename changes with the script's name)

```python
import os
def gen(): yield 1
c = gen.__code__
d = c.replace(co_flags=c.co_flags | 256)
print(os.path.basename(d.co_filename), d.co_filename == c.co_filename,
      os.path.isabs(d.co_filename))
```

Objects/codeobject.c 522, 2746 and 2830 preserve the input filename.
Both sides do preserve it. val/wbuild.py 19 passes p.name, a basename.
The emitted code_gen in boundary-retry.cpp records boundary.py. HEAD
types.cpp 2533 already reported that supplied string. D-12 discusses
the build path for __file__. The cause here is the build argument,
independent of the change to code copies.

I confirmed the cause with absolute.py, which changes the filename
argument to the full path in a build under the same slot mechanism.
pathcheck.py then gives `pathcheck.py True True` on all four legs. The
next line is the direct/attrgetter comparison above, True on the pin
and compiled, False on L1 and L2. All give True True True for the
wrapper's two code aliases and iterator identity. CPython and both
evaluators give True for the two frame aliases. The binary stops at
generator.gi_frame (70, E-02). Lib/types.py 271–303 forwards these
properties. The duck wrapper path had already verified frame forwarding
without requiring a real frame.

## Baseline integration

names.py ran the rewritten test_each_name_stops_with_its_exclusions_words
successfully and then compared tools.missing_names.measure() with the
checked-in list, the exact comparison in test_missing_names.py. next.log
shows **118 measured, 119 listed**. The sole extra listed name is
code:replace. The exact-list test will fail. This follows directly from
the newly registered method (types.cpp 4534), which HEAD lacked. It
does not indicate a reason to restore the previous read refusal. No
baseline was changed.

## Findings in priority order

1. **Compiled correctness** — hash.py distinguishes a permitted marked
   copy from CPython using only a boolean. New in this step.
2. **Evaluator consistency** — direct and indirect public layout reads
   now disagree on both evaluators, even without marking. The old
   exposure of private slots explains the indirect result.
3. **Integration** — the exact missing-names gate still expects
   code:replace to be absent. The rewritten exclusion test itself passes.
4. **Existing evaluator differences** — L2 skips a marked generator in
   cr_origin. Both evaluators raise TypeError constructing a function
   from the zero-free-variable example, which remains excluded compiled.
   The filename row was a build-input difference. No coroutine protocol
   mismatch was found on the compiled leg.

## Limits

I ran the focused programs, selectors, checks and controls above. I did
not rerun the entire pytest, validation or conformance suites, targets,
all of make verify, staging-check or the author's wider timing experiments.
I did not query CI or use the network. The benchmark is local and untyped.
I did not exercise asynchronous generators, asyncio or frame contents.
The class-body row reaches the class code via co_consts on the pin.
Direct __build_class__ use is excluded by E-01. The flag sweep covers
the 32 bits of the C int and the specified single and pair forms, not
every possible Python argument or every combination of operations.
