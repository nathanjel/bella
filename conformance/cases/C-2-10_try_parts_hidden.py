# clause: C-2-10
# spec: section 2 (synchronous finalisation, in CPython's order, on leaving the parts of a try statement)
# status: P1
# source: Python/codegen.c (codegen_try_finally, codegen_try_except), Python/ceval.c (exception_unwind)
"""What is left on the value stack when a handler, its test or an else block raises."""
from collections.abc import Callable, Generator

LOG: list[str] = []


class Token:
    def __init__(self, name: str) -> None:
        self.name = name

    def __del__(self) -> None:
        LOG.append("-" + self.name)

    def __call__[T](self, obj: T) -> T:
        return obj

    def __setitem__(self, key: object, value: object) -> None:
        del self, value
        raise ValueError

    def __getitem__(self, key: object) -> int:
        return 1

    def __enter__(self) -> None:
        LOG.append("enter")

    def __exit__(self, *args: object) -> None:
        LOG.append("exit")


def fail() -> int:
    raise ValueError


def missing() -> Token:
    raise ValueError


def subject() -> object:
    return Token("subject")


def tried() -> None:
    try:
        @Token("first")
        @missing()
        def f() -> None:
            pass
    except ValueError:
        LOG.append("handler")
    finally:
        LOG.append("finally")


def otherwise() -> None:
    try:
        pass
    except TypeError:
        pass
    else:
        @Token("first")
        @Token("second")
        @missing()
        def f() -> None:
            pass
    finally:
        LOG.append("finally")


def handler() -> None:
    try:
        raise TypeError
    except TypeError:
        LOG.append("handler")
        @Token("class")
        @missing()
        class C:
            pass
    finally:
        LOG.append("finally")


def matching() -> None:
    try:
        raise TypeError
    except (Token("test"), fail(), TypeError)[2]:
        LOG.append("handler")
    finally:
        LOG.append("finally")


def guard() -> None:
    try:
        try:
            pass
        except TypeError:
            pass
        else:
            match subject():
                case Token() if fail():
                    pass
                case None:
                    pass
        finally:
            LOG.append("finally")
    except ValueError:
        LOG.append("outer handler")


def chain() -> None:
    data = Token("target")
    try:
        try:
            raise TypeError
        except TypeError:
            data[0] = data[1] = Token("value")
        finally:
            LOG.append("finally")
    finally:
        LOG.append("outer finally")
        del data


def manager() -> None:
    try:
        pass
    except TypeError:
        pass
    else:
        with Token("manager"):
            fail()
    finally:
        LOG.append("finally")


def cancelled() -> object:
    try:
        raise TypeError
    except TypeError:
        try:
            return Token("return")
        finally:
            LOG.append("inner finally")
            @Token("decorator")
            @missing()
            def f() -> None:
                pass
    finally:
        LOG.append("finally")


def augmented() -> None:
    try:
        try:
            pass
        finally:
            LOG.append("finally")
            Token("container")[Token("key")] += fail()
    except ValueError:
        LOG.append("outer handler")


def unhandled() -> None:
    try:
        pass
    except TypeError:
        pass
    else:
        @Token("unhandled")
        @missing()
        def f() -> None:
            pass


def loop() -> None:
    for _ in range(1):
        try:
            raise TypeError
        except TypeError:
            @Token("in loop")
            @missing()
            def f() -> None:
                pass
        finally:
            for _inner in range(1):
                LOG.append("break")
                break  # noqa: B012


def paused() -> Generator[int]:
    try:
        pass
    except TypeError:
        pass
    else:
        @Token("waiting")
        @((yield 1), missing())[1]
        def f() -> None:
            pass
    finally:
        LOG.append("finally")


def resume(action: str) -> None:
    stream = paused()
    next(stream)
    LOG.append(action)
    if action == "close":
        stream.close()
    elif action == "throw":
        stream.throw(ValueError)
    else:
        for _ in stream:
            LOG.append("yield")


def show(label: str, run: Callable[[], object]) -> None:
    LOG.clear()
    try:
        run()
    except ValueError:
        LOG.append("caught")
    print(label, "|", " ".join(LOG))


show("body", tried)
show("else", otherwise)
show("handler", handler)
show("test", matching)
show("match", guard)
show("assignment", chain)
show("with", manager)
show("return", cancelled)
show("augmented", augmented)
show("caller", unhandled)
show("loop", loop)
show("close", lambda: resume("close"))
show("throw", lambda: resume("throw"))
show("exhaust", lambda: resume("exhaust"))
