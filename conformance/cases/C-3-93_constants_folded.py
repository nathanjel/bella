# clause: C-3-93
# spec: section 2 (identity of equal immutable values, D-03) and section 3; Question 37: B, RL-623, RL-972, RL-978
# status: P1
# source: Python/flowgraph.c (fold_tuple_of_constants, optimize_lists_and_sets, fold_const_binop, fold_const_unaryop,
#         MAX_INT_SIZE, MAX_COLLECTION_SIZE, MAX_STR_SIZE, MAX_TOTAL_ITEMS), Python/compile.c (_PyCode_ConstantKey, the
#         merge of equal constants)
"""Constants folded as CPython's compiler folds them. A tuple of constants, an operation on constants and a unary operator on
one are made once, when the module is compiled, so each evaluation gives the same object; within the limits CPython's
optimiser keeps (an int of more than 128 bits, a str of more than 4096 characters, a collection of more than 256 items are
left to run). A NaN made that way is one object too, which decides containment, counting and the equality of containers
that hold it. Equal constants of other types stay apart (1, 1.0, True; 0.0 and -0.0). What raises is left to run."""
import math


def pair() -> tuple[int, int]:
    return (11, 22)


def also_pair() -> tuple[int, int]:
    return (11, 22)


def nested() -> tuple[tuple[int, int], tuple[int]]:
    return ((1, 2), (3,))


def folded_inside() -> tuple[int, int, int]:
    return (1, -2, 2 + 3)


def nan() -> float:
    return 1e300 * 1e300 - 1e300 * 1e300


def nan_of_inf() -> float:
    return 0.0 * 1e400


def not_folded_nan() -> float:
    return float("nan")


def small_power() -> int:
    return 2 ** 100


def big_power() -> int:
    return 2 ** 200


def short_text() -> str:
    return "ab" * 100


def long_text() -> str:
    return "ab" * 3000


def few_items() -> tuple[int, ...]:
    return (1, 2) * 100


def many_items() -> tuple[int, ...]:
    return (1, 2) * 200


def wide_literal() -> tuple[int, ...]:
    return (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31,
            32, 33, 34)


def kinds() -> tuple[int, float, bool, float, float, complex]:
    return (1, 1.0, True, 0.0, -0.0, 1 + 0j)


def unary() -> tuple[int, int, bool]:
    return (-(1 + 2), ~5, not 1)


def sliced() -> str:
    return "hello, world"[1:4]


def reversed_tuple() -> tuple[int, ...]:
    return (1, 2, 3)[::-1]


def raising() -> float:
    return 1 / 0


def raising_shift() -> int:
    return 1 << -1


def no_docstring() -> None:
    "c" * 2  # noqa: B018


class NoDocstring:
    "ef"[1:]  # noqa: B018


def check(label: str, f: object) -> None:
    try:
        a = f()  # type: ignore[operator]
        b = f()  # type: ignore[operator]
        print(label, a is b, repr(a)[:40])
    except Exception as e:
        print(label, type(e).__name__)


for label, f in [("pair", pair), ("nested", nested), ("folded inside", folded_inside), ("nan", nan), ("nan of inf", nan_of_inf),
                 ("float('nan')", not_folded_nan), ("2 ** 100", small_power), ("2 ** 200", big_power),
                 ("short text", short_text), ("long text", long_text), ("few items", few_items), ("many items", many_items),
                 ("wide literal", wide_literal), ("kinds", kinds), ("unary", unary), ("sliced", sliced), ("reversed tuple", reversed_tuple), ("1 / 0", raising),
                 ("1 << -1", raising_shift)]:
    check(label, f)

print("two functions", pair() is also_pair(), nested()[0] is nested()[0])
print("kinds apart", [type(x).__name__ for x in kinds()], math.copysign(1, kinds()[4]))
n = nan()
print("nan", nan() is nan(), [nan()].count(nan()), nan() in [nan()], len({nan(), nan()}), [nan()] == [nan()],
      (nan(),) == (nan(),), {nan(): 1}.get(nan()), [nan()].index(nan()) if nan() in [nan()] else None)
m = not_folded_nan()
print("float('nan')", m is not_folded_nan(), [m].count(not_folded_nan()), len({m, not_folded_nan()}))
print("a folded first statement is no docstring", no_docstring.__doc__, NoDocstring.__doc__)
