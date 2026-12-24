# clause: C-7-97
# spec: section 7 (Text and data: uuid) (D-05)
# status: P1
# source: Lib/uuid.py
"""uuid. A UUID made from hex in its forms (braces, urn: prefix, hyphens anywhere or none), bytes, little-endian bytes, its six
fields or an int, with the version stamped over the variant bits when one is given; its str, repr, hex, int, urn, bytes,
bytes_le, fields, version and variant; ordering, equality and hash by the int; immutability; the namespaces; uuid3 and uuid5
from a namespace and a name (MD5 and SHA-1), and uuid8 from its three parts, each value exact; uuid4, uuid7 and uuid1 with a
node and a clock sequence, of which only the version, the variant and what is given are the same at every run; NIL and MAX;
and what a malformed argument raises."""
import uuid
from collections.abc import Callable


def attempt(thunk: Callable[[], object]) -> str:
    try:
        result = thunk()
    except Exception as exc:  # noqa: BLE001  # which exception, by class
        return type(exc).__name__
    return ascii(result)


def show(u: uuid.UUID) -> tuple[object, ...]:
    return (str(u), repr(u), u.hex, u.int, u.urn, u.bytes, u.bytes_le, u.fields, u.version, u.variant, u.time_low, u.time_mid,
            u.time_hi_version, u.clock_seq_hi_variant, u.clock_seq_low, u.node, u.clock_seq, u.is_safe)


text = "12345678-1234-5678-1234-567812345678"
u = uuid.UUID(text)
print("from hex:", show(u))
print("hex forms:", [uuid.UUID(s) == u for s in ("{12345678-1234-5678-1234-567812345678}", "urn:uuid:" + text, text.replace("-", ""),
                                                 "1234-5678-1234-5678-1234-5678-1234-5678", text.upper())])
print("other forms:", uuid.UUID(bytes=u.bytes) == u, uuid.UUID(bytes_le=u.bytes_le) == u, uuid.UUID(fields=u.fields) == u, uuid.UUID(int=u.int) == u)
print("version stamped:", show(uuid.UUID(text, version=4)), uuid.UUID(int=0, version=1).hex)
print("ordering:", u < uuid.UUID(int=u.int + 1), u == uuid.UUID(int=u.int), u != text, hash(u) == hash(u.int), sorted([uuid.UUID(int=3), uuid.UUID(int=1)]),
      attempt(lambda: u < text))  # type: ignore[operator]
print("immutable:", attempt(lambda: setattr(u, "int", 0)), attempt(lambda: setattr(u, "other", 0)))
print("namespaces:", uuid.NAMESPACE_DNS, uuid.NAMESPACE_URL, uuid.NAMESPACE_OID, uuid.NAMESPACE_X500)
print("uuid3:", show(uuid.uuid3(uuid.NAMESPACE_DNS, "python.org")), uuid.uuid3(uuid.NAMESPACE_URL, b"bytes too"))
print("uuid5:", show(uuid.uuid5(uuid.NAMESPACE_DNS, "python.org")), uuid.uuid5(uuid.NAMESPACE_OID, "1.2.3"))
print("uuid8:", show(uuid.uuid8(0x12345678, 0x9ABC, 0xDEF0)), uuid.uuid8(1, 2, 3))
fours = [uuid.uuid4() for _ in range(50)]
print("uuid4:", {f.version for f in fours}, {f.variant for f in fours}, len(set(fours)))
sevens = [uuid.uuid7() for _ in range(50)]
print("uuid7:", {s.version for s in sevens}, {s.variant for s in sevens}, sevens == sorted(sevens), len(set(sevens)))
one = uuid.uuid1(node=0x123456789ABC, clock_seq=0x1234)
print("uuid1:", one.version, one.variant, hex(one.node), hex(one.clock_seq), type(one.time).__name__)
six = uuid.uuid6(node=0x123456789ABC, clock_seq=0x1234)
print("uuid6:", six.version, six.variant, hex(six.node), hex(six.clock_seq))
print("NIL and MAX:", show(uuid.NIL), show(uuid.MAX))
print("SafeUUID:", list(uuid.SafeUUID), uuid.SafeUUID.safe.value, uuid.UUID(int=1, is_safe=uuid.SafeUUID.safe).is_safe)
print("malformed:", attempt(lambda: uuid.UUID("12345")), attempt(lambda: uuid.UUID()), attempt(lambda: uuid.UUID(text, bytes=u.bytes)),
      attempt(lambda: uuid.UUID(bytes=b"short")), attempt(lambda: uuid.UUID(int=-1)), attempt(lambda: uuid.UUID(int=1 << 128)),
      attempt(lambda: uuid.UUID(fields=(1, 2, 3))), attempt(lambda: uuid.UUID(text, version=9)), uuid.uuid8(1 << 48, 1 << 12, 1 << 62))  # type: ignore[arg-type]
print("pickled form:", u.__getstate__(), uuid.UUID.__reduce__(u)[0].__name__ if hasattr(uuid.UUID, "__reduce__") else None)  # type: ignore[union-attr]
