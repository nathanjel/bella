# clause: C-7-96
# spec: section 7 (Text and data: secrets), D-20 (D-05)
# status: P1
# source: Lib/secrets.py, Lib/random.py (SystemRandom), Lib/base64.py, Lib/hmac.py (compare_digest)
"""secrets: tokens from the operating system's randomness, so the case prints what holds of every draw, never a value: the
lengths of token_bytes and token_hex (two digits a byte), token_urlsafe's alphabet and its length for a number of bytes,
the default entropy (32 bytes) when none is given, randbelow's range and its refusal of a bound that is not positive, choice
from a sequence (and IndexError for an empty one), randbits' range, and compare_digest, which compares str with str and bytes
with bytes, a str that is not ASCII or a mixture being a TypeError. Where compare_digest comes from is D-20's (no OpenSSL)."""
import secrets
import string
from collections.abc import Callable


def attempt(thunk: Callable[[], object]) -> str:
    try:
        result = thunk()
    except Exception as exc:  # noqa: BLE001  # which exception, by class
        return type(exc).__name__
    return ascii(result)


DRAWS = 200
URLSAFE = set(string.ascii_letters + string.digits + "-_")
print("token_bytes:", type(secrets.token_bytes(16)).__name__, sorted({len(secrets.token_bytes(n)) for n in (0, 1, 16, 33)}),
      len(secrets.token_bytes()), len(secrets.token_bytes(None)))
hexes = [secrets.token_hex(8) for _ in range(DRAWS)]
print("token_hex:", {len(h) for h in hexes}, all(set(h) <= set("0123456789abcdef") for h in hexes), len(secrets.token_hex()), secrets.token_hex(0))
safe = [secrets.token_urlsafe(16) for _ in range(DRAWS)]
print("token_urlsafe:", {len(s) for s in safe}, all(set(s) <= URLSAFE for s in safe), "=" in "".join(safe), len(secrets.token_urlsafe()),
      sorted({len(secrets.token_urlsafe(n)) for n in (1, 2, 3, 4)}), secrets.token_urlsafe(0))
print("default entropy:", secrets.DEFAULT_ENTROPY)
below = {secrets.randbelow(5) for _ in range(DRAWS)}
print("randbelow:", below <= set(range(5)), secrets.randbelow(1), attempt(lambda: secrets.randbelow(0)), attempt(lambda: secrets.randbelow(-3)),
      attempt(lambda: secrets.randbelow(2.5)))  # type: ignore[arg-type]
items = ("a", "b", "c")
print("choice:", {secrets.choice(items) for _ in range(DRAWS)} <= set(items), secrets.choice("x"), attempt(lambda: secrets.choice([])))
bits = {secrets.randbits(3) for _ in range(DRAWS)}
print("randbits:", bits <= set(range(8)), secrets.randbits(0), attempt(lambda: secrets.randbits(-1)))
print("compare_digest:", secrets.compare_digest("abc", "abc"), secrets.compare_digest("abc", "abd"), secrets.compare_digest(b"ab", b"ab"),
      secrets.compare_digest(b"ab", b"abc"), secrets.compare_digest(bytearray(b"x"), b"x"), attempt(lambda: secrets.compare_digest("a", b"a")),  # type: ignore[type-var]
      attempt(lambda: secrets.compare_digest("café", "café")), attempt(lambda: secrets.compare_digest(1, 1)))  # type: ignore[call-overload]
generator = secrets.SystemRandom()
print("SystemRandom:", type(generator).__name__, type(generator).__module__, 0.0 <= generator.random() < 1.0, generator.randrange(3) in range(3),
      len(set(generator.sample(range(10), 3))) == 3, attempt(lambda: generator.seed(1)),
      attempt(lambda: generator.getstate()))
print("names:", sorted(secrets.__all__))
