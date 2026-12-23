# clause: C-7-113
# spec: section 7 (io, buffered streams)
# status: P1
# source: RL-474, RL-475, RL-478, Modules/_io/bufferedio.c
"""A raw write gives a non-size or would block. A random stream checks seekability first."""
import io


class Raw:
    def __init__(self, reply: str | None) -> None:
        self.reply = reply
        self.closed = False
        self.calls: list[str] = []

    def seekable(self) -> bool:
        self.calls.append("seekable")
        return False

    def readable(self) -> bool:
        self.calls.append("readable")
        return True

    def writable(self) -> bool:
        self.calls.append("writable")
        return True

    def tell(self) -> int:
        self.calls.append("tell")
        return 0

    def write(self, data: memoryview) -> str | None:
        self.calls.append(f"write({len(data)})")
        return self.reply

    def close(self) -> None:
        self.closed = True


def write(reply: str | None) -> None:
    raw = Raw(reply)
    stream = io.BufferedWriter(raw, 2)  # type: ignore[type-var]
    try:
        stream.write(b"abc")
    except BlockingIOError as blocked:
        print(type(blocked).__name__, blocked.args, blocked.errno, blocked.characters_written)
    except OSError as invalid:
        print(type(invalid).__name__, invalid.args, invalid.errno, type(invalid.__context__).__name__)
    print(raw.calls, stream.closed)
    raw.close()


write("bad")
random_raw = Raw(None)
try:
    io.BufferedRandom(random_raw)  # type: ignore[arg-type]
except io.UnsupportedOperation as error:
    print(type(error).__name__, error.args, random_raw.calls, random_raw.closed)
write(None)
