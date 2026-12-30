# Closing review of w171

I reviewed 3353ce29 against 178921ec (HEAD~3) on f2372f36, with the author's 30 December decision on argument 2 fixed. The later edit in call.cpp is to NameIndex. I read CLAUDE.md and val/w171-REPORT.md. This review uses local sources and small Python programs only. All compiled results below are predictions from source unless explicitly credited to w171. No network, builds, suites, corpus, debugger, tracing, core files or git writes.

## 1. Runtime

The source change is confined to runtime/src/call.cpp:876–913. The dispatchers at 826–874 are identical to the parent. Both builtins still run clinic first (964, 1018). The two new helpers are noreturn, cold and noinline. No new test, allocation, lookup or call is on the success path. The parent already tested Class in both fallbacks. Only the failure edges changed, including the text of the retained first-argument stop. This supports the worker's hot-path claim. Source cannot certify the reported machine instruction counts (23/66 and 30/72) or linker placement. I did not rebuild.

Comparison with Objects/abstract.c:2497–2809 (3.15.2 calls the recursive instance dispatcher object_recursive_isinstance) follows.

* An exact instance wins even over a metaclass override. With an ordinary type, test the real MRO before reading the proxy's optional `__class__`. A missing attribute gives false, other errors escape, and only a different actual class gets a subtype test. Small immediate ints need only the exact match or object. For subclass, identity short-circuits only with an ordinary metaclass. Two real classes on the default path use the MRO.
* A union contributes its arguments in order. Both implementations walk tuple storage directly, ignore iteration overrides and tuple hooks, stop on true or error, and return false for empty. An invalid item behind success has no effect. Before success, an object with tuple bases can give CPython false then true, and gives the new error here. An ordinary bad item such as 0 already failed on both. Both runtime tuple branches still check the native stack at each level. The threshold is stack dependent (D-17), not a portable number of tuples.
* Lookup on the type and descriptor binding precede the fallback. Hook errors propagate and truth testing converts non-bools. A hook on the instance alone and `__mro_entries__` do not qualify. The two GenericAlias methods in runtime/prelude/bootstrap_c.py:305–309 raise the operation's own “argument 2 cannot be a parameterized generic”, even inside a union if reached. A union with None uses NoneType, and typing.Union[...] goes through the same union representation (runtime/include/bella/runtime.hpp:977, runtime/prelude/bootstrap_c.py:572ff). typing.Any is itself a class, so its metaclass controls instance checks. None of these paths gained validation.
* For a reached non-class leaf without a hook the old check_class read bases and either errored or stopped. The new invalid_classinfo goes straight to the operation's argument 2 error. In real_issubclass a non-class first argument still goes to check_derived first. The type methods in runtime/src/types.cpp:1745–51 call these real checks with a class as self.

## 2. Evaluator boundary

Evidence is in this directory. `bash val/a240/run.sh checks` runs one small program sequentially on the three requested commands, with seed 0, bytecode writes and cores off. Substitute each stem below. Files `*.py.out`, `*.l1.out`, `*.l2.out` contain the actual outputs. All runs exited 0 with empty stderr. These are independent probes, separate from the kept program.

**The 97 labelled checks in checks.py** gave identical L1 and L2, 76 exact matches to CPython and 21 D-80 changes. For each builtin the changes were star, alias, default, import, map-lambda (False or [False]), before (True), before-error (info KeyError 9), after-false (hook False), union-bad (True). Also i-proxy-p (proxy False), i-claim (claim True), i-proxy-raise-p (class! LookupError 7). All became the right argument 2 error. The earlier hook in after-false still ran. The additional focused probes below disprove the stronger “only D-80 differences” claim.

**Controls.** Identity, type and name stayed visible. Both builtins reported “expected 2 arguments, got N” for N = 0, 1, 3 and “takes no keyword arguments” with ordinary keywords. The 18 argument checks in edges.py agree too, including unsuitable star and double-star operands, duplicate and non-string keys, keyword fn, empty keyword map, and two bad operands. L1 routes through eval1.py:979–983 and 2187–2203, L2 through eval2.py:120, 677 and 765. The aliases and defaults work because the callee object is recognized at call time.

* The exact Bad instance bypassed its raising metaclass. Checking Bad against itself with issubclass called the hook and raised. A non-bool answer logged I or S then bool, a failing descriptor logged bind once, and the false hook before the metaclass ran in order. Proxy read once on fallback, zero on exact or MRO success. A raising proxy propagated LookupError on a real type.
* Pair overrode iteration, indexing, length and the hooks. No override ran. CPython uses PyTuple_GET_SIZE/ITEM, the runtime uses items, the helper calls tuple.__iter__ directly. Both empty and nested misses gave False. None and type(None) matched str | None. The direct and early list[int] checks gave the exact generic errors, late gave True. For x = 1 or int, typing.Any gave “TypeError typing.Any cannot be used with isinstance()” and False respectively (pinned typing.py:592–604). typing.Union[str,int] gave True on both. typing.Union[typing.Any,int] raised on instance, succeeded on subclass. No MRO entry hook ran on an object or class.
* There is no ordinary union subclass to check. `class U(types.UnionType): pass` raises TypeError “type 'typing.Union' is not an acceptable base type”. `class U(int | str): pass` raises TypeError “Cannot subclass int | str”. Confirmed on all three Python legs. Compiled predictions follow types.cpp:3928–43, cpython_names.inc final:typing.Union, and bootstrap_c.py:636–641.

### Calls made inside other calls

Use `class P: __bases__ = ()`, `p=P()`, and either `f,x=isinstance,1` or `f,x=issubclass,int`. E2 means the respective D-80 error in §5. Arity means TypeError “isinstance expected 2 arguments, got 1” or its issubclass counterpart. These are measured for both operations. The C++ column is by reading.

| Call | CPython | Compiled | L1 | L2 |
|---|---|---|---|---|
| `f(x,p)` via alias, builtins, default, or `f(*[x,p])` | False | E2 | E2 | E2 |
| `list(map(f,[x],[p]))` | [False] | E2 | [False] | [False] |
| `list(filter(f,[x]))` | arity | arity | arity | arity |
| `list(filter(functools.partial(f,x),[p]))` | [] | E2 | [] | [] |
| `functools.partial(f,x)(p)` | False | E2 | False | False |
| `operator.call(f,x,p)` | False | E2 | False | False |
| `f.__call__(x,p)` | False | E2 | False | False |
| `list(map(lambda y: f(x,y),[p]))` | [False] | E2 | E2 | E2 |

A raw filter predicate gets one argument. Partial supplies the other in the meaningful filter case. Runtime iterating.cpp:728–731, 901–914 invokes the stored callable. Prelude _functools.py:257–287 and _operator.py:359–361 call it too. Both builtins therefore reach call.cpp even indirectly. The worker also reports compiled map and partial for isinstance. The evaluators intercept the immediate callee only. The raw host builtin remains inside the callback, a bound call wrapper or a partial. A lowered lambda brings the call back under interception. This is a hole in dialect coverage even though these unadapted calls match CPython. Merely replacing the visible builtin with a partial would break identity, type and attributes.

### New differences outside the requested error

1. **A valid tuple can fail.** In depth.py set `sys.setrecursionlimit(300)`, start `t=int` and do `for _ in range(500): t=(t,)`. CPython prints True for `isinstance(1,t)` and `issubclass(int,t)`. Both evaluators raise `RecursionError: maximum recursion depth exceeded`. Ten levels succeed everywhere. Line 149 consumes a Python frame per tuple where the parent called the host's native walk. The launcher's 20000 limit (run.py:271) merely hides this on ordinary inputs. D-17's native-stack caveat does not explain consuming Python frames on this data.
2. **The wrapper can run program code on a rejected keyword.** In keywords.py and control.py a dict already contains a str subclass key. CPython refuses keywords with no hash call. Both evaluators call the key's hash once more, which can even replace TypeError with LookupError. A minimal version follows. The untouched divmod gives the normal refusal on all legs. The same Python forwarding signature around divmod reproduces the failure even on CPython. Binding `**kw` at eval1.py:164 has already changed semantics before line 167 can delegate.

   ```python
   class K(str):
       def __hash__(self):
           if armed: raise LookupError("rehash")
           return str.__hash__(self)
   armed = False
   kw = {K("k"): 2}
   armed = True
   isinstance(1, int, **kw)
   ```

3. **Union recognition follows a public variable.** In union.py define `class Fake: __args__=(int,)`, set `u=int|str`, then `types.UnionType=Fake` (restored in finally). CPython still returns True for `f(x,u)` and raises E2 for `f(x,Fake())`. Both evaluators reverse the answers for both builtins. Lines 145–147 read the mutable attribute twice. The runtime compares the stored type pointer. This is distinct from subclassing a union.
4. **An argument 1 getter disappears even when the error belongs to argument 1.** In first.py use `class M(type): __bases__=property(lambda cls: [])`, `class X(metaclass=M): pass`. CPython's `issubclass(X,0)` raises “issubclass() arg 1 must be a class”. Both evaluators now raise E2. A getter raising KeyError(5) instead loses that error, and a logging getter returning a tuple loses the log even though all raise E2. The same cases with an ordinary type in place of 0 all return False without the getter. Objects/abstract.c:2714–2725 skips both validations only for **two** real types. Otherwise it validates derived first, even a class. Line 157 skips that read for a real class. This is new in the evaluators. The compiled parent already skipped it. Rejecting invalid argument 2 need not suppress prior argument 1 validation.

### Operand lifetime

life.py has 30 rows including two fresh finalizers, starred calls, nested errors, wrong arity, rejected keywords, a non-callable hook, a raising truth test, a raising proxy and a raising hook. It retains each exception across a marker and then deletes it. With an ordinary invalid leaf `f(A(),B())` prints B A TypeError held end, including when nested. A successful false hook prints check B A False held end. Truth failure gives truth B A ArithmeticError held end. The proxy survives its own failing getter until the saved exception is dropped. No new operand leak was observed. Both finally blocks clear the helper references on the ordinary escaping paths, including item on tuple unwind. A program's own raising method can still own its operands through its traceback. L2 agrees on all 30, L1 on 28. The same L1 reversal for isinstance occurs via the unadapted operator.call in edges.py (see Outside this review).

## 3. What the kept test proves

By inspection of pipeline/tests/class_information.txt:57–63, 89–115, test_class_information.py:10–48 and test_async_define.py:12–34, the 79 rows are 77 main lines plus two separate invocations. The two operation blocks have 7 × 4 + 5 = 33 lines each, followed by 11 shared lines. The reference assertion fixes status, the entire literal-derived output and empty stderr independently of the three Bella runs. legs supplies two interpreter commands and one single-element binary command. Nothing reads CPython's output to construct the Bella answer.

* For each operation, empty, base and raises each differ in the direct, before and nested positions. Empty and base are False, True, False in that order. Raises logs bases and raises LookupError in all three. The Bella branch replaces those strings with E2 **before** computing the before expectation. The 19th is proxy-empty (class False versus E2). A compiled reversion on any one row fails line 41. A CPython change on any one fails line 38. Both also catch extra or missing events. The after positions all require a bare True.
* The 58 common lines are 24 per operation (three skipped after positions, all four positions for list, absent, hook and alias, five extra controls) plus ten shared. They exercise skipped errors, ordering, a nested tuple subclass that must bypass __iter__, both boolean hook results, a hook ahead of a throwing getter, generic text, ordinary and generic unions in both orders, a proxy in both argument positions and the exact instance path. The ten include three first-argument failures and a first-argument hook override. Union construction, class pattern, except and singledispatch registration exercise adjacent validation paths outside the fallback. The row helper calls `fn(*args)`, so alias-like parameter passing and starred success/error calls really are covered.
* The two separate rows require exact False and True on the three Python processes. For compiled they check exit 70 and a substring only. They do not pin the revised stop name or preceding stdout. The previous stop text would also satisfy the assertion.
* Missing from these files are exact instance versus an overriding metaclass, identity under subclass hooks, raising or non-bool metaclass hooks and checker release before truth, descriptor errors, proxy getter failure, empty and deep tuples, None unions, typing.Any and typing.Union construction (including a non-class member), attempted union subclassing, and __mro_entries__. Also absent are arity/keyword failures, explicit identity, default and imported builtin, the callback matrix, finalizers and retained exceptions, visible successful or masked bases reads, first-argument metaclass lookup on an invalid second operand, and rebinding the union type name. A passing test here alone cannot establish evaluator transparency.

## 4. First argument

The local builtins/functions.rst:1148–1159 names cls, talks about a class and its subclasses including itself, then lists permitted classinfo and says “In any other case, a TypeError exception is raised.” That is support for requiring a class. It does not define whether a non-type with a tuple attribute qualifies, or spell out a first-operand protocol or validation order. Contrast the explicit classinfo sentence at 1131–1145. The type constructor at 2182–2196 and reference/datamodel.rst:1251–1254 describe the bases of a class, without the converse. The latter's 2836–2854 puts __mro_entries__ at class creation, and 2995–3023 describes check hooks. No rule in these passages mandates the abstract walk. “Silent” is accurate about that protocol, too broad about the ordinary domain of cls.

In first.py `P(b).__bases__` logs first and returns b (None makes it raise LookupError), H logs hook and returns True, Info logs second and returns (). Counts below include validation. S means one first read then exit 70 with “issubclass with a first argument that is not a class but has __bases__”. E1 means TypeError “issubclass() arg 1 must be a class”.

| `issubclass(a,b)` operands | CPython | Compiled | L1 | L2 |
|---|---|---|---|---|
| `P(()), int` | 2 reads, False | S | 2 reads, False | 2 reads, False |
| `P((int,)), int` | 2 reads, True | S | 2 reads, True | 2 reads, True |
| `P((str,P((bool,)))), int` | 3 reads, True | S | 3 reads, True | 3 reads, True |
| `P([]), int` | 1 read, E1 | 1 read, E1 | 1 read, E1 | 1 read, E1 |
| `P(None), int` | 1 read, LookupError | same | same | same |
| `P(()), H()` | hook True | hook True | hook True | hook True |
| `P(None), ()` | False, no reads | same | same | same |
| `P(()), Info()` | first second first False | S | first E2 | first E2 |
| `P([]), Info()` | first E1 | same | same | same |
| `P((int,)), (str,int)` | 4 reads, True | S | 4 reads, True | 4 reads, True |

**Smallest uniform rule with no new semantic deviation.** Preserve dispatch, including tuples, empty tuples and hooks, before checking argument 1. Keep the two-real-type MRO path. At the fallback follow CPython's check_class on the first operand, treating missing/non-tuple as E1 and propagating other errors. Reject a non-class second operand under D-80 after that validation. For a tuple-backed non-class first operand and real classinfo, validate that class's bases and do CPython's identity and bases walk (abstract.c:2535–2584, 2712–2729), including the second read and left-to-right short circuit. This needs only a cold runtime implementation plus the line 157 correction for real first operands. A uniform E1 for every non-class on the default path would take less code but change the first argument too and need an explicit decision. Retaining the named stop was the assignment here, so the existing split is disclosed separately from the step's regressions.

## 5. Scope for the author's D-80 entry

Suggested wording for the compiled program follows.

> At a reached classinfo leaf, after the normal type, tuple, union and applicable special-method paths, an object that is not a class cannot qualify by supplying __bases__. Where argument 2 validation is reached, isinstance and issubclass raise their normal argument 2 TypeError without trying that attribute. CPython 3.15.2 reads it even if the answer will be an error. A tuple, including a tuple subclass, enables CPython's abstract inheritance check. The compiled program therefore omits that lookup's effects and exceptions, the instance's subsequent __class__ lookup, the abstract bases walk, and any later alternatives the new error cuts off. Earlier checks and their effects stand. A prior match still succeeds. The rule applies equally when a callback invokes the builtin.

E2 is exactly one of the following.

```text
TypeError isinstance() arg 2 must be a type, a tuple of types, or a union
TypeError issubclass() arg 2 must be a class, a tuple of classes, or a union
```

Small witnesses below share only these definitions where needed. Read `f(x,y)` as either `isinstance(1,y)` or `issubclass(int,y)`. Each expression is independent. The runs in register.py, checks.py and first.py record values, exceptions and events. All examples in the next two tables give E2 without the listed events in the compiled path. The before/after comparison matters here. For tuple bases the compiled parent stopped after the getter. CPython's subsequent operations were already absent there. For non-tuple or throwing getters the step actually removes user code that the compiled parent ran.

```python
class P: __bases__ = ()
p = P()
```

| Expression | CPython 3.15.2 |
|---|---|
| `f(x,p)` | False. Giving P bases (int,) still gives False. CPython walks from the first side toward p. |
| `f(x,(p,int))` | True. The false result permits the later match. Nested tuples work the same way. |
| `f(x,typing.Union[p,int])` after importing typing | True. The typing constructor actually accepts this member. `int \| p` instead fails at construction. |
| `f(x,(p,list[int]))` | TypeError “isinstance() argument 2 cannot be a parameterized generic” or the issubclass version. Same exception class, different cause and text. |
| `f(x,(p,H()))` with H below | prints later, raises ValueError(6). Even later hooks, exceptions or another proxy read can disappear. |
| `f(x,Loud())` | prints bases, raises KeyError(3). Any non-AttributeError from this lookup can be displaced, including another TypeError. |
| `f(x,Visible())` | prints bases, then E2. Even a rejected non-tuple can have effects. |
| `f(x,Missing())` | prints missing, then E2. AttributeError is masked by CPython. |
| `f(x,Drop())` | prints del, then E2. The getter result and its release disappear too. |

```python
class H:
    def __instancecheck__(self,x):
        print("later")
        raise ValueError(6)
    __subclasscheck__ = __instancecheck__

class Loud:
    @property
    def __bases__(self):
        print("bases")
        raise KeyError(3)

class Visible:
    @property
    def __bases__(self):
        print("bases")
        return []

class Missing:
    @property
    def __bases__(self):
        print("missing")
        raise AttributeError()

class R:
    def __del__(self): print("del")
class Drop:
    __bases__ = property(lambda self: R())
```

The other side of the check can also execute program code. Here are direct True results without a later match, and examples of omitted exceptions beyond the classinfo getter.

```python
class Claim:
    @property
    def __class__(self):
        print("class")
        return p
class Fail:
    @property
    def __class__(self):
        raise KeyError(4)
class Walk:
    @property
    def __bases__(self):
        print("walk")
        raise RuntimeError(5)
class Proxy: __class__ = Walk()
class Meta(type):
    @property
    def __bases__(cls):
        print("meta")
        return (p,)
class A(metaclass=Meta): pass
```

| Expression | CPython 3.15.2 |
|---|---|
| `isinstance(Claim(),p)` | prints class, True by identity. Returning int instead prints class, False. |
| `isinstance(Fail(),p)` | KeyError(4) from __class__. |
| `isinstance(Proxy(),p)` | prints walk, RuntimeError(5) from bases of the reported class. |
| `isinstance(A(),p)` | prints meta, True through the abstract walk. |
| `issubclass(A,p)` | prints meta twice, True. The first call validates derived, the second is the walk. The runtime already omitted the validation read in the parent. See §2 for the separate evaluator regression. |

Ordinary missing bases with no side effects give the same E2. `f(x,(int,p))` still gives True without touching p. A hook is looked up on the type of the candidate, and its own return or error still wins. A general syntax check cannot distinguish these runtime cases (tools/bella_lint/rules.py, D-80 Rule("no")). The first-argument stop, the evaluator errors in §2 and host callback gaps should not be justified by this wording.

## For the integrator to run

I recorded both reference outputs on CPython. I did not compile either program. The first is integrator.py. The predicted compiled output starts with True True, then the pre-existing E2 for issubclass, then four E2 errors per operation. The explicit call wrapper is backed by slots.cpp:165, 443–444. This checks native depth, exception precedence, callback dispatch and whether the compiled typing constructor accepts the non-class member all the way through.

```python
import sys
import operator
import functools
import typing
sys.setrecursionlimit(300)
t = int
for _ in range(500):
    t = (t,)
print(isinstance(1,t), issubclass(int,t))
class M(type):
    __bases__ = property(lambda cls: [])
class X(metaclass=M): pass
try:
    print(issubclass(X,0))
except TypeError as e:
    print(e)
class P: __bases__ = ()
p=P()
for f,x in ((isinstance,1),(issubclass,int)):
    try: print(operator.call(f,x,p))
    except TypeError as e: print(e)
    try: print(list(filter(functools.partial(f,x),[p])))
    except TypeError as e: print(e)
    try: print(f.__call__(x,p))
    except TypeError as e: print(e)
    try: print(f(x,typing.Union[p,int]))
    except TypeError as e: print(e)
```

CPython prints

```text
True True
issubclass() arg 1 must be a class
False
[]
False
True
False
[]
False
True
```

The second is binding.py. I also ran it through both evaluators, which match. This isolates an existing release-order question at call.cpp:848–850. I expect the first compiled truth test to precede del because bound lives to block exit. The subclass branch uses a temporary at line 870.

```python
class Hook:
    def __get__(self,x,c):
        print("bind")
        return Checker()
class Checker:
    def __call__(self,x):
        print("call")
        return Answer()
    def __del__(self): print("del")
class Answer:
    def __bool__(self):
        print("truth")
        return True
class Info:
    __instancecheck__ = __subclasscheck__ = Hook()
print(isinstance(1,Info()))
print(issubclass(int,Info()))
```

CPython prints

```text
bind
call
del
truth
True
bind
call
del
truth
True
```

## Outside this review

* `isinstance(1,Info())` in binding.py with a descriptor producing a temporary checker gives CPython bind call del truth True, compiled by reading bind call truth del True in both revisions.
* `issubclass(X,0)` for the metaclass property returning [] above gives CPython E1, compiled E2 in both revisions. The evaluator change is reviewed in §2.
* `operator.call(isinstance,A(),B())` with printing destructors and a raising B.__instancecheck__ (edges.py) gives CPython and L2 caught A B done, L1 caught B A done even without interception.

## Closing verdicts

1. **Runtime — accept.** The dispatch, successful paths and hook order are unchanged by w171. No new runtime failure found outside the decision. Native depth and instruction counts were assessed by source only.
2. **Evaluators — hold.** To lift, route rejected keyword calls to the original builtin before Python `**kw` binding, including nonempty expanded mappings. Capture the genuine union type once outside the program. Replace per-tuple Python recursion with a lazy explicit walk using tuple storage, preserving short circuit and clearing traversal references on unwind. Before E2 on issubclass validate the first operand's optional bases even for a real class, preserving getter effects, E1 and getter exceptions. Apply the same class check when map, partial, filter with a partial, operator.call and the builtin call wrapper actually invoke f. Keep the exposed builtin, stored partial.func and one-argument filter error intact. Pin the counterexamples in §2 on both levels. The four changes outside D-80 must disappear and the callback rows must follow the compiled column.
3. **Kept rows — accept.** Both sides of all 19 changes are independently enforced. The coverage gaps in §3 matter for the evaluator fix, but do not invalidate those assertions.
4. **First argument — accept for this step.** The requested stop survives with a more specific name. The evaluators still walk on valid classinfo. The legs still disagree on that input. The mixed invalid-argument regression belongs to hold 2. Section 4 gives a consistent follow-up rule.
