# clause: C-6-28
# spec: section 6 (built-in types: bytes, bytearray, memoryview), section 7 (io.BytesIO)
# status: P1
# source: the author's decisions of 2026-11-24 (Question 40: B) and 2026-11-28 (Question 62: A; RL-995, RL-997);
#         Objects/typeobject.c (wrap_buffer, wrap_releasebuffer), Objects/memoryobject.c (memory_getbuf, memory_releasebuf,
#         _PyMemoryView_FromBufferProc, PyMemoryView_FromObjectAndFlags), Objects/abstract.c (PyBuffer_FillInfo),
#         Modules/_io/bytesio.c (_io_BytesIO_getbuffer_impl, bytesiobuf_getbuffer, bytesiobuf_releasebuffer, check_exports),
#         Lib/_collections_abc.py (Buffer), Lib/hashlib.py (file_digest)
"""The buffer protocol of the three types of octets, and of `io.BytesIO.getbuffer()`. `__buffer__(flags)` of a bytes, a
bytearray or a view gives a view of the same octets, refusing what the flags ask that it cannot give; a view of a view's
buffer holds that view, which cannot be released while it lasts; `__release_buffer__` releases a view of this object's
buffer and refuses any other. `collections.abc.Buffer` knows the three. A BytesIO's buffer is a view of its contents
written through in place: while one lasts the stream cannot change its size or close, and it keeps the stream alive;
`hashlib.file_digest` reads a BytesIO through it."""
import gc
import hashlib
import io
import weakref
from collections.abc import Buffer, Callable

WRITABLE, FORMAT, ND, STRIDES, C_CONTIGUOUS, F_CONTIGUOUS, ANY_CONTIGUOUS, FULL_RO = 1, 4, 8, 0x18, 0x38, 0x58, 0x98, 0x11C


def tried(make: Callable[[], object]) -> str:
    try:
        return repr(make())
    except (TypeError, ValueError, BufferError, OverflowError, SystemError) as error:
        return type(error).__name__


def facts(m: memoryview) -> str:
    return " ".join([m.format, str(len(m)), str(m.readonly), str(m.shape), str(m.strides), str(m.tolist())])


# ---- bytes and bytearray ------------------------------------------------------------------------------------------------
data = b"abc"
view = data.__buffer__(0)
print("bytes:", facts(view), view.obj is data, facts(data.__buffer__(FULL_RO)), tried(lambda: data.__buffer__(WRITABLE)),
      tried(lambda: data.__buffer__(-1)), tried(lambda: data.__buffer__(0x100)), tried(lambda: data.__buffer__(0x200)),
      tried(lambda: data.__buffer__()), tried(lambda: data.__buffer__(0, 1)), tried(lambda: data.__buffer__(flags=0)),  # type: ignore[call-arg]
      tried(lambda: data.__buffer__("0")), tried(lambda: data.__buffer__(1 << 40)), tried(lambda: data.__buffer__(1 << 70)),  # type: ignore[arg-type]
      hasattr(bytes, "__release_buffer__"), type(bytes.__dict__["__buffer__"]).__name__)

octets = bytearray(b"wxyz")
held = octets.__buffer__(WRITABLE)
held[0] = 65
print("bytearray:", facts(held), held.obj is octets, octets, tried(lambda: octets.append(1)), tried(lambda: octets.__release_buffer__()),  # type: ignore[call-arg]
      tried(lambda: octets.__release_buffer__(5)), tried(lambda: octets.__release_buffer__(memoryview(b"q"))),  # type: ignore[arg-type]
      tried(lambda: octets.__release_buffer__(view)), type(bytearray.__dict__["__release_buffer__"]).__name__)
octets.__release_buffer__(held)
octets.append(33)
print("released:", repr(held)[:17], octets, tried(lambda: octets.__release_buffer__(held)))
plain = memoryview(octets)
part = plain[1:3]
octets.__release_buffer__(part)
print("a slice released:", repr(part)[:17], plain.tobytes(), tried(lambda: octets.append(1)))
plain.release()

# ---- a view's own buffer ------------------------------------------------------------------------------------------------
outer = memoryview(b"abcdef")
inner = outer.__buffer__(0)
print("view:", facts(inner), inner.obj is outer, inner is not outer, tried(lambda: outer.release()), memoryview(inner).obj is outer,
      tried(lambda: outer.__buffer__(WRITABLE)), tried(lambda: outer[::2].__buffer__(0)), facts(outer[::2].__buffer__(STRIDES)),
      tried(lambda: outer[::2].__buffer__(C_CONTIGUOUS)), tried(lambda: outer[::2].__buffer__(F_CONTIGUOUS)),
      tried(lambda: outer[::2].__buffer__(ANY_CONTIGUOUS)), tried(lambda: outer.__buffer__(FORMAT)), facts(outer[1:2].__buffer__(0)))
print("formats:", outer.cast("c").__buffer__(0).format, outer.cast("c").__buffer__(FORMAT | ND).format, outer.cast("@b").__buffer__(-1 ^ WRITABLE).format,
      tried(lambda: outer.__release_buffer__(memoryview(b"abcdef"))), tried(lambda: outer.__release_buffer__(outer)))
outer.__release_buffer__(inner)
print("inner released:", repr(inner)[:17], tried(lambda: outer.__release_buffer__(inner)), outer.release(), repr(outer)[:17],  # type: ignore[func-returns-value]
      tried(lambda: outer.__buffer__(0)))
again = memoryview(b"xy")
kept = again.__buffer__(0)
del kept
gc.collect()
print("a buffer dropped:", again.release(), repr(again)[:17])  # type: ignore[func-returns-value]

# ---- memoryview._from_flags ---------------------------------------------------------------------------------------------
print("from flags:", facts(memoryview._from_flags(b"ab", 0)), memoryview._from_flags(bytearray(b"a"), WRITABLE).readonly,  # type: ignore[attr-defined]
      memoryview._from_flags(memoryview(b"a"), WRITABLE).readonly, tried(lambda: memoryview._from_flags(b"a", WRITABLE)),  # type: ignore[attr-defined]
      tried(lambda: memoryview._from_flags(5, 0)), tried(lambda: memoryview._from_flags(b"a")),  # type: ignore[attr-defined]
      tried(lambda: memoryview._from_flags(b"a", 1 << 40)), tried(lambda: memoryview._from_flags(b"a", 0x100)),  # type: ignore[attr-defined]
      memoryview._from_flags(object=b"q", flags=0).obj, type(memoryview.__dict__["_from_flags"]).__name__)  # type: ignore[attr-defined]

# ---- collections.abc.Buffer -----------------------------------------------------------------------------------------------
print("Buffer:", [isinstance(x, Buffer) for x in (b"", bytearray(), memoryview(b""), io.BytesIO().getbuffer(), "", 5, [])],  # type: ignore[var-annotated]
      issubclass(bytes, Buffer), issubclass(memoryview, Buffer), issubclass(str, Buffer), isinstance(io.BytesIO().getbuffer().obj, Buffer))

# ---- io.BytesIO.getbuffer -------------------------------------------------------------------------------------------------
stream = io.BytesIO(b"hello world")
stream.seek(6)
window = stream.getbuffer()
window[0] = ord("J")
window[6:11] = b"WORLD"
print("getbuffer:", facts(window), stream.getvalue(), type(window.obj).__module__, type(window.obj).__qualname__,
      stream.read(), stream.tell(), stream.seek(0), stream.read(5))
print("held:", tried(lambda: stream.write(b"x")), tried(lambda: stream.truncate(0)), tried(lambda: stream.close()),
      tried(lambda: stream.__init__(b"new")), tried(lambda: stream.writelines([b"a"])), tried(lambda: stream.__setstate__((None, 0, None))),  # type: ignore[attr-defined, misc]
      tried(lambda: type(window.obj)()), stream.closed)
second = stream.getbuffer()
third = memoryview(window.obj)
window.release()
print("two more:", tried(lambda: stream.write(b"x")), second.obj is not third.obj, third.obj is not None)
second.release()
third.release()
print("all released:", stream.write(b"!"), stream.getvalue(), stream.truncate(5), stream.getvalue())

gone = io.BytesIO(b"kept")
alive = weakref.ref(gone)
last = gone.getbuffer()
del gone
gc.collect()
print("the view keeps the stream:", alive() is not None, last.tobytes())
last.release()
gc.collect()
print("and lets it go:", alive() is None)

closed = io.BytesIO(b"x")
closed.close()
print("closed:", tried(lambda: closed.getbuffer()), facts(io.BytesIO().getbuffer()), io.BytesIO(b"ab").getbuffer() == b"ab",  # type: ignore[comparison-overlap]
      io.BytesIO(b"ab").getbuffer() == io.BytesIO(b"ab").getbuffer().obj)
print("file_digest:", hashlib.file_digest(io.BytesIO(b"abc"), "sha256").hexdigest()[:16])
