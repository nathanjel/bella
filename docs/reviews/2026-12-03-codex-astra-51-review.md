Codex `gpt-6.2-astra` at low reasoning effort, 2026-12-03. Verbatim. Tag A51 in the review log. The external review that closes
phase 1 (the final round's last step, `docs/phase1-final-round.md`), asked to look first at `0ee91e6..a5b1f65`, which no one had
reviewed (segmented stacks, the containers' `repr` in C++, the comprehension frame rule and `del`, the plain missing names, the
namespaces' order, the per-site class lookup), then at anything spec v0.78 marks \[P1\]. Run non-interactively (standard input
closed) in its own worktree (`bella-r51`, at `a5b1f65`) beside eight Sonnet reviewers (S51), with a two-slot build runner
(`r51_both.py`: one build, each row under CPython 3.15.2 and compiled). The session ran its five programs again on both sides on
the reviewed head before any verdict (all five reproduced). Probe paths (`review/codex-*`) are the worktree's.

---

# Bella phase 1 external review at a5b1f65

## Bella captures the class docstring too late for a metaclass's mro() callback

The metaclass reads the signature during class creation, then replaces the Python docstring. Both runs exited 0 with empty stderr.

~~~python
class Meta(type):
    def mro(cls):
        print(cls.__text_signature__)
        cls.__doc__ = "replacement"
        return type.mro(cls)

class A(metaclass=Meta):
    "A(x)\n--\n\noriginal"

print(A.__text_signature__)
~~~

CPython stdout

~~~
(x)
(x)
~~~

Compiled stdout

~~~
None
None
~~~

Bella calls the metaclass's mro at runtime/src/types.cpp:1125 before capturing the docstring at line 1132. The signature getter at line 1891 therefore has no saved docstring during the callback. Afterward the capture reads the replacement. CPython's Objects/typeobject.c:4879 installs tp_doc from the original namespace during type_new_set_attrs, before type readiness in type_new_impl (line 5008 onward). Its signature getter at line 2114 reads that saved tp_doc. Confidence is high.

## Rendering an instance dictionary visits an extra item when a value deletes its own attribute

~~~python
class C: pass
class Mut:
    def __repr__(self):
        del c.first
        return 'mut'
c = C()
c.first = Mut()
c.second = 2
c.third = 3
print(c.__dict__)
print(c.__dict__)
~~~

CPython stdout

~~~
{'first': mut, 'third': 3}
{'second': 2, 'third': 3}
~~~

Compiled stdout

~~~
{'first': mut, 'second': 2, 'third': 3}
{'second': 2, 'third': 3}
~~~

Both exited 0 with empty stderr. Bella walks the physical entries at runtime/src/repr.cpp:103 and skips empty slots. Deleting first leaves the following entry available at the next index. CPython's Objects/dictobject.c:3672 calls _PyDict_Next. For a split instance dictionary it indexes the current insertion order at lines 3158–3164. After deletion, second moves to position zero and third occupies the next position. The second print shows the same final state. Confidence is high.

## A missing attribute loses the str subclass in AttributeError.name

~~~python
class S(str): pass
class A: pass
a = A()
s = S("missing")
for f, obj in ((object.__getattribute__, a), (super.__getattribute__, super(A, a)),
               (getattr, a), (object.__delattr__, a)):
    try:
        f(obj, s)
    except AttributeError as e:
        print(f.__name__, type(e.name).__name__, e.name is s, e.obj is obj)
~~~

CPython stdout

~~~
__getattribute__ S True True
__getattribute__ S True True
getattr S True True
__delattr__ S True True
~~~

Compiled stdout

~~~
__getattribute__ str False True
__getattribute__ str False True
getattr str False True
__delattr__ str False True
~~~

Both exited 0 with empty stderr. Bella interns the name's text before lookup at runtime/src/ops.cpp:1370 and runtime/src/super.cpp:141, and before reporting deletion failure at runtime/src/types.cpp:1653. The error receives this plain string at runtime/src/types.cpp:370. CPython's Objects/object.c:2002 and :2109 attach the supplied name itself through _PyObject_SetAttributeErrorContext (line 1283). The observable difference includes the Python type of the exception field. Confidence is high.

## Mutating the input namespace during slots iteration can prevent type() from creating a valid class

~~~python
class Name(str):
    pass

class Slots:
    def __iter__(self):
        ns["field"] = 42
        yield Name("field")

ns = {"__slots__": Slots()}
try:
    cls = type("C", (), ns)
    c = cls()
    c.field = 7
    print(ns["field"], c.field)
except ValueError as e:
    print(type(e).__name__)
~~~

CPython stdout

~~~
42 7
~~~

Compiled stdout

~~~
ValueError
~~~

Both exited 0 with empty stderr. At runtime/src/types.cpp:938 Bella copies a dictionary subclass but uses an exact input dictionary directly. After consuming the slots iterable at line 973 it checks the str-subclass slot name against that live dictionary at line 1006. CPython copies the input before consuming the iterable (Objects/typeobject.c:4960–4970) and performs PyDict_Contains on the copy at line 4336. The caller's new field therefore cannot conflict with the slot in CPython. Confidence is high.

## type() rejects `__qualname__` before running the slots iterator

~~~python
class Slots:
    def __iter__(self):
        print("reading slots")
        raise LookupError("slots")

try:
    type("A", (), {"__qualname__": 42, "__slots__": Slots()})
except Exception as e:
    print(type(e).__name__)
~~~

CPython stdout

~~~
reading slots
LookupError
~~~

Compiled stdout

~~~
TypeError
~~~

Both exited 0 with empty stderr. Bella checks the type of `__qualname__` at runtime/src/types.cpp:955 while scanning the namespace, before consuming `__slots__` at line 973. CPython first calls type_new_init (Objects/typeobject.c:5003), which consumes the iterable at line 4945. Only afterward does type_new_set_attrs validate `__qualname__` through type_new_set_ht_name at line 4875. The order changes both the callback's side effect and which exception the caller catches. Confidence is high.

## Checks that agreed

All comparisons used the checkout's r51_both.py runner and its CPython 3.15.2 reference. Each program is under `review/codex-<name>/prog.py`.

- **stackdepth and stackforms.** At limits 1,000 and 50,000, plain recursion and method recursion last entered at 998 and 49,998, starting at zero. A generator resuming and then calling that recursion reached 997 and 49,997. Lambdas, recursive comprehensions, and decorators also agreed at both limits. Recursive class bodies agreed at the default limit. I excluded the high-limit class-body comparison because it also recurses through CPython's native class-building call.
- **deephandlers.** At 50,000 levels, both counted 50,002 traceback entries in each except* subgroup and preserved the same explicit cause and implicit context. A with block observed the same exception and line. A signal handler and a finalizer both observed the active KeyError. Closing a shallow generator at depth and throwing into a generator created deep and resumed shallow produced the same exceptions and traceback length.
- **deepcallbacks.** An atexit callback descended 49,000 levels, then constructed an object, read a property, used `__getattr__`, and ran its finalizer. Both printed the same values and exited normally.
- **reprguard.** After an element raised during repr, retrying the same list, tuple, dictionary, items view, set, and frozenset succeeded. An ordinary dictionary key deleted itself during repr and its original value was still rendered. Assigning list.`__repr__` to an unrelated class raised TypeError.
- **comps and tupleguard.** Nested comprehensions, a walrus target read before assignment, an unbound free variable, class-scope lookup, repeated deletion of a cell, and deletion of a missing global agreed on exception type and .name. Nested tuple checks agreed on metaclass callbacks, short-circuiting before invalid entries, and TypeError when an invalid entry was reached.
- **names.** The tested valid and invalid range constructors and boolean slot calls, bound-method `__get__` arguments, malformed traceback constructors, and a caught traceback's `__dir__` agreed. So did type parameter reads, writes and deletes on a user class and immutable built-in types, the three operator instances' signature strings, and struct.error's module and bases.
- **shadow and nsorder.** Rebinding builtins.list, dict and int redirected explicit calls while literal construction and arithmetic retained their original types. The sampled common sys and builtins keys retained CPython's relative order, and adding a key put it last. The spec explicitly covers the absence of the site-provided builtins.exit.
- **layout.** Four base orders combining slotted and dictionary-backed classes agreed on the selected base, MRO, inherited slot storage, and availability of an instance dictionary. Two incompatible slotted branches raised TypeError.
- **compclass.** Lambdas inside nested class-body comprehensions captured the enclosing function's variable and the final iteration values. A walrus assignment survived an exception while the comprehension restored the shadowed loop variable.
- **opsig.** All three operator getter classes exposed `__text_signature__` as a getset descriptor and rejected an unrelated receiver with TypeError.
- **inspect.** The signatures of a user-written method and its bound method agreed, including positional-only and keyword-only parameters. The later built-in signature lookup reached an intended stop.
- **dynamiccalls.** Recursive keyword-only `__init__` reached the same depth at the default limit. Both runtimes invoked the replaced sys.unraisablehook and updated builtins._ after sys.displayhook. The raised-limit constructor comparison also involves CPython's native type-call path and is excluded from the findings.
- **reprwalk.** repr, str, pprint and reprlib agreed for the tested list, tuple, list subclass, deque and UserList, including elements returning a str subclass. Both rejected non-string repr results. Recursive OrderedDict, defaultdict, Counter and ChainMap gave the same representations or exception type. Clearing and extending a list during its repr produced [mut, 2, 3] on both sides.
