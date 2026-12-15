"""Review A61 (codex gpt-6.3-astra, `20c92f8..6ee4f05`: name stores' lines, typed bodies' specialised calls, try/except*'s
lines and release, an instance's death, the collector's walks): the findings fixed, each a program compiled and run beside
CPython.

* RL-1225 (`82d39dd`): PREP_RERAISE_STAR lets go of the original group in the handler that caught it, which the emitter
  names (a catch's PyError, or a generator's row), not one found by identity: a `finally`'s pending exception re-raised
  into a nested except* is the same object, and its row was emptied (a generator's abort)."""
from __future__ import annotations

from pipeline.tests.test_loop_regions import same_regions
from pipeline.tests.test_typed_slice import _HAVE_CXX


def test_rl_1225_the_handler_that_caught_the_original_lets_it_go() -> None:
    """The finding (a `finally` with a yield re-raises its pending exception into an except* with none) and its three
    controls; two rows holding the same object (the except* clause yields too); a generator resumed by `throw` inside the
    caller's handler of the very exception it catches, with and without a yield in the clause: the caller's exception stays
    handled. A finaliser on the exception shows where it dies."""
    if not _HAVE_CXX:
        return
    same_regions('''
        import sys
        from collections.abc import Callable, Generator, Iterator


        class Loud(ValueError):
            def __del__(self) -> None:
                print("  loud dies")


        def reraising() -> Iterator[int]:
            try:
                try:
                    raise Loud
                finally:
                    yield 1
                    try:
                        raise
                    except* ValueError:
                        pass
            except ValueError:
                yield 2


        def raising_anew() -> Iterator[int]:
            try:
                try:
                    raise Loud
                finally:
                    yield 1
                    try:
                        raise Loud
                    except* ValueError:
                        pass
            except ValueError:
                yield 2


        def plain_except() -> Iterator[int]:
            try:
                try:
                    raise Loud
                finally:
                    yield 1
                    try:
                        raise
                    except ValueError:
                        pass
            except ValueError:
                yield 2


        def two_rows() -> Iterator[int]:
            try:
                try:
                    raise Loud
                finally:
                    yield 1
                    try:
                        raise
                    except* ValueError:
                        yield 10
            except ValueError:
                yield 2


        def nested_finally() -> Iterator[int]:
            try:
                try:
                    try:
                        raise Loud
                    finally:
                        yield 1
                        try:
                            raise
                        except* ValueError:
                            pass
                finally:
                    yield 3
            except ValueError:
                yield 2


        makers: list[Callable[[], Iterator[int]]] = [reraising, raising_anew, plain_except, two_rows, nested_finally]
        for make in makers:
            print(make.__name__)
            print(" ", list(make()))
            print("  after")


        def catching() -> Generator[int]:
            while True:
                try:
                    yield 0
                except* ValueError:
                    print("  caught in the generator")


        def catching_with_a_yield() -> Generator[int]:
            try:
                yield 0
            except* ValueError:
                yield 1
            yield 2


        print("thrown")
        g = catching()
        next(g)
        try:
            raise Loud
        except ValueError as e:
            print("  gave", g.throw(e))
            print("  still handled:", sys.exception() is e)
        print("  after")
        g.close()

        print("thrown into a clause with a yield")
        h = catching_with_a_yield()
        next(h)
        try:
            raise Loud
        except ValueError as e:
            print("  gave", h.throw(e))
            print("  still handled:", sys.exception() is e)
            print("  gave", next(h))
            print("  still handled:", sys.exception() is e)
        print("  after")
        h.close()
    ''', {}, typed=frozenset())
