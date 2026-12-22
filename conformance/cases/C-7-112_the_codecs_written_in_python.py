# clause: C-7-112
# spec: section 7 (Text: the codecs)
# status: P1
# source: Lib/encodings/punycode.py, Lib/encodings/rot_13.py, Lib/encodings/hex_codec.py, Lib/encodings/zlib_codec.py,
#         Lib/encodings/undefined.py, Lib/encodings/aliases.py
"""The codecs the library writes in Python over no other module of its own: `punycode`, and the ones that are no text
encodings (`rot_13` from text to text; `hex_codec` and `zlib_codec` from bytes to bytes), and `undefined`.

Each row is one input through a codec: what it gives, or the error with the fields a UnicodeError carries (the codec's
name, where the bad part starts and ends, and the reason), or the class of any other error. The rows are `punycode`
over the samples of RFC 3492 and over what is malformed, under each handler; then the others through `codecs.encode`
and `codecs.decode`, the names they are found by, that `str.encode` and `bytes.decode` refuse the ones that are no
text encodings, and each incremental class fed in pieces. What `zlib_codec` packs is shown only by what it unpacks to:
the packed octets are the compression library's own.
"""
import codecs
import zlib
from collections.abc import Callable


def outcome(run: Callable[[], object]) -> str:
    try:
        value = run()
    except (UnicodeDecodeError, UnicodeEncodeError) as e:
        return f"{type(e).__name__}({e.encoding!r}, {e.start}, {e.end}, {e.reason!r})"
    except (UnicodeError, TypeError, ValueError, LookupError, AssertionError, zlib.error) as e:
        return type(e).__name__
    return ascii(value)


def encoded(text: str, codec: str, errors: str = "strict") -> str:
    return outcome(lambda: text.encode(codec, errors))


def decoded(data: bytes, codec: str, errors: str = "strict") -> str:
    return outcome(lambda: data.decode(codec, errors))


def call(thing: object, name: str, *args: object) -> object:
    """A member by its name, called: for a call the annotations of `codecs` do not have."""
    function = getattr(thing, name)
    return function(*args)


def through(value: object, codec: str, errors: str = "strict") -> str:
    """`codecs.encode` and `codecs.decode`, which take the codecs that are no text encodings too."""
    return outcome(lambda: call(codecs, "encode", value, codec, errors)) + " | " + outcome(lambda: call(codecs, "decode", value, codec, errors))


def packed(value: object, errors: str = "strict") -> str:
    """Through `zlib`: what it unpacks to, and whether what it packs unpacks to itself (the packed octets are the library's own)."""
    return outcome(lambda: call(codecs, "decode", value, "zlib", errors)) + " | " + outcome(lambda: zlib.decompress(call(codecs, "encode", value, "zlib", errors)) == value)  # type: ignore[arg-type]


SAMPLES = [   # RFC 3492, section 7.1: Arabic, Chinese, Czech, Japanese with ASCII, and plain ASCII
    "\u0644\u064a\u0647\u0645\u0627\u0628\u062a\u0643\u0644\u0645\u0648\u0634\u0639\u0631\u0628\u064a\u061f", "\u4ed6\u4eec\u4e3a\u4ec0\u4e48\u4e0d\u8bf4\u4e2d\u6587",
    "Pro\u010dprost\u011bnemluv\xed\u010desky", "3\u5e74B\u7d44\u91d1\u516b\u5148\u751f", "\u5b89\u5ba4\u5948\u7f8e\u6075-with-SUPER-MONKEYS", "-> $1.00 <-", "", "a", "-", "a-b",
    "\xfc", "b\xfccher", "\U0001f600", "a\U0001f600b\xe9", "\ud800", "\U0010ffff", "\x00\x7f\x80", "MajiKoi5", "\u305d\u306e\u30b9\u30d4\u30fc\u30c9\u3067",
]
PUNYCODED = [
    b"", b"a", b"a-", b"-", b"--", b"bcher-kva", b"BCHER-KVA", b"egbpdaj6bu4bxfgehfvwxn", b"ihqwcrb4cv8a8dqg056pqjye", b"Proprostnemluvesky-uyb24dma41a", b"-> $1.00 <--", b"tda",
    b"\xff", b"a\xff-kva", b"bcher-kv", b"bcher-kva!", b"bcher-99999999", b"bcher-", b"-kva", b"kva", b"a-b-", b"99999999999", b"bcher-kvaa", b"zz", b"9", b"a-9999",
]
HANDLERS = ("strict", "ignore", "replace", "backslashreplace", "no such")


def names() -> None:
    print("-- punycode")
    for text in SAMPLES:
        print(ascii(text), "|", encoded(text, "punycode"), "|", outcome(lambda: text.encode("punycode").decode("punycode") == text))  # noqa: B023  # called at once
    for data in PUNYCODED:
        print(data, "|", " | ".join(decoded(data, "punycode", handler) for handler in HANDLERS))


def fed(codec: str, pieces: list[bytes], errors: str = "strict") -> str:
    def feed() -> object:
        decoder = codecs.getincrementaldecoder(codec)(errors)
        return [decoder.decode(piece) for piece in pieces] + [decoder.decode(b"", True)]
    return outcome(feed)


def given(codec: str, pieces: list[str] | list[bytes], errors: str = "strict") -> str:
    def give() -> object:
        encoder = codecs.getincrementalencoder(codec)(errors)
        return [call(encoder, "encode", piece) for piece in pieces] + [call(encoder, "encode", pieces[0][:0], True)]
    return outcome(give)


def looked_up(name: str) -> str:
    def look() -> object:
        info = codecs.lookup(name)
        return (info.name, info._is_text_encoding)  # noqa: SLF001  # the member is the point
    return outcome(look)


def others() -> None:
    print("-- the names")
    for name in ("punycode", "PUNYCODE", "rot13", "rot_13", "ROT-13", "hex", "hex_codec", "zip", "zlib", "zlib_codec", "undefined"):
        print(name, "|", looked_up(name))
    print("-- text to text, bytes to bytes")
    for text in ("", "Hello, World!", "abcxyz ABCXYZ 0189", "\xe9\u0142", "uryyb"):
        print(ascii(text), "| rot13:", through(text, "rot13"), "|", encoded(text, "rot13"))
    for data in (b"", b"abc", b"\x00\xff\x10", b"616263", b"61 62", b"6", b"zz", b"6G", b"0a0B0c", b"x\x9cKLJ\x06\x00\x02M\x01'", b"x\x9c", b"not zlib"):
        print(data, "| hex:", through(data, "hex"), "| zlib:", packed(data), "|", decoded(data, "hex"), decoded(data, "zlib"))
    print("long:", through(bytes(range(256)), "hex"), packed(b"ab" * 5000), packed(zlib.compress(bytes(range(256)) * 40)) == packed(codecs.encode(bytes(range(256)) * 40, "zlib")))
    for handler in HANDLERS[1:]:
        print(handler, "|", through(b"abc", "hex", handler), "|", through("abc", "rot13", handler), "|", packed(b"abc", handler))
    print("other things:", through("abc", "hex"), through(bytearray(b"abc"), "hex"), through(memoryview(b"abc"), "hex"), through(5, "hex"), through(b"abc", "rot13"),
          packed(None), packed("abc"), packed(bytearray(b"abc")))
    print("undefined:", encoded("", "undefined"), encoded("a", "undefined"), decoded(b"", "undefined"), decoded(b"a", "undefined"), through("a", "undefined"))
    print("-- in pieces")
    print("punycode:", fed("punycode", [b"bcher", b"-kva"]), given("punycode", ["b\xfc", "cher"]))
    print("rot13:", given("rot13", ["Hel", "lo"]), outcome(lambda: call(codecs.getincrementaldecoder("rot13")(), "decode", "Uryyb")))
    print("hex:", fed("hex", [b"61", b"6263"]), fed("hex", [b"6", b"1"]), given("hex", [b"a", b"bc"]))
    whole = zlib.compress(b"hello " * 50)

    def unpacked() -> object:
        decoder = codecs.getincrementaldecoder("zlib")()
        return [call(decoder, "decode", piece) for piece in (whole[:7], whole[7:20], whole[20:], b"")].count(b"") < 4 and call(decoder, "decode", b"", True) == b""

    def repacked() -> object:
        encoder = codecs.getincrementalencoder("zlib")()
        parts = [call(encoder, "encode", piece) for piece in (b"hel", b"lo ", b"hello")] + [call(encoder, "encode", b"", True)]
        return zlib.decompress(b"".join(part for part in parts if isinstance(part, bytes)))

    print("zlib:", outcome(unpacked), fed("zlib", [b"bad"]), outcome(repacked))
    print("classes:", sorted(name for name in ("encode", "decode", "incrementalencoder", "incrementaldecoder", "streamreader", "streamwriter")
                             if getattr(codecs.lookup("hex"), name) is not None), [getattr(made, name) for made in (codecs.getreader("punycode"), codecs.getwriter("rot13")) for name in ("__name__", "__module__")])


names()
others()
