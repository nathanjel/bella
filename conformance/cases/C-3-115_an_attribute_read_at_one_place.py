# clause: C-3-115
# spec: section 3
# status: P1
# source: Objects/typeobject.c (the type's version, type_modified), Python/specialize.c and Python/bytecodes.c
#         (LOAD_ATTR_INSTANCE_VALUE, STORE_ATTR_INSTANCE_VALUE and their guards); review A74 (codex, 2026-12-21: its programs
#         d_sites and d_reenter, taken as they are)
"""One place that reads an attribute and one that stores it, while the class and the object change under them: a value on a
base, `__getattr__` and `__setattr__` added and removed, a property and a descriptor over the object's value, a descriptor
whose own class gains `__set__`, the value deleted and stored again, the object's dict asked for, changed, replaced and
deleted, a metaclass's property, eight classes at the one place and back, slots with and without a dict, a member under
another name, and a stored-over value whose finaliser reads and stores at the same places and changes the class."""
from typing import cast

# ruff: noqa: E302, E305, E701, Q000, B010, B009, PLC2801, E731
class Base:
    def __init__(self) -> None:
        self.x: object = 1
        self.y = 2

class Child(Base):
    pass

def read(o: Base) -> object:
    try:
        return o.x
    except AttributeError:
        return 'absent'

def write(o: Base, v: object) -> None:
    o.x = v

def pair(o: Base, v: object) -> None:
    before = read(o)
    write(o, v)
    print(before, read(o))

a = Child()
pair(a, 3)
setattr(Base, 'x', 90)
pair(a, 4)
del a.x
pair(a, 5)
def missing(self: Base, key: str) -> str:
    return 'missing/' + key
delattr(Base, 'x')
setattr(Base, '__getattr__', missing)
pair(a, 6)
del a.x
pair(a, 7)
def setter(self: Base, key: str, val: object) -> None:
    object.__setattr__(self, key, ('via', val))
setattr(Base, '__setattr__', setter)
pair(a, 8)
delattr(Base, '__setattr__')
def prop(self: Base) -> int:
    return 222
setattr(Child, 'x', property(prop))
print('property', read(a))
try:
    write(a, 9)
except AttributeError:
    print('blocked')
delattr(Child, 'x')
pair(a, 10)

class D:
    def __get__(self, inst: object, cls: type) -> int:
        return 333

def intercept(self: object, inst: object, value: object) -> None:
    print('intercept', value)

setattr(Base, 'x', D())
pair(a, 11)
setattr(D, '__set__', intercept)
pair(a, 12)
delattr(D, '__set__')
pair(a, 13)
delattr(Base, 'x')
delattr(Base, '__getattr__')
pair(a, 14)
del a.x
pair(a, 15)
d = vars(a)
print(list(d))
d['x'] = 16
pair(a, 17)
a.__dict__ = {'x': 18}
pair(a, 19)
print(d['x'], vars(a))
del a.__dict__
pair(a, 20)
print(vars(a))

class Meta(type):
    @property
    def x(cls) -> str:
        return 'meta'

class B(Base, metaclass=Meta):
    pass
class C(Base):
    pass
class E(Base):
    pass
class F(Base):
    pass
class G(Base):
    pass
class H(int):
    def __init__(self) -> None:
        self.x: object = 88

print('meta', read(cast(Base, B)))
objs = [Base(), Child(), B(), C(), E(), F(), G(), cast(Base, H())]
for n, b in enumerate(objs + objs[::-1]):
    pair(b, 100 + n)

class S:
    __slots__ = ('x',)
    x: int
class T(S):
    __slots__ = ('x',)

t = T()
s = cast(Base, t)
write(s, 22)
setattr(T, '__getattr__', missing)
pair(s, 23)
del s.x
pair(s, 24)
delattr(T, 'x')
pair(s, 25)
setattr(T, 'x', property(prop))
print('slot property', read(s))
setattr(T, '__slots__', ('y',))
delattr(T, 'x')
print('base slot', read(s))


# ---- a class born with its own __setattr__, at the two places plain objects have warmed (one born with __getattribute__ is
# [P2+] and stops by name where it is made)
class Guarded(Base):
    def __setattr__(self, name: str, value: object) -> None:
        object.__setattr__(self, name, ('guarded', value))

g = Guarded()
for n, o in enumerate((Base(), g, Base(), g, Base())):
    pair(o, 200 + n)
print(vars(g))


# ---- slots, a member under another name, and a finaliser that re-enters the two places
class Plain:
    def __init__(self) -> None:
        self.x: object = 0

def load(a: Plain) -> object:
    return a.x

def store(a: Plain, value: object) -> None:
    a.x = value

class Slots:
    __slots__ = ('x', 'y', '__dict__')
    x: object
    y: object

class Sub(Slots):
    __slots__ = ()

def answered(self: object, key: str) -> str:
    return 'none'

def slot_test() -> None:
    p = Sub()
    p.x = 1
    p.y = 2
    q = cast(Plain, p)
    print(load(q), load(q))
    vars(p)['x'] = 999
    print(load(q))
    setattr(Slots, '__getattr__', answered)
    print(load(q))
    del p.x
    print(load(q))
    store(q, 4)
    print(load(q))
    setattr(Sub, 'x', vars(Slots)['y'])
    print(load(q), load(q))
    store(q, 5)
    print(p.y)
    delattr(Sub, 'x')
    print(load(q))
    setattr(Sub, '__slots__', ('z',))
    print(load(q))

slot_test()
one = Plain()
two = Plain()

class Change:
    def __del__(self) -> None:
        print('drop', load(one))
        store(two, 44)
        setattr(Plain, 'x', property(read_prop))

def read_prop(self: Plain) -> int:
    return 111

store(one, 1)
print(load(one))
store(one, Change())
store(one, 88)
print(load(one), load(two))
delattr(Plain, 'x')
print(load(one), load(two))

class Key:
    def __hash__(self) -> int:
        return hash('x')
    def __eq__(self, value: object) -> bool:
        print('probe', value)
        return True

store(two, 45)
print(load(two))
setattr(two, '__dict__', {Key(): 71})
print(load(two))
store(two, 72)
print(load(two))
print(load(one))
store(one, 89)
print(load(one))
