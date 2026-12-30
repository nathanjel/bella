# clause: C-3-136
# spec: section 3 (calls), section 7 (warnings)
# status: P1
# source: Python/codegen.c (codegen_ifexp, codegen_call_helper_impl), Python/_warnings.c (stacklevel)
"""A conditional argument starts on its call's line. The truth test runs on a later
line. A warning from the callee points back to the call whichever arm supplied the value."""
import warnings


def see(value: int) -> None:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        warnings.warn("called", stacklevel=2)
    print(value, caught[0].lineno - caller.__code__.co_firstlineno)


def caller(flag: bool, x: int) -> None:
    see(x if
        flag else 3)
    see(
        x if flag else 3)


caller(False, 5)
caller(True, 5)
