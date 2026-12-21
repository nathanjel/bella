# clause: C-2-06
# spec: section 2
# status: P1
# source: Python/codegen.c (codegen_boolop: JUMP_IF_FALSE, JUMP_IF_TRUE on each operand but the last; codegen_compare, whose
#         chain jumps by COPY, TO_BOOL, POP_JUMP_IF_FALSE), Python/flowgraph.c (optimize_basic_block: a JUMP_IF_FALSE whose
#         target is a JUMP_IF_FALSE goes on to that one's target, and one whose target is a JUMP_IF_TRUE goes past it);
#         review A75 (codex, 2026-12-21)
"""An `and` or `or` that is a value and an operand of another `and` or `or`: the operand that decided the inner one is not
asked for its truth again by the outer one, which already knows it; the inner one's last operand, which nothing asked, is asked
once by the outer. A chained comparison in that place is asked again, and so is anything else that only holds such a value (a
name, a walrus, a conditional expression, an operand of `not`)."""


class Asked:
    """says each test of its truth; its answers are given in turn, the last one from then on"""

    def __init__(self, name: str, *answers: bool) -> None:
        self.name = name
        self.answers = answers
        self.asked = 0

    def __bool__(self) -> bool:
        answer = self.answers[min(self.asked, len(self.answers) - 1)]
        self.asked += 1
        print(f"    {self.name} asked {self.asked}: {answer}")
        return answer

    def __lt__(self, other: object) -> Asked:
        print(f"    {self.name} < asked")
        return self


def name_of(value: object) -> str:
    return value.name if isinstance(value, Asked) else repr(value)


def shapes(first: bool, second: bool, third: bool, fourth: bool) -> None:
    def fresh() -> tuple[Asked, Asked, Asked, Asked]:
        return Asked("p", first), Asked("q", second), Asked("r", third), Asked("s", fourth)

    p, q, r, s = fresh()
    print("  (p and q) or r")
    value: object = (p and q) or r
    print("   ", name_of(value))
    p, q, r, s = fresh()
    print("  (p or q) and r")
    value = (p or q) and r
    print("   ", name_of(value))
    p, q, r, s = fresh()
    print("  (p and q) and r")
    value = (p and q) and r
    print("   ", name_of(value))
    p, q, r, s = fresh()
    print("  (p or q) or r")
    value = (p or q) or r
    print("   ", name_of(value))
    p, q, r, s = fresh()
    print("  p and (q or r)")
    value = p and (q or r)
    print("   ", name_of(value))
    p, q, r, s = fresh()
    print("  p or (q and r)")
    value = p or (q and r)
    print("   ", name_of(value))
    p, q, r, s = fresh()
    print("  ((p and q) or r) and s")
    value = ((p and q) or r) and s
    print("   ", name_of(value))
    p, q, r, s = fresh()
    print("  ((p or q) and r) or s")
    value = ((p or q) and r) or s
    print("   ", name_of(value))
    p, q, r, s = fresh()
    print("  (p and (q or r)) or s")
    value = (p and (q or r)) or s
    print("   ", name_of(value))
    p, q, r, s = fresh()
    print("  (p or (q and r)) and s")
    value = (p or (q and r)) and s
    print("   ", name_of(value))
    p, q, r, s = fresh()
    print("  p or (q and r) or s")
    value = p or (q and r) or s
    print("   ", name_of(value))
    p, q, r, s = fresh()
    print("  p and q or r and s")
    value = p and q or r and s
    print("   ", name_of(value))
    p, q, r, s = fresh()
    print("  (p and q or r) and (s or p)")
    value = (p and q or r) and (s or p)
    print("   ", name_of(value))


for bits in range(16):
    print(f"truths {bits & 1} {bits >> 1 & 1} {bits >> 2 & 1} {bits >> 3 & 1}")
    shapes(bool(bits & 1), bool(bits & 2), bool(bits & 4), bool(bits & 8))


# ---- a truth that changes: a second test would give another value
def changing() -> None:
    print("a truth that changes")
    p = Asked("p", False, True)
    value: object = (p and 1) or 2
    print("   ", name_of(value))
    p = Asked("p", True, False)
    value = (p or 1) and 2
    print("   ", name_of(value))
    p = Asked("p", False, True)
    q = Asked("q", True, False)
    value = ((p and 1) or q) and 3
    print("   ", name_of(value))


changing()


# ---- where the value goes makes no difference
def places() -> None:
    def given(value: object) -> str:
        return name_of(value)

    def returned(p: Asked, q: Asked, r: Asked) -> object:
        return (p and q) or r

    print("places")
    print("   ", given((Asked("p", False) and Asked("q", True)) or Asked("r", True)))
    print("   ", name_of(returned(Asked("p", True), Asked("q", False), Asked("r", True))))
    print("   ", [name_of((Asked("p", True) or Asked("q", True)) and Asked("r", False))])
    print("   ", {"key": name_of((Asked("p", False) or Asked("q", False)) or Asked("r", False))}["key"])
    held = [name_of((p and Asked("q", False)) or Asked("r", True)) for p in (Asked("p", False), Asked("p", True))]
    print("   ", held)
    print("   ", (lambda p, q, r: name_of((p and q) and r))(Asked("p", True), Asked("q", False), Asked("r", True)))


places()


# ---- what only holds such a value is asked again
def asked_again() -> None:
    print("a chained comparison in an or")
    p, q = Asked("p", False), Asked("q", True)
    value: object = (p < 1 < 2) or q
    print("   ", name_of(value))
    print("a chained comparison in an and")
    p, q = Asked("p", False), Asked("q", True)
    value = (p < 1 < 2) and q
    print("   ", name_of(value))
    print("a chained comparison, then and, then or")
    p, q, r = Asked("p", False), Asked("q", True), Asked("r", True)
    value = ((p < 1 < 2) and q) or r
    print("   ", name_of(value))
    print("a name")
    p, q, r = Asked("p", False), Asked("q", True), Asked("r", True)
    inner = p and q
    value = inner or r
    print("   ", name_of(value))
    print("a walrus")
    p, q, r = Asked("p", False), Asked("q", True), Asked("r", True)
    value = (kept := (p and q)) or r
    print("   ", name_of(value), name_of(kept))
    print("a conditional expression")
    p, q, r = Asked("p", False), Asked("q", True), Asked("r", True)
    value = ((p and q) if r else q) or r
    print("   ", name_of(value))
    print("an operand of not")
    p, q = Asked("p", False), Asked("q", True)
    value = not (p and q)
    print("   ", name_of(value))
    print("a condition")
    p, q, r = Asked("p", False), Asked("q", True), Asked("r", True)
    if (p and q) or r:
        print("    taken")
    print("a value tested afterwards")
    p, q, r = Asked("p", False), Asked("q", True), Asked("r", False)
    value = (p and q) or r
    print("    taken" if value else "    skipped")


asked_again()
