# clause: C-2-09
# spec: section 2 (finalisation is synchronous and in CPython's order: the values of a statement an exception ends)
# status: P1
# source: Python/codegen.c (codegen_assign's targets after UNPACK_SEQUENCE, codegen_for, codegen_try_finally,
#         codegen_try_except, codegen_comprehension's inlined cleanup), Python/bytecodes.c (UNPACK_SEQUENCE, UNPACK_EX),
#         Python/ceval.c (_PyEval_UnpackIterableStackRef; the exception table's unwinding of the value stack)
"""What an exception lets go of first. An unpacking puts its values where the first target's is uppermost, so when a later
part of the assignment raises (a target's key, a target's object, a store), the values not yet stored die from the first
on, not from the last. A `for` loop's iterator lies below everything its body makes, and dies after it. The values of an
expression that raised in a `try` statement's `else` block, in a handler or in its `finally` block die before the `finally`
block runs or the exception goes on; and a comprehension's loop variable is let go of before the exception reaches a
handler around the comprehension."""
from collections.abc import Callable, Generator, Iterator

LOG: list[str] = []


class Ending:
    """A value that says when it dies."""

    def __init__(self, name: str) -> None:
        self.name = name

    def __del__(self) -> None:
        LOG.append(f"-{self.name}")


class Holder:
    """An object whose attributes and items can be stored, or refuse to be."""
    refuses: bool

    def __init__(self, refuses: bool = False) -> None:
        object.__setattr__(self, "refuses", refuses)

    def __setattr__(self, name: str, value: object) -> None:
        if self.refuses:
            del value
            raise ValueError
        object.__setattr__(self, name, value)

    def __setitem__(self, key: object, value: object) -> None:
        if self.refuses:
            del key, value
            raise ValueError


def fails() -> int:
    raise ValueError


def made(*names: str) -> list[Ending]:
    return [Ending(name) for name in names]


def both(first: object, second: object) -> bool:
    return True


def fresh(*names: str) -> Iterator[list[Ending]]:
    """One list of new values, which nothing else holds once it is given."""
    yield made(*names)


def show(label: str, run: Callable[[], object]) -> None:
    LOG.clear()
    try:
        run()
    except ValueError:
        LOG.append("caught")
    print(label, "|", " ".join(LOG))


# ---- an unpacking whose assignment does not end ----

def a_key_raises() -> None:
    data = Holder()
    data[fails()], other = made("first", "last")


def a_later_key_raises() -> None:
    data = Holder()
    one, data[fails()], other = made("first", "second", "last")
    del one


def a_key_raises_of_four() -> None:
    data = Holder()
    data[fails()], two, three, four = made("first", "second", "third", "last")


def an_object_raises() -> None:
    holders: list[Holder] = []
    holders[fails()].name, other = made("first", "last")


def a_display_unpacked() -> None:
    data = Holder()
    data[fails()], other = [Ending("first"), Ending("last")]
    del other


def a_tuple_display_of_two() -> None:
    data = Holder()
    data[fails()], other = Ending("first"), Ending("last")
    del other


def a_tuple_display_of_three() -> None:
    data = Holder()
    data[fails()], other, more = Ending("first"), Ending("second"), Ending("last")
    del other, more


def a_tuple_display_of_four() -> None:
    data = Holder()
    data[fails()], other, more, most = Ending("first"), Ending("second"), Ending("third"), Ending("last")
    del other, more, most


def an_attribute_store_raises() -> None:
    Holder(True).name, other = made("first", "last")


def an_item_store_raises() -> None:
    Holder(True)[0], other = made("first", "last")


def a_later_store_raises() -> None:
    kept = Holder()
    kept.name, Holder(True).name, other = made("first", "second", "last")


def a_starred_target() -> None:
    data = Holder()
    data[fails()], *rest, last = made("first", "second", "third", "last")


def after_a_starred_target() -> None:
    data = Holder()
    kept = Holder()
    kept.name, *kept.rest, data[fails()] = made("first", "second", "third", "last")


def a_target_inside_a_target() -> None:
    data = Holder()
    (data[fails()], inner), outer = made("first", "second"), Ending("last")
    del inner, outer


def a_second_target_inside() -> None:
    data = Holder()
    kept = Holder()
    kept.name, (data[fails()], inner) = Ending("first"), made("second", "last")
    del inner


def a_loops_targets() -> None:
    data = Holder()
    for data[fails()], _other in fresh("first", "last"):
        pass


def a_comprehensions_targets() -> None:
    data = Holder()
    [0 for data[fails()], other in fresh("first", "last")]


def an_iterator_unpacked() -> None:
    data = Holder()
    data[fails()], other = iter(made("first", "last"))


def a_generator_unpacked() -> None:
    def source() -> Iterator[Ending]:
        yield Ending("first")
        yield Ending("last")
    data = Holder()
    data[fails()], other = source()


def unpacked_in_a_generator() -> None:
    def body() -> Iterator[int]:
        data = Holder()
        yield 1
        data[fails()], other = made("first", "last")
    for _ in body():
        pass


for name, row in (("a key raises", a_key_raises), ("a later key raises", a_later_key_raises),
                  ("a key raises, of four", a_key_raises_of_four), ("a target's object raises", an_object_raises),
                  ("a list display unpacked", a_display_unpacked), ("a tuple display of two", a_tuple_display_of_two),
                  ("a tuple display of three", a_tuple_display_of_three), ("a tuple display of four", a_tuple_display_of_four),
                  ("an attribute's store raises", an_attribute_store_raises), ("an item's store raises", an_item_store_raises),
                  ("a later store raises", a_later_store_raises), ("a starred target", a_starred_target),
                  ("after a starred target", after_a_starred_target), ("a target inside a target", a_target_inside_a_target),
                  ("a second target inside", a_second_target_inside), ("a loop's targets", a_loops_targets),
                  ("a comprehension's targets", a_comprehensions_targets), ("an iterator unpacked", an_iterator_unpacked),
                  ("a generator unpacked", a_generator_unpacked), ("unpacked in a generator", unpacked_in_a_generator)):
    show(f"unpacking: {name}", row)


# ---- a loop's iterator ----

def a_loops_iterator() -> None:
    for _item in [None, Ending("iterator")]:
        both(Ending("left"), fails())


def two_loops_iterators() -> None:
    for _item in [None, Ending("outer")]:
        for _inner in [None, Ending("inner")]:
            both(Ending("left"), fails())


def a_loops_iterator_and_a_store() -> None:
    data = Holder()
    for _item in [None, Ending("iterator")]:
        data[fails()], other = made("first", "last")


def a_loops_iterator_in_a_generator() -> None:
    def body() -> Iterator[int]:
        for _item in [None, Ending("iterator")]:
            yield 1
            both(Ending("left"), fails())
    for _ in body():
        pass


def a_while_loop() -> None:
    while both(Ending("test"), 0):
        both(Ending("left"), fails())


def a_loops_iterator_at_a_break() -> None:
    for _item in [None, Ending("iterator")]:
        LOG.append("break")
        break
    LOG.append("after")
    both(Ending("left"), fails())


show("a loop's iterator", a_loops_iterator)
show("two loops' iterators", two_loops_iterators)
show("a loop's iterator below an unpacking", a_loops_iterator_and_a_store)
show("a loop's iterator in a generator", a_loops_iterator_in_a_generator)
show("a while loop", a_while_loop)
show("a loop left by break", a_loops_iterator_at_a_break)


# ---- the blocks of a try statement ----

def in_the_else_block() -> None:
    try:
        pass
    except TypeError:
        pass
    else:
        both(Ending("left"), fails())
    finally:
        LOG.append("finally")


def in_a_handler() -> None:
    try:
        raise TypeError
    except TypeError:
        both(Ending("left"), fails())
    finally:
        LOG.append("finally")


def in_a_named_handler() -> None:
    try:
        raise TypeError
    except TypeError as e:
        both(Ending("left"), fails())
        del e
    finally:
        LOG.append("finally")


def in_a_handlers_test() -> None:
    try:
        raise TypeError
    except (both(Ending("left"), fails()), TypeError)[1]:
        pass
    finally:
        LOG.append("finally")


def in_the_body() -> None:
    try:
        both(Ending("left"), fails())
    finally:
        LOG.append("finally")


def in_the_finally_block() -> None:
    try:
        try:
            pass
        finally:
            both(Ending("left"), fails())
    finally:
        LOG.append("outer finally")


def in_a_handler_of_two() -> None:
    try:
        try:
            raise TypeError
        except TypeError:
            both(Ending("left"), fails())
    except ValueError:
        LOG.append("handled")
    LOG.append("after")


def in_the_else_block_of_two() -> None:
    try:
        try:
            pass
        except TypeError:
            pass
        else:
            both(Ending("left"), fails())
    except ValueError:
        LOG.append("handled")
    LOG.append("after")


def in_the_finally_block_of_two() -> None:
    try:
        try:
            pass
        finally:
            both(Ending("left"), fails())
    except ValueError:
        LOG.append("handled")
    LOG.append("after")


def a_return_the_finally_block_ends() -> object:
    try:
        return Ending("returned")
    finally:
        both(Ending("left"), fails())


def a_return_two_finally_blocks_see() -> object:
    try:
        try:
            return Ending("returned")
        finally:
            LOG.append("inner finally")
    finally:
        both(Ending("left"), fails())


def in_a_with_block() -> None:
    class Manager:
        def __enter__(self) -> None:
            LOG.append("enter")

        def __exit__(self, *args: object) -> None:
            LOG.append("exit")

    with Manager():
        both(Ending("left"), fails())


show("try: in the else block", in_the_else_block)
show("try: in a handler", in_a_handler)
show("try: in a named handler", in_a_named_handler)
show("try: in a handler's test", in_a_handlers_test)
show("try: in the body", in_the_body)
show("try: in the finally block", in_the_finally_block)
show("try: in a handler, handled outside", in_a_handler_of_two)
show("try: in the else block, handled outside", in_the_else_block_of_two)
show("try: in the finally block, handled outside", in_the_finally_block_of_two)
show("try: a return the finally block ends", a_return_the_finally_block_ends)
show("try: a return two finally blocks see", a_return_two_finally_blocks_see)
show("with: in the block", in_a_with_block)


# ---- a comprehension's variables ----

def a_comprehensions_condition() -> None:
    try:
        [1 for item in [Ending("item")] if both(Ending("left"), fails())]
    except ValueError:
        LOG.append("handled")
    LOG.append("after")


def a_comprehensions_element() -> None:
    try:
        [both(Ending("left"), fails()) for item in [Ending("item")]]
    except ValueError:
        LOG.append("handled")
    LOG.append("after")


def a_set_comprehension() -> None:
    try:
        {1 for item in [Ending("item")] if both(Ending("left"), fails())}
    except ValueError:
        LOG.append("handled")
    LOG.append("after")


def a_dict_comprehension() -> None:
    try:
        {item.name: both(Ending("left"), fails()) for item in [Ending("item")]}
    except ValueError:
        LOG.append("handled")
    LOG.append("after")


def a_comprehension_not_handled_here() -> None:
    [1 for item in [Ending("item")] if both(Ending("left"), fails())]


def a_comprehension_in_a_comprehension() -> None:
    try:
        [[1 for inner in [Ending("inner")] if both(Ending("left"), fails())] for outer in [Ending("outer")]]
    except ValueError:
        LOG.append("handled")
    LOG.append("after")


show("a comprehension's condition", a_comprehensions_condition)
show("a comprehension's element", a_comprehensions_element)
show("a set comprehension", a_set_comprehension)
show("a dict comprehension", a_dict_comprehension)
show("a comprehension, handled by the caller", a_comprehension_not_handled_here)
show("a comprehension in a comprehension", a_comprehension_in_a_comprehension)


# ---- the stack under a statement and under a finally block ----

def as_object(value: object) -> object:
    return value


def subject_in_two_loops() -> None:
    for _outer in [None, Ending("outer")]:
        for _inner in [None, Ending("inner")]:
            match as_object(Ending("subject")):
                case Ending() if both(Ending("guard"), fails()):
                    pass
                case None:
                    pass


def assignment_in_a_loop() -> None:
    data = Holder()
    for _item in [None, Ending("iterator")]:
        data[fails()] = data[0] = Ending("value")


def interrupted_here() -> object:
    try:
        try:
            return Ending("returned")
        finally:
            data = Holder()
            data[fails()] = data[0] = Ending("value")
    except ValueError:
        LOG.append("handled")
    return None


def caught_inside() -> object:
    try:
        return Ending("returned")
    finally:
        try:
            fails()
        except ValueError:
            LOG.append("handled")
        LOG.append("still returning")


def interrupted_in_a_generator() -> None:
    def body() -> Generator[int, None, object]:
        try:
            try:
                return Ending("returned")
            finally:
                for _item in [None, Ending("iterator")]:
                    match as_object(Ending("subject")):
                        case Ending() if both(Ending("guard"), (yield 1)):
                            pass
                        case None:
                            pass
        except ValueError:
            LOG.append("handled")
        return None

    stream = body()
    next(stream)
    try:
        stream.throw(ValueError)
    except StopIteration:
        LOG.append("stop")


show("a match in two loops", subject_in_two_loops)
show("a chained assignment in a loop", assignment_in_a_loop)
show("a return cancelled before the handler", interrupted_here)
show("a return past an inner handler", caught_inside)
show("a return cancelled by throw", interrupted_in_a_generator)
