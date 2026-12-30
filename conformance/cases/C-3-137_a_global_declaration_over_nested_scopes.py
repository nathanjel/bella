# clause: C-3-137
# spec: section 3 (scopes: a name a function declares global is the module's for what is nested in it)
# status: P1
# source: Python/symtable.c (analyze_name: a global declaration takes the name out of the enclosing functions' bindings)
"""A function declares a name global while a function around it has a variable of that name. What is nested in the
declaring function (a function, a lambda, a generator expression, a comprehension, a class body, a function two levels
down) reads the module's variable, not the enclosing function's, whether or not the declaring function uses the name;
a function beside it, without the declaration, reads the enclosing function's; a class body's own declaration does
not reach the methods in it; and when the module's variable is gone the nested read raises NameError, never falling
back to the enclosing function's."""
from collections.abc import Callable

level = "module"


def attempt(thunk: Callable[[], object]) -> str:
    try:
        result = thunk()
    except NameError as exc:
        return type(exc).__name__
    return ascii(result)


def outer() -> None:
    level = "outer"

    def declaring() -> None:
        global level

        def child() -> str:
            return level

        def deep() -> str:
            def inner() -> str:
                return level
            return inner()

        class Body:
            seen = level

            def method(self) -> str:
                return level

        print("the declaring function:", level)
        print("a nested function:", child())
        print("a lambda:", (lambda: level)())
        print("a generator expression:", list(level for _ in [0]))
        print("a comprehension:", [level for _ in [0]], sorted({level for _ in [0]}), {n: level for n in [0]})
        print("a class body and its method:", Body.seen, Body().method())
        print("two levels down:", deep())

    def declares_only() -> None:
        global level

        def child() -> str:
            return level

        print("declared and not used by the function itself:", child(), (lambda: level)())

    def beside() -> None:
        def child() -> str:
            return level

        print("beside it, no declaration:", level, child())

    def in_a_class() -> None:
        class Declares:
            global level
            seen = level

            def method(self) -> str:
                return level

        print("a class body declares it:", Declares.seen, Declares().method())

    def assigns() -> None:
        global level

        def child() -> None:
            global level
            level = "assigned below"

        child()
        print("a nested assignment under its own declaration:", level)

    def removed() -> None:
        global level

        def child() -> str:
            return level

        del level
        print("the module's variable removed:", attempt(child), attempt(lambda: level))
        level = "module again"
        print("and bound again:", child())

    declaring()
    declares_only()
    beside()
    in_a_class()
    assigns()
    removed()
    print("the enclosing function's own:", level)


outer()
print("the module's:", level)
