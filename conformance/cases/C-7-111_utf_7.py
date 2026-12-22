# clause: C-7-111
# spec: section 7 (Text: the codecs)
# status: P1
# source: Objects/unicodeobject.c (PyUnicode_DecodeUTF7Stateful, _PyUnicode_EncodeUTF7, utf7_category), Modules/_codecsmodule.c,
#         Lib/encodings/utf_7.py, Lib/codecs.py
"""UTF-7 (RFC 2152): ASCII as itself and everything else as base 64 of its UTF-16 between a `+` and a `-`.

Each row is one input through the codec: what it gives, or the error with the fields a UnicodeError carries (the codec's
name, where the bad part starts and ends, and the reason), or the class of any other error. The rows are every ASCII
character each way (the ones written as themselves, the ones that must be shifted, and the `+`); characters of the first
plane and above it, and lone surrogates; where a shift ends without its `-`; every way a shift sequence is malformed
(a character cut short, padding bits that are not zero, a `+` followed by what is no base 64, a byte past ASCII, a
sequence the data ends inside), under each error handler; the names the codec is found by; and the incremental decoder
fed a byte at a time, which holds a shift sequence back until it ends.
"""
import codecs
import io
from collections.abc import Callable


def outcome(run: Callable[[], object]) -> str:
    try:
        value = run()
    except (UnicodeDecodeError, UnicodeEncodeError) as e:
        return f"{type(e).__name__}({e.encoding!r}, {e.start}, {e.end}, {e.reason!r})"
    except (UnicodeError, TypeError, ValueError, LookupError) as e:
        return type(e).__name__
    return ascii(value)


def called(name: str, *args: object) -> str:
    """A function of `codecs` by its name, with whatever it is given."""
    function = getattr(codecs, name)
    return outcome(lambda: function(*args))


def encoded(text: str, errors: str = "strict") -> str:
    return outcome(lambda: text.encode("utf-7", errors))


def decoded(data: bytes, errors: str = "strict") -> str:
    return outcome(lambda: data.decode("utf-7", errors))


HANDLERS = ("strict", "ignore", "replace", "backslashreplace", "surrogateescape", "xmlcharrefreplace", "namereplace", "surrogatepass", "no such")
TEXTS = [
    "", "plain text", "a+b", "+", "++", "+-", "a-b", "~\\", "1 + 1 = 2", "Hi Mom -\u263a-!", "\u65e5\u672c\u8a9e", "\u0142", "\u0142a", "\u0142-", "\u0142+", "\u0142A",
    "\u0142/", "\u0142 ", "\u0142\u0142", "\u0142\u0142\u0142", "a\u0142b\u0142c", "\xe9\xff", "\x00", "\x00\x01\x7f", "\t\n\r ", "\x0b\x0c", "\U0001f600", "\U0001f600a",
    "\U00010000\U0010ffff", "\ud800", "\udc00", "\ud800\udc00", "\udc00\ud800", "\ud83d", "a\ud83d\u0142", "\uffff\ufffe", "!\"#$%&*;<=>@[]^_`{|}", "'(),-./:?",
    "A\u2262\u0391.", "\u20ac1,50", "x" * 20 + "\u0142" * 5 + "y",
]
ENCODED = [
    b"", b"plain", b"+-", b"a+-b", b"+AUI-", b"+AUI", b"+AUIa", b"+AUI-a", b"+AUI.", b"+AUI ", b"+AUI+", b"+AUI+-", b"+AUIBQg-", b"+AUIBQgFC-", b"+2D3eAA-", b"+2D3eAA",
    b"+2D0-", b"+2D0", b"+2D0a", b"+2D0.", b"+3gA-", b"+2D3YPQ-", b"+2D0BQg-", b"+2D3eAAFC-", b"+ZeVnLIqe-", b"+AGEAYgBj-", b"+", b"+A", b"+AU", b"+AUJ", b"+AUI=", b"+A-",
    b"+AU-", b"+AUJ-", b"+AUIA-", b"+AUIAA-", b"+AUIB-", b"+AUIBQ-", b"+!", b"+.", b"+ ", b"+\xff", b"++", b"+-+-", b"\xff", b"a\x80b", b"a\xe9", b"~\\", b"\x00\x01\x7f",
    b"+AAA-", b"+//8-", b"+//7-", b"a+AUI-b+AUI-c", b"+AUI-+AUI-", b"+AUI+AUI-", b"-", b"--", b"a-", b"+AUI--", b"+2D3", b"+2D3e", b"+2D3eA", b"Hi Mom -+Jjo--!", b"+AUI\n",
    b"+AUIx-y", b"+\n", b"+AEEAQgBD", b"+AEE",
]
HARD = [b"+AUJ-x", b"+AU-x", b"+!x", b"a\xffb", b"+2D0", b"+AUI", b"+AU", b"+A\xff", b"+AUJ\xff+!\xff"]


def encoding() -> None:
    print("-- encoding")
    for text in TEXTS:
        print(ascii(text), "|", encoded(text), "|", outcome(lambda: text.encode("utf-7").decode("utf-7") == text))  # noqa: B023  # called at once
    for code in range(128):
        text = chr(code)
        print(code, encoded(text), encoded("\u0142" + text), decoded(bytes([code])), decoded(b"+AUI" + bytes([code])), decoded(b"+" + bytes([code])))
    for handler in HANDLERS:      # the encoder never fails, so no handler is asked for, not even one that does not exist
        print(handler, "|", encoded("\ud800\u0142+", handler))


def decoding() -> None:
    print("-- decoding")
    for data in ENCODED:
        print(data, "|", decoded(data), "|", called("utf_7_decode", data), "|", called("utf_7_decode", data, None, True), "|", called("utf_7_decode", data, "replace", False))
    for handler in HANDLERS:
        print(handler, "|", " | ".join(decoded(data, handler) for data in HARD))


def looked_up(name: str) -> str:
    def look() -> object:
        info = codecs.lookup(name)
        return (info.name, info._is_text_encoding)  # noqa: SLF001  # the member is the point
    return outcome(look)


def fed(data: bytes, errors: str) -> str:
    """A decoder given the data a byte at a time: the pieces it gave, what it holds at the end, and what it gives for no more."""
    def feed() -> object:
        decoder = codecs.getincrementaldecoder("utf-7")(errors)
        parts = [decoder.decode(data[i:i + 1]) for i in range(len(data))]
        return (parts, decoder.getstate(), decoder.decode(b"", True))
    return outcome(feed)


def classes() -> None:
    print("-- the names and the classes")
    for name in ("utf-7", "utf_7", "UTF-7", "utf7", "U7", "unicode-1-1-utf-7", "unicode_1_1_utf_7", "UTF 7", "utf-7-sig", "utf_7_imap", "csUnicode11UTF7"):
        print(name, "|", looked_up(name))
    for data in (b"a+AUI-b", b"+AUIBQg-x", b"+2D3eAA-", b"+AUI", b"+AUJ-x", b"a+-b+", b"+AUI.x", b"Hi Mom -+Jjo--!"):
        print(data, "| a byte at a time:", fed(data, "strict"), fed(data, "replace"))
    encoder = codecs.getincrementalencoder("utf-7")()
    print("encoder:", [encoder.encode(part) for part in ("a", "\u0142", "\u0142", "b", "+", "")], encoder.encode("\u0142", True), encoder.getstate())
    reader = codecs.getreader("utf-7")(io.BytesIO(b"one+AUI-\ntwo+AUI\nthree+"))
    print("reader:", outcome(reader.readlines))
    raw = io.BytesIO()
    writer = codecs.getwriter("utf-7")(raw)
    writer.write("a\u0142\n")
    writer.writelines(["\U0001f600", "+"])
    print("writer:", raw.getvalue())
    print("the built-ins:", called("decode", b"+AUI-", "utf-7"), called("encode", "\u0142", "utf-7"), ascii(str(b"+AUI-", "utf-7")),
          ascii(str(bytearray(b"+AUI-"), "utf-7", "strict")), bytes("\u0142", "utf-7"), bytearray("\u0142", "utf-7", "strict"))
    wrapped = io.TextIOWrapper(io.BytesIO(b"za+AXwA8wFC-w\nnext+AUI\n"), encoding="utf-7", newline="")
    print("a text file:", outcome(wrapped.readline), outcome(wrapped.read), wrapped.encoding)
    print("arguments:", called("utf_7_decode"), called("utf_7_decode", "+AUI-"), called("utf_7_decode", b"a", 5), called("utf_7_decode", b"a", "strict", True, 1),
          called("utf_7_decode", bytearray(b"+AUI-")), called("utf_7_decode", memoryview(b"+AUI")), called("utf_7_decode", b"+AUI", None, 0), called("utf_7_decode", b"+AUI", None, 1),
          called("utf_7_encode"), called("utf_7_encode", b"a"), called("utf_7_encode", "\u0142", 5), called("utf_7_encode", "\u0142", "no such"), called("utf_7_encode", "\u0142", None),
          called("utf_7_encode", "\u0142", "strict", 1), called("utf_7_encode", ""), called("utf_7_decode", b""), called("utf_7_decode", b"", None, True))


encoding()
decoding()
classes()
