# clause: C-6-27
# spec: section 6 (built-in types: memoryview)
# status: P1
# source: the author's decisions of 2026-11-24 (Question 40: B) and 2026-11-28 (Question 62: A; RL-994); Objects/memoryobject.c
#         (memoryview_hex_impl, memoryview_count_impl, memoryview_index_impl, memoryview_toreadonly_impl, memoryview_cast_impl,
#         cast_to_1D, cast_to_ND, memory_ass_sub, copy_single, equiv_structure, unpack_single, pack_single, memory_richcompare,
#         memory_hash), Python/pystrhex.c (_Py_strhex_impl)
"""What a one-dimensional view of octets does of its own: `hex` with a separator and bytes per separator, `count`, `index`,
`toreadonly`, `cast` to a one-byte format (`B`, `b`, `c`, with or without `@`, and a shape of one dimension), the items
and comparisons each of those formats has, and assignment to a slice of a view of a bytearray: lengths that differ, or
formats, are a ValueError, a read-only view a TypeError, and the octets assigned are read before any is written."""
import struct  # noqa: F401  -- CPython imports struct to compare views of different formats; a compiled program has it if it imports it
from collections.abc import Callable


View = memoryview[int] | memoryview[bytes]


def CAST(m: View, *args: object, **kwds: object) -> View:  # noqa: N802  -- the calls made wrong on purpose
    made: View = m.cast(*args, **kwds)  # type: ignore[call-overload]
    return made


def PUT(m: View, key: object, value: object) -> None:  # noqa: N802
    m[key] = value  # type: ignore[call-overload]


def DELETE(m: View, key: object) -> None:  # noqa: N802
    del m[key]  # type: ignore[union-attr]


def equal(a: object, b: object) -> bool:
    return a == b


def tried(make: Callable[[], object]) -> str:
    try:
        return repr(make())
    except (TypeError, ValueError, IndexError, BufferError, OverflowError, NotImplementedError) as error:
        return type(error).__name__


def released() -> memoryview:
    gone = memoryview(b"abc")
    gone.release()
    return gone


# ---- hex --------------------------------------------------------------------------------------------------------------
value = memoryview(b"\xb9\x01\xef\x10")
print("hex:", value.hex(), value.hex(":"), value.hex(":", 2), value.hex(":", -2), value.hex(b"-", 3), value.hex(sep="_"),
      value.hex(" ", bytes_per_sep=1), value.hex(":", 0), value.hex(":", 9), memoryview(b"").hex(":"), value[::2].hex("|"),
      value[::-1].hex(), value[1:3].hex())
print("hex refused:", tried(lambda: value.hex("ab")), tried(lambda: value.hex("")), tried(lambda: value.hex(5)),  # type: ignore[arg-type]
      tried(lambda: value.hex("\xe9")), tried(lambda: value.hex(":", "2")), tried(lambda: value.hex(":", 2.0)),  # type: ignore[arg-type]
      tried(lambda: value.hex(":", 1 << 40)), tried(lambda: value.hex(":", 1, 2)), tried(lambda: value.hex(other=1)),  # type: ignore[call-arg]
      tried(lambda: released().hex()), tried(lambda: released().hex(5)))  # type: ignore[arg-type]


class Index:
    def __init__(self, n: int) -> None:
        self.n = n

    def __index__(self) -> int:
        return self.n


# ---- count and index ------------------------------------------------------------------------------------------------------
letters = memoryview(b"abcabca")
print("count:", letters.count(97), letters.count(98.0), letters.count(b"a"), letters.count(True), letters.count(300),
      letters[::2].count(97), memoryview(b"").count(0), tried(lambda: letters.count()), tried(lambda: released().count(1)))  # type: ignore[call-arg]
print("index:", letters.index(97), letters.index(98), letters.index(97, 1), letters.index(97, -2), letters.index(99, 0, 3),
      letters.index(98, Index(2)), letters.index(97, -100, 100), letters.index(97, 5, 2 ** 70), letters[::-1].index(98),
      tried(lambda: letters.index(100)), tried(lambda: letters.index(97, 1, 3)), tried(lambda: letters.index(97, None)),  # type: ignore[arg-type]
      tried(lambda: letters.index(97, 1.0)), tried(lambda: letters.index()), tried(lambda: released().index(1)))  # type: ignore[arg-type, call-arg]


class Equal:
    """Equal to the octet it was made with; counts how often it was asked."""

    asked = 0

    def __init__(self, octet: int) -> None:
        self.octet = octet

    def __eq__(self, other: object) -> bool:
        Equal.asked += 1
        return other == self.octet

    __hash__ = None  # type: ignore[assignment]


print("asked:", letters.count(Equal(99)), Equal.asked, letters.index(Equal(99)), Equal.asked)

# ---- toreadonly -----------------------------------------------------------------------------------------------------------
octets = bytearray(b"abcd")
writable = memoryview(octets)
frozen = writable.toreadonly()
print("toreadonly:", frozen.readonly, writable.readonly, frozen is not writable, frozen.obj is octets, frozen.tobytes(),
      tried(lambda: PUT(frozen, 0, 65)), tried(lambda: hash(frozen)), memoryview(b"ab").toreadonly().readonly,
      hash(memoryview(b"ab").toreadonly()) == hash(b"ab"), frozen[1:3].readonly, memoryview(frozen).readonly)
writable[0] = 65
frozen.release()
print("after:", octets, writable.tobytes(), tried(lambda: frozen.tobytes()), tried(lambda: octets.append(1)),
      tried(lambda: released().toreadonly()), tried(lambda: writable.toreadonly(1)))  # type: ignore[call-arg]
writable.release()

# ---- cast -----------------------------------------------------------------------------------------------------------------
source = memoryview(b"a\xff\x01z")
signed = source.cast("b")
chars = source.cast("c")
at = source.cast("@B")


def facts(m: View) -> str:
    return " ".join([m.format, str(m.itemsize), str(len(m)), str(m.shape), str(m.strides), str(m.readonly), str(m.tolist())])


print("cast:", facts(signed), "|", facts(chars), "|", facts(at), "|", facts(CAST(source, "B", [4])), "|",
      facts(CAST(source, "B", shape=(4,))), "|", facts(CAST(chars, "b")), "|", facts(memoryview(b"").cast("c")))
print("items:", signed[1], signed[-1], chars[0], chars[1:3].tolist(), list(chars), list(signed), at[1], chars[::-1].tobytes(),
      signed.obj is source.obj, chars.count(b"a"), chars.index(b"z"), signed.count(-1), signed.index(1), chars.hex())
print("cast refused:", tried(lambda: CAST(source[::2], "B")), tried(lambda: CAST(source, "x")), tried(lambda: CAST(source, "<B")),
      tried(lambda: CAST(source, "BB")), tried(lambda: CAST(source, b"B")), tried(lambda: CAST(source, "")),
      tried(lambda: CAST(source, "B", [5])), tried(lambda: CAST(source, "B", "ab")), tried(lambda: CAST(source, "B", [4.0])),
      tried(lambda: CAST(source, "B", [0])), tried(lambda: CAST(source, "B", [-4])), tried(lambda: CAST(memoryview(b""), "B", [1])),
      tried(lambda: CAST(released(), "B")), tried(lambda: CAST(source, )), tried(lambda: CAST(source, "B", [4], 1)),
      tried(lambda: CAST(source, format="c").format), tried(lambda: CAST(source, "\xe9")))
print("equal:", equal(signed, source), equal(chars, source), chars == CAST(source, "c"), signed == memoryview(b"a\xff\x01z").cast("b"),
      equal(memoryview(b"az").cast("b"), b"az"), equal(at, source), equal(at, b"a\xff\x01z"), chars == chars, not equal(signed, source),
      equal(memoryview(b"\x80").cast("b"), memoryview(b"\x80").cast("c")), equal(memoryview(b"ab").cast("c"), [b"a", b"b"]))
print("hash:", hash(chars) == hash(b"a\xff\x01z"), hash(signed) == hash(b"a\xff\x01z"), hash(at) == hash(source))

target = bytearray(b"abcd")
typed = memoryview(target).cast("b")
typed[0] = -2
typed[1] = 127
letters_of = memoryview(target).cast("c")
letters_of[2] = b"Z"
print("written:", target, tried(lambda: PUT(typed, 0, 128)), tried(lambda: PUT(typed, 0, -129)),
      tried(lambda: PUT(typed, 0, "a")), tried(lambda: PUT(typed, 0, 1.0)), tried(lambda: PUT(typed, 0, 1 << 70)),
      tried(lambda: PUT(letters_of, 0, 97)), tried(lambda: PUT(letters_of, 0, b"ab")),
      tried(lambda: PUT(letters_of, 0, bytearray(b"a"))), tried(lambda: PUT(letters_of, 0, b"")), target)
typed.release()
letters_of.release()

# ---- assignment to a slice ------------------------------------------------------------------------------------------------
data = bytearray(b"abcdefgh")
view = memoryview(data)
view[1:3] = b"XY"
view[::3] = bytearray(b"123")
view[6:8] = memoryview(b"QRST")[1:3]
view[2:2] = b""
print("slices:", data)
view[1:4] = view[0:3]
print("overlap:", data)
view[::-1] = b"hgfedcba"
view[0:4] = memoryview(b"z1z2z3z4")[::2]
print("reversed:", data, view.tobytes())
print("slices refused:", tried(lambda: PUT(view, slice(1, 3), b"X")), tried(lambda: PUT(view, slice(1, 3), b"XYZ")),
      tried(lambda: PUT(view, slice(1, 3), 5)), tried(lambda: PUT(view, slice(0, 1), "a")),
      tried(lambda: PUT(view, slice(0, 2), memoryview(b"ab").cast("c"))),
      tried(lambda: PUT(view, slice(0, 2, 0), b"ab")), tried(lambda: PUT(view, slice("a", 2), 5)),
      tried(lambda: PUT(memoryview(b"abc"), slice(0, 1), b"z")), tried(lambda: DELETE(view, slice(0, 1))),
      tried(lambda: PUT(view, slice(0, 2), view.toreadonly()[0:2])), data)
cview = memoryview(data).cast("c")
cview[0:2] = memoryview(b"QQ").cast("c")
cview[2:4] = memoryview(b"WW").cast("@c")
print("formats alike:", data, tried(lambda: PUT(cview, slice(0, 2), b"ab")))
cview.release()


class Releasing:
    """A slice bound that releases the view it is converted for."""

    def __init__(self, view: memoryview, n: int) -> None:
        self.view = view
        self.n = n

    def __index__(self) -> int:
        self.view.release()
        return self.n


last = memoryview(bytearray(b"abcd"))
print("released by a bound:", tried(lambda: PUT(last, slice(Releasing(last, 0), 2), b"zz")), tried(lambda: last.tobytes()))

grows = bytearray(b"ab")


class Growing:
    """A slice bound that tries to change the size of the bytearray the assigned octets come from."""

    def __index__(self) -> int:
        try:
            grows.append(1)
        except BufferError:
            print("the source is held while the bounds are converted")
        return 2


holder = memoryview(bytearray(b"wxyz"))
holder[0:Growing()] = grows
print("bounds:", holder.tobytes(), grows)
