# clause: C-7-100
# spec: section 7 (io: the buffered classes), section 6 (memoryview)
# status: P1
# source: the author's decision of 2026-11-28 (Question 62: A; RL-991, RL-993); Modules/_io/bufferedio.c
#         (_bufferedreader_raw_read, _bufferedwriter_raw_write, _io__Buffered_write_impl), Objects/memoryobject.c
#         (PyMemoryView_FromMemory, PyMemoryView_FromBuffer)
"""What a buffered stream hands a raw stream of the program's: readinto() a writable memoryview of the stream's own buffer
(or, for a large read, of the octets the program reads into), write() a read-only one of the buffer (or, for a large write,
of the octets the program wrote). Neither has an object (`obj` is None), and neither is released after the call: a view
the raw stream keeps stays usable and goes on aliasing those octets, so it shows what the stream puts there later (only
what the stream wrote is printed: the rest of its buffer is memory nothing has written)."""
import io
from collections.abc import Callable


def tried(make: Callable[[], object]) -> str:
    try:
        return repr(make())
    except (TypeError, ValueError, BufferError) as error:
        return type(error).__name__


class Source(io.RawIOBase):
    """A raw stream that fills what it is handed with letters, says what it was handed, and keeps it."""

    def __init__(self) -> None:
        self.kept: list[memoryview] = []
        self.letter = 0

    def readable(self) -> bool:
        return True

    def readinto(self, b: memoryview) -> int:  # type: ignore[override]
        self.kept.append(b)
        n = min(len(b), 3)
        for i in range(n):
            b[i] = 97 + self.letter % 26
            self.letter += 1
        print("  readinto:", type(b).__name__, len(b), b.readonly, b.obj, b.format, b.contiguous, tried(lambda: hash(b)))
        return n


class Sink(io.RawIOBase):
    """A raw stream that takes all it is handed, says what it was handed, and keeps it."""

    def __init__(self) -> None:
        self.kept: list[memoryview] = []

    def writable(self) -> bool:
        return True

    def write(self, b: memoryview) -> int:  # type: ignore[override]
        self.kept.append(b)
        print("  write:", type(b).__name__, b.tobytes(), b.readonly, b.obj, tried(lambda: b.__setitem__(0, 33)), hash(b) == hash(b.tobytes()))
        return len(b)


source = Source()
reader = io.BufferedReader(source, 8)
print("read:", reader.read(2), reader.read(4))
first = source.kept[0]
print("kept:", repr(first)[:8], first.tobytes()[:3], len(first), len(source.kept), first.obj, tried(lambda: first.release()), repr(first)[:17])
second = source.kept[1]
print("aliases the buffer:", second.tobytes()[:3], reader.read(1), second.tobytes()[:3])
target = bytearray(20)
print("a large readinto:", reader.readinto(target), target)
large = source.kept[-1]
print("into the program's:", len(large), large.readonly)
large[0] = ord("Z")
print("written through:", target[:4], tried(lambda: target.append(1)), memoryview(large).obj, large[1:3].tobytes(), large.toreadonly().readonly)
print("release:", bytearray(b"x").__release_buffer__(large), repr(large)[:8], large.cast("c")[0])  # type: ignore[func-returns-value]

sink = Sink()
writer = io.BufferedWriter(sink, 8)  # type: ignore[type-var]
writer.write(b"abc")
writer.write(b"de")
writer.flush()
flushed = sink.kept[0]
writer.write(b"XYZ")
writer.flush()
print("the buffer again:", flushed.tobytes(), sink.kept[1].tobytes(), tried(lambda: flushed.__setitem__(0, 1)))
mine = bytearray(b"0123456789abcdef")
writer.write(mine)
big = sink.kept[-1]
mine[0] = ord("#")
print("a large write:", big.tobytes()[:4], len(big), big.obj, tried(lambda: mine.append(1)))
view = memoryview(bytearray(b"ABCDEFGHIJKLMNOP"))
writer.write(view[0:10])
writer.write(memoryview(b"0123456789").toreadonly())
print("from views:", [k.tobytes() for k in sink.kept[-2:]], view.release())  # type: ignore[func-returns-value]
writer.close()
reader.close()
