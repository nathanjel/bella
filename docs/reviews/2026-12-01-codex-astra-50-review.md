Codex `gpt-6.2-astra` at low reasoning effort, 2026-12-01. Verbatim. Tag A50 in the review log. Range `f31e301..0ee91e6`:
everything since review A49's range ended: queue item 6 (the inline caches wired into compiled code, Question 82) with
A49's fixes, and queue item 7 (constant folding, Question 37; an object given back, RL-973; the runtime's own sizes,
Questions 35 and 67), steps that change what programs do broadly (the author's rule of 2026-11-22). Run non-interactively
(standard input closed) in its own worktree (`bella-r50`) with a two-slot build wrapper, the prompt worded as conformance and
ordered by the steps' breadth. The session ran each of the five programs again on both sides, on the reviewed head, before
any verdict (all five reproduced), and a sixth of its own for the first finding's class (a found object of each built-in
kind a program's class can extend, and a class under a program's metaclass): the list, int, float and str rows differ too.

---

# Bella differential review, f31e301..0ee91e6

## A cached instance field hides a list-subclass descriptor after it gains __set__

```python
class D(list):
    def __get__(self, obj, owner): return "descriptor"
class A: x = D()
a = A()
a.x = "instance"
def read(): return a.x
print(read())
D.__set__ = lambda self, obj, value: None
print(read())
```

CPython 3.15.2

```text
instance
descriptor
```

Compiled

```text
instance
instance
```

Bella runtime/include/bella/object.hpp:1581 and 1791–1793 record a descriptor-class version only for Kind::Instance. D() has list storage, so its cache entry gets NO_VERSION. Line 1837 skips the descriptor-class guard and lines 1846–1850 return the warmed field even after D gains __set__. CPython Objects/object.c:1920–1933 checks the current descriptor type and invokes a data descriptor before consulting instance storage. Confidence is high.

## Repeating a key comparison makes a warmed read return the class value

```python
class A: x = "class"
class Key:
    calls = 0
    def __hash__(self): return hash("x")
    def __eq__(self, other):
        self.calls += 1
        return self.calls == 1
def read(obj): return obj.x
a = A()
print(read(a))
k = Key()
a.__dict__[k] = "instance"
print(read(a), k.calls)
```

CPython 3.15.2

```text
class
instance 1
```

Compiled

```text
class
class 2
```

Bella runtime/include/bella/object.hpp:1862 probes instance storage while validating the class-attribute entry. A successful probe discards its value and returns a cache miss. Lines 1940 and 1816 then repeat the same lookup in the generic path. CPython Objects/object.c:1967 looks up the name once and returns that result. Here the key accepts the first lookup and rejects the second. Bella returns the class attribute despite having already found the instance value. Confidence is high.

## Folding a leading string expression manufactures a docstring

```python
"a" + "b"
def f():
    "c" * 2
class C:
    "ef"[1:]
print(__doc__, f.__doc__, C.__doc__)
```

CPython 3.15.2

```text
None None None
```

Compiled

```text
ab cc f
```

At pipeline/l1/frontend.py:383 the fold replaces each expression with an ast.Constant. The docstring recognizer at line 2478 accepts that replacement in the first statement. The module, function and class all acquire visible __doc__ values. CPython Python/ast_preprocess.c:469–480 records whether the suite originally had a docstring and protects a newly constant first expression from becoming one. Confidence is high.

## BytesIO retains its contents and position after a rejected state

```python
from io import BytesIO
s = BytesIO(b'abc')
s.seek(2)
try: s.__setstate__((None, 0, None))
except TypeError: print(s.tell(), s.getvalue())
```

CPython 3.15.2

```text
0 b''
```

Compiled

```text
2 b'abc'
```

At runtime/prelude/_io.py:2698–2704 the special case for None raises before clearing the shared bytes, logical size and position. CPython Modules/_io/bytesio.c:972–977 resets the size and position before calling the write implementation, which rejects None. Both raise TypeError. The observable difference is the stream state after the exception. Confidence is high. The early None check predates the range and now also bypasses the new shared-buffer reset.

## A lone surrogate is accepted in a class name

```python
class A: pass
try:
    A.__name__ = "a\ud800"
    print(ascii(A.__name__))
except Exception as e: print(type(e).__name__, A.__name__)
try:
    B = type("b\ud800", (), {})
    print(ascii(B.__name__))
except Exception as e: print(type(e).__name__)
```

CPython 3.15.2

```text
UnicodeEncodeError A
UnicodeEncodeError
```

Compiled

```text
'a\ud800'
'b\ud800'
```

Bella runtime/src/types.cpp:900 and 1740–1742 check the stored text for NUL and accept the surrogate. Lines 1078–1083 and 1723–1728 preserve or reconstruct the given names for reading. CPython Objects/typeobject.c:1598 and 4520 require conversion to UTF-8 for tp_name on assignment and construction. That conversion fails before the new name is installed. Confidence is high. The missing validation predates the changes to name retention.

## Coverage limits

The probes that installed a custom `__getattribute__`, reassigned an instance's `__class__`, or changed a class's `__bases__` reached explicit Bella implementation stops. The comparisons below cover the rows that ran. CPython source paths above are relative to the local `cpython-3.15.2` source tree.

## Checked and found to agree

- Attribute lookup after adding a property to a base, deleting it to expose an instance value, and adding an inherited `__getattr__`. Metaclass attribute replacement by a property and deletion, module attribute replacement, classmethod-to-staticmethod replacement, and shadowing the staticmethod through the instance dictionary also agreed.
- One site reading classes created in a loop and another reading slots. The complete hook-call, ordinary descriptor-class mutation and dead-class cache cases C-3-10 through C-3-12 matched.
- Constant folding case C-3-93, including both sides of size limits, operations that raise, unary operations, signed zero, and equal values of distinct numeric types. Additional probes matched for surrogate-containing strings, bytes slices, complex arithmetic, nested tuples, tuple unpacking, defaults, lambdas, comprehensions, f-strings, future annotations, and annotationlib's STRING form. A repeated folded NaN gave the same membership, count and tuple-equality results.
- C-6-29 matched for exact ints, bool and int-subclass results, class construction and renaming with ordinary strings, and BytesIO sharing. A separate sequence retained the original bytes across a write, shrink, write beyond EOF, and mutation through a buffer view. Readlines, readinto, successful reinitialization and state restoration, and the retained snapshot after close agreed.
- C-3-94 matched for size-method presence, return types, receiver and argument errors, exceptions raised by user methods, and default handling. Separate probes covered a descriptor raising during special-method binding, staticmethod and classmethod implementations, an uninitialized Struct, and buffered streams before initialization, after initialization, after detach and after close. Comparisons concerned observable behavior and return types.
- C-9-15 and all seven programs in `pipeline/tests/review_a49/` matched, including temporary argument lifetimes, wide calls, JSON key/value release order and a class with an empty module name.
