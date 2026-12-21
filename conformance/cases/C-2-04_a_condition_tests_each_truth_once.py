# clause: C-2-04
# spec: section 2
# status: P1
# source: Python/codegen.c (codegen_jump_if: a condition's `and`, `or`, `not`, conditional expression and chained comparison jump
#         on each operand's truth; codegen_boolop and codegen_compare in a value's place); review A74 (codex, 2026-12-21)
"""Where an expression is a condition (of `if`, `while`, a conditional expression, a comprehension's `if`, `assert`, a `match`
guard), each operand of its `and`, `or` and chained comparison has its truth asked once, and a false one decides at once: the
operand is not asked again. Where the same expression is a value (assigned, an operand of `not` or `and` that is itself a
value), the deciding operand is the value, and a test of that value asks it again."""


class Once:
    """false at its first truth test, true from its second"""

    def __init__(self, name: str) -> None:
        self.name = name
        self.asked = 0

    def __bool__(self) -> bool:
        self.asked += 1
        print(f"  {self.name} asked {self.asked}")
        return self.asked > 1


class Left:
    def __lt__(self, other: object) -> Once:
        return Once("first comparison")


def tail(what: str = "tail") -> int:
    print(f"  {what}")
    return 5


# ---- a chained comparison as a condition: its first result asked once, the rest not evaluated
if Left() < 1 < tail():
    print("if: taken")
else:
    print("if: skipped")
turns = 0
while Left() < 1 < tail():
    turns += 1
    if turns > 1:
        break
else:
    print("while: its else")
print("while: turns", turns)
print("conditional expression:", "taken" if Left() < 1 < tail() else "skipped")
print("not in a condition:", "taken" if not Left() < 1 < tail() else "skipped")
print("comprehension:", [x for x in (1, 2) if Left() < x < tail()])
assert not (Left() < 1 < tail()), "the assert's condition"
match 3:
    case n if Left() < n < tail():
        print("guard: taken")
    case _:
        print("guard: skipped")

# ---- the same chain as a value: its first result is the value, and a test of the value asks it again
saved = Left() < 1 < tail()
print("saved:", type(saved).__name__, "true" if saved else "false")
print("operand of and:", (Left() < 1 < tail()) and "second operand")
print("operand of not:", not (Left() < 1 < tail()))

# ---- and, or, not and a conditional expression as conditions
print("and:", "taken" if Once("p") and tail() else "skipped")
print("or:", "taken" if Once("p") or Once("q") else "skipped")
print("not and:", "taken" if not (Once("p") and tail()) else "skipped")
print("and or:", "taken" if (Once("a") and tail()) or Once("b") else "skipped")
print("or and:", "taken" if (Once("a") or Once("b")) and tail("after or") else "skipped")
print("conditional as a condition:", "taken" if (Once("c") if tail("its test") else Once("d")) else "skipped")
print("and in an arm:", "taken" if ((Once("e") and tail()) if tail("its test") else Once("f")) else "skipped")
if Once("i") and tail():
    print("if and: taken")
elif Once("j") or Once("k"):
    print("elif or: taken")
else:
    print("else")
loops = 0
while Once("w") or (loops < 1 and Once("v")):
    loops += 1
    if loops > 2:
        break
print("while or: turns", loops)
print("comprehension and:", [x for x in (1, 2) if Once("n") and x])

# ---- and as values: the deciding operand, asked again by what tests it
value = Once("p") and tail()
print("value of and:", type(value).__name__, "true" if value else "false")
print("not of and:", not (Once("p") and tail()))
print("bool of or:", bool(Once("p") or Once("q")))
