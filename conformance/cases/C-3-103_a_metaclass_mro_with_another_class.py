# clause: C-3-103
# spec: section 3 (D-49)
# status: P1
# source: Objects/typeobject.c (mro_internal, mro_check, type_mro_modified, _PyType_Lookup)
"""A class whose metaclass gives its MRO, with a class in it that is none of its bases: what that class has is read
through the MRO, and a change to it is seen at once, by an instance's read, a method call and the class's own read, each
at one place several times, and by a subclass, whose MRO the metaclass gives as well (CPython gives such a class no
version tag, so nothing it found is kept)."""


class X:
    v = 1

    def m(self) -> str:
        return "X.m"


class Meta(type):
    def mro(cls) -> list[type]:
        return [cls, X, object]


class C(metaclass=Meta):
    pass


class D(C):
    pass


def read(o: C) -> object:
    return getattr(o, "v")  # noqa: B009


def call(o: C) -> object:
    return o.m()  # type: ignore[attr-defined]


def class_read(c: type) -> object:
    return getattr(c, "v")  # noqa: B009


def replaced_m(self: object) -> str:
    return "replaced"


o, d = C(), D()
print([k.__name__ for k in C.__mro__], [k.__name__ for k in D.__mro__])
for _ in range(3):
    print(read(o), read(d), call(o), call(d), class_read(C), class_read(D))
X.v = 2
X.m = replaced_m  # type: ignore[method-assign]
for _ in range(2):
    print(read(o), read(d), call(o), call(d), class_read(C), class_read(D))
del X.v
print(hasattr(o, "v"), hasattr(d, "v"), hasattr(C, "v"), hasattr(D, "v"))
X.v = 3
print(read(o), class_read(D))
setattr(o, "v", 4)  # noqa: B010
print(read(o), read(d))
print("end")
