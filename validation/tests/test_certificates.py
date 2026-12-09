"""Clause C-9-1 (design document, section 13): the certificate every checker must reject.

The claim "x, y in [-2^31, 2^31) make x*x + y*y safe in int64" is false at the sum
(2^62 + 2^62 = 2^63); the correct precondition is [-2^30, 2^30). A validator that accepts
the 31-bit claim is broken. Both checkers are tested; the Z3 one is skipped when z3 is not
installed (it is in the dev extras).
"""
from __future__ import annotations

from validation.certificates import (
    Add,
    Lit,
    Mod,
    Mul,
    RangeCertificate,
    Var,
    check_intervals,
    evaluate,
    interval,
    norm2_certificate,
)


def test_c_9_1_intervals_rejects_31_bits_and_accepts_30() -> None:
    bad = check_intervals(norm2_certificate(31))
    assert not bad.proved
    assert bad.witness is not None
    assert evaluate(norm2_certificate(31).expr, bad.witness) > 2**63 - 1
    assert "= 9223372036854775808" in (bad.offending or "")
    good = check_intervals(norm2_certificate(30))
    assert good.proved


def test_intermediates_are_checked_not_only_the_result() -> None:
    # (x * x) - (x * x) is always 0, but the intermediate x*x overflows for large x
    x = Var("x")
    cert = RangeCertificate(Add(Mul(x, x), Lit(0)), {"x": (-(2**40), 2**40)}, 64)
    assert not check_intervals(cert).proved
    cert2 = RangeCertificate(Mul(x, Lit(2)), {"x": (-(2**61), 2**61 - 1)}, 64)
    assert check_intervals(cert2).proved


def test_c_9_1_z3_agrees() -> None:
    try:
        import z3  # noqa: F401
    except ImportError:
        return  # pytest would skip; the plain runner just passes through
    from validation.certificates import check_z3
    assert not check_z3(norm2_certificate(31)).proved
    assert check_z3(norm2_certificate(30)).proved


def test_interval_checker_fails_closed_on_dependent_variables() -> None:
    """review 2026-11-01 (astra-low-01 #6, gemini 2.3.1): x - x is always 0, but the interval
    [-200, 200] exceeds 8 bits and no corner overflows: UNKNOWN, never a crash or a proof."""
    from validation.certificates import Outcome, Sub
    x = Var("x")
    v = check_intervals(RangeCertificate(Sub(x, x), {"x": (-100, 100)}, 8))
    assert v.outcome is Outcome.UNKNOWN and not v.proved and v.reason
    # an interior extremum: 130 - x*x on [-10, 10] overflows 8 bits only at x = 0 (and at the literal)
    w = check_intervals(RangeCertificate(Sub(Lit(130), Mul(x, x)), {"x": (-10, 10)}, 8))
    assert not w.proved


def test_z3_unknown_is_not_a_proof() -> None:
    try:
        import z3
    except ImportError:
        return
    from validation import certificates as vc
    from validation.certificates import Outcome
    original = z3.Solver.check
    z3.Solver.check = lambda self, *a: z3.unknown
    try:
        v = vc.check_z3(norm2_certificate(30))
    finally:
        z3.Solver.check = original
    assert v.outcome is Outcome.UNKNOWN and not v.proved
    x = Var("x")
    exact = vc.check_z3(RangeCertificate(vc.Sub(x, x), {"x": (-100, 100)}, 8))
    assert exact.proved                     # what intervals cannot decide, Z3 proves


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)


def test_floor_modulo_by_a_literal() -> None:
    """The integer-loop slice (2026-12-09): `i % 7` for the range loop's `i` is in [0, 6], so it fits; Python's modulo takes the
    divisor's sign; a divisor that is no nonzero literal is never proved; an intermediate past the range is still refuted."""
    i63 = {"i": (0, (1 << 62) - 1)}
    assert check_intervals(RangeCertificate(Mod(Var("i"), Lit(7)), i63, 63)).proved
    assert interval(Mod(Var("i"), Lit(7)), {"i": (-(1 << 62), 5)}) == (0, 6)          # the divisor's sign, whatever the dividend
    assert interval(Mod(Var("i"), Lit(-7)), {"i": (0, 100)}) == (-6, 0)
    small = {"i": (-100, 100)}                                                           # every subexpression fits 8 bits, i too
    assert check_intervals(RangeCertificate(Add(Mod(Var("i"), Lit(-7)), Lit(122)), small, 8)).proved      # 116..122
    over = check_intervals(RangeCertificate(Add(Mod(Var("i"), Lit(7)), Lit(122)), small, 8))            # 122..128, at i % 7 == 6
    assert not over.proved and not over.refuted   # no corner (-100, 100) reaches 6: it fails closed; check_z3 refutes it
    assert all(evaluate(Mod(Var("i"), Lit(d)), {"i": v}) == v % d for v in (-8, -7, -1, 0, 5, 13) for d in (7, -7))
    unknown = check_intervals(RangeCertificate(Mod(Var("i"), Var("d")), {"i": (0, 9), "d": (1, 3)}, 63))
    assert not unknown.proved and not unknown.refuted
    zero = check_intervals(RangeCertificate(Mod(Var("i"), Lit(0)), {"i": (0, 9)}, 63))
    assert not zero.proved
    refuted = check_intervals(RangeCertificate(Mul(Var("i"), Mod(Var("i"), Lit(7))), {"i": (0, 1 << 62)}, 63))
    assert refuted.refuted


def test_floor_modulo_z3_agrees() -> None:
    try:
        import z3  # noqa: F401, PLC0415
    except ImportError:
        return
    from validation.certificates import check_z3  # noqa: PLC0415
    small = {"i": (-100, 100)}
    assert check_z3(RangeCertificate(Mod(Var("i"), Lit(7)), {"i": (0, (1 << 62) - 1)}, 63)).proved
    assert check_z3(RangeCertificate(Add(Mod(Var("i"), Lit(-7)), Lit(122)), small, 8)).proved      # Python's sign: 116..122
    refuted = check_z3(RangeCertificate(Add(Mod(Var("i"), Lit(7)), Lit(122)), small, 8))         # 122..128
    assert refuted.refuted and refuted.witness is not None and refuted.witness["i"] % 7 == 6
    assert not check_z3(RangeCertificate(Mod(Var("i"), Var("d")), {"i": (0, 9), "d": (1, 3)}, 63)).proved
