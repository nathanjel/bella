# S53 · An independent read of `async with` and `async for` by four readers

2026-12-25. Four Sonnet readers, each with one lens, read the step (cases C-3-130 and C-3-131) after its two codex
reviews (A141, A145) and their repairs, before it was published. They were asked for what the reviews' generated sweeps
do not reach: compositions. Each wrote small programs aimed at a named suspicion in the code and ran them under CPython
3.15.2; a second reader per lens ran each program twice more, dropped what broke the rules for a program (the text of a
built-in exception, an address, a cycle, a dependence on the order of the exit) or repeated a kept row, and predicted
the compiled result from the code. The readers built nothing; the integrator built every kept program with the step's
tree and compared it with CPython's output.

| Lens | What it composes | Programs kept |
| --- | --- | --- |
| nesting | the two statements inside `try`, `finally` and loops, left by `return`, `break` and `continue` through exits that suspend; several managers in one statement; targets that fail | 9 |
| driving | `send`, `throw` and `close` on a coroutine suspended in an enter, an exit or a turn | 11 |
| protocol | missing methods and descriptors of other kinds; what a turn may return; constructs that must still stop by name | 7 |
| lifetimes | when the manager, the saved exit, the value and the iterator die; the ordinary `with`, whose expansion the step rewrote | 11 |

## Results

Of 38 programs, 23 printed what CPython prints. Two stopped by name as they should (an asynchronous comprehension; an
`await` in an asynchronous generator). The other thirteen show three things, none of them the step's: ten the first, one the second, two the third.

**1. The saved exit is let go of under an exception still handled (ten programs).** When an exception goes on out of
either form of `with` (its exit declined it; or the exit, the await of its result or the truth test of that result
raised), CPython's stack still holds the saved exit, and through it usually the manager, while the handler ends; the
unwinding drops it when no exception of the statement is handled any more. A compiled program lets it go while an
exception of the statement is still the one handled: a finaliser that asks `sys.exception()` finds the exception
handled before, or none, under CPython, and the statement's exception compiled. Where the exit declined the exception
this is the third moment of the registered difference D-65 (decided 2026-12-24), which the readers were not told of;
`async with` shares the ordinary statement's expansion and so the moment (three of the programs use no `async`). No
change. Two of the programs (`lifetimes/c01`, `lifetimes/c08`) show the same release after the truth test of the
exit's result, or the await of it, raised: D-65's words name a declined exception only, and whether they take this in
is a question for the author. A smaller program that shows the declined case:

```python
import sys

class D:
    def __init__(self, n): self.n = n
    def __del__(self): print("drop", self.n, type(sys.exception()).__name__)

class Call(D):
    def __call__(self, t, v, tb):
        print("exit", self.n, type(sys.exception()).__name__)
        return False

class Desc:
    def __get__(self, o, c): return Call(o.n)

class M:
    __exit__ = Desc()
    def __init__(self, n): self.n = n
    def __enter__(self): pass
    def __del__(self): print("drop M", self.n, type(sys.exception()).__name__)

def run():
    try:
        with M("a"):
            raise ValueError
    except ValueError:
        print("caught", type(sys.exception()).__name__)
    print("end")

run()
```

CPython prints `drop a NoneType` as its third line; the compiled program prints `drop a ValueError`.

**2. `sys.exc_info()` reads the traceback through the attribute (one program).** An exception class with a property
named `__traceback__`: CPython's `sys.exc_info()` gives the exception's own traceback; the compiled program called the
property. Repaired with the step. The reader's program also prints from finalisers at D-65's moment, so a smaller one is kept
in its place (`pipeline/tests/async_statements/exc_info.txt`: a handler, a generator's handler and a manager's exit ask
`sys.exc_info()` for such an exception), on the three legs.

**3. The asynchronous generator's stand-in (two programs).** An `async def` with a `yield` that is never reached makes
an asynchronous generator already, before the step that builds them. Two answers of that stand-in are wrong. Left to
the asynchronous generator's step, which starts with them.

A StopAsyncIteration that leaks out of the body is not turned into RuntimeError:

```python
def run(c):
    try:
        c.send(None)
    except StopIteration as e:
        print("returned", e.value)
    except BaseException as e:
        print(type(e).__name__, type(e.__cause__).__name__, type(e.__context__).__name__)


def wrap(x):
    print(type(x).__name__)


async def stopper(exc):
    if exc is not None:
        raise exc
    return
    yield


for kind in (StopAsyncIteration, StopIteration, KeyError, None):
    print("direct", kind.__name__ if kind else None)
    a = stopper(kind() if kind else None).__anext__()
    try:
        a.send(None)
    except BaseException as e:
        print(type(e).__name__, type(e.__cause__).__name__, type(e.__context__).__name__)
    del a


async def outer(kind):
    try:
        await stopper(kind()).__anext__()
    except RuntimeError as e:
        print("runtime", type(e.__cause__).__name__)
    except StopAsyncIteration:
        print("end")
    return 1


for kind in (StopAsyncIteration, StopIteration, KeyError):
    print("awaited", kind.__name__)
    run(outer(kind))
```

CPython prints:

```
direct StopAsyncIteration
RuntimeError StopAsyncIteration StopAsyncIteration
direct StopIteration
RuntimeError StopIteration StopIteration
direct KeyError
KeyError NoneType NoneType
direct None
StopAsyncIteration NoneType NoneType
awaited StopAsyncIteration
runtime StopAsyncIteration
returned 1
awaited StopIteration
runtime StopIteration
returned 1
awaited KeyError
KeyError NoneType NoneType
```

The compiled program prints:

```
direct StopAsyncIteration
StopAsyncIteration NoneType NoneType
direct StopIteration
RuntimeError StopIteration StopIteration
direct KeyError
KeyError NoneType NoneType
direct None
StopAsyncIteration NoneType NoneType
awaited StopAsyncIteration
TypeError NoneType NoneType
awaited StopIteration
TypeError NoneType NoneType
awaited KeyError
TypeError NoneType NoneType
```

The object `__anext__()` returns cannot be awaited:

```python
async def nothing():
    return
    yield


class Wrap:
    def __init__(self):
        self.agen = nothing()

    def __aiter__(self):
        return self

    def __anext__(self):
        print("turn")
        return self.agen.__anext__()


class M:
    def __aenter__(self):
        return nothing().__anext__()

    def __aexit__(self, *args):
        print("exit", args[0].__name__ if args[0] else None)
        return nothing().__anext__()


async def loop():
    async for x in Wrap():
        print("item", x)
    else:
        print("else")
    return "done"


async def manage():
    async with M():
        print("body")


async def plain():
    try:
        await nothing().__anext__()
    except StopAsyncIteration:
        print("stopped")
    return "plain"


for fn in (loop, manage, plain):
    try:
        fn().send(None)
    except StopIteration as e:
        print("returned", e.value)
    except BaseException as e:
        print(type(e).__name__, type(e.__cause__).__name__, type(e.__context__).__name__)
```

CPython prints:

```
turn
else
returned done
StopAsyncIteration NoneType NoneType
stopped
returned plain
```

The compiled program prints:

```
turn
TypeError TypeError TypeError
TypeError NoneType NoneType
TypeError NoneType NoneType
```

## The evaluators on the ten programs

On the programs without `async` the second evaluator agrees with CPython, as the review log's RL-1407 left it: it is
the level that is exact about lifetimes, and D-65 is the compiled program's. The first evaluator differs from CPython
on all ten: on seven of them, and on the smaller program, it drops in CPython's order and only the exception a
finaliser finds differs; on `nesting/c02`, `lifetimes/c08` and `lifetimes/c09` it also keeps objects longer (its
frames hold them), which is its known limit (RL-1417).
