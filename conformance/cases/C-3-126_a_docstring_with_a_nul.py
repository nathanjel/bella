# clause: C-3-126
# spec: section 3
# status: P1
# source: review A126, Objects/codeobject.c (should_intern_string), Objects/funcobject.c
"""Module\0doc"""
from collections.abc import Iterator


def only() -> None:
    "\0"


def middle() -> None:
    "a\0b"


def same() -> None:
    "a\0b"


def aa() -> None:
    "aa\0"


class Example:
    "class\0doc"

    def method(self) -> None:
        "\0method"


def outer() -> None:
    def nested() -> None:
        "é\0界\0!"

    print("nested", ascii(nested.__doc__))


def generate() -> Iterator[int]:
    "end\0"
    yield 1


print("module", ascii(__doc__))
print("class", ascii(Example.__doc__))
print("method", ascii(Example.method.__doc__))
print("only", ascii(only.__doc__))
print("middle", ascii(middle.__doc__), ascii(same.__doc__), middle.__doc__ == same.__doc__)
print("name", ascii(aa.__doc__), aa.__doc__ is aa.__name__)
outer()
print("generator", ascii(generate.__doc__), list(generate()))
