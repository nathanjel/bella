# clause: C-7-109
# spec: section 7 (Text: the codecs)
# status: P1
# source: Objects/unicodeobject.c (_PyUnicode_DecodeUnicodeEscapeInternal2, _PyUnicode_DecodeUnicodeEscapeStateful, PyUnicode_AsUnicodeEscapeString,
#         _PyUnicode_DecodeRawUnicodeEscapeStateful, PyUnicode_AsRawUnicodeEscapeString), Objects/bytesobject.c (_PyBytes_DecodeEscape2, PyBytes_Repr),
#         Modules/_codecsmodule.c, Lib/encodings/unicode_escape.py, Lib/encodings/raw_unicode_escape.py, Lib/codecs.py
"""The escape codecs: `unicode_escape` (a str as a Python literal's body spells it), `raw_unicode_escape` (the same with
only `\\u` and `\\U` read), and `codecs.escape_decode` and `escape_encode` (a bytes literal's body).

Each row is one input through one codec: what it gives, or the error with the fields a UnicodeError carries (the codec's
name, where the bad part starts and ends, and the reason), or the class of any other error. The rows are every escape a
decoder reads and every way one is cut short or malformed, under each error handler; every kind of character an encoder
writes (ASCII, the controls, a quote, a backslash, Latin-1, the rest of the first plane, the planes above, a lone
surrogate); the warning an escape the language does not have brings, and which one of several; the names a codec is found
by; the incremental and stream classes fed a byte at a time, where an escape is cut by the end of a chunk; and what the
functions of `codecs` take and return.
"""
import codecs
import io
import warnings
from collections.abc import Callable


def outcome(run: Callable[[], object]) -> str:
    try:
        value = run()
    except (UnicodeDecodeError, UnicodeEncodeError) as e:
        return f"{type(e).__name__}({e.encoding!r}, {e.start}, {e.end}, {e.reason!r})"
    except (UnicodeError, TypeError, ValueError, LookupError) as e:
        return type(e).__name__
    return ascii(value)


def warned(run: Callable[[], object]) -> str:
    """The outcome, and the warnings it brought: each one's category and words."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        value = outcome(run)
    return value + "".join(f" !{w.category.__name__}: {ascii(str(w.message))}" for w in caught)


def encoded(text: str, codec: str, errors: str = "strict") -> str:
    return outcome(lambda: text.encode(codec, errors))


def decoded(data: bytes, codec: str, errors: str = "strict") -> str:
    return warned(lambda: data.decode(codec, errors))


def called(name: str, *args: object) -> str:
    """A function of `codecs` by its name, with whatever it is given."""
    function = getattr(codecs, name)
    return warned(lambda: function(*args))


def shown(args: tuple[object, ...]) -> str:
    return ascii([arg if isinstance(arg, (bytes, str, bool, int, type(None))) else type(arg).__name__ for arg in args])


HANDLERS = ("strict", "ignore", "replace", "backslashreplace", "surrogateescape", "xmlcharrefreplace", "namereplace", "surrogatepass", "no such")
TEXTS = [
    "", "plain", "a b\tc\nd\re", "\x00\x01\x07\x08\x0b\x0c\x1b\x1f", " ~\x7f", "quotes ' \" `", "back\\slash", "\\n is not a newline",
    "\x80\x9f\xa0\xe9\xff", "\u0100\u0142\u017c", "\u20ac\ufeff\uffff", "\ud800\udbff\udc00\udfff", "\U00010000\U0001f600\U0010ffff",
    "mixed: \xe9\u0142\U0001f600\x00\n\\", "a" * 3 + "\U0001f600" * 2,
]
ESCAPED = [
    b"", b"plain", b"\\\\", b"\\'", b'\\"', b"\\a\\b\\f\\n\\r\\t\\v", b"line\\\ncontinued", b"\\0", b"\\7", b"\\12", b"\\123", b"\\1234", b"\\08", b"\\377",
    b"\\400", b"\\777", b"\\x41", b"\\xe9", b"\\xFf", b"\\u0141", b"\\uD800", b"\\ud83d\\ude00", b"\\U0001F600", b"\\U0010ffff", b"\\U00110000",
    b"\\Uffffffff", b"\\N{LATIN SMALL LETTER A}", b"\\N{latin small letter a}", b"\\N{GRINNING FACE}", b"\\N{NO SUCH NAME}", b"\\N{}", b"\\N{", b"\\N",
    b"\\NA", b"\\N{LATIN SMALL LETTER A", b"\\x", b"\\x4", b"\\x4g", b"\\xg1", b"\\u", b"\\u12", b"\\u12g4", b"\\U", b"\\U0001F60", b"\\U0001F60g",
    b"\\", b"abc\\", b"\\q", b"\\8", b"\\9", b"\\ ", b"\\d\\w+", b"\\q\\400", b"\\400\\q", b"\\x4\\q", b"\xe9\xff\x80", b"caf\xc3\xa9", b"a\\x41b\\u0142c",
    b"\\x4z\\u12\\N{NOPE}\\U0011ffffend", b"\\\n\\\n", b"\\\r\n", b"\\\xe9", b"\\\x00", b"\\\xff\\q", b"\\N{LATIN SMALL LETTER A WITH ACUTE}",
    b"\\N{LINE FEED}", b"\\N{KEYCAP NUMBER SIGN}", b"\\N{CJK UNIFIED IDEOGRAPH-4E00}", b"\\N{HANGUL SYLLABLE GA}",
]
HARD = [b"\\x4", b"\\u12g4", b"\\U00110000", b"\\N{NOPE}", b"\\N{", b"abc\\", b"\\x4z\\u12\\N{NOPE}\\U0011ffffend", b"\\q\\x4", b"\\Uffffffff\\400"]
RAW = [
    b"", b"plain", b"\\u0141", b"\\U0001F600", b"\\\\u0141", b"\\\\\\u0141", b"\\\\\\\\u0141", b"\\n\\t\\x41", b"\\u", b"\\u12", b"\\u12g4", b"\\U",
    b"\\U0001F60", b"\\U00110000", b"\\Uffffffff", b"\\", b"abc\\", b"\\\\", b"\xe9\xff", b"\\uD800\\uDC00", b"a\\u0142b\\U0001f600c", b"\\q\\u00e9",
    b"\\u12\\U0011ffff\\u004",
]
RAW_HARD = [b"\\u12", b"\\u12g4", b"\\U00110000", b"\\Uffffffff", b"\\u12\\U0011ffff\\u004", b"abc\\u"]
BYTES_ESCAPED = [
    b"", b"plain", b"\\\\", b"\\'", b'\\"', b"\\a\\b\\f\\n\\r\\t\\v", b"line\\\ncontinued", b"\\0", b"\\123", b"\\1234", b"\\377", b"\\400", b"\\777",
    b"\\x41", b"\\xe9", b"\\xFf", b"\\x", b"\\x4", b"\\x4g", b"\\xg1", b"\\", b"abc\\", b"\\q", b"\\8", b"\\u0141", b"\\N{LATIN SMALL LETTER A}",
    b"\xe9\xff\x80", b"\\q\\400", b"\\400\\q", b"a\\x4zb\\xc", b"\\\xe9", b"\\\x00", b"\\\xff\\q",
]
STREAMS = [b"a\\x41\\u0142\\U0001f600z", b"\\N{LATIN SMALL LETTER A}!", b"\\101\\1\\12x", b"tail\\", b"tail\\x4", b"tail\\u01", b"\\q\\400", b"a\\\nb"]


def encoders() -> None:
    print("-- encoding")
    for text in TEXTS:
        print(ascii(text), "|", encoded(text, "unicode_escape"), "|", encoded(text, "raw_unicode_escape"))
    for handler in HANDLERS:      # an encoder of these two never fails, so no handler is asked for, not even one that does not exist
        print(handler, "|", encoded("\ud800\xe9\U0001f600", "unicode_escape", handler), "|", encoded("\ud800\xe9\U0001f600", "raw_unicode_escape", handler))
    for text in TEXTS:            # what was written reads back
        print("back", ascii(text), text.encode("unicode_escape").decode("unicode_escape") == text,
              text.encode("raw_unicode_escape").decode("raw_unicode_escape") == text)


def decoders() -> None:
    print("-- unicode_escape, decoding")
    for data in ESCAPED:
        print(data, "|", decoded(data, "unicode_escape"))
    for handler in HANDLERS:
        print(handler, "|", " | ".join(decoded(data, "unicode_escape", handler) for data in HARD))
    print("-- raw_unicode_escape, decoding")
    for data in RAW:
        print(data, "|", decoded(data, "raw_unicode_escape"))
    for handler in HANDLERS:
        print(handler, "|", " | ".join(decoded(data, "raw_unicode_escape", handler) for data in RAW_HARD))


def bytes_escapes() -> None:
    print("-- escape_decode and escape_encode")
    for data in BYTES_ESCAPED:
        print(data, "|", called("escape_decode", data))
    for handler in ("strict", "ignore", "replace", "backslashreplace", "no such"):
        print(handler, "|", " | ".join(called("escape_decode", data, handler) for data in (b"\\x4", b"a\\xg1b", b"\\", b"\\q")))
    takes: list[object] = ["text \\x41 \xe9", "\u0142", bytearray(b"\\x41"), memoryview(b"\\x42"), 5, None]
    for value in takes:
        print(type(value).__name__, "|", called("escape_decode", value))
    for data in (b"", b"plain", b"a'b", b'a"b', b"'\"", b"\\", b"\t\n\r", b"\x00\x1f\x7f\x80\xff", bytes(range(256))):
        print(data[:12], "|", called("escape_encode", data))
    gives: list[object] = ["text", bytearray(b"a"), memoryview(b"a"), 5]
    for value in gives:
        print(type(value).__name__, "|", called("escape_encode", value))


def looked_up(name: str) -> str:
    def look() -> object:
        info = codecs.lookup(name)
        return (info.name, info._is_text_encoding, info is codecs.lookup(name))  # noqa: SLF001  # the member is the point
    return outcome(look)


def through(name: str, data: bytes, errors: str = "strict") -> str:
    """The decoding function the registry holds for the name."""
    info = codecs.lookup(name)
    return outcome(lambda: info.decode(data, errors))


def registry() -> None:
    print("-- the names")
    for name in ("unicode_escape", "unicode-escape", "UNICODE_ESCAPE", "Unicode Escape", "unicodeescape", "raw_unicode_escape", "raw-unicode-escape",
                 "RAW_UNICODE_ESCAPE", "rawunicodeescape", "escape", "string_escape", "string-escape"):
        print(name, "|", looked_up(name))
    for name in ("unicode_escape", "raw_unicode_escape"):
        info = codecs.lookup(name)
        print(name, [type(part).__name__ for part in info], info.encode("a\u0142"), through(name, b"a\\u0142"), through(name, b"a\\u01"),
              through(name, b"\\u01", "replace"))


def fed(name: str, data: bytes) -> str:
    """A decoder given the data a byte at a time: the pieces it gave, what it holds at the end, and what it gives for no more."""
    def feed() -> object:
        decoder = codecs.getincrementaldecoder(name)()
        parts = [decoder.decode(data[i:i + 1]) for i in range(len(data))]
        return ([part for part in parts if part], decoder.getstate(), decoder.decode(b"", False))
    return warned(feed)


def at_once(name: str, data: bytes) -> str:
    return warned(lambda: codecs.getincrementaldecoder(name)().decode(data, True))


def in_pieces() -> None:
    print("-- a byte at a time")
    for name in ("unicode_escape", "raw_unicode_escape"):
        for data in STREAMS:
            print(name, data, "|", fed(name, data), "| at the end:", at_once(name, data))
        decoder = codecs.getincrementaldecoder(name)("replace")
        print(name, "replace:", ascii([decoder.decode(part) for part in (b"a\\u0", b"1", b"42", b"\\u01", b"zz", b"\\U0011")]),
              ascii(decoder.decode(b"", True)), decoder.getstate())
        decoder.reset()
        print(name, "reset:", decoder.getstate(), ascii(decoder.decode(b"\\u0142", True)))
        encoder = codecs.getincrementalencoder(name)()
        print(name, "encoder:", [encoder.encode(part) for part in ("a", "\u0142", "\U0001f600", "\n", "")], encoder.encode("\ud800", True), encoder.getstate())
        reader = codecs.getreader(name)(io.BytesIO(b"one\\u0142\\n\ntwo\\x41\nthree\\"))
        print(name, "reader:", outcome(reader.readlines))
        raw = io.BytesIO()
        writer = codecs.getwriter(name)(raw)
        writer.write("a\u0142\n")
        writer.writelines(["\U0001f600", "\\"])
        print(name, "writer:", raw.getvalue())
        print(name, "the built-ins:", called("decode", b"\\u0142\\x41", name), called("encode", "\u0142A", name), ascii(str(b"\\u0142", name)),
              ascii(str(bytearray(b"\\u0142"), name, "strict")), bytes("\u0142", name), bytearray("\u0142", name, "strict"))


DECODER_ARGUMENTS: list[tuple[object, ...]] = [
    (b"a\\u0142",), (b"a\\u0142", None), (b"a\\u0142", "strict", True), (b"a\\u01", "strict", False), (b"a\\u01", "strict", True), (b"a\\u01", "replace", True),
    (b"a\\u01", "ignore", 1), (b"a\\u01", "ignore", 0), (b"abc\\", None, False), (b"", None, False), ("a\\u0142",), ("\u0142",), (bytearray(b"\\x41"),),
    (memoryview(b"\\x41"),), (5,), (), (b"a", 5), (b"a", "strict", True, 1), (b"a", "a\0b"),
]
ENCODER_ARGUMENTS: list[tuple[object, ...]] = [
    ("a\u0142\n",), ("a\u0142\n", None), ("a\u0142\n", "strict"), ("\ud800", "no such"), ("",), (b"a",), (5,), (), ("a", 5), ("a", "strict", 1),
]


def functions() -> None:
    print("-- the functions of codecs")
    for name in ("unicode_escape_decode", "raw_unicode_escape_decode"):
        for args in DECODER_ARGUMENTS:
            print(name, shown(args), "|", called(name, *args))
    for name in ("unicode_escape_encode", "raw_unicode_escape_encode"):
        for args in ENCODER_ARGUMENTS:
            print(name, shown(args), "|", called(name, *args))


class Text(str):
    def encode(self, encoding: str = "utf-8", errors: str = "strict") -> bytes:
        return b"the subclass's own"


class Data(bytes):
    def decode(self, encoding: str = "utf-8", errors: str = "strict") -> str:
        return "the subclass's own"


def subclasses() -> None:
    print("-- subclasses")
    print(Text("a\u0142").encode("unicode_escape"), called("encode", Text("a\u0142"), "unicode_escape"), called("unicode_escape_encode", Text("a\u0142")),
          str.encode(Text("a\u0142"), "raw_unicode_escape"))
    print(Data(b"\\u0142").decode("unicode_escape"), called("decode", Data(b"\\u0142"), "unicode_escape"), called("unicode_escape_decode", Data(b"\\u0142")),
          ascii(bytes.decode(Data(b"\\u0142"), "raw_unicode_escape")))
    print(type("a\u0142".encode("unicode_escape")).__name__, type(b"\\x41".decode("unicode_escape")).__name__,
          type(codecs.escape_decode(b"a")[0]).__name__, type(codecs.escape_encode(b"a")[0]).__name__)


encoders()
decoders()
bytes_escapes()
registry()
in_pieces()
functions()
subclasses()
