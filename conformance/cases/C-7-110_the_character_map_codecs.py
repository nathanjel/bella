# clause: C-7-110
# spec: section 7 (Text: the codecs)
# status: P1
# source: Objects/unicodeobject.c (charmap_decode_string, charmap_decode_mapping, PyUnicode_DecodeCharmap, PyUnicode_BuildEncodingMap,
#         encoding_map_lookup, charmapencode_lookup, charmapencode_output, charmap_encoding_error, _PyUnicode_EncodeCharmap),
#         Modules/_codecsmodule.c, Lib/encodings/charmap.py, Lib/encodings/cp1250.py and the other table codecs, Lib/codecs.py
"""The character-map codecs: `codecs.charmap_decode`, `charmap_encode` and `charmap_build`, and the seventy-one codecs of
the library that are a table of 256 characters each (the Windows and DOS code pages, ISO 8859, KOI8, the Mac sets, EBCDIC).

Each row is one input through one function: what it gives, or the error with the fields a UnicodeError carries (the
codec's name, where the bad part starts and ends, and the reason), or the class of any other error. The rows are the kinds
of table `charmap_build` takes and what it makes of each (its own map, or a dict where the table is not one a map holds);
decoding by a str, by a dict and by any other object that can be subscripted, with every kind of value a mapping may give
and every error handler where a byte has no character; encoding by a built map and by a mapping, where the handlers'
replacements go through the mapping too, and the order a mapping is asked in; each library codec's whole table both ways,
as a checksum, and a text of many scripts; the names the codecs are found by; and the incremental and stream classes.
"""
import codecs
import io
from collections.abc import Callable


def outcome(run: Callable[[], object]) -> str:
    try:
        value = run()
    except (UnicodeDecodeError, UnicodeEncodeError) as e:
        return f"{type(e).__name__}({e.encoding!r}, {e.start}, {e.end}, {e.reason!r})"
    except (UnicodeError, TypeError, ValueError, LookupError, ZeroDivisionError) as e:
        return type(e).__name__
    return ascii(value)


def called(name: str, *args: object) -> str:
    """A function of `codecs` by its name, with whatever it is given."""
    function = getattr(codecs, name)
    return outcome(lambda: function(*args))


def checksum(data: bytes) -> int:
    total = 0
    for i, byte in enumerate(data):
        total = (total * 31 + (i + 1) * byte) % 4294967291
    return total


HANDLERS = ("strict", "ignore", "replace", "backslashreplace", "surrogateescape", "xmlcharrefreplace", "namereplace", "surrogatepass", "no such")
IDENTITY = "".join(map(chr, range(256)))
SPREAD_254 = "\x00" + "".join(chr(0x100 + 128 * i) for i in range(254))
SPREAD_255 = "\x00" + "".join(chr(0x100 + 128 * i) for i in range(255))


class Table(str):
    pass


TABLES: list[tuple[str, object]] = [
    ("identity", IDENTITY), ("short", "\x00abc"), ("no NUL first", "abc"), ("NUL again", "\x00a\x00b"), ("above the first plane", "\x00a\U0001f600"),
    ("300 characters", IDENTITY + "".join(chr(0x400 + i) for i in range(44))), ("254 blocks", SPREAD_254), ("255 blocks", SPREAD_255),
    ("a character twice", "\x00aba"), ("the undefined mark", "\x00a\ufffeb"), ("U+FFFF", "\x00a\uffffb"), ("one NUL", "\x00"), ("empty", ""),
    ("a subclass of str", Table("\x00xyz")), ("bytes", b"\x00abc"), ("an int", 5), ("None", None), ("surrogates", "\x00\ud800\udfff"),
]
PROBE = "\x00abxyz\u0100\u0180\u0400\ufffe\uffff\U0001f600\ud800?"


def built(table: object) -> str:
    """What `charmap_build` makes of a table: its own map with the size it reports, or a dict with its length and first items."""
    def build() -> object:
        made = getattr(codecs, "charmap_build")(table)  # noqa: B009  # the argument is whatever the row gives
        if isinstance(made, dict):
            return f"dict of {len(made)}: {sorted(made.items())[:4]}"
        return f"{type(made).__name__} of size {made.size()}"
    return outcome(build)


def through(table: object, errors: str) -> str:
    def encode() -> object:
        return getattr(codecs, "charmap_encode")(PROBE, errors, getattr(codecs, "charmap_build")(table))  # noqa: B009
    return outcome(encode)


def tables() -> None:
    print("-- charmap_build")
    for label, table in TABLES:
        print(label, "|", built(table), "|", through(table, "replace"), "|", through(table, "ignore"), "|", through(table, "strict"))
    made = codecs.charmap_build(IDENTITY)
    kind = type(made)
    print(kind.__name__, kind.__module__, kind.__qualname__, outcome(kind), called("charmap_encode", "ab", "strict", made), outcome(lambda: getattr(made, "size")(1)),  # noqa: B009
          outcome(lambda: type("Mine", (kind,), {})), made is codecs.charmap_build(IDENTITY), type(codecs.charmap_build("ab")).__name__)


class Lookup:
    """A mapping that is no dict: what it gives for a key is what the row says, and it keeps what it was asked."""
    def __init__(self, give: Callable[[int], object]) -> None:
        self.give = give
        self.asked: list[int] = []

    def __getitem__(self, key: int) -> object:
        self.asked.append(key)
        return self.give(key)


class Missing(dict[int, object]):
    def __missing__(self, key: int) -> object:
        return "<" + str(key) + ">"


def raising(error: BaseException) -> Callable[[int], object]:
    def give(key: int) -> object:
        raise error
    return give


def shifted(key: int) -> object:
    return chr(key + 0x400)


def nothing(key: int) -> object:
    return None


def low_byte(key: int) -> object:
    return key % 256


DATA = b"ab\x00\x7f\x80\xa5\xff"
DECODE_MAPS: list[tuple[str, object]] = [
    ("None", None), ("identity", IDENTITY), ("a table of 3", "xyz"), ("a table of 98", "-" * 97 + "A"), ("a table with the mark", "\ufffe" * 97 + "A\ufffe"),
    ("a wide table", "".join(chr(0x400 + i) for i in range(256))), ("a table above the first plane", "".join(chr(0x1f600 + i) for i in range(256))),
    ("a mixed table", "".join(chr(i if i < 128 else 0xfffe if i % 2 else 0x2500 + i) for i in range(256))), ("an empty table", ""),
    ("a subclass of str", Table("xyz" * 40)), ("a dict of ints", {97: 65, 98: 0x1f600, 0: 0}), ("a dict of strs", {97: "A", 98: "long", 0: "", 127: "\ufffe"}),
    ("a dict with None", {97: None, 98: "b"}), ("a dict with the mark", {97: 0xfffe, 98: "b"}), ("a dict past the last character", {97: 0x110000}),
    ("a dict below zero", {97: -1}), ("a dict of bools", {97: True, 98: False}), ("a dict of bytes", {97: b"A"}), ("a dict of floats", {97: 65.0}),
    ("a dict with a huge int", {97: 2**70}), ("an empty dict", {}), ("a dict that fills in", Missing({97: "A"})), ("a list", ["x"] * 98),
    ("a tuple of ints", tuple(range(0x400, 0x500))), ("bytes", b"x" * 256), ("an int", 5), ("a lookup", Lookup(shifted)),
    ("a lookup that gives None", Lookup(nothing)), ("a lookup raising KeyError", Lookup(raising(KeyError(1)))),
    ("a lookup raising IndexError", Lookup(raising(IndexError(1)))), ("a lookup raising LookupError", Lookup(raising(LookupError(1)))),
    ("a lookup raising ValueError", Lookup(raising(ValueError(1)))), ("a lookup raising ZeroDivisionError", Lookup(raising(ZeroDivisionError(1)))),
]


def skipping(key: int) -> object:
    return None if key == 98 else chr(key)


def decoding() -> None:
    print("-- charmap_decode")
    for label, mapping in DECODE_MAPS:
        print(label, "|", called("charmap_decode", DATA, "strict", mapping), "|", called("charmap_decode", DATA, "replace", mapping),
              "|", called("charmap_decode", b"", "strict", mapping))
    for handler in HANDLERS:
        print(handler, "|", called("charmap_decode", DATA, handler, "ab" * 60), "|", called("charmap_decode", DATA, handler, {97: "A", 0x80: None}),
              "|", called("charmap_decode", b"abc", handler, "ab" * 60))
    asked = Lookup(skipping)
    print("asked in order:", called("charmap_decode", b"abcab", "ignore", asked), asked.asked)
    takes: list[object] = [bytearray(b"ab"), memoryview(b"ab"), "ab", 5, None]
    for value in takes:
        print(type(value).__name__, "|", called("charmap_decode", value, "strict", IDENTITY))
    print("arguments:", called("charmap_decode"), called("charmap_decode", b"ab"), called("charmap_decode", b"ab", None), called("charmap_decode", b"ab", None, None),
          called("charmap_decode", b"ab", 5), called("charmap_decode", b"ab", "strict", IDENTITY, 1), called("charmap_decode", b"\xff", "a\0b", "x"))


TEXT = "ab\x00\u0142\u0143z\U0001f600"
ENCODE_MAPS: list[tuple[str, object]] = [
    ("None", None), ("a built map", codecs.charmap_build("\x00ab\u0142?&#;0123456789\\uxN{}")), ("a built map without the mark", codecs.charmap_build("\x00abz")),
    ("a built dict", codecs.charmap_build("ab\u0142?")), ("a dict of ints", {97: 65, 98: 66, 0: 0, 122: 255}), ("a dict of bytes", {97: b"A", 98: b"long", 0: b"", 122: b"\xff"}),
    ("a dict with None", {97: None, 98: 66}), ("a dict past a byte", {97: 256}), ("a dict below zero", {97: -1}), ("a dict of bools", {97: True, 98: False}),
    ("a dict of strs", {97: "A"}), ("a dict of bytearrays", {97: bytearray(b"A")}), ("a dict with a huge int", {97: 2**70}), ("an empty dict", {}),
    ("a dict that fills in", Missing({97: b"A"})), ("a list", [b"x"] * 123), ("a str", "x" * 123), ("an int", 5),
    ("a lookup", Lookup(low_byte)), ("a lookup that gives None", Lookup(nothing)), ("a lookup raising KeyError", Lookup(raising(KeyError(1)))),
    ("a lookup raising IndexError", Lookup(raising(IndexError(1)))), ("a lookup raising ValueError", Lookup(raising(ValueError(1)))),
    ("a dict with the question mark", {97: 65, 63: b"<?>"}), ("a dict with the digits", {ord(c): ord(c) for c in "ab&#;0123456789"}),
    ("a dict with the escapes", {ord(c): ord(c) - 32 if c.isalpha() else ord(c) for c in "ab\\uxUN{} 0123456789cdefLATINSMEWHOKG"}),
]


def only_a(key: int) -> object:
    return None if key in (98, 99) else key


def encoding() -> None:
    print("-- charmap_encode")
    for label, mapping in ENCODE_MAPS:
        print(label, "|", called("charmap_encode", TEXT, "strict", mapping), "|", called("charmap_encode", "abba", "strict", mapping),
              "|", called("charmap_encode", "", "strict", mapping))
        for handler in HANDLERS[1:]:
            print(label, "|", handler, "|", called("charmap_encode", TEXT, handler, mapping))
    for handler in HANDLERS:
        print(handler, "|", called("charmap_encode", "a\udc80\udcffb\ud800", handler, {97: 65, 98: 66}),
              "|", called("charmap_encode", "a\udc80\udcffb\ud800", handler, codecs.charmap_build("\x00ab")))
    for handler in ("strict", "ignore", "replace", "xmlcharrefreplace", "backslashreplace"):
        asked = Lookup(only_a)
        print("asked in order:", handler, called("charmap_encode", "abcab", handler, asked), asked.asked)
    takes: list[object] = [Table("ab"), b"ab", bytearray(b"ab"), 5, None]
    for value in takes:
        print(type(value).__name__, "|", called("charmap_encode", value, "strict", {97: 65, 98: 66}))
    print("arguments:", called("charmap_encode"), called("charmap_encode", "ab"), called("charmap_encode", "ab", None), called("charmap_encode", "ab", None, None),
          called("charmap_encode", "ab", 5), called("charmap_encode", "ab", "strict", None, 1), called("charmap_encode", "\u0142", "a\0b", {}),
          called("charmap_build"), called("charmap_build", "a", "b"))


TABLE_CODECS = (
    "cp037", "cp1006", "cp1026", "cp1125", "cp1140", "cp1250", "cp1251", "cp1252", "cp1253", "cp1254", "cp1255", "cp1256", "cp1257", "cp1258", "cp273", "cp424",
    "cp437", "cp500", "cp720", "cp737", "cp775", "cp850", "cp852", "cp855", "cp856", "cp857", "cp858", "cp860", "cp861", "cp862", "cp863", "cp864", "cp865",
    "cp866", "cp869", "cp874", "cp875", "hp_roman8", "iso8859_1", "iso8859_10", "iso8859_11", "iso8859_13", "iso8859_14", "iso8859_15", "iso8859_16",
    "iso8859_2", "iso8859_3", "iso8859_4", "iso8859_5", "iso8859_6", "iso8859_7", "iso8859_8", "iso8859_9", "koi8_r", "koi8_t", "koi8_u", "kz1048",
    "mac_arabic", "mac_croatian", "mac_cyrillic", "mac_farsi", "mac_greek", "mac_iceland", "mac_latin2", "mac_roman", "mac_romanian", "mac_turkish",
    "palmos", "ptcp154", "tis_620", "charmap",
)
SCRIPTS = ("The quick brown fox, za\u017c\xf3\u0142\u0107 g\u0119\u015bl\u0105 ja\u017a\u0144; \xe0\xe9\xee\xf5\xfc\xdf\xf8\xe5 \u20ac\xa3\xa5 "
           "\u0411\u044b\u0441\u0442\u0440\u0430\u044f \u03b1\u03b2\u03b3\u03b4 \u05e9\u05dc\u05d5\u05dd \u0633\u0644\u0627\u0645 \u0e2a\u0e27\u0e31\u0e2a "
           "\u2500\u2502\u250c\u2591\u2592\u2593 \u011f\u0131\u015f \u0101\u0113\u012b \u2018\u2019\u201c\u201d\u2013\u2014\u2026\u2122")
EVERYTHING = bytes(range(256))


def table_of(name: str) -> str:
    """A library codec's whole table: the bytes without a character, the table as a checksum, the way back, and a text of many scripts."""
    def look() -> object:
        info = codecs.lookup(name)
        text = EVERYTHING.decode(name, "replace")
        defined = EVERYTHING.decode(name, "ignore")
        back = defined.encode(name)
        written = SCRIPTS.encode(name, "replace")
        return (info.name, text.count("\ufffd"), checksum(text.encode("utf-8")), len(back), checksum(back), back.decode(name) == defined, written.count(b"?"),
                checksum(written))
    return outcome(look)


def first_error(run: Callable[[], object]) -> str:
    found = outcome(run)
    return found if found.startswith("Unicode") else "all of it"


def handled(name: str, handler: str) -> str:
    return (handler + ": " + outcome(lambda: "a\u0142\u20ac\u0444\U0001f600\udc80z".encode(name, handler)) + " "
            + outcome(lambda: b"a\x81\x8d\x98\xffz".decode(name, handler)))


def library() -> None:
    print("-- the library's tables")
    for name in TABLE_CODECS:
        print(name, "|", table_of(name), "|", first_error(lambda: EVERYTHING.decode(name)), "|", first_error(lambda: SCRIPTS.encode(name)))  # noqa: B023  # called at once
    for name in ("cp1250", "cp437", "iso8859_2", "koi8_r", "mac_roman", "cp037", "charmap"):
        for handler in HANDLERS:
            print(name, "|", handled(name, handler))


def looked_up(name: str) -> str:
    return outcome(lambda: codecs.lookup(name).name)


def names() -> None:
    print("-- the names")
    for name in ("cp1250", "CP1250", "windows-1250", "windows_1250", "Windows 1250", "1250", "cp-1250", "latin2", "latin-2", "L2", "iso-8859-2", "iso8859-2",
                 "ISO_8859-2", "iso-ir-101", "8859", "cp437", "437", "IBM437", "ibm-437", "cp850", "850", "cp852", "cp866", "866", "koi8-r", "koi8_r", "KOI8-U",
                 "macroman", "mac-roman", "macintosh", "maccyrillic", "cyrillic", "greek", "greek8", "hebrew", "arabic", "thai", "tis-620", "tis620", "latin1",
                 "latin-1", "iso8859-1", "iso-8859-1", "l1", "cp819", "latin9", "iso-8859-15", "ebcdic-cp-us", "cp037", "ibm037", "cp500", "roman8", "cp1252",
                 "windows-1252", "ansi_x3.4-1968", "charmap", "cp65001", "cp1", "cp0", "cp99999", "windows-1259", "iso8859_12", "iso-8859-17", "mac_centeuro"):
        print(name, "|", looked_up(name))


def fed(name: str, data: bytes, errors: str) -> str:
    def feed() -> object:
        decoder = codecs.getincrementaldecoder(name)(errors)
        parts = [decoder.decode(data[i:i + 1]) for i in range(len(data))]
        return (parts, decoder.getstate(), decoder.decode(b"", True))
    return outcome(feed)


def encoder_fed(name: str) -> str:
    def feed() -> object:
        encoder = codecs.getincrementalencoder(name)("replace")
        return ([encoder.encode(part) for part in ("a", "\xf3", "\u4e00", "", "z")], encoder.getstate())
    return outcome(feed)


def streams(name: str) -> str:
    def run() -> object:
        reader = codecs.getreader(name)(io.BytesIO(b"one\xf3\ntwo\xa5\r\nthree"))
        raw = io.BytesIO()
        writer = codecs.getwriter(name)(raw, "xmlcharrefreplace")
        writer.write("a\xf3\u4e00\n")
        writer.writelines(["\xa7", "z"])
        return (reader.readlines(), raw.getvalue())
    return outcome(run)


def text_files(name: str) -> str:
    def run() -> object:
        wrapped = io.TextIOWrapper(io.BytesIO(b"za\xbf\xf3\xb3\xe6\nnext\n"), encoding=name, errors="replace", newline="")
        out = io.BytesIO()
        text_file = io.TextIOWrapper(out, encoding=name, errors="backslashreplace", newline="\n")
        count = text_file.write("za\u017c\xf3\u0142\u0107\u4e00\n")
        text_file.flush()
        return (wrapped.readline(), wrapped.read(), wrapped.encoding, count, out.getvalue())
    return outcome(run)


def in_pieces() -> None:
    print("-- the classes")
    for name in ("cp1250", "cp437", "charmap"):
        info = codecs.lookup(name)
        print(name, [type(part).__name__ for part in info][:4], called("encode", "a\xf3z", name), called("decode", b"a\xf3z", name),
              called("encode", "\u0142\u4e00", name, "replace"), called("decode", b"\x81", name, "replace"))
        print(name, "a byte at a time:", fed(name, b"a\xb3\x81z", "strict"), fed(name, b"a\xb3\x81z", "replace"), fed(name, b"a\xb3\x81z", "ignore"))
        print(name, "encoder:", encoder_fed(name))
        print(name, "streams:", streams(name))
        print(name, "the built-ins:", ascii(str(b"\xf3", name)), ascii(str(bytearray(b"\xf3"), name, "strict")), bytes("\xf3", name), bytearray("\xf3", name, "strict"))
        print(name, "text files:", text_files(name))


tables()
decoding()
encoding()
library()
names()
in_pieces()
