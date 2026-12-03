# Bella review S51 (the external review of phase 1, at `a5b1f65`): a swarm of Sonnet reviewers

- **Date:** 2026-12-03
- **Reviewer:** eight `claude-sonnet-5-5` agents, one per area of phase 1, each independent of the others and of the codex review run beside them (A51)
- **Scope:** phase 1 as a whole, by area of the spec (v0.78): classes and the object model, built-in scalars and text, containers, exceptions and control flow, functions and scoping, the standard library for text, for numbers and time, and io/os/sys; in a worktree of its own at `a5b1f65` (`bella-r51`)
- **Reference interpreter:** CPython 3.15.2 (the worktree's `.venv/bin/python`), its C source read from the 3.15.2 tarball

The external review that closes phase 1 (`docs/phase1-final-round.md`, "After the decisions"). Each agent was told the spec's
exclusions and deviations, to build only through the worktree's two-slot runner (`r51_both.py`), to report only what it
reproduced, and to list separately the stops by name it met on features the spec marks \[P1\]. The reports below are as the
agents wrote them (`R51-sonnet-<area>.md` in the worktree), one section per area; a report's own headings are one level down
here. Tag S51 in the review log, where every finding has its reproduction and verdict. Probe paths (`review/s-*`) are the
worktree's and do not outlive it.


## Area `classes`

Worktree a5b1f65. Programs are under review/s-classes-sonnet/ (p1..p12, f1..f3).

### Findings

#### F1. repr of a datetime/date/timedelta subclass uses `__qualname__`; CPython's C module uses the bare class name

Program (review/s-classes-sonnet/f3/prog.py):

```python
import datetime

class Top(datetime.date):
    pass

class Outer:
    class Nested(datetime.timedelta):
        pass

def make():
    class Local(datetime.date):
        pass
    return Local(2020, 1, 2)

print(repr(Top(2020, 1, 2)))
print(repr(Outer.Nested(1)))
print(repr(make()))
```

CPython 3.15.2 (with `_datetime`):
```
Top(2020, 1, 2)
Nested(days=1)
Local(2020, 1, 2)
```
Compiled:
```
Top(2020, 1, 2)
Outer.Nested(days=1)
make.<locals>.Local(2020, 1, 2)
```

Cause: datetime is compiled from `_pydatetime.py`, whose reprs use `self.__class__.__qualname__` (lines ~780, 1103, 1614, 2209, 2514 of `_pydatetime.py`), while `_datetime.c` prints `Py_TYPE(self)->tp_name`, i.e. `__name__`. Running the pinned CPython with `sys.modules['_datetime'] = None` gives the compiled output, so it is the Python/C difference. Spec section 7 and D-20 (deviations.toml) say a difference between `_pydatetime` and the C accelerator that is not listed is a defect; this one (also for `time`, `datetime`, `timedelta`, `timezone` subclasses defined in a function or nested in a class) is not listed. Only classes whose `__qualname__` differs from `__name__` show it.

Sure: high (reproduced twice, reduced).

#### F2. A class's `__module__` reads the enclosing function's local `__name__`

Program (review/s-classes-sonnet/f4/prog.py):

```python
def local_name():
    __name__ = "fakemod"
    class A:
        pass
    return A.__module__

def param_name(__name__):
    class A:
        pass
    return A.__module__

def closure_name():
    __name__ = "closure"
    def inner():
        class A:
            pass
        return A.__module__
    return inner()

print(local_name())
print(param_name("p"))
print(closure_name())
```

CPython: `__main__`, `__main__`, `__main__` (each on its own line).
Compiled: `fakemod`, `p`, `closure`.

Cause: CPython's class body starts with `__module__ = __name__` compiled as LOAD_NAME, which looks only at the class namespace, the module globals and the builtins, never at an enclosing function's locals or cells. `pipeline/l1/frontend.py:1234` builds the prologue `store("__module__", ast.Name(id="__name__", ctx=ast.Load()))` as an ordinary name load, which the scope analysis resolves to the enclosing function's local/free variable. (Control: `type("T", (), {}).__module__` is right in the same function.) Exotic (a function with a local or parameter named `__name__`), but it is plain class-statement semantics. `__qualname__` is not affected (checked).

Sure: high (reproduced, reduced to 4 lines).

#### F3. Three-argument `pow()` never tries the second operand's `__rpow__` (changed in CPython 3.14)

Program (review/s-classes-sonnet/f6/prog.py, reduced; addresses removed from the rows that matter):

```python
class R:
    def __rpow__(self, other, mod=None):
        return ("rpow", other, mod)

class P:
    def __pow__(self, other, mod=None):
        return ("pow", other, mod)

class Q(P):
    def __rpow__(self, other, mod=None):
        return ("Q.rpow", type(other).__name__, mod)

def show(f):
    try:
        print(f())
    except TypeError:
        print("TypeError")

show(lambda: pow(2, R(), 5))
show(lambda: pow(2.5, R(), 5))
show(lambda: pow(P(), Q(), 7))
```

CPython 3.15.2:
```
('rpow', 2, 5)
TypeError
('Q.rpow', 'P', 7)
```
Compiled:
```
TypeError
TypeError
('pow', <__main__.Q object at 0x1f593850>, 7)
```
(`pow(2.5, R(), 5)` is TypeError in both: float_pow refuses a modulus before `R.__rpow__` is reached, so only the first and third rows differ.)

So (a) the right operand's `__rpow__` is not called with the modulus, and (b) a subclass on the right that overrides `__rpow__` does not get priority in the three-argument form. Two-argument `pow(2, R())` and `2 ** R()` are right.

Source: `runtime/src/bigint.cpp` `b_pow` (about line 519) says "a three-argument power is the first operand's alone (slot_nb_power never reflects)". CPython 3.15.2's `Objects/typeobject.c` `slot_nb_power` (line 10851) copies SLOT1BINFULL for three arguments: it calls the subclass's `__rpow__` first when `type(other)` is a proper subtype that overloads it, then `self.__pow__(other, mod)`, then `other.__rpow__(self, mod)` (`vectorcall_maybe(... __rpow__ ...)` with the modulus). The 3.14 changelog (three-argument `pow()` now tries `__rpow__`) is the origin. Found by a generated sweep over 14 binary operators x ~18 operand shapes (forward, reflected, subclass priority, NotImplemented fallbacks, in-place variants, int/float/list/tuple/str operands, 3-arg pow); `pow3R` was the only row that differed (program: review/s-classes-sonnet/p21/prog.py).

Sure: high (CPython source read, reproduced twice).

#### F4. Binary operators: a right operand whose class merely inherits from the left operand's built-in-based class takes priority as if it overrode the reflected method

Program (review/s-classes-sonnet/f8/prog.py):

```python
class F(int):
    def __add__(self, other):
        print("F.__add__")
        return "F-add"

class F2(F):
    pass

class R(int):
    def __radd__(self, other):
        print("R.__radd__")
        return "R-radd"

class R2(R):
    pass

print(F(1) + F2(2))
print(R(1) + R2(2))
```

CPython 3.15.2:
```
F.__add__
F-add
3
```
Compiled:
```
3
R.__radd__
R-radd
```
CPython only tries the right operand's reflected method first when its type is a proper subtype AND its `__radd__` is a different object from the left type's (`method_is_overloaded` in `slot_nb_add`, typeobject.c SLOT1BINFULL). `F2` inherits everything from `F`, so the left `F.__add__` must run (first output); and `R2` inherits `R.__radd__`, so the plain `int.__add__` answers (3) and `R.__radd__` is not called. Compiled does the opposite in both.

Source: `runtime/src/ops.cpp`, `binary_op1` (about line 429):
```cpp
Obj rb = type_lookup(tb, intern(rname));
Obj ra = is_heap_obj(a) ? type_lookup(ta, intern(rname)) : Obj{};
if (!rb.is_unset() && rb != ra) { ... call b's reflected first ... }
```
`is_heap_obj(a)` is false for an instance of a subclass of a built-in (`is_subclass_instance`), so `ra` stays unset and every inherited reflected method counts as an override. A user class on `object` is right (`class Plain: __add__/__radd__` printed `Plain.__add__` in both).

Found by a generated sweep (review/s-classes-sonnet/p22/prog.py): for each of int, float, complex, str, bytes, list, tuple, set, frozenset, dict, every binary operator (and comparison), subclass `S` overriding the forward, reflected, both or neither dunder, returning a value or NotImplemented, over the operand pairs (T,S) (S,T) (S,S) (S,S2) (S2,S) (T,T) with `S2(S)` inheriting. Only the pair `(S, S2)` differs, for every operator that the base type has as a number or sequence slot: int 12 operators, float 7, complex 5, str `+ * %`, bytes `+ * %`, list/tuple `+ *`, set/frozenset `| & - ^`, dict `|` (each 6 scenarios of 8 fwd/rev/both x value/NotImplemented). Comparisons agree (do_richcompare has no override test, and the runtime matches).

Sure: high.

#### F5. `x += y` on a list or bytearray subclass that defines `__add__` (and no `__iadd__`) calls `__add__`; CPython uses the built-in in-place concatenation

Program (review/s-classes-sonnet/f9/prog.py, first half):

```python
class L(list):
    def __add__(self, other):
        print("L.__add__")
        return "L-add"

class B(bytearray):
    def __add__(self, other):
        print("B.__add__")
        return "B-add"

x = L([1])
x += L([2])
print(type(x).__name__, x)

b = B(b"a")
b += B(b"b")
print(type(b).__name__, b)
```

CPython 3.15.2:
```
L [1, 2]
B B(b'ab')
```
Compiled:
```
L.__add__
str L-add
B.__add__
str B-add
```
(`x` is mutated in place and stays an `L` under CPython, since `list.__iadd__` (sq_inplace_concat) answers and `L.__add__` is not consulted.) Same for `*=` was not separately probed. Found by the in-place sweep review/s-classes-sonnet/p23/prog.py: list and bytearray, scenario "subclass overrides only the forward method", for all five operand pairs (S,T), (S,S), (S,S2), (S2,S) — the operand on the right does not matter. tuple, str, bytes (immutable, no in-place concat) and dict agree. Relevant code: `runtime/src/ops.cpp`, `inplace()` and its use of `sequence_slot_of`/`keeps_inplace_concat` (about lines 177-200, 474-500).

Sure: high.

#### F6. `s |= t` on a set subclass whose `__ior__` returns NotImplemented gives the subclass; CPython gives a plain `set`

Program (review/s-classes-sonnet/f9/prog.py, second half):

```python
class U(set):
    def __ior__(self, other):
        return NotImplemented

u = U({1})
u |= {2}
print(type(u).__name__, sorted(u))
```

CPython: `set [1, 2]`  (the `__or__` fallback is `set.__or__`, which builds its result with the base type `set`, `make_new_set_basetype`).
Compiled: `U [1, 2]`.

Same for `&=`, `-=`, `^=` (set-subclass rows "i" and "i+rev" of the p23 sweep: 8 differing rows each). The non-in-place `U(...) | {2}` is right (p22 sweep agrees). Likely cause (from reading, not tested): `runtime/src/ops.cpp` `inplace()` (about line 474) tries `set_inplace(op, a, b)` when `a` is a set after the class's own `__ior__` has declined, so the set's own in-place `|=` runs and mutates and returns the left operand; CPython, after `__ior__` returned NotImplemented, goes to `binary_op1` (`set_or`), which builds a new object of the base type.

Sure: high for the output; the cause is a guess from reading `inplace()`.

### Stops on [P1] features

All of these end the compiled program with `bella: not implemented: ...` (exit 70) or refuse the build, where CPython runs the program; each is on the Classes row (3), the attribute-access row or the Builtins row of the spec, which say [P1]. Programs in review/s-classes-sonnet/ (p4/p5/p6 rows, p7/p8, p9, p12, p16, p19, f5, f7).

1. Operators: a subclass of a built-in (int, float, str, bytes, list, tuple, set, frozenset, dict) whose `__eq__` or `__ne__` returns NotImplemented, compared with another instance of the same class: `class S(int): def __eq__(self, o): return NotImplemented` then `S(3) == S(3)`. CPython: `False` (identity fallback). Compiled: `bella: not implemented: 'S' == 'S' (CPython has it; the runtime does not yet)` (`'S' != 'S'` for `__ne__`). Source: `refuse_unimplemented_operator("cmp", ...)` in `runtime/src/call.cpp:2528` is reached after both sides declined, because the table says `int == int` exists in CPython; it fires for a pair the runtime does implement. (f7, p22)
2. `object.__setattr__(x, name, v)` and `object.__delattr__` on an object that is not a program class's instance or a subclass-of-builtin instance: a function (`object.__setattr__(f, "q", 1)`, CPython sets it), a module (`sys`), a list, an int, a type (CPython: AttributeError/TypeError rows). Stop: `object.__setattr__ on a C++ type's object` (`runtime/src/types.cpp:1629`, `:1646`). (p6)
3. Zero-argument `super` through an alias: `z = super; z().f()` inside a method. Stop: `super() without arguments outside a call the compiler sees (it reads the calling frame)`. (p9)
4. `super()` in a method that deletes its first argument (`del self` then `super().x`): the build fails with `Unsupported: super() in a function that deletes its first argument`. (p7)
5. Assigning `Cls.__bases__ = (other,)` with bases other than the class has (CPython recomputes the MRO): stop `assigning a class's __bases__ other bases than it has (a new MRO for every lookup)`. (p7/p8; spec only names reading `__bases__`)
6. Subclassing the built-in `super` (`class S(super): pass`): stop `subclassing the built-in type 'super'`. (p12)
7. Instantiating a subclass of `types.ModuleType` (`class M(types.ModuleType)` then `M("name")`): stop `a subclass of the module type (step 3b)`. (p12)
8. `inspect.signature(C)` for a class without its own `__init__`/`__new__` (`class C: pass`; CPython `()`): stop `compile() to an ast tree at ast:parse (the parser at runtime: E-01)`; classes with an `__init__` or `__new__` of their own work. (f5)
9. `Cls.__dict__["__dict__"].__get__(5)` (the getset descriptor applied to a built-in object; CPython TypeError): stop `__dict__ of a C++ type's object`. (p16)

### Checked and found to agree

About 30 programs (about 1000 rows) each run under CPython and compiled; except where listed above, stdout and the exceptions' classes were the same:

- Layout rule: every pair among int, str, list, dict, tuple, set, Exception, float, bytes (and the `bool`, function, type, slice, NoneType bases), `__slots__` classes mixed with each built-in in both orders, `__slots__` of `()`, one name, `__dict__`, `__weakref__`, with built-in bases (int/bytes refuse non-empty slots, tuple/str/list/dict/float accept), exception multiple inheritance (OSError+KeyError, UnicodeError+OSError, KeyError+Exception order), `__dictoffset__`, `__weakrefoffset__`, `__basicsize__` relations, slot errors (duplicates, conflicts with class variables, non-identifiers, `__dict__` twice), member descriptors, replacing and deleting slot descriptors on the class, name mangling in `__slots__`, copy/reduce of slotted objects.
- Metaclasses: `__prepare__` (custom mappings, non-mapping results, mappings whose `__getitem__` raises KeyError), `__new__`/`__init__`/`__call__` order and keywords, metaclass conflicts and most-derived choice, function and non-class metaclasses, `__classcell__` rules (lost cell, wrong class), `__instancecheck__`/`__subclasscheck__` (incl. tuples, non-class arguments, raising, truthy), metaclass dunders on classes (`__iter__`, `__len__`, `__getitem__`, `__contains__`, operators, `__bool__`, `__repr__`, `__eq__`+`__hash__`, `__call__`, `__enter__`, `__or__`, `__getattr__`, `__setattr__`, `__dir__`), `types.new_class`, `__mro_entries__`, `__orig_bases__`, `mro()` overrides (valid and invalid results), creation order (`__set_name__` then `__init_subclass__` then metaclass `__init__`), `__init_subclass__` keywords and failures, `__set_name__` failures.
- `type(name, bases, ns)` and its errors, classes made in loops/functions/comprehensions/decorators/recursively, runtime-chosen bases and metaclasses, 300-level and 60-base hierarchies, diamond lattices, 500 methods, 300 slots, 2000 classes, registries, mixin factories.
- Descriptors: data vs non-data precedence, `__get__` with None, descriptors on metaclasses, property (setters, deleters, copies, subclasses, doc, error texts and attribute names), classmethod/staticmethod wrapping and chaining, `functools.cached_property`, `singledispatchmethod`, `partialmethod`, `lru_cache` on methods, non-function callables as class attributes, bound-method identity and equality.
- `super()` in methods, classmethods, staticmethods (error), nested functions and lambdas (RuntimeError), comprehensions, generator expressions, `__new__`/`__init_subclass__`/`__class_getitem__`/metaclass methods, two-argument and unbound forms, property/descriptor/`__getattr__` lookups through super, `__class__` cell rules.
- Class mutation after instances exist: len/bool/add/getitem/iter/call/repr/str/eq/hash/index/context-manager dunders added, replaced and deleted on the class and on bases, instance-level dunders ignored, method caches, class attribute shadowing, `__getattr__`/`__setattr__`/`__delattr__` added and removed.
- `__eq__`/`__hash__`: `__hash__ = None` rule and propagation, call logs of `__hash__`/`__eq__` during set/dict build, lookup, discard and set algebra with colliding hashes, list `in`/`index`/`count`/`remove`, comparison truthiness, `NotImplemented` fallbacks, sorting call logs. `__bool__`/`__len__` rules and errors. Protocol call logs (`list()`, `tuple()`, `sum`, unpacking, `dict(obj)`, `__length_hint__`, `__getitem__` iteration, `reversed`).
- Operators: a 14-operator x 18-shape sweep with reflected operands and subclass priority for user classes (only the three-argument `pow` differs, F3), a 10-built-in-base x every-operator x 5-scenario sweep (only F4 and the stop), comparison priority, in-place sweep (F5, F6 only), numeric conversion dunders, `__index__`, `__format__`, `__repr__`/`__str__` errors.
- Attribute machinery: `__getattr__` (including on dunders, with copy), `__setattr__`/`__delattr__` overrides, `object.__getattribute__` on instances, `__dict__` and `vars()` of classes and instances (order, replacement, sharing, property `__dict__`, `__class__` property with `isinstance`), `dir()` (object, classes, instances, built-in subclasses, metaclass attributes), AttributeError `name`/`obj`, augmented assignment on attributes and properties, name mangling (methods, nested classes, parameters, slots, underscore-only class names), NFKC identifiers, odd attribute names.
- Built-in subclasses behaving as built-ins: float, complex, bytes, bytearray, set, frozenset, OrderedDict, defaultdict, Counter, deque, partial, SimpleNamespace, Decimal, Fraction, date/timedelta/datetime (except F1), property, staticmethod, weakref.ref, exceptions (SyntaxError, ImportError, UnicodeDecodeError, StopIteration, AttributeError, OSError mapping, ExceptionGroup `derive`, `__new__`/`__init__` argument rules), and whether each of 73 built-in types may be subclassed (only `super` stops).
- Library classes built on the class machinery: enum (Enum, IntEnum, StrEnum-like mixins, Flag, `auto`, `_generate_next_value_`, `_missing_`, functional API), abc (abstract kinds, `register`, `__subclasshook__`, ABCMeta subclass with `__call__`), typing (Generic, PEP 695 classes and type parameters, Protocol, NamedTuple, TypedDict), dataclasses (frozen, slots, order, inheritance, post-init), namedtuple subclasses, copy/deepcopy and `__reduce_ex__` protocols 0, 1, 2 and 4 for 12 kinds of object, `object.__getstate__`.
- Class statement details: `__firstlineno__`, `__static_attributes__`, annotations (lazy, inheritance, undefined names), `__doc__`, `__module__`/`__qualname__` rules (except F2), class-body scoping (comprehensions, lambdas, `del`, `nonlocal`, `global`, `locals()`), class decorators, `inspect.signature` of classes with `__init__`/`__new__`/metaclass `__call__`, `classify_class_attrs`, `getmembers`.
- Recursion: 20 kinds of dunder/method recursion end in RecursionError in both.
- Expected stops seen: a class overriding `__getattribute__` ([P2+]), `import pickle` ([P2+]), `exec` in a dataclass built inside a function (E-01, text not staged), `inspect.signature` of a built-in ([P2+]).

Builds used: about 30 (many small).


## Area `numbers-text`

Runner: `.venv/bin/python r51_both.py review/s-numbers-text-NAME`. Programs are under `review/s-numbers-text-*/`.

### Findings

#### F1. `bytearray += itself` succeeds in the compiled program; CPython raises BufferError

Program (`review/s-numbers-text-baself/prog.py`, reduced):

```python
a = bytearray(b"ab")
try:
    a += a
    print("ok", a)
except BaseException as e:
    print(type(e).__name__)
```

CPython: `BufferError`. Compiled: `ok bytearray(b'abab')`.

Cause: `bytearray_iconcat` (Objects/bytearrayobject.c:401) takes a buffer of `other` (which is `self`, so it now has an export) and then resizes `self`, and the resize refuses because the object has exports. In this checkout `bytes_iadd` (runtime/src/bytes.cpp:1871) copies `b`'s data into a `std::string` before `can_resize`, so the self-export is never seen. By contrast `a.__iadd__(memoryview(a))` does raise BufferError in both, and `a[:] = a`, `a.extend(a)`, `a *= 2` agree (CPython copies for those). Only the `a += a` (same object) case differs. Sure: reproduced, deterministic.

#### F2. Large allocations in str/bytes/int operations abort the process (uncaught `std::bad_alloc` / `std::length_error`) where CPython raises MemoryError

The spec (section 8, Resources) says "Allocation failure raises `MemoryError` where the runtime can detect it". These failures are detectable C++ exceptions, but nothing converts them on these paths: the compiled program dies with `terminate called after throwing an instance of 'std::length_error'` (or `'std::bad_alloc'`), status -6 (SIGABRT), and the program cannot catch it with `except MemoryError`.

Program (`review/s-numbers-text-mem/prog.py` has 41 rows chosen by argv; reduced here to the failing ones):

```python
import sys
def r(f):
    try:
        print(repr(f()))
    except BaseException as e:
        print("EXC", type(e).__name__)
H = 2**62
rows = {
 "zfill":        lambda: "a".zfill(H),
 "bytes_zfill":  lambda: b"a".zfill(H),
 "ba_zfill":     lambda: bytearray(b"a").zfill(H),
 "bytes_center": lambda: b"a".center(H),
 "pct_star":     lambda: "%*d" % (H, 1),
 "fmt_width":    lambda: format(1, str(H) + "d"),
 "fmt_str_width": lambda: format("a", ">" + str(H)),
 "bytes":        lambda: bytes(H),
 "bytearray":    lambda: bytearray(H),
 "bytes_2_40":   lambda: bytes(2**40),
 "bytearray_2_40": lambda: bytearray(2**40),
 "zfill_2_40":   lambda: "a".zfill(2**40),
 "shift":        lambda: 1 << 2**40,
}
r(rows[sys.argv[1]])
```

CPython: `EXC MemoryError` for every row. Compiled: status -6 with `std::length_error` (zfill with 2**62, `%*d`, `format(1, ...d)`, `format("a", ">...")`) or `std::bad_alloc` (bytes/bytearray zfill/center, `bytes(...)`, `bytearray(...)`, `zfill(2**40)`, `1 << 2**40`), 13 rows in the run; stdout empty.

Rows of the same family that stop by name (exit 70, "a str of more than 2**32 characters", "a list of more than 2**28 items", "a bytes object of over 4 GB") are intended stops and not counted; `"%.*f" % (H, 1.0)`, `format(1.5, ".<H>f")`, `2**100000000` and `10**(10**10)` agree with CPython.

A related resource difference: a *successful* 2 GiB result needs about 6x the memory. `len("a".center(2**31))` peaks at 12.6 GB RSS and 29 s (CPython: 2 GB), so with the runner's 16 GiB address-space limit `"a".center(2**31)`, `"%2147483648d" % 1` and `format(1, "2147483648d")` end with `std::bad_alloc` where CPython prints `2147483648`. Measured with `/usr/bin/time`: `center` to 10^8 characters peaks at 613 MB.

Source: there is no `catch (const std::bad_alloc&)` on the str/bytes/format paths (grep: runtime/src/posix.cpp only). How sure: reproduced, deterministic. The trigger is an extreme size, so exotic by the review's rule; the class is about 13 operations.

#### F3. Three-argument `pow(a, b, m)` never tries `b.__rpow__` (CPython 3.14+ does); subclass priority for `__rpow__` also missing

CPython 3.14 changed `pow()`: "Three-argument `pow()` now tries calling `__rpow__()` if necessary" (Objects/typeobject.c `slot_nb_power`, lines 10850-10900 in the 3.15.2 tree: the reflected `__rpow__` is called with three arguments, and a right operand that is a subclass of the left's type and overrides `__rpow__` goes first). The compiled `pow` stops after the first operand's `__pow__`.

Program (`review/s-numbers-text-rpow/prog.py`, reduced):

```python
class N:
    def __rpow__(self, o, m=None): return ("rpow", o, m)
class IntSub(int):
    def __rpow__(self, o, m=None): return ("IS.rpow", o, m)
def r(name, f):
    try:
        print(name, repr(f()))
    except BaseException as e:
        print(name, "EXC", type(e).__name__)
r("int", lambda: pow(2, N(), 5))
r("str", lambda: pow("a", N(), 5))
r("sub", lambda: pow(2, IntSub(3), 5))
r("sub3", lambda: pow(5, IntSub(3), 7))
```

CPython:
```
int ('rpow', 2, 5)
str ('rpow', 'a', 5)
sub ('IS.rpow', 2, 5)
sub3 ('IS.rpow', 5, 7)
```
Compiled:
```
int EXC TypeError
str EXC TypeError
sub 3
sub3 6
```
(The two-argument `pow(2, N())` and `2 ** N()` give `('rpow', 2, None)` on both sides; `N().__rpow__(2, 5)` called directly agrees.) The same row shows `pow(NB(), 3, 5)` etc. agreeing when the left operand has `__pow__`.

Where: runtime/src/bigint.cpp `b_pow` (line ~515): the comment says "a three-argument power is the first operand's alone (slot_nb_power never reflects)", which is true of 3.13 and older but not of the pinned 3.15.2. Found by an operator-protocol sweep (`review/s-numbers-text-proto`, row `rops6`). Reproduced twice; sure.

#### F4. `decimal` (compiled from `_pydecimal`) differs from CPython's `_decimal` in ways D-20 does not list

D-20 (spec section 11) accepts a list of differences between `_pydecimal` and the C module and says "another difference between `_pydatetime` or `_pydecimal` and the C accelerators is a defect until it is listed". The list names: frames, recursion entries, a signal's `args`, an unchecked `rounding` argument, introspection. The following are not listed. Program: `review/s-numbers-text-dec3/prog.py` (every row is one line, run both ways). CPython (with `_decimal`) vs compiled:

| row | CPython | compiled |
| --- | --- | --- |
| `c = decimal.getcontext(); [c.traps[decimal.DivisionByZero], c.flags[decimal.Inexact]]` | `[True, False]` | `[1, 0]` |
| `repr(decimal.getcontext())` | `... traps=[InvalidOperation, DivisionByZero, Overflow])` | `... traps=[DivisionByZero, Overflow, InvalidOperation])` |
| `[k.__name__ for k in c.traps][:4]` | `['InvalidOperation', 'FloatOperation', 'DivisionByZero', 'Overflow']` | `['Clamped', 'DivisionByZero', 'Inexact', 'Overflow']` |
| `type(c.flags).__name__` | `SignalDict` | `dict` |
| `decimal.Context(prec=10**30).prec` | `OverflowError` | `1000000000000000000000000000000` |
| `setattr(decimal.Context(), "prec", 10**30)` | `OverflowError` | accepted |
| `x.traps[decimal.Inexact] = 5; x.traps[decimal.Inexact]` | `True` | `5` |
| `x.traps["x"] = 1` | `KeyError` | accepted |
| `Decimal("1e99999999999999999999")` | `InvalidOperation` | `Decimal('1E+99999999999999999999')` |
| `Decimal((0, (1,), 2**70))` | `OverflowError` | `Decimal('1E+1180591620717411303424')` |
| `Decimal((0, [True], 0))` | `Decimal('1')` | `Decimal('True')` |
| `Decimal("1", 5)` | `TypeError` | `Decimal('1')` |
| `hasattr(decimal.Context(), "__dict__")` | `False` | `True` |
| `isinstance(hash(decimal.Context()), int)` | `True` | `TypeError` |
| `Decimal("1234.5").__format__(".2f", {"decimal_point": ","})` | `'1234,50'` | `AttributeError` |
| `type(decimal.localcontext()).__name__` | `ContextManager` | `_ContextManager` |
| `ctx.create_decimal(1.5); ctx.flags[decimal.FloatOperation]` | `True` | `1` |

Also `Decimal.__format__` is documented to take a second `_localeconv` dict argument that `_pydecimal` handles differently. The same sweep (`review/s-numbers-text-dec2`: 190 rows over `Decimal`, `Context`, their methods, rounding modes, formats, `localcontext`, signals) showed no other difference: arithmetic, quantize, sqrt/exp/ln, `round`, hashing, `format` with every spec, `from_float`, comparisons with float and Fraction, the signals raised, and `fractions`/`statistics`/`random` all agree.

Where: the manifest compiles `_pydecimal.py` (spec section 7). `flags` and `traps` in `_pydecimal` are plain dicts of int; `_decimal.c` has `SignalDict` (bool values, key order InvalidOperation, FloatOperation, DivisionByZero, Overflow, ...). The first three rows change what a program prints when it prints a context, so they are the likely ones to matter. How sure: reproduced; these follow directly from the C-vs-Python module difference, and the "defect until listed" rule applies. I did not look for whether an exact fix is cheap (a `SignalDict` class in the Python text would be the obvious one).

### Checked and found to agree (about 27 builds, roughly 4000 hand-written rows plus about 100000 generated cases)

All programs are under `review/s-numbers-text-*/`; each row printed identically under CPython 3.15.2 and compiled unless it is a finding above.

- int (`-int`): bit_length/bit_count, shifts (negative and huge counts), `&|^~` on negative bigs, divmod/`//`/`%` with every sign, 3-argument pow with negative base/exponent/modulus and `pow(a, -1, m)`, `**` negative, int true division of huge values (correct rounding, OverflowError), float conversion and its overflow, `int()` of strings in every base 0, 2..36 with underscores, signs, whitespace (ASCII and Unicode), non-ASCII digits, all the error cases, the `__index__`/`__int__` protocol and return-type errors, hash (including `-1`, `2**61-1`), to_bytes/from_bytes (signed, lengths, errors), round with negative digits (half-even), `str()`/`repr`/format of big ints at the 4300-digit limit and after `sys.set_int_max_str_digits` (0, 640, 5000, errors), hex/oct/bin, int/float mixed comparisons around 2**53 and at infinity, bool arithmetic and result types.
- Big-int speed: `str(2**1000000)`, `factorial(20000)`, `int("7"*200000)`, 2-million-bit multiplication/divmod/gcd/isqrt, `pow(3, 10**6, m)`: no timing problem (`review/s-numbers-text-perf`).
- float: repr/str of 31 value classes, `hex`/`fromhex` including rounding and 20 error forms, `float()` of strings (Unicode digits, underscores, inf/nan spellings, 20 error forms), round (ndigits both signs, ties, -0.0, inf/nan, errors), `is_integer`, `as_integer_ratio`, inf/nan/-0.0 arithmetic, `**`/`%`/`//`/divmod special cases and their errors, comparisons, hash, math module (fsum, fmod, remainder, nextafter, ulp, frexp, ldexp, gamma, lgamma, log of bigs, hypot, isclose, pow domain errors, sumprod, fma), float subclasses, `-0.0` through every function.
- Random differential sweeps with a fixed generator (each category's CRC identical): 1500 int divmod, 1500 3-arg pow, 800 `pow(a,-k,m)`, 1500 bit ops, 1200 str/hex/oct/bin/format forms, 1500 base-N parses, 1200 to/from_bytes, 1500 int-float mixed operations, 3500 true divisions, 1500 rounds, 3000 float repr/hex/ratio/hash, 4000 float `format` specs and 4000 `%` specs (every flag/width/precision/type), 3000 float round trips, 3000 decimal-string parses with random exponents, 2000 complex operations (only `hash(complex with nan part)` differs, which is address-based in CPython), 800 cmath/complex pow.
- format mini-language: int (14 values x 138 specs: fill/align/sign/`z`/`#`/`0`/width/`,`/`_`/precision/every type char and the error cases), float (32 values x 130 specs), complex (15 values x 50 specs), str (4 values x 68 specs), bool/None/object/tuple/bytes specs and their TypeErrors, `c` presentation, `n`.
- `%`-formatting: every conversion with flags, `*` widths, mappings (including `%(a)s` mixed with `%s` errors), subclasses, `__index__`/`__int__`/`__float__` objects, bytes `%`, ~70 error forms, float/int specials.
- str.format / f-strings: fields, attributes, indexes, nested specs, `!r !s !a`, the `=` specifier with every combination, evaluation order, nested f-strings and quotes, 60 error forms of `format`, `format_map`, `string.Formatter`, `string.Template`.
- str methods: split/rsplit/partition/strip families/find/index/count/startswith with every bound form, replace, translate/maketrans (dict, str, list, errors), expandtabs, zfill, justify, splitlines with all boundaries, case methods on special-casing characters (final sigma, ǅ, ß, ﬁ, İ, ᾳ, Cherokee, Deseret), title/capitalize/swapcase, the 12 `is*` predicates over 75 characters in three contexts, `isidentifier`, encode/decode with every error handler for utf-8/16/32, latin-1, ascii and utf-8-sig, error attributes (`start`, `end`, `reason`), custom error handlers (positions, bytes replacements, bad returns), incremental codecs, `codecs` readers/writers, str constructor forms. Plus about 30000 randomly generated method calls over a 60-element hostile alphabet (`review/s-numbers-text-srand`): all CRCs identical.
- bytes/bytearray: split/strip/find/replace/translate/justify/splitlines/join/fromhex/hex, constructors and their errors, subclass result types (`BB(b"x").upper()` etc.), mutation (append/extend/insert/pop/remove/reverse, slice and extended-slice assignment/deletion, `*=`, `+=` with other bytearrays), `BufferError` while a memoryview or `BytesIO.getbuffer()` holds the buffer (18 operations), self-referential operations (`a.extend(a)`, `a[:] = a`, `a * 2`, `a.join([a, a])` ...), `memoryview` basics (slices, strides, casts to byte formats, equality, hash, release, readonly), `struct` pack/unpack of every integer/float/half format with all range errors, `binascii` base64/hex/crc32, `base64` encodings, `textwrap`.
- operator protocol over int/float/complex/bool and user classes: reflected operators, subclass priority for every binary operator, `NotImplemented` chains, comparison reflection, `__round__/__trunc__/__floor__/__ceil__/__index__/__int__/__float__/__complex__` and their return-type errors, `__hash__` returning big ints, `__bool__`/`__len__` return checks, `max`/`min`/`sum`/`sorted` over mixed numeric types, `range` with huge values, `divmod`/`pow` argument errors (except F3).
- `decimal`, `fractions`, `statistics`, `numbers`, `random` (bit-exact seeds and distributions): agree except F4.
- `sys.float_info/int_info/hash_info/maxsize` as above.

### Stops on [P1] features

The spec's section 7 row "Text" lists `binascii` and `base64` as [P1] with no carve-out (only `codecs` is narrowed to the listed encodings). These stop with `bella: not implemented: ...` and exit status 70:

- `binascii.a2b_uu`, `binascii.b2a_uu`, `binascii.a2b_qp`, `binascii.b2a_qp`, `binascii.crc_hqx`: stop text `bella: not implemented: binascii.<name>`.
- `base64.a85encode`/`a85decode`, `b85encode`/`b85decode`, `z85encode` (and `binascii.b2a_ascii85`, `b2a_base85`): `bella: not implemented: binascii.b2a_ascii85` / `binascii.b2a_base85`. The runtime's own prelude header says these "stop by name until a target needs them" (runtime/prelude/binascii.py:3).
- `bytearray(b"a").__alloc__()`: `bella: not implemented: bytearray.__alloc__ (CPython has it; the runtime does not yet)`. Spec row for `bytes`/`bytearray`: "All methods". (Also `bytes.__alloc__` is not a method in CPython; only `bytearray` has it.)
- `import quopri`: `bella: not implemented: importing 'quopri' (the standard library: step 3b)`; `quopri` is not in the spec's section 7 list as far as I read it, so probably not a [P1] stop.

Not counted: `memoryview.cast("I")`, `pickle`, codecs outside the phase-1 set (`cp1252`, `utf-7`, `unicode_escape`, `idna`, ...: `LookupError`, as the spec says), and the `a str of more than 2**32 characters` family (intended stops by name).

Two things I saw and left out as non-findings: `hash(float('nan'))`, `hash(Decimal('NaN'))` and `hash(complex)` with a NaN part are address-based in CPython (D-01), so they differ by run; the `DeprecationWarning` text and its line differ only in the printed path.


## Area `containers`

Worktree a5b1f65. Programs under review/s-containers-*/.

### Findings

#### F1. A literal `namedtuple(...)` call with an invalid type name fails the build (CPython raises a catchable ValueError at run time)

Program (review/s-containers-nt1/prog.py):

```python
from collections import namedtuple
try:
    namedtuple("1Q", "a b")
except ValueError as e:
    print("caught", type(e).__name__)
```

CPython 3.15.2: prints `caught ValueError`, status 0.

Bella: the build fails, there is no compiled program:

```
Traceback (most recent call last):
  File ".../pipeline/staging/dryrun.py", line 487, in main
    collections.namedtuple(call.typename, call.fields, rename=call.rename)
  ...
ValueError: Type names and field names must be valid identifiers: '1Q'
BUILD FAILED (DryRunFailed): bella: the dry run failed (--entry .../prog.py)
```

Cause: pipeline/staging/dryrun.py (around line 484) probes every literal namedtuple call at build time. The guard
`intrinsics.namedtuple_fields(call.fields, call.rename) is not None` (pipeline/staging/intrinsics.py:24) checks only the field names, not
`typename`. CPython's `namedtuple` also raises ValueError for a typename that is not an identifier or is a keyword (`namedtuple("class", "a")`; a non-str typename is str()'d first). The same raise before any code is generated (the same call with the name built at run time raises the same catchable ValueError in the compiled program: row `nt_bad_type` of review/s-containers-g), so the probe has nothing to stage, yet the exception escapes
the dry run as a tool failure instead of being left for run time. The spec (section 3 staging exemption, C-8-24) says the same call runs at run
time; a program whose namedtuple call is guarded by try/except (a test of the error path) cannot be compiled. Sure: reproduced, deterministic.

#### F2. Allocation failure inside a container constructor aborts the process (std::bad_alloc) instead of raising MemoryError

Program (review/s-containers-mem/prog.py with argument `list_range_huge`; the same for `tuple_range_huge`, `set_range_huge`,
`dict_fromkeys_range_huge`, `list_of_range_slice`):

```python
try:
    print("ok", len(list(range(10**11))))
except MemoryError:
    print("MemoryError")
```

CPython 3.15.2: prints `MemoryError`, status 0 (same for `tuple(range(10**11))`, `set(range(10**11))`, `dict.fromkeys(range(10**11))`).

Compiled: status -6 (SIGABRT), no standard output, standard error:

```
terminate called after throwing an instance of 'std::bad_alloc'
  what():  std::bad_alloc
```

Spec section 8 (Resources): "Allocation failure raises `MemoryError` where the runtime can detect it". `std::bad_alloc` is detected by the C++ runtime
but never turned into MemoryError for these constructors: `grep -rn bad_alloc runtime/` finds catches only in runtime/src/posix.cpp, so an
exception thrown from a `std::vector` growth or reserve in the list/tuple/set/dict builders reaches the top and calls std::terminate. A program
that catches MemoryError (a common way to test a size limit) loses its handler and the process dies with a core-less abort rather than status 0.
Sure: reproduced under the runner (rows run twice, same result).

#### F3. `dict.popitem()` mixed with inserts makes a later insert loop forever (the index table fills with dummies)

Program (review/s-containers-hang/prog.py, argument `dict`; also hangs for `counter` (Counter.popitem) and `dict_big`):

```python
d = {}
for i in range(20):
    d[i] = i
    d.popitem()
print("done", len(d))
```

CPython 3.15.2: `done 0`, status 0 (instant).
Compiled: no output, never ends (killed by the runner after 120 s; also 5 minutes of CPU when run directly). A stack, queue or LIFO cache
kept in a dict (`d[k] = v` followed by `d.popitem()`), or Counter, hits it. It also fell out of a randomised insert/pop/popitem/update
stress (review/s-containers-k, seed 6, kinds 0 then 1: the process spins at a plain `d[-19366] = 18` on a 5-entry dict). `dict_big`
(100 entries, then 400 times insert plus popitem) hangs too. `del d[k]`, `d.pop(k)` and `OrderedDict.popitem()` do not hang;
nor does the same loop with str keys at n=20 (the slots happen to differ).

Cause: runtime/include/bella/object.hpp, `dict_take_last` (about line 767) leaves a DKIX_DUMMY in `indices` and then does
`d->entries.resize(ix)`. `insert_new` decides to resize the table with `d->entries.size() >= usable(d)`, so popitem gives back room that
the index table no longer has. CPython keeps a separate `dk_usable` that popitem does not restore (Objects/dictobject.c:5040
"We can't dk_usable++ since there is DKIX_DUMMY in indices"; the header comment at line 97 says the same). After a few insert/popitem
rounds every slot of the 8-slot index is a dummy, no slot is DKIX_EMPTY, and `detail::probe` (the `for (;;)` loop) never ends. The refmodel
mirrors the same accounting (`entries.size() >= usable`), so the model needs the fix first (rules of CLAUDE.md). Sure: reproduced
three ways, deterministic, the loop is in the probe.

#### F4. `deque[x]` calls `x.__index__()` twice (CPython: once)

Program (review/s-containers-dq/prog.py; one row of a 47-row table, every other index-taking operation agrees: list/tuple/str/bytes/range
getitem, setitem, delitem, insert, pop, slices, deque setitem/delitem/insert/rotate/index/maxlen/`*`):

```python
from collections import deque
log = []
class Ix:
    def __index__(self):
        log.append("idx")
        return 1
d = deque([1, 2, 3, 4])
print(d[Ix()], len(log))
```

CPython 3.15.2: `2 1`. Compiled: `2 2`.

Cause: `deque` is a prelude class (runtime/prelude/_collections.py:594): `__getitem__` does `index = _ssize(args[1])`, i.e. it converts the key itself,
but the subscript operation has evidently converted it before (the way CPython's `PyObject_GetItem` converts once, then calls `sq_item` with an int),
and hands the converted value and not the original... the second conversion is observable only with a key whose `__index__` has a side effect or
is not idempotent (a counter, an object that raises the second time). `deque.__setitem__` / `__delitem__` right below do not double.
Minor; sure of the difference (reproduced twice), less sure of which of the two layers should drop its conversion.

Addendum to F3 (review/s-containers-n/prog.py, rows `dict_popitem_strkeys`, `obj_dict_popitem`, `dict_int_popitem_big`, all timed out compiled and
finished at once under CPython): the same loop with str keys at 3000 iterations
(`d["key%d" % i] = i; d.popitem()`), an instance dictionary
(`for i in range(30): o.__dict__[i] = i; o.__dict__.popitem()`), and `d[i * 7919 % 100003] = i` with `popitem()` on two of every three
rounds. So it is not limited to small int keys. Rows that did not hang: `dict_popitem_stack` (two inserts then one popitem a round),
set add/pop, set add/discard, dict delete/re-add, `OrderedDict` popitem, `dict.pop`.

### Checked and found to agree (SAME under the runner)

About 1,800 observation rows over 14 programs (review/s-containers-*/), each row wrapped in try/except:

* list: slicing with steps and negative, huge or out-of-range bounds (up to 2**70), slice assignment with extended slices of the wrong length,
  to itself, deletion of slices, insert/pop/index/count/remove bounds, `*`, `+=` on self, comparisons (mixed, nested, NaN, recursive),
  hash, repr of recursive structures, index objects (`__index__` once per use, bool/float/raising returns, huge values); sort: stability,
  `reverse`, `key` called once per element, the exact sequence of `__lt__` calls (7 traces, with and without `reverse`), errors in `key` and
  `__lt__`, a list mutated, emptied or re-sorted from inside `key`/`__lt__`, NaN, mixed types, `cmp_to_key`, `min`/`max` ties.
* tuple/dict/set/frozenset/frozendict: hashes (tuples, nested, frozensets, frozendict, subclasses with their own `__hash__`/`__eq__`),
  order after deletes and re-insertions, popitem LIFO, setdefault/pop/fromkeys (also on subclasses), `|` and `|=` with subclasses and
  reflected operands, dict views and their set operations, `reversed`, mutation during iteration (every RuntimeError case incl. add/remove of
  the same size), set/dict iteration order against CPython on 40 randomised sequences of add/discard/pop/update/set operations over seven
  key families (small and huge ints, str, tuples, floats, mixed, frozensets), `__eq__` that raises or mutates the container for list
  index/count/remove/contains, dict/set lookup, comparison; hash collisions with logged `__eq__` calls, NaN identity rules, KeyError args.
* frozendict (PEP 814): construction, equality, hash, views, `|`, `|=` rebinding, subclassing, `**` and `match`, copy, repr, recursion.
* repr/str of nested and recursive containers, subclasses with and without their own `__repr__`, `__repr__` that raises, returns a
  non-str or mutates the container; overridden `__getitem__`/`__iter__`/`__len__`/`keys` on list and dict subclasses against every builtin
  that consumes them (call logs agree).
* collections: deque (maxlen, rotate, index bounds, insert, mutation during iteration and from `__eq__`, copy/pickle hooks, subclass repr),
  OrderedDict (move_to_end, popitem, equality, views, mutation), defaultdict, Counter (arithmetic, ties, `total`, `elements`, `most_common`
  heap path, comparison), ChainMap, namedtuple (all methods and error cases with dynamic names), typing.NamedTuple, UserDict, UserList, UserString.
* heapq/bisect with `__lt__` logs and mutation, GenericAlias forms, slice objects, ABC registrations and mixins, copy/deepcopy of
  recursive and shared structures, length hints, iterator `__reduce__`/`__setstate__`, object lifetimes (the order `__del__` runs when a
  list, tuple, dict, set, deque, OrderedDict, frozendict or a failed constructor releases its items: 60 rows all equal).

Differences that are not findings: RecursionError message text (`rec_eq`), addresses in `repr`.

### Stops on [P1] features

* `[0] * n`, `(0,) * n`, `lst *= n` with a result of more than 2**28 items, and `deque * n` likewise, stop with
  `bella: not implemented: a list of more than 2**28 items` (also `a tuple of ...`, `a deque of ...`), status 70, where CPython 3.15.2 either
  succeeds (n = 3 * 10**8 gave a list of 300,000,000 items in 2.4 GB; `list_mul_3e8`, `tuple_mul_3e8`, `list_imul_3e8` in
  review/s-containers-mem) or raises a catchable MemoryError (`[0] * 10**11`). Source: runtime/src/ops.cpp `repeat`, lines 236 and 243. The
  spec row for list/tuple has no such limit and section 8 says allocation failure raises MemoryError.
  Likewise `"x" * (2**32 + 1)` stops with `a str of more than 2**32 bytes` (CPython: works, 4 GB).
* A `namedtuple` whose field list is computed at run time from input the dry run did not see (`namedtuple("R", sys.argv[2:])` run with other
  columns than the build's) stops with `bella: not implemented: E-01: eval at collections:namedtuple of a text the dry run did not stage (spec
  section 8)`, status 70. Spec section 3 (staging exemption) promises literal calls only; recorded here because the use (a row type from a
  header line) is common. Same arguments as the build saw work (`dyn_fields` row of review/s-containers-nt2).


## Area `control-exceptions`

Folder of programs: `review/s-control-exceptions-*/` (a1..a11 targeted rows, fz*/fy*/fx* generated differential fuzz programs, red1 the reduction of the finding below, p1 a stop probe). All built and run with `r51_both.py`.

### Findings

#### 1. A function's local slots (`co_varnames`) and so the order in which a frame releases its locals follow the symbol-table order, not CPython's emission order when a `finally` body is inlined at an earlier `return`, `break` or `continue`

A local first bound inside a `finally` block takes its slot where CPython's code generator first emits the finally body, which is at the first `return`/`break`/`continue` that leaves the `try` (the body is inlined there), before the statements of the `try` body that come after that jump. The compiler's resolver (`pipeline/l2/resolve.py`, `case L.Try`, comment "codegen's order ... the body, the else block, the handlers, the finally block") puts the finally block's names after every name of the body. The frame then releases its locals in reverse slot order, so `__del__` order at function exit differs, and `f.__code__.co_varnames` (an observable of `__code__`, spec E-02 as narrowed in v0.14) differs.

Program (`review/s-control-exceptions-red1/prog.py`, reduced to f1):

```python
LOG = []
class Noisy:
    def __init__(self, t): self.tag = t
    def __del__(self): LOG.append(self.tag)

def f1(x):
    try:
        if x == 0:
            return 1
        b = Noisy("b")
    finally:
        a = Noisy("a")
    return 2

f1(1)
print(LOG, f1.__code__.co_varnames)
```

CPython 3.15.2: `['b', 'a'] ('x', 'a', 'b')`
Compiled:       `['a', 'b'] ('x', 'b', 'a')`

Other rows of the same program (all from one run of the runner, the only DIFF rows; f4 and f5 agree):

```
CPython                                   compiled
f1 1 ['b', 'a'] ('x','a','b')             f1 1 ['a', 'b'] ('x','b','a')
f2 1 ['b','a','b','a'] ('x','i','a','b')  f2 1 ['b','a','a','b'] ('x','i','b','a')   # break in try, finally defines a
f3 1 ['b','a','b','a'] ('x','i','a','b')  f3 1 ['b','a','a','b'] ('x','i','b','a')   # continue in try
f6 0 ['a'] ('x','a','b','c')              f6 0 ['a'] ('x','b','c','a')               # with an except clause too
f6 1 ['b', 'a'] ('x','a','b','c')         f6 1 ['a', 'b'] ('x','b','c','a')
```

It also showed up unprompted in a generated differential program (`review/s-control-exceptions-fx22`, function f11, `with` inside the `else` branch of an `if` whose other branch `return`s inside the same `try ... finally`): deaths `('del', 212), ('del', 214), ('del', 204)` under CPython against `214, 212, 204` compiled; there `co_varnames` is `('x','o204','_t206','_t207','o214','_t215','o217','o224','o212')` under CPython (o214, bound in the finally, precedes o212, bound later in the try body).

Cause in this checkout: `pipeline/l2/resolve.py` around line 210 (`case L.Try`) visits `body`, `orelse`, handlers, `finalbody` once, in that order. CPython's `compiler_try_finally` / `compiler_unwind_fblock` emit the finally body again at each early exit (`return`, `break`, `continue`), and slots are assigned in order of first emission, so a name first bound in `finalbody` is numbered at the first early exit out of the try body. `DECISIONS.md` (2026-11-02) records that a frame releases locals in reverse slot order, so the slot order matters.

Trigger: needs an early exit inside a `try`/`finally` and a local first bound in the `finally` with a finaliser (or `co_varnames` read). Exotic, but deterministic, and it needs only a `return` in a `try` with a `finally`. How sure: certain (reproduced in two programs, deterministic on both sides).

A sweep of `co_varnames` over 16 functions (`review/s-control-exceptions-vn/prog.py`, one program printing `f.__code__.co_varnames`) shows the same class in ten of them and nothing else different (v4, v5, v8, v9, v11, v13 and v16's generator agree; the `with` statement and `match` captures, comprehension, lambda, import and walrus names all agree). The rows that differ are exactly those with an early exit (`return`, `break`, `continue`) from a `try` body or handler that has a `finally` binding a new name:

```
v1  continue in try          CPython ('x','i','q','p')                  compiled ('x','i','p','q')
v3  nested try/finally       CPython ('x','q','s','p','r')              compiled ('x','p','q','r','s')
v6  return in except handler CPython ('x','o','e','f','h')              compiled ('x','o','e','h','f')
v7  return in try, except*   CPython ('x','f','p','e','h')              compiled ('x','p','e','h','f')
v10 return in for in try     CPython ('x','i','b','j','c','a')          compiled ('x','i','a','b','j','c')
v12 return in try in with    CPython ('x','b','a','c')                  compiled ('x','a','b','c')
v14 break in try in for      CPython ('x','i','a','b','d','c')          compiled ('x','i','a','b','c','d')
v15 return in except handler CPython ('x','a','c','d','b')              compiled ('x','a','c','b','d')
v16 return in try            CPython ('x','gen','b','a')                compiled ('x','gen','a','b')
```
(v2 is the same with `break`.) Every difference has the finally body's names (and in v10 the names of the loop inside the finally) numbered at the first early exit, which is what the finding says.

### Checked and found to agree

All of the following were run both ways and were SAME (stdout, exit status; stderr compared up to traceback lines and addresses):

* try/except/else/finally with return, break, continue in loops and nested handlers; finally order; return value kept when finally mutates it.
* Exception chaining: `__context__`, `__cause__`, `__suppress_context__` in nested handlers, `raise ... from None`, `from` a class, raise in finally and in except, bare raise, context cycle avoidance (`raise a` inside handler of `b` inside handler of `a`), `sys.exception()` / `sys.exc_info()` in handlers, in finally during propagation, inside called functions, in generators resumed from a handler.
* Exception API: args, repr/str of user-argument exceptions, `with_traceback`, setting `__cause__`/`__context__`/`__suppress_context__` with validation, copy/deepcopy/`__reduce__`, OSError/ImportError/AttributeError/NameError/SyntaxError/UnicodeError/StopIteration/SystemExit/KeyError payloads, exception subclass layouts (`__slots__`, `__new__`, kw-only init), MRO of the built-in hierarchy.
* Exception groups and `except*`: splitting by type, nesting, re-raise, new exceptions inside `except*` (merging into groups, context set on each), `raise e`, `raise ... from e`, `derive` in subclasses, `split`/`subgroup` with predicates and tuples (metadata, notes, leaf identity), group subclasses with multiple inheritance, `BaseExceptionGroup` selecting `ExceptionGroup`, errors for bad arguments.
* `add_note` and `__notes__` (also on groups, preserved by split and re-raise).
* `with`: suppression, exceptions in `__enter__`/`__exit__`, missing methods, multiple items and parenthesised form, targets with unpacking, exit order, return value preserved / replaced, `__exit__` raising during return/break, `__exit__` looked up on the type.
* contextlib: `contextmanager` (exceptions thrown in, StopIteration subclasses, RuntimeError conversions, reuse, as decorator), `ExitStack` (callback order, push, pop_all, close, exceptions in callbacks and context fixing, suppression in the middle), `suppress` (also with groups), `closing`, `nullcontext`, `redirect_stdout`/`redirect_stderr` (nested, to None, to a custom writer, with generators), `chdir`, `ContextDecorator`, `AbstractContextManager`.
* Generators: send/throw/close, StopIteration.value through `yield from` several levels, delegation of send/throw/close to non-generator iterators with those methods, GeneratorExit handling (ignored, returning, raising, yield in finally), the 3-argument `throw` and its DeprecationWarning, StopIteration inside a generator becoming RuntimeError (and not inside a list comprehension), generator expressions evaluating their first iterable early, the state functions in `inspect`, finalisation of unstarted, suspended and delegating generators on the last reference, "generator already executing", `iter(callable, sentinel)` and `__getitem__` iteration.
* match: class patterns with `__match_args__` (inherited, dataclass, namedtuple, `match_args=False`, slots, kw_only), keyword patterns, builtin class patterns with one positional, mapping patterns with `**rest` (including the length check, `get` with a sentinel, defaultdict not filled, Mapping subclasses and registered ones), sequence patterns (str/bytes/bytearray excluded, deque, range, memoryview, registered Sequence, UserList), guards (bindings kept after a failed guard), or-patterns with captures, value patterns with dotted names (enums, `sys.maxsize`), complex/negative literals, errors for bad `__match_args__`, exceptions from properties/`__getitem__`/`__len__`/`__eq__` during matching.
* assert with and without message, side effects of the message.
* warnings: filters (`simplefilter`, `filterwarnings` with message/module/lineno regexps, append), `catch_warnings` (record, action/category), once/default/module registries, `__warningregistry__` and its version reset, `stacklevel`, `skip_file_prefixes`, `warn_explicit`, warning from an imported module with `module=` filters and the default `__main__` DeprecationWarning filter, `showwarning`/`formatwarning` output, `warnings.deprecated`, ResourceWarning for an unclosed file, warnings in `__del__` and in a class body.
* Uncaught exceptions: last line, exit status for 50 scenarios (ValueError, custom args, KeyError, SystemExit with codes/strings/objects/floats/negative, KeyboardInterrupt, GeneratorExit, chains, groups, notes, errors in `__str__`, replaced `sys.excepthook`, a failing hook, unraisable `__del__`, `sys.unraisablehook`, failing and exiting atexit callbacks, recursion, warnings as errors).
* Signals as control flow: handler raising, `raise_signal(SIGINT)` as KeyboardInterrupt, SIG_IGN, replaced handlers, error cases.
* Exceptions raised by `__bool__`, `__hash__`, `__eq__`, `__iter__`, `__len__`, `__index__`, `__str__`, `__repr__`, `__format__`, `__call__`, descriptors, `__set_name__`, `__init_subclass__`, metaclass `__new__`, class bodies, defaults and decorators; RecursionError caught and recovered, deep `yield from` recursion, `setrecursionlimit`.
* `traceback` at line level: `extract_tb` entries (file base name, line, function), `tb_lineno`, `format_exception_only` (with notes and groups), `print_exception` last lines.
* About 270 generated functions (fz1..3, fy11..13, fx21..22: try/except/else/finally, `except*`, with/CM modes that suppress or raise in enter/exit, loops with break/continue, generators driven by next/send/throw/close scripts, `yield from`, calls between functions, `raise e` / `raise ... from e`, objects with `__del__` in locals) printing event logs and full exception chains: SAME except the finding above (fx22).

### Stops on [P1] features

* `generator.gi_frame` and `generator.gi_code` stop with `bella: not implemented: generator.gi_code (CPython has it; the runtime does not yet)` (exit 70). `gi_frame` is a frame object (E-02). `gi_code` is a code object; spec E-02 as narrowed in v0.14 says a function's `__code__` carries names and counts, which works (`g.__code__.co_name` was fine in `review/s-control-exceptions-p1`), but a generator's `gi_code` is not mentioned in the spec rows I read, so it may not count as [P1]; DECISIONS.md line 1298 speaks of `gi_code.co_varnames` being right, which suggests it was intended.
* An uncaught exception when `sys.stderr` has been closed stops with `bella: not implemented: the report of an exception when sys.stderr cannot be written (CPython writes the object's address and reference count to the C stream)` (exit 70, CPython exits 1 and prints a C-stream report). Not a [P1] row that I found.
* `import array` stops with `not implemented: importing 'array' (the standard library: step 3b)`; I did not check the spec row.


## Area `functions-scoping`

Reviewer folder: review/s-functions-scoping-sonnet*/ (programs and runs). All findings below were reproduced twice with `r51_both.py`.

### Findings

#### 1. A class body with a conditional annotation: `C.__annotations__` raises `NameError: _cond0` (a compiler-made name leaks)

Any simple annotation (`x: T` with no value or with one) inside an `if`, `for`, `while`, `try` or `with` block of a class body makes the class's
`__annotations__` unusable in the compiled program. `if sys.version_info >= (3, 10): p: int` and `if TYPE_CHECKING: x: int` in a class are everyday code.

Program (review/s-functions-scoping-sonnet13/prog.py):

```python
import sys
class E:
    if sys.version_info >= (3, 10):
        p: int
print(E.__annotations__)
```

CPython: `{'p': <class 'int'>}`, status 0.
Compiled: status 1, stderr
```
Traceback (most recent call last):
  File "prog.py", line 5, in <module>
  File "prog.py", line 2, in __annotate__
NameError: name '_cond0' is not defined
```
(`except NameError as e: e.name` gives `_cond0`.)

The same cause shows in every other reader of such a class's annotations:
* `annotationlib.get_annotations(C, format=Format.STRING)` / `FORWARDREF`: the program stops with
  `bella: not implemented: annotationlib: the entry point filed under C.__annotate__ does not fit the function (its parameters or free variables)`
  (CPython: `{'a': 'int', 'b': 'str'}`-style results). Seen for the if, for, try, while and with forms, for a class in a function, and for a subclass
  adding a conditional annotation (review/s-functions-scoping-sonnet11, rows if, if2, for, try, while, with, func, inh; each SAME only for plain, del, undef, modif).
* `typing.get_type_hints(C)`: NameError `_cond0` (same as VALUE).
* `@dataclasses.dataclass class D: x: int = 1; if flag: y: int = 2 \n else: z: str = "s"`: the class statement itself works, `D()` prints `D(x=1, z='s')` on both,
  but the decorator's read of the annotations in FORWARDREF stops the program with the same "does not fit the function" message
  (review/s-functions-scoping-sonnet12, row dataclass). Module-level conditional annotations (`if cond: m: int` at module level) agree.

Where: `pipeline/l1/frontend.py` `class_` (line ~567): the set of executed conditional annotations is a class-body local named by `_tmp("cond")` (`_cond0`),
stored in the class body and read by name by the generated `__annotate__` (`_annotate_function`, `bella_classdict`). CPython instead uses the implicit cell
`__conditional_annotations__` (the second entry point in `pipeline/staging/annotations.py` lines ~442-463 and `pipeline/l2/resolve.py:24` are written for that name).
The synthetic name is hidden from `vars(E)` (as it should be; `vars(E)` agrees with CPython) so the `__annotate__` function cannot find it afterwards, and the staging
entry point's check of free variables fails for the same reason. `pipeline/tests/test_l1_annotations.py` has a class with `if cond: c: list` and passes, so the
test probably runs at eval level and not compiled (I did not check). Confidence: certain of the reproduction; the explanation of the cause is my reading of the sources.

### Checked and found to agree (compiled == CPython 3.15.2)

Programs: review/s-functions-scoping-sonnet, -sonnet2 ... -sonnet16 (about 38 builds; many rows each).

* Closures and cells: late binding in `for` loops, in list comprehensions and in lambdas in comprehensions, `lambda j=j`, `nonlocal` chains three deep and through a skipped class scope,
  cells of parameters (positional-only, `*args`, `**kw`, keyword-only, reassigned and deleted), recursive nested functions, cell contents read, set and deleted through `types.CellType`
  and `__closure__[0].cell_contents`, `__globals__` written through, `__code__` names-and-counts side (`co_varnames`, `co_cellvars`, `co_freevars`, `co_argcount`, flags).
* Class bodies: class-scope reads, a class name bound later (NameError and its `.name`), `global` and `nonlocal` in a class body, `__class__` cell with metaclasses (`__classcell__`,
  mismatch TypeError, popped cell RuntimeError), `__prepare__`, `super()` in nested functions, lambdas, comprehensions and generator expressions, `super()` with rebound `self`, `*args` only,
  in a static method, explicit forms and bad arguments; name mangling of locals, keyword-only and keyword parameters, imports, `nonlocal`, `except ... as`, nested classes.
* PEP 709: comprehensions in class bodies (first iterable only, the NameError on a second), walrus in comprehensions binding in the function, in `global`, in `nonlocal`, nested;
  `del` of locals, globals, cells (NameError/UnboundLocalError, `.name` is None for UnboundLocalError and the name for NameError, in both); `except ... as` unbinding; builtin fallback after
  `del` of a shadowing global, builtins patched through `builtins` and through `globals()`.
* `locals()` / `globals()` / `vars()` / `dir()` in functions, classes, with closures, deletion, unbound variables (but see the stop under `locals()` in comprehensions).
* Calls: positional-only / keyword-only / defaults / `*` and `**` (60 rows: missing, extra, duplicate, unexpected keyword, non-str keys, `**` of mappings with `keys`/`__getitem__`,
  dict copying, evaluation order, `__defaults__` and `__kwdefaults__` assignment, extra and missing entries, `None`, deletion).
* Decorators: `functools.wraps` / `update_wrapper`, `partial` (with `Placeholder`, nested, subclass, signature), `partialmethod`, `reduce(initial=)`, `cmp_to_key`, `lru_cache` (eviction order,
  typed, kwargs order, errors not cached, `cache_info`/`cache_parameters`/`cache_clear`, on methods), `cache`, `cached_property` (slots, two names, set/del, subclass, metaclass),
  `singledispatch` and `singledispatchmethod` (annotations, Union, ABC registration, ambiguity RuntimeError, cache invalidation, string annotations), `total_ordering`.
* Function attributes: `__name__`, `__qualname__` (nested, lambda, class, comprehension, metaclass-set `__qualname__`, `<genexpr>`), `__module__`, `__doc__`, `__dict__`,
  `__defaults__`, methods and descriptors, `staticmethod`/`classmethod` objects, builtin function types' attributes.
* Annotations: PEP 649 VALUE/FORWARDREF/STRING of functions and unconditional class and module annotations, names not yet bound, closures, deleted closure variables, class-name shadowing,
  explicit `__annotations__` / `__annotate__` assignment and deletion, dataclass / NamedTuple / TypedDict with forward references, `typing.get_type_hints`, `from __future__ import annotations`
  (text annotations, dataclass, singledispatch), PEP 695 type parameters (bounds, constraints, class-scope annotation scopes, `type` statements).
* `inspect.signature` of functions, lambdas, methods, partials, wrapped functions, dataclasses, classes with `__init__`, metaclass `__call__`, `__signature__`; `Parameter` kinds, `bind`,
  `apply_defaults`, `getfullargspec`, `getcallargs`, equality, `replace`.
* Recursion: limits 20 to 200000, functions, methods, lambdas, generators (`yield from`), class bodies, decorators, `__repr__`/`__hash__`/`__getattr__`/`__eq__`/`__call__` slots, `with`,
  `try/finally`, `sort(key=)`, `map`: RecursionError is raised and recoverable on both sides; depths agree except where D-17 names the difference (checked: property getter and `__getitem__`
  at limit 150 give 268/251 under CPython against 147 compiled, a class's `__init__` recursion 75 against 147, a class-body recursion 13721 against limit/2 at limit 50000 because
  CPython's C stack ends first; CPython segfaults on an endless recursion through `f(*a)` / `f(**kw)`, as D-17 says). Slot recursion through C (repr, hash, getattr, eq, call, init at
  limit 20000) ends at 13000 to 15000 under CPython and at 19997 compiled: C-stack bound in CPython, D-17.

### Stops on [P1] features

(All exit status 70 with `bella: not implemented: ...`; each is in the area the spec marks [P1] but is exotic enough that I list rather than count it as a finding.)

1. `inspect.signature(C)` for a class defined in the program that has no `__init__` or `__new__` of its own (`inspect.signature(type("C", (), {}))`, CPython `()`):
   `bella: not implemented: compile() to an ast tree at ast:parse (the parser at runtime: E-01)` (review/s-functions-scoping-sonnet4). Spec section 3, "Functions, reflection": `inspect.signature` of what the program defines is [P1]; a class with an `__init__` works.
2. `locals()` called inside a list, set or dict comprehension of a function: `bella: not implemented: locals() inside a list, set or dict comprehension (its variables are the frame's around it, PEP 709)`
   (review/s-functions-scoping-sonnet5, first build). Spec section 3 "Scoping": `locals()` inside functions, PEP 709 comprehension scoping, both [P1].
3. An annotation that contains a comprehension, read in FORWARDREF or STRING format (`def f(b: [x for x in range(2)])`; VALUE works): `bella: not implemented: [P2+] annotationlib: the build declined the entry point of f.__annotate__: ListComp in an annotation`
   (review/s-functions-scoping-sonnet4). An annotation like `-> a if False else 5` (dead branch naming a variable): `... MISMATCH loads [('LOAD_GLOBAL', 'a')] differ from CPython's []`. Spec: annotations in the three formats are [P1].
4. `f(**{S("a"): 1})` with `class S(str)`: `bella: not implemented: a subclass of str as a keyword's name (CPython has it; the runtime does not yet)` (review/s-functions-scoping-sonnet8). Spec section 3, `*args`/`**kwargs` [P1].
5. A method that calls `super()` with no arguments after `del self` is refused at build time: `BUILD FAILED (Unsupported): super() in a function that deletes its first argument` (review/s-functions-scoping-sonnet10, first build; CPython runs the program and raises RuntimeError at the call).
6. Finding 1 above also appears as stops (annotationlib "does not fit the function") for the FORWARDREF and STRING readers, including `@dataclass` with a conditional field.

Not counted (documented [P2+] or E-nn stops met on the way): class overriding `__getattribute__` ([P2+]), `inspect.signature(len)` / built-in `__text_signature__` ([P2+]),
`get_annotations(eval_str=True)` and `ForwardRef.evaluate` of a non-name ([P2+]), `f.__code__ = g.__code__` (E-07).


## Area `stdlib-text`

Worktree /home/nathan/workspaces/nth/bella-r51 at a5b1f65. Programs live in review/s-stdlib-text-*/ (prog.py each); every number below was
produced by `.venv/bin/python r51_both.py review/<folder>`.

### Findings

#### 1. struct.unpack of a float32 signalling NaN keeps the NaN signalling for '<', '=' and '@'; CPython quiets it

Program (review/s-stdlib-text-snan2/prog.py):

```python
import struct
snan = bytes.fromhex("0100807f")          # little-endian float32 signalling NaN
for fmt in ("<f", "=f", "@f"):
    v = struct.unpack(fmt, snan)[0]
    print(fmt, struct.pack("<d", v).hex(), struct.pack("<f", v).hex())
v = struct.unpack(">f", snan[::-1])[0]
print(">f", struct.pack("<d", v).hex(), struct.pack("<f", v).hex())
```

CPython 3.15.2:

```
<f 000000200000f87f 0100c07f
=f 000000200000f87f 0100c07f
@f 000000200000f87f 0100c07f
>f 000000200000f07f 0100807f
```

Compiled:

```
<f 000000200000f07f 0100807f
=f 000000200000f07f 0100807f
@f 000000200000f07f 0100807f
>f 000000200000f07f 0100807f
```

So the float handed back by `unpack("<f", ...)` has the quiet bit clear in the compiled program (a signalling NaN double, bits 7ff0...), where
CPython hands back the quiet NaN (7ff8...), and re-packing it gives different bytes (`0100c07f` against `0100807f`). It is visible through
`struct.pack` of the unpacked value, so a pack(unpack(x)) round trip of arbitrary bytes differs (found by a random-format differential, seed 1:
format `'<L2f1es'`, data holding the float bits `ffa3dd4d`: CPython packs `...4ddde3ff`, compiled `...4ddda3ff`). Same through `Struct.unpack_from`
and `iter_unpack` (the program's last line, same difference).

Source. CPython's `init_endian_tables` (Modules/_struct.c, line 1519) copies the native table's pack/unpack into `lilendian_table` for every
entry whose size agrees, so for '<' and '=' on this machine `f` unpacks with `nu_float` (line 483): `PyFloat_FromDouble((double)x)`, the hardware
conversion, which quiets a signalling NaN. Only '>' and '!' use `PyFloat_Unpack4` (Objects/floatobject.c line 2146), which restores the signalling
bit. In the runtime, `runtime/prelude/_struct.py` `_unpack_item` (line 399) calls `_float_unpack(data, little)` for every `float` item, i.e. always
the `PyFloat_Unpack4` path; `runtime/src/call.cpp` `i_float_unpack` (line 2864) has the `cast` argument for exactly this ("a sNaN quieted"), and the
complex branch two lines below does pass it (`_float_unpack(data[:half], little, little)`), the real one does not. A fix would be
`return _float_unpack(data, little, little)` for the `float` kind (the argument is ignored for 2- and 8-byte data).
Sure: reproduced twice, source read on both sides.

### What was checked and found to agree

Every row below ran under CPython 3.15.2 and compiled; output identical unless listed above or under "not findings".

- re (review/s-stdlib-text-re1..re4, refuzz): groups, named groups, lastindex/lastgroup/regs, expand, groupdict defaults, lookahead/lookbehind
  (errors for variable width), conditionals, atomic groups, possessive quantifiers, inline and scoped flags, VERBOSE, IGNORECASE and ASCII on
  non-ASCII (ß, ſ, K sign, dotless/dotted i, sigma, Georgian/Cherokee/Cyrillic folds, ligatures), bytes patterns, sub/subn with callables and
  templates (all bad-escape and group-reference errors with pos/lineno/colno), split with groups and maxsplit, finditer/findall/fullmatch with pos/endpos,
  escape, Pattern/Match attributes, flags repr, deprecation warnings for positional count/maxsplit, error attributes for 66 bad patterns, large inputs.
  A random differential (13 seeds x 1500 patterns x 4 strings, search/fullmatch/match/findall/sub/split/finditer/subn) found no difference.
  A case-insensitive sweep of all cased code points (re.I and re.I|re.A, literal, set and negated set) matched CPython's hashes in all five parts (about 2,900 cased code points x 3 pattern forms x 2 flag sets over a 28,000-character text).
- json (json1, json2, fuzz2): dumps with every keyword, floats/ints/huge ints/NaN, keys of every type, circular checks, default, cls, iterencode; loads with all
  hooks, strict, bytes/bytearray/utf-16/utf-32 input, 70 malformed documents with msg/pos/lineno/colno, int digit limit, scanstring/py_scanstring, JSONDecodeError.
  Random documents/malformed text (3 seeds) agree.
- struct (struct, struct2, fuzz2): every format character and prefix, sizes, alignment, ranges, error types, pack_into/unpack_from offsets, iter_unpack, Struct attributes,
  half/single float rounding, complex formats F/D/Zf/Zd; 3 random-format seeds agree apart from finding 1.
- string.Template, string.Formatter (all parse/get_field/convert errors), textwrap (all options, dedent/indent/shorten), difflib (unified/context/ndiff/HtmlDiff/
  SequenceMatcher/get_close_matches/restore/diff_bytes), csv (writer/reader/DictReader/DictWriter/Sniffer/dialect registry/field_size_limit, all quoting modes), base64
  (b64/b32/b16/b32hex, strict_mode, altchars, validate, encodebytes), binascii (hexlify, crc32, b2a/a2b_base64 with 3.15 parameters), html (escape, unescape on 30 edge inputs, entities tables),
  urllib.parse (60 URLs x urlparse/urlsplit/urldefrag/urljoin/port/bytes, 780 urljoin pairs, quote/unquote/urlencode/parse_qs(l), 3 random seeds), unicodedata (65 code points x every function,
  normalization, lookup of names, ucd_3_2_0, and 31 whole-table sweeps over all 1,114,112 code points incl. SHA-256 of names, decompositions, case mappings), hashlib/hmac (every
  algorithm in algorithms_guaranteed x 17 message lengths, blake2 parameters, shake lengths, file_digest, hmac.new/digest/compare_digest), uuid (uuid3/5, parsing, fields, versions 6-8, SafeUUID),
  codecs for utf-8, utf-8-sig, latin-1, ascii, utf-16/32 (BOM handling, incremental encoders/decoders and state, StreamReader/Writer, codecs.open, all built-in error handlers on encode and decode, lookup normalisation).
- Everything else of the spec's error rule agrees: other encodings raise LookupError (cp1252, utf-7, idna, rot13, hex, ... as spec section 7 says).

Not findings (known deviations or documented behaviour seen on the way):
- hashlib/hmac against the OpenSSL-linked reference differ exactly as D-06 says (algorithms_available, reprs/type names `_hashlib.HASH`, pbkdf2_hmac/scrypt absent,
  "SHA-256" and sm3/ripemd160 names, hmac with blake2). With `_hashlib` blocked in the pinned CPython the whole hashlib/hmac program is identical.
- json.loads of 100000-deep nesting: CPython raises RecursionError, compiled succeeds (and an unclosed `[` x 100000 gives JSONDecodeError): named in D-17 and section 8.
- Performance note, not a conformance difference: `re.findall("[^a]", s)` over 480k characters (7.7M one-character matches) takes 4.0 s compiled against 0.37 s under CPython (about 11x);
  a case-insensitive sweep that takes CPython 6 s took the compiled program about 4 minutes (output identical). Building a program whose top level compiles long patterns (`"a?"*100 + "a"*100`,
  `"(?:a|b|c|d|e)"*200`) kept the staging dry run busy for more than 10 minutes.

### Stops on [P1] features

All exit 70 with `bella: not implemented: ...`; spec section 7 marks the modules [P1] (rows "Text" for base64/binascii/codecs, "Hashing and security" for hashlib/uuid).
Reproduced one row per process (review/s-stdlib-text-stops/prog.py, row = function name):

- binascii: `a2b_uu`, `b2a_uu`, `a2b_qp`, `b2a_qp`, `crc_hqx`, `a2b_ascii85`, `b2a_ascii85`, `a2b_base85`, `b2a_base85` stop with `bella: not implemented: binascii.<name>`
  (runtime/prelude/binascii.py line 751-759, `_unwritten`). binascii's base32 functions work (so TODO.md's C-7-35 line is out of date).
- base64: `a85encode`, `a85decode`, `b85encode`, `b85decode`, `z85encode`, `z85decode` all stop through those (`binascii.b2a_ascii85`, `a2b_ascii85`, `b2a_base85`, `a2b_base85`). b64/b32/b32hex/b16/urlsafe/encodebytes/decodebytes work.
- hashlib: `hashlib.sha1(string=b"a")`, `hashlib.sha256(string=...)`, `hashlib.new("sha1", string=b"a")`: `bella: not implemented: the 'string' keyword parameter of sha1() (3.15 warns of its removal)`.
- uuid: `uuid.uuid1()` without a node, `uuid.getnode()` (and with them anything calling them): `bella: not implemented: subprocess.Popen (processes: [P2+], spec section 7's Process and signals, later row)`; CPython answers from its `_uuid` C module.
  `uuid1(node=5, clock_seq=7)`, uuid3/4/5/6/7/8 work.
- codecs: a codec error handler registered by the program and used by a built-in codec (`codecs.register_error("myh", f)` then `"é".encode("ascii", "myh")`):
  `bella: not implemented: the error handler 'myh' a program registered, called by a built-in codec (step 3b)`; replacing a built-in handler (`register_error("strict", f)`): `... replacing the built-in error handler 'strict' ...`.
  Decoding with an encoding the program registered through `codecs.register` (`b"XYZ".decode("myenc")`): `bella: not implemented: decoding with a codec the program registered: it is given a memoryview (the buffer protocol: step 3b)` (encoding with one works).
  Section 7's codecs wording lists only the built-in encodings, so these two may count as outside [P1]; reported for completeness. `codecs.charmap_*`, `escape_*`, `unicode_escape_*`, `utf_7_*` stop with "not a phase-1 codec" as section 7 says.


## Area `stdlib-data`

Worktree a5b1f65. Programs and rows are under `review/s-stdlib-data-*/`. Runs: `.venv/bin/python r51_both.py review/s-stdlib-data-NAME`.
"C" below is CPython 3.15.2 (with `_decimal`/`_datetime`), "compiled" is Bella's output. The decimal findings are all differences
between CPython's C `_decimal` and `_pydecimal` (which Bella compiles); each was also checked to be `_pydecimal`'s own behaviour
where noted. deviations.toml D-20 says "another difference between _pydatetime or _pydecimal and the C accelerators is a defect until it is listed".
Not repeated here: the signal-args difference (list vs str), which D-20 lists.

### Findings

#### F1. decimal: a Decimal of more than 4300 digits raises ValueError (the int/str digit limit leaks)
`review/s-stdlib-data-decbig/` (many rows), reduced in `review/s-stdlib-data-decmin/` row 1.

```python
from decimal import *
print(len(str(Decimal('9' * 5000))))
```
C: `5000`. Compiled: `ValueError` (from `int('9'*5000)` / `str(int)` in `_pydecimal`, which honours sys.int_max_str_digits = 4300).
The same wall hits every operation whose coefficient or result passes 4300 digits: `Decimal(10**5000)`, `str(Decimal(10**5000))`,
`format(Decimal(10**4500), 'f')`, `Context(prec=5000)` with `/`, `sqrt`, `ln`, `*`, `+`, `create_decimal('9'*5000)`, `as_tuple()` of a 5000-digit value.
(All gave `ValueError` compiled, a value in C; `Decimal('9'*4300)` is fine, `'9'*4301` fails.) The C module has no such limit. Cause: `_pydecimal` converts
coefficient strings with `int()` and `str()`; no `sys.set_int_max_str_digits` guard in decimal.py. Precision above ~4300 is a normal use (pi/e calculations).
Sure: 100%, reproduced in a second row set (decbig, decimal main, dechuge: `Context(prec=1000000).divide(1,3)` ValueError too).

#### F2. decimal: the exponent, precision and Emin/Emax limits of the C module (MAX_EMAX, MAX_PREC, MIN_EMIN) are not enforced
`review/s-stdlib-data-decmin/` row 2, `review/s-stdlib-data-dechuge/` (many rows).

```python
from decimal import *
print(Decimal('1e1000000000000000000000'))   # C: InvalidOperation
print(Context(Emax=10**18).Emax)             # C: ValueError
```
C: `InvalidOperation` and `ValueError`. Compiled: `Decimal('1E+1000000000000000000000')` and `1000000000000000000`.
More from dechuge: C raises InvalidOperation for every string with an exponent beyond ~1e18 (`1e999999999999999999999`, `0e-999999999999999999999`...), compiled accepts them,
and then `hash()`, `adjusted()`, `as_tuple()`, `==` and `<` work (`Decimal('1e999999999999999999999') == Decimal(1)` is `False`, C raises);
`Decimal((0,(1,),10**30))` and `(0,(1,),2**63)` are OverflowError in C, accepted compiled; `Context(prec=MAX_PREC+1)`, `Context(Emax=MAX_EMAX+1)`,
`Context(Emin=MIN_EMIN-1)` and `Context(prec=10**30)` raise ValueError/OverflowError in C, are accepted compiled;
`+Decimal('1e999999999999999999999')` compiled is Overflow where C is InvalidOperation; `int(Decimal('1e999999999999999999999'))` compiled stops with
`bella: not implemented: a power of over 2**40 bits` (exit 70) where C raised InvalidOperation at construction. `round(Decimal('1.5'), 10**20)`: C `OverflowError`, compiled `InvalidOperation`.
Sure: 100%.

#### F3. decimal: repr/str of a Context, `Context.traps`/`flags` order, and the values are not CPython's (ints 0/1 instead of bools)
`review/s-stdlib-data-decmin/` rows 3, 5, 5b.

```python
from decimal import *
print(repr(Context(traps=[Inexact, InvalidOperation, DivisionByZero, Clamped])))
c = Context(); print(c.flags[Inexact], c.traps[Inexact], c.traps[DivisionByZero], list(c.traps.values())[:3])
```
C:
```
Context(prec=28, ..., flags=[], traps=[Clamped, InvalidOperation, DivisionByZero, Inexact])
False False True [True, False, True]
```
Compiled:
```
Context(prec=28, ..., flags=[], traps=[Clamped, DivisionByZero, Inexact, InvalidOperation])
0 0 1 [0, 1, 0]
```
(`_pydecimal`'s signal dicts hold the ints 0/1 and iterate in its `_signals` order; C's `SignalDict` holds bools and its order is Clamped, InvalidOperation, DivisionByZero, Inexact, Rounded, Subnormal, Overflow, Underflow, FloatOperation.)
The same in the default Context's repr (`traps=[InvalidOperation, DivisionByZero, Overflow]` in C, `[DivisionByZero, Overflow, InvalidOperation]` compiled), `BasicContext`, `Context.__reduce__`'s last field,
`c.clear_flags()` followed by `c.flags[Inexact]` (False vs 0) and `c.traps[Inexact] = 1; c.traps[Inexact]` (True vs 1). Also `Context().__dict__` exists compiled (hasattr True; C False).
Sure: 100%.

#### F4. decimal: divmod(x, 0) raises DivisionByZero (a ZeroDivisionError) where C raises InvalidOperation
`review/s-stdlib-data-decmin/` rows 4, 4b.

```python
from decimal import *
try:
    divmod(Decimal(1), Decimal(0))
except ZeroDivisionError:
    print("ZeroDivisionError")
except ArithmeticError as e:
    print(type(e).__name__)
```
C: `InvalidOperation`. Compiled: `ZeroDivisionError` branch taken (the exception is `DivisionByZero`). Happens for every nonzero finite dividend and zero (also `-0`), e.g. the 130 rows of the decimal main program.
libmpdec sets both Division_by_zero and Invalid_operation flags and `_decimal` raises the first trap in its signal order (InvalidOperation); `_pydecimal.__divmod__` raises `DivisionByZero` first.
Sure: 100%.

#### F5. decimal: `setcontext(5)`, `localcontext(5)` and `Decimal(1, 2)` are accepted or raise the wrong class
`review/s-stdlib-data-decmin/` rows 7, 8, 9, 10.

```python
from decimal import *
print(setcontext(5))
print(Decimal(1) + 1)
```
C: `TypeError` at `setcontext(5)`. Compiled: `None`, and every later Decimal operation fails with `AttributeError` (the current context is the int 5).
`localcontext(5).__enter__()`: C TypeError, compiled AttributeError. `Decimal(1, 2)`: C TypeError, compiled `Decimal('1')` (the second argument, the context, is not checked).
Sure: 100%; severity low (error-path only).

#### F6. datetime: hash(date) and hash of an aware time are not CPython's, so a set of dates iterates in another order
`review/s-stdlib-data-dtmin/` rows 1, 1b, 1c, 2g.

```python
from datetime import *
print(hash(date(2024, 2, 29)))
print({date(2024, 1, d) for d in range(1, 6)})
print(hash(time(1, 2, 3, 4, timezone.utc)))
```
C:
```
7258198328644207850
{datetime.date(2024, 1, 1), datetime.date(2024, 1, 3), datetime.date(2024, 1, 4), datetime.date(2024, 1, 2), datetime.date(2024, 1, 5)}
3049169754884452050
```
Compiled:
```
829631901552247782
{datetime.date(2024, 1, 3), datetime.date(2024, 1, 4), datetime.date(2024, 1, 5), datetime.date(2024, 1, 2), datetime.date(2024, 1, 1)}
-9219788893830229495
```
(PYTHONHASHSEED=0; same under CPython with `_datetime` blocked, so this is `_pydatetime`.) `_pydatetime.date.__hash__` is `hash(self._getstate())` (hash of a 1-tuple holding the bytes),
the C module hashes the 4 data bytes directly; `time.__hash__` of an aware time hashes `time(h, m, s, us)` (naive) where C hashes the timedelta. hash(datetime) and hash(timedelta) agree.
Observable beyond the number: iteration order of sets (and printing) of dates differs. `hash(time(1,2,3,4,tzinfo=timezone(timedelta(hours=-5,minutes=-30,seconds=-15,microseconds=-7))))` raises `AssertionError` compiled (C returns an int) — `_pydatetime`'s `assert not m % timedelta(minutes=1)`.
Sure: 100%.

#### F7. datetime: `date - datetime` returns a timedelta (C: TypeError)
`review/s-stdlib-data-dtmin/` row 3.

```python
from datetime import *
print(date(2024, 1, 31) - datetime(2023, 1, 1))
```
C: `TypeError: unsupported operand type(s) for -: 'datetime.date' and 'datetime.datetime'`. Compiled: `datetime.timedelta(days=395)`. `date(2024,1,31).__sub__(datetime(2023,1,1))` is `NotImplemented` in C, the timedelta compiled.
Sure: 100%.

#### F8. datetime: C accepts no keyword arguments for fromisoformat/strptime/isoformat(sep), compiled accepts or mis-handles them
`review/s-stdlib-data-dtmin/` rows 4, 6, 9.

```python
from datetime import *
print(datetime.fromisoformat(date_string='2024-01-31'))   # C TypeError
print(date.fromisoformat(date_string='2024-01-31'))       # C TypeError
print(time.fromisoformat(time_string='12:30'))            # C TypeError
datetime.strptime(date_string="5", format="%d")           # C TypeError, compiled ValueError
print(repr(datetime(2024, 1, 2, 3, 4, 5).isoformat(5)))   # C TypeError, compiled '2024-01-02\x0503:04:05'
time(1, 2).isoformat(5)                                   # C TypeError, compiled ValueError
```
Compiled prints `datetime.datetime(2024, 1, 31, 0, 0)`, `datetime.date(2024, 1, 31)`, `datetime.time(12, 30)`; `strptime` with keywords gives ValueError.
(`_pydatetime` defines these with named parameters; C takes positionals only; its `sep` must be a str.) Sure: 100%; low severity (only the error path and keyword use).

#### F9. datetime: fromisoformat accepts/rejects different strings than C
`review/s-stdlib-data-dtmin/` row 5.

```python
from datetime import *
print(datetime.fromisoformat('2024-01-31T12:30:45 +05:30'))   # C accepts (space before the offset), compiled ValueError
print(time.fromisoformat('12:30:45 +05:30'))                  # same
print(datetime.fromisoformat('2024-01-31T'))                  # C ValueError, compiled datetime(2024, 1, 31, 0, 0)
print(datetime.fromisoformat('2024-01-31T12:30:45\x00'))      # C accepts (stops at the NUL), compiled ValueError
```
C: `datetime.datetime(2024, 1, 31, 12, 30, 45, tzinfo=datetime.timezone(datetime.timedelta(seconds=19800)))`, same for time, `ValueError`, `datetime.datetime(2024, 1, 31, 12, 30, 45)`.
Compiled: `ValueError`, `ValueError`, `datetime.datetime(2024, 1, 31, 0, 0)`, `ValueError`.
The NUL case is a C-string artefact; the whitespace-before-offset and the trailing `T` are real parser differences (the date-only string with a trailing separator is accepted by `_pydatetime`).
Sure: 100%; the rest of ~120 fromisoformat/strptime inputs agree.

#### F10. datetime: repr puts fold and tzinfo in the opposite order; timezone.__reduce__ differs
`review/s-stdlib-data-dtmin/` rows 7, 8.

```python
from datetime import *
print(datetime(2024, 1, 2, 3, 4, 5, tzinfo=timezone.utc, fold=1))
print(timezone(timedelta(hours=1), 'x').__reduce__())
```
C:
```
datetime.datetime(2024, 1, 2, 3, 4, 5, fold=1, tzinfo=datetime.timezone.utc)
(<class 'datetime.timezone'>, (datetime.timedelta(seconds=3600), 'x'), None)
```
Compiled:
```
datetime.datetime(2024, 1, 2, 3, 4, 5, tzinfo=datetime.timezone.utc, fold=1)
(<class 'datetime.timezone'>, (datetime.timedelta(seconds=3600), 'x'), (None, {'_offset': datetime.timedelta(seconds=3600), '_name': 'x'}))
```
(`datetime.time` repr agrees: tzinfo, then fold, in both.) Sure: 100%.

#### F11. itertools.count rejects complex numbers
`review/s-stdlib-data-count/`.

```python
import itertools as it
print(list(it.islice(it.count(1+2j, 1j), 4)), repr(it.count(1+2j, 1j)))
```
C: `[(1+2j), (1+3j), (1+4j), (1+5j)] count((1+2j), 1j)`. Compiled: `TypeError`.
(`count(1, 1.5)`, `count(Fraction(1,3), 1)`, `count(True, 1)`, big ints, repr forms all agree.) CPython's `count` accepts any number (`PyNumber_Check`); the runtime refuses complex.
Sure: 100%; low severity.

### Notes that are not findings

- Performance of `random`: `random.Random(2)` costs about 2.5 ms compiled (0.011 ms in CPython), `r.random()` about 5 us (0.23 us). A loop that makes 100000 `Random(seed)` objects takes over 120 s compiled and hit the runner's time-out (`review/s-stdlib-data-randperf/`). Output is bit-exact; this is only time.
- The IsoCalendarDate repr without `datetime.` is D-20 and was seen in every isocalendar row; signal arguments (`list` vs `str`) likewise.
- `c.copy().flags[...]` raised `ValueError('invalid signal dict')` in CPython (a dangling context in the C module) where the compiled program answers; not reported.
- `hash(Decimal('NaN'))` is address based in CPython; not compared.

### What I checked and found to agree

Rows are in the program folders named; outputs identical to CPython unless listed above.
- math (`s-stdlib-data-math`, about 1000 rows): every one-argument function over 27 edge values (inf, nan, -0.0, subnormals, 1e308, huge ints, huge negative ints, half-integers), log with base and with 10**400, atan2/hypot/copysign/fmod/remainder/pow/nextafter (steps)/ldexp/isclose/fma, factorial/isqrt/comb/perm/gcd/lcm with many arguments and `__index__` objects, fsum (cancellation, halfway cases, overflow, -0.0), prod (start, mixed), dist, hypot (many arguments, huge/tiny, inf/nan), sumprod (int overflow edges, floats, complex), gamma/lgamma/erf/erfc/cbrt/exp2/expm1/log1p near their limits, and the keyword-only/positional-only errors.
- cmath (`s-stdlib-data-cmath`, about 1500 rows): all functions over 32 special values including signed zeros and infinities, rect/polar/phase/isclose, complex arithmetic and `**` between 8 values, complex() from 30 strings, repr/str/format of complex.
- decimal (`s-stdlib-data-decimal`, 16000 rows): arithmetic of every operation over 18 values incl. NaN/sNaN/Inf/-0 with default and no-trap contexts, all 8 rounding modes for quantize/to_integral/prec 1-3 rounding/sqrt/div, ln/log10/exp/sqrt/power at precision 1, 28, 100, 1000, string forms and `to_eng_string`, `format` with 57 specs over 18 values, flags and traps of every signal, `localcontext`, Context constructor validation inside the 1e6 range, hashing and comparison with int/float/Fraction, FloatOperation, copy/reduce, subclasses.
- fractions (`s-stdlib-data-frac`, about 4800 rows): constructors from ints, floats, strings, Decimals, pairs; all arithmetic and comparisons with ints, floats, Decimals, complex, inf/nan, huge ints; `format` with 45 specs over 12 values; limit_denominator, round, hash, pow, float conversion with huge numerator/denominator.
- statistics (same program): all functions over 21 data sets with iterators, ints/floats/Fraction/Decimal/mixed, quantiles (both methods, n=1..100), median_grouped, multimode, kde with all kernels and kde_random, correlation, covariance, linear_regression, NormalDist (pdf/cdf/inv_cdf/overlap/samples/quantiles/operators), harmonic/geometric/fmean with weights.
- random (`s-stdlib-data-random`, 230 rows): 25+ seed types, random/randint/randrange (huge ranges, steps)/getrandbits/randbytes/choice/choices (weights, cum_weights)/shuffle/sample (counts)/every distribution including binomialvariate, gauss state, getstate/setstate shapes and errors, seed version 1/2, subclassing, SystemRandom, module-level functions.
- datetime/time/calendar (`s-stdlib-data-dt`, 1100 rows): timedelta construction/rounding/arithmetic/str/repr (all rows agree); date/time/datetime constructors, ordinal/isocalendar/fromisocalendar, arithmetic, naive/aware comparison, strftime (all directives), strptime (about 140 format/string pairs), fromisoformat (about 220 strings; the differences are in F9), timezone, a user tzinfo with offset/dst/tzname, astimezone, fromtimestamp rounding, time module (gmtime, strftime, struct_time), calendar text/html.
- itertools (`s-stdlib-data-itools`, about 260 rows): every function including groupby laziness, tee copies, pairwise, batched(strict), product(repeat), accumulate(initial), islice with steps and bad arguments, combinatorics and their `__reduce__`/copy; also zip(strict), map(strict), enumerate, reversed, sorted/sort stability, max/min, sum (float compensation), range/slice behaviour and slice assignment.
- functools/operator/heapq/bisect (`s-stdlib-data-func`, about 330 rows): reduce, partial (Placeholder, nesting, subclasses, setstate), partialmethod, cmp_to_key (including the exact sequence of comparison calls), lru_cache/cache/cached_property/singledispatch(method)/total_ordering/wraps; every operator function, itemgetter/attrgetter/methodcaller (repr, reduce); heapq (merge, nlargest/nsmallest with key, comparison call counts, `_max` variants); bisect with key (call sequence).
- copy (`s-stdlib-data-copy`, about 400 rows): copy/deepcopy of 100 object kinds, `__reduce_ex__` for protocols 0-4, `__getstate__`/`__setstate__`, `__copy__`/`__deepcopy__`, reduce tuples with all 6 fields, cycles, memo contents, exceptions, copyreg, deepcopy of depth 2000.
- enum (`s-stdlib-data-enum`, about 340 rows): Enum/IntEnum/StrEnum/Flag/IntFlag/ReprEnum, aliases, unique/verify, auto (all variants, `_generate_next_value_`), boundaries STRICT/CONFORM/EJECT/KEEP over 9 values, functional API, `_missing_`, `__init__`/`__new__`, mixins, `_order_`, dir/vars of classes and members, pickling forms, match statements.
- dataclasses (`s-stdlib-data-dc`, about 200 rows): fields/defaults/default_factory/InitVar/ClassVar/KW_ONLY/frozen/order/slots/weakref_slot/match_args/unsafe_hash, post_init, replace, asdict/astuple, make_dataclass, inheritance, `__doc__`, repr and signature strings, generated method attributes.
- typing at runtime (`s-stdlib-data-typing`, about 500 rows): NamedTuple, TypedDict (Required/NotRequired/ReadOnly, totality), Protocol (runtime_checkable, members, data/method checks), Generic, TypeVar/ParamSpec/TypeVarTuple, Union/Optional/`|`, Literal, Annotated, Callable, Concatenate, Unpack, ClassVar/Final, List/Dict/etc. aliases, `list[int]`, NewType, overload/get_overloads, cast, final, TypeAliasType, PEP 695 syntax and lazy evaluation, ForwardRef.

### Stops on [P1] features

All three below are the program stopping with `bella: not implemented: ...` and status 70 on typing/enum behaviour that the spec lists as [P1] (section 7 Core data: `enum`, `dataclasses`, `typing` through staging, runtime-checkable Protocols):

1. A generic named tuple: `class B(NamedTuple, Generic[T]): a: T` (`review/s-stdlib-data-ntgen/`).
   Stop: `bella: not implemented: assigning a class's __bases__ other bases than it has (a new MRO for every lookup)`. CPython: works, `B[int](2)` gives `B(a=2)`. (`typing.NamedTupleMeta` assigns `nm_tpl.__bases__`.)
2. `isinstance(x, P)` for a `@runtime_checkable` Protocol `P` where `type(x)` defines `__getattr__`:
   ```python
   from typing import Protocol, runtime_checkable
   @runtime_checkable
   class P(Protocol):
       def f(self): ...
   class C:
       def __getattr__(self, n): return lambda: n
   print(isinstance(C(), P))      # CPython: False
   ```
   Stop: `bella: not implemented: object.__getattribute__ of an object whose class has __getattr__` (`typing._ProtocolMeta.__instancecheck__` goes through `inspect.getattr_static`). Seen in `review/s-stdlib-data-typing/` before the row was removed.
3. A class made with a namespace that has a non-str key: `type('B', (), {1: 2})`, and so `Enum('E', [1, 2])` (`review/s-stdlib-data-enum2/`). Stop: `bella: not implemented: a class namespace with a key that is not a str`. CPython 3.15.2 accepts the first (RuntimeWarning "non-string key in the __dict__ of class B") and raises TypeError for the enum.

Also seen (stops named [P2+] in the spec, so not listed as [P1] stops): `get_type_hints`/`ForwardRef.evaluate` of a string that is not a plain name ('List[int]', 'Optional[X]'; spec section 3, S-1); `pickle` and `eval()` in a function body; `array` and `queue` (not in the manifest).


## Area `io-os-sys`

Worktree bella-r51 at a5b1f65. Programs live in review/s-io-os-sys-*/ (prog.py each).

### Findings

#### F1. `import logging.handlers` raises ModuleNotFoundError (no named stop)

Spec section 7 lists `logging` as [P1] (Development row) and says nothing about its submodules; the manifest
(manifest.toml, "logging" only) does not contain `logging.handlers`, so the whole submodule (MemoryHandler,
QueueHandler, RotatingFileHandler, TimedRotatingFileHandler, WatchedFileHandler, SMTP/Socket/Syslog/HTTP handlers...)
is unavailable. The failure is an ordinary `ModuleNotFoundError` after a successful build, not a
`bella: not implemented: ...` stop that names the cause; `grep -rn logging.handlers docs/ TODO.md manifest.toml`
finds no word on it.

Program (review/s-io-os-sys-lh/prog.py):

    import logging
    import logging.handlers
    print("ok")

CPython: `ok`, status 0.
Compiled: status 1, stderr
`Traceback (most recent call last):\n  File "prog.py", line 2, in <module>\nModuleNotFoundError: No module named 'logging.handlers'`

Note: RotatingFileHandler, MemoryHandler and QueueHandler only need `os`, `re`, `queue`, `threading` (shim) beyond
logging; `logging.handlers` also imports `socket`, `smtplib`-style parts lazily or at top (`socket`, `pickle`, `struct`,
`queue`, `http.client` lazily), so it is probably a manifest decision that was never written down. Confidence: certain that
it differs; moderate that it is unintended (it may be a deliberate closed-world consequence; if so the spec's Development
row should name it and the error should be a named stop).

#### F2. `io.StringIO.write` (and so `print(file=sio)`) is quadratic: 100,000 writes take 60 to 90 s compiled, 0.07 s under CPython

Not a wrong result, but a correct program that builds its output in a StringIO (log capture, report building, `print(..., file=buf)`,
`contextlib.redirect_stdout(StringIO())`) times out or crawls at sizes CPython handles in milliseconds. The time per write grows
with the size of the buffer, so doubling the number of writes quadruples the time.

Program (review/s-io-os-sys-sioq/prog.py):

    import io
    s = io.StringIO()
    for i in range(100000):
        s.write("line %d\n" % i)
    print(len(s.getvalue()))

CPython: `1088890`, 0.07 s. Compiled: `1088890`, 1 m 33 s (user 60 s, sys 32 s: it is also copying and freeing a
megabyte-sized string a hundred thousand times). Scaling measured with the compiled binary (review/s-io-os-sys-perf2, perf3):
`StringIO.write` of "x%d\n" 10,000 / 20,000 / 40,000 / 80,000 times: 0.35 / 1.26 / 5.05 / 20.4 s (CPython 0.02 s at 80,000);
`print(i, file=sio)` 10,000 / 20,000 / 40,000 times: 0.6 / 2.2 / 8.4 s.
With the standard 120 s limit of the harness (and anything like it), about 100,000 writes is the limit.

Source: runtime/prelude/_io.py, `_sio_write_str` (line 3822 ff.): every write does

    self._d_text = text[:self._e_pos] + decoded + text[self._e_pos + length:]

so each write copies the whole text twice (the slice and the concatenation), although for the overwhelmingly common case
(`_e_pos == len(text)`, appending) nothing needs to be copied beyond the new piece. CPython's stringio.c keeps an accumulator
(`STATE_ACCUMULATING`, a `_PyUnicodeWriter`/list of pieces) until the first read, seek or overwrite and joins once.
`BytesIO` (a bytearray) and `TextIOWrapper` over BytesIO are linear (measured: 300,000 writes in 0.12 s and 0.23 s per 20,000).
Related, same function: an overwrite in the middle (`seek(i); write("b")`) costs O(len) per write (3.6 s for 5,000 overwrites of a
100,000-character buffer, CPython 0.00 s).
Confidence: certain (reproduced, scaling measured, cause visible in source). Severity depends on whether performance is in the
phase-1 promise; CLAUDE.md says a slow correct path is fine, but a quadratic one turns "slow" into "never finishes" for ordinary use.

Other, linear but large constant factors measured with the same programs (no finding, for the author's information): `f.read(1)` in a
loop 7.5 us per call (CPython 0.1 us, 75x); `for line in f` / `f.write(line)` about 10 us per line (25 to 50x); `os.stat` 27 us
(10x); `open()` + write + close 590 us (15x).

#### F3. `read(n)` with a huge `n` on a buffered binary file aborts the process (SIGABRT) instead of raising CPython's exception

`f.read(sys.maxsize)` is a common idiom for "everything". On a buffered binary file CPython raises `OverflowError`;
the compiled program dies with `terminate called after throwing an instance of 'std::length_error'` (status -6, stdout lost).
With a smaller huge size (`read(2**35)`, `read(2**40)`, `read(2**62)`) CPython raises `MemoryError` (catchable) and the compiled
program aborts with `std::bad_alloc`. A prelude exception ("RuntimeError: reentrant call inside <_io.BufferedReader ...>"
from the half-finished read, printed as "Exception ignored while finalizing file") is printed first, a side effect of the abort path.
The same C++ exception escapes for `read1(n)` and for `bytearray(n)` itself (`bytearray(2**62)`: CPython MemoryError, compiled abort).
Spec section 8 (Resources): "Allocation failure raises MemoryError where the runtime can detect it".

Program (review/s-io-os-sys-maxsz/prog.py, rows `buffered`, `read1`, `bread-ssize-1`; review/s-io-os-sys-memerr rows `bread`, `read1`, `bytearray`):

    import sys
    open("t.bin", "wb").write(b"abc")
    try:
        open("t.bin", "rb").read(sys.maxsize)
    except BaseException as e:
        print(type(e).__name__)

CPython: `OverflowError`, status 0. Compiled: status -6, stderr
`Exception ignored while finalizing file <_io.BufferedReader name='t.bin'>: ... RuntimeError: reentrant call inside <_io.BufferedReader name='t.bin'>`
then `terminate called after throwing an instance of 'std::length_error' what(): basic_string::_M_replace_aux`.

Second program (review/s-io-os-sys-memerr, row `bread`, `read1`, `bytearray`, and `bread-n34359738368`):

    f = open("t.bin", "rb")      # a 3-byte file
    try: f.read(2**62)
    except MemoryError: print("MemoryError")
    print("survived")

CPython: `MemoryError` / `survived`. Compiled: status -6, `terminate called after throwing an instance of 'std::bad_alloc'`.

Source: runtime/prelude/_io.py `_bf_read_generic` (line 1607: `out = bytearray(n)`), `read1` (line 1936: `out = bytearray(size)`), and
`_RawIOBase.read` (line 683) allocate a zero-filled `bytearray(n)` of the requested size up front; the C++ `bytearray(n)` constructor lets
std::length_error / std::bad_alloc escape (they are not translated to MemoryError or OverflowError). CPython: Modules/_io/bufferedio.c
`_bufferedreader_read_generic` allocates `PyBytes_FromStringAndSize(NULL, n)`, whose failure is MemoryError; for n above a limit the
argument converter raises OverflowError. The C `bytes` / `str` / `list` allocations stop by name ("a bytes object of over 4 GB",
"a str of more than 2**32 bytes", "a list of more than 2**28 items"), `bytearray` does not.
Confidence: certain (reproduced, several rows). Also note the unrelated threshold: `f.read(2**33)` on a 3-byte file (CPython returns
`b'abc'` with the 16 GiB address-space limit of the runner) raises `MemoryError` compiled (review/s-io-os-sys-memerr2).

#### F4. `TextIOWrapper.read(sys.maxsize)` raises OverflowError, and `FileIO.read(sys.maxsize)` returns data, the reverse of CPython

Same idiom, other classes (review/s-io-os-sys-maxsz, rows `text` and `raw`):

    import sys
    open("t.bin", "wb").write(b"abc")
    print(open("t.bin").read(sys.maxsize))                       # text mode
    print(open("t.bin", "rb", buffering=0).read(sys.maxsize))    # raw FileIO

CPython: text `abc`; raw `OverflowError`. Compiled: text `OverflowError`; raw `b'abc'`.
(`BytesIO.read`, `StringIO.read`, `readline(sys.maxsize)` and `BufferedReader.peek(sys.maxsize)` agree.)
Confidence: certain for the difference (both sides run); the CPython rule is Modules/_io/textio.c (no allocation up front,
read-until-EOF path for a large n) against fileio.c's `PyBytes_FromStringAndSize(NULL, size)` of the requested size.

#### F3 (class sweep). The same abort in every allocation of a huge size in my area (review/s-io-os-sys-huge, 41 rows, one process per row)

Every row below is a one-liner printing the exception type; CPython answers with the named exception and the compiled program either
dies by SIGABRT (`terminate called after throwing an instance of 'std::bad_alloc'` or `'std::length_error'`) or differs in type.
M = sys.maxsize; M-sized means the CPython answer is OverflowError.

| row | CPython | compiled |
| --- | --- | --- |
| `bytearray(2**40)` | MemoryError | abort (bad_alloc) |
| `bytearray(M)` | MemoryError | abort (length_error) |
| `bytes(2**40)` | MemoryError | abort (bad_alloc) |
| `bytes(M)` | OverflowError | abort (length_error) |
| `len(bytes(2**33))` | 8589934592 (16 GiB limit) | abort (bad_alloc) |
| `os.urandom(2**40)` | MemoryError | abort (bad_alloc) |
| `os.urandom(M)` | OverflowError | abort (length_error) |
| `os.readv(fd, [bytearray(2**40)])` | MemoryError | abort (bad_alloc) |
| `os.read(fd, M)`, `os.pread(fd, M, 0)` | OverflowError | MemoryError |
| `io.BytesIO()` then `seek(2**40)`, `write(b"x")` | MemoryError | abort (bad_alloc) |
| `io.BytesIO()` then `truncate(2**40)`, `seek(2**40)`, `write(b"x")` | MemoryError | abort (bad_alloc) |
| `io.BytesIO()` then `seek(M)`, `write(b"x")` | OverflowError | abort (length_error) |
| `io.StringIO()` then `seek(2**40)`, `write("x")` | MemoryError | stop `a str of more than 2**32 bytes` (named) |
| `open("t.bin").read(2**40)` (text) | MemoryError | abort (bad_alloc), after a spurious "reentrant call" report |
| `open("t.bin","rb").read(M)`, `.read1(M)` | OverflowError | abort (length_error) |
| `open("t.bin","rb").read(2**40)` | MemoryError | abort (bad_alloc) |
| `io.BufferedReader(io.BytesIO(b"abc"), 2**40).read()` | MemoryError | abort (bad_alloc) |
| `io.BufferedReader(io.BytesIO(b"abc"), M).read()` | MemoryError | abort (length_error) |
| `io.BufferedWriter(io.BytesIO(), 2**40).write(b"x")` | MemoryError | abort (bad_alloc) |
| `"x" * 2**40`, `[0] * 2**40` | MemoryError | named stops (`a str of more than 2**32 bytes`, `a list of more than 2**28 items`) |

Agree: `os.read(fd, 2**35)`, `os.read(fd, 2**40)` (MemoryError both), `BytesIO.read(M)`, `BytesIO.truncate(2**40)`, `StringIO.seek(M)`+write,
`open(..., buffering=M)`, `readline(2**40)`, `readlines(M)`.
Classification (Q72 kinds): exotic trigger, but one fix class: where the runtime allocates for a size the program chose, catch
`std::bad_alloc` and `std::length_error` and raise MemoryError (OverflowError where CPython's size converter does) at the one place
the prelude's `bytearray(n)`/`bytes(n)` constructor and the BytesIO/BufferedReader buffers allocate.

Addendum to F1 (review/s-io-os-sys-imp, rows `static-handlers`, `try-handlers`, `dyn-handlers`, `from-handlers`, `static-fileinput`):
the closed world answers differently for two stdlib modules CPython has. `import fileinput` (not in the manifest) stops by name,
`bella: not implemented: importing 'fileinput' (the standard library: step 3b)`, exit 70, and the stop is not catchable. `import logging.handlers`
(a submodule of a package that is in the manifest) raises a catchable `ModuleNotFoundError: No module named 'logging.handlers'`, and
`from logging import handlers` raises `ImportError` with `e.name == 'logging'`. So a program that guards the import
(`try: import logging.handlers / except ImportError: fallback`) silently takes its fallback, where CPython has the module; every
other missing stdlib module stops by name. CPython for the same rows: `ok`.

### Stops on [P1] features (named stops, exit 70; not findings, listed as asked)

1. `sys.stdout.reconfigure(line_buffering=True)` (and `TextIOWrapper.reconfigure` on any wrapper). Spec section 7 lists `io` as [P1]
   with no exclusion; `reconfigure` is the usual way to set stdout's encoding or buffering. Program (review/s-io-os-sys-reconf):
   `import sys; sys.stdout.reconfigure(line_buffering=True); print("after reconfigure", sys.stdout.line_buffering)`.
   CPython: `after reconfigure True`. Compiled: status 70, `bella: not implemented: TextIOWrapper.reconfigure (_io: step 3b)`
   (runtime/prelude/_io.py line 3438).
2. The report a logging handler makes of its own failure (`logging.raiseExceptions` is True by default): any record whose message
   formatting fails, e.g. `logging.info("value %d", "not a number")`. Spec section 7 lists `logging` as [P1]. Program
   (review/s-io-os-sys-lgerr): CPython prints `--- Logging error ---`, the traceback, `Call stack:` with the caller's frames,
   `Message:` and `Arguments:` on stderr and carries on (status 0). Compiled prints the first lines up to `Call stack:` and then stops:
   `bella: not implemented: traceback.tb_frame (frame introspection: a compiled program has no frame objects of CPython's, E-02)`, status 70,
   so the program ends at its first malformed logging call. `Handler.handleError` walks `tb.tb_frame`; the build's logging adaptation
   (findCaller takes call-site information) did not cover handleError. Not in any doc (`grep -rn handleError docs/ TODO.md` is empty).
3. An uncaught exception when writing to `sys.stderr` fails (fd 2 closed, a stderr object whose `write` raises, `sys.stderr = 5`):
   compiled `bella: not implemented: the report of an exception when sys.stderr cannot be written (CPython writes the object's address and reference count to the C stream)`,
   status 70; CPython status 1 or 120 (review/s-io-os-sys-fd2 row `raise`, review/s-io-os-sys-errw). Named, address-dependent text, probably intended.
4. A class whose metaclass has `__del__` (spec section 3 Classes row, metaclasses [P1]): `bella: not implemented: a class whose metaclass 'M' has __del__ (its finaliser at the class's death)`
   (runtime/src/types.cpp line 1069; TODO.md line 573 knows it).
5. Large allocations that stop by name, where CPython raises MemoryError (spec section 8: "Allocation failure raises MemoryError where the runtime can detect it"):
   `"x" * 2**40` (`a str of more than 2**32 bytes`), `[0] * 2**40` (`a list of more than 2**28 items`), `b"x" * 2**62` (`a bytes object of over 4 GB`).
6. Not P1 and agreeing with the spec (only to show where they surface): `os.popen`, `os.spawn*` (stop names `subprocess.Popen` / `os.fork`), `os.fork`, creating a thread,
   `Path.as_uri`, `sys.settrace`, `sys.getrefcount`, `sys._getframe`, `gc.is_tracked`, `gc.freeze`, `sys.path_hooks`, import of a file added to `sys.path` at run time,
   `import array`/`pickle`/`fileinput`, `memoryview.cast` to a multi-octet format, `exit`/`quit` (NameError, spec section 3 Builtins row).

### What I checked and found to agree (about 1,500 observations in 33 programs, run with runner r51_both.py)

io: `open` in every mode (r, w, a, x, +, b, t; buffering 0, 1, n, -n; invalid combinations and their ValueErrors); newline translation on read and write for
None, "", "\n", "\r", "\r\n" including a "\r\n" split across the 8192-byte chunk boundary, readline/readlines/iteration/hints, `write` return values,
`tell()` after iteration (OSError), seek/tell cookies for utf-8, utf-16, utf-32, utf-8-sig and in the middle of chunks, `errors=` handlers on read and write,
BOM handling, partial writes on encoding errors, line buffering and flush points (size of the file on disk after each write), operations on closed files and
wrong-mode operations (exception types and the UnsupportedOperation hierarchy), `FileIO`, `BufferedReader/Writer/Random/RWPair` (peek, read1, readinto, detach,
raw readers returning None / negative / too large), `RawIOBase` and `IOBase` subclasses, `StringIO` and `BytesIO` (newline modes, seek/truncate/overwrite/getbuffer
export errors, `__getstate__`, copy), `TextIOWrapper` over BytesIO/StringIO/BufferedReader (detach, close, write_through, line_buffering, tell with pending data),
`IncrementalNewlineDecoder`, reprs of every io class, attribute setting and `dir()` of io objects, special files (/dev/null, /dev/zero, /proc, /dev/full,
sparse files of 2**40 bytes, huge seek offsets), non-blocking pipes (`BlockingIOError.characters_written`), EPIPE, `print` (sep, end, file, flush; unwritable and
missing `flush`), `input()` against replaced stdin including every failure type.
os, os.path, shutil, pathlib, tempfile, glob, fnmatch: makedirs/mkdir/rename/replace/remove/rmdir/removedirs with every error errno and filename/filename2, stat and
its tuple/field behaviour, lstat and symlink loops, walk/fwalk/scandir (also over a descriptor, bytes paths, followlinks, onerror), `dir_fd` forms, listdir order
(unsorted, in readdir order, on a directory of 60 files and after rename), glob and pathlib glob/rglob/walk (hidden files, recursive, case_sensitive, escapes), the
whole of `os.path` including errors, `os.fspath` and PathLike, `os.environ`/`environb`/`putenv`/`unsetenv` (non-ASCII, surrogates, NUL, `=`), `os.system` environment and
exit codes, file names with newlines/tabs/surrogates/invalid UTF-8/255 bytes and ENAMETOOLONG, directory trees 120 and 300 deep, `shutil.copy*`, `copytree`
(ignore, symlinks, dirs_exist_ok), `move`, `rmtree` (onerror, onexc, symlink), `which`, `disk_usage`, `tempfile` (all classes, deletion, bytes prefixes, naming),
pathlib pure and concrete operations (parents, relative_to, with_*, match/full_match, copy/move, symlinks, errors), pread/pwrite/readv/writev/sendfile/copy_file_range,
dup/dup2/pipes/openpty/isatty/terminal size, xattr, fallocate, locks, ids, kill/waitpid errors. (`shutil.get_archive_formats()` lists 3 instead of 6: D-20.)
sys: argv (also non-ASCII), exit with int/str/None/object/float/tuple/bytes/big/negative/256, SystemExit inside finally/`__del__`/atexit, uncaught exception exit status
(1, -2 for KeyboardInterrupt, 120 when flushing fails), excepthook/unraisablehook and failures inside them, stdout/stderr replaced/closed/None/deleted/bad objects at
exit, `os._exit`, the interleaving of stdout and stderr in one pipe (print, write, os.write, flush, atexit, `__del__`, uncaught exception, warnings),
`sys.flags`, `maxsize`, `byteorder`, `intern`, `getrecursionlimit`/`setrecursionlimit` (limits and depths), `sys.modules` manipulation (inject, None, del and re-import),
`sys.path` read, `exc_info`, `displayhook`, int max str digits, stdio attributes (encoding, errors, line_buffering, fileno). (`sys.implementation.name` is "bella": D-16.)
atexit: order, arguments, unregister (also by equality), exception in a callback, SystemExit in a callback, registering inside a callback, `_clear`, `_run_exitfuncs`.
weakref/gc/finalisers: ref (callbacks and their order, identity, hash/eq, dead refs, subclasses, slots), proxy (all dunders, callbacks, dead), WeakMethod,
WeakValueDictionary/WeakKeyDictionary/WeakSet (mutation while iterating, equal keys), finalize (atexit flag, detach, peek, exceptions), `__del__` order for lists, dicts,
tuples, locals, rebinding, exceptions with tracebacks, generators, attributes, resurrection, cycles with weakrefs and callbacks, exit-time order of finalize/atexit/`__del__`
of module globals, gc API (enable/disable/thresholds/callbacks/collect generations/garbage).
signal: handlers (frame argument, raising, nested, re-registering, SIG_IGN, SIG_DFL, getsignal, bad arguments), raise_signal, os.kill to self and from a background shell
during `time.sleep`, blocking `os.read`, file `read`, `input()` (handler runs, handler raises, EINTR retries), pthread_sigmask, sigpending/sigwait/sigtimedwait,
set_wakeup_fd, alarm/setitimer/pause, SIGINT/SIGTERM default dispositions and exit statuses, SIGPIPE ignored at start.
argparse: 36 argument vectors against a parser with every action kind, subparsers (aliases, required, help of each level), groups, mutually exclusive groups,
formatter classes, `FileType`, `fromfile_prefix_chars`, prefix_chars, `allow_abbrev`, `exit_on_error=False`, `deprecated`, `suggest_on_error`, error and help text
and exit status 2 on stderr. (`prog` defaults to the binary's name: not comparable.)
logging: levels and names, hierarchy and propagation, handler levels, filters (also record-returning), formatter fields, the three styles, exceptions and stack_info,
`findCaller` and `stacklevel` through functions, methods, class bodies, lambdas, generators, comprehensions, decorators and adapters, `basicConfig(force=...)`,
`lastResort`, `LoggerAdapter` (merge_extra), `disable`, `captureWarnings`, `FileHandler`, record factories, `shutdown`, `raiseExceptions=False`.
