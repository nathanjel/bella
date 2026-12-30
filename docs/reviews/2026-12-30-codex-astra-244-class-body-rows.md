# A244 · D-68 conformance review

Review of 06b040b9 and 8b0f64c9 against 114c639d. Read CLAUDE.md and both w173 accounts. Offline, pinned .venv CPython 3.15.2, hash seed zero. No binaries built, test suites or corpus executions. Evidence paths relative to val/a244 unless qualified.

## Change boundary

Both commits together touch seven files. They extend the one kept program and its test, three linter files and two linter test files. The old exclusion of a later alias with its own parameter is replaced by a positive position/message check. No compiler, runtime, register or other changes.

## Kept program and pins

Recreated prog.py with the test header. Ran from the repo root with PYTHONHASHSEED=0 and bytecode writes disabled, using .venv/bin/python -P -s for the reference, -P pipeline/l1/run.py and -P pipeline/l2/run.py for the evaluators. All three printed 116 lines (ref, l1, l2). pins.py reads the literal pins and uses the test's `_expected` without importing or invoking the builder. `_expected` checks every departure's reference spelling and presence, requires the controls, and substitutes the Bella answers for comparison. No evaluator exception applies to these rows. L2 matches its full expected output. Both evaluators match the binary expectations on 36–84 inclusive, the L1 test slice. 13 reader departures, 20 parameter departures, 16 controls.

The first group pins both orders for list, set, dict, bare nested list, nested lambda and generator capture, and later nested def, lambda attribute and property. The second pins alias value, parameter and return annotations, bounds and defaults across all three declarations with and without a module binding, plus two inside-function cases. The controls include generic class base/body/annotations, earlier alias, generator, class assignment alone and only a bound. InsteadLocal has **no comprehension**. No kept row tests a class read together with the comprehension and later parameter read.

## Independent measurements

scans.py called .venv/bin/python -m tools.bella_lint --no-strict-types --select D-68. The sample is 300 files selected with seed 244 from the pinned sysconfig stdlib (test, tests, site-packages and __phello__ directories excluded). All 442 .py files under conformance/cases were linted only. Both scans exited 0 with empty stdout and stderr. See stdlib.files and cases.files. There are zero warnings there to execute. The kept program has 33 D-68 sites in the new section, precisely the 13 failing outer-variable reads and 20 parameter reads, no controls (kept.lint).

probes.py produced independent small sources under samples/, ran them and controls with the expression replaced by None in fresh namespaces under -P -s, and linted the original files via the same CLI. observations.tsv gives the observed result, control and exact positions. selected_prog.py reruns 36 cases as ordinary source on the reference and both evaluators. See selected.ref, selected.l1 and selected.l2. With no scan hits, the first five are five actual positive lint sites verified by execution. Classmethod and earlier method comprehension raised NameError versus 37, generic class constraint, method return and TypeVarTuple alias read 53 versus the parameter. Both evaluators agreed throughout the 36. These runs test scoping, with identity as the parameter check. Runtime-valid probes include constructs a static type checker might reject.

### Reader results

A direct method, a nested def, lambda attribute, property, classmethod, nested class's method, and list or generator in the method all raised NameError in both source orders with lambda capture. The enclosing function's parameter, local and nonlocal all work as triggers. A function declaring global y leaves the reader at the module's 53, as do an unbound name in the enclosing function and a class at module level. An explicit global or parameter in the method also keeps its own binding. A list, set or dict can trigger it. A generator capturing the target or lambda under a nested list suffices, even an empty outer iterable works. A nested inlined list merely reading y, a lambda default without closure, a plain target and a generator instead of the outer comprehension give 37.

### A244-1 · Sentence 1 overstates when the cell is empty

```python
def outer(y=37):
    class C:
        y = 81
        [lambda: y for y in ()]
        def f(): return y
    print(C.f())
outer()
```

CPython prints 37, as do L1 and L2. Deleting the assignment gives NameError versus 37. The same suppression holds for a direct read (`z = y`), a class declaration `nonlocal y`, or a prior plain `[y for y in ()]`. The assignment and read work on either side, the prior plain comprehension only before. A prior `[y for i in ()]` can also keep the enclosing binding. A class annotation `z: y` alone does not. A first iterable `[lambda: y for y in [y]]` itself supplies a class read. This is decided during scope analysis. Even calling the earlier method before executing the comprehension raises in the unsuppressed case (extra.py, during).

The precise trigger for the method cases is the class symbol becoming both CELL and `DEF_COMP_CELL`, with a reader that would otherwise close over the enclosing binding. `DEF_COMP_CELL` by itself also occurs with LOCAL or FREE, where the reader succeeds. State that CPython redirects the free read to an **initially** empty cell. A write can fill it.

```python
def outer(y=37):
    class C:
        [lambda: y for y in ()]
        def f():
            nonlocal y
            y = 99
            return y
    print(C.f(), y)
outer()
```

This gives 99 37 versus 99 99. The return agrees. The store goes to a different cell. See generic.py and the two-method version in extra.py. Also, the lost binding can itself be a type parameter. In this example CPython raises NameError and both evaluators return the parameter (generic.py).

```python
class C[y]:
    [lambda: y for y in ()]
    def f(): return y
print(C.f())
```

The same holds for a class inside `def outer[y]()`. Avoid restricting the affected free variable to an ordinary function local. The nested-class and generator cases below also require wording that covers reads through intervening scopes.

### Parameter results

For a target followed by a direct, class-visible read of that type parameter with no competing class use, CPython gave the module value, or NameError for a missing ordinary name. This covered list, set and dict targets, captured or plain. Alias value, generic method argument and return annotations, bounds, constraint tuples and type defaults on aliases, methods and classes all reproduced. TypeVarTuple and ParamSpec gave the same effect. The results persisted inside a function with a same-named parameter. Reversing the statement and comprehension or substituting a generator expression preserved the parameter. Generic class bases, keywords, body, annotations, method body and method annotation all kept the parameter.

A separate class read before, between or after preserved the parameter. This includes a normal value default, decorator expression, ordinary base expression and an iterable reached entirely through first iterables. A read in dead code counts. In contrast `x: y` and a method body use separate scopes and do not protect the parameter. `[[i for i in [y]] for j in []]` and `[y for i in ()]` protect only when **before** the binding comprehension. The inner iterable in the former belongs to the outer comprehension. See p_iter_*, p_inneriter_* and p_other_*.

### A244-2 · Sentence 2 needs a scope boundary, a sharper condition and a lookup correction

**The function body and nested expression scopes keep the parameter.** For example, with `y = 53` at module level,

```python
class C:
    [y for y in ()]
    def f[y]() -> y: return y
    type A[y] = (y, (lambda: y)())
print(C.f.__annotations__['return'], C.f() is C.f.__type_params__[0])
print(tuple(v is C.A.__type_params__[0] for v in C.A.__value__))
```

CPython gives `53 True` and `(False, True)`. L1 and L2 give `y True` (the type parameter) and `(True, True)`. In the alias, replacing the lambda call by `[y for i in [1]][0]` or `next(y for i in [1])` also keeps the parameter. Limit the sentence to references in the affected class-visible annotation scopes themselves. A value default like `def f[y](a: y = y)` supplies a surrounding read and protects the annotation. It is not a type-parameter default.

**“Other parameters” is too narrow.** Constraints also need to be explicit.

```python
y = 53
class C:
    [y for y in ()]
    class K[y: y]: pass
p = C.K.__type_params__[0]
print(p.__bound__ is p)
```

False on CPython (53), True on L1 and L2. The same holds for `K[y = y]` with `__default__`. `K[y, T: (y, int)]` loses y in `T.__constraints__[0]`, and `K[T: y, y]` loses the later y in T's bound. These are lazy runtime observations. The linter already caught all four.

**The class read exception is incomplete.** A nonlocal declaration alone prevents the effect.

```python
def outer(y=37):
    class C:
        nonlocal y
        [y for y in ()]
        type A[y] = y
    print(C.A.__value__ is C.A.__type_params__[0])
outer()
```

True on all three. No class read is needed. A prior inlined use can also protect the parameter. With `y = 53`, put `[y for i in ()]` just before `[y for y in ()]` in a module-level class containing `type A[y] = y`. The identity check is True. Move that extra comprehension after the binding one and CPython alone gives False. An ordinary class assignment or deletion is a different control.

```python
y = 53
class C:
    y = 81
    [y for y in ()]
    type A[y] = y
print(C.A.__value__)
```

All give 81. Insert `del y` after the assignment and all give 53. Removing the comprehension leaves both results unchanged. A class binder can already direct the lookup away from the parameter. Neither case warrants a D-68 warning. The clean condition is a change from a free reference to the declaration's type parameter with separate comprehension scopes to a global reference with inlining. A class read is one way of preventing that change. Include the examples above to explain the scope and order of reads.

**Missing module name need not give NameError.**

```python
class C:
    [len for len in ()]
    type A[len] = len
print(C.A.__value__ is len)
```

True on CPython, False on L1 and L2. Say that the changed lookup can fall through to the module and then builtins, raising NameError if neither provides the name. The diagnostic in checks.py should say this too. See reduced.py and its .ref, .l1, .l2 and .lint files.

## Linter review

The CLI comparison in observations.tsv covers 245 independent programs. At the marked reads, 99 differed from controls, 85 were warned at the exact location and 14 were silent. No marked unchanged read warned in this matrix. One program (r_note_post) also has a separately justified pre-existing annotation warning on the comprehension, checked by forcing that annotation in extra.py. The supplemental examples below include misdiagnosed outcomes outside the matrix.

### A244-3 · Missed free reads

```python
def outer(y=37):
    class C:
        [lambda: y for y in ()]
        class K:
            def f(): return y
    print(C.K.f())
outer()
```

NameError versus 37, no D-68. Replacing the nested class by `g = (y for i in [1])` and printing `next(C.g)` does the same. Both are in reduced.py. A generic nested class with a different parameter already warns, since the traversal enters through its parameter table.

All seven missing forms occurred **in both orders**. Each sample has a corresponding _before file. The code locations below are in tools/bella_lint/scopes.py.

| Sample under samples/ | Read | Cause |
| --- | --- | --- |
| r_inner.py, r_layer.py | Nested class method, with or without a binding in that class | Lines 354–355 skip the class. Also follow `is_free_class` through a class local on the way to a method. |
| r_sibling.py, r_defer.py | Sibling generator's y or a lambda in that generator | Lines 349–353 skip every comprehension site including a separate generator. |
| r_ann.py, r_methodann.py | `type A = y` in a method or `def g(a: y)` in it, forced via `__value__` or `__annotations__` | Lines 333–339 emit only for Function tables. The actual loads are in separate annotation tables. |
| r_augment.py | `nonlocal y` then `y += 1` | symtable treats the target as assigned, and lines 101–105 only mark Load. The implicit read raises before the write. |

The controls in the first three groups give 37. In the last group the method reaches its return of 38 only on the separate-scope side. The selected evaluator runs reproduce all four groups. generic.py also demonstrates the same loss at a class-body read under a method. The type-parameter-as-outer-binding examples of A244-1 go silent because from_function at lines 324–331 accepts only a Function binding.

### A244-4 · Private generic class bound loses its warning

```python
class P:
    [_K__x for _K__x in ()]
    class K[__x, T: __x]: pass
print(P.K.__type_params__[1].__bound__)
```

NameError versus K's first parameter, no warning (reduced.py). The type parameter and bound use `_K__x` in symtable. `_read_sites` at lines 107–116 still uses P while visiting the parameter list and associates the load with `_P__x`. Use the generic class's own private-name context for its parameter names before entering its body. In extra.py the converse, a target spelled `__x` in P, correctly has no difference.

### A244-5 · A redirected read can already have a value

At reduced.py:8 the rule predicts NameError on `return y` immediately after `nonlocal y` and `y = 99`. The read gives 99 on all three runs. The difference is at the store and the enclosing observation. At extra.py:16 a sibling setter has the same effect. A warning about a changed binding can be appropriate, but the guaranteed exception is false. For read-exact diagnostics, suppress the read warning when a dominating store establishes the same result and identify the redirected nonlocal write. For unknown call order describe the initially empty cell and possible NameError. The builtin example in A244-2 likewise has the right location with the wrong prediction.

### Live oracle

Yes, for its generated inputs. Read tools/tests/comprehension_scopes.py:389–482 and tools/tests/test_bella_lint.py:295–309, 387–434. `test_class_reads` takes 2,016 reader and 498 parameter programs, replaces the comprehension with None in controls, calls observations on each batch under the running interpreter with -P -s and seed 0, and compares actual values and exceptions. Parameter identity is encoded as None. A source marker independently supplies the expected location. `check_target` requires the exact id, line, column, target and message, or no findings. A difference disappearing on CPython while the warning remains, or vice versa, would fail for those cases. The separate site tests also check allowances. I reviewed this code without running the sweep.

The reader matrix does vary class assignment, read, nonlocal and earlier target. The parameter matrix's local alternative has no comprehension. Its `value_default` case observes the default itself, with no second, potentially affected read. It does not test the protective read condition. Add pairs with the same alias or annotation observed in both, varying only the additional class use, and include the failures above. Use an identity check for builtins and allow the observed results beyond the current 53/NameError assertions.

## Missing kept shapes

* Reader group — classmethod, nested class's method, list or generator in the method, sibling generator, deferred reads and implicit read in A244-3. Only a parameter of the enclosing function is used. There is no class example with an enclosing local, nonlocal, global or type parameter, class assignment/read/declaration, previous plain target, outer generator instead of an inlined comprehension or reader after a write. Nested def, lambda attribute and property are tested only after.
* Parameter group — constraints, ParamSpec and TypeVarTuple, self and forward references, nested expression scopes, generic function body, generic class keyword and method body, builtin fallback and private generic class name. Only an alias has earlier-statement and generator controls. `generic_inside` binds no same-named local or parameter. There is no inside-function generic class row.
* Condition — no paired class read in any position, including defaults, decorators, bases, annotations or nested iterables. No class assignment/deletion combined with the target. For a minimal pair keep GenericReads and add a separate class with `[y for y in ()]`, `type A[y] = y`, then `z = y`. Pin **parameter** on both sides. Use a separate class for each control because even a trailing read changes the whole class's symbol analysis.

## Suggested register wording

1. When inlining a list, set or dict comprehension gives the class a cell for a captured target, CPython 3.15.2 can redirect free uses of that name in functions defined on either side of the comprehension, including uses through nested scopes, to this initially empty cell. Reading it before a write raises NameError. A nonlocal write fills that cell. A compiled program uses the enclosing binding, which can also be a type parameter. A class binding or a direct class read of the name can prevent the redirection, as can an earlier inlined comprehension using that name.
2. In a class body, inlining a list, set or dict comprehension can make a later declaration's direct annotation-scope reads of a type parameter named like the target use global lookup on CPython 3.15.2. This affects alias values, generic function annotations and the bounds, constraints and defaults of type parameters of aliases, functions and classes, including self-references. Lookup can reach the module or builtins and raises NameError if the name is absent. A compiled program reads the parameter. This difference requires the inlined target to change the binding. A separate direct class read anywhere in the class, a class nonlocal declaration or an earlier inlined use can prevent it. For a name bound by the class, both sides may already consult the class namespace.

## Outside this review

* L1 differs from L2 on the earlier class-pattern release order (output line 86).
* L1 differs from L2 on the earlier dict-comprehension release order (87).
* L1 differs from L2 on the earlier slice cleanup rows (88–89).
* Earlier nested comprehension exception classes differ between evaluators (97–101, including RL-1790).
* Earlier traceback finalisation rows differ between evaluators (108–110).
* Earlier raise-from cleanup differs between evaluators (111).
* w173b separately records the generic function value-default lookup defect even without a comprehension. The parameter observations here do not depend on Bella's default value.

## Verdicts

1. **hold** — Replace the absolute method claim with the class cell condition in A244-1. Cover free reads through nested scopes and enclosing type parameters, an initially empty cell and the effect of nonlocal writes. For sentence 2 specify direct class-visible annotation-scope references that change from free type-parameter reads to global lookup when the target is inlined. Explain protective class uses and pre-existing bindings, include bounds, constraints and defaults of any parameter, and include builtin fallback. Exclude method bodies and separate nested expression scopes.
2. **hold** — Preserve the 49 verified rows. Add the paired protective-read controls above, the reader suppression and missing reader kinds, and representative positive and negative pins for each distinct binding and lookup outcome in the missing-shapes list. Put them inside the L1 slice, extend DEPARTURES and CONTROLS, update the length and any slice endpoints, and correct the test docstring's unqualified claims. Keep the fuller position combinations in the live sweep.
3. **hold** — Follow the affected free binding across ordinary classes, generator, annotation and type-parameter scopes, including class-local passthrough to methods. Locate augmented reads and use the correct private context for generic classes. Handle writes and builtin fallback as in A244-5. Extend the live comparison with the missed cases, same-value read after assignment, and protective controls. Require exact affected locations and silence at unchanged reads.
4. **accept** — Only the seven scoped files changed.
